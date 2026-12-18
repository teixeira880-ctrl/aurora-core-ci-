"""RC5.3.2: bounded formula catalogue, not engineering certification."""
import argparse,json,unittest
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate

# Each entry: expression, required dimensions, allowed application, target.
CAT={
 'prismatic_volume':('area*thickness',{'area':'m2','thickness':'m'},'constant_cross_section','m3'),
 'order_volume':('volume*(1+waste)',{'volume':'m3','waste':'one'},'explicit_allowance','m3'),
 'mean_stress':('force/area',{'force':'N','area':'m2'},'mean_normal_stress_only','Pa'),
 'homogeneous_mass':('density*volume',{'density':'kg/m3','volume':'m3'},'uniform_density','kg'),
 'average_speed':('distance/duration',{'distance':'m','duration':'s'},'distance_over_elapsed_time','m/s'),
}
def calculate(name,inputs,condition):
    if name not in CAT: raise ValueError('unknown formula')
    expr,required,context,target=CAT[name]
    if condition!=context: raise ValueError('application condition missing or unsupported')
    if not isinstance(inputs,dict) or set(inputs)!=set(required): raise ValueError('input fields mismatch')
    env={}
    for key,unit in required.items():
        q=evaluate(inputs[key]); expected=evaluate(unit)
        if q.dim!=expected.dim: raise ValueError('dimension mismatch: '+key)
        if key=='waste':
            if not 0<=q.value<=1: raise ValueError('allowance outside lab range 0-100%')
        elif key in ('force',): pass # signed average stress
        elif key=='distance':
            if q.value<0: raise ValueError('negative distance')
        elif q.value<=0: raise ValueError('positive input required: '+key)
        env[key]=q
    result=evaluate(expr,env); u=evaluate(target)
    if result.dim!=u.dim: raise ValueError('output dimension mismatch')
    return {'formula':name,'inputs':inputs,'condition_declared':condition,'result':str(result.value/u.value),'unit':target,'condition_independently_verified':False,'engineering_verified':False,'production_ready':False}
CASES=[('prismatic_volume',{'area':'240*m2','thickness':'180*mm'},'constant_cross_section','216/5'),('order_volume',{'volume':'43.2*m3','waste':'7*percent'},'explicit_allowance','5778/125'),('mean_stress',{'force':'12*kN','area':'300*mm*200*mm'},'mean_normal_stress_only','200000'),('mean_stress',{'force':'-12*kN','area':'0.06*m2'},'mean_normal_stress_only','-200000'),('homogeneous_mass',{'density':'2500*kg/m3','volume':'2*m3'},'uniform_density','5000'),('average_speed',{'distance':'72*km','duration':'1*h'},'distance_over_elapsed_time','20'),('average_speed',{'distance':'0*m','duration':'1*s'},'distance_over_elapsed_time','0')]
BAD=[('prismatic_volume',{'area':'240*m2','thickness':'180*kg'},'constant_cross_section'),('prismatic_volume',{'area':'0*m2','thickness':'180*mm'},'constant_cross_section'),('prismatic_volume',{'area':'240*m2','thickness':'-180*mm'},'constant_cross_section'),('prismatic_volume',{'area':'240*m2'},'constant_cross_section'),('prismatic_volume',{'area':'240*m2','thickness':'180*mm'},'unknown'),('order_volume',{'volume':'1*m3','waste':'-1*percent'},'explicit_allowance'),('order_volume',{'volume':'1*m3','waste':'101*percent'},'explicit_allowance'),('mean_stress',{'force':'12*kN','area':'0*m2'},'mean_normal_stress_only'),('mean_stress',{'force':'12*kN','area':'1*m2'},'structural_capacity'),('average_speed',{'distance':'1*m','duration':'0*s'},'distance_over_elapsed_time'),('average_speed',{'distance':'-1*m','duration':'1*s'},'distance_over_elapsed_time'),('unknown',{},'unknown'),('homogeneous_mass',{'density':'1*kg/m3','volume':'1*m3','extra':'1'},'uniform_density')]
class Tests(unittest.TestCase):
 def test_reference(self):
  for n,i,c,v in CASES: self.assertEqual(calculate(n,i,c)['result'],v)
 def test_reject(self):
  for n,i,c in BAD:
   with self.subTest(n=n,i=i),self.assertRaises(ValueError): calculate(n,i,c)
 def test_gates(self):
  for n,i,c,v in CASES:
   r=calculate(n,i,c)
   for k in ('condition_independently_verified','engineering_verified','production_ready'): self.assertIs(r[k],False)
 def test_allowance_boundaries(self):
  for w,v in [('0','1'),('100*percent','2')]: self.assertEqual(calculate('order_volume',{'volume':'1*m3','waste':w},'explicit_allowance')['result'],v)
 def test_units(self):
  self.assertEqual(calculate('prismatic_volume',{'area':'10000*cm2','thickness':'1000*mm'},'constant_cross_section')['result'],'1')
 def test_injection(self):
  with self.assertRaises(ValueError): calculate('prismatic_volume',{'area':'f(m2)','thickness':'m'},'constant_cross_section')
def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
 r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
 if not r.wasSuccessful(): raise SystemExit(1)
 data={'version':'0.9.0-rc5.3.2-formula-guardian-lab','state':'FORMULA_CONDITION_GUARD_LAB_PASSED','reference_cases':[calculate(n,i,c) for n,i,c,v in CASES],'rejection_cases':len(BAD),'unit_tests':r.testsRun,'formula_count':len(CAT),'engineering_verified':False,'production_ready':False,'training_authorized':False,'network_calls':0}
 dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
 path=dest/('rc532_guardian_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
 with path.open('x',encoding='utf-8') as f: json.dump(data,f,indent=2)
 print('STATE:',data['state']);print('FORMULAS:',len(CAT));print('REFERENCE CASES:',len(CASES));print('REJECTION CASES:',len(BAD));print('REPORT:',path)
if __name__=='__main__':main()
