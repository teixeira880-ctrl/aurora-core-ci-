"""RC5.4.5: exact ideal laminate homogenization, synthetic laboratory only."""
import argparse, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from fractions import Fraction as F
from aurora_rc543_thermal import quantity

ASSUMPTIONS=('ideal_planar_layers','perfect_contact','constant_properties','isotropic_constituents','steady_conduction','common_planar_area')
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def fixture():
    return [dict(id='A',fraction='60*percent',conductivity='0.12*W/(m*K)',density='500*kg/m3'),dict(id='B',fraction='40*percent',conductivity='0.04*W/(m*K)',density='100*kg/m3')]
def calculate(parts, assumptions):
    if not isinstance(assumptions,dict) or set(assumptions)!=set(ASSUMPTIONS) or any(v is not True for v in assumptions.values()): raise ValueError('explicit conditions required')
    if not isinstance(parts,list) or not 1<=len(parts)<=32: raise ValueError('constituent budget')
    ids=set(); rows=[]
    for p in parts:
        if not isinstance(p,dict) or set(p)!={'id','fraction','conductivity','density'}: raise ValueError('constituent schema')
        i=p['id']
        if not isinstance(i,str) or not i.strip() or len(i)>64 or i in ids: raise ValueError('constituent identity')
        ids.add(i)
        f=quantity(p['fraction'],'one',True).value
        k=quantity(p['conductivity'],'W/(m*K)',True).value
        rho=quantity(p['density'],'kg/m3',True).value
        if f>1: raise ValueError('fraction range')
        rows.append((f,k,rho))
    if sum(f for f,k,r in rows)!=1: raise ValueError('volume fractions must sum exactly to one')
    perpendicular=1/sum(f/k for f,k,r in rows)
    parallel=sum(f*k for f,k,r in rows)
    density=sum(f*r for f,k,r in rows)
    if not min(k for f,k,r in rows)<=perpendicular<=parallel<=max(k for f,k,r in rows): raise ValueError('conductivity invariant')
    if not min(r for f,k,r in rows)<=density<=max(r for f,k,r in rows): raise ValueError('density invariant')
    if any(max(v.numerator.bit_length(),v.denominator.bit_length())>16384 for v in (perpendicular,parallel,density)): raise ValueError('result budget')
    return {'conductivity_perpendicular_W_mK':str(perpendicular),'conductivity_parallel_W_mK':str(parallel),'density_kg_m3':str(density),'model':'IDEAL_LAMINATE','engineering_verified':False,'production_ready':False}
class Tests(unittest.TestCase):
    def run_case(self,p=None,a=None): return calculate(fixture() if p is None else p,conditions() if a is None else a)
    def test_reference(self):
        r=self.run_case();self.assertEqual(F(r['conductivity_perpendicular_W_mK']),F(1,15));self.assertEqual(F(r['conductivity_parallel_W_mK']),F(11,125));self.assertEqual(r['density_kg_m3'],'340')
    def test_single(self): self.assertEqual(self.run_case([fixture()[0]|{'fraction':'1'}])['conductivity_perpendicular_W_mK'],'3/25')
    def test_equal(self):
        r=self.run_case([p|{'conductivity':'2*W/(m*K)'} for p in fixture()]);self.assertEqual(r['conductivity_parallel_W_mK'],r['conductivity_perpendicular_W_mK'])
    def test_order(self): self.assertEqual(self.run_case(),self.run_case(fixture()[::-1]))
    def test_fraction(self):
        for f in ('0','-1','1.1','0.59'):
            with self.assertRaises(ValueError):self.run_case([fixture()[0]|{'fraction':f},fixture()[1]])
    def test_dimensions(self):
        for key in ('fraction','conductivity','density'):
            with self.assertRaises(ValueError):self.run_case([fixture()[0]|{key:'1*s'},fixture()[1]])
    def test_positive(self):
        for key,unit in [('conductivity','W/(m*K)'),('density','kg/m3')]:
            for v in ('0','-1'):
                with self.assertRaises(ValueError):self.run_case([fixture()[0]|{key:v+'*'+unit},fixture()[1]])
    def test_schema(self):
        for p in ([],fixture()*17,[fixture()[0]]*2,[fixture()[0]|{'extra':1}]):
            with self.assertRaises(ValueError):self.run_case(p)
    def test_conditions(self):
        for v in (False,1,None):
            with self.assertRaises(ValueError):self.run_case(a=conditions()|{'perfect_contact':v})
    def test_generated(self):
        for n in range(1,51):
            r=self.run_case([fixture()[0]|{'fraction':f'{n}/100'},fixture()[1]|{'fraction':f'{100-n}/100'}]);self.assertEqual(F(r['conductivity_parallel_W_mK']),F(1,25)+F(n,1250));self.assertEqual(F(r['conductivity_perpendicular_W_mK']),F(6,150-n));self.assertEqual(F(r['density_kg_m3']),100+4*n)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(version='0.9.0-rc5.4.5-composites-lab',state='SYNTHETIC_IDEAL_LAMINATE_LAB_PASSED',constituents=fixture(),assumptions=conditions(),results=calculate(fixture(),conditions()),unit_tests=r.testsRun,generated_cases=50,synthetic_only=True,engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);path=dest/('rc545_composites_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',path)
if __name__=='__main__':main()
