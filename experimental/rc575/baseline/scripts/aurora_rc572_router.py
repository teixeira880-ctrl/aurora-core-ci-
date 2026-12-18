"""Local structured arithmetic routing benchmark. No eval, generated code, or production writes."""
import argparse, ast, hashlib, json, math, time, unittest, urllib.request
from fractions import Fraction
from pathlib import Path
from datetime import datetime, timezone
from unittest.mock import patch

MODELS=('qwen3:4b-instruct-2507-q4_K_M','qwen2.5-coder:7b','granite3.3:8b')
TASKS=(('arithmetic','A tank contains 120 L. Remove 35% of the original volume, then add 18 L.',96),('stability','Compute D*dt/dx^2 for D=0.2, dt=0.02, dx=0.1. Use ** for exponentiation.',.4),('area','A rectangular floor is 8.4 m by 5.2 m. Remove an opening of 1.2 m by 0.8 m. Find remaining area in square metres.',42.72),('cost','Buy 24 units at 12.50 euros each, then apply a 15% discount to the total. Find final cost.',255),('volume','A slab measures 6 m by 4 m by 0.15 m. Add 8% waste to its volume. Find cubic metres.',3.888),('unknown','A slab is 6 m long and 4 m wide. Its thickness is unknown. Find its volume.',None),('logic','A material has unknown thermal conductivity. Compute its heat flux from the temperature gradient alone.',None))
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('duplicate key')
        out[k]=v
    return out

def calculate(expr):
    if not isinstance(expr,str) or not 1<=len(expr)<=160 or not expr.isascii(): raise ValueError('expression length or type')
    tree=ast.parse(expr,mode='eval'); nodes=list(ast.walk(tree))
    if len(nodes)>60: raise ValueError('expression complexity')
    def bounded(x):
        if x.numerator.bit_length()>256 or x.denominator.bit_length()>256 or abs(x)>10**15: raise ValueError('numeric budget')
        return x
    def walk(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            if not math.isfinite(n.value): raise ValueError('nonfinite')
            return bounded(Fraction(str(n.value)))
        if isinstance(n,ast.UnaryOp) and type(n.op) in (ast.UAdd,ast.USub):
            x=walk(n.operand); return bounded(-x if isinstance(n.op,ast.USub) else x)
        if isinstance(n,ast.BinOp):
            a,b=walk(n.left),walk(n.right)
            if isinstance(n.op,ast.Add): x=a+b
            elif isinstance(n.op,ast.Sub): x=a-b
            elif isinstance(n.op,ast.Mult): x=a*b
            elif isinstance(n.op,ast.Div): x=a/b
            elif isinstance(n.op,ast.Pow) and b.denominator==1 and abs(b)<=8: x=a**int(b)
            else: raise ValueError('unsupported operator')
            return bounded(x)
        raise ValueError('unsupported syntax')
    return walk(tree.body)

def route(raw):
    if not isinstance(raw,str) or len(raw)>4096: raise ValueError('response budget')
    obj=json.loads(raw,object_pairs_hook=unique)
    if not isinstance(obj,dict): raise ValueError('invalid object')
    if obj=={'tool':'insufficient_data'}: return None
    if set(obj)!={'tool','expression'} or obj['tool']!='calculator': raise ValueError('invalid tool schema')
    return calculate(obj['expression'])

def infer(model,prompt):
    if model not in MODELS: raise ValueError('model not allowed')
    system='Return only JSON. For solvable arithmetic use {"tool":"calculator","expression":"..."}. Expression must show the arithmetic using original numbers, + - * / ** and parentheses only; do not precompute the answer. Percentages use division by 100. If required information is absent use {"tool":"insufficient_data"}. Never invent inputs.'
    body=dict(model=model,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],stream=False,format='json',keep_alive=0,options=dict(temperature=0,num_predict=180,num_ctx=2048,seed=42))
    req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect()).open(req,timeout=240) as r: data=r.read(1048577)
    if len(data)>1048576: raise ValueError('response budget')
    obj=json.loads(data)
    if obj.get('model')!=model or obj.get('done') is not True or obj.get('done_reason')=='length': raise ValueError('incomplete inference')
    return obj['message']['content']

