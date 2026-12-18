"""Offline, fail-closed laboratory eligibility gate; not engineering certification."""
import argparse, hashlib, json, math, unittest
from pathlib import Path
from datetime import datetime, timezone

BUILDER='01bf4844e0bb7e5f41be28e6f950ffa2fb719fd585aa026827c3866d488ab166'
VALIDATOR='c51756d193d0980be92e456b2c4d3cd1f7d3d160435bf406ccd22f75291a2c8b'
FLAGS=('engineering_verified','production_ready','training_authorized','code_execution_authorized','research_authorized')
CHECKS={'mixed_modes','constant_forcing','asymmetric_profile','high_frequency','maximum_principle','zero_boundaries'}
def sha(raw): return hashlib.sha256(raw).hexdigest()
def require(ok, msg):
    if not ok: raise ValueError(msg)
def number(x): return type(x) in (int,float) and math.isfinite(x)
def gate(b,v,bhash):
    require(b.get('state')=='EXPERIMENTAL_ENGINE_LAB_PASSED' and v.get('state')=='INDEPENDENT_NUMERICAL_LAB_PASSED','upstream state')
    require(b.get('engine_id')=='diffusion_1d_constant_dirichlet_v0','engine identity')
    require(b.get('script_sha256')==v.get('builder_sha256')==BUILDER and v.get('validator_sha256')==VALIDATOR and v.get('input_sha256')==bhash,'provenance mismatch')
    for r,n in ((b,12),(v,4)):
        require(r.get('tests_passed') is True and type(r.get('unit_tests')) is int and r['unit_tests']==n,'unit tests')
        require(all(r.get(f) is False for f in FLAGS),'authorization flags')
        require(all(type(r.get(f)) is int and r[f]==0 for f in ('claims_verified','approved_engines')),'approval flags')
    require(set(b['benchmarks'])=={'sine_decay','manufactured'},'benchmark identity')
    for r in b['benchmarks'].values():
        levels=r['levels']; orders=r['observed_orders']
        require(r.get('passed') is True and [x['N'] for x in levels]==[20,40,80] and len(orders)==2,'benchmark shape')
        e=[x['max_error'] for x in levels]
        require(all(number(x) and x>0 for x in e) and e[-1]<1e-4,'benchmark errors')
        require(all(number(p) and 1.8<=p<=2.2 and abs(p-math.log2(a/c))<1e-9 for p,a,c in zip(orders,e,e[1:])),'convergence')
    rows=v['checks']; require(len(rows)==6 and {r['name'] for r in rows}==CHECKS,'check identity')
    for r in rows:
        require(r.get('passed') is True,'failed check')
        if r['name'] not in {'maximum_principle','zero_boundaries'}:
            x=r.get('max_error'); require(number(x) and 0<=x<1e-10,'oracle error')
    return True

def fixture():
    common=dict(tests_passed=True,claims_verified=0,approved_engines=0,**dict.fromkeys(FLAGS,False))
    b=dict(common,state='EXPERIMENTAL_ENGINE_LAB_PASSED',engine_id='diffusion_1d_constant_dirichlet_v0',script_sha256=BUILDER,unit_tests=12,benchmarks={k:dict(passed=True,levels=[dict(N=n,max_error=e) for n,e in zip((20,40,80),(.0004,.0001,.000025))],observed_orders=[2,2]) for k in ('sine_decay','manufactured')})
    v=dict(common,state='INDEPENDENT_NUMERICAL_LAB_PASSED',builder_sha256=BUILDER,validator_sha256=VALIDATOR,input_sha256='test',unit_tests=4,checks=[dict(name=k,passed=True,max_error=0.) for k in sorted(CHECKS)])
    return b,v,'test'
class Tests(unittest.TestCase):
    def test_valid(self): self.assertTrue(gate(*fixture()))
    def reject(self, mutate):
        b,v,h=fixture(); mutate(b,v)
        with self.assertRaises((ValueError,KeyError,TypeError)): gate(b,v,h)
    def test_hash(self): self.reject(lambda b,v:v.update(input_sha256='wrong'))
    def test_state(self): self.reject(lambda b,v:b.update(state='wrong'))
    def test_flags(self): self.reject(lambda b,v:v.update(production_ready=True))
    def test_missing(self): self.reject(lambda b,v:v['checks'].pop())
    def test_duplicate(self): self.reject(lambda b,v:v['checks'].__setitem__(0,v['checks'][1]))
    def test_failed(self): self.reject(lambda b,v:v['checks'][0].update(passed=False))
    def test_nan(self): self.reject(lambda b,v:next(r for r in v['checks'] if r['name']=='mixed_modes').update(max_error=float('nan')))
    def test_order(self): self.reject(lambda b,v:b['benchmarks']['sine_decay'].update(observed_orders=[1.9,2]))
    def test_approval(self): self.reject(lambda b,v:b.update(approved_engines=1))
def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--builder-report',required=True); p.add_argument('--report',required=True); p.add_argument('--builder',required=True); p.add_argument('--validator',required=True); a=p.parse_args()
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True)
    def read(path,prefix):
        s=Path(path).resolve(strict=True); require(s.parent==folder and s.name.startswith(prefix),'unexpected report path'); require(s.stat().st_size<=1000000,'report size'); return s.read_bytes()
    tests=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)); require(tests.wasSuccessful(),'self tests failed')
    br=read(a.builder_report,'rc564_builder_'); vr=read(a.report,'rc565_validator_')
    require(sha(Path(a.builder).read_bytes())==BUILDER and sha(Path(a.validator).read_bytes())==VALIDATOR,'source file mismatch')
    gate(json.loads(br),json.loads(vr),sha(br))
    out=dict(state='LAB_ELIGIBILITY_PASSED',engine_id='diffusion_1d_constant_dirichlet_v0',scope='constant positive diffusivity, 1D, homogeneous Dirichlet boundaries, FTCS; tested cases only',builder_report_sha256=sha(br),validator_report_sha256=sha(vr),builder_sha256=BUILDER,validator_sha256=VALIDATOR,unit_tests=tests.testsRun,tests_passed=True,lab_eligible_engines=1,approved_engines=0,claims_verified=0,**dict.fromkeys(FLAGS,False))
    dest=folder/('rc566_certifier_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(out,f,indent=2,allow_nan=False)
    print('STATE:',out['state']); print('LAB ELIGIBLE ENGINES: 1'); print('APPROVED ENGINES: 0'); print('REPORT:',dest)
if __name__=='__main__': main()
