"""RC5.7.2G: paired model comparison, no production changes."""
import argparse, json, hashlib, subprocess, sys, time, unittest, urllib.request
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import aurora_rc572f_reasoning as prev
import aurora_rc572d_units as u
import aurora_rc572_router as calc
MODELS=['qwen3:4b-instruct-2507-q4_K_M','qwen2.5-coder:7b','qwen2.5:7b','granite3.3:8b']
OPS=['add','subtract','multiply','divide','increase_percent','decrease_percent','product_with_reserve','insufficient_data']

def evaluate(plan,qs,target):
    if not isinstance(plan,dict) or set(plan)!={'operation','operands'}:raise ValueError('schema')
    op,ids=plan['operation'],plan['operands']
    if op not in OPS or not isinstance(ids,list) or not all(isinstance(x,str) for x in ids):raise ValueError('schema')
    if op=='insufficient_data':
        if ids:raise ValueError('abstention operands')
        return None
    if not 1<=len(ids)<=8 or Counter(ids)!=Counter(q['id'] for q in qs):raise ValueError('coverage')
    if op in ('subtract','divide','increase_percent','decrease_percent') and len(ids)!=2:raise ValueError('arity')
    if op in ('add','multiply') and len(ids)<2:raise ValueError('arity')
    if op=='product_with_reserve' and len(ids)<3:raise ValueError('arity')
    lookup={q['id']:q for q in qs}
    def fold(symbol,items):
        x=items[0]
        for y in items[1:]:x=[symbol,x,y]
        return x
    if op in ('increase_percent','decrease_percent','product_with_reserve'):
        if lookup[ids[-1]]['unit']!='%' or any(lookup[i]['unit']=='%' for i in ids[:-1]):raise ValueError('percent position')
        base=fold('*',ids[:-1]);expr=['*',base,['-' if op=='decrease_percent' else '+','one',ids[-1]]]
    else:
        expr=fold({'add':'+','subtract':'-','multiply':'*','divide':'/'}[op],ids)
    return prev.evaluate({'tool':'quantity_plan','expression':expr},qs,target)

def worker():
    inp=json.load(sys.stdin);model=inp.pop('model')
    if model not in MODELS:raise ValueError('model')
    instruction='Escolhe uma operação e os IDs dos dados, sem calcular ou converter unidades. Responde apenas JSON com operation e operands. Operações: add (somar), subtract (inicial menos retirado, nessa ordem), multiply (produto de 2 ou mais medidas), divide, increase_percent, decrease_percent, product_with_reserve (produto de medidas vezes 1 mais percentagem, ID percentual no fim), insufficient_data (operands vazio). Exemplo de formato: {"operation":"subtract","operands":["q0","q1"]}. Usa cada ID relevante uma vez. Se houver dados irrelevantes, incompatíveis ou insuficientes, abstém-te. Nunca introduzas fatores numéricos.'
    body=dict(model=model,messages=[dict(role='system',content=instruction),dict(role='user',content=json.dumps(inp,ensure_ascii=False))],stream=False,format='json',keep_alive='5m',options=dict(temperature=0,num_predict=120))
    req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),calc.NoRedirect()).open(req,timeout=45) as r:data=r.read(1000001)
    if len(data)>1000000:raise ValueError('size')
    obj=json.loads(data)
    if obj.get('done') is not True or obj.get('done_reason')=='length':raise ValueError('incomplete')
    print(json.dumps(obj['message']['content']))

def infer(model,prompt,qs,target,timeout):
    p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker'],input=json.dumps(dict(model=model,prompt=prompt,quantities=qs,target=target)),encoding='utf-8',capture_output=True,timeout=timeout)
    if p.returncode:raise RuntimeError('worker failed')
    return json.loads(p.stdout)

