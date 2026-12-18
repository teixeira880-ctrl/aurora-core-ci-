"""Local Ollama inference benchmark; no generated code execution or production changes."""
import argparse, json, hashlib, time, unittest, urllib.request, math
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

URL='http://127.0.0.1:11434/api/chat'
MODELS=('qwen2.5-coder:7b','qwen3:4b-instruct-2507-q4_K_M','granite3.3:8b')
TASKS=(('arithmetic','A tank contains 120 L. Remove 35% of the original volume, then add 18 L. Return {"answer": number} in litres.',96),('stability','For explicit 1D diffusion, D=0.2, dx=0.1, dt=0.02 in consistent units. Compute D*dt/dx^2. Return {"answer": number}.',0.4),('logic','All approved engines have passed validation. Engine X has not passed validation. Is X approved? Return {"answer": boolean}.',False),('unknown','A material has unknown thermal conductivity. Can its steady heat flux be uniquely computed from temperature gradient alone? Return {"answer": boolean}.',False))
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def score(raw,expected):
    try:
        obj=json.loads(raw); actual=obj['answer']
        if set(obj)!={'answer'}: return False
        if isinstance(expected,bool): return type(actual) is bool and actual==expected
        return type(actual) in (int,float) and math.isfinite(actual) and math.isclose(actual,expected,rel_tol=1e-8,abs_tol=1e-8)
    except (ValueError,TypeError,KeyError,OverflowError): return False

def validate(report):
    if report.get('state')!='LOCAL_MODEL_CANDIDATE_FOUND' or report.get('approved_engines')!=0: raise ValueError('invalid probe report')
    if any(report.get(k) is not False for k in ('production_ready','engineering_verified','training_authorized','code_execution_authorized','research_authorized')): raise ValueError('invalid authorization flags')
    return {m for e in report['endpoints'] if e.get('endpoint')=='http://127.0.0.1:11434/api/tags' and e.get('state')=='MODEL_LIST_RECEIVED' for m in e.get('models',[]) if isinstance(m,str)}

def infer(model,prompt):
    if model not in MODELS: raise ValueError('model not allowed')
    body={'model':model,'messages':[{'role':'system','content':'Answer the task with a JSON object only. Do not include explanation.'},{'role':'user','content':prompt}], 'stream':False,'format':'json','keep_alive':0,'options':{'temperature':0,'num_predict':128,'num_ctx':2048,'seed':42}}
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(URL,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with opener.open(req,timeout=240) as r:
        raw=r.read(1048577)
        if len(raw)>1048576: raise ValueError('response too large')
    obj=json.loads(raw)
    if obj.get('done') is not True or obj.get('model')!=model or obj.get('done_reason')=='length': raise ValueError('incomplete or unexpected model response')
    content=obj['message']['content']
    if not isinstance(content,str): raise ValueError('invalid content')
    return content

def benchmark(model):
    rows=[]
    for name,prompt,expected in TASKS:
        start=time.monotonic()
        try:
            raw=infer(model,prompt); row=dict(task=name,response=raw,passed=score(raw,expected),inference_received=True)
        except (OSError,ValueError,KeyError,TypeError) as e:
            row=dict(task=name,passed=False,inference_received=False,error_type=type(e).__name__)
        row['seconds']=round(time.monotonic()-start,3); rows.append(row)
        print(model,name,'PASS' if row['passed'] else 'FAIL',row['seconds'],'s',flush=True)
        if not row['inference_received']: break
    return dict(model=model,passed=sum(r['passed'] for r in rows),total=len(TASKS),results=rows)

class Tests(unittest.TestCase):
    def test_numeric(self): self.assertTrue(score('{"answer":0.4}',.4))
    def test_boolean(self): self.assertTrue(score('{"answer":false}',False))
    def test_wrong_type(self): self.assertFalse(score('{"answer":0}',False))
    def test_nan(self): self.assertFalse(score('{"answer":NaN}',1))
    def test_invalid(self): self.assertFalse(score('not json',1))
    def test_extra(self): self.assertFalse(score('{"answer":1,"other":2}',1))
    def test_model(self):
        with self.assertRaises(ValueError): infer('external','x')
    def test_report(self):
        with self.assertRaises(ValueError): validate({})
    def test_mock(self):
        with patch(__name__+'.infer',return_value='{"answer":false}'):
            self.assertEqual(benchmark(MODELS[0])['passed'],2)
    def test_failure(self):
        with patch(__name__+'.infer',side_effect=TimeoutError):
            self.assertEqual(len(benchmark(MODELS[0])['results']),1)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); p.add_argument('--run-local',action='store_true'); a=p.parse_args()
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not t.wasSuccessful(): raise SystemExit(1)
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc570_probe_') or src.stat().st_size>1000000: raise ValueError('unexpected probe path')
    raw=src.read_bytes(); available=validate(json.loads(raw))
    results=[benchmark(m) for m in MODELS if m in available] if a.run_local else []
    received=any(r['inference_received'] for m in results for r in m['results'])
    passed=any(m['passed']==len(TASKS) for m in results)
    state='LOCAL_REASONING_SMOKE_PASSED' if passed else 'LOCAL_INFERENCE_RECEIVED' if received else 'LOCAL_INFERENCE_NOT_CONFIRMED'
    report=dict(state=state,probe_sha256=hashlib.sha256(raw).hexdigest(),models=results,unit_tests=t.testsRun,model_inference_verified=received,autonomous_learning_verified=False,approved_engines=0,claims_verified=0,production_ready=False,engineering_verified=False,training_authorized=False,code_execution_authorized=False,research_authorized=False)
    dest=folder/('rc571_bridge_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
    print('STATE:',state)
    for m in results: print(m['model'],m['passed'],'/',m['total'])
    print('REPORT:',dest)
if __name__=='__main__': main()
