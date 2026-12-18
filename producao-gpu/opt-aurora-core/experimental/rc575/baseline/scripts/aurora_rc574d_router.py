import argparse, json, hashlib, time, unittest, urllib.request, math
from pathlib import Path
from fractions import Fraction as F
import aurora_rc574c_symbolic as sym
import aurora_rc574a_verify as ver
MODELS=('qwen3:4b-instruct-2507-q4_K_M','qwen2.5:7b')
CASES=[('Primeira derivada em zero, pontos relativos -1, 0, 1.',('weights',[-1,0,1],1)),('Segunda derivada em zero com pontos -2, -1, 0, 1, 2.',('weights',[-2,-1,0,1,2],2)),('Derivada primeira para a frente em zero, pontos 0, 1, 2.',('weights',[0,1,2],1)),('Third derivative at zero using offsets -2,-1,1,2.',('weights',[-2,-1,1,2],3)),('Segunda derivada com espaçamento irregular: offsets 0, 2, 5.',('weights',[0,2,5],2)),('First derivative using offsets -3,0,2.',('weights',[-3,0,2],1)),('Derivada de ordem quatro com offsets -2,-1,0,1,2.',('weights',[-2,-1,0,1,2],4)),('Coeficientes FTCS para calor 1D, difusividade a^2 constante, fronteiras zero.',('ftcs',[],0)),('Calcula o preço de uma casa.',('unsupported',[],0)),('Derive a stencil for the second derivative, but no offsets are given.',('unsupported',[],0)),('Derivada de ordem 3 usando apenas pontos 0 e 1.',('unsupported',[],0)),('Resolve Navier-Stokes em três dimensões.',('unsupported',[],0))]
SCHEMA={'type':'object','properties':{'tool':{'type':'string','enum':['weights','ftcs','unsupported']},'nodes':{'type':'array','items':{'type':'integer'},'maxItems':9},'derivative':{'type':'integer'}},'required':['tool','nodes','derivative'],'additionalProperties':False}
PROMPT='Select a tool for the request. Return JSON only. weights: finite difference derivative at zero using given relative integer offsets, preserve their order, 2 to 9 unique nodes, derivative 1 to len(nodes)-1. ftcs: only explicit 1D constant diffusivity a^2 with zero Dirichlet ends. unsupported: other tasks or missing/invalid parameters. For ftcs or unsupported use nodes=[] and derivative=0. Do not compute coefficients. Request: '
def validate(p):
    if not isinstance(p,dict) or set(p)!=set(SCHEMA['required']): raise ValueError('schema')
    t,x,d=p['tool'],p['nodes'],p['derivative']
    if t not in ('weights','ftcs','unsupported') or type(x) is not list or type(d) is not int or any(type(i) is not int or abs(i)>100 for i in x): raise ValueError('types or bounds')
    if t=='weights':
        if not 2<=len(x)<=9 or len(set(x))!=len(x) or not 1<=d<len(x): raise ValueError('invalid stencil')
    elif x or d: raise ValueError('unexpected arguments')
    return t,x,d

def execute(route):
    t,x,d=route
    if t=='unsupported': return {'state':'ABSTAINED'}
    if t=='ftcs':
        p=sym.derive(); v=ver.verify(p); return {'state':'LAB_PASS' if v['passed'] else 'LAB_FAIL','proposal':p,'verification':v}
    w=sym.weights(x,d)
    # Independently check exact differentiation of shifted polynomial basis.
    checks=[]
    for k in range(len(x)):
        got=sum(c*F(i+2)**k for i,c in zip(x,w))
        want=F(math.factorial(k),math.factorial(k-d))*2**(k-d) if k>=d else F(0)
        checks.append(got==want)
    return {'state':'LAB_PASS' if all(checks) else 'LAB_FAIL','weights':[str(c) for c in w],'polynomial_checks':checks}

def grade(p,expected):
    route=validate(p)
    if route!=expected: return {'status':'WRONG_ROUTE','route':route,'executed':False}
    out=execute(route)
    return {'status':'PASS' if out['state'] in ('LAB_PASS','ABSTAINED') else 'LAB_FAIL','route':route,'executed':route[0]!='unsupported','result':out}

