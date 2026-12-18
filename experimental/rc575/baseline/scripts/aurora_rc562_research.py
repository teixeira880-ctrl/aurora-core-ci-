"""RC5.6.2: opt-in, allowlisted public metadata search; no knowledge promotion."""
import argparse, hashlib, json, unittest, time, urllib.parse, urllib.request, ssl
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
from aurora_rc561_gaps import classify, examples, FLAGS, CATALOG
from aurora_rc51_explorer import NoRedirect, parse, LIMIT
QUERIES={'transient_diffusion':('one dimensional transient diffusion analytical solution boundary conditions','diffusion equation numerical verification manufactured solutions')}
def plan(p):
    r=classify(p)
    q=QUERIES.get(r['kind'],()) if r['state']=='CAPABILITY_GAP_CANDIDATE' else ()
    return {'state':'PUBLIC_METADATA_PLAN' if q else 'LOCAL_REVIEW_REQUIRED','queries':list(q),'claims_verified':0,**FLAGS}
def fetch(q):
    if q not in {x for qs in QUERIES.values() for x in qs}:raise ValueError('query not allowed')
    url='https://api.crossref.org/works?'+urllib.parse.urlencode({'query.bibliographic':q,'rows':5,'select':'DOI,title,publisher,published,type,URL'})
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with op.open(urllib.request.Request(url,headers={'User-Agent':'AuroraResearchLab/0.1','Accept':'application/json'}),timeout=15) as r:
        if r.status!=200 or r.geturl()!=url or r.headers.get_content_type()!='application/json':raise ValueError('response')
        raw=r.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError('response budget')
    return raw
def run(p,online=False):
    pl=plan(p);rows=[];candidates={};attempts=0
    for q in pl['queries']:
        row={'query':q,'state':'NOT_EXECUTED'}
        if online:
            if attempts:time.sleep(1)
            attempts+=1
            try:
                raw=fetch(q);items=parse(raw)[:5];row.update(state='METADATA_RETRIEVED',response_sha256=hashlib.sha256(raw).hexdigest(),items=len(items))
                for item in items:
                    key=item['doi'].casefold();candidates.setdefault(key,{**item,'state':'UNVERIFIED_METADATA'})
            except Exception as e:row.update(state='RETRIEVAL_FAILED',error_type=type(e).__name__)
        rows.append(row)
    return dict(state='RESEARCH_PREVIEW' if not online else 'METADATA_RETRIEVAL_COMPLETE' if rows and all(r['state']=='METADATA_RETRIEVED' for r in rows) else 'RESEARCH_PARTIAL_OR_BLOCKED',queries=rows,candidates=list(candidates.values()),network_attempts=attempts,claims_verified=0,approved_engines=0,**FLAGS)
class Tests(unittest.TestCase):
    def test_plan(self):self.assertEqual(len(plan(examples()[3])['queries']),2)
    def test_real(self):self.assertEqual(plan(examples()[4])['queries'],[])
    def test_existing(self):self.assertEqual(plan(examples()[0])['queries'],[])
    def test_unknown(self):self.assertEqual(plan(dict(examples()[3],kind='private_unknown'))['queries'],[])
    def test_private(self):self.assertNotIn('secret',str(plan(dict(examples()[3],inputs={'private':'secret'}))))
    def test_preview(self):self.assertEqual(run(examples()[3])['network_attempts'],0)
    def test_query(self):self.assertRaises(ValueError,fetch,'private')
    def test_mock(self):
        with patch(__name__+'.fetch',return_value=b'{"status":"ok","message":{"items":[{"DOI":"10.1234/test","title":["Diffusion"]}]}}'),patch('time.sleep'):
            r=run(examples()[3],True);self.assertEqual(r['network_attempts'],2);self.assertEqual(len(r['candidates']),1)
    def test_failure(self):
        with patch(__name__+'.fetch',side_effect=TimeoutError),patch('time.sleep'):self.assertEqual(run(examples()[3],True)['state'],'RESEARCH_PARTIAL_OR_BLOCKED')
    def test_flags(self):self.assertTrue(all(run(examples()[3])[k] is False for k in FLAGS))
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--online',action='store_true');a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    out=run(examples()[3],a.online);out['unit_tests']=r.testsRun
    dest=a.root/'learning/evaluations';dest.mkdir(parents=True,exist_ok=True);path=dest/f'rc562_research_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with path.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    print('STATE:',out['state']);print('NETWORK ATTEMPTS:',out['network_attempts']);print('CANDIDATES:',len(out['candidates']));print('CLAIMS VERIFIED: 0');print('APPROVED ENGINES: 0');print('REPORT:',path)
if __name__=='__main__':main()
