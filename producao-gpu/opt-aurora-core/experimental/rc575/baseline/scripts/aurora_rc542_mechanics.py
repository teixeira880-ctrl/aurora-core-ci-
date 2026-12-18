"""RC5.4.2: synthetic axial elasticity laboratory, not structural design."""
import argparse,json,unittest,hashlib
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate
from aurora_rc540_materials import normalize,sample

ASSUMPTIONS=('uniform_section','concentric_axial_load','linear_elastic','small_strain','uniform_modulus')
INPUTS={'force':'N','area':'m2','length':'m','modulus':'Pa'}

def calculate(inputs,assumptions):
    if set(inputs)!=set(INPUTS) or set(assumptions)!=set(ASSUMPTIONS) or any(v is not True for v in assumptions.values()): raise ValueError('missing or invalid conditions')
    q={k:evaluate(v) for k,v in inputs.items()}
    for k,u in INPUTS.items():
        if q[k].dim!=evaluate(u).dim or (k!='force' and q[k].value<=0): raise ValueError('invalid '+k)
    stress=evaluate('force/area',q)
    strain=stress.mul(q['modulus'],-1)
    if abs(strain.value)>F(1,1000): raise ValueError('outside laboratory small strain limit')
    displacement=strain.mul(q['length'])
    stiffness=q['modulus'].mul(q['area']).mul(q['length'],-1)
    if stiffness.mul(displacement)!=q['force']: raise ValueError('equilibrium check failed')
    results={'stress':(stress,'Pa'),'strain':(strain,'one'),'displacement':(displacement,'m'),'stiffness':(stiffness,'N/m')}
    out={}
    for k,(v,u) in results.items():
        target=evaluate(u)
        if target.dim!=v.dim: raise ValueError('output dimension')
        out[k]={'value':str(v.value/target.value),'unit':u}
    return out

def fixture(**kw): return dict(force='12*kN',area='300*mm*200*mm',length='3*m',modulus='10000*MPa')|kw

def conditions(): return dict.fromkeys(ASSUMPTIONS,True)

class Tests(unittest.TestCase):
    def test_reference(self):
        r=calculate(fixture(),conditions());self.assertEqual([r[k]['value'] for k in ('stress','strain','displacement','stiffness')],['200000','1/50000','3/50000','200000000'])
    def test_compression(self): self.assertEqual(calculate(fixture(force='-12*kN'),conditions())['displacement']['value'],'-3/50000')
    def test_zero(self): self.assertEqual(calculate(fixture(force='0*N'),conditions())['strain']['value'],'0')
    def test_dimensions(self):
        with self.assertRaises(ValueError): calculate(fixture(force='12*kg'),conditions())
    def test_positive(self):
        for k in ('area','length','modulus'):
            with self.assertRaises(ValueError): calculate(fixture(**{k:'0*'+INPUTS[k]}),conditions())
    def test_assumptions(self):
        for v in (False,1,None):
            with self.assertRaises(ValueError): calculate(fixture(),conditions()|{'linear_elastic':v})
    def test_limit(self):
        with self.assertRaises(ValueError): calculate(fixture(force='1000*kN'),conditions())
    def test_registry(self): self.assertEqual(normalize(sample('elastic_modulus','10000','MPa'))['normalized_value'],'10000000000')
    def test_generated(self):
        for n in range(1,51):
            r=calculate(fixture(force=f'{n}*N'),conditions()); self.assertEqual(F(r['displacement']['value']),F(n,200000000))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(version='0.9.0-rc5.4.2-mechanics-lab',state='SYNTHETIC_AXIAL_ELASTICITY_LAB_PASSED',inputs=fixture(),assumptions=conditions(),results=calculate(fixture(),conditions()),unit_tests=r.testsRun,generated_cases=50,synthetic_only=True,engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);path=dest/('rc542_mechanics_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',path)
if __name__=='__main__':main()
