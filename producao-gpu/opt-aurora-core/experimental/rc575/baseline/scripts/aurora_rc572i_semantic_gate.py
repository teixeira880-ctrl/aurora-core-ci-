"""RC5.7.2I: narrow semantic policy, independent of benchmark answers. Lab only."""
import argparse, json, re, time, subprocess, unittest, hashlib
from pathlib import Path
from collections import Counter
from fractions import Fraction as F
import aurora_rc572g_adaptive as g
import aurora_rc572h_cascade as h

# Deliberately restricted language: full-match only; no guessing on unknown text.
Q=r'[0-9]+(?:[.,][0-9]+)?\s*(?:'+g.prev.PAT+r')(?![\w²³])'
T=r'(?:'+g.prev.PAT+r')'
RULES=[
 ('subtract', rf'(?:um|uma) .+? tem {Q}\. (?:retiram-se|retira-se|perde) {Q}\. (?:total restante|quanto resta) em {T}\?'),
 ('add', rf'(?:some|junte) {Q} (?:a|com) {Q}\. total em {T}\?'),
 ('multiply', rf'(?:uma caixa|um tanque|um depósito) retangular mede {Q} por {Q} por {Q}\. (?:volume|capacidade) em {T}\?'),
 ('product_with_reserve', rf'uma camada de {Q} cobre {Q}\. acrescente {Q} de reserva\. volume em {T}\?'),
 ('insufficient_data', rf'uma parede mede {Q} de comprimento\. altura desconhecida\. área em {T}\?'),
]
# Avoid free-text subject matching except explicitly supported noun phrases.
RULES[0]=('subtract',RULES[0][1].replace('.+?',r'(?:rolo|bobina|carga|embalagem|depósito|recipiente)'))

def policy(prompt):
    p=prompt.strip(); target=g.prev.target_of(p); qs=g.prev.entities(p)
    if not target:return None,qs,None
    for op,pattern in RULES:
        if re.fullmatch(pattern,p,re.IGNORECASE):
            # Extraction must cover precisely the intended number of quantities.
            n={'subtract':2,'add':2,'multiply':3,'product_with_reserve':3,'insufficient_data':1}[op]
            if len(qs)!=n:return None,qs,target
            ids=[] if op=='insufficient_data' else [q['id'] for q in qs]
            return dict(operation=op,operands=ids),qs,target
    return None,qs,target

def verify(prompt,raw):
    rule,qs,target=policy(prompt)
    if rule is None:raise ValueError('unsupported semantic pattern')
    if not isinstance(raw,str) or len(raw)>10000:raise ValueError('response size')
    plan=json.loads(raw,object_pairs_hook=g.u.unique)
    value=g.evaluate(plan,qs,target)
    if plan['operation']!=rule['operation']:raise ValueError('semantic operation mismatch')
    if rule['operation'] in ('subtract','product_with_reserve') and plan['operands']!=rule['operands']:
        # Reserve product order is commutative except for final percentage.
        if rule['operation']!='product_with_reserve' or plan['operands'][-1]!=rule['operands'][-1]:raise ValueError('semantic operand order')
    return value

