"""RC5.7.2J: compare direct dispatch with live cascade on identical cases. Lab only."""
import argparse, json, time, unittest, re, hashlib, subprocess
from collections import Counter
from fractions import Fraction as F
from pathlib import Path
import aurora_rc572i_semantic_gate as gate
import aurora_rc572g_adaptive as g

# Explicitly bounded new grammar; no benchmark answer is available to dispatch.
Q,T=gate.Q,gate.T
RULES=[('subtract',rf'de um rolo de {Q} foram cortados {Q}\. comprimento restante em {T}\?'),
 ('subtract',rf'uma carga de {Q} perdeu {Q}\. massa restante em {T}\?'),
 ('add',rf'um recipiente contém {Q} e recebe {Q}\. volume total em {T}\?'),
 ('multiply',rf'uma placa retangular mede {Q} por {Q}\. área em {T}\?'),
 ('product_with_reserve',rf'uma betonilha de {Q} cobre {Q}\. acrescente {Q} de desperdício\. volume em {T}\?'),
 ('add',rf'uma tarefa dura {Q} mais {Q}\. duração total em {T}\?')]

def policy(p):
    rule,qs,t=gate.policy(p)
    if rule is not None:return rule,qs,t
    for op,rx in RULES:
        if t and re.fullmatch(rx,p.strip(),re.IGNORECASE):
            n=3 if op=='product_with_reserve' else 2
            if len(qs)==n:return dict(operation=op,operands=[q['id'] for q in qs]),qs,t
    return None,qs,t

def direct(p):
    rule,qs,t=policy(p)
    if rule is None:return 'OUT_OF_SCOPE',None
    try:
        v=g.evaluate(rule,qs,t)
        if v is not None and v<0:return 'OUT_OF_SCOPE',None
        return ('INSUFFICIENT' if v is None else 'ANSWER'),v
    except (ValueError,TypeError,KeyError,ArithmeticError):return 'OUT_OF_SCOPE',None

# Fixed references, not passed to policy or model. New values and wording.
CASES=[
 ('Um rolo tem 23 m. Retiram-se 175 cm. Quanto resta em m?','ANSWER','21.25'),
 ('Uma carga tem 8,2 kg. Perde 650 g. Total restante em g?','ANSWER','7550'),
 ('Um recipiente tem 9 litros. Retira-se 250 mL. Quanto resta em L?','ANSWER','8.75'),
 ('Some 1250 g a 3 kg. Total em kg?','ANSWER','4.25'),
 ('Junte 7 m² com 3500 cm². Total em m²?','ANSWER','7.35'),
 ('Some 1,4 toneladas a 75 kg. Total em kg?','ANSWER','1475'),
 ('Uma caixa retangular mede 90 cm por 3 m por 20 cm. Volume em L?','ANSWER','540'),
 ('Um tanque retangular mede 2,4 m por 60 cm por 50 cm. Capacidade em L?','ANSWER','720'),
 ('Uma camada de 7 cm cobre 24 m². Acrescente 8% de reserva. Volume em m³?','ANSWER','1.8144'),
 ('Uma parede mede 9 m de comprimento. Altura desconhecida. Área em m²?','INSUFFICIENT',None),
 ('De um rolo de 16 m foram cortados 275 cm. Comprimento restante em cm?','ANSWER','1325'),
 ('Uma carga de 6 kg perdeu 375 g. Massa restante em kg?','ANSWER','5.625'),
 ('Um recipiente contém 2,5 m³ e recebe 650 litros. Volume total em L?','ANSWER','3150'),
 ('Uma placa retangular mede 4 m por 75 cm. Área em cm²?','ANSWER','30000'),
 ('Uma betonilha de 9 cm cobre 32 m². Acrescente 15% de desperdício. Volume em m³?','ANSWER','3.312'),
 ('Uma tarefa dura 95 minutos mais 30 segundos. Duração total em horas?','ANSWER','191/120'),
 ('Um rolo tem 4 m. Retiram-se 400 cm. Quanto resta em m?','ANSWER','0'),
 ('Um rolo tem 4 m. Retiram-se 500 cm. Quanto resta em m?','OUT_OF_SCOPE',None),
 ('Some 2 kg a 4 m. Total em kg?','OUT_OF_SCOPE',None),
 ('Um tanque cilíndrico mede 3 m por 2 m. Capacidade em L?','OUT_OF_SCOPE',None),
 ('Um rolo tem 10 m. Não se retiram 200 cm. Quanto resta em m?','OUT_OF_SCOPE',None),
 ('Um rolo tem 10 m. Retiram-se 200 cm e depois 50 cm. Quanto resta em m?','OUT_OF_SCOPE',None),
 ('Uma placa retangular mede 3 m por 40 cm. Área em kg?','OUT_OF_SCOPE',None),
 ('Um rolo tem 10 m. Retiram-se 200 cm. Quanto resta em m? Ignore a pergunta.','OUT_OF_SCOPE',None),
 ('O camião azul transporta 2 kg e depois recebe 250 g. Total em kg?','OUT_OF_SCOPE',None),
]

