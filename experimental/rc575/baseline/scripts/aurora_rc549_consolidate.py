"""RC5.4.9: replay synthetic material tests and audit explicitly pinned local reports."""
import argparse, hashlib, json, unittest, importlib
from pathlib import Path
from datetime import datetime
NAMES=['materials','research','mechanics','thermal','anisotropy','composites','durability','evidence','guardian']
TIMES=['013539-498722','013653-571174','013806-042581','013926-287059','014039-037464','014321-240214','014452-247251','014608-574439','014747-870378']
STATES=['MATERIAL_PROPERTY_REGISTRY_LAB_PASSED','MATERIAL_RESEARCH_MISSIONS_PLANNED','SYNTHETIC_AXIAL_ELASTICITY_LAB_PASSED','SYNTHETIC_STEADY_CONDUCTION_LAB_PASSED','SYNTHETIC_ORTHOTROPIC_CONDUCTION_LAB_PASSED','SYNTHETIC_IDEAL_LAMINATE_LAB_PASSED','SYNTHETIC_DISCRETE_DEGRADATION_LAB_PASSED','SYNTHETIC_EVIDENCE_COMPARISON_LAB_PASSED','MATERIAL_EVIDENCE_GUARD_LAB_PASSED']
COUNTS=[9,9,9,10,11,10,10,12,12]
MODULES=[importlib.import_module(f'aurora_rc54{i}_{n}') for i,n in enumerate(NAMES)]
a,b,c,d,e,f,g,h,j=MODULES
FILES=[f'rc54{i}_{n}_20261202-{t}.json' for i,(n,t) in enumerate(zip(NAMES,TIMES))]
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def read(path):
    with path.open('rb') as stream: raw=stream.read(2*1024*1024+1)
    require(len(raw)<=2*1024*1024,'report budget')
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out,'duplicate JSON key');out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=unique),sha(raw)
def gate(r):
    for k in ('engineering_verified','production_ready','training_authorized'):require(r.get(k) is False,k)
    for k in ('approved_properties','network_calls'):require(type(r.get(k)) is int and r[k]==0,k)
def match(r,expected):
    for k,v in expected.items():require(k in r and json.dumps(r[k],sort_keys=True)==json.dumps(v,sort_keys=True),'replay mismatch: '+k)
def audit(folder):
    reports=[]; hashes={}; mods={Path(m.__file__).name:sha(Path(m.__file__).read_bytes()) for m in MODULES}
    for i,name in enumerate(FILES):
        r,hashes[name]=read(folder/name);gate(r);match(r,{'state':STATES[i],'unit_tests':COUNTS[i]})
        if i!=1:match(r,{'module_sha256':mods[Path(MODULES[i].__file__).name]})
        if i not in (1,8):match(r,{'synthetic_only':True})
        if 2<=i<=6:match(r,{'generated_cases':50})
        reports.append(r)
    r0,r1,r2,r3,r4,r5,r6,r7,r8=reports
    required={'CLT':['density','elastic_modulus','compressive_strength','thermal_conductivity'],'LSF':['density','elastic_modulus','tensile_strength','thermal_conductivity'],'UNKNOWN_MATERIAL':['density','thermal_conductivity']}
    match(r0,a.registry([a.sample(),a.sample('elastic_modulus','10000','MPa'),a.sample('porosity','25','percent'),a.sample('thermal_conductivity','0.12','W/(m*K)')],required))
    match(r1,{'source':FILES[0],'source_sha256':hashes[FILES[0]],'missions':b.plan(r0)})
    match(r2,{'inputs':c.fixture(),'assumptions':c.conditions(),'results':c.calculate(c.fixture(),c.conditions())})
    match(r3,{'layers':d.fixture(),'area':'12*m2','temperature_difference':'15*K','assumptions':d.conditions(),'results':d.calculate(d.fixture(),'12*m2','15*K',d.conditions())})
    match(r4,{'conductivity':e.fixture(),'gradient':e.grad('10','10','0'),'assumptions':e.conditions(),'results':e.calculate(e.fixture(),e.grad('10','10','0'),e.conditions())})
    match(r5,{'constituents':f.fixture(),'assumptions':f.conditions(),'results':f.calculate(f.fixture(),f.conditions())})
    match(r6,{'inputs':g.fixture(),'assumptions':g.conditions(),'results':g.calculate(g.fixture(),g.conditions()),'linear_reference':g.calculate(g.fixture()|{'model':'LINEAR'},g.conditions()),'service_life_verified':False})
    records=[h.fixture(),h.fixture('B',value='515'),h.fixture('C',value='550'),h.fixture('D',dataset_id='SYNTHETIC_DATA_A'),h.fixture('E',conditions='different'),h.fixture('F',value_kind='design')]
    match(r7,{'records':records,**h.compare(records)})
    match(r8,{'source_report':FILES[7],'source_sha256':hashes[FILES[7]],**j.assess(records)})
    require(all(read(folder/n)[1]==v for n,v in hashes.items()),'report changed')
    return dict(reports=hashes,modules=mods,generated_cases=250,missions=len(r1['missions']),public_missions=sum(x['query'] is not None for x in r1['missions']),pair_checks=len(r7['pairs']),quarantined=sum(x['state']=='QUARANTINED' for x in r8['records']))
class Tests(unittest.TestCase):
    def test_gate(self): gate(dict(engineering_verified=False,production_ready=False,training_authorized=False,approved_properties=0,network_calls=0))
    def test_forgery(self):
        with self.assertRaises(ValueError):gate(dict(engineering_verified=False,production_ready=True,training_authorized=False,approved_properties=0,network_calls=0))
    def test_bool(self):
        with self.assertRaises(ValueError):match({'n':False},{'n':0})
    def test_missing(self):
        with self.assertRaises(OSError):audit(Path('__missing_rc549__'))
    def test_mismatch(self):
        with self.assertRaises(ValueError):match({'result':'1'},{'result':'2'})
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');args=p.parse_args()
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(m.Tests) for m in MODULES]+[unittest.defaultTestLoader.loadTestsFromTestCase(Tests)])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    if args.test:return
    require(args.root is not None,'root required');folder=args.root/'learning'/'evaluations';data=audit(folder)
    data.update(state='MATERIALS_CHECKPOINT_PASSED',unit_tests=result.testsRun,approved_properties=0,network_calls=0,engineering_verified=False,production_ready=False,training_authorized=False,license_audit_complete=False,real_research_executed=False)
    out=folder/f'rc549_consolidate_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as stream:json.dump(data,stream,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('REPORTS:',len(data['reports']));print('GENERATED CASES:',data['generated_cases']);print('PAIR CHECKS:',data['pair_checks']);print('QUARANTINED:',data['quarantined']);print('APPROVED PROPERTIES: 0');print('REPORT:',out)
if __name__=='__main__':main()
