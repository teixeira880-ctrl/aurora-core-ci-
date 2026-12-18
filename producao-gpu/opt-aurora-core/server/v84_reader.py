import datetime, hashlib, os, re, threading, time
from html.parser import HTMLParser
from urllib.parse import urlsplit
from typing import Literal
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
HOSTS=frozenset(('docs.python.org','www.w3.org','www.rfc-editor.org','www.ietf.org'))
LOCK=threading.Lock()
LAST=0.0
MAX_BYTES=1_000_000
MAX_TEXT=16000
class ReadRequest(BaseModel):
    url:str=Field(min_length=10,max_length=1500)
    public_url_confirmed:Literal[True]
def validate(url):
    u=urlsplit(url)
    if u.scheme!='https' or u.netloc not in HOSTS or u.query or u.fragment or '\\' in url or any(ord(c)<33 for c in url):
        raise ValueError('Only exact approved HTTPS hosts, without query or fragment')
    if not u.path.startswith('/') or '%' in u.path or any(p in ('.','..') for p in u.path.split('/')):raise ValueError('Invalid path')
    return url
class Extract(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True);self.hidden=[];self.parts=[];self.title=[];self.in_title=False
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript','svg','iframe','nav','footer','header','template','aside','form'):self.hidden.append(tag)
        if tag=='title':self.in_title=True
        if tag in ('p','div','h1','h2','h3','li','pre','br','tr','section','article'):self.parts.append('\n')
    def handle_endtag(self,tag):
        if tag in self.hidden:
            self.hidden=self.hidden[:len(self.hidden)-1-self.hidden[::-1].index(tag)]
        if tag=='title':self.in_title=False
        if tag in ('p','div','li','pre','section','article','tr'):self.parts.append('\n')
    def handle_data(self,data):
        if self.in_title:self.title.append(data)
        elif not self.hidden:self.parts.append(data)
def extract(raw,kind,encoding='utf-8'):
    text=raw.decode(encoding or 'utf-8',errors='replace')
    title=''
    if kind=='text/html':
        p=Extract();p.feed(text);p.close();title=' '.join(p.title).strip()[:300];text=''.join(p.parts)
    text='\n'.join(x for line in text.splitlines() if (x:=re.sub(r'\s+',' ',line).strip()))
    return title,text[:MAX_TEXT],len(text)>MAX_TEXT

def fetch(client,url):
    validate(url);started=time.monotonic();buf=bytearray()
    with client.stream('GET',url) as r:
        r.raise_for_status()
        kind=r.headers.get('content-type','').split(';')[0].strip().lower()
        if kind not in ('text/html','text/plain'):raise ValueError('Unsupported media type')
        if r.headers.get('content-encoding','identity').lower()!='identity':raise ValueError('Compressed response refused')
        if int(r.headers.get('content-length','0'))>MAX_BYTES:raise ValueError('Response too large')
        encoding=r.encoding or 'utf-8'
        for chunk in r.iter_raw(chunk_size=8192):
            if time.monotonic()-started>25:raise ValueError('Read deadline exceeded')
            buf.extend(chunk)
            if len(buf)>MAX_BYTES:raise ValueError('Response too large')
    title,text,truncated=extract(bytes(buf),kind,encoding)
    return {'url':url,'title':title,'text':text,'truncated':truncated,'content_type':kind,'sha256':hashlib.sha256(buf).hexdigest(),'bytes':len(buf),'retrieved_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'verified_claims':False,'rights':'Not assessed; no automatic ingestion','scope':'Untrusted public text; no execution or training'}
def routes(authenticate):
    router=APIRouter()
    @router.get('/v1/v84/status')
    def status(request:Request):
        authenticate(request)
        return {'version':'0.8.4-lab','allowed_hosts':sorted(HOSTS),'formats':['text/html','text/plain'],'max_bytes':MAX_BYTES,'max_text_chars':MAX_TEXT,'redirects':False,'arbitrary_url_fetch':False,'pdf':False,'training_active':False,'automatic_ingestion':False}
    @router.post('/v1/v84/read')
    def read(request:Request,body:ReadRequest):
        global LAST
        authenticate(request)
        try:validate(body.url)
        except ValueError as e:raise HTTPException(400,str(e))
        if not LOCK.acquire(False):raise HTTPException(503,'Reader busy')
        try:
            if time.monotonic()-LAST<6:raise HTTPException(429,'Reader cooldown',headers={'Retry-After':'6'})
            LAST=time.monotonic()
            contact=os.getenv('AURORA_RESEARCH_CONTACT','').strip()
            ua='AuroraResearch/0.8.4'+(' ('+contact+')' if contact and len(contact)<200 and contact.isascii() and contact.isprintable() else '')
            with httpx.Client(timeout=httpx.Timeout(10,connect=5),follow_redirects=False,trust_env=False,headers={'User-Agent':ua,'Accept':'text/html,text/plain','Accept-Encoding':'identity'}) as client:
                try:return {'state':'OK',**fetch(client,body.url)}
                except httpx.HTTPStatusError as e:return {'state':'UNAVAILABLE','http_status':e.response.status_code,'verified_claims':False}
                except (httpx.HTTPError,ValueError,LookupError) as e:return {'state':'UNAVAILABLE','error_type':type(e).__name__,'verified_claims':False}
        finally:LOCK.release()
    return router
