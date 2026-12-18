"""Experimental typed unit engine and fresh local inference benchmark. Standard library only."""
import argparse, json, random, re, subprocess, sys, time, unittest, hashlib, urllib.request
from fractions import Fraction as F
from pathlib import Path
from datetime import datetime
# Dimension and exact scale relative to SI.
UNITS = {u:(d,F(s)) for d, group in {'length':{'mm':'0.001','cm':'0.01','m':'1','km':'1000'},'area':{'mm2':'0.000001','cm2':'0.0001','m2':'1','ha':'10000'},'volume':{'cm3':'0.000001','m3':'1','L':'0.001','mL':'0.000001'},'mass':{'g':'0.001','kg':'1','t':'1000'},'time':{'s':'1','min':'60','h':'3600'}}.items() for u,s in group.items()}
MODEL='qwen3:4b-instruct-2507-q4_K_M'
def unique(pairs):
    out={}
    for k,v in pairs:
        if k in out: raise ValueError('duplicate key')
        out[k]=v
    return out

def number(v):
    if isinstance(v,bool) or not isinstance(v,(str,int,float)): raise ValueError('number')
    s=str(v)
    if len(s)>40 or not re.fullmatch(r'-?\d+(?:\.\d+)?',s): raise ValueError('decimal required')
    x=F(s)
    if abs(x)>10**12: raise ValueError('range')
    return x

def solve(obj):
    if obj=={'tool':'insufficient_data'}: return None
    if not isinstance(obj,dict) or set(obj)!={'tool','quantities','target'} or obj['tool']!='unit_conversion': raise ValueError('schema')
    q=obj['quantities']; target=obj['target']
    if not isinstance(target,str) or target not in UNITS or not isinstance(q,list) or not 1<=len(q)<=12: raise ValueError('target or count')
    dim,scale=UNITS[target]; total=F(0)
    for item in q:
        if not isinstance(item,dict) or set(item)!={'value','unit'}: raise ValueError('quantity schema')
        u=item['unit']
        if not isinstance(u,str) or u not in UNITS or UNITS[u][0]!=dim: raise ValueError('dimension mismatch')
        total+=number(item['value'])*UNITS[u][1]
    return total/scale

def parse(raw):
    if not isinstance(raw,str) or len(raw)>4096: raise ValueError('response budget')
    return solve(json.loads(raw,object_pairs_hook=unique,parse_float=str,parse_constant=lambda x: (_ for _ in ()).throw(ValueError('nonfinite'))))

def cases(n,seed):
    r=random.Random(seed); out=[]
    for i in range(n):
        a,b=r.randint(2,89),r.randint(1,99)
        variants=[('length',f'Um cabo mede {a} m e mais {b} cm. Comprimento total em mm?',F(a*1000+b*10)),('area',f'Uma obra tem {a} m² e uma extensão de {b} cm². Área total em cm²?',F(a*10000+b)),('volume',f'Misturam-se {a} litros e {b} mL. Volume total em m³?',F(a*1000+b,1000000)),('mass',f'Entrega de {a} toneladas e {b} kg. Massa total em gramas?',F(a*1000000+b*1000)),('time',f'Uma tarefa dura {a} minutos e {b} segundos. Duração total em horas?',F(a*60+b,3600)),('decimal',f'Uma peça mede {a},5 cm. Acrescenta-se {b} mm. Total em metros?',F(a*10+5+b,1000)),('incompatible',f'Soma {a} kg e {b} m. Expressa o total em kg.',None),('missing',f'Converte {a} caixas em litros. A capacidade de cada caixa não foi indicada.',None)]
        for cat,prompt,answer in variants: out.append((f'{cat}-{i:03}',prompt,answer))
    return out

SYSTEM='Responde apenas JSON. Interpreta o pedido sem calcular nem converter valores. Usa {"tool":"unit_conversion","quantities":[{"value":2,"unit":"m"}],"target":"cm"}. Unidades permitidas: '+', '.join(UNITS)+'. Preserva os valores e unidades originais. Se faltarem dados ou dimensoes forem incompatíveis, usa {"tool":"insufficient_data"}. Não incluas fatores de conversão.'
def worker():
    prompt=sys.stdin.read(); payload=json.dumps({'model':MODEL,'messages':[{'role':'system','content':SYSTEM},{'role':'user','content':prompt}],'stream':False,'format':'json','options':{'temperature':0,'num_predict':300},'keep_alive':'5m'}).encode()
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(urllib.request.Request('http://127.0.0.1:11434/api/chat',data=payload,headers={'Content-Type':'application/json'}),timeout=45) as res:
        data=json.loads(res.read(1000000))
    print(json.dumps(data['message']['content']))
