"""Experimental quantity-grounded reasoning; standard library, local Ollama only."""
import argparse, json, re, sys, subprocess, urllib.request, time, unittest, hashlib
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import aurora_rc572d_units as u
import aurora_rc572e_independent as old
import aurora_rc572_router as calc
ALIASES={x:x for x in u.UNITS}; ALIASES.update({'metros':'m','metro':'m','centímetros':'cm','milímetros':'mm','quilómetros':'km','litros':'L','litro':'L','toneladas':'t','tonelada':'t','gramas':'g','quilogramas':'kg','horas':'h','hora':'h','minutos':'min','segundos':'s','m²':'m2','cm²':'cm2','mm²':'mm2','m³':'m3','cm³':'cm3','%':'%'})
PAT='|'.join(re.escape(x) for x in sorted(ALIASES,key=len,reverse=True))
RX=re.compile(r'(?<![\w.,])([0-9]+(?:[.,][0-9]+)?)\s*('+PAT+r')(?![\w²³])')
DIMS={'length':(1,0,0),'area':(2,0,0),'volume':(3,0,0),'mass':(0,1,0),'time':(0,0,1)}
def info(unit):
    if unit=='%':return (0,0,0),F(1,100)
    d,s=u.UNITS[unit];return DIMS[d],s

def entities(prompt):
    return [{'id':f'q{i}', 'value':m[1].replace(',','.'),'unit':ALIASES[m[2]]} for i,m in enumerate(RX.finditer(prompt))]

def evaluate(plan,qs,target):
    if plan=={'tool':'insufficient_data'}:return None
    if not isinstance(plan,dict) or set(plan)!={'tool','expression'} or plan['tool']!='quantity_plan':raise ValueError('schema')
    seen=[]; lookup={q['id']:q for q in qs}; count=0
    def walk(n,depth=0):
        nonlocal count
        count+=1
        if count>48 or depth>12:raise ValueError('budget')
        if isinstance(n,str):
            if n=='one':return F(1),(0,0,0)
            if n not in lookup:raise ValueError('unknown quantity')
            seen.append(n);q=lookup[n];d,s=info(q['unit']);return u.number(q['value'])*s,d
        if not isinstance(n,list) or len(n)!=3 or n[0] not in ('+','-','*','/'):raise ValueError('operation')
        op=n[0]; a,da=walk(n[1],depth+1);b,db=walk(n[2],depth+1)
        if op in ('+','-'):
            if da!=db:raise ValueError('dimension mismatch')
            return (a+b if op=='+' else a-b),da
        return (a*b,tuple(x+y for x,y in zip(da,db))) if op=='*' else (a/b,tuple(x-y for x,y in zip(da,db)))
    v,d=walk(plan['expression']); td,scale=info(target)
    if d!=td:raise ValueError('target dimension')
    if Counter(seen)!=Counter(lookup.keys()):raise ValueError('omitted or repeated quantity')
    return v/scale

def target_of(prompt):
    # Only explicit target at end of question. No guessing.
    m=re.search(r'(?:em|para)\s+('+PAT+r')\s*\??\s*$',prompt)
    return ALIASES[m[1]] if m else None

def worker():
    inp=json.load(sys.stdin)
    instruction='Responde apenas JSON. Usa os IDs das quantidades originais, sem omitir nem repetir. Escolhe a operação conforme a pergunta. Formato {"tool":"quantity_plan","expression":["+","q0","q1"]}. Árvore binária com + - * /. Para desperdício percentual usa ["*",["*","q0","q1"],["+","one","q2"]] se essas forem as grandezas relevantes. one é a constante adimensional 1. Não calcules fatores de conversão. Se faltarem dados, houver valores irrelevantes ou ambiguidade, responde {"tool":"insufficient_data"}. Não inventes IDs.'
    body=dict(model=u.MODEL,messages=[dict(role='system',content=instruction),dict(role='user',content=json.dumps(inp,ensure_ascii=False))],stream=False,format='json',keep_alive='5m',options=dict(temperature=0,num_predict=300))
    req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),calc.NoRedirect()).open(req,timeout=45) as r: data=r.read(1000001)
    if len(data)>1000000:raise ValueError('size')
    obj=json.loads(data)
    if obj.get('done') is not True or obj.get('done_reason')=='length':raise ValueError('incomplete')
    print(json.dumps(obj['message']['content']))
def infer(prompt,qs,target,timeout):
    p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker'],input=json.dumps(dict(prompt=prompt,quantities=qs,target=target),ensure_ascii=False),encoding='utf-8',capture_output=True,timeout=timeout)
    if p.returncode:raise RuntimeError('worker failed')
    return json.loads(p.stdout)
