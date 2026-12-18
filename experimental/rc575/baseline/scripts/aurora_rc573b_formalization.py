"""Offline retrieval repair and local scientific classification; no certification."""
import argparse, hashlib, json, re, time, unittest
from pathlib import Path
from aurora_rc573a_claims import infer

# Explicit domain queries, not a general scientific parser.
TASKS=[('pde','The heat equation is u_t=a^2 u_xx with positive constant a.',('u_{t}=a^{2}u_{xx}','positive constant')),
('initial','The initial condition is u(x,0)=f(x).',('u(x,0)=f(x)','initial condition')),
('dirichlet','For zero temperature at both endpoints the formal solution is a Fourier sine series with exponential time factors.',('eq:12.1.4','eq:12.1.5','formal solution')),
('coefficients','The Dirichlet Fourier sine coefficients are given by 2/L times the integral of f(x) sin(n pi x/L) from 0 to L.',('dfrac{2}{L}','fourier sine series')),
('conditions','Continuity, piecewise smoothness and zero endpoint values are sufficient for the stated Dirichlet solution.',('piecewise smooth','f(0)=f(L)=0')),
('negative','Aurora is certified for structural engineering.',('structural engineering','certified'))]

def clean(s):
    return bool(s.strip()) and len(s)<=1800 and not any(x in s.lower() for x in ('newcommand','property get','skip to main','table of contents','@app/auth','licenseversion','expand/collapse','reader mode')) and not s.lstrip().startswith(('{','['))

def select(blocks, terms, limit=12):
    rows=[r for r in blocks if isinstance(r.get('text'),str) and type(r.get('block')) is int and clean(r['text'])]
    scores=[(sum(t.lower() in r['text'].lower() for t in terms),i) for i,r in enumerate(rows)]
    chosen=set()
    for score,i in sorted(scores,key=lambda p:(-p[0],p[1])):
        if not score: break
        for j in (i,i-1,i+1):
            if 0<=j<len(rows) and abs(rows[j]['block']-rows[i]['block'])<=2 and len(chosen)<limit: chosen.add(j)
    return [rows[i] for i in sorted(chosen)]

def run(prev, live=False):
    out=[]
    for source in prev['sources']:
        if not source.get('blocks'): continue
        for name,claim,terms in TASKS:
            rows=select(source['blocks'],terms)
            result={'label':'NOT_RUN'}
            if live:
                try: result=infer(claim,[r['text'] for r in rows]) if rows else {'label':'INSUFFICIENT','id':None,'quote':''}
                except (OSError,ValueError,KeyError,TypeError) as e: result={'label':'ERROR','error':str(e)}
            idx=result.get('id'); block=rows[idx]['block'] if type(idx) is int and 0<=idx<len(rows) else None
            out.append(dict(task=name,claim=claim,source=source['url'],source_sha256=source.get('sha256'),evidence=rows,result=result,cited_block=block,independently_verified=False))
            print(name,len(rows),result['label'],flush=True)
    return out

class Tests(unittest.TestCase):
    def test_noise(self): self.assertFalse(clean('Table of Contents menu'))
    def test_macro(self): self.assertFalse(clean(r'\newcommand{\foo}{x}'))
    def test_math(self): self.assertTrue(clean(r'\[u_t=a^2u_{xx}\]'))
    def test_context(self): self.assertEqual([r['block'] for r in select([{'block':i,'text':s} for i,s in enumerate(['context','heat equation','formula'])],['heat equation'])],[0,1,2])
    def test_gap(self): self.assertEqual(len(select([{'block':1,'text':'context'},{'block':50,'text':'heat equation'}],['heat equation'])),1)
    def test_no_match(self): self.assertEqual(select([{'block':1,'text':'heat equation'}],['certified']),[])
    def test_limit(self): self.assertEqual(len(select([{'block':i,'text':'heat equation'} for i in range(50)],['heat equation'])),12)
    def test_rank(self): self.assertEqual(select([{'block':0,'text':'Table of Contents menu heat equation'},{'block':90,'text':'heat equation'}],['heat equation'])[0]['block'],90)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); p.add_argument('--run-local',action='store_true'); a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful(): raise SystemExit(1)
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc573a_') or src.stat().st_size>5000000: raise ValueError('unexpected predecessor')
    raw=src.read_bytes(); prev=json.loads(raw)
    if prev.get('state')!='CLAIM_CLASSIFICATION_LAB_COMPLETE': raise ValueError('predecessor state')
    results=run(prev,a.run_local)
    out=dict(state='FORMALIZATION_RETRIEVAL_LAB_COMPLETE',predecessor_sha256=hashlib.sha256(raw).hexdigest(),results=results,live_inference_tested=a.run_local,claims_verified=0,approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False)
    dest=folder/f'rc573b_{time.time_ns()}.json'; dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print('REPORT:',dest)
if __name__=='__main__': main()
