import datetime, re, threading, time, json
from urllib.parse import quote
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from typing import Literal
LOCK=threading.Lock()
LAST=0.0
SOURCES={'crossref':'https://api.crossref.org/works','europe_pmc':'https://www.ebi.ac.uk/europepmc/webservices/rest/search'}
class ResearchRequest(BaseModel):
    query:str=Field(min_length=3,max_length=250)
    source:Literal['crossref','europe_pmc','both']='crossref'
    limit:int=Field(default=5,ge=1,le=10)
    public_query_confirmed:Literal[True]
def text(v):
    return str(v or '')[:1000]
def parse(source,data,limit):
    rows=data['message']['items'] if source=='crossref' else data['resultList']['result']
    out=[]
    for r in rows[:limit]:
        if source=='crossref':
            title=(r.get('title') or [''])[0]; date=(r.get('published') or {}).get('date-parts',[]); year=date[0][0] if date and date[0] else None
        else:
            title=r.get('title'); year=r.get('pubYear')
        doi=text(r.get('DOI') if source=='crossref' else r.get('doi'))
        url='https://doi.org/'+quote(doi,safe='/') if re.fullmatch(r'10\.\d{4,9}/[^\s]+',doi) else None
        out.append({'source':source,'title':text(title),'year':year,'doi':doi or None,'url':url,'verification':'metadata_only'})
    return out
def retrieve(client,source,query,limit):
    params={'query.bibliographic':query,'rows':limit,'select':'DOI,title,published'} if source=='crossref' else {'query':query,'format':'json','pageSize':limit,'resultType':'lite'}
    with client.stream('GET',SOURCES[source],params=params) as response:
        response.raise_for_status(); buf=bytearray()
        for chunk in response.iter_bytes():
            buf.extend(chunk)
            if len(buf)>2_000_000:raise ValueError('Response too large')
        return parse(source,json.loads(buf),limit)
def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/v82/status')
    def status(request:Request):
        authenticate(request)
        return {'version':'0.8.2-lab','sources':list(SOURCES),'external_public_queries':True,'general_web_search':False,'training_active':False,'automatic_ingestion':False,'llm_required':False}
    @router.post('/v1/v82/research')
    def research(request:Request,body:ResearchRequest):
        global LAST
        authenticate(request)
        if not LOCK.acquire(blocking=False):raise HTTPException(503,'Research busy')
        try:
            if time.monotonic()-LAST<2:raise HTTPException(429,'Research cooldown',headers={'Retry-After':'2'})
            LAST=time.monotonic(); results=[]; errors=[]
            with httpx.Client(timeout=httpx.Timeout(15,connect=5),follow_redirects=False,trust_env=False,headers={'User-Agent':'AuroraResearch/0.8.2','Accept':'application/json'}) as client:
                for source in SOURCES if body.source=='both' else [body.source]:
                    try:results.extend(retrieve(client,source,body.query,body.limit))
                    except (httpx.HTTPError,ValueError,KeyError,TypeError,IndexError):errors.append(source)
            return {'state':'PARTIAL' if errors and results else 'UNAVAILABLE' if errors else 'OK','results':results,'unavailable_sources':errors,'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'verified_claims':False,'scope':'public bibliographic metadata only; not full text or engineering verification'}
        finally:LOCK.release()
    return router
