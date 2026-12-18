"""RC5.5.9: deterministic engineering regression and pinned report replay."""
import argparse, hashlib, importlib, json, unittest, tempfile
from pathlib import Path
from datetime import datetime
NAMES='engineering geometry statics structures fluids energy electrical multidisciplinary guardian'.split()
TIMES='015048-939322 015223-206385 015439-281655 015613-897245 015800-102020 015951-315709 020133-452926 020345-529196 020515-856978'.split()
STATES=['ENGINEERING_ROUTER_LAB_PASSED','SYNTHETIC_RECTANGULAR_SECTION_LAB_PASSED','SYNTHETIC_STATIC_EQUILIBRIUM_LAB_PASSED','SYNTHETIC_BEAM_RESPONSE_LAB_PASSED','SYNTHETIC_FLUID_CONTINUITY_HYDROSTATIC_LAB_PASSED','SYNTHETIC_ENERGY_BALANCE_LAB_PASSED','SYNTHETIC_DC_RESISTIVE_CIRCUIT_LAB_PASSED','SYNTHETIC_MULTIDISCIPLINARY_WORKFLOW_LAB_PASSED','ENGINEERING_REFERENCE_GUARD_LAB_PASSED']
COUNTS=[11,12,12,11,11,11,12,12,12]
GENERATED=[0,50,50,50,50,50,100,50,0]
MODULES=[importlib.import_module(f'aurora_rc55{i}_{n}') for i,n in enumerate(NAMES)]
FILES=[f'rc55{i}_{n}_20261202-{t}.json' for i,(n,t) in enumerate(zip(NAMES,TIMES))]
a,b,c,d,e,f,g,h,j=MODULES

def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def read(path):
    with path.open('rb') as s: raw=s.read(2*1024*1024+1)
    require(len(raw)<=2*1024*1024,'report budget')
    def unique(pairs):
        out={}
        for k,v in pairs:
            require(k not in out,'duplicate key');out[k]=v
        return out
    return json.loads(raw,object_pairs_hook=unique),sha(raw)
def match(r,expected):
    for k,v in expected.items():
        require(k in r and json.dumps(r[k],sort_keys=True,allow_nan=False)==json.dumps(v,sort_keys=True,allow_nan=False),'mismatch: '+k)
def gate(r):
    match(r,dict(engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0))
    if 'approved_properties' in r:match(r,{'approved_properties':0})
def reference(i):
    if i==0:return dict(engines=list(a.ENGINES),examples=[a.route(a.axial()),a.route(a.heat()),a.route(a.axial()|{'scope':'REAL_PROJECT'}),a.route(a.axial()|{'inputs':{}}),a.route(a.axial()|{'kind':'unknown'})],approved_properties=0)
    results=[None,lambda:b.calculate(b.fixture(),b.conditions()),lambda:c.run([c.point()],[c.udl()]),lambda:d.run([d.st.point('12*kN','3*m')]),lambda:dict(flow=e.run(),hydrostatic=e.hydro()),f.reference,lambda:dict(series=g.run(),parallel=g.run('PARALLEL')),h.run]
    return {'results':results[i]()}
def audit(folder,files=FILES):
    require(len(files)==9 and len(set(files))==9,'report names')
    reports=[]; hashes={}; mods={Path(m.__file__).name:sha(Path(m.__file__).read_bytes()) for m in MODULES}
    for i,name in enumerate(files):
        r,hashes[name]=read(folder/name);gate(r);match(r,{'state':STATES[i],'unit_tests':COUNTS[i]})
        if i<8:
            match(r,{'module_sha256':mods[Path(MODULES[i].__file__).name]});match(r,reference(i))
        if GENERATED[i]:match(r,{'generated_cases':GENERATED[i]})
        reports.append(r)
    match(reports[8],{'source_report':files[7],'source_sha256':hashes[files[7]],'result':j.audit(reports[7])})
    require(all(read(folder/n)[1]==v for n,v in hashes.items()),'report changed')
    require(all(sha(Path(m.__file__).read_bytes())==mods[Path(m.__file__).name] for m in MODULES),'module changed')
    return dict(reports=hashes,modules=mods,generated_cases=sum(GENERATED),stages=3)
class Tests(unittest.TestCase):
    def test_gate(self):gate(dict(engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0))
    def test_forgery(self):
        with self.assertRaises(ValueError):gate(dict(engineering_verified=True,production_ready=False,training_authorized=False,network_calls=0))
    def test_bool(self):
        with self.assertRaises(ValueError):match({'n':False},{'n':0})
    def test_missing(self):
        with tempfile.TemporaryDirectory() as p:
            with self.assertRaises(OSError):audit(Path(p))
    def test_mismatch(self):
        with self.assertRaises(ValueError):match({'result':'1'},{'result':'2'})
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');args=p.parse_args()
    suite=unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromTestCase(m.Tests) for m in MODULES]+[unittest.defaultTestLoader.loadTestsFromTestCase(Tests)])
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():raise SystemExit(1)
    if args.test:return
    require(args.root is not None,'root required');folder=args.root/'learning'/'evaluations';data=audit(folder)
    data.update(state='ENGINEERING_CHECKPOINT_PASSED',unit_tests=result.testsRun,approved_properties=0,network_calls=0,engineering_verified=False,production_ready=False,training_authorized=False,license_audit_complete=False)
    out=folder/f'rc559_consolidate_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as s:json.dump(data,s,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('REPORTS:',len(data['reports']));print('GENERATED CASES:',data['generated_cases']);print('STAGES:',data['stages']);print('APPROVED PROPERTIES: 0');print('REPORT:',out)
if __name__=='__main__':main()