class Tests(unittest.TestCase):
    def check(self,i,op,ids):
        p,t,a=prev.CASES[i];return evaluate(dict(operation=op,operands=ids),prev.entities(p),t)
    def test_sub(self):self.assertEqual(self.check(0,'subtract',['q0','q1']),F('8.5'))
    def test_sum(self):self.assertEqual(self.check(1,'add',['q0','q1']),2000)
    def test_product(self):self.assertEqual(self.check(2,'multiply',['q0','q1','q2']),2400)
    def test_reserve(self):self.assertEqual(self.check(5,'product_with_reserve',['q0','q1','q2']),F('2.31'))
    def test_omit(self):self.assertRaises(ValueError,self.check,0,'add',['q0'])
    def test_repeat(self):self.assertRaises(ValueError,self.check,0,'add',['q0','q0'])
    def test_constant(self):self.assertRaises(ValueError,self.check,0,'subtract',['q0','100'])
    def test_dimension(self):self.assertRaises(ValueError,self.check,2,'add',['q0','q1','q2'])
    def test_abstain(self):self.assertIsNone(self.check(14,'insufficient_data',[]))
    def test_arity(self):self.assertRaises(ValueError,self.check,2,'subtract',['q0','q1','q2'])
    def test_wrong_sign(self):self.assertNotEqual(self.check(4,'add',['q0','q1']),3750)
    def test_percent_position(self):self.assertRaises(ValueError,self.check,5,'product_with_reserve',['q2','q0','q1'])

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--timeout',type=int,default=60);p.add_argument('--run-local',action='store_true');a=p.parse_args()
    if not 5<=a.timeout<=180:p.error('timeout')
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if not a.run_local:return
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True)
    hashes={Path(m.__file__).name:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (prev,u,calc,prev.old,prev.old.sem) } if False else {Path(m.__file__).name:hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (prev,u,calc,prev.old)}
    hashes[Path(__file__).name]=hashlib.sha256(Path(__file__).read_bytes()).hexdigest();tag=hashlib.sha256(json.dumps(hashes,sort_keys=True).encode()).hexdigest()[:12]
    log=folder/f'rc572g_{tag}.jsonl';rows={}
    if log.exists():
        for line in log.read_text(encoding='utf-8').splitlines():
            r=json.loads(line);rows[(r['model'],r['id'])]=r
    for model in MODELS:
        failures=0
        for i,(prompt,target,answer) in enumerate(prev.CASES):
            if (model,i) in rows and rows[model,i]['status'] not in ('TIMEOUT','TRANSPORT_ERROR'):continue
            qs=prev.entities(prompt);start=time.monotonic();raw=None;v=None;error=None
            try:
                raw=infer(model,prompt,qs,target,a.timeout);v=evaluate(json.loads(raw,object_pairs_hook=u.unique),qs,target)
                status='PASS' if v==(None if answer is None else F(answer)) else 'ABSTAINED' if v is None else 'WRONG'
            except subprocess.TimeoutExpired:status='TIMEOUT'
            except (RuntimeError,OSError) as e:status='TRANSPORT_ERROR';error=str(e)
            except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError) as e:status='INVALID';error=str(e)
            r=dict(model=model,id=i,prompt=prompt,quantities=qs,target=target,expected=answer,response=raw,result=None if v is None else str(v),status=status,error=error,seconds=round(time.monotonic()-start,3));rows[model,i]=r
            with log.open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
            print(model,i,status,r['seconds'],flush=True);failures=failures+1 if status in ('TIMEOUT','TRANSPORT_ERROR') else 0
            if failures>=3:break
    summary={m:{'regression':dict(Counter(r['status'] for (model,i),r in rows.items() if model==m and i<6)),'new':dict(Counter(r['status'] for (model,i),r in rows.items() if model==m and i>=6)),'total':sum(model==m for model,i in rows)} for m in MODELS}
    report=dict(state='BENCHMARK_COMPLETE' if len(rows)==len(MODELS)*len(prev.CASES) and not any(r['status'] in ('TIMEOUT','TRANSPORT_ERROR') for r in rows.values()) else 'BENCHMARK_PARTIAL',models=summary,results=len(rows),hashes=hashes,target_supplied_by_benchmark=True,approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False)
    dest=folder/f'rc572g_{tag}_summary.json';dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',dest);print('LOG:',log)
if __name__=='__main__':
    if sys.argv[1:]==['--worker']:worker()
    else:main()