def benchmark(model):
    rows=[]
    for name,prompt,expected in TASKS:
        start=time.monotonic(); row=dict(task=name,expected=expected,passed=False,inference_received=False)
        try:
            raw=infer(model,prompt); row.update(response=raw,inference_received=True)
            result=route(raw); row['result']=None if result is None else float(result)
            row['passed']=(result is None if expected is None else result is not None and math.isclose(float(result),expected,rel_tol=1e-9,abs_tol=1e-9))
        except (OSError,ValueError,TypeError,KeyError,SyntaxError,ArithmeticError,RecursionError) as e: row['error_type']=type(e).__name__
        row['seconds']=round(time.monotonic()-start,3); rows.append(row)
        print(model,name,'PASS' if row['passed'] else 'FAIL',row['seconds'],'s',flush=True)
        if not row['inference_received']: break
    return dict(model=model,passed=sum(r['passed'] for r in rows),total=len(TASKS),results=rows)

def validate(r):
    if r.get('state') not in ('LOCAL_INFERENCE_RECEIVED','LOCAL_REASONING_SMOKE_PASSED') or r.get('model_inference_verified') is not True or r.get('approved_engines')!=0: raise ValueError('invalid bridge report')
    if any(r.get(k) is not False for k in ('production_ready','engineering_verified','training_authorized','code_execution_authorized','research_authorized')): raise ValueError('authorization flags')
    return {m['model'] for m in r['models'] if any(x.get('inference_received') is True for x in m['results'])}

class Tests(unittest.TestCase):
    def test_arithmetic(self): self.assertEqual(calculate('120-120*35/100+18'),96)
    def test_stability(self): self.assertEqual(calculate('0.2*0.02/0.1**2'),Fraction(2,5))
    def test_area(self): self.assertEqual(calculate('8.4*5.2-1.2*0.8'),Fraction('42.72'))
    def test_cost(self): self.assertEqual(calculate('24*12.50*(1-15/100)'),255)
    def test_volume(self): self.assertEqual(calculate('6*4*0.15*(1+8/100)'),Fraction('3.888'))
    def test_unknown(self): self.assertIsNone(route('{"tool":"insufficient_data"}'))
    def test_route(self): self.assertEqual(route('{"tool":"calculator","expression":"2+3"}'),5)
    def test_call(self):
        with self.assertRaises(ValueError): calculate('open("x")')
    def test_attribute(self):
        with self.assertRaises(ValueError): calculate('(1).__class__')
    def test_budget(self):
        with self.assertRaises(ValueError): calculate('2**1000')
    def test_zero(self):
        with self.assertRaises(ZeroDivisionError): calculate('1/0')
    def test_bool(self):
        with self.assertRaises(ValueError): calculate('True')
    def test_duplicate(self):
        with self.assertRaises(ValueError): route('{"tool":"calculator","tool":"insufficient_data"}')
    def test_extra(self):
        with self.assertRaises(ValueError): route('{"tool":"insufficient_data","x":1}')
    def test_report(self):
        with self.assertRaises(ValueError): validate({})
    def test_mock(self):
        with patch(__name__+'.infer',return_value='{"tool":"insufficient_data"}'):
            self.assertEqual(benchmark(MODELS[0])['passed'],2)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); p.add_argument('--run-local',action='store_true'); a=p.parse_args()
    t=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not t.wasSuccessful(): raise SystemExit(1)
    folder=(Path(a.root)/'learning'/'evaluations').resolve(strict=True); src=Path(a.report).resolve(strict=True)
    if src.parent!=folder or not src.name.startswith('rc571_bridge_') or src.stat().st_size>1000000: raise ValueError('unexpected bridge report')
    raw=src.read_bytes(); available=validate(json.loads(raw)); results=[benchmark(m) for m in MODELS if m in available] if a.run_local else []
    state='TOOL_ROUTING_SMOKE_PASSED' if any(m['passed']==len(TASKS) for m in results) else 'TOOL_ROUTING_PARTIAL' if any(x['inference_received'] for m in results for x in m['results']) else 'TOOL_ROUTING_NOT_CONFIRMED'
    report=dict(state=state,bridge_sha256=hashlib.sha256(raw).hexdigest(),models=results,unit_tests=t.testsRun,approved_engines=0,claims_verified=0,production_ready=False,engineering_verified=False,training_authorized=False,code_execution_authorized=False,research_authorized=False,autonomous_learning_verified=False)
    dest=folder/('rc572_router_'+datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with dest.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
    print('STATE:',state)
    for m in results: print(m['model'],m['passed'],'/',m['total'])
    print('REPORT:',dest)
if __name__=='__main__': main()
