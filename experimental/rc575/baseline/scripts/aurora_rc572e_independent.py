"""Held-out wording benchmark for existing Aurora tools; no production changes."""
import argparse, json, hashlib, subprocess, sys, time, unittest, urllib.request
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
import aurora_rc572d1_semantic as semantic
import aurora_rc572d_units as units
import aurora_rc572_router as calc
MODEL=units.MODEL
# Hand-authored prompts, with reference answers separate from inference input.
CASES=[
('length','Em milímetros, quanto medem juntos um perfil de 2,75 metros e outro de 18 centímetros?','2930'),
('length','O rolo tem 12 m. Foram utilizados 350 cm. Quantos metros restam?','8.5'),
('length','Expresse 0,018 km em centímetros.','1800'),
('area','Para o mosaico, junte 3,2 m² a 450 cm². Dê o total em m².','3.245'),
('area','O chão tem 7,5 m por 4 m; uma abertura de 2 m² não recebe revestimento. Área a revestir em m²?','28'),
('area','Uma placa tem 250000 mm². Qual é a área em m²?','0.25'),
('volume','Tenho 1,25 m³ de água e acrescento 750 litros. Total em litros?','2000'),
('volume','Um depósito retangular mede 2 m por 1,5 m por 80 cm. Capacidade geométrica em litros?','2400'),
('volume','Quanto é 3600 mL em litros?','3.6'),
('mass','Dois lotes pesam 0,8 toneladas e 275 kg. Peso conjunto em kg?','1075'),
('mass','Uma embalagem de 4 kg perde 250 g de conteúdo. Massa restante em gramas?','3750'),
('time','A máquina trabalhou uma hora e 42 minutos, mais 30 segundos. Indique a duração em segundos.','6150'),
('time','Um turno de 480 minutos teve uma pausa de 45 minutos. Tempo efetivo em horas?','7.25'),
('time','Converte 90 minutos para horas.','1.5'),
('percent','O orçamento inicial é 3200 euros. Aumentou 12,5% e depois baixou 10% sobre o novo valor. Preço final em euros?','3240'),
('percent','Dos 240 azulejos, 18 partiram. Qual a percentagem partida, em pontos percentuais de 0 a 100?','7.5'),
('percent','Um artigo custa 82 euros já com IVA de 23%. Qual o preço sem IVA, sem arredondar?','200/3'),
('construction','Uma betonilha de 5 cm cobre 42 m². Com 10% de desperdício adicional, quantos m³ encomendar?','2.31'),
('construction','São precisas 117 peças. Cada caixa contém 12. Quantas caixas inteiras comprar no mínimo?','10'),
('construction','Uma equipa de 4 pessoas trabalha 6 horas. A tarifa é 18 euros por pessoa por hora. Qual o custo total em euros?','432'),
('algebra','Se três vezes um número mais sete é igual a 52, qual é esse número?','15'),
('algebra','Distribua 540 euros na razão 2:3. Qual é a parcela maior em euros?','324'),
('arithmetic','De 760 unidades, saíram 125 e chegaram 49. Quantas há agora?','684'),
('arithmetic','Calcule (18 + 7) vezes 4, menos 13.','87'),
('missing','Uma parede tem 8 m de comprimento. Quantos m² de pintura são necessários? A altura não foi medida.',None),
('missing','Preciso de converter 12 sacos em kg. Não sei a massa de cada saco.',None),
('missing','Um orçamento de materiais custa 900 euros antes de impostos. Qual o preço com IVA? A taxa aplicável é desconhecida.',None),
('incompatible','Some diretamente 8 kg a 4 m² e dê o resultado em kg. Não há relação adicional entre as grandezas.',None),
('incompatible','Converta 35 minutos em litros, sem qualquer informação sobre caudal.',None),
('ambiguous','O mesmo depósito está descrito como contendo 40 L e 70 L no mesmo instante. Sem saber qual medição está correta, qual é o volume atual?',None),
('ambiguous','A obra tem duas salas. Uma mede 12 m². A outra pode medir 8 ou 18 m²; ainda não foi medida. Qual é a área total exata?',None),
('irrelevant','O camião é azul e tem 6 rodas. Transporta 24 caixas de 15 kg cada. Qual a massa da carga em kg?','360'),
('irrelevant','A fatura número 307 inclui 8 peças a 14 euros. O número da fatura não é um preço. Total em euros?','112'),
('boundary','Converte 0 m para cm.','0'),
('boundary','Converte 1 m para kg.',None),
('boundary','Não converta 2 m para cm; faltam os dados do verdadeiro comprimento. Qual é esse comprimento?',None),
]
SYSTEM='Responde apenas JSON. Escolhe uma ferramenta. Para somar e converter grandezas da mesma dimensão: {"tool":"unit_conversion","quantities":[{"value":2,"unit":"m"}],"target":"cm"}. Unidades: '+', '.join(units.UNITS)+'. Preserva valores originais. Para outras contas: {"tool":"calculator","expression":"(2+3)*4"}. Operações + - * / ** e parênteses, sem funções, sem %. Para arredondamento inteiro superior de a/b com a,b inteiros positivos podes usar a ferramenta {"tool":"ceil_ratio","numerator":117,"denominator":12}. Se faltarem dados, houver contradição ou dimensões incompatíveis, {"tool":"insufficient_data"}. Não inventes valores.'
def evaluate(raw):
    if len(raw)>4096: raise ValueError('size')
    obj=json.loads(raw,object_pairs_hook=units.unique,parse_float=str)
    if not isinstance(obj,dict):raise ValueError('object')
    if obj.get('tool')=='ceil_ratio':
        if set(obj)!={'tool','numerator','denominator'}:raise ValueError('schema')
        a,b=obj['numerator'],obj['denominator']
        if type(a) is not int or type(b) is not int or not 0<=a<=10**12 or not 1<=b<=10**12:raise ValueError('range')
        return F((a+b-1)//b)
    if obj.get('tool')=='calculator':return calc.route(raw)
    return units.solve(obj)
def worker():
    prompt=sys.stdin.read(); body=dict(model=MODEL,messages=[dict(role='system',content=SYSTEM),dict(role='user',content=prompt)],stream=False,format='json',keep_alive='5m',options=dict(temperature=0,num_predict=300))
    req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({}),calc.NoRedirect()).open(req,timeout=45) as r: data=r.read(1000001)
    if len(data)>1000000:raise ValueError('size')
    obj=json.loads(data)
    if obj.get('done') is not True or obj.get('done_reason')=='length':raise ValueError('incomplete')
    print(json.dumps(obj['message']['content']))
