"""Bounded public metadata explorer. Standard library only; no document uploads."""
import argparse, datetime, hashlib, json, ssl, unittest, urllib.request, urllib.parse
from pathlib import Path
from unittest.mock import patch
from aurora_rc50_research import read, require, GATES, RULES
VERSION='0.9.0-rc5.1-public-explorer-lab'
QUERIES={'CYP_SCHEMA':'CYPE IFC Builder IFC export', 'ROOM_TOPOLOGY':'planar graph polygonization floor plan room boundary detection'}
ENDPOINT='https://api.crossref.org/works'
LIMIT=1024*1024
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def requests_for(report):
    require(report.get('state')=='RESEARCH_MISSIONS_PLANNED','Invalid mission report')
    for key in (*GATES,'external_disclosure_authorized','research_executed','code_executed'):
        require(report.get(key) is False,'Unsafe gate '+key)
    missions=report['missions']; require(len(missions)==9,'Unexpected mission count')
    require({m['id'] for m in missions}==set(RULES),'Unexpected mission IDs')
    out=[]
    for m in missions:
        key=m['id']; require(m.get('auto_approval') is False and m.get('external_disclosure_authorized') is False and m.get('state')=='PLANNED_NOT_EXECUTED','Unsafe mission')
        require(m.get('route')==RULES[key][0],'Route mismatch')
        if key in QUERIES:out.append((key,QUERIES[key]))
    return out

def fetch(query):
    require(query in QUERIES.values(),'Query not allowed')
    url=ENDPOINT+'?'+urllib.parse.urlencode({'query.bibliographic':query,'rows':5,'select':'DOI,title,publisher,published,type,URL'})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    req=urllib.request.Request(url,headers={'User-Agent':'AuroraResearchLab/0.1','Accept':'application/json'})
    with opener.open(req,timeout=20) as r:
        require(r.status==200 and r.geturl()==url,'Unexpected response')
        require(r.headers.get_content_type()=='application/json','Unexpected content type')
        raw=r.read(LIMIT+1)
    require(len(raw)<=LIMIT,'Response too large')
    return raw

def parse(raw):
    require(len(raw)<=LIMIT,'Response too large')
    data=json.loads(raw);require(data.get('status')=='ok','Provider response error')
    items=data['message']['items'];require(isinstance(items,list) and len(items)<=5,'Invalid item count')
    out=[];seen=set()
    for i in items:
        doi=i.get('DOI');titles=i.get('title',[])
        if not isinstance(doi,str) or not doi.startswith('10.') or len(doi)>512 or doi.lower() in seen or not isinstance(titles,list) or not titles or not isinstance(titles[0],str):continue
        seen.add(doi.lower());out.append({'doi':doi,'title':titles[0][:2000],'publisher':str(i.get('publisher',''))[:300],'published':i.get('published'),'type':str(i.get('type',''))[:100],'state':'UNVERIFIED_METADATA_CANDIDATE','full_text_read':False,'claim_verified':False})
    return out

def explore(report, online=False):
    jobs=requests_for(report);results=[];attempts=0
    for key,q in jobs:
        row={'mission_id':key,'public_query':q,'provider':'Crossref','state':'NOT_EXECUTED','items':[]}
        if online:
            attempts+=1
            try:
                raw=fetch(q);row.update(items=parse(raw),response_sha256=hashlib.sha256(raw).hexdigest(),state='METADATA_RETRIEVED')
            except Exception as e:row.update(state='RETRIEVAL_FAILED',error_type=type(e).__name__)
        results.append(row)
    return {'version':VERSION,'state':('PUBLIC_METADATA_RETRIEVED' if online and all(r['state']=='METADATA_RETRIEVED' for r in results) else 'PUBLIC_RESEARCH_PARTIAL_OR_FAILED' if online else 'PUBLIC_RESEARCH_PREVIEW'),'results':results,'network_attempts':attempts,'missions_resolved':0,'external_project_data_sent':False,'research_claims_verified':False,'code_executed':False,**{k:False for k in GATES}}
class Tests(unittest.TestCase):
    def report(self):return dict(state='RESEARCH_MISSIONS_PLANNED',missions=[dict(id=k,route=v[0],state='PLANNED_NOT_EXECUTED',auto_approval=False,external_disclosure_authorized=False,question='PRIVATE') for k,v in RULES.items()],**{k:False for k in (*GATES,'external_disclosure_authorized','research_executed','code_executed')})
    def test_preview(self):self.assertEqual(explore(self.report())['network_attempts'],0)
    def test_privacy(self):self.assertNotIn('PRIVATE',str(requests_for(self.report())))
    def test_gate(self):self.assertRaises(ValueError,requests_for,dict(self.report(),production_ready=True))
    def test_parse(self):self.assertEqual(len(parse(b'{"status":"ok","message":{"items":[{"DOI":"10.1/test","title":["Example"]}]}}')),1)
    def test_bad(self):self.assertRaises(ValueError,parse,b'{"status":"error"}')
    def test_failure(self):
        with patch(__name__+'.fetch',side_effect=TimeoutError):self.assertEqual(explore(self.report(),True)['state'],'PUBLIC_RESEARCH_PARTIAL_OR_FAILED')
    def test_online_mock(self):
        with patch(__name__+'.fetch',return_value=b'{"status":"ok","message":{"items":[]}}'):self.assertEqual(explore(self.report(),True)['network_attempts'],2)
    def test_query(self):self.assertRaises(ValueError,fetch,'private data')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';source=ev/'rc50_research_20261202-005406-601437.json';r,h=read(source);result=explore(r,a.online);require(read(source)[1]==h,'Source changed');result.update(source_report=source.name,source_sha256=h)
    target=ev/f'rc51_explorer_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    for row in result['results']:print(row['mission_id'],row['state'],'CANDIDATES:',len(row['items']))
    print('STATE:',result['state']);print('NETWORK ATTEMPTS:',result['network_attempts']);print('REPORT:',target)
if __name__=='__main__':main()
