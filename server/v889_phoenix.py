
import time, threading, re
import httpx
from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
from typing import Literal
PRIMARY='qwen3:4b-instruct-2507-q4_K_M'
ALT='granite3.3:2b'
PINS={PRIMARY:'0edcdef34593eac1aa2be9c7d06c432dcf81945adca5eca2f27662c18f168ba0',ALT:'07bd1f170855'}
LOCK=threading.Lock()
FAIL={m:0 for m in PINS}; UNTIL={m:0.0 for m in PINS}
class Probe(BaseModel):
    mode:Literal['normal','simulate_primary_failure']='normal'

def inventory(client):
    r=client.get('/api/tags');r.raise_for_status()
    return {x['name']:x['digest'] for x in r.json()['models']}
def allowed(model,inv):
    d=inv.get(model,'');p=PINS[model]
    return isinstance(d,str) and bool(re.fullmatch('[a-f0-9]{64}',d)) and d.startswith(p)
def infer(client,model):
    r=client.post('/api/chat',json={'model':model,'stream':False,'keep_alive':0,'options':{'temperature':0,'num_ctx':2048,'num_predict':24},'messages':[{'role':'user','content':'Reply with exactly the single word AURORA, without punctuation.'}]});r.raise_for_status();d=r.json()
    return d.get('done_reason')=='stop' and d['message']['content'].strip()=='AURORA'
def recover(inv,call,simulate=False,clock=time.monotonic):
    attempts=[]
    for m in (PRIMARY,ALT):
        if not allowed(m,inv):attempts.append({'model':m,'state':'UNAUTHORIZED_OR_MISSING'});continue
        if UNTIL[m]>clock():attempts.append({'model':m,'state':'CIRCUIT_OPEN'});continue
        if simulate and m==PRIMARY:attempts.append({'model':m,'state':'SIMULATED_FAILURE'});continue
        try:ok=call(m)
        except (httpx.HTTPError,ValueError,TypeError,KeyError):ok=False
        if ok:
            FAIL[m]=0;UNTIL[m]=0
            attempts.append({'model':m,'state':'PASS'})
            return {'state':'PROBE_PASSED','model':m,'fallback_used':m!=PRIMARY,'attempts':attempts,'production_failover':False}
        FAIL[m]+=1
        if FAIL[m]>=2:UNTIL[m]=clock()+60
        attempts.append({'model':m,'state':'FAILED'})
    return {'state':'NO_VALID_ENGINE','model':None,'attempts':attempts,'production_failover':False}
def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/phoenix/status')
    def status(request:Request):
        authenticate(request)
        if not LOCK.acquire(False):raise HTTPException(503,'Phoenix busy')
        try:return {'version':'0.8.8.9-lab','production_failover':False,'models':list(PINS),'pin_policy':{PRIMARY:'full_digest',ALT:'digest_prefix_12_lab_only'},'failures':dict(FAIL),'circuit_open':{m:UNTIL[m]>time.monotonic() for m in PINS},'scope':'isolated fixed-response probe; no restart or production routing'}
        finally:LOCK.release()
    @router.post('/v1/phoenix/probe')
    def probe(request:Request,body:Probe):
        authenticate(request)
        if not LOCK.acquire(False):raise HTTPException(503,'Phoenix busy')
        try:
            with httpx.Client(base_url='http://127.0.0.1:11434',timeout=httpx.Timeout(45,connect=2),trust_env=False,follow_redirects=False) as c:
                try:inv=inventory(c)
                except (httpx.HTTPError,ValueError,TypeError,KeyError):raise HTTPException(503,'Local model service unavailable')
                result=recover(inv,lambda m:infer(c,m),body.mode=='simulate_primary_failure')
                result['simulated_primary_failure']=body.mode=='simulate_primary_failure'
                return result
        finally:LOCK.release()
    return router