CASES=[
 ('Um rolo tem 17 m. Retiram-se 240 cm. Quanto resta em m?','14.6'),
 ('Uma carga tem 3,5 kg. Perde 420 g. Total restante em g?','3080'),
 ('Um recipiente tem 12 litros. Retira-se 750 mL. Quanto resta em L?','11.25'),
 ('Some 850 g a 2 kg. Total em kg?','2.85'),
 ('Junte 3 m² com 2500 cm². Total em m²?','3.25'),
 ('Some 0,7 toneladas a 56 kg. Total em kg?','756'),
 ('Uma caixa retangular mede 75 cm por 2 m por 40 cm. Volume em L?','600'),
 ('Um tanque retangular mede 1,2 m por 80 cm por 50 cm. Capacidade em L?','480'),
 ('Um depósito retangular mede 3 m por 2 m por 25 cm. Volume em m³?','1.5'),
 ('Uma camada de 6 cm cobre 35 m². Acrescente 12% de reserva. Volume em m³?','2.352'),
 ('Uma camada de 4 cm cobre 18 m². Acrescente 5% de reserva. Volume em L?','756'),
 ('Uma parede mede 7 m de comprimento. Altura desconhecida. Área em m²?',None),
 ('Um rolo tem 20 m. Não se sabe quanto foi usado. Quanto resta em m?',None),
 ('Um tanque cilíndrico mede 2 m por 3 m. Capacidade em L?',None),
 ('Um rolo tem 17 m. Retiram-se 240 cm. Quanto resta em cm?','1460'),
]
class Tests(unittest.TestCase):
 def test_oracle(self):
    for p,a in CASES:
        rule,qs,t=policy(p)
        if rule is None:self.assertIsNone(a);continue
        self.assertEqual(verify(p,json.dumps(rule)),None if a is None else F(a),p)
 def test_wrong_sign(self):self.assertRaises(ValueError,verify,CASES[0][0],'{"operation":"add","operands":["q0","q1"]}')
 def test_reverse(self):self.assertRaises(ValueError,verify,CASES[0][0],'{"operation":"subtract","operands":["q1","q0"]}')
 def test_omit(self):self.assertRaises(ValueError,verify,CASES[9][0],'{"operation":"multiply","operands":["q0","q1"]}')
 def test_unknown(self):self.assertIsNone(policy(CASES[12][0])[0])
 def test_negated(self):self.assertIsNone(policy('Um rolo tem 17 m. Não se retiram 240 cm. Quanto resta em m?')[0])
 def test_abstain_wrong(self):self.assertRaises(ValueError,verify,CASES[0][0],'{"operation":"insufficient_data","operands":[]}')
 def test_target(self):self.assertEqual(policy(CASES[-1][0])[2],'cm')

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--timeout',type=int,default=60);p.add_argument('--run-local',action='store_true');a=p.parse_args()
 if not 5<=a.timeout<=180:p.error('timeout')
 if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
 if not a.run_local:return
 folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True);tag=str(time.time_ns());log=folder/f'rc572i_{tag}.jsonl';rows=[]
 for i,(prompt,answer) in enumerate(CASES):
    rule,qs,target=policy(prompt); attempts=[]; value=None; selected=None; start=time.monotonic()
    if rule is not None:
        for model in h.ORDER[:2]:
            raw=None
            try:
                raw=g.infer(model,prompt,qs,target,a.timeout);value=verify(prompt,raw);selected=model;attempts.append(dict(model=model,response=raw,decision='ACCEPTED'));break
            except subprocess.TimeoutExpired:attempts.append(dict(model=model,decision='TIMEOUT'))
            except (OSError,RuntimeError) as e:attempts.append(dict(model=model,decision='TRANSPORT_ERROR',reason=str(e)))
            except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError) as e:attempts.append(dict(model=model,response=raw,decision='REJECTED',reason=str(e)))
    # Unsupported is a scope rejection, not a proof of insufficient data.
    status='OUT_OF_SCOPE' if rule is None else 'NO_VALID_PLAN' if selected is None else h.score(value,selected,answer)
    r=dict(id=i,prompt=prompt,target=target,expected=answer,result=None if value is None else str(value),status=status,selected_model=selected,attempts=attempts,seconds=round(time.monotonic()-start,3));rows.append(r)
    with log.open('a',encoding='utf-8') as f:f.write(json.dumps(r,ensure_ascii=False)+'\n')
    print(i,status,r['seconds'],flush=True)
 report=dict(state='SEMANTIC_GATE_LAB_COMPLETE',summary=dict(Counter(r['status'] for r in rows)),results=len(rows),attempts=sum(len(r['attempts']) for r in rows),target_supplied_by_benchmark=False,production_ready=False,engineering_verified=False,approved_engines=0,autonomous_learning_verified=False,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest());dest=folder/f'rc572i_{tag}_summary.json';dest.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',dest);print('LOG:',log)
if __name__=='__main__':main()
