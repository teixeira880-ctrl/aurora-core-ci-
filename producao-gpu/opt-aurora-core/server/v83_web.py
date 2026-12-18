import html
import datetime, json, os, re, threading, time
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import Literal
LOCK=threading.Lock()
LAST=0.0
WIKI={lang:'https://'+lang+'.wikipedia.org/w/api.php' for lang in ('pt','fr','en')}
GITHUB='https://api.github.com/search/repositories'
class Query(BaseModel):
    query:str=Field(min_length=3,max_length=250)
    source:Literal['wikipedia','github','both']='wikipedia'
    language:Literal['pt','fr','en']='pt'
    limit:int=Field(default=3,ge=1,le=5)
    public_query_confirmed:Literal[True]
def get(client,url,params):
    if url not in {*WIKI.values(),GITHUB}:raise ValueError('Destination denied')
    start=time.monotonic(); buf=bytearray()
    with client.stream('GET',url,params=params) as r:
        r.raise_for_status()
        for chunk in r.iter_bytes(chunk_size=16384):
            if time.monotonic()-start>20:raise ValueError('Deadline exceeded')
            buf.extend(chunk)
            if len(buf)>1_500_000:raise ValueError('Response too large')
    data=json.loads(buf)
    if not isinstance(data,dict) or 'error' in data:raise ValueError('Invalid source response')
    return data
def wiki(client,q):
    data=get(client,WIKI[q.language],{'action':'query','list':'search','srsearch':q.query,'srnamespace':0,'srlimit':q.limit,'format':'json'})
    out=[]
    for r in data['query']['search'][:q.limit]:
        pid=int(r['pageid'])
        out.append({'source':'wikipedia','title':str(r['title'])[:300],'url':'https://'+q.language+'.wikipedia.org/wiki/Special:Redirect/page/'+str(pid),'updated_at':r.get('timestamp'),'extract':html.unescape(re.sub(r'<[^>]*>','',str(r.get('snippet',''))))[:1200],'content_type':'search_snippet','rights':'Wikipedia attribution and applicable CC BY-SA/GFDL terms; no automatic ingestion','verified':False})
    return out
def github(client,q):
    data=get(client,GITHUB,{'q':q.query+' is:public','per_page':q.limit})
    out=[]
    for r in data['items'][:q.limit]:
        name=r['full_name']; lic=r.get('license') or {}; spdx=lic.get('spdx_id')
        if r.get('private') is not False or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+',name):continue
        out.append({'source':'github','title':name,'url':'https://github.com/'+name,'description':str(r.get('description') or '')[:1000],'updated_at':r.get('updated_at'),'declared_license':spdx,'permissive_candidate':spdx in ('MIT','Apache-2.0','BSD-2-Clause','BSD-3-Clause'),'content_type':'repository_metadata','verified':False})
    return out
def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/v83/status')
    def status(request:Request):
        authenticate(request)
        return {'version':'0.8.3.1-lab','sources':['wikipedia','github'],'languages':list(WIKI),'arbitrary_url_fetch':False,'general_web_index':False,'training_active':False,'automatic_ingestion':False,'llm_required':False}
    @router.post('/v1/v83/research')
    def research(request:Request,body:Query):
        global LAST
        authenticate(request)
        if not LOCK.acquire(False):raise HTTPException(503,'Research busy')
        try:
            if time.monotonic()-LAST<6:raise HTTPException(429,'Research cooldown',headers={'Retry-After':'6'})
            LAST=time.monotonic(); results=[]; errors=[]; diagnostics={}
            contact=os.getenv('AURORA_RESEARCH_CONTACT','').strip()
            ua='AuroraResearch/0.8.3.1 (local research pilot'+('; '+contact if contact and len(contact)<200 and contact.isascii() and contact.isprintable() else '')+')'
            with httpx.Client(timeout=httpx.Timeout(12,connect=5),follow_redirects=False,trust_env=False,headers={'User-Agent':ua,'Accept':'application/json'}) as client:
                for name,fn in [('wikipedia',wiki),('github',github)]:
                    if body.source not in (name,'both'):continue
                    try:results.extend(fn(client,body))
                    except (httpx.HTTPError,ValueError,TypeError,KeyError,IndexError) as exc:
                        errors.append(name)
                        diagnostics[name]={'error_type':type(exc).__name__}
                        if isinstance(exc,httpx.HTTPStatusError):diagnostics[name]['http_status']=exc.response.status_code
            return {'state':'PARTIAL' if errors and results else 'UNAVAILABLE' if errors else 'OK','results':results,'unavailable_sources':errors,'diagnostics':diagnostics,'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'verified_claims':False,'scope':'untrusted public extracts and metadata only; no code execution or ingestion'}
        finally:LOCK.release()
    return router