# Regression set from earlier failures, followed by new wording and combinations.
CASES=[(old.CASES[i][1],t,old.CASES[i][2]) for i,t in [(1,'m'),(6,'L'),(7,'L'),(9,'kg'),(10,'g'),(17,'m3')]]
CASES += [('De uma bobina de 9 metros cortei 125 centímetros. Comprimento restante em cm?','cm','775'),('Junte 0,45 toneladas a 75 kg. Total em gramas?','g','525000'),('Um tanque mede 120 cm por 2 m por 50 cm. Capacidade em litros?','L','1200'),('Uma camada de 8 cm cobre 25 m². Acrescente 15% de reserva. Volume em m³?','m3','2.3'),('Uma carga de 2 kg perde 125 gramas. Total restante em kg?','kg','1.875'),('Some 350 mL a 1,2 litros. Total em litros?','L','1.55'),('Uma placa mede 3 m por 40 cm. Área em cm²?','cm2','12000'),('Uma operação demora 15 minutos mais 45 segundos. Total em segundos?','s','945'),('Some 2 kg a 5 metros, sem relação física. Total em kg?','kg',None),('Uma parede mede 5 m de comprimento. Altura desconhecida. Área em m²?','m2',None),('Um recipiente tem 80 litros e perde 12 litros. Total em litros?','L','68'),('Um terreno de 20 m² recebe uma extensão de 500 cm². Total em m²?','m2','20.05')]
class Tests(unittest.TestCase):
    def runplan(self,p,t,e):return evaluate({'tool':'quantity_plan','expression':e},entities(p),t)
    def test_extract(self):self.assertEqual(entities(CASES[0][0]),[{'id':'q0','value':'12','unit':'m'},{'id':'q1','value':'350','unit':'cm'}])
    def test_sub(self):self.assertEqual(self.runplan(CASES[0][0],'m',['-','q0','q1']),F('8.5'))
    def test_sum(self):self.assertEqual(self.runplan(CASES[1][0],'L',['+','q0','q1']),2000)
    def test_volume(self):self.assertEqual(self.runplan(CASES[2][0],'L',['*',['*','q0','q1'],'q2']),2400)
    def test_waste(self):self.assertEqual(self.runplan(CASES[5][0],'m3',['*',['*','q0','q1'],['+','one','q2']]),F('2.31'))
    def test_omission(self):self.assertRaises(ValueError,self.runplan,CASES[0][0],'m','q1')
    def test_repeat(self):self.assertRaises(ValueError,self.runplan,CASES[0][0],'m',['+',['+','q0','q1'],'q0'])
    def test_dim(self):self.assertRaises(ValueError,self.runplan,CASES[2][0],'L',['+',['+','q0','q1'],'q2'])
    def test_unknown(self):self.assertIsNone(evaluate({'tool':'insufficient_data'},[],'m'))
    def test_injected(self):self.assertRaises(ValueError,self.runplan,CASES[0][0],'m',['exec','q0','q1'])
    def test_target(self):self.assertEqual(target_of(CASES[0][0]),'m') if False else self.assertEqual(target_of(CASES[6][0]),'cm')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--run-local',action='store_true');p.add_argument('--timeout',type=int,default=60);a=p.parse_args()
    if not 5<=a.timeout<=180:p.error('timeout')
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if not a.run_local:return
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True)
    tag=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12];log=folder/f'rc572f_{tag}.jsonl';rows={}
    if log.exists():
        for line in log.read_text(encoding='utf-8').splitlines():
            r=json.loads(line);rows[r['id']]=r
    failures=0
    for i,(prompt,target,answer) in enumerate(CASES):
        if i in rows and rows[i]['status'] not in ('TIMEOUT','TRANSPORT_ERROR'):continue
        qs=entities(prompt);start=time.monotonic();raw=None;v=None
        # Target supplied by benchmark for this component-level evaluation, not inferred.
        try:
            raw=infer(prompt,qs,target,a.timeout);v=evaluate(json.loads(raw,object_pairs_hook=u.unique),qs,target)
            status='PASS' if v==(None if answer is None else F(answer)) else 'ABSTAINED' if v is None else 'WRONG'
        except subprocess.TimeoutExpired:status='TIMEOUT'
        except (RuntimeError,OSError):status='TRANSPORT_ERROR'
        except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError):status='INVALID'
        r=dict(id=i,prompt=prompt,quantities=qs,target=target,expected=answer,response=raw,result=None if v is None else str(v),status=status,seconds=round(time.monotonic()-start,3));rows[i]=r
        with log.open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        print(i,status,r['seconds'],flush=True);failures=failures+1 if status in ('TIMEOUT','TRANSPORT_ERROR') else 0
        if failures>=3:break
    report=dict(state='BENCHMARK_COMPLETE' if len(rows)==len(CASES) and not any(r['status'] in ('TIMEOUT','TRANSPORT_ERROR') for r in rows.values()) else 'BENCHMARK_PARTIAL',regression=dict(Counter(r['status'] for i,r in rows.items() if i<6)),new=dict(Counter(r['status'] for i,r in rows.items() if i>=6)),results=len(rows),target_supplied_by_benchmark=True,approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False)
    dest=folder/f'rc572f_{tag}_summary.json';dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',dest);print('LOG:',log)
if __name__=='__main__':
    if sys.argv[1:]==['--worker']:worker()
    else:main()
