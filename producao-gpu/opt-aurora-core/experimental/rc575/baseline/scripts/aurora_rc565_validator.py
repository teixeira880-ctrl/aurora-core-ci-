"""Independent discrete spectral oracle for reviewed RC564, offline only."""
import argparse, hashlib, importlib.util, json, math, unittest
from pathlib import Path
from datetime import datetime, timezone

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p, expected):
    if digest(p)!=expected: raise ValueError('Builder hash mismatch')
    spec=importlib.util.spec_from_file_location('reviewed_builder',p)
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m

def oracle(N,L,D,T,steps,initial,forcing):
    # Diagonalize the discrete Dirichlet Laplacian via sine basis.
    dt=T/steps; r=D*dt/(L/N)**2
    basis=[[math.sin(math.pi*j*i/N) for i in range(1,N)] for j in range(1,N)]
    a=[2/N*sum(v*initial(i*L/N) for i,v in enumerate(b,1)) for b in basis]
    q=[2/N*sum(v*forcing(i*L/N) for i,v in enumerate(b,1)) for b in basis]
    for j in range(1,N):
        g=1-4*r*math.sin(math.pi*j/(2*N))**2
        a[j-1]=a[j-1]*g**steps+dt*q[j-1]*sum(g**k for k in range(steps))
    return [0.]+[sum(a[j]*basis[j][i] for j in range(N-1)) for i in range(N-1)]+[0.]

def check(m):
    rows=[]
    for name,N,L,D,T,init,f in [
        ('mixed_modes',31,2.,.13,.17,lambda x:math.sin(math.pi*x/2)+.3*math.sin(7*math.pi*x/2),lambda x:0.),
        ('constant_forcing',24,1.,.07,.2,lambda x:0.,lambda x:1.),
        ('asymmetric_profile',37,1.3,.19,.09,lambda x:x*(1.3-x)**2,lambda x:x),
        ('high_frequency',20,1.,.1,.05,lambda x:math.sin(19*math.pi*x),lambda x:0.)]:
        x,u,meta=m.solve(D,L,T,N,init,lambda x,t:f(x))
        ref=oracle(N,L,D,T,meta['steps'],init,f)
        err=max(abs(a-b) for a,b in zip(u,ref)); rows.append(dict(name=name,max_error=err,passed=err<1e-10))
    x,u,meta=m.solve(.1,1,.1,40,lambda x: x*(1-x),lambda x,t:0.)
    rows.append(dict(name='maximum_principle',passed=min(u)>=-1e-12 and max(u)<=.25+1e-12))
    rows.append(dict(name='zero_boundaries',passed=u[0]==u[-1]==0))
    return rows

class Tests(unittest.TestCase):
    def test_zero(self): self.assertEqual(oracle(4,1,.1,.1,4,lambda x:0,lambda x:0),[0.]*5)
    def test_single_node(self): self.assertAlmostEqual(oracle(2,1,1,.025,1,lambda x:1,lambda x:0)[1],.8)
    def test_forced_node(self): self.assertAlmostEqual(oracle(2,1,1,.025,1,lambda x:0,lambda x:2)[1],.05)
    def test_mode(self): self.assertAlmostEqual(oracle(4,1,.1,.01,1,lambda x:math.sin(math.pi*x),lambda x:0)[2],1-4*.016*math.sin(math.pi/8)**2)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); p.add_argument('--builder',required=True); a=p.parse_args()
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc564_builder_'): raise ValueError('Unexpected report')
    data=json.loads(src.read_text(encoding='utf-8-sig'))
    if data.get('state')!='EXPERIMENTAL_ENGINE_LAB_PASSED' or data.get('engine_id')!='diffusion_1d_constant_dirichlet_v0' or data.get('approved_engines')!=0: raise ValueError('Unexpected upstream state')
    builder=Path(a.builder).resolve(strict=True)
    # Pin the exact source reviewed for this validator, not merely a report-provided hash.
    if digest(builder)!=REVIEWED_HASH or data.get('script_sha256')!=REVIEWED_HASH: raise ValueError('Reviewed builder hash mismatch; do not bypass')
    m=load(builder,REVIEWED_HASH)
    tests=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)); rows=check(m); ok=tests.wasSuccessful() and all(r['passed'] for r in rows)
    report=dict(state='INDEPENDENT_NUMERICAL_LAB_PASSED' if ok else 'INDEPENDENT_NUMERICAL_LAB_FAILED',input_sha256=digest(src),builder_sha256=digest(builder),validator_sha256=digest(Path(__file__)),checks=rows,unit_tests=tests.testsRun,tests_passed=tests.wasSuccessful(),claims_verified=0,approved_engines=0,engineering_verified=False,production_ready=False,training_authorized=False,code_execution_authorized=False,research_authorized=False)
    dest=folder/('rc565_validator_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,allow_nan=False)
    print('STATE:',report['state']); print('CHECKS PASSED:',sum(r['passed'] for r in rows),'/',len(rows))
    for r in rows: print(r)
    print('APPROVED ENGINES: 0'); print('REPORT:',dest)
    if not ok: raise SystemExit(1)

REVIEWED_HASH='01bf4844e0bb7e5f41be28e6f950ffa2fb719fd585aa026827c3866d488ab166'
if __name__=='__main__': main()