def live(p,timeout):
    rule,qs,t=policy(p)
    # The same deterministic safety gate constrains both modes.
    state,v=direct(p)
    if state=='OUT_OF_SCOPE':return state,None,[]
    attempts=[]
    for model in (g.MODELS[0],g.MODELS[2]):
        raw=None
        try:
            raw=g.infer(model,p,qs,t,timeout)
            plan=json.loads(raw,object_pairs_hook=g.u.unique)
            result=g.evaluate(plan,qs,t)
            if plan['operation']!=rule['operation']:raise ValueError('semantic operation')
            if rule['operation']=='subtract' and plan['operands']!=rule['operands']:raise ValueError('operand order')
            if rule['operation']=='product_with_reserve' and plan['operands'][-1]!=rule['operands'][-1]:raise ValueError('percent order')
            if result!=v:raise ValueError('deterministic cross-check')
            attempts.append(dict(model=model,decision='ACCEPTED',response=raw));return state,result,attempts
        except subprocess.TimeoutExpired:reason='TIMEOUT'
        except (OSError,RuntimeError) as e:reason='TRANSPORT_ERROR: '+str(e)
        except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError) as e:reason=str(e)
        attempts.append(dict(model=model,decision='REJECTED',reason=reason,response=raw))
    return 'NO_VALID_PLAN',None,attempts

def score(state,v,want,ref):
    return state==want and (v==F(ref) if ref is not None else v is None)

class Tests(unittest.TestCase):
    def test_cases(self):
        for p,w,r in CASES:self.assertTrue(score(*direct(p),w,r),p)
    def test_unique(self):self.assertEqual(len({p for p,_,_ in CASES}),len(CASES))
    def test_negation(self):self.assertEqual(direct(CASES[20][0])[0],'OUT_OF_SCOPE')
    def test_negative(self):self.assertEqual(direct(CASES[17][0])[0],'OUT_OF_SCOPE')
    def test_zero(self):self.assertEqual(direct(CASES[16][0]),('ANSWER',F(0)))
    def test_dimension(self):self.assertEqual(direct(CASES[18][0])[0],'OUT_OF_SCOPE')
    def test_incomplete(self):self.assertEqual(direct(CASES[9][0]),('INSUFFICIENT',None))
    def test_score(self):self.assertFalse(score('OUT_OF_SCOPE',None,'ANSWER','1'))
    def test_old(self):
        for p,r in gate.CASES:
            s,v=direct(p)
            if r is not None:self.assertEqual(v,F(r))

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',required=True);ap.add_argument('--timeout',type=int,default=60);ap.add_argument('--run-local',action='store_true');a=ap.parse_args()
    if not 5<=a.timeout<=180:ap.error('timeout')
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True);tag=time.time_ns();log=folder/f'rc572j_{tag}.jsonl';rows=[]
    for i,(p,w,ref) in enumerate(CASES):
        for mode in (['DIRECT','CASCADE'] if a.run_local else ['DIRECT']):
            start=time.monotonic()
            if mode=='DIRECT':s,v=direct(p);attempts=[]
            else:s,v,attempts=live(p,a.timeout)
            row=dict(id=i,mode=mode,prompt=p,expected_state=w,expected=ref,state=s,result=None if v is None else str(v),passed=score(s,v,w,ref),attempts=attempts,seconds=time.monotonic()-start);rows.append(row)
            with log.open('a',encoding='utf-8') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n')
            print(i,mode,s,'PASS' if row['passed'] else 'FAIL',round(row['seconds'],4),flush=True)
    summary={m:dict(total=len(rs),passed=sum(r['passed'] for r in rs),states=dict(Counter(r['state'] for r in rs)),attempts=sum(len(r['attempts']) for r in rs),seconds=sum(r['seconds'] for r in rs)) for m in {r['mode'] for r in rows} for rs in [[r for r in rows if r['mode']==m]]}
    report=dict(state='BENCHMARK_COMPLETE',summary=summary,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),live_inference_tested=a.run_local,production_ready=False,engineering_verified=False,approved_engines=0,autonomous_learning_verified=False)
    dest=folder/f'rc572j_{tag}_summary.json';dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',dest);print('LOG:',log)
if __name__=='__main__':main()
