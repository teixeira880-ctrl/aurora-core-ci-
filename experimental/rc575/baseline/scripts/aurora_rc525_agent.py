"""Local research planner; model chooses public catalog actions, never sends web requests."""
import argparse, datetime, json, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch
from aurora_rc50_research import read, require, GATES, digest
MODEL='qwen3:4b-instruct-2507-q4_K_M'
CATALOG={
'CYP_SCHEMA':{'official':'Consult official CYPE IFC Builder documentation on IFC export','schema':'Seek public format specification for CYPE CYP files','exchange':'Compare documented IFC exchange workflows'},
'ROOM_TOPOLOGY':{'faces':'Planar subdivision bounded face enumeration algorithm','polygon':'Polygonization of noded CAD linework room boundaries','doors':'Architectural vector floor plan room segmentation door openings','benchmark':'Synthetic floor plan topology validation benchmark'}}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None

def prompt(m):
    return 'Choose two distinct research action IDs for this public topic: '+m+'. Options: '+json.dumps(CATALOG[m])+'. Prefer direct evidence and practical validation. Return only JSON object {"actions":["id1","id2"]}. No other keys.'
def validate(m,raw):
    require(isinstance(raw,str) and len(raw)<=4096,'Invalid output length')
    def pairs(xs):
        d={}
        for k,v in xs:
            require(k not in d,'Duplicate JSON key');d[k]=v
        return d
    r=json.loads(raw,object_pairs_hook=pairs)
    require(isinstance(r,dict) and set(r)=={'actions'},'Unexpected output schema')
    a=r['actions'];require(isinstance(a,list) and len(a)==2 and all(isinstance(x,str) and x in CATALOG[m] for x in a) and len(set(a))==2,'Invalid action selection')
    return [dict(id=x,public_topic=CATALOG[m][x],state='PROPOSED_NOT_EXECUTED') for x in a]
def local(m):
    url='http://127.0.0.1:11434/api/generate'
    data=json.dumps(dict(model=MODEL,prompt=prompt(m),stream=False,format='json',options=dict(temperature=0,num_predict=128,num_ctx=2048))).encode()
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with op.open(urllib.request.Request(url,data=data,headers={'Content-Type':'application/json'}),timeout=120) as r:
        require(r.status==200 and r.geturl()==url,'Unexpected local response');b=r.read(1024*1024+1)
    require(len(b)<=1024*1024,'Response limit');v=json.loads(b);require(v.get('done') is True and v.get('model')==MODEL,'Model identity or completion mismatch');return v['response']
def run(r,live=False):
    require(r.get('state')=='BIBLIOGRAPHIC_CROSSCHECK_COMPLETED' and type(r.get('claims_verified')) is int and r['claims_verified']==0,'Invalid checkpoint')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    rows=[]
    for m in CATALOG:
        row=dict(mission=m,state='NOT_EXECUTED',actions=[])
        if live:
            try:
                raw=local(m);row.update(actions=validate(m,raw),state='LOCAL_PLAN_ACCEPTED',response_sha256=digest(raw.encode()))
            except Exception as e:row.update(state='LOCAL_PLAN_BLOCKED',error_type=type(e).__name__)
        rows.append(row)
    return dict(version='0.9.0-rc5.2.5-local-agent-lab',state='LOCAL_RESEARCH_PREVIEW' if not live else 'LOCAL_PLANS_ACCEPTED' if all(x['state']=='LOCAL_PLAN_ACCEPTED' for x in rows) else 'LOCAL_PLANS_PARTIAL_OR_BLOCKED',model=MODEL,results=rows,local_attempts=len(rows) if live else 0,external_network_calls=0,claims_verified=0,missions_resolved=0,**{k:False for k in GATES})
class Tests(unittest.TestCase):
    def fixture(self):return dict(state='BIBLIOGRAPHIC_CROSSCHECK_COMPLETED',claims_verified=0,**{k:False for k in GATES})
    def test_valid(self):self.assertEqual(len(validate('CYP_SCHEMA','{"actions":["official","schema"]}')),2)
    def test_invalid(self):self.assertRaises(ValueError,validate,'CYP_SCHEMA','{"actions":["secret","schema"]}')
    def test_duplicate(self):self.assertRaises(ValueError,validate,'CYP_SCHEMA','{"actions":["schema","schema"]}')
    def test_keys(self):self.assertRaises(ValueError,validate,'CYP_SCHEMA','{"actions":[],"url":"https://example.org"}')
    def test_gate(self):self.assertRaises(ValueError,run,dict(self.fixture(),training_authorized=True))
    def test_preview(self):self.assertEqual(run(self.fixture())['local_attempts'],0)
    def test_private(self):self.assertNotIn('secret',prompt('ROOM_TOPOLOGY'))
    def test_live(self):
        with patch(__name__+'.local',side_effect=['{"actions":["official","schema"]}','{"actions":["faces","polygon"]}']):self.assertEqual(run(self.fixture(),True)['state'],'LOCAL_PLANS_ACCEPTED')
    def test_failure(self):
        with patch(__name__+'.local',side_effect=TimeoutError):self.assertEqual(run(self.fixture(),True)['state'],'LOCAL_PLANS_PARTIAL_OR_BLOCKED')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');p.add_argument('--local',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';src=ev/'rc524_crossverify_20261202-010446-409841.json';r,h=read(src);out=run(r,a.local);require(read(src)[1]==h,'Source changed');out.update(source_report=src.name,source_sha256=h)
    dest=ev/f'rc525_agent_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for row in out['results']:
        print(row['mission'],row['state']);print('ACTIONS:',[x['id'] for x in row['actions']])
    print('STATE:',out['state']);print('EXTERNAL NETWORK CALLS: 0');print('REPORT:',dest)
if __name__=='__main__':main()
