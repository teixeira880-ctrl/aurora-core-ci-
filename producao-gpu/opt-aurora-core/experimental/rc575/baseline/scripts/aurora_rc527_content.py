"""Bounded local scientific document reading. No download, training or approval."""
import argparse, datetime, json, re, unittest, hashlib, io
from pathlib import Path
from aurora_rc50_research import read, require, GATES, digest
from aurora_rc522_reader import ALLOWED
from aurora_rc524_crossverify import gate

LIMIT=16*1024*1024
# Explicit local user-supplied documents only; no URLs taken from model output.
def extract(raw, suffix):
    require(0<len(raw)<=LIMIT,'Document size limit')
    if suffix=='.txt':
        pages=[raw.decode('utf-8-sig',errors='strict')]
    elif suffix=='.pdf':
        from pypdf import PdfReader
        require(raw.startswith(b'%PDF-'),'PDF signature')
        pdf=PdfReader(io.BytesIO(raw),strict=True)
        require(not pdf.is_encrypted and 0<len(pdf.pages)<=100,'PDF unsupported')
        pages=[p.extract_text() or '' for p in pdf.pages]
    else: raise ValueError('Unsupported extension')
    require(sum(map(len,pages))<=500000,'Text limit')
    return pages

def inspect(raw,suffix,doi):
    require(doi in ALLOWED,'Unknown DOI')
    pages=extract(raw,suffix)
    # A DOI in the first two pages is a candidate identity check, not proof.
    front=' '.join(pages[:2]).casefold()
    found=bool(re.search(re.escape(doi)+r'(?![\w/.-])',front))
    sections={}
    for i,p in enumerate(pages,1):
        for name,pattern in {'methods':r'(?im)^\s*(?:\d+(?:\.\d+)*\.?\s+)?(?:methods?|methodology|materials and methods)\s*[:.]?\s*$','results':r'(?im)^\s*(?:\d+(?:\.\d+)*\.?\s+)?results\s*[:.]?\s*$','limitations':r'(?im)^\s*(?:\d+(?:\.\d+)*\.?\s+)?limitations\s*[:.]?\s*$'}.items():
            if re.search(pattern,p):sections.setdefault(name,[]).append(i)
    count=sum(map(len,pages))
    return dict(state='TEXT_EXTRACTED_IDENTITY_CANDIDATE' if found and count else 'IDENTITY_OR_TEXT_REVIEW_REQUIRED',source_sha256=digest(raw),pages=len(pages),text_chars=count,empty_pages=sum(not p.strip() for p in pages),doi_on_first_pages=found,section_page_candidates=sections,page_text_sha256=[digest(p.encode()) for p in pages],scientific_claim_verified=False,reuse_authorized=False)

def run(cross,executor,root):
    gate(cross,'BIBLIOGRAPHIC_CROSSCHECK_COMPLETED');gate(executor,'RESEARCH_EXECUTION_ATTEMPTED')
    require(executor.get('external_project_data_sent') is False,'Disclosure gate')
    rows=cross['results'];require(len(rows)==len(ALLOWED) and {r['doi'] for r in rows}==ALLOWED,'DOI coverage')
    folder=root/'library'/'research'/'rc527';out=[]
    for r in rows:
        require(r.get('scientific_claim_verified') is False and r.get('reuse_authorized') is False,'Unsafe row')
        d=r['doi'];stem=d.replace('/','_');paths=[folder/(stem+s) for s in ('.pdf','.txt')];present=[p for p in paths if p.exists()]
        row=dict(doi=d,state='LOCAL_AUTHORIZED_COPY_REQUIRED')
        if present:
            require(len(present)==1,'Ambiguous local document')
            p=present[0];require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=LIMIT,'Unsafe input')
            raw=p.read_bytes();row.update(inspect(raw,p.suffix,d));require(digest(p.read_bytes())==row['source_sha256'],'Document changed')
        out.append(row)
    return dict(version='0.9.0-rc5.2.7-content-lab',state='CONTENT_INVENTORY_COMPLETED',results=out,network_calls=0,claims_verified=0,missions_resolved=0,training_authorized=False,production_ready=False,measurement_authorized=False,engineering_verified=False,license_audit_complete=False,semantic_complete=False)
class Tests(unittest.TestCase):
    def test_identity(self):self.assertTrue(inspect(b'DOI: 10.3390/app10082817\nMethods\nExample', '.txt','10.3390/app10082817')['doi_on_first_pages'])
    def test_wrong(self):self.assertFalse(inspect(b'Other text','.txt','10.3390/app10082817')['doi_on_first_pages'])
    def test_sections(self):self.assertEqual(inspect(b'Methods\nExample\nResults\nExample','.txt','10.3390/app10082817')['section_page_candidates'],{'methods':[1],'results':[1]})
    def test_suffix(self):self.assertRaises(ValueError,extract,b'x','.exe')
    def test_empty(self):self.assertRaises(ValueError,extract,b'','.txt')
    def test_doi(self):self.assertRaises(ValueError,inspect,b'x','.txt','private')
    def test_no_approval(self):self.assertFalse(inspect(b'x','.txt','10.3390/app10082817')['scientific_claim_verified'])
    def test_pdf(self):
        from pypdf import PdfWriter
        p=PdfWriter();p.add_blank_page(width=100,height=100);b=io.BytesIO();p.write(b)
        self.assertEqual(inspect(b.getvalue(),'.pdf','10.3390/app10082817')['empty_pages'],1)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');p.add_argument('--authorized-local-reading',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root or not a.authorized_local_reading:p.error('--root and --authorized-local-reading required (only authorized copies)')
    ev=a.root/'learning/evaluations';paths=[ev/n for n in ('rc524_crossverify_20261202-010446-409841.json','rc526_executor_20261202-010823-822979.json')];loaded=[read(p) for p in paths]
    for i in loaded[0][0]['inputs']:
        n=i['file'];require(Path(n).name==n and '/' not in n and '\\' not in n,'Unsafe manifest');require(read(ev/n)[1]==i['sha256'],'Prior input changed')
    out=run(loaded[0][0],loaded[1][0],a.root);require(all(read(p)[1]==h for p,(_,h) in zip(paths,loaded)),'Input changed');out['inputs']=[dict(file=p.name,sha256=h) for p,(_,h) in zip(paths,loaded)]
    dest=ev/f'rc527_content_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    for r in out['results']:print(r['doi'],r['state'],'CHARS:',r.get('text_chars',0))
    print('STATE:',out['state']);print('CLAIMS VERIFIED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
