"""Offline lab registry and restricted reuse demo. No production authorization."""
import argparse, hashlib, json, math, sys, tempfile, unittest, importlib.util
from pathlib import Path
from datetime import datetime, timezone

HASHES={'builder':'01bf4844e0bb7e5f41be28e6f950ffa2fb719fd585aa026827c3866d488ab166','validator':'c51756d193d0980be92e456b2c4d3cd1f7d3d160435bf406ccd22f75291a2c8b','certifier':'af5cf3e831fa51dd8bd69b3951b06b1ed4b3c62629ab3c484c59ccbd01c19a53'}
FLAGS=dict.fromkeys(('engineering_verified','production_ready','training_authorized','code_execution_authorized','research_authorized'),False)
ID='diffusion_1d_constant_dirichlet_v0'
def sha(b): return hashlib.sha256(b).hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):
    p=Path(p); need(p.stat().st_size<=1000000,'file too large'); return p.read_bytes()
def load_fixed(path,kind):
    raw=read(path); need(sha(raw)==HASHES[kind],'source mismatch: '+kind)
    # Execute only the exact, pinned, previously authored local source, not generated code.
    ns={'__name__':'aurora_pinned_'+kind,'__file__':str(path)}
    exec(compile(raw,str(path),'exec'),ns); return ns

def verify_certificate(c,br,vr):
    need(c.get('state')=='LAB_ELIGIBILITY_PASSED' and c.get('engine_id')==ID,'certificate state')
    need(c.get('tests_passed') is True and type(c.get('unit_tests')) is int and c['unit_tests']==10,'certificate tests')
    for key,value in [('lab_eligible_engines',1),('approved_engines',0),('claims_verified',0)]:
        need(type(c.get(key)) is int and c[key]==value,'certificate count')
    need(all(c.get(k) is False for k in FLAGS),'authorization flags')
    need(c.get('builder_sha256')==HASHES['builder'] and c.get('validator_sha256')==HASHES['validator'],'source hashes')
    need(c.get('builder_report_sha256')==sha(br) and c.get('validator_report_sha256')==sha(vr),'report hashes')

def route(request):
    need(set(request)=={'dimension','boundary','diffusivity','profile','D','L','T','N'},'request schema')
    need(request['dimension']==1 and type(request['dimension']) is int and request['boundary']=='zero_dirichlet' and request['diffusivity']=='constant' and request['profile']=='sine_unforced','unsupported scope')
    D,L,T,N=(request[k] for k in ('D','L','T','N'))
    need(all(type(v) in (float,int) and math.isfinite(v) and 1e-8<=v<=1000 for v in (D,L,T)),'parameter range')
    need(type(N) is int and 2<=N<=512,'resolution')
    need(D*T/(.4*(L/N)**2)<=20_000_000/N,'work budget')
    return ID

def example(): return dict(dimension=1,boundary='zero_dirichlet',diffusivity='constant',profile='sine_unforced',D=.07,L=1.3,T=.17,N=96)
def reuse(req,solve):
    route(req); D,L,T,N=(req[k] for k in ('D','L','T','N'))
    x,u,m=solve(D,L,T,N,lambda z:math.sin(math.pi*z/L),lambda z,t:0.)
    error=max(abs(v-math.sin(math.pi*z/L)*math.exp(-D*(math.pi/L)**2*T)) for z,v in zip(x,u))
    need(math.isfinite(error) and error<1e-4,'reuse benchmark failed'); return dict(request=req,max_error=error,passed=True,**m)
def fixture():
    return dict(state='LAB_ELIGIBILITY_PASSED',engine_id=ID,tests_passed=True,unit_tests=10,lab_eligible_engines=1,approved_engines=0,claims_verified=0,builder_sha256=HASHES['builder'],validator_sha256=HASHES['validator'],builder_report_sha256=sha(b'b'),validator_report_sha256=sha(b'v'),**FLAGS)
class Tests(unittest.TestCase):
    def test_certificate(self): verify_certificate(fixture(),b'b',b'v')
    def test_report_tamper(self):
        with self.assertRaises(ValueError): verify_certificate(fixture(),b'changed',b'v')
    def test_flags(self):
        with self.assertRaises(ValueError): verify_certificate(dict(fixture(),production_ready=True),b'b',b'v')
    def test_route(self): self.assertEqual(route(example()),ID)
    def test_boundary(self):
        with self.assertRaises(ValueError): route(dict(example(),boundary='neumann'))
    def test_dimension(self):
        with self.assertRaises(ValueError): route(dict(example(),dimension=2))
    def test_nan(self):
        with self.assertRaises(ValueError): route(dict(example(),D=float('nan')))
    def test_budget(self):
        with self.assertRaises(ValueError): route(dict(example(),D=1000,T=1000,N=512))
    def test_unknown(self):
        with self.assertRaises(ValueError): route(dict(example(),arbitrary_code='x'))
    def test_source_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'fake.py'; p.write_text('raise RuntimeError()')
            with self.assertRaises(ValueError): load_fixed(p,'builder')

def main():
    p=argparse.ArgumentParser()
    for name in ('root','report','builder-report','validator-report','builder','validator','certifier'): p.add_argument('--'+name,required=True)
    a=p.parse_args(); folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True)
    def report(path,prefix):
        f=Path(path).resolve(strict=True); need(f.parent==folder and f.name.startswith(prefix),'unexpected report path'); return read(f)
    tests=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)); need(tests.wasSuccessful(),'tests failed')
    br=report(a.builder_report,'rc564_builder_'); vr=report(a.validator_report,'rc565_validator_'); cr=report(a.report,'rc566_certifier_')
    verify_certificate(json.loads(cr),br,vr)
    need(sha(read(a.validator))==HASHES['validator'],'validator mismatch')
    cert=load_fixed(a.certifier,'certifier'); cert['gate'](json.loads(br),json.loads(vr),sha(br))
    builder=load_fixed(a.builder,'builder'); result=reuse(example(),builder['solve'])
    registry=dict(state='CONTROLLED_KNOWLEDGE_LAB_PASSED',engine_id=ID,capability='1D constant diffusion; homogeneous Dirichlet; FTCS',router_scope='unforced sine profile only',engine_origin='externally authored',source_hashes=HASHES,certificate_sha256=sha(cr),builder_report_sha256=sha(br),validator_report_sha256=sha(vr),reuse=result,unit_tests=tests.testsRun,tests_passed=True,lab_registered_engines=1,approved_engines=0,claims_verified=0,**FLAGS)
    dest=folder/('rc567_registry_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(registry,f,indent=2,allow_nan=False)
    print('STATE:',registry['state']); print('LAB REGISTERED ENGINES: 1'); print('REUSE MAX ERROR:',result['max_error']); print('APPROVED ENGINES: 0'); print('REPORT:',dest)
if __name__=='__main__': main()
