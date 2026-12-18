"""RC5.5.0: explicit engineering problem routing, synthetic laboratory only."""
import argparse, json, hashlib, unittest
from datetime import datetime
from pathlib import Path
import aurora_rc542_mechanics as mechanics
import aurora_rc543_thermal as thermal

# Fixed dispatch; no dynamic imports or model-generated execution.
ENGINES={'axial_elasticity':(set(mechanics.INPUTS),set(mechanics.ASSUMPTIONS)), 'steady_conduction':({'layers','area','delta'},set(thermal.ASSUMPTIONS))}

def route(problem):
    if not isinstance(problem,dict) or set(problem)!={'kind','scope','inputs','assumptions'}: raise ValueError('problem schema')
    kind=problem['kind']; scope=problem['scope']; inputs=problem['inputs']; assumptions=problem['assumptions']
    if not isinstance(kind,str) or not 1<=len(kind)<=64 or scope not in ('SYNTHETIC_LAB','REAL_PROJECT'): raise ValueError('identity or scope')
    if not isinstance(inputs,dict) or not isinstance(assumptions,dict): raise ValueError('input schema')
    base=dict(engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0)
    if scope=='REAL_PROJECT': return dict(base,state='REAL_PROJECT_REVIEW_REQUIRED')
    if kind not in ENGINES: return dict(base,state='ENGINE_NOT_SUPPORTED')
    required,conditions=ENGINES[kind]
    if set(inputs)-required or set(assumptions)-conditions: raise ValueError('unexpected fields')
    missing=sorted(required-set(inputs)); unconfirmed=sorted(k for k in conditions if assumptions.get(k) is not True)
    if missing or unconfirmed: return dict(base,state='INPUT_OR_CONDITION_REQUIRED',missing=missing,unconfirmed=unconfirmed)
    if kind=='axial_elasticity':
        if any(not isinstance(v,str) for v in inputs.values()): raise ValueError('quantity schema')
        result=mechanics.calculate(inputs,assumptions)
    else:
        if not isinstance(inputs['layers'],list) or any(not isinstance(inputs[k],str) for k in ('area','delta')): raise ValueError('thermal schema')
        if any(not isinstance(x,dict) or any(not isinstance(v,str) for v in x.values()) for x in inputs['layers']): raise ValueError('layer schema')
        result=thermal.calculate(inputs['layers'],inputs['area'],inputs['delta'],assumptions)
    return dict(base,state='SYNTHETIC_RESULT',engine=kind,result=result)

def axial(): return dict(kind='axial_elasticity',scope='SYNTHETIC_LAB',inputs=mechanics.fixture(),assumptions=mechanics.conditions())
def heat(): return dict(kind='steady_conduction',scope='SYNTHETIC_LAB',inputs=dict(layers=thermal.fixture(),area='12*m2',delta='15*K'),assumptions=thermal.conditions())
class Tests(unittest.TestCase):
    def test_axial(self): self.assertEqual(route(axial())['result']['displacement']['value'],'3/50000')
    def test_thermal(self): self.assertEqual(route(heat())['result']['heat_rate']['value'],'60')
    def test_real(self): self.assertEqual(route(axial()|{'scope':'REAL_PROJECT'})['state'],'REAL_PROJECT_REVIEW_REQUIRED')
    def test_unknown(self): self.assertEqual(route(axial()|{'kind':'fluid'})['state'],'ENGINE_NOT_SUPPORTED')
    def test_missing(self): self.assertEqual(route(axial()|{'inputs':{}})['missing'],['area','force','length','modulus'])
    def test_conditions(self): self.assertEqual(route(axial()|{'assumptions':mechanics.conditions()|{'linear_elastic':1}})['unconfirmed'],['linear_elastic'])
    def test_extra(self):
        with self.assertRaises(ValueError): route(axial()|{'approved':True})
    def test_dimension(self):
        with self.assertRaises(ValueError): route(axial()|{'inputs':mechanics.fixture(force='12*kg')})
    def test_gate(self):
        for p in (axial(),heat(),axial()|{'scope':'REAL_PROJECT'},axial()|{'kind':'unknown'}):
            r=route(p);self.assertIs(r['engineering_verified'],False);self.assertIs(r['production_ready'],False);self.assertEqual(r['approved_properties'],0)
    def test_type(self):
        with self.assertRaises(ValueError): route(axial()|{'inputs':mechanics.fixture(force=12)})
    def test_no_dispatch(self):
        from unittest.mock import patch
        with patch.object(mechanics,'calculate',side_effect=AssertionError('unexpected dispatch')):
            route(axial()|{'scope':'REAL_PROJECT'});route(axial()|{'inputs':{}})

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    data=dict(state='ENGINEERING_ROUTER_LAB_PASSED',unit_tests=r.testsRun,engines=list(ENGINES),examples=[route(axial()),route(heat()),route(axial()|{'scope':'REAL_PROJECT'}),route(axial()|{'inputs':{}}),route(axial()|{'kind':'unknown'})],engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc550_engineering_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('ENGINES:',len(ENGINES));print('SCENARIOS:',len(data['examples']));print('APPROVED PROPERTIES: 0');print('REPORT:',out)
if __name__=='__main__':main()