def infer(prompt,timeout):
    p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker'],input=prompt,text=True,encoding='utf-8',capture_output=True,timeout=timeout)
    if p.returncode: raise RuntimeError('local inference failed')
    return json.loads(p.stdout)

class Tests(unittest.TestCase):
    def request(self,q,t): return solve({'tool':'unit_conversion','quantities':[{'value':v,'unit':u} for v,u in q],'target':t})
    def test_length(self): self.assertEqual(self.request([(38,'m'),(6,'cm')],'mm'),38060)
    def test_area(self): self.assertEqual(self.request([(1,'m2')],'cm2'),10000)
    def test_volume(self): self.assertEqual(self.request([(1,'L')],'m3'),F(1,1000))
    def test_mass(self): self.assertEqual(self.request([(1,'t')],'g'),1000000)
    def test_time(self): self.assertEqual(self.request([(1,'s')],'h'),F(1,3600))
    def test_decimal(self): self.assertEqual(self.request([('2.5','cm')],'mm'),25)
    def test_dimension(self): self.assertRaises(ValueError,self.request,[(1,'kg')],'m')
    def test_unknown(self): self.assertIsNone(solve({'tool':'insufficient_data'}))
    def test_bool(self): self.assertRaises(ValueError,self.request,[(True,'m')],'mm')
    def test_duplicate(self): self.assertRaises(ValueError,parse,'{"tool":"insufficient_data","tool":"insufficient_data"}')
    def test_invalid(self): self.assertRaises(ValueError,self.request,[('NaN','m')],'mm')
    def test_unknown_unit(self): self.assertRaises(ValueError,self.request,[(1,'box')],'L')
    def test_cases(self): self.assertEqual(len(cases(10,57204)),80)
    def test_extra(self): self.assertRaises(ValueError,solve,{'tool':'insufficient_data','answer':3})

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--per-category',type=int,default=5);p.add_argument('--seed',type=int,default=57204);p.add_argument('--timeout',type=int,default=60);p.add_argument('--run-local',action='store_true');a=p.parse_args()
    if not 1<=a.per_category<=100 or not 5<=a.timeout<=180: p.error('invalid bounds')
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if not a.run_local: return
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True)
    digest=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(); tag=f'rc572d_{a.seed}_{a.per_category}_{a.timeout}_{digest[:12]}'
    log=folder/(tag+'.jsonl'); rows={}
    if log.exists():
        for line in log.read_text(encoding='utf-8').splitlines():
            row=json.loads(line);rows[row['id']]=row
    suite=cases(a.per_category,a.seed)
    failures=0
    for id,prompt,expected in suite:
        if id in rows: continue
        start=time.monotonic();raw=None;v=None
        try:
            raw=infer(prompt,a.timeout);v=parse(raw);status='PASS' if v==expected else ('ABSTAINED' if v is None else 'WRONG');failures=0
        except subprocess.TimeoutExpired: status='TIMEOUT';failures+=1
        except (RuntimeError,OSError): status='TRANSPORT_ERROR';failures+=1
        except (ValueError,TypeError,KeyError): status='INVALID';failures=0
        row=dict(id=id,prompt=prompt,expected=None if expected is None else str(expected),response=raw,result=None if v is None else str(v),status=status,seconds=round(time.monotonic()-start,3))
        with log.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
        rows[id]=row;print(id,status,row['seconds'],flush=True)
        if failures>=3:break
    from collections import Counter
    report=dict(state='BENCHMARK_COMPLETE' if len(rows)==len(suite) else 'BENCHMARK_PARTIAL',model=MODEL,seed=a.seed,script_sha256=digest,expected_cases=len(suite),results=len(rows),summary=dict(Counter(r['status'] for r in rows.values())),by_category={c:dict(Counter(r['status'] for k,r in rows.items() if k.startswith(c+'-'))) for c in sorted({i.split('-')[0] for i,_,_ in suite})},production_ready=False,engineering_verified=False,approved_engines=0,autonomous_learning_verified=False)
    path=folder/(tag+'_summary.json');path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',path);print('LOG:',log)
if __name__=='__main__':
    if sys.argv[1:]==['--worker']:worker()
    else:main()
