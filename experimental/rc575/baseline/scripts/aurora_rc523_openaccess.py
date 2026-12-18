"""RC5.2.3: OpenAlex access discovery only; no document downloads."""
import argparse, datetime, hashlib, json, ssl, time, unittest, urllib.request, urllib.parse
from pathlib import Path
from unittest.mock import patch
from aurora_rc50_research import read, require, GATES
from aurora_rc51_explorer import NoRedirect
from aurora_rc522_reader import ALLOWED
LIMIT=1048576

def fetch(doi):
    require(doi in ALLOWED,'DOI not allowed')
    url='https://api.openalex.org/works/https://doi.org/'+urllib.parse.quote(doi,safe='/')
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with op.open(urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'AuroraResearchLab/0.1'}),timeout=15) as r:
        require(r.status==200 and r.geturl()==url and r.headers.get_content_type()=='application/json','Unexpected response')
        raw=r.read(LIMIT+1)
    require(len(raw)<=LIMIT,'Response limit');return raw

def safe_url(value):
    if not isinstance(value,str) or len(value)>2048:return None
    try:
        p=urllib.parse.urlsplit(value)
        if p.scheme=='https' and p.hostname and not p.username and not p.password:return value
    except ValueError:pass
    return None

def parse(raw,doi):
    require(len(raw)<=LIMIT,'Response limit');d=json.loads(raw)
    require(d.get('doi','').casefold()=='https://doi.org/'+doi,'DOI mismatch')
    oa=d.get('open_access') or {}; locations=[]
    for loc in (d.get('locations') or [])[:30]:
        if loc.get('is_oa') is not True:continue
        license=loc.get('license');url=safe_url(loc.get('landing_page_url'));pdf=safe_url(loc.get('pdf_url'))
        if url or pdf:locations.append(dict(landing_page=url,pdf_url=pdf,license_declared=license if isinstance(license,str) else None,license_verified=False))
    return dict(state='OA_LOCATION_CANDIDATE' if locations else 'NO_OA_LOCATION_FOUND',provider='OpenAlex',provider_oa_status=oa.get('oa_status'),locations=locations,response_sha256=hashlib.sha256(raw).hexdigest(),full_text_read=False,claim_verified=False,reuse_authorized=False)

def run(r,online=False):
    require(r.get('state')=='SECOND_PASS_METADATA_COMPLETE' and type(r.get('claims_verified')) is int and r['claims_verified']==0,'Invalid source')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    dois=sorted({c['doi'].casefold() for c in r['candidates'] if c['mission']=='ROOM_TOPOLOGY' and c['doi'].casefold() in ALLOWED})
    require(bool(dois),'No allowed DOI');out=[];attempts=0
    for doi in dois:
        row=dict(doi=doi,state='NOT_EXECUTED',locations=[],full_text_read=False,claim_verified=False,reuse_authorized=False)
        if online:
            if attempts:time.sleep(1)
            attempts+=1
            try:row.update(parse(fetch(doi),doi))
            except Exception as e:row.update(state='RETRIEVAL_FAILED',error_type=type(e).__name__,http_status=getattr(e,'code',None))
        out.append(row)
    return dict(version='0.9.0-rc5.2.3-open-access-lab',state='OA_DISCOVERY_ATTEMPTED' if online else 'OA_DISCOVERY_PREVIEW',results=out,network_attempts=attempts,oa_candidates=sum(x['state']=='OA_LOCATION_CANDIDATE' for x in out),claims_verified=0,full_text_read=0,external_project_data_sent=False,**{k:False for k in GATES})

class Tests(unittest.TestCase):
    doi='10.1145/3588028.3603651'
    def fixture(self):return dict(state='SECOND_PASS_METADATA_COMPLETE',claims_verified=0,candidates=[dict(mission='ROOM_TOPOLOGY',doi=self.doi)],**{k:False for k in GATES})
    def payload(self,**kw):return json.dumps(dict(doi='https://doi.org/'+self.doi,**kw)).encode()
    def test_oa(self):
        x=parse(self.payload(locations=[dict(is_oa=True,pdf_url='https://example.org/a.pdf',license='cc-by')]),self.doi);self.assertEqual(x['state'],'OA_LOCATION_CANDIDATE');self.assertFalse(x['reuse_authorized'])
    def test_missing(self):self.assertEqual(parse(self.payload(),self.doi)['state'],'NO_OA_LOCATION_FOUND')
    def test_mismatch(self):self.assertRaises(ValueError,parse,self.payload(),'10.1/x')
    def test_url(self):self.assertIsNone(safe_url('file:///etc/passwd'));self.assertIsNone(safe_url('https://user@example.org/a'))
    def test_private(self):self.assertRaises(ValueError,fetch,'private')
    def test_gate(self):
        r=self.fixture();r['training_authorized']=True;self.assertRaises(ValueError,run,r)
    def test_preview(self):self.assertEqual(run(self.fixture())['network_attempts'],0)
    def test_failure(self):
        with patch(__name__+'.fetch',side_effect=TimeoutError):self.assertEqual(run(self.fixture(),True)['results'][0]['state'],'RETRIEVAL_FAILED')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';src=ev/'rc521_search_20261202-005857-773139.json';r,h=read(src);out=run(r,a.online);require(read(src)[1]==h,'Source changed');out.update(source_report=src.name,source_sha256=h)
    dest=ev/f'rc523_openaccess_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for x in out['results']:print(x['doi'],x['state'],'LOCATIONS:',len(x['locations']),'HTTP:',x.get('http_status','-'))
    print('STATE:',out['state']);print('NETWORK ATTEMPTS:',out['network_attempts']);print('OA CANDIDATES:',out['oa_candidates']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
