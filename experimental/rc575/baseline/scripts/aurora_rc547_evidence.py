"""Synthetic evidence comparison; no source authentication or design approval."""
import argparse, hashlib, json, re, unittest
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from itertools import combinations
from aurora_rc540_materials import normalize, sample
from aurora_rc531_dimensions import evaluate

EXTRA={'dataset_id','evidence_id','method','value_kind','uncertainty','uncertainty_kind','coverage'}
BASE={'material_id','property','value','unit','source','conditions','direction'}
def prepare(r):
    if not isinstance(r,dict) or set(r)!=BASE|EXTRA: raise ValueError('schema')
    if any(not isinstance(v,str) or not v.strip() or len(v)>512 for v in r.values()): raise ValueError('field')
    if r['value_kind'] not in {'measured','characteristic','design'}: raise ValueError('value kind')
    if r['uncertainty_kind']!='declared_absolute_interval' or r['coverage']!='unspecified': raise ValueError('unsupported uncertainty semantics')
    if not re.fullmatch(r'[0-9]{1,24}(?:\.[0-9]{1,24})?',r['uncertainty']): raise ValueError('uncertainty')
    n=normalize({k:r[k] for k in BASE}); x=Fraction(n['normalized_value'])
    u=Fraction(r['uncertainty'])*evaluate(r['unit']).value/evaluate(n['normalized_unit']).value
    return x,u

def compare(records):
    if not isinstance(records,list) or len(records)>100: raise ValueError('budget')
    values=[prepare(r) for r in records]
    if len({r['evidence_id'] for r in records})!=len(records): raise ValueError('duplicate evidence id')
    out=[]
    for i,j in combinations(range(len(records)),2):
        a,b=records[i],records[j]; x,u=values[i]; y,v=values[j]
        if any(a[k]!=b[k] for k in ('material_id','property','conditions','direction','method','value_kind','uncertainty_kind','coverage')): state='NOT_COMPARABLE'
        elif a['dataset_id']==b['dataset_id']: state='SHARED_DATASET_REVIEW'
        elif a['source']==b['source']: state='SHARED_SOURCE_REVIEW'
        elif a['value_kind']!='measured': state='NON_MEASURED_REVIEW'
        elif abs(x-y)>u+v: state='DISJOINT_DECLARED_INTERVALS'
        else: state='OVERLAPPING_DECLARED_INTERVALS'
        out.append({'ids':[a['evidence_id'],b['evidence_id']],'state':state,'independence_verified':False})
    return {'pairs':out,'approved_properties':0,'engineering_verified':False,'production_ready':False,'training_authorized':False}

def fixture(i='A', **kw):
    return sample(source='SYNTHETIC_SOURCE_'+i)|dict(dataset_id='SYNTHETIC_DATA_'+i,evidence_id=i,method='synthetic method',value_kind='measured',uncertainty='10',uncertainty_kind='declared_absolute_interval',coverage='unspecified')|kw

def state(a,b): return compare([a,b])['pairs'][0]['state']
class Tests(unittest.TestCase):
    def test_overlap(self): self.assertEqual(state(fixture(),fixture('B',value='515')),'OVERLAPPING_DECLARED_INTERVALS')
    def test_disjoint(self): self.assertEqual(state(fixture(),fixture('B',value='530')),'DISJOINT_DECLARED_INTERVALS')
    def test_touch(self): self.assertEqual(state(fixture(),fixture('B',value='520')),'OVERLAPPING_DECLARED_INTERVALS')
    def test_units(self): self.assertEqual(prepare(fixture(unit='g/cm**3',value='0.5',uncertainty='0.01')),(500,10))
    def test_dataset(self): self.assertEqual(state(fixture(),fixture('B',dataset_id='SYNTHETIC_DATA_A')),'SHARED_DATASET_REVIEW')
    def test_source(self): self.assertEqual(state(fixture(),fixture('B',source='SYNTHETIC_SOURCE_A')),'SHARED_SOURCE_REVIEW')
    def test_conditions(self):
        for k in ('conditions','direction','method'):
            self.assertEqual(state(fixture(),fixture('B',**{k:'different'})),'NOT_COMPARABLE')
    def test_kind(self):
        self.assertEqual(state(fixture(),fixture('B',value_kind='design')),'NOT_COMPARABLE')
        self.assertEqual(state(fixture(value_kind='design'),fixture('B',value_kind='design')),'NON_MEASURED_REVIEW')
    def test_invalid(self):
        for r in (fixture(uncertainty='-1'),fixture(uncertainty='NaN'),fixture(coverage='95%'),fixture(unit='MPa'),fixture(value_kind='approved')):
            with self.assertRaises(ValueError): prepare(r)
    def test_duplicate(self):
        with self.assertRaises(ValueError): compare([fixture(),fixture()])
    def test_budget(self):
        with self.assertRaises(ValueError): compare([fixture()]*101)
    def test_gate(self): self.assertEqual(compare([fixture(),fixture('B')])['approved_properties'],0)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    records=[fixture(),fixture('B',value='515'),fixture('C',value='550'),fixture('D',dataset_id='SYNTHETIC_DATA_A'),fixture('E',conditions='different'),fixture('F',value_kind='design')]
    data=compare(records);data.update(state='SYNTHETIC_EVIDENCE_COMPARISON_LAB_PASSED',version='0.9.0-rc5.4.7-evidence-lab',unit_tests=r.testsRun,synthetic_only=True,network_calls=0,records=records,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
    path=dest/('rc547_evidence_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('SYNTHETIC RECORDS:',len(records));print('PAIR CHECKS:',len(data['pairs']));print('APPROVED PROPERTIES: 0');print('REPORT:',path)
if __name__=='__main__':main()
