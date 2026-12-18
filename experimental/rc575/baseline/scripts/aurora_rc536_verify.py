"""RC5.3.6: independent reference calculations and certificate audit; lab only."""
import argparse, hashlib, json, unittest, random
from fractions import Fraction as F
from pathlib import Path
from datetime import datetime
import aurora_rc530_math as mathcore
import aurora_rc531_dimensions as dims
import aurora_rc532_guardian as guardian
import aurora_rc533_symbolic as symbolic
import aurora_rc534_numerical as numerical
import aurora_rc535_discovery as discovery


def require(ok, message):
    if not ok: raise ValueError(message)


def equal(actual, expected):
    require(F(actual)==F(expected), 'reference mismatch')


def certificate(coeff, a, b, tol, r):
    # Direct power sum, rather than the primary solver's Horner evaluation.
    def p(x): return sum(F(c)*x**(len(coeff)-i-1) for i,c in enumerate(coeff))
    lo,hi,m=map(F,(r['lower'],r['upper'],r['estimate']))
    require(F(a)<=lo<=hi<=F(b) and m==(lo+hi)/2,'invalid bracket')
    equal(r['residual'],p(m))
    state=r['state']
    require(r['unique_root_certified'] is False,'unsupported uniqueness')
    if state=='NO_SIGN_BRACKET':
        require(lo==F(a) and hi==F(b) and p(lo)*p(hi)>0 and r['absolute_error_bound'] is None and r['root_existence_certified'] is False and r['tolerance_met'] is False,'invalid no-bracket claim')
        return
    require(state in ('EXACT_ROOT','BRACKET_TOLERANCE_MET','ITERATION_LIMIT'),'unknown state')
    require(p(lo)*p(hi)<=0 and r['root_existence_certified'] is True,'root not bracketed')
    equal(r['absolute_error_bound'],(hi-lo)/2)
    if state=='EXACT_ROOT': require(lo==hi and p(lo)==0,'false exact root')
    else: require(lo<hi,'collapsed bracket')
    met=(hi-lo)/2<=F(tol)
    require(r['tolerance_met'] is met and met==(state!='ITERATION_LIMIT'),'false tolerance claim')


def run_checks():
    counts={k:0 for k in ('arithmetic','dimensions','formula_guard','affine','polynomial')}
    rng=random.Random(536)
    for _ in range(50):
        a,b,c=[rng.randint(1,1000) for _ in range(3)]
        equal(mathcore.calculate('a/b+c/b',dict(a=str(a),b=str(b),c=str(c))),F(a+c,b)); counts['arithmetic']+=1
        equal(dims.convert(f'{a}*mm*{b}*cm','m2'),F(a*b,100000)); counts['dimensions']+=1
        equal(guardian.calculate('prismatic_volume',{'area':f'{a}*m2','thickness':f'{b}*mm'},'constant_cross_section')['result'],F(a*b,1000)); counts['formula_guard']+=1
        r=symbolic.solve(f'{a}*x+{b}={a*c+b}'); require(r['state']=='UNIQUE_SOLUTION','wrong affine state');equal(r['solution'],c);equal(a*F(r['solution'])+b,a*c+b);counts['affine']+=1
        coeff=['1','0',str(-a)];r=numerical.solve(coeff,'0','100','0.00000001');certificate(coeff,'0','100','0.00000001',r);require(r['tolerance_met'] is True,'convergence required');counts['polynomial']+=1
    return counts


class Tests(unittest.TestCase):
    def test_reference(self): self.assertEqual(sum(run_checks().values()),250)
    def test_mismatch(self):
        with self.assertRaises(ValueError): equal('1/2','2/3')
    def test_false_residual(self):
        r=numerical.solve(['1','0','-2'],'1','2');r['residual']='0'
        with self.assertRaises(ValueError): certificate(['1','0','-2'],'1','2','0.00000001',r)
    def test_false_bound(self):
        r=numerical.solve(['1','0','-2'],'1','2');r['absolute_error_bound']='0'
        with self.assertRaises(ValueError): certificate(['1','0','-2'],'1','2','0.00000001',r)
    def test_false_unique(self):
        r=numerical.solve(['1','0','-2'],'1','2');r['unique_root_certified']=True
        with self.assertRaises(ValueError): certificate(['1','0','-2'],'1','2','0.00000001',r)
    def test_no_bracket(self): certificate(['1','-2','1'],'0','2','0.00000001',numerical.solve(['1','-2','1'],'0','2'))
    def test_limit(self): certificate(['1','0','-2'],'1','2','0.00000001',numerical.solve(['1','0','-2'],'1','2',max_iterations=1))
    def test_exact(self): certificate(['1','-2'],'0','4','0.00000001',numerical.solve(['1','-2'],'0','4'))


def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');a=p.parse_args()
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not t.wasSuccessful(): raise SystemExit(1)
    if a.test:return
    require(a.root is not None,'root required')
    ev=a.root/'learning/evaluations'
    src=ev/'rc535_discovery_20261202-013033-778271.json'
    r,h=discovery.read(src)
    require(r.get('state')=='FORMULA_CANDIDATE_INVENTORY_COMPLETED' and all(r.get(k) is False for k in discovery.GATES),'unsafe discovery report')
    require(type(r.get('formulas_approved')) is int and r['formulas_approved']==0 and type(r.get('claims_verified')) is int and r['claims_verified']==0,'unsafe approvals')
    original=ev/'rc529_reasoning_20261202-012046-284311.json';reason,rh=discovery.read(original)
    require(r.get('source_report')==original.name and r.get('source_report_sha256')==rh,'source hash mismatch')
    rebuilt=discovery.discover(reason)
    require(all(r.get(k)==v for k,v in rebuilt.items()),'candidate inventory mismatch')
    require(all(c.get('execution_authorized') is False for c in rebuilt['candidates']),'unsafe candidate')
    counts=run_checks()
    require(discovery.read(src)[1]==h and discovery.read(original)[1]==rh,'reports changed')
    modules=[mathcore,dims,guardian,symbolic,numerical,discovery]
    data=dict(version='0.9.0-rc5.3.6-independent-verification-lab',state='MATHEMATICAL_REFERENCE_AUDIT_PASSED',checks=counts,total_checks=sum(counts.values()),unit_tests=t.testsRun,source_report_sha256=h,reasoning_report_sha256=rh,modules={Path(m.__file__).name:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in modules},candidate_states=[{'page':c['page'],'chunk':c['chunk'],'state':c['state']} for c in rebuilt['candidates']],review_chunks=rebuilt['review_chunks'],claims_verified=0,formulas_approved=0,engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0)
    dest=ev/f'rc536_verify_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('REFERENCE CHECKS:',data['total_checks']);print('CANDIDATES:',data['candidate_states']);print('FORMULAS APPROVED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
