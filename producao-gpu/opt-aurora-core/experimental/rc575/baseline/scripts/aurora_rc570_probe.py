"""Read-only local model discovery. No model execution or production changes."""
import argparse, json, hashlib, unittest, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime, timezone

ENDPOINTS=('http://127.0.0.1:11434/api/tags','http://127.0.0.1:11434/v1/models','http://127.0.0.1:1234/v1/models','http://127.0.0.1:8000/v1/models','http://127.0.0.1:8080/v1/models')
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def models(payload):
    if not isinstance(payload,dict): raise ValueError('invalid response')
    rows=payload.get('models',payload.get('data'))
    if not isinstance(rows,list): raise ValueError('missing model list')
    return sorted(set(x.get('name',x.get('id')) for x in rows if isinstance(x,dict) and isinstance(x.get('name',x.get('id')),str) and 0<len(x.get('name',x.get('id')))<256))[:100]

def probe(url):
    if url not in ENDPOINTS: raise ValueError('endpoint not allowed')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with opener.open(url,timeout=2) as r:
            raw=r.read(262145)
            if len(raw)>262144: raise ValueError('response too large')
            return dict(endpoint=url,state='MODEL_LIST_RECEIVED',models=models(json.loads(raw)))
    except (OSError,ValueError) as e:
        return dict(endpoint=url,state='UNAVAILABLE_OR_UNRECOGNIZED',error_type=type(e).__name__)

def validate(r):
    if not (r.get('state')=='CONTROLLED_KNOWLEDGE_LAB_PASSED' and r.get('lab_registered_engines')==1 and r.get('approved_engines')==0 and r.get('tests_passed') is True and all(r.get(k) is False for k in ('engineering_verified','production_ready','training_authorized','code_execution_authorized','research_authorized'))): raise ValueError('registry not eligible')

class Tests(unittest.TestCase):
    def test_ollama(self): self.assertEqual(models({'models':[{'name':'local:latest'}]}),['local:latest'])
    def test_openai(self): self.assertEqual(models({'data':[{'id':'local'}]}),['local'])
    def test_duplicates(self): self.assertEqual(models({'data':[{'id':'x'},{'id':'x'},{}]}),['x'])
    def test_empty(self): self.assertEqual(models({'data':[]}),[])
    def test_invalid(self):
        with self.assertRaises(ValueError): models({'error':'no'})
    def test_external(self):
        with self.assertRaises(ValueError): probe('https://example.com')
    def test_registry(self):
        with self.assertRaises(ValueError): validate({'state':'CONTROLLED_KNOWLEDGE_LAB_PASSED'})

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); p.add_argument('--probe-local',action='store_true'); a=p.parse_args()
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not t.wasSuccessful(): raise SystemExit(1)
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc567_registry_') or src.stat().st_size>1000000: raise ValueError('unexpected registry path')
    raw=src.read_bytes(); validate(json.loads(raw))
    results=[probe(u) for u in ENDPOINTS] if a.probe_local else []
    found=any(r.get('models') for r in results)
    report=dict(state='LOCAL_MODEL_CANDIDATE_FOUND' if found else 'LOCAL_MODEL_NOT_CONFIRMED',registry_sha256=hashlib.sha256(raw).hexdigest(),endpoints=results,unit_tests=t.testsRun,model_inference_verified=False,autonomous_learning_verified=False,approved_engines=0,claims_verified=0,production_ready=False,engineering_verified=False,training_authorized=False,code_execution_authorized=False,research_authorized=False)
    dest=folder/('rc570_probe_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
    print(json.dumps(report,indent=2)); print('REPORT:',dest)
if __name__=='__main__': main()
