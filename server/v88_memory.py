
import hashlib, json, sqlite3, re, math, threading
from pathlib import Path
from datetime import datetime, timezone
from typing import Literal
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool
DB=Path(__file__).resolve().parent.parent/'knowledge'/'memory_v88.sqlite3'
MODEL='bge-m3:latest'
DIGEST='7907646426070047a77226ac3e684fbbe8410524f7b4a74d02837e43f2146bab'
LOCK=threading.Lock()
def now():return datetime.now(timezone.utc).isoformat()
def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=10)
    c.row_factory=sqlite3.Row
    c.execute('CREATE TABLE IF NOT EXISTS notes (id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL, source TEXT NOT NULL, scope TEXT NOT NULL, state TEXT NOT NULL, created TEXT NOT NULL, review TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS vectors (id TEXT PRIMARY KEY, digest TEXT NOT NULL, payload TEXT NOT NULL, checksum TEXT NOT NULL)')
    return c
class Note(BaseModel):
    title:str=Field(min_length=3,max_length=200)
    content:str=Field(min_length=10,max_length=3000)
    source:str=Field(min_length=3,max_length=500)
    scope:Literal['PT','FR','GLOBAL']='GLOBAL'
class Approval(BaseModel):
    id:str=Field(pattern='^[a-f0-9]{64}$')
    rights_confirmed:StrictBool
    privacy_reviewed:StrictBool
    factual_reviewed:StrictBool
    reviewer:str=Field(min_length=2,max_length=100)
    review_note:str=Field(min_length=10,max_length=500)
class Search(BaseModel):
    query:str=Field(min_length=3,max_length=500)
    scope:Literal['PT','FR','GLOBAL']='GLOBAL'
    limit:int=Field(default=3,ge=1,le=10)
    mode:Literal['semantic','lexical']='semantic'
