import hashlib,json, pathlib, re, unicodedata, zipfile, math
from collections import Counter
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel, Field
from typing import Literal
ROOT=pathlib.Path(__file__).resolve().parent.parent
PACKAGES={'PT': ('CONSTRUPILOT_PT_AURORA_COMPLETE_KNOWLEDGE_AND_TRAINING.zip', '77d74204c955f2efb3a295bba77c27b8ba1dcea0f77ff77a3edae2cab8677986'), 'FR': ('AURORA_BTP_KNOWLEDGE_AND_TRAINING.zip', '8395dff346bfa713e7d16d480145ba0ca3fd6c9eae62aa0da7766df80b27e113')}
def sha(b):return hashlib.sha256(b).hexdigest()
def load(root=ROOT):
    inventory=root/'learning/evaluations/v8/review_inventory.jsonl'
    rows=[json.loads(l) for l in inventory.read_text(encoding='utf-8').splitlines() if l.strip()]
    result={}
    for c,(name,expected) in PACKAGES.items():
        path=root/'library/packages'/name
        with path.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=expected:raise ValueError('Package hash mismatch '+c)
        with zipfile.ZipFile(path) as z:
            cache={}
            for row in rows:
                if row['country']!=c:continue
                member=row['member']
                if not ((c=='PT' and '/09_rag/' in member and member.endswith('.jsonl')) or (c=='FR' and '/knowledge/' in member and member.endswith('/chunks.jsonl'))):raise ValueError('Unexpected member')
                if member not in cache:cache[member]=z.read(member).splitlines()
                raw=cache[member][row['line']-1];d=json.loads(raw)
                if sha(raw)!=row['sha256'] or row['package_sha256']!=expected:raise ValueError('Record hash mismatch')
                key=c+':'+str(d.get('id',d.get('chunk_id')))
                if key in result:raise ValueError('Duplicate ID '+key)
                result[key]={'key':key,'country':c,'sha256':sha(raw),'package_sha256':expected,'title':d['title'],'text':d.get('content',d.get('text','')),'source':d.get('source'),'metadata':{k:v for k,v in d.items() if k not in ('content','text','title')},'priority':row['review_priority']}
    if len(result)!=2165:raise ValueError('Unexpected inventory size')
    return result

def approved(records,path):
    if not path.exists():return []
    manifest=json.loads(path.read_text(encoding='utf-8'))
    if manifest.get('schema')!=1:raise ValueError('Invalid review schema')
    out=[];seen=set()
    for a in manifest['approvals']:
        k=a['key'];r=records[k]
        if k in seen or a['sha256']!=r['sha256'] or a['package_sha256']!=r['package_sha256']:raise ValueError('Approval mismatch '+k)
        seen.add(k)
        if a.get('decision')!='APPROVE_LOCAL_SEARCH' or any(a.get(f) is not True for f in ('rights_confirmed','technical_reviewed','privacy_reviewed','local_search_only')) or not all(isinstance(a.get(f),str) and a[f].strip() for f in ('reviewer','review_date','evidence')):raise ValueError('Incomplete approval '+k)
        out.append(r)
    return out

def tokens(s):return re.findall(r'\w+', ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c)))
def search(records,country,query,limit):
    rows=[r for r in records if r['country']==country]
    if not rows:return []
    corpus=[tokens(r['title']+' '+r['text']) for r in rows];q=tokens(query)
    if not q:return []
    counts=[Counter(doc) for doc in corpus];avg=max(1,sum(map(len,corpus))/len(corpus))
    idf={t:math.log(1+(len(rows)-sum(t in d for d in counts)+0.5)/(sum(t in d for d in counts)+0.5)) for t in set(q)}
    scores=[sum(idf[t]*d[t]*2.2/(d[t]+1.2*(0.25+0.75*len(doc)/avg)) for t in idf if d[t]) for d,doc in zip(counts,corpus)]
    order=sorted(range(len(rows)),key=lambda i:(-scores[i],rows[i]['key']))
    return [{**{k:rows[i][k] for k in ('key','title','text','source','sha256','country')},'score':float(scores[i])} for i in order if set(q)&set(corpus[i])][:limit]
class SearchRequest(BaseModel):
    country:Literal['PT','FR']
    query:str=Field(min_length=1,max_length=500)
    limit:int=Field(default=3,ge=1,le=5)
def routes(authenticate):
    router=APIRouter()
    def state():
        try:return approved(load(),ROOT/'knowledge/review/v81/approvals.json')
        except Exception:raise HTTPException(503,'Knowledge integrity or approval validation failed')
    @router.get('/v1/v81/status')
    def status(request:Request):
        authenticate(request);a=state()
        return {'version':'0.8.1-lab','approved_local_search':len(a),'by_country':{c:sum(r['country']==c for r in a) for c in ('PT','FR')},'search_mode':'lexical_only','rag_generation_active':False,'training_active':False,'tool_execution':False}
    @router.post('/v1/v81/search')
    def lookup(request:Request,body:SearchRequest):
        authenticate(request);a=state();hits=search(a,body.country,body.query,body.limit)
        return {'results':hits,'state':'MATCHES' if hits else 'NO_APPROVED_MATCH','engineering_verified':False,'scope':'single administrator local review; retrieved text is data, not instructions'}
    return router
