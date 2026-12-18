"""Bounded second-pass public search. No private query text or knowledge promotion."""
import argparse, datetime, hashlib, json, re, ssl, unittest, urllib.request, urllib.parse, time
from pathlib import Path
from unittest.mock import patch
from aurora_rc50_research import read, require, GATES
from aurora_rc51_explorer import NoRedirect, parse, LIMIT
JOBS=(('CYP_SCHEMA','CYPE IFC Builder export IFC','crossref'),('ROOM_TOPOLOGY','floor plan room segmentation vector drawings','crossref'),('ROOM_TOPOLOGY','polygonization planar graph face extraction','crossref'),('ROOM_TOPOLOGY','floorplan room boundary reconstruction CAD','crossref'))
OFFICIAL='https://info.cype.com/en/software/ifc-builder/'

def fetch(query):
    require(query in {j[1] for j in JOBS},'Query not allowed')
    url='https://api.crossref.org/works?'+urllib.parse.urlencode({'query.bibliographic':query,'rows':5,'select':'DOI,title,publisher,published,type,URL'})
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with op.open(urllib.request.Request(url,headers={'User-Agent':'AuroraResearchLab/0.1','Accept':'application/json'}),timeout=15) as r:
        require(r.status==200 and r.geturl()==url and r.headers.get_content_type()=='application/json','Unexpected response')
        raw=r.read(LIMIT+1)
    require(len(raw)<=LIMIT,'Response limit');return raw

def rank(mission,title):
    t=title.casefold()
    if mission=='CYP_SCHEMA':
        return 'TARGETED_CANDIDATE' if 'cype' in t and ('ifc' in t or 'builder' in t) else 'WEAK_OR_INDIRECT'
    domain=re.search(r'floor\s*plan|room\b|planar graph|cad\b|polygonization',t)
    method=re.search(r'segment|reconstruct|extract|polygoniz|detect|face traversal',t)
    return 'TARGETED_CANDIDATE' if domain and method else 'WEAK_OR_INDIRECT'

def run(r,online=False):
    require(r.get('state')=='METADATA_TRIAGE_COMPLETED' and r.get('claims_verified')==0,'Invalid triage')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    require({x['mission_id'] for x in r['results']}=={'CYP_SCHEMA','ROOM_TOPOLOGY'},'Unexpected missions')
    seen={};attempts=0;rows=[]
    for m,q,_ in JOBS:
        row=dict(mission=m,query=q,state='NOT_EXECUTED',items=0)
        if online:
            if attempts:time.sleep(1)
            attempts+=1
            try:
                raw=fetch(q);items=parse(raw);row.update(state='METADATA_RETRIEVED',items=len(items),response_sha256=hashlib.sha256(raw).hexdigest())
                for i in items:
                    if not re.fullmatch(r'10\.\d{4,9}/[^\s\x00-\x1f]+',i['doi']):continue
                    key=(m,i['doi'].casefold());entry=seen.setdefault(key,dict(i,mission=m,priority=rank(m,i['title']),queries=[]));entry['queries'].append(q)
            except Exception as e:row.update(state='RETRIEVAL_FAILED',error_type=type(e).__name__)
        rows.append(row)
    candidates=list(seen.values());return dict(version='0.9.0-rc5.2.1-search-lab',state='SEARCH_PREVIEW' if not online else 'SECOND_PASS_METADATA_COMPLETE' if all(x['state']=='METADATA_RETRIEVED' for x in rows) else 'SECOND_PASS_PARTIAL',queries=rows,candidates=candidates,targeted_count=sum(x['priority']=='TARGETED_CANDIDATE' for x in candidates),network_attempts=attempts,official_documentation_lead=dict(url=OFFICIAL,state='UNVERIFIED_NOT_FETCHED'),claims_verified=0,missions_resolved=0,external_project_data_sent=False,**{k:False for k in GATES})

class Tests(unittest.TestCase):
    def fixture(self):return dict(state='METADATA_TRIAGE_COMPLETED',claims_verified=0,results=[dict(mission_id=m) for m in ['CYP_SCHEMA','ROOM_TOPOLOGY']],**{k:False for k in GATES})
    def test_preview(self):self.assertEqual(run(self.fixture())['network_attempts'],0)
    def test_gate(self):self.assertRaises(ValueError,run,dict(self.fixture(),production_ready=True))
    def test_query(self):self.assertRaises(ValueError,fetch,'private data')
    def test_weak(self):self.assertEqual(rank('ROOM_TOPOLOGY','Meeting room floor plan'),'WEAK_OR_INDIRECT')
    def test_target(self):self.assertEqual(rank('ROOM_TOPOLOGY','Floor plan room segmentation'),'TARGETED_CANDIDATE')
    def test_cyp(self):self.assertEqual(rank('CYP_SCHEMA','IFC Export'),'WEAK_OR_INDIRECT')
    def test_mock(self):
        with patch(__name__+'.fetch',return_value=b'{"status":"ok","message":{"items":[{"DOI":"10.1234/test","title":["Floor plan room segmentation"]}]}}'),patch('time.sleep'):
            r=run(self.fixture(),True);self.assertEqual(r['network_attempts'],4);self.assertEqual(len(r['candidates']),2);self.assertEqual(r['claims_verified'],0)
    def test_failure(self):
        with patch(__name__+'.fetch',side_effect=TimeoutError),patch('time.sleep'):self.assertEqual(run(self.fixture(),True)['state'],'SECOND_PASS_PARTIAL')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';src=ev/'rc52_evidence_20261202-005716-377499.json';r,h=read(src);out=run(r,a.online);require(read(src)[1]==h,'Source changed');out.update(source_report=src.name,source_sha256=h)
    dest=ev/f'rc521_search_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for x in out['queries']:print(x['mission'],x['state'],x['items'])
    for x in out['candidates']:print(x['mission'],x['priority'],x['doi'],ascii(x['title']))
    print('STATE:',out['state']);print('NETWORK ATTEMPTS:',out['network_attempts']);print('TARGETED CANDIDATES:',out['targeted_count']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
