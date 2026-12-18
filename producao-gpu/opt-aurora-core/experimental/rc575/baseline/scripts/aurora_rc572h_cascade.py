"""Experimental cascade replay. No production changes or network calls."""
import argparse, json, hashlib, unittest
from pathlib import Path
from collections import Counter
from fractions import Fraction
import aurora_rc572g_adaptive as g
ORDER=[g.MODELS[0],g.MODELS[2],g.MODELS[1],g.MODELS[3]]

def select(prompt, target, responses, order=ORDER):
    qs=g.prev.entities(prompt)
    attempts=[]
    for model in order:
        raw=responses.get(model)
        try:
            if not isinstance(raw,str) or len(raw)>10000: raise ValueError('missing or oversized response')
            value=g.evaluate(json.loads(raw,object_pairs_hook=g.u.unique),qs,target)
        except (ValueError,TypeError,KeyError,ArithmeticError,RecursionError) as e:
            attempts.append({'model':model,'decision':'REJECTED','reason':str(e)})
            continue
        attempts.append({'model':model,'decision':'ABSTAINED' if value is None else 'ACCEPTED'})
        return value, model, attempts
    return None,None,attempts

def score(value,model,answer):
    if model is None:return 'NO_VALID_PLAN'
    expected=None if answer is None else Fraction(answer)
    return 'PASS' if value==expected else 'ABSTAINED' if value is None else 'WRONG'

class Tests(unittest.TestCase):
    def run_case(self,responses):
        p,t,_=g.prev.CASES[0];return select(p,t,responses)
    def test_primary(self):
        v,m,a=self.run_case({ORDER[0]:'{"operation":"subtract","operands":["q0","q1"]}'})
        self.assertEqual((v,m,len(a)),(Fraction('8.5'),ORDER[0],1))
    def test_fallback(self):
        v,m,a=self.run_case({ORDER[0]:'{}',ORDER[1]:'{"operation":"subtract","operands":["q0","q1"]}'})
        self.assertEqual((v,m,len(a)),(Fraction('8.5'),ORDER[1],2))
    def test_no_plan(self):self.assertIsNone(self.run_case({})[1])
    def test_wrong_not_hidden(self):
        v,m,a=self.run_case({ORDER[0]:'{"operation":"add","operands":["q0","q1"]}'})
        self.assertEqual(score(v,m,'8.5'),'WRONG')
    def test_abstain(self):
        v,m,a=self.run_case({ORDER[0]:'{"operation":"insufficient_data","operands":[]}'})
        self.assertEqual(score(v,m,'8.5'),'ABSTAINED')
    def test_duplicate(self):self.assertIsNone(self.run_case({ORDER[0]:'{"operation":"add","operation":"subtract","operands":["q0","q1"]}'})[1])
    def test_missing_plan_is_not_pass(self):self.assertEqual(score(None,None,None),'NO_VALID_PLAN')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--log',required=True);a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    data=Path(a.log).read_bytes();rows={}
    for line in data.decode('utf-8-sig').splitlines():
        if not line.strip():continue
        r=json.loads(line);key=(r['model'],r['id'])
        if key[0] not in ORDER or type(key[1]) is not int or not 0<=key[1]<len(g.prev.CASES):raise ValueError('unexpected case/model')
        prompt,target,answer=g.prev.CASES[key[1]]
        if r['prompt']!=prompt or r['target']!=target or r['expected']!=answer:raise ValueError('case mismatch')
        rows[key]=r
    if len(rows)!=len(ORDER)*len(g.prev.CASES):raise ValueError('incomplete benchmark')
    details=[]
    for i,(prompt,target,answer) in enumerate(g.prev.CASES):
        v,m,attempts=select(prompt,target,{model:rows[model,i]['response'] for model in ORDER})
        status=score(v,m,answer)
        details.append(dict(id=i,status=status,selected_model=m,result=None if v is None else str(v),attempts=attempts,recorded_seconds=sum(rows[x['model'],i]['seconds'] for x in attempts)))
    report=dict(state='CASCADE_REPLAY_COMPLETE',source_sha256=hashlib.sha256(data).hexdigest(),order=ORDER,summary=dict(Counter(r['status'] for r in details)),selected_models=dict(Counter(r['selected_model'] or 'NONE' for r in details)),attempts=sum(len(r['attempts']) for r in details),details=details,live_inference_tested=False,target_supplied_by_benchmark=True,approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False)
    folder=Path(a.root)/'learning'/'evaluations';folder.mkdir(parents=True,exist_ok=True);dest=folder/('rc572h_'+report['source_sha256'][:12]+'.json');dest.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8');print(json.dumps(report,indent=2,ensure_ascii=False));print('REPORT:',dest)
if __name__=='__main__':main()