def ident(n):
    return hashlib.sha256(json.dumps([n.title,n.content,n.source,n.scope],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def stage(n):
    k=ident(n)
    with connect() as c:
        c.execute('INSERT OR IGNORE INTO notes VALUES(?,?,?,?,?,?,?,NULL)',(k,n.title,n.content,n.source,n.scope,'QUARANTINED',now()))
        return {'id':k,'state':c.execute('SELECT state FROM notes WHERE id=?',(k,)).fetchone()[0]}
def approve(a):
    if not all((a.rights_confirmed,a.privacy_reviewed,a.factual_reviewed)) or not a.reviewer.strip() or not a.review_note.strip():raise HTTPException(400,'Explicit review required')
    with connect() as c:
        r=c.execute('SELECT * FROM notes WHERE id=?',(a.id,)).fetchone()
        if r is None:raise HTTPException(404,'Unknown record')
        if r['state']!='QUARANTINED':raise HTTPException(409,'Not quarantined')
        if ident(Note(title=r['title'],content=r['content'],source=r['source'],scope=r['scope']))!=a.id:raise HTTPException(409,'Integrity mismatch')
        c.execute('UPDATE notes SET state=?,review=? WHERE id=?',('APPROVED',json.dumps({'reviewer':a.reviewer,'note':a.review_note,'date':now(),'rights_confirmed':True,'privacy_reviewed':True,'factual_reviewed':True}),a.id))
    return {'id':a.id,'state':'APPROVED'}
def revoke(k):
    with connect() as c:
        if not c.execute('UPDATE notes SET state=? WHERE id=?',('REVOKED',k)).rowcount:raise HTTPException(404,'Unknown record')
        c.execute('DELETE FROM vectors WHERE id=?',(k,))
    return {'id':k,'state':'REVOKED'}
def eligible(scope):
    with connect() as c:
        rows=[dict(r) for r in c.execute("SELECT * FROM notes WHERE state='APPROVED' AND scope IN (?, 'GLOBAL') ORDER BY id LIMIT 501",(scope,))]
    if len(rows)>500:raise HTTPException(503,'Lab capacity exceeded')
    for r in rows:
        if ident(Note(title=r['title'],content=r['content'],source=r['source'],scope=r['scope']))!=r['id']:raise HTTPException(409,'Integrity mismatch')
    return rows
def tokens(s):return set(re.findall(r'\w+',s.casefold()))
def lexical(q,rows):
    t=tokens(q);return [len(t&tokens(r['title']+' '+r['content']))/max(1,len(t)) for r in rows]
def normalized(x):
    if not isinstance(x,list) or len(x)!=1024 or any(type(a) not in (int,float) or not math.isfinite(a) for a in x):raise ValueError('Invalid vector')
    norm=math.sqrt(sum(a*a for a in x))
    if not math.isfinite(norm) or not norm:raise ValueError('Invalid norm')
    return [a/norm for a in x]
def checksum(s):return hashlib.sha256(s.encode('utf-8')).hexdigest()
def semantic(q,rows):
    cached={}
    with connect() as db:
        db.execute("DELETE FROM vectors WHERE id NOT IN (SELECT id FROM notes WHERE state='APPROVED') OR digest!=?",(DIGEST,))
        for row in rows:
            v=db.execute('SELECT payload,checksum FROM vectors WHERE id=? AND digest=?',(row['id'],DIGEST)).fetchone()
            if v:
                if checksum(v[0])!=v[1]:raise ValueError('Cache integrity mismatch')
                cached[row['id']]=normalized(json.loads(v[0]))
    missing=[r for r in rows if r['id'] not in cached]
    with httpx.Client(base_url='http://127.0.0.1:11434',timeout=90,trust_env=False,follow_redirects=False) as c:
        r=c.get('/api/tags');r.raise_for_status()
        if not any(x.get('name')==MODEL and x.get('digest')==DIGEST for x in r.json()['models']):raise ValueError('Embedding digest mismatch')
        texts=[q]+[r['title']+'\n'+r['content'] for r in missing];vectors=[]
        for i in range(0,len(texts),8):
            batch=texts[i:i+8];r=c.post('/api/embed',json={'model':MODEL,'input':batch,'truncate':False,'keep_alive':'2m'});r.raise_for_status();v=r.json()['embeddings']
            if len(v)!=len(batch):raise ValueError('Invalid batch')
            vectors.extend(normalized(x) for x in v)
    with connect() as db:
        db.execute('BEGIN IMMEDIATE')
        for row,v in zip(missing,vectors[1:]):
            if not db.execute("SELECT 1 FROM notes WHERE id=? AND state='APPROVED'",(row['id'],)).fetchone():raise ValueError('Memory changed')
            payload=json.dumps(v,separators=(',',':'));db.execute('INSERT OR REPLACE INTO vectors VALUES(?,?,?,?)',(row['id'],DIGEST,payload,checksum(payload)));cached[row['id']]=v
    return [sum(a*b for a,b in zip(vectors[0],cached[r['id']])) for r in rows]
def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/v88/status')
    def status(request:Request):
        authenticate(request)
        with connect() as c:counts={r[0]:r[1] for r in c.execute('SELECT state,count(*) FROM notes GROUP BY state')}
        return {'version':'0.8.8.3-lab','persistent_vectors':True,'counts':counts,'manual_approval':True,'training_active':False,'automatic_ingestion':False,'automatic_prompt_injection':False,'embedding_model':MODEL,'scope':'Single administrator local memory'}
    @router.post('/v1/v88/stage')
    def add(request:Request,body:Note):
        authenticate(request);return stage(body)
    @router.post('/v1/v88/approve')
    def review(request:Request,body:Approval):
        authenticate(request);return approve(body)
    @router.post('/v1/v88/revoke/{key}')
    def remove(request:Request,key:str):
        authenticate(request);return revoke(key)
    @router.post('/v1/v88/search')
    def search(request:Request,body:Search):
        authenticate(request)
        if not LOCK.acquire(False):raise HTTPException(503,'Memory search busy')
        try:
            rows=eligible(body.scope)
            if not rows:return {'results':[],'mode':body.mode,'verified_claims':False}
            try:scores=semantic(body.query,rows) if body.mode=='semantic' else lexical(body.query,rows)
            except (httpx.HTTPError,ValueError,KeyError,TypeError):raise HTTPException(503,'Embedding unavailable or invalid; explicitly select lexical mode if needed')
            live={r['id'] for r in eligible(body.scope)}
            results=[{**r,'score':round(s,5)} for s,r in sorted(zip(scores,rows),key=lambda p:p[0],reverse=True) if r['id'] in live and s>0][:body.limit]
            return {'results':results,'mode':body.mode,'verified_claims':False,'score_is_probability':False}
        finally:LOCK.release()
    return router
