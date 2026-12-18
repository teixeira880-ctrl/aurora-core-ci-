"""RC5.4.3: synthetic steady one-dimensional conduction; not building certification."""
import argparse,json,unittest,hashlib
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate,Q
from aurora_rc540_materials import normalize,sample

ASSUMPTIONS=('steady_state','one_dimensional','constant_conductivity','perfect_contact','no_internal_generation','common_area')
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def fixture(): return [{'id':'A','thickness':'120*mm','conductivity':'0.12*W/(m*K)'},{'id':'B','thickness':'80*mm','conductivity':'0.04*W/(m*K)'}]
def quantity(expr,unit,positive=False):
    q=evaluate(expr)
    if q.dim!=evaluate(unit).dim or (positive and q.value<=0): raise ValueError('invalid quantity: '+unit)
    return q

def calculate(layers,area,delta,assumptions):
    if set(assumptions)!=set(ASSUMPTIONS) or any(v is not True for v in assumptions.values()): raise ValueError('conditions required')
    if not isinstance(layers,list) or not 1<=len(layers)<=32: raise ValueError('layer budget')
    a=quantity(area,'m2',True); dt=quantity(delta,'K'); ids=set(); total=quantity('0*m2*K/W','m2*K/W'); parts=[]
    for layer in layers:
        if set(layer)!={'id','thickness','conductivity'}: raise ValueError('layer schema')
        i=layer['id']
        if not isinstance(i,str) or not i or len(i)>64 or i in ids: raise ValueError('layer identity')
        ids.add(i)
        t=quantity(layer['thickness'],'m',True); k=quantity(layer['conductivity'],'W/(m*K)',True)
        r=t.mul(k,-1);total=total.add(r);parts.append((i,r))
    u=quantity('1','one').mul(total,-1); flux=u.mul(dt); power=flux.mul(a)
    drops=[(i,flux.mul(r)) for i,r in parts]
    check=quantity('0*K','K')
    for _,v in drops:check=check.add(v)
    if check!=dt: raise ValueError('temperature balance failed')
    def out(v,u):
        target=evaluate(u)
        if v.dim!=target.dim: raise ValueError('output dimension')
        return {'value':str(v.value/target.value),'unit':u}
    return {'layer_resistance':[{ 'id':i,**out(r,'m2*K/W')} for i,r in parts], 'resistance':out(total,'m2*K/W'),'conductance_per_area':out(u,'W/(m2*K)'), 'heat_flux':out(flux,'W/m2'),'heat_rate':out(power,'W'),'layer_temperature_drops':[{'id':i,**out(v,'K')} for i,v in drops]}
class Tests(unittest.TestCase):
    def run_case(self, layers=None,area='12*m2',delta='15*K',assumptions=None):return calculate(fixture() if layers is None else layers,area,delta,conditions() if assumptions is None else assumptions)
    def test_reference(self):
        r=self.run_case();self.assertEqual([r[k]['value'] for k in ('resistance','conductance_per_area','heat_flux','heat_rate')],['3','1/3','5','60']);self.assertEqual([x['value'] for x in r['layer_temperature_drops']],['5','10'])
    def test_reverse(self):self.assertEqual(self.run_case(delta='-15*K')['heat_rate']['value'],'-60')
    def test_zero(self):self.assertEqual(self.run_case(delta='0*K')['heat_rate']['value'],'0')
    def test_dimensions(self):
        for kw in ({'area':'12*m'},{'delta':'15*kg'},{'layers':[fixture()[0]|{'conductivity':'1*Pa'}]}):
            with self.assertRaises(ValueError):self.run_case(**kw)
    def test_positive(self):
        for key in ('thickness','conductivity'):
            for v in ('0','-1'):
                unit='m' if key=='thickness' else 'W/(m*K)'
                with self.assertRaises(ValueError):self.run_case(layers=[fixture()[0]|{key:v+'*'+unit}])
        with self.assertRaises(ValueError):self.run_case(area='0*m2')
    def test_assumptions(self):
        for v in (False,1,None):
            with self.assertRaises(ValueError):self.run_case(assumptions=conditions()|{'steady_state':v})
    def test_identity_budget(self):
        for layers in ([],fixture()*17,[fixture()[0]]*2):
            with self.assertRaises(ValueError):self.run_case(layers=layers)
    def test_registry(self):self.assertEqual(normalize(sample('thermal_conductivity','0.12','W/(m*K)'))['normalized_value'],'3/25')
    def test_order(self):self.assertEqual(self.run_case()['heat_rate'],self.run_case(layers=fixture()[::-1])['heat_rate'])
    def test_generated(self):
        for n in range(1,51):self.assertEqual(F(self.run_case(delta=f'{n}*K')['heat_rate']['value']),4*n)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(version='0.9.0-rc5.4.3-thermal-lab',state='SYNTHETIC_STEADY_CONDUCTION_LAB_PASSED',layers=fixture(),area='12*m2',temperature_difference='15*K',assumptions=conditions(),results=calculate(fixture(),'12*m2','15*K',conditions()),unit_tests=r.testsRun,generated_cases=50,synthetic_only=True,engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);path=dest/('rc543_thermal_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',path)
if __name__=='__main__':main()
