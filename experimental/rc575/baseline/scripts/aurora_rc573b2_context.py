"""Aurora heat-equation pilot: scoped retrieval and two-model review, not certification."""
import argparse, hashlib, json, time, unittest
from pathlib import Path
from aurora_rc573b1_recovery import query, unique, MODELS, assess

# Human-curated pilot scopes, not a learned or universal retrieval mechanism.
# Required evidence groups apply only to SUPPORTED/CONTRADICTED decisions.
CASES = (
 ('pde','The rod heat equation is u_t=a^2 u_xx, with a positive constant a.',(144,145,146),((145,),(146,)),'SUPPORTED'),
 ('initial','The initial condition is u(x,0)=f(x).',(148,149,150),((149,),),'SUPPORTED'),
 ('dirichlet','With both endpoints fixed at zero, the formal solution is a sine series with exponential time factors.',(186,187,188,189,190,191,194,195),((188,),(190,)),'SUPPORTED'),
 ('coefficients','For homogeneous Dirichlet boundaries the Fourier coefficients use sin(n pi x/L) integrated against f(x), multiplied by 2/L.',(188,190,192,193,194,195),((188,190),(194,)),'SUPPORTED'),
 ('conditions','For the Dirichlet problem in Equation 12.1.4, continuity, piecewise smoothness and zero endpoint values of f are sufficient for the formal series to be an actual solution.',(188,190,195,196,205),((205,),),'SUPPORTED'),
 ('mixed_contrast','For the homogeneous Dirichlet problem in Equation 12.1.4 the Fourier coefficient instead uses sin((2n-1) pi x/(2L)).',(188,190,192,193,194),((194,),),'CONTRADICTED'),
 ('certification','The text establishes that Aurora is certified for structural engineering.',(188,190,195,205),(), 'INSUFFICIENT'),
 ('missing_value','The text gives the numerical value a=0.5 for this rod.',(144,145,146),(), 'INSUFFICIENT'),
)

def index_report(report):
    if report.get('state') != 'FORMALIZATION_RETRIEVAL_LAB_COMPLETE': raise ValueError('unexpected predecessor')
    idx={}; identities=set()
    for row in report['results']:
        identities.add((row['source'],row['source_sha256']))
        for block in row['evidence']:
            i=block['block']; t=block['text']
            if type(i) is not int or not isinstance(t,str) or not t: raise ValueError('invalid block')
            if i in idx and idx[i]['text']!=t: raise ValueError('conflicting source block')
            idx[i]={'block':i,'text':t}
    if len(identities)!=1: raise ValueError('ambiguous source identity')
    return idx,next(iter(identities))

def scoped(idx, ids):
    if not all(i in idx for i in ids): raise ValueError('missing scoped blocks')
    return [idx[i] for i in ids]

def gate(result, rows, groups):
    o=assess(json.dumps(result),[r['block'] for r in rows])
    if o['label']!='INSUFFICIENT' and any(not set(g).intersection(o['blocks']) for g in groups):
        raise ValueError('required evidence coverage')
    return o

def review(case, idx, live, timeout, call=query):
    task,claim,ids,groups,expected=case
    rows=scoped(idx,ids); attempts=[]; valid=[]
    if live:
        for model in MODELS:
            a={'model':model}; attempts.append(a); start=time.monotonic()
            try:
                # Query receives the claim and scoped evidence only, never expected labels or coverage rules.
                o=call(model,claim,rows,timeout,a); a['proposal']=o
                o=gate(o,rows,groups); valid.append(o); a['decision']='VALID_SCHEMA_AND_COVERAGE'
            except (OSError,ValueError,TypeError,KeyError) as e: a['error']=str(e)
            finally: a['seconds']=round(time.monotonic()-start,3)
    label='NOT_RUN' if not live else 'REVIEW_REQUIRED'; cited=[]
    if len(valid)==len(MODELS) and len({o['label'] for o in valid})==1:
        label=valid[0]['label']; cited=sorted(set().union(*(set(o['blocks']) for o in valid)))
    return dict(task=task,claim=claim,label=label,expected=expected,status=('NOT_RUN' if not live else 'PASS' if label==expected else 'FAIL'),attempts=attempts,scope_ids=list(ids),cited_blocks=cited,independently_verified=False)

class Tests(unittest.TestCase):
    def test_scopes(self): self.assertNotIn(242,CASES[3][2])
    def test_missing(self):
        with self.assertRaises(ValueError): scoped({},(1,))
    def test_coverage(self):
        with self.assertRaises(ValueError): gate({'label':'SUPPORTED','blocks':[1]},[{'block':1},{'block':2}],((2,),))
    def test_abstain(self): self.assertEqual(gate({'label':'INSUFFICIENT','blocks':[]},[{'block':1}],((1,),))['label'],'INSUFFICIENT')
    def test_outside(self):
        with self.assertRaises(ValueError): gate({'label':'SUPPORTED','blocks':[2]},[{'block':1}],())
    def test_conflict(self):
        def fake(m,c,r,t,a): return {'label':'SUPPORTED','blocks':[1]} if m==MODELS[0] else {'label':'INSUFFICIENT','blocks':[]}
        self.assertEqual(review(('x','claim',(1,),((1,),),'SUPPORTED'),{1:{'block':1,'text':'x'}},True,1,fake)['label'],'REVIEW_REQUIRED')
    def test_agree(self):
        def fake(m,c,r,t,a): return {'label':'SUPPORTED','blocks':[1]}
        self.assertEqual(review(('x','claim',(1,),((1,),),'SUPPORTED'),{1:{'block':1,'text':'x'}},True,1,fake)['status'],'PASS')
    def test_error(self):
        def fake(m,c,r,t,a): raise ValueError('bad')
        self.assertEqual(review(('x','claim',(1,),(),'SUPPORTED'),{1:{'block':1,'text':'x'}},True,1,fake)['label'],'REVIEW_REQUIRED')
    def test_dry(self): self.assertEqual(review(('x','claim',(1,),(),'SUPPORTED'),{1:{'block':1,'text':'x'}},False,1)['status'],'NOT_RUN')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); p.add_argument('--timeout',type=int,default=60); p.add_argument('--run-local',action='store_true'); a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful(): raise SystemExit(1)
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc573b_') or src.stat().st_size>5000000: raise ValueError('unexpected predecessor')
    raw=src.read_bytes(); report=json.loads(raw,object_pairs_hook=unique); idx,identity=index_report(report)
    results=[]
    for case in CASES:
        r=review(case,idx,a.run_local,a.timeout); results.append(r); print(r['task'],r['label'],r['status'],r['cited_blocks'],flush=True)
    out=dict(state='SCOPED_REVIEW_LAB_COMPLETE',predecessor_sha256=hashlib.sha256(raw).hexdigest(),source=identity[0],source_sha256=identity[1],human_curated_scopes=True,results=results,passed=sum(r['status']=='PASS' for r in results),total=len(results),attempts=sum(len(r['attempts']) for r in results),live_inference_tested=a.run_local,claims_verified=0,approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False)
    dest=folder/f'rc573b2_{time.time_ns()}.json'; dest.write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); print('REPORT:',dest)
if __name__=='__main__': main()
