"""Fail-closed material evidence gate. No production authorization path."""
import argparse, hashlib, json, unittest
from pathlib import Path
from datetime import datetime
from collections import Counter
from aurora_rc547_evidence import compare, fixture


def assess(records):
    audit=compare(records)  # recompute rather than trust supplied pair states
    findings={r['evidence_id']:set() for r in records}
    for r in records:
        f=findings[r['evidence_id']]
        f.update(('SOURCE_AUTHENTICATION_REQUIRED','RIGHTS_REVIEW_REQUIRED','TECHNICAL_APPROVAL_REQUIRED'))
        if r['source'].startswith('SYNTHETIC_') or r['dataset_id'].startswith('SYNTHETIC_'):
            f.add('SYNTHETIC_ONLY')
        if r['value_kind']!='measured': f.add('VALUE_KIND_REVIEW_REQUIRED')
    for pair in audit['pairs']:
        state=pair['state']
        for i in pair['ids']:
            if state=='DISJOINT_DECLARED_INTERVALS': findings[i].add('DIVERGENCE_REVIEW_REQUIRED')
            elif state in ('SHARED_DATASET_REVIEW','SHARED_SOURCE_REVIEW'): findings[i].add(state)
            elif state=='OVERLAPPING_DECLARED_INTERVALS': findings[i].add('INDEPENDENCE_UNVERIFIED')
    return {'records':[{'id':i,'state':'QUARANTINED' if 'DIVERGENCE_REVIEW_REQUIRED' in f else 'REVIEW_REQUIRED','findings':sorted(f),'calculation_authorized':False} for i,f in findings.items()], 'pair_counts':dict(Counter(p['state'] for p in audit['pairs'])),'approved_properties':0,'engineering_verified':False,'production_ready':False,'training_authorized':False}

class Tests(unittest.TestCase):
    def test_overlap(self): self.assertEqual(assess([fixture(),fixture('B',value='515')])['approved_properties'],0)
    def test_conflict(self): self.assertTrue(all(r['state']=='QUARANTINED' for r in assess([fixture(),fixture('B',value='550')])['records']))
    def test_duplicate(self):
        with self.assertRaises(ValueError): assess([fixture(),fixture()])
    def test_forgery(self):
        with self.assertRaises(ValueError): assess([fixture(approved=True)])
    def test_shared(self): self.assertIn('SHARED_DATASET_REVIEW',assess([fixture(),fixture('B',dataset_id='SYNTHETIC_DATA_A')])['records'][0]['findings'])
    def test_kind(self): self.assertIn('VALUE_KIND_REVIEW_REQUIRED',assess([fixture(value_kind='design')])['records'][0]['findings'])
    def test_synthetic(self): self.assertIn('SYNTHETIC_ONLY',assess([fixture()])['records'][0]['findings'])
    def test_empty(self): self.assertEqual(assess([])['approved_properties'],0)
    def test_noncomparable(self): self.assertNotIn('DIVERGENCE_REVIEW_REQUIRED',assess([fixture(),fixture('B',value='900',conditions='different')])['records'][0]['findings'])
    def test_real_label(self): self.assertFalse(assess([fixture(source='external',dataset_id='external')])['records'][0]['calculation_authorized'])
    def test_budget(self):
        with self.assertRaises(ValueError): assess([fixture()]*101)
    def test_invalid(self):
        with self.assertRaises(ValueError): assess([fixture(uncertainty='-1')])

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    dest=a.root/'learning'/'evaluations'
    paths=sorted(dest.glob('rc547_evidence_*.json'))
    if not paths: raise SystemExit('REVIEW_REQUIRED: RC5.4.7 report missing')
    path=paths[-1]
    if path.stat().st_size>2*1024*1024: raise SystemExit('REVIEW_REQUIRED: report too large')
    raw=path.read_bytes(); prior=json.loads(raw)
    if prior.get('state')!='SYNTHETIC_EVIDENCE_COMPARISON_LAB_PASSED' or prior.get('synthetic_only') is not True or type(prior.get('approved_properties')) is not int or prior['approved_properties']!=0: raise SystemExit('REVIEW_REQUIRED: invalid source report')
    if compare(prior['records'])['pairs']!=prior['pairs']: raise SystemExit('REVIEW_REQUIRED: inconsistent pairs')
    data=assess(prior['records']);data.update(state='MATERIAL_EVIDENCE_GUARD_LAB_PASSED',unit_tests=r.testsRun,source_report=path.name,source_sha256=hashlib.sha256(raw).hexdigest(),module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),network_calls=0)
    out=dest/('rc548_guardian_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with out.open('x',encoding='utf-8') as f: json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('RECORDS:',len(data['records']));print('QUARANTINED:',sum(x['state']=='QUARANTINED' for x in data['records']));print('APPROVED PROPERTIES: 0');print('REPORT:',out)
if __name__=='__main__':main()