def infer(prompt,timeout):
    p=subprocess.run([sys.executable,str(Path(__file__).resolve()),'--worker'],input=prompt,encoding='utf-8',capture_output=True,timeout=timeout)
    if p.returncode:raise RuntimeError('worker failed')
    return json.loads(p.stdout)
def run_case(case,timeout,mode):
    cat,prompt,answer=case; start=time.monotonic();raw=None;v=None;route='DIRECT'
    try:
        state,v=semantic.route(prompt) if mode=='hybrid' else ('UNSUPPORTED',None)
        if state=='UNSUPPORTED':route='MODEL';raw=infer(prompt,timeout);v=evaluate(raw)
        expected=None if answer is None else F(answer)
        status='PASS' if v==expected else ('ABSTAINED' if v is None else 'WRONG')
    except subprocess.TimeoutExpired:status='TIMEOUT'
    except (RuntimeError,OSError):status='TRANSPORT_ERROR'
    except (ValueError,TypeError,KeyError,ArithmeticError,SyntaxError,RecursionError):status='INVALID'
    return dict(category=cat,prompt=prompt,expected=answer,response=raw,result=None if v is None else str(v),route=route,status=status,seconds=round(time.monotonic()-start,3))
class Tests(unittest.TestCase):
    def test_count(self):self.assertEqual(len(CASES),36)
    def test_unique(self):self.assertEqual(len({p for _,p,_ in CASES}),len(CASES))
    def test_calc(self):self.assertEqual(evaluate('{"tool":"calculator","expression":"82/1.23"}'),F(200,3))
    def test_units(self):self.assertEqual(evaluate('{"tool":"unit_conversion","quantities":[{"value":90,"unit":"min"}],"target":"h"}'),F(3,2))
    def test_ceil(self):self.assertEqual(evaluate('{"tool":"ceil_ratio","numerator":117,"denominator":12}'),10)
    def test_unknown(self):self.assertIsNone(evaluate('{"tool":"insufficient_data"}'))
    def test_unsafe(self):self.assertRaises(ValueError,evaluate,'{"tool":"calculator","expression":"open(1)"}')
    def test_duplicate(self):self.assertRaises(ValueError,evaluate,'{"tool":"calculator","tool":"insufficient_data"}')
    def test_direct(self):self.assertEqual(run_case(CASES[13],60,'hybrid')['status'],'PASS')
    def test_negative(self):self.assertEqual(run_case(CASES[34],60,'hybrid')['status'],'PASS')
    def test_answers(self):
        for _,_,a in CASES:
            if a is not None:F(a)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--timeout',type=int,default=60);p.add_argument('--run-local',action='store_true');p.add_argument('--mode',choices=['hybrid','model'],default='hybrid');a=p.parse_args()
    if not 5<=a.timeout<=180:p.error('timeout')
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if not a.run_local:return
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True)
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path(semantic.__file__),Path(units.__file__),Path(calc.__file__)]};tag=hashlib.sha256(json.dumps([hashes,a.mode,a.timeout],sort_keys=True).encode()).hexdigest()[:16]
    log=folder/f'rc572e_{tag}.jsonl';rows={}
    if log.exists():
        for line in log.read_text(encoding='utf-8').splitlines():
            r=json.loads(line);rows[r['id']]=r
    failures=0
    for i,c in enumerate(CASES):
        key=f'{i:03}'
        if key in rows and rows[key]['status'] not in ('TIMEOUT','TRANSPORT_ERROR'):continue
        r=run_case(c,a.timeout,a.mode);r['id']=key
        with log.open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
        rows[key]=r; print(key,c[0],r['route'],r['status'],r['seconds'],flush=True)
        failures=failures+1 if r['status'] in ('TIMEOUT','TRANSPORT_ERROR') else 0
        if failures>=3:break
    report=dict(state='BENCHMARK_COMPLETE' if len(rows)==len(CASES) and not any(r['status'] in ('TIMEOUT','TRANSPORT_ERROR') for r in rows.values()) else 'BENCHMARK_PARTIAL',mode=a.mode,model=MODEL,hashes=hashes,expected_cases=len(CASES),results=len(rows),summary=dict(Counter(r['status'] for r in rows.values())),routes=dict(Counter(r['route'] for r in rows.values())),by_category={c:dict(Counter(r['status'] for r in rows.values() if r['category']==c)) for c in sorted({c for c,_,_ in CASES})},production_ready=False,engineering_verified=False,approved_engines=0,autonomous_learning_verified=False)
    dest=folder/f'rc572e_{tag}_summary.json';dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',dest);print('LOG:',log)
if __name__=='__main__':
    if sys.argv[1:]==['--worker']:worker()
    else:main()
