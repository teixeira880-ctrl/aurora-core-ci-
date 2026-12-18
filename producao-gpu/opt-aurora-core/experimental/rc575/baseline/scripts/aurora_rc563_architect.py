"""RC5.6.3: offline algorithm specification lab; no production writes."""
import argparse, json, hashlib, unittest, math
from pathlib import Path
from datetime import datetime, timezone

def classify(title):
    t=title.lower()
    if any(x in t for x in ('arterial','stokes','fractional','spherical','three-dimensional')): return 'OUT_OF_SCOPE'
    if 'porous media' in t: return 'ADJACENT'
    if 'diffusion' in t: return 'REVIEW_PRIORITY'
    return 'UNDETERMINED'

def exact(x,t,D,L): return math.sin(math.pi*x/L)*math.exp(-D*(math.pi/L)**2*t)
def manufactured(x,t,D): return math.exp(-t)*math.sin(math.pi*x), (D*math.pi**2-1)*math.exp(-t)*math.sin(math.pi*x)
def spec():
    return {'id':'diffusion_1d_constant_dirichlet_v0','status':'PROPOSED_UNVALIDATED','pde':'u_t = D*u_xx + f','domain':'0 <= x <= L, t >= 0','constraints':['finite inputs','D > 0','L > 0','homogeneous Dirichlet boundaries','constant D'],'units':{'D':'m^2/s','L':'m','t':'s','f':'u/s'},'method':'FTCS explicit centered spatial differences','update':'u_i^(n+1)=u_i^n+r*(u_(i-1)^n-2*u_i^n+u_(i+1)^n)+dt*f_i^n','stability':'r=D*dt/dx^2 <= 0.5 for diffusion operator','expected_order':'O(dt + dx^2) for sufficiently smooth solutions','benchmarks':[{'id':'sine_decay','exact':'sin(pi*x/L)*exp(-D*(pi/L)^2*t)','f':'0'},{'id':'manufactured','L':1,'exact':'exp(-t)*sin(pi*x)','f':'(D*pi^2-1)*exp(-t)*sin(pi*x)'}],'future_acceptance':['independent reference review','boundary and initial condition tests','reject unstable time steps','grid refinement with dt proportional to dx^2','observed convergence near second order under coupled refinement','report absolute errors and tolerances'],'evidence_status':'MATHEMATICAL_HYPOTHESIS_NOT_SOURCE_VERIFIED'}

def build(data):
    if data.get('state')!='METADATA_RETRIEVAL_COMPLETE' or not isinstance(data.get('candidates'),list): raise ValueError('Invalid RC562 report')
    rows=[]
    for c in data['candidates']:
        rows.append({'doi':c.get('doi'),'title':c.get('title'),'priority':classify(c.get('title') or ''),'state':'UNVERIFIED_METADATA','full_text_read':False,'claim_verified':False})
    return {'state':'ALGORITHM_ARCHITECT_LAB_PASSED','candidates':rows,'specification':spec(),'claims_verified':0,'approved_engines':0,'engineering_verified':False,'production_ready':False,'training_authorized':False,'code_execution_authorized':False,'research_authorized':False}
class Tests(unittest.TestCase):
    def test_priority(self): self.assertEqual(classify('one dimensional diffusion'),'REVIEW_PRIORITY')
    def test_scope(self): self.assertEqual(classify('fractional diffusion'),'OUT_OF_SCOPE')
    def test_adjacent(self): self.assertEqual(classify('porous media'),'ADJACENT')
    def test_unknown(self): self.assertEqual(classify('unknown'),'UNDETERMINED')
    def test_initial(self): self.assertAlmostEqual(exact(.5,0,1,1),1)
    def test_boundary(self): self.assertAlmostEqual(exact(1,1,1,1),0)
    def test_decay(self): self.assertLess(exact(.5,1,1,1),exact(.5,0,1,1))
    def test_manufactured(self): self.assertAlmostEqual(manufactured(.5,0,1)[1],math.pi**2-1)
    def test_flags(self): self.assertFalse(build({'state':'METADATA_RETRIEVAL_COMPLETE','candidates':[]})['production_ready'])
    def test_metadata(self): self.assertFalse(build({'state':'METADATA_RETRIEVAL_COMPLETE','candidates':[{'title':'diffusion','claim_verified':True}]})['candidates'][0]['claim_verified'])
    def test_invalid(self):
        with self.assertRaises(ValueError): build({})
    def test_spec(self): self.assertEqual(spec()['status'],'PROPOSED_UNVALIDATED')

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); a=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful(): raise SystemExit(1)
    root=Path(a.root).resolve(strict=True); folder=(root/'learning'/'evaluations').resolve(strict=True); source=Path(a.report).resolve(strict=True)
    if source.parent!=folder or not source.name.startswith('rc562_research_'): raise ValueError('Expected RC562 report inside evaluations')
    raw=source.read_bytes(); report=build(json.loads(raw.decode('utf-8-sig'))); report['input_sha256']=hashlib.sha256(raw).hexdigest(); report['unit_tests']=result.testsRun
    stamp=datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f'); dest=folder/f'rc563_architect_{stamp}.json'
    with dest.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2,ensure_ascii=False)
    print('STATE:',report['state']); print('CANDIDATES:',len(report['candidates'])); print('SPECIFICATIONS: 1'); print('CLAIMS VERIFIED: 0'); print('APPROVED ENGINES: 0'); print('REPORT:',dest)
if __name__=='__main__': main()
