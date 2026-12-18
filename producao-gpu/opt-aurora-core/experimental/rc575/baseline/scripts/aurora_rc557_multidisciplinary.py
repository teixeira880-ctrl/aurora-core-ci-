"""RC5.5.7: fixed synthetic electrical-to-thermal workflow, exact arithmetic."""
import argparse, hashlib, json, unittest
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
import aurora_rc556_electrical as el
import aurora_rc555_energy as en
from aurora_rc554_fluids import qty, gate, conditions, flags
from aurora_rc530_math import bounded
ASSUMPTIONS={'synthetic','constant_dc_power','all_resistor_heat_reaches_target','no_other_energy_transfer','constant_specific_heat','no_phase_change'}
def digest(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def expr(v,unit):
    return f'({bounded(v)})*{unit}'
def workflow(voltage,resistors,topology,duration,mass,specific_heat,assumptions):
    gate(assumptions,ASSUMPTIONS)
    t,m,c=qty(duration,'s'),qty(mass,'kg'),qty(specific_heat,'J/(kg*K)')
    if t<0 or m<=0 or c<=0: raise ValueError('domain')
    inp=dict(voltage=voltage,resistors=resistors,topology=topology,duration=duration,mass=mass,specific_heat=specific_heat,assumptions=assumptions)
    stages=[]
    def record(name,output,parents,module):
        if any(output.get(k) is not False for k in flags()): raise ValueError('unsafe stage flags')
        node=dict(name=name,output=output,parents=parents,module_sha256=hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest())
        node['sha256']=digest(node);stages.append(node);return node['sha256']
    e=el.circuit(voltage,resistors,topology,conditions(el.ASSUMPTIONS))
    p=F(e['source_power_W'])
    if F(e['power_residual_W'])!=0 or sum(F(b['power_W']) for b in e['branches'])!=p: raise ValueError('electrical balance')
    h1=record('electrical',e,[digest(inp)],el)
    energy=en.power_energy(expr(p,'W'),duration,conditions(en.POWER)); E=F(energy['energy_J'])
    if E!=bounded(p*t): raise ValueError('energy balance')
    h2=record('energy',energy,[h1,digest(inp)],en)
    delta=bounded(E/bounded(m*c))
    heat=en.sensible_heat(mass,specific_heat,expr(delta,'K'),conditions(en.HEAT))
    if F(heat['heat_J'])!=E: raise ValueError('thermal balance')
    heat=dict(heat,temperature_rise_K=str(delta),energy_residual_J='0')
    record('thermal',heat,[h2,digest(inp)],en)
    return dict(state='SYNTHETIC_WORKFLOW_COMPLETED',input_sha256=digest(inp),stages=stages,**flags())
def run(**kw):
    x=dict(voltage='12*V',resistors=['6*ohm','3*ohm'],topology='PARALLEL',duration='60*s',mass='2*kg',specific_heat='1000*J/(kg*K)',assumptions=conditions(ASSUMPTIONS));x.update(kw);return workflow(**x)
class Tests(unittest.TestCase):
    def test_reference(self):
        s=run()['stages'];self.assertEqual(s[0]['output']['source_power_W'],'72');self.assertEqual(s[1]['output']['energy_J'],'4320');self.assertEqual(s[2]['output']['temperature_rise_K'],'54/25')
    def test_series(self): self.assertEqual(run(topology='SERIES')['stages'][2]['output']['temperature_rise_K'],'12/25')
    def test_zero(self): self.assertEqual(run(voltage='0*V')['stages'][2]['output']['temperature_rise_K'],'0')
    def test_duration_zero(self): self.assertEqual(run(duration='0*s')['stages'][2]['output']['temperature_rise_K'],'0')
    def test_invalid(self):
        for kw in [dict(mass='0*kg'),dict(duration='-1*s'),dict(specific_heat='0*J/(kg*K)'),dict(resistors=['0*ohm']),dict(topology='MIXED')]:
            with self.assertRaises(ValueError):run(**kw)
    def test_units(self):
        for kw in [dict(mass='1*m'),dict(duration='1*J'),dict(specific_heat='1*W')]:
            with self.assertRaises(ValueError):run(**kw)
    def test_conditions(self):
        for a in ({},conditions(ASSUMPTIONS)|{'synthetic':False},conditions(ASSUMPTIONS)|{'approved':True}):
            with self.assertRaises(ValueError):run(assumptions=a)
    def test_hashes(self):
        r=run();prev=r['input_sha256']
        for s in r['stages']:
            self.assertIn(prev,s['parents']);self.assertEqual(s['sha256'],digest({k:v for k,v in s.items() if k!='sha256'}));prev=s['sha256']
        self.assertNotEqual(run(duration='61*s')['stages'][-1]['sha256'],prev)
    def test_flags(self):
        r=run()
        for o in [r]+[s['output'] for s in r['stages']]:
            for k in flags():self.assertIs(o[k],False)
    def test_generated(self):
        for n in range(1,51):
            s=run(duration=f'{n}*s')['stages'];self.assertEqual(F(s[2]['output']['temperature_rise_K']),F(72*n,2000));self.assertEqual(s[2]['output']['energy_residual_J'],'0')
    def test_failure_blocks(self):
        from unittest.mock import patch
        with patch.object(el,'circuit',side_effect=ValueError('failed')),patch.object(en,'power_energy') as downstream:
            with self.assertRaises(ValueError):run()
            downstream.assert_not_called()
    def test_forgery(self):
        from unittest.mock import patch
        e=el.run();e['engineering_verified']=True
        with patch.object(el,'circuit',return_value=e):
            with self.assertRaises(ValueError):run()
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(state='SYNTHETIC_MULTIDISCIPLINARY_WORKFLOW_LAB_PASSED',unit_tests=r.testsRun,generated_cases=50,results=run(),network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),**flags())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc557_multidisciplinary_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
