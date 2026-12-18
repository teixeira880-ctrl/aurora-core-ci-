"""Aurora RC5.4.0: experimental material property registry. No design approval."""
import argparse,json,re,unittest,hashlib
from pathlib import Path
from datetime import datetime
from fractions import Fraction
from aurora_rc531_dimensions import evaluate

PROPERTIES={
 'density':'kg/m3','elastic_modulus':'Pa','compressive_strength':'Pa',
 'tensile_strength':'Pa','thermal_conductivity':'W/(m*K)',
 'specific_heat':'J/(kg*K)','porosity':'one','poisson_ratio':'one',
 'thermal_expansion':'1/K'}
UNITS={'density':{'kg/m3','g/cm**3'},'elastic_modulus':{'Pa','MPa'},'compressive_strength':{'Pa','MPa'},'tensile_strength':{'Pa','MPa'},'thermal_conductivity':{'W/(m*K)'},'specific_heat':{'J/(kg*K)'},'porosity':{'one','percent'},'poisson_ratio':{'one'},'thermal_expansion':{'1/K'}}

def normalize(record):
    fields={'material_id','property','value','unit','source','conditions','direction'}
    if not isinstance(record,dict) or set(record)!=fields: raise ValueError('schema')
    for k in fields:
        if not isinstance(record[k],str) or not record[k].strip() or len(record[k])>512: raise ValueError('field')
    p=record['property']; u=record['unit']; v=record['value']
    if p not in PROPERTIES or u not in UNITS[p]: raise ValueError('unsupported property or unit')
    if not re.fullmatch(r'-?[0-9]{1,24}(?:\.[0-9]{1,24})?',v): raise ValueError('numeric literal')
    q=evaluate('('+v+')*('+u+')'); target=evaluate(PROPERTIES[p]); x=q.value/target.value
    if q.dim!=target.dim: raise ValueError('dimension mismatch')
    if p=='porosity':
        if not 0<=x<=1: raise ValueError('porosity range')
    elif p=='poisson_ratio':
        if not -1<x<Fraction(1,2): raise ValueError('outside isotropic linear elastic range')
        if record['direction']!='isotropic': raise ValueError('anisotropic review required')
    elif p!='thermal_expansion' and x<=0: raise ValueError('positive property required')
    return {**record,'normalized_value':str(x),'normalized_unit':PROPERTIES[p],'state':'UNVERIFIED_PROPERTY_CANDIDATE','engineering_verified':False,'training_authorized':False}

def registry(records,required):
    if len(records)>1000: raise ValueError('record budget')
    items=[normalize(r) for r in records]; groups={}
    for r in items:
        key=tuple(r[k] for k in ('material_id','property','conditions','direction'))
        groups.setdefault(key,[]).append(r)
    conflicts=[{'key':list(k),'values':sorted({r['normalized_value'] for r in rs})} for k,rs in groups.items() if len({r['normalized_value'] for r in rs})>1]
    missing=[{'material_id':m,'property':p} for m,ps in required.items() for p in ps if not any(r['material_id']==m and r['property']==p for r in items)]
    return {'items':items,'conflicts':conflicts,'missing':missing,'approved_properties':0,'production_ready':False,'engineering_verified':False,'training_authorized':False}

def sample(p='density',v='500',u='kg/m3',**kw):
    return dict(material_id='SYNTHETIC_A',property=p,value=v,unit=u,source='synthetic test only',conditions='synthetic reference conditions',direction='unspecified')|kw

class Tests(unittest.TestCase):
    def test_density(self): self.assertEqual(normalize(sample(v='0.5',u='g/cm**3'))['normalized_value'],'500')
    def test_modulus(self): self.assertEqual(normalize(sample('elastic_modulus','10000','MPa'))['normalized_value'],'10000000000')
    def test_porosity(self): self.assertEqual(normalize(sample('porosity','25','percent'))['normalized_value'],'1/4')
    def test_thermal(self): self.assertEqual(normalize(sample('thermal_conductivity','0.12','W/(m*K)'))['normalized_value'],'3/25')
    def test_reject(self):
        for r in [sample(v='-1'),sample(u='MPa'),sample(v='1+2'),sample('porosity','101','percent'),sample('poisson_ratio','0.3','one'),sample(source='')]:
            with self.assertRaises(ValueError): normalize(r)
    def test_conflict(self): self.assertEqual(len(registry([sample(),sample(v='600')],{})['conflicts']),1)
    def test_equivalent(self): self.assertEqual(registry([sample(),sample(v='0.5',u='g/cm**3')],{})['conflicts'],[])
    def test_missing(self): self.assertEqual(len(registry([],{'CLT':['density','elastic_modulus']})['missing']),2)
    def test_gate(self): self.assertIs(registry([sample()],{})['engineering_verified'],False)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    required={'CLT':['density','elastic_modulus','compressive_strength','thermal_conductivity'],'LSF':['density','elastic_modulus','tensile_strength','thermal_conductivity'],'UNKNOWN_MATERIAL':['density','thermal_conductivity']}
    data=registry([sample(),sample('elastic_modulus','10000','MPa'),sample('porosity','25','percent'),sample('thermal_conductivity','0.12','W/(m*K)')],required)
    data.update(version='0.9.0-rc5.4.0-materials-lab',state='MATERIAL_PROPERTY_REGISTRY_LAB_PASSED',unit_tests=r.testsRun,network_calls=0,synthetic_only=True,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
    path=dest/('rc540_materials_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('SUPPORTED PROPERTIES:',len(PROPERTIES));print('SYNTHETIC RECORDS:',len(data['items']));print('MISSING PROPERTIES:',len(data['missing']));print('APPROVED PROPERTIES: 0');print('REPORT:',path)
if __name__=='__main__':main()
