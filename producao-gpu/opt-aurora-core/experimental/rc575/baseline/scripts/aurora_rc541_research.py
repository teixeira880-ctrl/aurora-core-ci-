"""RC5.4.1: bounded material research planner, no network or property approval."""
import argparse, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from aurora_rc540_materials import PROPERTIES

CATALOG = {
 'CLT': ('cross laminated timber', 'product layup, grain direction, moisture, test method'),
 'LSF': ('cold formed steel structural profiles', 'steel grade, coating, thickness, test method'),
}

def plan(data):
    if data.get('state') != 'MATERIAL_PROPERTY_REGISTRY_LAB_PASSED': raise ValueError('checkpoint')
    for key in ('production_ready','engineering_verified','training_authorized'):
        if data.get(key) is not False: raise ValueError('gate: '+key)
    if type(data.get('approved_properties')) is not int or data['approved_properties'] != 0: raise ValueError('approval')
    gaps=data.get('missing')
    if not isinstance(gaps,list) or not 1<=len(gaps)<=100: raise ValueError('gap budget')
    seen=set(); missions=[]
    for g in gaps:
        if not isinstance(g,dict) or set(g)!={'material_id','property'}: raise ValueError('gap schema')
        m,p=g['material_id'],g['property']
        if not isinstance(m,str) or not 1<=len(m)<=256 or not isinstance(p,str) or p not in PROPERTIES: raise ValueError('gap field')
        if (m,p) in seen: raise ValueError('duplicate gap')
        seen.add((m,p))
        public=m in CATALOG
        term,conditions=CATALOG.get(m,('', 'material composition, identity, supplier and test conditions'))
        missions.append(dict(material_id=m,property=p,expected_unit=PROPERTIES[p],state='PUBLIC_RESEARCH_CANDIDATE' if public else 'LOCAL_IDENTITY_REQUIRED',query=term+' '+p.replace('_',' ')+' experimental characterization' if public else None,required_evidence=['product or specimen identity','source and revision','test method and conditions','direction and uncertainty',conditions],source_priority=['manufacturer technical declaration','applicable standard or technical assessment','peer reviewed experimental study'],property_approved=False))
    return missions

class Tests(unittest.TestCase):
    def fixture(self,m='CLT',p='density'):
        return dict(state='MATERIAL_PROPERTY_REGISTRY_LAB_PASSED',production_ready=False,engineering_verified=False,training_authorized=False,approved_properties=0,missing=[dict(material_id=m,property=p)])
    def test_clt(self): self.assertIn('cross laminated timber',plan(self.fixture())[0]['query'])
    def test_lsf(self): self.assertIn('cold formed steel',plan(self.fixture('LSF'))[0]['query'])
    def test_private(self): self.assertIsNone(plan(self.fixture('private project / secret'))[0]['query'])
    def test_unit(self): self.assertEqual(plan(self.fixture(p='density'))[0]['expected_unit'],'kg/m3')
    def test_gate(self):
        with self.assertRaises(ValueError): plan(self.fixture()|{'production_ready':True})
    def test_numeric_gate(self):
        with self.assertRaises(ValueError): plan(self.fixture()|{'approved_properties':False})
    def test_duplicate(self):
        d=self.fixture();d['missing']*=2
        with self.assertRaises(ValueError): plan(d)
    def test_unknown_property(self):
        with self.assertRaises(ValueError): plan(self.fixture(p='made_up'))
    def test_no_approval(self): self.assertIs(plan(self.fixture())[0]['property_approved'],False)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);p.add_argument('--self-test',action='store_true');a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    if a.self_test:return
    dest=a.root/'learning'/'evaluations'; src=dest/'rc540_materials_20261202-013539-498722.json'
    raw=src.read_bytes();data=json.loads(raw.decode('utf-8-sig'));missions=plan(data)
    report=dict(version='0.9.0-rc5.4.1-material-research-lab',state='MATERIAL_RESEARCH_MISSIONS_PLANNED',source=src.name,source_sha256=hashlib.sha256(raw).hexdigest(),missions=missions,unit_tests=r.testsRun,network_calls=0,approved_properties=0,engineering_verified=False,production_ready=False,training_authorized=False)
    path=dest/('rc541_research_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    for m in missions:print(m['material_id'],m['property'],m['state'])
    print('STATE:',report['state']);print('MISSIONS:',len(missions));print('PUBLIC:',sum(m['query'] is not None for m in missions));print('APPROVED PROPERTIES: 0');print('REPORT:',path)
if __name__=='__main__':main()
