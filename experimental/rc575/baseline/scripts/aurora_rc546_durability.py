"""RC5.4.6: synthetic bounded discrete degradation. Not a service life prediction."""
import argparse, hashlib, json, unittest
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc543_thermal import quantity
from aurora_rc530_math import bounded

ASSUMPTIONS=('synthetic_calibration','constant_environment','constant_rate','no_recovery','no_coupled_damage')
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def fixture():
    return dict(initial='100*MPa',unit='MPa',loss_per_step='2*percent',step_duration='24*h',elapsed='240*h',calibration_steps=20,model='DISCRETE_MULTIPLICATIVE')
def calculate(spec, assumptions):
    if not isinstance(assumptions,dict) or set(assumptions)!=set(ASSUMPTIONS) or any(v is not True for v in assumptions.values()): raise ValueError('explicit synthetic assumptions required')
    if not isinstance(spec,dict) or set(spec)!=set(fixture()): raise ValueError('schema')
    if spec['unit'] not in ('MPa','Pa','W/(m*K)','kg/m3'): raise ValueError('unit not supported')
    if spec['model'] not in ('LINEAR','DISCRETE_MULTIPLICATIVE'): raise ValueError('model')
    initial=quantity(spec['initial'],spec['unit'],True).value
    scale=quantity(spec['unit'],spec['unit'],True).value
    loss=quantity(spec['loss_per_step'],'one').value
    duration=quantity(spec['step_duration'],'s',True).value
    elapsed=quantity(spec['elapsed'],'s').value
    horizon=spec['calibration_steps']
    if type(horizon) is not int or not 1<=horizon<=256: raise ValueError('calibration horizon')
    if not 0<=loss<=1 or elapsed<0: raise ValueError('range')
    steps=elapsed/duration
    if steps.denominator!=1 or steps>horizon: raise ValueError('outside discrete calibration domain')
    n=int(steps)
    if spec['model']=='LINEAR':
        retention=1-n*loss
        if retention<0: raise ValueError('linear model outside nonnegative domain')
    else:
        base=1-loss
        if n and max(base.numerator.bit_length(),base.denominator.bit_length())*n>12000: raise ValueError('power budget')
        retention=base**n
    value=bounded(initial*retention/scale)
    if not 0<=retention<=1: raise ValueError('retention invariant')
    return dict(model=spec['model'],steps=n,retention=str(retention),remaining_value=str(value),unit=spec['unit'],engineering_verified=False,service_life_verified=False,production_ready=False)
class Tests(unittest.TestCase):
    def run_case(self,**kw): return calculate(fixture()|kw,conditions())
    def test_reference(self): self.assertEqual(F(self.run_case()['remaining_value']),100*F(49,50)**10)
    def test_linear(self): self.assertEqual(self.run_case(model='LINEAR')['remaining_value'],'80')
    def test_zero(self): self.assertEqual(self.run_case(elapsed='0*s')['remaining_value'],'100')
    def test_no_loss(self): self.assertEqual(self.run_case(loss_per_step='0')['retention'],'1')
    def test_full_loss(self): self.assertEqual(self.run_case(loss_per_step='1')['remaining_value'],'0')
    def test_domain(self):
        for kw in ({'elapsed':'241*h'},{'elapsed':'504*h'},{'elapsed':'-1*h'},{'calibration_steps':True},{'model':'LINEAR','loss_per_step':'0.2'}):
            with self.assertRaises(ValueError): self.run_case(**kw)
    def test_units(self):
        for kw in ({'initial':'100*m'},{'elapsed':'2*kg'},{'loss_per_step':'1*m'},{'step_duration':'0*s'}):
            with self.assertRaises(ValueError): self.run_case(**kw)
    def test_range(self):
        for v in ('-0.1','1.1'):
            with self.assertRaises(ValueError): self.run_case(loss_per_step=v)
    def test_conditions(self):
        for v in (False,1,None):
            with self.assertRaises(ValueError): calculate(fixture(),conditions()|{'synthetic_calibration':v})
    def test_generated(self):
        for n in range(1,51):
            r=self.run_case(elapsed=f'{n*24}*h',calibration_steps=50,loss_per_step='1/100')
            self.assertEqual(F(r['retention']),F(99**n,100**n))
            self.assertEqual(F(r['remaining_value']),100*F(99**n,100**n))
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    data=dict(version='0.9.0-rc5.4.6-durability-lab',state='SYNTHETIC_DISCRETE_DEGRADATION_LAB_PASSED',inputs=fixture(),assumptions=conditions(),results=calculate(fixture(),conditions()),linear_reference=calculate(fixture()|{'model':'LINEAR'},conditions()),unit_tests=r.testsRun,generated_cases=50,synthetic_only=True,engineering_verified=False,service_life_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);path=dest/('rc546_durability_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f: json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',path)
if __name__=='__main__':main()
