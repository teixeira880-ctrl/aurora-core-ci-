"""RC5.5.5: exact synthetic energy accounting; no real thermodynamic certification."""
import argparse, hashlib, json, unittest
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc554_fluids import qty, gate, conditions, flags
from aurora_rc530_math import bounded
POWER={'constant_power','synthetic'}
HEAT={'constant_specific_heat','no_phase_change','fixed_mass','synthetic'}
BALANCE={'closed_system','all_energy_transfers_declared','kinetic_potential_change_zero','synthetic'}
EFF={'steady_conversion','no_storage_change','all_input_accounted','synthetic'}
def power_energy(power,duration,assumptions):
    gate(assumptions,POWER)
    p,t=qty(power,'W'),qty(duration,'s')
    if p<0 or t<0: raise ValueError('domain')
    return dict(energy_J=str(bounded(p*t)),**flags())
def sensible_heat(mass,specific_heat,temperature_difference,assumptions):
    gate(assumptions,HEAT)
    m,c,d=qty(mass,'kg'),qty(specific_heat,'J/(kg*K)'),qty(temperature_difference,'K')
    if m<=0 or c<=0: raise ValueError('domain')
    return dict(heat_J=str(bounded(m*c*d)),**flags())
def balance(heat_in,work_out,assumptions):
    gate(assumptions,BALANCE)
    q,w=qty(heat_in,'J'),qty(work_out,'J')
    return dict(internal_energy_change_J=str(bounded(q-w)),sign_convention='HEAT_IN_POSITIVE_WORK_OUT_POSITIVE',**flags())
def efficiency(input_energy,useful_energy,assumptions):
    gate(assumptions,EFF)
    i,o=qty(input_energy,'J'),qty(useful_energy,'J')
    if i<=0 or not 0<=o<=i: raise ValueError('domain')
    return dict(efficiency=str(bounded(o/i)),other_energy_J=str(bounded(i-o)),**flags())
def reference():
    return dict(power=power_energy('2000*W','600*s',conditions(POWER)),heat=sensible_heat('10*kg','4200*J/(kg*K)','20*K',conditions(HEAT)),balance=balance('1200000*J','360000*J',conditions(BALANCE)),efficiency=efficiency('1200000*J','840000*J',conditions(EFF)))
class Tests(unittest.TestCase):
    def test_reference(self):
        r=reference();self.assertEqual(r['power']['energy_J'],'1200000');self.assertEqual(r['heat']['heat_J'],'840000');self.assertEqual(r['balance']['internal_energy_change_J'],'840000');self.assertEqual(r['efficiency']['efficiency'],'7/10')
    def test_cooling(self): self.assertEqual(sensible_heat('2*kg','100*J/(kg*K)','-5*K',conditions(HEAT))['heat_J'],'-1000')
    def test_signed_balance(self): self.assertEqual(balance('-10*J','-20*J',conditions(BALANCE))['internal_energy_change_J'],'10')
    def test_zero(self):
        self.assertEqual(power_energy('0*W','0*s',conditions(POWER))['energy_J'],'0');self.assertEqual(sensible_heat('1*kg','1*J/(kg*K)','0*K',conditions(HEAT))['heat_J'],'0');self.assertEqual(efficiency('1*J','0*J',conditions(EFF))['efficiency'],'0')
    def test_perfect(self): self.assertEqual(efficiency('1*J','1*J',conditions(EFF))['other_energy_J'],'0')
    def test_domain(self):
        for p,t in [('-1*W','1*s'),('1*W','-1*s')]:
            with self.assertRaises(ValueError): power_energy(p,t,conditions(POWER))
        for i,o in [(0,0),(1,2),(1,-1)]:
            with self.assertRaises(ValueError): efficiency(f'{i}*J',f'{o}*J',conditions(EFF))
        for m,c in [(0,1),(1,0),(-1,1),(1,-1)]:
            with self.assertRaises(ValueError): sensible_heat(f'{m}*kg',f'{c}*J/(kg*K)','1*K',conditions(HEAT))
    def test_dimensions(self):
        with self.assertRaises(ValueError): power_energy('1*J','1*s',conditions(POWER))
        with self.assertRaises(ValueError): sensible_heat('1*kg','1*J/kg','1*K',conditions(HEAT))
    def test_conditions(self):
        for a in ({},conditions(POWER)|{'synthetic':1},conditions(POWER)|{'approved':True}):
            with self.assertRaises(ValueError): power_energy('1*W','1*s',a)
    def test_generated(self):
        for n in range(1,51):
            r=power_energy(f'{n}*W','60*s',conditions(POWER));self.assertEqual(F(r['energy_J']),60*n)
            r=efficiency(f'{100*n}*J',f'{30*n}*J',conditions(EFF));self.assertEqual(F(r['efficiency']),F(3,10));self.assertEqual(F(r['other_energy_J']),70*n)
            self.assertEqual(F(sensible_heat(f'{n}*kg','200*J/(kg*K)','5*K',conditions(HEAT))['heat_J']),1000*n)
    def test_gate(self):
        for r in reference().values():
            for k in flags(): self.assertIs(r[k],False)
    def test_invalid(self):
        for s in ('1/0*W','__import__(x)','1+'*300+'W'):
            with self.assertRaises(ValueError): power_energy(s,'1*s',conditions(POWER))
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    data=dict(state='SYNTHETIC_ENERGY_BALANCE_LAB_PASSED',unit_tests=r.testsRun,generated_cases=50,results=reference(),network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),**flags())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc555_energy_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
