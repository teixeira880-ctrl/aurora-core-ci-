"""RC5.3.7: reproduce mathematical checkpoint; no production authorization."""
import argparse, hashlib, json, unittest
from pathlib import Path
from datetime import datetime
import aurora_rc536_verify as v
m,d,g,s,n,f=v.mathcore,v.dims,v.guardian,v.symbolic,v.numerical,v.discovery
MODULES=[m,d,g,s,n,f,v]
SPECS=[('rc530_math_20261202-012216-586345.json','EXACT_RATIONAL_ARITHMETIC_LAB_PASSED',6,8,13),('rc531_dimensions_20261202-012411-521067.json','EXACT_DIMENSIONAL_ALGEBRA_LAB_PASSED',8,12,14),('rc532_guardian_20261202-012541-879955.json','FORMULA_CONDITION_GUARD_LAB_PASSED',6,7,13),('rc533_symbolic_20261202-012716-258602.json','EXACT_AFFINE_EQUATION_LAB_PASSED',6,8,13),('rc534_numerical_20261202-012852-187780.json','POLYNOMIAL_ROOT_BRACKET_LAB_PASSED',9,6,8),('rc535_discovery_20261202-013033-778271.json','FORMULA_CANDIDATE_INVENTORY_COMPLETED',8,None,None),('rc536_verify_20261202-013214-182549.json','MATHEMATICAL_REFERENCE_AUDIT_PASSED',8,None,None)]
def require(ok,msg):
    if not ok: raise ValueError(msg)
def integer(r,k,x): require(type(r.get(k)) is int and r[k]==x,k+' mismatch')
def gate(r):
    for k in ('engineering_verified','production_ready','training_authorized'): require(r.get(k) is False,k+' unsafe')
    integer(r,'network_calls',0)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def audit(ev):
    records=[]; hashes={}
    for i,(name,state,tests,refs,bad) in enumerate(SPECS):
        r,h=f.read(ev/name);hashes[name]=h;records.append(r)
        require(r.get('state')==state,'state mismatch: '+name);gate(r);integer(r,'unit_tests',tests)
        if refs is not None:
            require(isinstance(r.get('reference_cases'),list) and len(r['reference_cases'])==refs,'reference count')
            integer(r,'invalid_input_cases' if i==4 else 'rejection_cases',bad)
        if i in (0,1):integer(r,'identity_cases',50)
        if i in (3,4):integer(r,'generated_cases',50)
    a,b,c,e,p,disc,ver=records
    expected=[[{'expression':x,'variables':y,'expected':z,'actual':str(m.calculate(x,y))} for x,y,z in m.CASES],[{'expression':x,'target':y,'expected':z,'actual':str(d.convert(x,y))} for x,y,z in d.CASES],[g.calculate(x,y,z) for x,y,z,_ in g.CASES],[s.solve(x,y,z) for x,y,z,_ in s.CASES],[n.check_reference(x) for x in n.CASES]]
    for r,exp in zip(records,expected):require(r['reference_cases']==exp,'reference reproduction mismatch')
    src='rc529_reasoning_20261202-012046-284311.json';reason,h=f.read(ev/src);hashes[src]=h
    require(disc.get('source_report')==src and disc.get('source_report_sha256')==h,'reason provenance mismatch')
    rebuilt=f.discover(reason);require(all(disc.get(k)==val for k,val in rebuilt.items()),'discovery mismatch')
    require(all(disc.get(k) is False for k in f.GATES),'discovery gates')
    for r in (disc,ver):integer(r,'claims_verified',0);integer(r,'formulas_approved',0)
    require(ver.get('source_report_sha256')==hashes[SPECS[5][0]] and ver.get('reasoning_report_sha256')==h,'verification provenance')
    mods={Path(x.__file__).name:digest(Path(x.__file__)) for x in MODULES}
    require(ver.get('modules')=={k:val for k,val in mods.items() if k!=Path(v.__file__).name},'module hash mismatch')
    counts=v.run_checks();require(ver.get('checks')==counts,'reference checks mismatch');integer(ver,'total_checks',250)
    candidates=[{'page':x['page'],'chunk':x['chunk'],'state':x['state']} for x in rebuilt['candidates']]
    require(len(candidates)==4 and all(x['state']=='TRANSCRIPTION_REVIEW_REQUIRED' for x in candidates),'candidate states')
    require(ver.get('candidate_states')==candidates and ver.get('review_chunks')==rebuilt['review_chunks']==6,'candidate mismatch')
    require(all(f.read(ev/k)[1]==val for k,val in hashes.items()),'input changed')
    return dict(reports=hashes,modules=mods,reference_checks=counts,total_reference_checks=sum(counts.values()),candidate_states=candidates,review_chunks=6)
class Tests(unittest.TestCase):
    def test_gate(self):gate(dict(engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0))
    def test_unsafe(self):
        with self.assertRaises(ValueError):gate(dict(engineering_verified=False,production_ready=True,training_authorized=False,network_calls=0))
    def test_numeric(self):
        with self.assertRaises(ValueError):integer({'n':False},'n',0)
    def test_reference(self):self.assertEqual(sum(v.run_checks().values()),250)
    def test_missing(self):
        with self.assertRaises((ValueError,OSError)):audit(Path('__nonexistent_rc537__'))
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');args=p.parse_args()
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(x.Tests) for x in MODULES]+[unittest.defaultTestLoader.loadTestsFromTestCase(Tests)])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    if args.test:return
    require(args.root is not None,'root required');ev=args.root/'learning/evaluations';data=audit(ev)
    data.update(version='0.9.0-rc5.3.7-mathematical-consolidation-lab',state='MATHEMATICAL_CHECKPOINT_PASSED',unit_tests=result.testsRun,claims_verified=0,formulas_approved=0,engineering_verified=False,production_ready=False,training_authorized=False,license_audit_complete=False,network_calls=0)
    dest=ev/f'rc537_consolidate_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with dest.open('x',encoding='utf-8') as out:json.dump(data,out,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('REPORTS:',len(data['reports']));print('REFERENCE CHECKS:',data['total_reference_checks']);print('FORMULAS APPROVED: 0');print('REPORT:',dest)
if __name__=='__main__':main()
