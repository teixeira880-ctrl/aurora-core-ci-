"""RC5.3.5: conservative formula discovery, not scientific approval."""
import argparse, ast, hashlib, json, re, unittest
from pathlib import Path
from datetime import datetime
from aurora_rc530_math import TOKEN, calculate

GATES=('production_ready','measurement_authorized','training_authorized','engineering_verified','license_audit_complete','semantic_complete')
NAME=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,31}')
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def read(p):
    require(p.is_file() and not p.is_symlink() and p.stat().st_size<=8*1024*1024,'report unavailable or oversized')
    b=p.read_bytes();return json.loads(b.decode('utf-8-sig')),sha(b)

def candidate(text):
    # Deliberately accepts only a complete explicit assignment, never guesses OCR symbols.
    require(isinstance(text,str) and len(text)<=512 and text.count('=')==1,'one bounded assignment required')
    lhs,rhs=map(str.strip,text.split('='));require(NAME.fullmatch(lhs),'invalid output variable')
    pos=count=0
    while pos<len(rhs):
        m=TOKEN.match(rhs,pos);require(m is not None,'unsupported token');pos=m.end();count+=1
    require(0<count<=128,'token budget')
    tree=ast.parse(rhs,mode='eval');names=set()
    def walk(n,depth=0):
        require(depth<=24,'depth budget')
        if isinstance(n,ast.Name):
            require(NAME.fullmatch(n.id) and n.id!=lhs,'invalid or recursive variable');names.add(n.id)
        elif isinstance(n,ast.Constant):
            require(type(n.value) in (int,float) and re.fullmatch(r'[0-9]{1,64}(?:\.[0-9]{1,64})?',ast.get_source_segment(rhs,n) or ''),'invalid literal')
        elif isinstance(n,ast.UnaryOp) and type(n.op) in (ast.UAdd,ast.USub):walk(n.operand,depth+1)
        elif isinstance(n,ast.BinOp) and type(n.op) in (ast.Add,ast.Sub,ast.Mult,ast.Div,ast.Pow):
            walk(n.left,depth+1);walk(n.right,depth+1)
        else:raise ValueError('unsupported syntax')
    walk(tree.body);require(len(names)<=32,'variable budget')
    return dict(output=lhs,expression=rhs,variables=sorted(names),state='SYNTAX_CANDIDATE_ONLY',units_verified=False,conditions_verified=False,execution_authorized=False)

def discover(r):
    require(r.get('state')=='LOCAL_EVIDENCE_EXTRACTION_ATTEMPTED','reasoning report state')
    require(all(r.get(k) is False for k in GATES) and r.get('reuse_authorized') is False and type(r.get('claims_verified')) is int and r['claims_verified']==0,'unsafe gates')
    rows=r['results'];require(isinstance(rows,list) and len(rows)==r['total_chunks'] and len(rows)<=30,'incomplete report')
    seen=set();out=[];review=0;quotes=0
    for row in rows:
        loc=(row['page'],row['chunk']);require(loc not in seen and all(type(x) is int and x>0 for x in loc),'invalid chunk');seen.add(loc)
        items=row['items'];require(isinstance(items,list) and len(items)<=4,'item budget')
        if row['state']=='REVIEW_REQUIRED':require(not items,'rejected chunk with evidence');review+=1;continue
        require(row['state']=='QUOTATIONS_CHECKED','unexpected chunk state')
        for item in items:
            require(item.get('state')=='SOURCE_TEXT_MATCHED_UNVERIFIED' and item.get('scientific_claim_verified') is False,'unsafe evidence')
            q=item['quote'];require(isinstance(q,str) and 20<=len(q)<=600,'quote budget');quotes+=1
            if item['kind_candidate']!='formula' and '=' not in q:continue
            v=dict(page=loc[0],chunk=loc[1],quote_sha256=sha(q.encode()),source_text_recheck_pending=True)
            try:v.update(candidate(q))
            except (ValueError,SyntaxError):v.update(state='TRANSCRIPTION_REVIEW_REQUIRED',execution_authorized=False)
            out.append(v)
    return dict(quotation_count=quotes,review_chunks=review,candidates=out)

class Tests(unittest.TestCase):
    def test_assignment(self):self.assertEqual(candidate('V = area * thickness')['variables'],['area','thickness'])
    def test_reject(self):
        for s in ['x=f(y)','x=x+1','x=1//2','x=1e3','x=a.b','x==2','x=2; y=3','x=2^3','x=[1]']:
            with self.subTest(s=s),self.assertRaises((ValueError,SyntaxError)):candidate(s)
    def test_budget(self):
        with self.assertRaises(ValueError):candidate('x='+'1+'*300+'1')
    def test_reference(self):
        c=candidate('V=area*thickness');self.assertEqual(str(calculate(c['expression'],{'area':'240','thickness':'0.18'})),'216/5')
    def fixture(self):return dict(state='LOCAL_EVIDENCE_EXTRACTION_ATTEMPTED',reuse_authorized=False,claims_verified=0,total_chunks=1,results=[dict(page=1,chunk=1,state='QUOTATIONS_CHECKED',items=[dict(kind_candidate='formula',quote='volume = area * thickness',state='SOURCE_TEXT_MATCHED_UNVERIFIED',scientific_claim_verified=False)])],**{k:False for k in GATES})
    def test_discovery(self):self.assertEqual(len(discover(self.fixture())['candidates']),1)
    def test_gate(self):
        r=self.fixture();r['training_authorized']=True
        with self.assertRaises(ValueError):discover(r)
    def test_empty(self):
        r=self.fixture();r['results'][0]['items']=[];self.assertEqual(discover(r)['candidates'],[])
    def test_review(self):
        r=self.fixture();r['results'][0]['items'][0]['quote']='The formula x = y is discussed.';self.assertEqual(discover(r)['candidates'][0]['state'],'TRANSCRIPTION_REVIEW_REQUIRED')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');a=p.parse_args()
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not t.wasSuccessful():raise SystemExit(1)
    if a.test:return
    require(a.root is not None,'root required');ev=a.root/'learning/evaluations';src=ev/'rc529_reasoning_20261202-012046-284311.json';r,h=read(src)
    data=discover(r);require(read(src)[1]==h,'input changed')
    out=dict(version='0.9.0-rc5.3.5-discovery-lab',state='FORMULA_CANDIDATE_INVENTORY_COMPLETED',source_report=src.name,source_report_sha256=h,**data,unit_tests=t.testsRun,claims_verified=0,formulas_approved=0,network_calls=0,**{k:False for k in GATES})
    dest=ev/f'rc535_discovery_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(out,f,indent=2,allow_nan=False)
    print('STATE:',out['state']);print('QUOTATIONS:',data['quotation_count']);print('REVIEW CHUNKS:',data['review_chunks']);print('CANDIDATES:',len(data['candidates']));print('FORMULAS APPROVED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
