"""Offline experimental FTCS engine. No production integration or dynamic execution."""
import argparse, hashlib, json, math, unittest
from datetime import datetime, timezone
from pathlib import Path

def solve(D,L,T,N,initial,source,steps=None):
    if not all(math.isfinite(v) and v>0 for v in (D,L,T)) or type(N) is not int or not 2<=N<=512: raise ValueError('invalid domain')
    dx=L/N
    if steps is None: steps=max(1,math.ceil(D*T/(0.4*dx*dx)))
    if type(steps) is not int or steps<1 or steps*N>20_000_000: raise ValueError('invalid work budget')
    dt=T/steps; r=D*dt/dx**2
    if r>0.5: raise ValueError('unstable timestep')
    x=[i*dx for i in range(N+1)]; u=[initial(v) for v in x]
    if not all(map(math.isfinite,u)) or abs(u[0])>1e-12 or abs(u[-1])>1e-12: raise ValueError('invalid initial values or boundaries')
    u[0]=u[-1]=0.0
    for k in range(steps):
        t=k*dt
        u=[0.0]+[u[i]+r*(u[i-1]-2*u[i]+u[i+1])+dt*source(x[i],t) for i in range(1,N)]+[0.0]
        if not all(map(math.isfinite,u)): raise ValueError('nonfinite solution')
    return x,u,{'steps':steps,'dt':dt,'dx':dx,'r':r}

def benchmark(kind,N):
    D=.1; L=1.; T=.2
    if kind=='sine_decay':
        exact=lambda x,t: math.sin(math.pi*x)*math.exp(-D*math.pi**2*t)
        source=lambda x,t:0.
    elif kind=='manufactured':
        exact=lambda x,t:math.exp(-t)*math.sin(math.pi*x)
        source=lambda x,t:(D*math.pi**2-1)*exact(x,t)
    else: raise ValueError('unknown benchmark')
    x,u,meta=solve(D,L,T,N,lambda x:exact(x,0),source)
    err=[abs(v-exact(z,T)) for z,v in zip(x,u)]
    return dict(meta,N=N,max_error=max(err),rms_error=math.sqrt(sum(e*e for e in err)/len(err)))

def evaluate():
    rows={}
    for kind in ('sine_decay','manufactured'):
        levels=[benchmark(kind,n) for n in (20,40,80)]
        orders=[math.log2(a['max_error']/b['max_error']) for a,b in zip(levels,levels[1:])]
        rows[kind]={'levels':levels,'observed_orders':orders,'passed':all(1.8<=p<=2.2 for p in orders) and levels[-1]['max_error']<1e-4}
    return rows

def validate(data):
    s=data.get('specification',{})
    if data.get('state')!='ALGORITHM_ARCHITECT_LAB_PASSED' or s.get('id')!='diffusion_1d_constant_dirichlet_v0' or s.get('method')!='FTCS explicit centered spatial differences' or s.get('status')!='PROPOSED_UNVALIDATED' or data.get('approved_engines')!=0: raise ValueError('unsupported upstream specification')

class Tests(unittest.TestCase):
    def test_zero(self): self.assertEqual(solve(.1,1,.1,10,lambda x:0,lambda x,t:0)[1],[0.]*11)
    def test_boundary(self):
        u=solve(.1,1,.1,10,lambda x:math.sin(math.pi*x),lambda x,t:0)[1]; self.assertEqual((u[0],u[-1]),(0,0))
    def test_unstable(self):
        with self.assertRaises(ValueError): solve(1,1,1,10,lambda x:0,lambda x,t:0,1)
    def test_negative(self):
        with self.assertRaises(ValueError): solve(-1,1,1,10,lambda x:0,lambda x,t:0)
    def test_nan(self):
        with self.assertRaises(ValueError): solve(.1,1,1,10,lambda x:float('nan'),lambda x,t:0)
    def test_bad_boundary(self):
        with self.assertRaises(ValueError): solve(.1,1,1,10,lambda x:1,lambda x,t:0)
    def test_budget(self):
        with self.assertRaises(ValueError): solve(.1,1,1,10,lambda x:0,lambda x,t:0,3000000)
    def test_decay(self): self.assertLess(max(solve(.1,1,.1,10,lambda x:math.sin(math.pi*x),lambda x,t:0)[1]),1)
    def test_sine(self): self.assertTrue(evaluate()['sine_decay']['passed'])
    def test_manufactured(self): self.assertTrue(evaluate()['manufactured']['passed'])
    def test_bad_report(self):
        with self.assertRaises(ValueError): validate({})
    def test_discrete_step(self):
        _,u,_=solve(1,1,.025,2,lambda x:1 if x==.5 else 0,lambda x,t:0,1); self.assertAlmostEqual(u[1],.8)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); a=p.parse_args()
    root=Path(a.root).resolve(strict=True); folder=(root/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc563_architect_'): raise ValueError('expected RC563 evaluation')
    raw=src.read_bytes(); validate(json.loads(raw.decode('utf-8-sig')))
    tests=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)); results=evaluate(); passed=tests.wasSuccessful() and all(v['passed'] for v in results.values())
    report={'state':'EXPERIMENTAL_ENGINE_LAB_PASSED' if passed else 'EXPERIMENTAL_ENGINE_LAB_FAILED','input_sha256':hashlib.sha256(raw).hexdigest(),'script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'engine_id':'diffusion_1d_constant_dirichlet_v0','implementation':'authored externally, not autonomous','benchmarks':results,'unit_tests':tests.testsRun,'tests_passed':tests.wasSuccessful(),'claims_verified':0,'approved_engines':0,'engineering_verified':False,'production_ready':False,'training_authorized':False,'code_execution_authorized':False,'research_authorized':False}
    dest=folder/('rc564_builder_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,allow_nan=False)
    print('STATE:',report['state']); print('BENCHMARKS PASSED:',sum(v['passed'] for v in results.values()),'/ 2')
    for k,v in results.items(): print(k,'MAX ERROR:',v['levels'][-1]['max_error'],'ORDERS:',v['observed_orders'])
    print('APPROVED ENGINES: 0'); print('REPORT:',dest)
    if not passed: raise SystemExit(1)
if __name__=='__main__': main()
