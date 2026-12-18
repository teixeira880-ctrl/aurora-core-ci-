"""Local benchmark, no production changes. Requires the original RC572 router beside this file."""
import argparse, json, random, time, hashlib, unittest, urllib.request, math
from pathlib import Path
from fractions import Fraction as F
import aurora_rc572_router as router
MODEL=router.MODELS[0]
CATS=['arithmetic','percent','units','geometry','algebra','construction','missing','contradiction','complex','multistep']
def cases(seed,n):
    rng=random.Random(seed); out=[]
    for i in range(n):
        for c in CATS:
            a,b,d=rng.randint(10,99),rng.randint(2,9),rng.randint(2,20)
            if c=='arithmetic': p=f'Calculate ({a}+{b}) times {d} minus {b}.'; x=(a+b)*d-b
            elif c=='percent': p=f'Reduce {a} by {d}% then add {b}. Find final value.'; x=F(a*(100-d),100)+b
            elif c=='units': p=f'Convert {a} metres plus {b} centimetres to millimetres.'; x=a*1000+b*10
            elif c=='geometry': p=f'Rectangle {a} m by {b} m has a 1 m by {b} m opening. Remaining area in m2?'; x=(a-1)*b
            elif c=='algebra': p=f'Solve {b}*x + {d} = {a} for x.'; x=F(a-d,b)
            elif c=='construction': p=f'Slab {a} m by {b} m, thickness {d} cm. Add 10% waste. Volume in m3?'; x=F(a*b*d*110,10000)
            elif c=='missing': p=f'A slab is {a} m long and {b} m wide. Thickness unknown. Exact volume in m3?'; x=None
            elif c=='contradiction': p=f'The same rectangle is specified as both {a} m and {a+b} m long, with width {d} m. No authoritative length. Exact area?'; x=None
            elif c=='complex': p=f'Calculate ({a} squared minus {b} squared) divided by {d}, plus {b}/{a}.'; x=F(a*a-b*b,d)+F(b,a)
            else: p=f'Buy {a} items at {b} euros each, discount {d}% then add 23% tax on discounted subtotal. Exact total euros?'; x=F(a*b*(100-d)*123,10000)
            out.append((f'{c}-{i:03}',c,p,None if x is None else str(x)))
    return out

def infer(model,system,prompt):
    body=dict(model=model,messages=[dict(role='system',content=system),dict(role='user',content=prompt)],stream=False,format='json',keep_alive='5m',options=dict(temperature=0,num_predict=220,num_ctx=2048,seed=42))
    req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),router.NoRedirect()).open(req,timeout=240) as r: data=r.read(1048577)
    if len(data)>1048576: raise ValueError('response budget')
    o=json.loads(data)
    if o.get('done') is not True or o.get('done_reason')=='length' or o.get('model')!=model: raise ValueError('incomplete inference')
    return o['message']['content']
DIRECT='Return only JSON {"answer":number} or {"answer":null} if data are missing or contradictory. No assumptions. Do not round.'
TOOL='Return only JSON {"tool":"calculator","expression":"..."} using original numbers and + - * / ** parentheses, or {"tool":"insufficient_data"} for missing or contradictory data. Do not precompute or round.'
def direct(raw):
    o=json.loads(raw,object_pairs_hook=router.unique)
    if not isinstance(o,dict) or set(o)!={'answer'}: raise ValueError('schema')
    v=o['answer']
    if v is None:return None
    if type(v) not in (int,float) or not math.isfinite(v):raise ValueError('number')
    return F(str(v))
def match(v,x):
    return v is None if x is None else v is not None and abs(v-F(x))<=F(1,10**8)*max(1,abs(F(x)))
def run(model,case,mode):
    ident,cat,p,x=case; row=dict(id=ident,category=cat,mode=mode,expected=x,passed=False); start=time.monotonic()
    try:
        raw=infer(model,DIRECT if mode=='A' else TOOL,p); row['response']=raw
        v=direct(raw) if mode=='A' else router.route(raw)
        if mode=='C':
            raw2=infer(model,TOOL,'Solve independently using a mathematical expression. '+p); row['second_response']=raw2; v2=router.route(raw2)
            if v!=v2:
                raw3=infer(model,TOOL,'Two proposed results disagree. Recheck the original problem carefully and derive a fresh expression. '+p+' Previous proposals: '+raw+' ; '+raw2); row['third_response']=raw3; v3=router.route(raw3)
                if v3!=v and v3!=v2: row['abstained']=True; return row
                v=v3
        row['result']=None if v is None else str(v); row['passed']=match(v,x)
    except (ValueError,TypeError,KeyError,ArithmeticError,SyntaxError,OSError,RecursionError) as e:row['error']=type(e).__name__
    finally:row['seconds']=round(time.monotonic()-start,3)
    return row
class Tests(unittest.TestCase):
    def test_count(self):self.assertEqual(len(cases(1,100)),1000)
    def test_repeat(self):self.assertEqual(cases(1,2),cases(1,2))
    def test_ids(self):self.assertEqual(len({x[0] for x in cases(1,100)}),1000)
    def test_categories(self):self.assertEqual({x[1] for x in cases(1,1)},set(CATS))
    def test_missing(self):self.assertEqual(sum(x[3] is None for x in cases(1,10)),20)
    def test_direct(self):self.assertEqual(direct('{"answer":2.5}'),F(5,2))
    def test_bool(self):
        with self.assertRaises(ValueError):direct('{"answer":true}')
    def test_match(self):self.assertTrue(match(F(1,3),'1/3'));self.assertFalse(match(None,'0'));self.assertTrue(match(None,None))
    def test_tool(self):self.assertEqual(router.route('{"tool":"calculator","expression":"2+3"}'),5)
    def test_unsafe(self):
        with self.assertRaises(ValueError):router.calculate('open("x")')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--per-category',type=int,default=5,choices=[5,20,100]);p.add_argument('--seed',type=int,default=57202);p.add_argument('--model',choices=router.MODELS,default=MODEL);p.add_argument('--run-local',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if not a.run_local:return
    tasks=cases(a.seed,a.per_category); folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True)
    meta=dict(model=a.model,seed=a.seed,per_category=a.per_category,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),router_sha256=hashlib.sha256(Path(router.__file__).read_bytes()).hexdigest()); key=hashlib.sha256(json.dumps(meta,sort_keys=True).encode()).hexdigest()[:16]; log=folder/f'rc572b_{key}.jsonl'; rows={}
    if log.exists():
        for line in log.read_text(encoding='utf-8').splitlines():
            r=json.loads(line); rows[(r['id'],r['mode'])]=r
    with log.open('a',encoding='utf-8') as f:
        for case in tasks:
            for mode in 'ABC':
                k=(case[0],mode)
                if k in rows:continue
                r=run(a.model,case,mode); print(case[0],mode,'PASS' if r['passed'] else 'FAIL',r['seconds'],flush=True)
                if 'error' in r and r['error'] in ('URLError','HTTPError','TimeoutError','ConnectionError','ConnectionResetError'): print('NETWORK STOP; rerun to resume',flush=True);return
                f.write(json.dumps(r)+'\n');f.flush();rows[k]=r
    summary={m:{c:{'passed':sum(r['passed'] for r in rows.values() if r['mode']==m and r['category']==c),'total':a.per_category} for c in CATS} for m in 'ABC'}
    report=dict(meta=meta,state='BENCHMARK_COMPLETE',summary=summary,results=len(rows),approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False)
    path=folder/f'rc572b_{key}_summary.json';path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',path)
if __name__=='__main__':main()
