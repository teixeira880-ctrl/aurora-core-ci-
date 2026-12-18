"""Aurora RC5.3.3: bounded exact affine equations, laboratory only."""
import argparse, ast, json, re, unittest
from fractions import Fraction as F
from pathlib import Path
from datetime import datetime
from aurora_rc530_math import bounded, TOKEN

def affine(s, unknown, values):
    s=s.strip()
    if not s or len(s)>512: raise ValueError('expression budget')
    pos=count=0
    while pos<len(s):
        m=TOKEN.match(s,pos)
        if not m: raise ValueError('unsupported token')
        pos=m.end();count+=1
        if count>128: raise ValueError('token budget')
    def walk(n,depth=0):
        if depth>24: raise ValueError('depth budget')
        def child(v): return walk(v,depth+1)
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            raw=ast.get_source_segment(s,n)
            if not re.fullmatch(r'[0-9]{1,64}(?:\.[0-9]{1,64})?',raw): raise ValueError('literal')
            return F(0),F(raw)
        if isinstance(n,ast.Name):
            if n.id==unknown: return F(1),F(0)
            if n.id not in values: raise ValueError('unknown parameter')
            return F(0),values[n.id]
        if isinstance(n,ast.UnaryOp) and type(n.op) in (ast.UAdd,ast.USub):
            a,b=child(n.operand); return (-a,-b) if isinstance(n.op,ast.USub) else (a,b)
        if isinstance(n,ast.BinOp):
            a,b=child(n.left); c,d=child(n.right)
            if isinstance(n.op,ast.Add): r=(a+c,b+d)
            elif isinstance(n.op,ast.Sub): r=(a-c,b-d)
            elif isinstance(n.op,ast.Mult):
                if a and c: raise ValueError('nonlinear product')
                r=(a*d+b*c,b*d)
            elif isinstance(n.op,ast.Div):
                if c or not d: raise ValueError('variable or zero denominator')
                r=(a/d,b/d)
            else: raise ValueError('unsupported operator')
            return tuple(bounded(v) for v in r)
        raise ValueError('unsupported syntax')
    return walk(ast.parse(s,mode='eval').body)

def solve(equation,unknown='x',parameters=None):
    parameters={} if parameters is None else parameters
    if not isinstance(equation,str) or len(equation)>1024 or equation.count('=')!=1: raise ValueError('one equation required')
    if not isinstance(unknown,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',unknown): raise ValueError('invalid unknown')
    if not isinstance(parameters,dict) or len(parameters)>32 or unknown in parameters: raise ValueError('invalid parameters')
    values={}
    for k,v in parameters.items():
        if not isinstance(k,str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',k) or not isinstance(v,str) or not re.fullmatch(r'-?[0-9]{1,64}(?:\.[0-9]{1,64})?',v): raise ValueError('invalid parameter')
        values[k]=F(v)
    left,right=equation.split('='); a,b=affine(left,unknown,values); c,d=affine(right,unknown,values)
    A,B=bounded(a-c),bounded(d-b)
    if A==0: state='INFINITE_SOLUTIONS' if B==0 else 'NO_SOLUTION'; value=None; residual=None
    else:
        value=bounded(B/A); residual=bounded((a*value+b)-(c*value+d))
        if residual: raise ArithmeticError('substitution failed')
        state='UNIQUE_SOLUTION'
    return dict(equation=equation,unknown=unknown,parameters=parameters,state=state,coefficient=str(A),rhs=str(B),solution=None if value is None else str(value),residual=None if residual is None else str(residual))

CASES=[('2*x+3=11','x',{},'4'),('x/3=2/7','x',{},'6/7'),('0.1*x=0.3','x',{},'3'),('V=A*e','e',{'V':'43.2','A':'240'},'9/50'),('F=sigma*A','A',{'F':'12000','sigma':'200000'},'3/50'),('3*x+1=x-7','x',{},'-4'),('-(x-3)=1','x',{},'2'),('x=0','x',{},'0')]
BAD=['x*x=4','1/x=2','x/(x-x)=2','x/0=1','x**2=4','f(x)=1','x.attr=1','x+y=2','x==2','x=1e3','x=1_000','x=1//2','x=[1]']
class Tests(unittest.TestCase):
    def test_reference(self):
        for e,u,p,v in CASES:
            r=solve(e,u,p); self.assertEqual(r['solution'],v); self.assertEqual(r['residual'],'0')
    def test_reject(self):
        for e in BAD:
            with self.subTest(e=e),self.assertRaises((ValueError,SyntaxError)): solve(e)
    def test_degenerate(self):
        self.assertEqual(solve('2*x=2*x')['state'],'INFINITE_SOLUTIONS')
        self.assertEqual(solve('2*x=2*x+1')['state'],'NO_SOLUTION')
        self.assertEqual(solve('A*x=0',parameters={'A':'0'})['state'],'INFINITE_SOLUTIONS')
    def test_parameter(self):
        for p in ({'x':'2'},{'A':'NaN'},{'A':True}):
            with self.assertRaises(ValueError): solve('A*x=1',parameters=p)
    def test_budget(self):
        with self.assertRaises(ValueError): solve('x='+'1+'*260+'1')
    def test_generated(self):
        for n in range(1,51):
            self.assertEqual(solve(f'{n}*x+7={n*(-3)+7}')['solution'],'-3')

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    data=dict(version='0.9.0-rc5.3.3-affine-lab',state='EXACT_AFFINE_EQUATION_LAB_PASSED',reference_cases=[solve(e,u,p) for e,u,p,v in CASES],rejection_cases=len(BAD),generated_cases=50,unit_tests=r.testsRun,dimensional_verified=False,engineering_verified=False,training_authorized=False,production_ready=False,network_calls=0)
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
    path=dest/('rc533_symbolic_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('REFERENCE CASES:',len(CASES));print('REJECTION CASES:',len(BAD));print('GENERATED CASES: 50');print('REPORT:',path)
if __name__=='__main__':main()
