"""RC5.5.8: laboratory replay and independent arithmetic for fixed reference workflow."""
import argparse, copy, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from fractions import Fraction as F
import aurora_rc557_multidisciplinary as md
from aurora_rc554_fluids import flags, conditions

def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def require(ok):
    if not ok: raise ValueError('audit mismatch')
def audit(report):
    require(type(report) is dict)
    require(report.get('state')=='SYNTHETIC_MULTIDISCIPLINARY_WORKFLOW_LAB_PASSED')
    require(type(report.get('unit_tests')) is int and report['unit_tests']==12)
    require(type(report.get('generated_cases')) is int and report['generated_cases']==50)
    require(type(report.get('network_calls')) is int and report['network_calls']==0)
    require(all(report.get(k) is False for k in flags()))
    require(report.get('module_sha256')==sha(md.__file__))
    result=report.get('results'); require(type(result) is dict)
    # Independent reference, no calls to the circuit/energy calculators.
    s=result.get('stages'); require(type(s) is list and len(s)==3)
    require(all(type(x) is dict and type(x.get('output')) is dict for x in s))
    e,n,t=[x['output'] for x in s]
    v=F(12); resistances=[F(6),F(3)]; currents=[v/r for r in resistances]
    power=sum(v*i for i in currents); energy=power*60; rise=energy/(2*1000)
    require(e.get('source_current_A')==str(sum(currents)))
    require(e.get('source_power_W')==str(power))
    require(n.get('energy_J')==str(energy))
    require(t.get('heat_J')==str(energy) and t.get('temperature_rise_K')==str(rise))
    require(t.get('energy_residual_J')=='0')
    # Full deterministic replay checks schema, all outputs, flags, module and parent hashes.
    require(result==md.run())
    return dict(state='FIXED_REFERENCE_REPLAY_VERIFIED',stages=3,power_W=str(power),energy_J=str(energy),temperature_rise_K=str(rise),**flags())
def fixture():
    return dict(state='SYNTHETIC_MULTIDISCIPLINARY_WORKFLOW_LAB_PASSED',unit_tests=12,generated_cases=50,network_calls=0,module_sha256=sha(md.__file__),results=md.run(),**flags())
class Tests(unittest.TestCase):
    def reject(self,fn):
        r=fixture();fn(r)
        with self.assertRaises(ValueError):audit(r)
    def test_reference(self): self.assertEqual(audit(fixture())['temperature_rise_K'],'54/25')
    def test_power(self): self.reject(lambda r:r['results']['stages'][0]['output'].update(source_power_W='73'))
    def test_energy(self): self.reject(lambda r:r['results']['stages'][1]['output'].update(energy_J='4321'))
    def test_heat(self): self.reject(lambda r:r['results']['stages'][2]['output'].update(temperature_rise_K='3'))
    def test_residual(self): self.reject(lambda r:r['results']['stages'][2]['output'].update(energy_residual_J='1'))
    def test_flags(self): self.reject(lambda r:r.update(production_ready=True))
    def test_stage_flags(self): self.reject(lambda r:r['results']['stages'][0]['output'].update(engineering_verified=True))
    def test_module(self): self.reject(lambda r:r.update(module_sha256='0'*64))
    def test_parent(self): self.reject(lambda r:r['results']['stages'][1].update(parents=[]))
    def test_missing(self): self.reject(lambda r:r['results']['stages'].pop())
    def test_counts(self): self.reject(lambda r:r.update(unit_tests=True))
    def test_rehashed(self):
        def change(r):
            s=r['results']['stages'];s[0]['output']['branches'][0]['power_W']='25'
            for i,node in enumerate(s):
                if i:node['parents'][0]=s[i-1]['sha256']
                node['sha256']=md.digest({k:v for k,v in node.items() if k!='sha256'})
        self.reject(change)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    dest=a.root/'learning'/'evaluations'; files=sorted(dest.glob('rc557_multidisciplinary_*.json'))
    if not files:raise SystemExit('BLOCKED: RC557 report missing')
    src=files[-1]
    if src.stat().st_size>1024*1024:raise SystemExit('BLOCKED: report too large')
    raw=src.read_bytes(); result=audit(json.loads(raw))
    data=dict(state='ENGINEERING_REFERENCE_GUARD_LAB_PASSED',unit_tests=r.testsRun,source_report=src.name,source_sha256=hashlib.sha256(raw).hexdigest(),result=result,network_calls=0,**flags())
    out=dest/f'rc558_guardian_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('STAGES: 3');print('APPROVED PROPERTIES: 0');print('REPORT:',out)
if __name__=='__main__':main()