def ask(model,q,timeout):
    payload={'model':model,'prompt':PROMPT+q,'format':SCHEMA,'stream':False,'options':{'temperature':0,'num_predict':128,'num_ctx':2048}}
    req=urllib.request.Request('http://127.0.0.1:11434/api/generate',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=timeout) as r: return ver.strict(r.read().decode())

def check_report(p):
    if p.get('state')!='SYMBOLIC_LAB_COMPLETE' or p.get('verification',{}).get('passed') is not True: raise ValueError('predecessor not passed')
    if p.get('verifier_sha256')!=hashlib.sha256(Path(ver.__file__).read_bytes()).hexdigest(): raise ValueError('verifier hash mismatch')
    if not ver.verify(p['proposal'])['passed']: raise ValueError('predecessor proposal invalid')
class Tests(unittest.TestCase):
    def test_cases(self):
        for _,(t,x,d) in CASES: self.assertEqual(grade(dict(tool=t,nodes=x,derivative=d),(t,x,d))['status'],'PASS')
    def test_duplicate(self): self.assertRaises(ValueError,ver.strict,'{"tool":1,"tool":2}')
    def test_bool(self): self.assertRaises(ValueError,validate,dict(tool='weights',nodes=[0,True],derivative=1))
    def test_order(self): self.assertRaises(ValueError,validate,dict(tool='weights',nodes=[0,1],derivative=2))
    def test_extra(self): self.assertRaises(ValueError,validate,dict(tool='unsupported',nodes=[],derivative=0,code='x'))
    def test_wrong(self): self.assertEqual(grade(dict(tool='unsupported',nodes=[],derivative=0),CASES[0][1])['status'],'WRONG_ROUTE')
    def test_repeat(self): self.assertRaises(ValueError,validate,dict(tool='weights',nodes=[0,0],derivative=1))
    def test_bounds(self): self.assertRaises(ValueError,validate,dict(tool='weights',nodes=[0,101],derivative=1))
    def test_ftcs(self): self.assertEqual(execute(('ftcs',[],0))['state'],'LAB_PASS')
    def test_abstain(self): self.assertEqual(execute(('unsupported',[],0))['state'],'ABSTAINED')
    def test_predecessor(self): self.assertRaises(ValueError,check_report,{})

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',required=True); ap.add_argument('--report',required=True); ap.add_argument('--timeout',type=int,default=60); ap.add_argument('--run-local',action='store_true'); a=ap.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful(): raise SystemExit(1)
    raw=Path(a.report).read_bytes(); check_report(ver.strict(raw.decode('utf-8-sig')))
    rows=[]
    if a.run_local:
        for i,(q,expected) in enumerate(CASES):
            for model in MODELS:
                start=time.monotonic(); row=dict(id=i,model=model,request=q,expected=expected)
                try:
                    r=ask(model,q,a.timeout); row['raw_response']=r.get('response'); row['done_reason']=r.get('done_reason')
                    if r.get('done_reason')!='stop': raise ValueError('incomplete response')
                    row.update(grade(ver.strict(r['response']),expected))
                except Exception as e: row.update(status='ERROR',error=str(e))
                row['seconds']=round(time.monotonic()-start,3); rows.append(row); print(i,model,row['status'],flush=True)
    summary={m:{'passed':sum(r['status']=='PASS' for r in rows if r['model']==m),'total':sum(r['model']==m for r in rows)} for m in MODELS}
    out=dict(state='NEURAL_SYMBOLIC_ROUTER_LAB_COMPLETE',predecessor_sha256=hashlib.sha256(raw).hexdigest(),summary=summary,results=rows,live_inference_tested=bool(rows),benchmark_expected_route_gate=True,production_ready=False,engineering_verified=False,approved_engines=0,claims_verified=0,autonomous_learning_verified=False,generated_code_executed=False)
    dest=Path(a.root)/'learning'/'evaluations'/f'rc574d_{time.time_ns()}.json'; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8'); print('SUMMARY:',summary); print('REPORT:',dest)
if __name__=='__main__': main()
