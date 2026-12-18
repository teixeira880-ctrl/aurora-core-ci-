import argparse, json, math, hashlib, time, unittest
from fractions import Fraction as F
from pathlib import Path
import aurora_rc574a_verify as verifier

def weights(nodes, derivative):
    if not 2 <= len(nodes) <= 9 or len(set(nodes)) != len(nodes) or not 0 <= derivative < len(nodes):
        raise ValueError('unsupported stencil')
    n=len(nodes)
    a=[[F(x)**k for x in nodes]+[F(math.factorial(k) if k==derivative else 0)] for k in range(n)]
    for i in range(n):
        j=next(j for j in range(i,n) if a[j][i]); a[i],a[j]=a[j],a[i]
        v=a[i][i]; a[i]=[x/v for x in a[i]]
        for j in range(n):
            if j!=i:
                v=a[j][i]; a[j]=[x-v*y for x,y in zip(a[j],a[i])]
    return [row[-1] for row in a]

def moment_checks(nodes,d,w):
    return [sum(c*F(x)**k for x,c in zip(nodes,w)) == (math.factorial(k) if k==d else 0) for k in range(len(nodes))]

def derive():
    left,center,right=weights([-1,0,1],2)
    # Symmetric three-point stencil: G=1+r*(center+2*right*cos(theta)).
    if left!=right or center+2*right!=0 or right<=0: raise ValueError('unsupported stability analysis')
    minimum=center-2*right
    limit=-F(2)/minimum
    return dict(left_r=float(left),center_constant=1,center_r=float(center),right_r=float(right),r_max=float(limit),diffusivity_power=2,boundary_value=0)

def stagnation(report):
    rows=[]
    for item in report['results']:
        attempts=item['attempts']; valid=[a['proposal'] for a in attempts if isinstance(a.get('proposal'),dict)]
        seed=attempts[0].get('input_proposal') if attempts else None
        rows.append(dict(model=item['model'],attempts=len(attempts),unique_proposals=len({json.dumps(p,sort_keys=True) for p in valid}),unchanged=bool(valid) and all(p==seed for p in valid) and len(valid)==len(attempts)))
    return rows

def extra_cases():
    cases=[([-1,0,1],1,[F(-1,2),0,F(1,2)]),([0,1,2],1,[F(-3,2),2,F(-1,2)]),([-2,-1,0,1,2],2,[F(-1,12),F(4,3),F(-5,2),F(4,3),F(-1,12)]),([0,1,3],2,[F(2,3),-1,F(1,3)]),([-2,0,3],1,[F(-3,10),F(1,6),F(2,15)])]
    rows=[]
    for x,d,expected in cases:
        w=weights(x,d); rows.append(dict(nodes=x,derivative=d,weights=[str(v) for v in w],passed=w==expected and all(moment_checks(x,d,w))))
    return rows

class Tests(unittest.TestCase):
    def test_center(self): self.assertEqual(weights([-1,0,1],2),[1,-2,1])
    def test_general(self): self.assertTrue(all(x['passed'] for x in extra_cases()))
    def test_duplicate(self): self.assertRaises(ValueError,weights,[0,0,1],1)
    def test_order(self): self.assertRaises(ValueError,weights,[0,1],2)
    def test_limit(self): self.assertRaises(ValueError,weights,list(range(10)),1)
    def test_stability(self): self.assertEqual(derive()['r_max'],.5)
    def test_verifier(self): self.assertTrue(verifier.verify(derive())['passed'])
    def test_stagnation(self): self.assertTrue(stagnation({'results':[{'model':'x','attempts':[{'input_proposal':{'a':1},'proposal':{'a':1}}]}]})[0]['unchanged'])
    def test_progress(self): self.assertFalse(stagnation({'results':[{'model':'x','attempts':[{'input_proposal':{'a':1},'proposal':{'a':2}}]}]})[0]['unchanged'])

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',required=True); p.add_argument('--report',required=True); args=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful(): raise SystemExit(1)
    raw=Path(args.report).read_bytes(); report=verifier.strict(raw.decode('utf-8-sig'))
    if report.get('state')!='CORRECTION_LAB_COMPLETE': raise ValueError('unexpected predecessor')
    vh=hashlib.sha256(Path(verifier.__file__).read_bytes()).hexdigest()
    if report.get('verifier_sha256')!=vh: raise ValueError('verifier hash mismatch')
    st=stagnation(report); proposal=derive(); checked=verifier.verify(proposal); extra=extra_cases()
    for row in st: print(row['model'],'STAGNATED' if row['unchanged'] else 'CHANGED',row['attempts'])
    print('SYMBOLIC PROPOSAL:',json.dumps(proposal)); print('FTCS:', 'LAB_PASS' if checked['passed'] else 'LAB_FAIL'); print('ADDITIONAL STENCILS:',sum(x['passed'] for x in extra),'/',len(extra))
    out=dict(state='SYMBOLIC_LAB_COMPLETE',predecessor_sha256=hashlib.sha256(raw).hexdigest(),verifier_sha256=vh,stagnation=st,proposal=proposal,verification=checked,additional_stencils=extra,live_inference_tested=False,human_authored_problem_spec=True,claims_verified=0,approved_engines=0,production_ready=False,engineering_verified=False,autonomous_learning_verified=False,generated_code_executed=False)
    dest=Path(args.root)/'learning'/'evaluations'/f'rc574c_{time.time_ns()}.json'; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(json.dumps(out,indent=2),encoding='utf-8'); print('REPORT:',dest)
if __name__=='__main__': main()
