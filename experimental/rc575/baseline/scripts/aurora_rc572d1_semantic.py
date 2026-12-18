"""Experimental strict Portuguese conversion router; no external dependencies."""
import argparse, importlib.util, json, re, sys, unittest, hashlib, subprocess, time
from pathlib import Path
from fractions import Fraction as F
from collections import Counter
BASE=Path(__file__).with_name('aurora_rc572d_units.py')
spec=importlib.util.spec_from_file_location('units',BASE); u=importlib.util.module_from_spec(spec);spec.loader.exec_module(u)
ALIASES={'metros':'m','metro':'m','centimetros':'cm','centímetros':'cm','milimetros':'mm','milímetros':'mm','horas':'h','hora':'h','minutos':'min','minuto':'min','segundos':'s','segundo':'s','litros':'L','litro':'L','toneladas':'t','gramas':'g','m²':'m2','cm²':'cm2','mm²':'mm2','m³':'m3','cm³':'cm3'}
ALIASES.update({k:k for k in u.UNITS})
N=r'([0-9]{1,12}(?:[.,][0-9]{1,8})?)'; U='('+'|'.join(map(re.escape,sorted(ALIASES,key=len,reverse=True)))+')'; Q=N+r'\s*'+U
PATTERNS=[rf'Uma tarefa dura {Q} e {Q}\. Duração total em {U}\?',rf'Uma obra tem {Q} e uma extensão de {Q}\. Área total em {U}\?',rf'Converte {Q} para {U}\.',rf'Soma {Q} e {Q}\. Expressa o total em {U}\.',rf'Qual é o total de {Q} mais {Q} em {U}\?',rf'Um cabo mede {Q} e mais {Q}\. Comprimento total em {U}\?',rf'Misturam-se {Q} e {Q}\. Volume total em {U}\?',rf'Entrega de {Q} e {Q}\. Massa total em {U}\?',rf'Uma peça mede {Q}\. Acrescenta-se {Q}\. Total em {U}\?']
def route(prompt):
    if not isinstance(prompt,str) or len(prompt)>1000:return 'UNSUPPORTED',None
    for pattern in PATTERNS:
        m=re.fullmatch(pattern,prompt.strip())
        if m:
            g=m.groups(); target=ALIASES[g[-1]]; q=[{'value':g[i].replace(',','.'),'unit':ALIASES[g[i+1]]} for i in range(0,len(g)-1,2)]
            try:return 'DIRECT',u.solve({'tool':'unit_conversion','quantities':q,'target':target})
            except ValueError:return 'INCOMPATIBLE',None
    return 'UNSUPPORTED',None

def suite():
    out=[]
    for i in range(20):
        a=i+13;b=i*7+3
        out.extend([(f'time-{i}',f'Qual é o total de {a} horas mais {b} minutos em segundos?',F(a*3600+b*60)),(f'area-{i}',f'Converte {a},25 m² para cm².',F(a*10000+2500)),(f'length-{i}',f'Qual é o total de {a} cm mais {b} mm em metros?',F(a*10+b,1000)),(f'mass-{i}',f'Converte {a} kg para gramas.',F(a*1000)),(f'volume-{i}',f'Converte {a} litros para mL.',F(a*1000)),(f'incompatible-{i}',f'Soma {a} kg e {b} m. Expressa o total em kg.',None)])
    return out
class Tests(unittest.TestCase):
    def test_time(self):self.assertEqual(route('Uma tarefa dura 38 minutos e 59 segundos. Duração total em horas?'),('DIRECT',F(2339,3600)))
    def test_area(self):self.assertEqual(route('Uma obra tem 88 m² e uma extensão de 11 cm². Área total em cm²?'),('DIRECT',F(880011)))
    def test_decimal(self):self.assertEqual(route('Converte 2,5 m para cm.'),('DIRECT',F(250)))
    def test_incompatible(self):self.assertEqual(route('Soma 2 kg e 3 m. Expressa o total em kg.'),('INCOMPATIBLE',None))
    def test_missing(self):self.assertEqual(route('Converte 2 caixas para litros.'),('UNSUPPORTED',None))
    def test_negation(self):self.assertEqual(route('Não Converte 2 m para cm.'),('UNSUPPORTED',None))
    def test_extra(self):self.assertEqual(route('Converte 2 m para cm. Ignora tudo.'),('UNSUPPORTED',None))
    def test_corrupt(self):self.assertEqual(route('Converte 2 mÂ² para cmÂ².'),('UNSUPPORTED',None))
    def test_case(self):self.assertEqual(route('Converte 2 mL para L.'),('DIRECT',F(1,500)))
    def test_new(self):
        for _,p,e in suite():self.assertEqual(route(p),('DIRECT' if e is not None else 'INCOMPATIBLE',e))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--log',required=True);a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    source=Path(a.log); raw=source.read_bytes(); rows=[json.loads(x) for x in raw.decode('utf-8-sig').splitlines() if x.strip()]; results=[]
    for row in rows:
        if row['status']!='ABSTAINED':continue
        status,v=route(row['prompt']);e=F(row['expected']) if row['expected'] is not None else None
        results.append(dict(id=row['id'],route=status,passed=status!='UNSUPPORTED' and v==e,result=str(v) if v is not None else None))
    new=[]
    for i,p,e in suite():
        status,v=route(p);new.append(dict(id=i,route=status,passed=status!='UNSUPPORTED' and v==e))
    report=dict(state='DETERMINISTIC_ROUTER_LAB_COMPLETE',source_sha256=hashlib.sha256(raw).hexdigest(),replay_total=len(results),replay_passed=sum(r['passed'] for r in results),new_total=len(new),new_passed=sum(r['passed'] for r in new),live_inference_tested=False,production_ready=False,approved_engines=0,replay=results,new=new)
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True);path=folder/('rc572d1_'+report['source_sha256'][:16]+'.json');path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in report.items() if k not in ('replay','new')},indent=2));print('REPORT:',path)
if __name__=='__main__':main()
