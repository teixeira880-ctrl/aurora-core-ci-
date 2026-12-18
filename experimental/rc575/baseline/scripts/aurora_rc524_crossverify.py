"""Offline cross-check of bibliographic discovery. No scientific claims approved."""
import argparse, datetime, json, unittest, re
from pathlib import Path
from aurora_rc50_research import read, require, GATES
from aurora_rc522_reader import ALLOWED
from aurora_rc523_openaccess import safe_url

def gate(r,state):
    require(r.get('state')==state,'Wrong report state')
    require(type(r.get('claims_verified')) is int and r['claims_verified']==0,'Claims gate')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)

def index(rows):
    out={}
    for r in rows:
        d=r['doi'].casefold()
        require(d not in out,'Duplicate DOI')
        out[d]=r
    return out

def compare(a,b):
    gate(a,'ABSTRACT_DISCOVERY_COMPLETED');gate(b,'OA_DISCOVERY_ATTEMPTED')
    require(a['source_report']==b['source_report'] and a['source_sha256']==b['source_sha256'],'Different search provenance')
    aa=index([r for r in a['results'] if r['classification']=='ABSTRACT_CANDIDATE']);bb=index(b['results'])
    require(set(aa)==set(bb)==ALLOWED,'DOI coverage mismatch')
    rows=[]
    for d in sorted(aa):
        x,y=aa[d],bb[d]
        for r in (x,y):
            require(r.get('claim_verified') is False and r.get('full_text_read') is False,'Unsafe row')
        require(y.get('reuse_authorized') is False,'Reuse gate')
        require(x['state'] in ('ABSTRACT_AVAILABLE_UNVERIFIED','ABSTRACT_NOT_AVAILABLE','RETRIEVAL_FAILED'),'Abstract state')
        require(y['state'] in ('OA_LOCATION_CANDIDATE','NO_OA_LOCATION_FOUND','RETRIEVAL_FAILED'),'OA state')
        loc=y['locations'];require(isinstance(loc,list) and len(loc)<=30,'Locations limit')
        require(bool(loc)==(y['state']=='OA_LOCATION_CANDIDATE'),'Location state mismatch')
        for l in loc:
            require(l.get('license_verified') is False,'License gate')
            require(any(safe_url(l.get(k)) for k in ('landing_page','pdf_url')),'Invalid location')
        for r in (x,y):
            if r['state']!='RETRIEVAL_FAILED':require(bool(re.fullmatch('[0-9a-f]{64}',r.get('response_sha256',''))),'Missing response fingerprint')
        state='ACCESS_REVIEW_REQUIRED' if loc else 'ALTERNATIVE_SOURCE_REQUIRED'
        rows.append(dict(doi=d,title=x['title'],abstract_state=x['state'],oa_state=y['state'],locations_count=len(loc),next_action=state,independent_studies=1,scientific_claim_verified=False,reuse_authorized=False))
    return dict(version='0.9.0-rc5.2.4-crossverify-lab',state='BIBLIOGRAPHIC_CROSSCHECK_COMPLETED',results=rows,claims_verified=0,full_text_read=0,missions_resolved=0,network_calls=0,**{k:False for k in GATES})

class Tests(unittest.TestCase):
    def fixture(self):
        base=dict(source_report='search.json',source_sha256='a'*64,claims_verified=0,**{k:False for k in GATES})
        common=dict(claim_verified=False,full_text_read=False,response_sha256='b'*64)
        a=dict(base,state='ABSTRACT_DISCOVERY_COMPLETED',results=[dict(common,doi=d,title='Test',classification='ABSTRACT_CANDIDATE',state='ABSTRACT_NOT_AVAILABLE') for d in ALLOWED])
        b=dict(base,state='OA_DISCOVERY_ATTEMPTED',results=[dict(common,doi=d,state='OA_LOCATION_CANDIDATE',reuse_authorized=False,locations=[dict(pdf_url='https://example.org/a.pdf',license_verified=False)]) for d in ALLOWED])
        return a,b
    def test_valid(self):self.assertEqual(len(compare(*self.fixture())['results']),4)
    def test_duplicate(self):
        a,b=self.fixture();b['results'].append(b['results'][0]);self.assertRaises(ValueError,compare,a,b)
    def test_provenance(self):
        a,b=self.fixture();b['source_sha256']='c'*64;self.assertRaises(ValueError,compare,a,b)
    def test_missing(self):
        a,b=self.fixture();b['results'].pop();self.assertRaises(ValueError,compare,a,b)
    def test_license(self):
        a,b=self.fixture();b['results'][0]['locations'][0]['license_verified']=True;self.assertRaises(ValueError,compare,a,b)
    def test_claim(self):
        a,b=self.fixture();a['claims_verified']=1;self.assertRaises(ValueError,compare,a,b)
    def test_alternative(self):
        a,b=self.fixture();b['results'][0].update(state='NO_OA_LOCATION_FOUND',locations=[]);self.assertEqual(sum(r['next_action']=='ALTERNATIVE_SOURCE_REQUIRED' for r in compare(a,b)['results']),1)
    def test_no_promotion(self):self.assertEqual(compare(*self.fixture())['claims_verified'],0)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');args=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if args.test:return
    if not args.root:p.error('--root required')
    ev=args.root/'learning/evaluations';paths=[ev/n for n in ('rc522_reader_20261202-010048-277546.json','rc523_openaccess_20261202-010312-850885.json','rc521_search_20261202-005857-773139.json')];loaded=[read(p) for p in paths];a,b,s=[r for r,h in loaded]
    require(a['source_report']==paths[2].name and a['source_sha256']==loaded[2][1],'Search report hash mismatch')
    out=compare(a,b);require(all(read(p)[1]==h for p,(_,h) in zip(paths,loaded)),'Input changed')
    out['inputs']=[dict(file=p.name,sha256=h) for p,(_,h) in zip(paths,loaded)]
    dest=ev/f'rc524_crossverify_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for r in out['results']:print(r['doi'],r['next_action'],'LOCATIONS:',r['locations_count'])
    print('STATE:',out['state']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
