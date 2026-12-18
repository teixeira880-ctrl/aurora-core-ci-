"""Offline replay of RC572B logs; no network, production changes or model execution."""
import argparse, json, re, unittest, hashlib
from pathlib import Path
from fractions import Fraction
import aurora_rc572_router as router


def route(raw):
    if not isinstance(raw,str) or len(raw)>4096: raise ValueError('response budget')
    obj=json.loads(raw,object_pairs_hook=router.unique)
    if obj=={'tool':'insufficient_data'}: return None
    if not isinstance(obj,dict) or set(obj)!={'tool','expression'} or obj['tool']!='calculator': raise ValueError('schema')
    expr=obj['expression']
    if not isinstance(expr,str) or len(expr)>160 or not expr.isascii(): raise ValueError('expression budget')
    expr=expr.replace(r'\/','/')
    # Only numeric postfix percentages before an operator, closing parenthesis or end.
    expr=re.sub(r'(?<![\w.])([0-9]+(?:\.[0-9]+)?)\s*%(?=\s*(?:[+*/)-]|$))',r'(\1/100)',expr)
    if '%' in expr or '\\' in expr: raise ValueError('ambiguous syntax')
    return router.calculate(expr.strip())


def decide(row):
    vals=[]; invalid=0
    for k in ('response','second_response','third_response'):
        if k not in row: continue
        try: vals.append(route(row[k]))
        except (ValueError,TypeError,KeyError,ArithmeticError,SyntaxError,RecursionError): invalid+=1
    if not vals: return 'INVALID',None,invalid
    if any(v!=vals[0] for v in vals): return 'DISAGREEMENT',None,invalid
    return 'SINGLE_VALID' if len(vals)==1 else 'AGREEMENT',vals[0],invalid


def replay(rows):
    counts={m:dict(total=0,passed=0,wrong=0,abstained=0,invalid_proposals=0,recovered=0) for m in 'BC'}; details=[]
    for r in rows:
        m=r['mode']
        if m not in counts: continue
        s=counts[m];s['total']+=1
        status,v,invalid=decide(r);s['invalid_proposals']+=invalid
        x=r['expected']; answered=status in ('SINGLE_VALID','AGREEMENT')
        passed=answered and (v is None if x is None else v is not None and abs(v-Fraction(x))<=Fraction(1,10**8)*max(1,abs(Fraction(x))))
        s['passed']+=int(passed);s['wrong']+=int(answered and not passed);s['abstained']+=int(not answered);s['recovered']+=int(passed and not r['passed'])
        if not passed or not r['passed']: details.append(dict(id=r['id'],mode=m,status=status,passed=passed,previous_passed=r['passed'],result=None if v is None else str(v)))
    return counts,details

class Tests(unittest.TestCase):
    def raw(self,x): return json.dumps(dict(tool='calculator',expression=x))
    def test_percent(self): self.assertEqual(route(self.raw('86-(86*17%)+2')),Fraction('73.38'))
    def test_division(self): self.assertEqual(route(self.raw(r'64-64*11\/100+2')),Fraction('58.96'))
    def test_modulo(self): self.assertRaises(ValueError,route,self.raw('5%2'))
    def test_code(self): self.assertRaises(ValueError,route,self.raw('open("x")'))
    def test_duplicate(self): self.assertRaises(ValueError,route,'{"tool":"calculator","tool":"insufficient_data"}')
    def test_bad(self): self.assertEqual(decide({'response':self.raw('2+3'),'second_response':self.raw('bad')})[:2],('SINGLE_VALID',5))
    def test_disagree(self): self.assertEqual(decide({'response':self.raw('2+3'),'second_response':self.raw('6')})[0],'DISAGREEMENT')
    def test_unknown(self): self.assertIsNone(route('{"tool":"insufficient_data"}'))
    def test_agree(self): self.assertEqual(decide({'response':self.raw('2+3'),'second_response':self.raw('5')})[:2],('AGREEMENT',5))
    def test_budget(self): self.assertRaises(ValueError,route,self.raw('2**1000'))

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--log',required=True);a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    raw=Path(a.log).read_bytes();rows=[json.loads(l) for l in raw.decode('utf-8-sig').splitlines() if l.strip()]
    keys={(r['id'],r['mode']) for r in rows}
    if len(rows)!=3000 or len(keys)!=3000 or any(sum(r['mode']==m for r in rows)!=1000 for m in 'ABC'):raise ValueError('incomplete or duplicate benchmark')
    counts,details=replay(rows)
    report=dict(state='OFFLINE_REPLAY_COMPLETE',source_sha256=hashlib.sha256(raw).hexdigest(),summary=counts,details=details,production_ready=False,engineering_verified=False,approved_engines=0,live_inference_tested=False)
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True);path=folder/f'rc572c_replay_{report["source_sha256"][:16]}.json';path.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));print('REPORT:',path)
if __name__=='__main__':main()
