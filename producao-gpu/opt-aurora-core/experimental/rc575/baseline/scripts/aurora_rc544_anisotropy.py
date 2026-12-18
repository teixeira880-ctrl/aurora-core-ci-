"""RC5.4.4: synthetic orthotropic conductivity in principal coordinates only."""
import argparse,json,unittest,hashlib
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc543_thermal import quantity
from aurora_rc540_materials import normalize,sample

AXES=('x','y','z')
ASSUMPTIONS=('principal_coordinate_frame','orthotropic_conductivity','constant_conductivity','local_fourier_law')
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def fixture(): return {'x':'0.12*W/(m*K)','y':'0.06*W/(m*K)','z':'0.03*W/(m*K)'}
def vector(v):
    if not isinstance(v,dict) or set(v)!=set(AXES): raise ValueError('three explicit principal components required')
    return v

def calculate(conductivity,gradient,assumptions):
    if not isinstance(assumptions,dict) or set(assumptions)!=set(ASSUMPTIONS) or any(v is not True for v in assumptions.values()): raise ValueError('conditions required')
    vector(conductivity); vector(gradient)
    k={a:quantity(conductivity[a],'W/(m*K)',True).value for a in AXES}
    g={a:quantity(gradient[a],'K/m').value for a in AXES}
    q={a:-k[a]*g[a] for a in AXES}
    dissipation=-sum(q[a]*g[a] for a in AXES)
    norm2=sum(v*v for v in g.values())
    effective=dissipation/norm2 if norm2 else None
    if dissipation<0 or (effective is not None and not min(k.values())<=effective<=max(k.values())): raise ValueError('physical invariant')
    return {'flux_W_m2':{a:str(q[a]) for a in AXES},'projected_conductivity_W_mK':None if effective is None else str(effective),'negative_flux_dot_gradient_W_m3_K':str(dissipation),'direction_state':'ZERO_GRADIENT' if not norm2 else 'PRINCIPAL_FRAME_PROJECTED','engineering_verified':False,'production_ready':False}

def grad(x='10',y='0',z='0'): return dict(zip(AXES,(v+'*K/m' for v in (x,y,z))))
class Tests(unittest.TestCase):
    def test_reference(self): self.assertEqual(calculate(fixture(),grad(),conditions())['flux_W_m2'],{'x':'-6/5','y':'0','z':'0'})
    def test_mixed(self):
        r=calculate(fixture(),grad('10','10','0'),conditions()); self.assertEqual(r['projected_conductivity_W_mK'],'9/100');self.assertEqual(r['flux_W_m2']['y'],'-3/5')
    def test_reverse(self): self.assertEqual(calculate(fixture(),grad('-10'),conditions())['flux_W_m2']['x'],'6/5')
    def test_zero(self): self.assertIsNone(calculate(fixture(),grad('0'),conditions())['projected_conductivity_W_mK'])
    def test_isotropic(self): self.assertEqual(calculate(dict.fromkeys(AXES,'2*W/(m*K)'),grad('1','2','3'),conditions())['projected_conductivity_W_mK'],'2')
    def test_positive(self):
        for v in ('0','-1'):
            with self.assertRaises(ValueError):calculate(fixture()|{'x':v+'*W/(m*K)'},grad(),conditions())
    def test_dimensions(self):
        with self.assertRaises(ValueError):calculate(fixture(),grad()|{'x':'1*kg'},conditions())
    def test_schema(self):
        with self.assertRaises(ValueError):calculate(fixture()|{'xy':'0'},grad(),conditions())
    def test_assumptions(self):
        with self.assertRaises(ValueError):calculate(fixture(),grad(),conditions()|{'principal_coordinate_frame':False})
    def test_registry(self):self.assertEqual(normalize(sample('thermal_conductivity','0.12','W/(m*K)',direction='x'))['normalized_value'],'3/25')
    def test_generated(self):
        for n in range(1,51):
            r=calculate(fixture(),grad(str(n),str(2*n),str(-n)),conditions());self.assertEqual(F(r['projected_conductivity_W_mK']),F(13,200));self.assertEqual(F(r['flux_W_m2']['z']),F(3*n,100))
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(version='0.9.0-rc5.4.4-anisotropy-lab',state='SYNTHETIC_ORTHOTROPIC_CONDUCTION_LAB_PASSED',conductivity=fixture(),gradient=grad('10','10','0'),assumptions=conditions(),results=calculate(fixture(),grad('10','10','0'),conditions()),unit_tests=r.testsRun,generated_cases=50,synthetic_only=True,engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);path=dest/('rc544_anisotropy_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',path)
if __name__=='__main__':main()
