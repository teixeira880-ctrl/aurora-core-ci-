"""RC5.2.2: bounded abstract retrieval, not scientific verification."""
import argparse, datetime, hashlib, json, re, ssl, time, unittest, urllib.request, urllib.parse
from pathlib import Path
from html.parser import HTMLParser
from unittest.mock import patch
from aurora_rc50_research import read, require, GATES
from aurora_rc51_explorer import NoRedirect
ALLOWED={'10.1109/access.2023.3288598','10.1145/3588028.3603651','10.1109/iros60139.2025.11247056','10.3390/app10082817'}
LIMIT=1048576
class Text(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[]
    def handle_data(self,d):self.parts.append(d)
def classify(title,doi):
    t=title.casefold()
    if re.search(r'attack detection|graph routing|chromatic number',t):return 'DOMAIN_MISMATCH'
    if re.search(r'/mm\d+$',doi) or 'supplement' in t or '_supp' in t:return 'SUPPLEMENT_REVIEW'
    if doi in ALLOWED and re.search(r'floor\s*plan',t):return 'ABSTRACT_CANDIDATE'
    return 'DEFERRED'
def fetch(doi):
    require(doi in ALLOWED,'DOI not allowed')
    url='https://api.crossref.org/works/'+urllib.parse.quote(doi,safe='/')
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with op.open(urllib.request.Request(url,headers={'Accept':'application/json','User-Agent':'AuroraResearchLab/0.1'}),timeout=15) as r:
        require(r.status==200 and r.geturl()==url and r.headers.get_content_type()=='application/json','Unexpected response')
        raw=r.read(LIMIT+1)
    require(len(raw)<=LIMIT,'Response limit');return raw
def parse(raw,doi):
    require(len(raw)<=LIMIT,'Response limit');d=json.loads(raw);require(d.get('status')=='ok','Provider error');m=d['message'];require(m.get('DOI','').casefold()==doi,'DOI mismatch')
    a=m.get('abstract');p=Text()
    if isinstance(a,str):p.feed(a[:100000]);p.close()
    abstract=' '.join(' '.join(p.parts).split())
    # Only retain a fingerprint and length; no automatic reuse of licensed text.
    return dict(state='ABSTRACT_AVAILABLE_UNVERIFIED' if abstract else 'ABSTRACT_NOT_AVAILABLE',abstract_chars=len(abstract),abstract_sha256=hashlib.sha256(abstract.encode()).hexdigest() if abstract else None,response_sha256=hashlib.sha256(raw).hexdigest(),full_text_read=False,claim_verified=False,license_declared=bool(m.get('license')))
def run(r,online=False):
    require(r.get('state')=='SECOND_PASS_METADATA_COMPLETE' and type(r.get('claims_verified')) is int and r['claims_verified']==0,'Invalid source')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    out=[];seen=set();attempts=0
    for c in r['candidates']:
        doi=c['doi'].casefold();key=(c['mission'],doi);require(key not in seen,'Duplicate');seen.add(key)
        status=classify(c['title'],doi) if c['mission']=='ROOM_TOPOLOGY' else 'OFFICIAL_DOCUMENTATION_REQUIRED'
        row=dict(mission=c['mission'],doi=doi,title=c['title'],classification=status,state='NOT_EXECUTED',full_text_read=False,claim_verified=False)
        if online and status=='ABSTRACT_CANDIDATE':
            if attempts:time.sleep(1)
            attempts+=1
            try:row.update(parse(fetch(doi),doi))
            except Exception as e:row.update(state='RETRIEVAL_FAILED',error_type=type(e).__name__)
        out.append(row)
    return dict(version='0.9.0-rc5.2.2-abstract-lab',state='ABSTRACT_DISCOVERY_COMPLETED' if online else 'ABSTRACT_DISCOVERY_PREVIEW',results=out,network_attempts=attempts,claims_verified=0,full_text_read=0,missions_resolved=0,external_project_data_sent=False,**{k:False for k in GATES})
class Tests(unittest.TestCase):
    def test_domain(self):self.assertEqual(classify('Face the Enemy: Attack Detection for Planar Graph Routing','10.1/x'),'DOMAIN_MISMATCH')
    def test_supp(self):self.assertEqual(classify('Floorplan reconstruction','10.1/x/mm1'),'SUPPLEMENT_REVIEW')
    def test_allowed(self):self.assertEqual(classify('Floorplan reconstruction','10.1145/3588028.3603651'),'ABSTRACT_CANDIDATE')
    def test_private(self):self.assertRaises(ValueError,fetch,'private')
    def test_abstract(self):
        r=parse(b'{"status":"ok","message":{"DOI":"10.1/x","abstract":"<p>Some text</p>"}}','10.1/x');self.assertEqual(r['abstract_chars'],9);self.assertFalse(r['claim_verified'])
    def test_missing(self):self.assertEqual(parse(b'{"status":"ok","message":{"DOI":"10.1/x"}}','10.1/x')['state'],'ABSTRACT_NOT_AVAILABLE')
    def test_mismatch(self):self.assertRaises(ValueError,parse,b'{"status":"ok","message":{"DOI":"10.1/x"}}','10.1/y')
    def test_gate(self):self.assertRaises(ValueError,run,{'state':'SECOND_PASS_METADATA_COMPLETE','claims_verified':0})
    def test_online(self):
        r=dict(state='SECOND_PASS_METADATA_COMPLETE',claims_verified=0,candidates=[dict(mission='ROOM_TOPOLOGY',doi='10.1145/3588028.3603651',title='Floorplan reconstruction')],**{k:False for k in GATES})
        self.assertEqual(run(r)['network_attempts'],0)
        with patch(__name__+'.fetch',side_effect=TimeoutError):self.assertEqual(run(r,True)['results'][0]['state'],'RETRIEVAL_FAILED')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';src=ev/'rc521_search_20261202-005857-773139.json';r,h=read(src);out=run(r,a.online);require(read(src)[1]==h,'Source changed');out.update(source_report=src.name,source_sha256=h)
    dest=ev/f'rc522_reader_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for x in out['results']:print(x['classification'],x['state'],x['doi'],x.get('abstract_chars',0))
    print('STATE:',out['state']);print('NETWORK ATTEMPTS:',out['network_attempts']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
