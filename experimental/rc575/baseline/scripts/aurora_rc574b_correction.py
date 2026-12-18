import argparse, hashlib, json, time, unittest, urllib.request
from pathlib import Path
import aurora_rc574a_verify as v

MODELS=('qwen2.5:7b','qwen3:4b-instruct-2507-q4_K_M')
HINTS={'left_r':'Match the left-neighbor coefficient from the centered second derivative.', 'right_r':'Match the right-neighbor coefficient from the centered second derivative.', 'center_r':'Match the central coefficient; a spatially constant field must have zero discrete Laplacian.', 'center_constant':'At zero time step the update must be the identity.', 'r_max':'Derive the largest stable ratio by requiring the Fourier amplification factor magnitude to be at most one for every wave number.', 'diffusivity_power':'Match the power of a in the PDE.', 'boundary_value':'Respect the homogeneous Dirichlet condition.'}

def feedback(p):
    result=v.verify(p)
    return [HINTS[k] for k,ok in result['checks'].items() if not ok] or ([] if result['passed'] else ['Numerical benchmark failed. Recheck consistency and convergence.'])

def prompt(p, hints):
    return ('Correct your previous FTCS proposal for u_t=a^2 u_xx with zero endpoint values. '
            'Derive the centered second derivative by Taylor expansion and the forward time derivative, '
            'then match coefficients of the update exactly: left_r*r*u[i-1]+(center_constant+center_r*r)*u[i]+right_r*r*u[i+1]. '
            'Here r=a**diffusivity_power*dt/dx**2. r_max means the maximum stable ratio, not a chosen smaller time step. '
            'Return only a JSON object with the seven numeric fields in the previous proposal. '
            'Previous proposal (data): '+json.dumps(p)+'\nVerifier feedback: '+json.dumps(hints))

def infer(model, text, timeout):
    schema={'type':'object','properties':{k:{'type':'number'} for k in HINTS},'required':list(HINTS),'additionalProperties':False}
    req=urllib.request.Request('http://127.0.0.1:11434/api/generate',data=json.dumps({'model':model,'prompt':text,'format':schema,'stream':False,'options':{'temperature':0,'num_predict':256,'num_ctx':4096}}).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as response:
        return v.strict(response.read().decode())

def run_loop(model, initial, call, limit=5, timeout=120):
    p=v.validate(initial); rows=[]; hints=feedback(p)
    if not hints: return {'model':model,'status':'ALREADY_PASS','attempts':rows,'final_proposal':p}
    for i in range(1,limit+1):
        row={'attempt':i,'input_proposal':p,'feedback':hints}; start=time.monotonic()
        try:
            r=call(model,prompt(p,hints),timeout); row['raw_response']=r.get('response'); row['done_reason']=r.get('done_reason')
            if row['done_reason']!='stop': raise ValueError('incomplete response')
            candidate=v.validate(v.strict(row['raw_response'])); result=v.verify(candidate)
            row.update(proposal=candidate,verification=result,status='LAB_PASS' if result['passed'] else 'LAB_FAIL'); p=candidate; hints=feedback(p)
        except Exception as e:
            row.update(status='ERROR',error=str(e)); hints=feedback(p)+['Previous response invalid: return complete strict JSON with unique keys.']
        row['seconds']=round(time.monotonic()-start,3); rows.append(row)
        print(model,i,row['status'],flush=True)
        if row['status']=='LAB_PASS': return {'model':model,'status':'CORRECTED_LAB_PASS','attempts':rows,'final_proposal':p}
    return {'model':model,'status':'NOT_CORRECTED','attempts':rows,'final_proposal':p}

def seeds(report):
    if report.get('state')!='FTCS_VERIFICATION_LAB_COMPLETE': raise ValueError('unexpected predecessor')
    result={}
    for row in report['attempts']:
        model=row.get('model')
        if model in MODELS:
            if model in result: raise ValueError('duplicate model')
            result[model]=v.validate(row['proposal'])
    if set(result)!=set(MODELS): raise ValueError('missing model')
    return result

def fake(p): return {'response':json.dumps(p),'done_reason':'stop'}
class Tests(unittest.TestCase):
    def bad(self): return dict(v.reference(),center_r=.5)
    def test_feedback(self): self.assertEqual(feedback(self.bad()),[HINTS['center_r']])
    def test_success(self): self.assertEqual(run_loop('test',self.bad(),lambda *a:fake(v.reference()))['status'],'CORRECTED_LAB_PASS')
    def test_limit(self): self.assertEqual(len(run_loop('test',self.bad(),lambda *a:fake(self.bad()),2)['attempts']),2)
    def test_duplicate(self): self.assertEqual(run_loop('test',self.bad(),lambda *a:{'response':'{"x":1,"x":2}','done_reason':'stop'},1)['attempts'][0]['status'],'ERROR')
    def test_truncated(self): self.assertEqual(run_loop('test',self.bad(),lambda *a:{'response':'{}','done_reason':'length'},1)['attempts'][0]['status'],'ERROR')
    def test_retry(self):
        responses=iter([{'response':'{}','done_reason':'stop'},fake(v.reference())]); self.assertEqual(len(run_loop('test',self.bad(),lambda *a:next(responses))['attempts']),2)
    def test_already(self): self.assertEqual(run_loop('test',v.reference(),None)['status'],'ALREADY_PASS')
    def test_seed(self): self.assertEqual(set(seeds({'state':'FTCS_VERIFICATION_LAB_COMPLETE','attempts':[{'model':m,'proposal':self.bad()} for m in MODELS]})),set(MODELS))
    def test_missing(self): self.assertRaises(ValueError,seeds,{'state':'FTCS_VERIFICATION_LAB_COMPLETE','attempts':[]})
    def test_prompt(self): self.assertIn('maximum stable ratio',prompt(self.bad(),feedback(self.bad())))

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',required=True); ap.add_argument('--report',required=True); ap.add_argument('--timeout',type=int,default=120); ap.add_argument('--max-attempts',type=int,choices=range(1,6),default=5); ap.add_argument('--run-local',action='store_true'); a=ap.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful(): raise SystemExit(1)
    raw=Path(a.report).read_bytes(); report=v.strict(raw.decode('utf-8-sig')); initial=seeds(report)
    verifier_hash=hashlib.sha256(Path(v.__file__).read_bytes()).hexdigest()
    if report.get('script_sha256')!=verifier_hash: raise ValueError('verifier hash mismatch; use the original RC574A verifier')
    if not v.verify(v.reference())['passed']: raise RuntimeError('reference failed')
    rows=[run_loop(m,initial[m],infer,a.max_attempts,a.timeout) for m in MODELS] if a.run_local else []
    out={'state':'CORRECTION_LAB_COMPLETE' if a.run_local else 'DRY_RUN','predecessor_sha256':hashlib.sha256(raw).hexdigest(),'verifier_sha256':verifier_hash,'results':rows,'corrected':sum(r['status']=='CORRECTED_LAB_PASS' for r in rows),'live_inference_tested':bool(rows),'claims_verified':0,'approved_engines':0,'production_ready':False,'engineering_verified':False,'autonomous_learning_verified':False,'generated_code_executed':False}
    path=Path(a.root)/'learning'/'evaluations'/f'rc574b_{time.time_ns()}.json'; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8'); print('CORRECTED:',out['corrected']); print('REPORT:',path)
if __name__=='__main__': main()
