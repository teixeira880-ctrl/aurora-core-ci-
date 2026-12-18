"""RC5.6.1: conservative structured gap classification, no dispatch or network."""
import argparse, hashlib, json, re, unittest
from pathlib import Path
from datetime import datetime
from aurora_rc550_engineering import ENGINES
from aurora_rc560_factory import spec, fixture, canonical

# Explicit catalogue of existing laboratory capabilities, not production routes.
CATALOG = {**{k:'ROUTER' for k in ENGINES}, **{k:'STANDALONE_LAB' for k in ('rectangular_section','static_equilibrium','beam_response','fluid_continuity','hydrostatic_pressure','energy_balance','dc_resistive_circuit','multidisciplinary_workflow','ideal_laminate','orthotropic_conduction','discrete_degradation','mass_from_density_volume')}}
FLAGS=dict(engineering_verified=False,production_ready=False,training_authorized=False,code_execution_authorized=False,research_authorized=False)

def classify(p):
    if type(p) is not dict or set(p)!={'kind','scope','inputs','assumptions'}: raise ValueError('schema')
    k,s,i,a=(p[x] for x in ('kind','scope','inputs','assumptions'))
    if type(k) is not str or not re.fullmatch('[a-z][a-z0-9_]{0,63}',k): raise ValueError('kind')
    if s not in ('SYNTHETIC_LAB','REAL_PROJECT') or type(i) is not dict or type(a) is not dict: raise ValueError('schema')
    if len(canonical(p))>32768 or len(i)>64 or len(a)>64: raise ValueError('budget')
    def result(state,**kw): return dict(state=state,kind=k,**kw,**FLAGS)
    if s=='REAL_PROJECT': return result('REAL_PROJECT_REVIEW_REQUIRED')
    if k in ENGINES:
        fields,conditions=ENGINES[k]
        if set(i)-fields or set(a)-conditions: raise ValueError('unexpected fields')
        missing=sorted(x for x in fields if x not in i or i[x] is None or i[x]=='')
        unconfirmed=sorted(x for x in conditions if a.get(x) is not True)
        if missing or unconfirmed: return result('INPUT_OR_CONDITION_REQUIRED',missing=missing,unconfirmed=unconfirmed)
        return result('EXISTING_ENGINE_VALIDATION_REQUIRED')
    if k in CATALOG: return result('EXISTING_LAB_CAPABILITY_REVIEW_REQUIRED')
    return result('CAPABILITY_GAP_CANDIDATE',next_step='CHECK_CATALOGUE_AND_SCIENTIFIC_REQUIREMENTS')

def problem(k='axial_elasticity',scope='SYNTHETIC_LAB',inputs=None,assumptions=None):
    return dict(kind=k,scope=scope,inputs=inputs if inputs is not None else {},assumptions=assumptions if assumptions is not None else {})

def examples():
    fields,conditions=ENGINES['axial_elasticity']
    return [problem(inputs={x:'1' for x in fields},assumptions={x:True for x in conditions}),problem(),problem('beam_response'),problem('transient_diffusion'),problem('transient_diffusion','REAL_PROJECT')]

class Tests(unittest.TestCase):
    def test_existing(self): self.assertEqual(classify(examples()[0])['state'],'EXISTING_ENGINE_VALIDATION_REQUIRED')
    def test_missing(self): self.assertEqual(set(classify(problem())['missing']),ENGINES['axial_elasticity'][0])
    def test_null(self):
        p=examples()[0];p['inputs']['area']=None;self.assertIn('area',classify(p)['missing'])
    def test_condition(self):
        p=examples()[0];k=next(iter(p['assumptions']));p['assumptions'][k]=1;self.assertIn(k,classify(p)['unconfirmed'])
    def test_standalone(self): self.assertEqual(classify(examples()[2])['state'],'EXISTING_LAB_CAPABILITY_REVIEW_REQUIRED')
    def test_gap(self): self.assertEqual(classify(examples()[3])['state'],'CAPABILITY_GAP_CANDIDATE')
    def test_real(self): self.assertEqual(classify(examples()[4])['state'],'REAL_PROJECT_REVIEW_REQUIRED')
    def test_flags(self):
        for p in examples():
            for k in FLAGS:self.assertIs(classify(p)[k],False)
    def test_injection(self):
        with self.assertRaises(ValueError):classify(problem('__import__("os")'))
    def test_extra(self):
        with self.assertRaises(ValueError):classify(problem()|{'production_ready':True})
    def test_budget(self):
        with self.assertRaises(ValueError):classify(problem('unknown',inputs={'x':'a'*33000}))
    def test_factory(self): self.assertEqual(len(spec(fixture())['cases']),3)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    results=[classify(x) for x in examples()]
    data=dict(state='KNOWLEDGE_GAP_CLASSIFIER_LAB_PASSED',unit_tests=r.testsRun,catalogue=CATALOG,scenarios=results,approved_engines=0,network_calls=0,generated_code_executed=False,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),**FLAGS)
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
    path=dest/f'rc561_gaps_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('CATALOGUE:',len(CATALOG));print('SCENARIOS:',len(results));print('APPROVED ENGINES: 0');print('REPORT:',path)
if __name__=='__main__':main()
