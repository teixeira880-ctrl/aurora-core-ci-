"""Bounded execution of local research plans. No arbitrary URLs or code execution."""
import argparse, datetime, json, ssl, time, unittest, urllib.request, urllib.parse
from pathlib import Path
from unittest.mock import patch
from aurora_rc50_research import read, require, GATES, digest
from aurora_rc525_agent import CATALOG, MODEL, validate
from aurora_rc51_explorer import NoRedirect, parse, LIMIT

# Only public, fixed queries. Official documentation is a separate review task.
QUERIES={('CYP_SCHEMA','schema'):'CYPE CYP file format specification IFC Builder',('CYP_SCHEMA','exchange'):'CYPE IFC Builder IFC export mapping',('ROOM_TOPOLOGY','faces'):'planar subdivision bounded face enumeration algorithm',('ROOM_TOPOLOGY','polygon'):'polygonization CAD linework room boundaries',('ROOM_TOPOLOGY','doors'):'architectural vector floor plan room segmentation door openings',('ROOM_TOPOLOGY','benchmark'):'floor plan vector room topology benchmark'}
OFFICIAL='https://info.cype.com/en/software/ifc-builder/'

def jobs(r):
    require(r.get('state')=='LOCAL_PLANS_ACCEPTED' and r.get('model')==MODEL,'Invalid plan checkpoint')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    for k in ('claims_verified','missions_resolved','external_network_calls'):require(type(r.get(k)) is int and r[k]==0,'Unsafe counter '+k)
    rows=r['results'];require(isinstance(rows,list) and len(rows)==len(CATALOG),'Invalid mission count')
    require({x['mission'] for x in rows}==set(CATALOG),'Invalid missions')
    out=[]
    for row in rows:
        m=row['mission'];require(row['state']=='LOCAL_PLAN_ACCEPTED','Plan not accepted')
        a=validate(m,json.dumps({'actions':[x['id'] for x in row['actions']]}))
        require(a==row['actions'],'Action metadata mismatch')
        for x in a:
            key=(m,x['id']);out.append(key)
    return out

def fetch(key):
    require(key in QUERIES,'Unauthorized query')
    url='https://api.crossref.org/works?'+urllib.parse.urlencode({'query.bibliographic':QUERIES[key],'rows':5,'select':'DOI,title,publisher,published,type,URL'})
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with op.open(urllib.request.Request(url,headers={'User-Agent':'AuroraResearchLab/0.1','Accept':'application/json'}),timeout=15) as r:
        require(r.status==200 and r.geturl()==url and r.headers.get_content_type()=='application/json','Unexpected response')
        raw=r.read(LIMIT+1)
    require(len(raw)<=LIMIT,'Response limit');return raw

def run(r,online=False):
    work=jobs(r);rows=[];attempts=0
    for m,a in work:
        key=(m,a);row=dict(mission=m,action=a,state='NOT_EXECUTED',items=[])
        if key==('CYP_SCHEMA','official'):
            row.update(state='OFFICIAL_DOCUMENT_REVIEW_REQUIRED',url_candidate=OFFICIAL)
        elif online:
            if attempts:time.sleep(1)
            attempts+=1
            try:
                raw=fetch(key);row.update(state='METADATA_RETRIEVED',items=parse(raw),response_sha256=digest(raw))
            except Exception as e:row.update(state='RETRIEVAL_FAILED',error_type=type(e).__name__)
        rows.append(row)
    return dict(version='0.9.0-rc5.2.6-executor-lab',state='RESEARCH_EXECUTION_ATTEMPTED' if online else 'RESEARCH_EXECUTION_PREVIEW',results=rows,network_attempts=attempts,claims_verified=0,missions_resolved=0,external_project_data_sent=False,code_executed=False,**{k:False for k in GATES})

class Tests(unittest.TestCase):
    def fixture(self):
        return dict(state='LOCAL_PLANS_ACCEPTED',model=MODEL,claims_verified=0,missions_resolved=0,external_network_calls=0,results=[dict(mission=m,state='LOCAL_PLAN_ACCEPTED',actions=validate(m,json.dumps({'actions':a}))) for m,a in [('CYP_SCHEMA',['official','schema']),('ROOM_TOPOLOGY',['polygon','doors'])]],**{k:False for k in GATES})
    def test_preview(self):self.assertEqual(run(self.fixture())['network_attempts'],0)
    def test_gate(self):self.assertRaises(ValueError,run,dict(self.fixture(),training_authorized=True))
    def test_counter(self):self.assertRaises(ValueError,run,dict(self.fixture(),claims_verified=False))
    def test_private(self):
        r=self.fixture();r['results'][0]['actions'][0]['public_topic']='PRIVATE';self.assertRaises(ValueError,run,r)
    def test_unknown(self):self.assertRaises(ValueError,fetch,('CYP_SCHEMA','evil'))
    def test_duplicate(self):
        r=self.fixture();r['results'][0]['actions'][1]=r['results'][0]['actions'][0];self.assertRaises(ValueError,run,r)
    def test_online(self):
        with patch(__name__+'.fetch',return_value=b'{"status":"ok","message":{"items":[]}}') as f,patch('time.sleep'):
            r=run(self.fixture(),True);self.assertEqual(f.call_count,3);self.assertEqual(r['claims_verified'],0);self.assertEqual(r['results'][0]['state'],'OFFICIAL_DOCUMENT_REVIEW_REQUIRED')
    def test_failure(self):
        with patch(__name__+'.fetch',side_effect=TimeoutError),patch('time.sleep'):
            r=run(self.fixture(),True);self.assertEqual(sum(x['state']=='RETRIEVAL_FAILED' for x in r['results']),3)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';src=ev/'rc525_agent_20261202-010627-097395.json';r,h=read(src)
    prior=ev/'rc524_crossverify_20261202-010446-409841.json';require(r.get('source_report')==prior.name and read(prior)[1]==r.get('source_sha256'),'Prior checkpoint mismatch')
    out=run(r,a.online);require(read(src)[1]==h and read(prior)[1]==r['source_sha256'],'Source changed');out.update(source_report=src.name,source_sha256=h)
    dest=ev/f'rc526_executor_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for x in out['results']:print(x['mission'],x['action'],x['state'],'CANDIDATES:',len(x['items']))
    print('STATE:',out['state']);print('NETWORK ATTEMPTS:',out['network_attempts']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
