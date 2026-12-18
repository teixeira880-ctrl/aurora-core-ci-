"""Bounded acquisition pilot. No automatic reuse, training or scientific approval."""
import argparse, datetime, json, ssl, urllib.request, unittest, hashlib
from pathlib import Path
from aurora_rc50_research import read, require, GATES
from aurora_rc51_explorer import NoRedirect
from aurora_rc527_content import inspect, LIMIT
DOI='10.3390/app10082817'
URL='https://www.mdpi.com/2076-3417/10/8/2817/pdf?version=1587897345'
# Explicit fixed alternate publisher CDN; no arbitrary redirects.
ALT='https://mdpi-res.com/d_attachment/applsci/applsci-10-02817/article_deploy/applsci-10-02817-v2.pdf'
SOURCE='https://www.mdpi.com/2076-3417/10/8/2817'
def fetch(url):
    require(url in (URL,ALT),'URL not allowed')
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    with op.open(urllib.request.Request(url,headers={'Accept':'application/pdf','User-Agent':'AuroraResearchLab/0.1','Accept-Encoding':'identity'}),timeout=15) as r:
        require(r.status==200 and r.geturl()==url and r.headers.get_content_type()=='application/pdf','Unexpected response')
        raw=r.read(LIMIT+1)
    require(0<len(raw)<=LIMIT and raw.startswith(b'%PDF-'),'Invalid PDF');return raw

def plan(r):
    require(r.get('state')=='OA_DISCOVERY_ATTEMPTED','Invalid report')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    require(type(r.get('claims_verified')) is int and r['claims_verified']==0,'Claims gate')
    require(r.get('external_project_data_sent') is False,'Privacy gate')
    rows=r['results'];require(len(rows)==4 and len({x['doi'] for x in rows})==4,'DOI coverage')
    out=[]
    for x in rows:
        require(x.get('reuse_authorized') is False and x.get('claim_verified') is False,'Unsafe row')
        d=x['doi'];eligible=d==DOI and any(l.get('pdf_url')==URL and l.get('license_declared')=='cc-by' for l in x['locations'])
        out.append(dict(doi=d,state='ACQUISITION_CANDIDATE' if eligible else 'SOURCE_OR_VERSION_REVIEW_REQUIRED',attempts=[],reuse_authorized=False,scientific_claim_verified=False))
    return out

def acquire(row,folder,online):
    if row['state']!='ACQUISITION_CANDIDATE' or not online:return
    target=folder/(DOI.replace('/','_')+'.pdf')
    if target.exists():row['state']='EXISTING_COPY_REVIEW_REQUIRED';return
    for url in (URL,ALT):
        attempt=dict(url=url);row['attempts'].append(attempt)
        try:
            raw=fetch(url);info=inspect(raw,'.pdf',DOI)
            require(info['doi_on_first_pages'] and info['text_chars']>0,'Identity candidate missing')
            # Keep in quarantine; publisher licence was reviewed externally, not by this program.
            folder.mkdir(parents=True,exist_ok=True)
            with target.open('xb') as f:f.write(raw)
            row.update(state='PDF_QUARANTINED_IDENTITY_CANDIDATE',source_sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),pages=info['pages'],text_chars=info['text_chars'],license_source=SOURCE,license_review='MANUAL_PUBLISHER_PAGE_CC_BY_4_0',local_file=target.name)
            attempt['state']='SUCCESS';return
        except Exception as e:attempt.update(state='FAILED',error_type=type(e).__name__,http_status=getattr(e,'code',None))
    row['state']='ACQUISITION_FAILED_REVIEW_REQUIRED'
class Tests(unittest.TestCase):
    def fixture(self):return dict(state='OA_DISCOVERY_ATTEMPTED',claims_verified=0,external_project_data_sent=False,results=[dict(doi=d,locations=[dict(pdf_url=URL,license_declared='cc-by')] if d==DOI else [],reuse_authorized=False,claim_verified=False) for d in (DOI,'a','b','c')],**{k:False for k in GATES})
    def test_plan(self):self.assertEqual(sum(r['state']=='ACQUISITION_CANDIDATE' for r in plan(self.fixture())),1)
    def test_license(self):
        x=self.fixture();x['results'][0]['locations'][0]['license_declared']='cc-by-nc';self.assertFalse(any(r['state']=='ACQUISITION_CANDIDATE' for r in plan(x)))
    def test_gate(self):
        x=self.fixture();x['training_authorized']=True;self.assertRaises(ValueError,plan,x)
    def test_url(self):self.assertRaises(ValueError,fetch,'https://example.com')
    def test_preview(self):
        r=plan(self.fixture())[0];acquire(r,Path('.'),False);self.assertEqual(r['attempts'],[])
    def test_failure(self):
        from unittest.mock import patch
        import tempfile
        with tempfile.TemporaryDirectory() as d,patch(__name__+'.fetch',side_effect=TimeoutError):
            r=plan(self.fixture())[0];acquire(r,Path(d),True);self.assertEqual(len(r['attempts']),2);self.assertEqual(list(Path(d).iterdir()),[])
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--online',action='store_true');p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';src=ev/'rc523_openaccess_20261202-010312-850885.json';r,h=read(src);rows=plan(r);folder=a.root/'library/research/rc528_quarantine'
    for row in rows:acquire(row,folder,a.online)
    require(read(src)[1]==h,'Source changed')
    out=dict(version='0.9.0-rc5.2.8-acquisition-lab',state='ACQUISITION_ATTEMPTED' if a.online else 'ACQUISITION_PREVIEW',results=rows,source_report=src.name,source_sha256=h,network_attempts=sum(len(r['attempts']) for r in rows),claims_verified=0,external_project_data_sent=False,**{k:False for k in GATES})
    dest=ev/f'rc528_acquire_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for row in rows:print(row['doi'],row['state'],'CHARS:',row.get('text_chars',0))
    print('STATE:',out['state']);print('NETWORK ATTEMPTS:',out['network_attempts']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
