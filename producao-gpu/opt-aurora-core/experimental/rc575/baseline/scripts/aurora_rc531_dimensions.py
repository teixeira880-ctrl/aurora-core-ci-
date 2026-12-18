"""Aurora RC5.3.1: exact SI dimensional algebra; laboratory only."""
import argparse, ast, json, re, unittest
from fractions import Fraction as F
from dataclasses import dataclass
from pathlib import Path
from datetime import datetime
from aurora_rc530_math import bounded, TOKEN

ZERO=(0,)*7 # length, mass, time, current, temperature, amount, luminous intensity
@dataclass(frozen=True)
class Q:
    value:F
    dim:tuple=ZERO
    def __post_init__(self):
        bounded(self.value)
        if len(self.dim)!=7 or any(type(x)!=int or abs(x)>64 for x in self.dim): raise ValueError('dimension budget')
    def add(self,b,sign=1):
        if self.dim!=b.dim: raise ValueError('dimension mismatch')
        return Q(self.value+sign*b.value,self.dim)
    def mul(self,b,sign=1):
        return Q(self.value*b.value if sign==1 else self.value/b.value,tuple(a+sign*c for a,c in zip(self.dim,b.dim)))
    def power(self,b):
        if b.dim!=ZERO or b.value.denominator!=1 or abs(b.value)>16: raise ValueError('invalid exponent')
        n=int(b.value); return Q(self.value**n,tuple(a*n for a in self.dim))

def unit(scale,*dims): return Q(F(scale),tuple(dims)+(0,)*(7-len(dims)))
U={'one':unit(1),'percent':unit('0.01'),'m':unit(1,1),'cm':unit('0.01',1),'mm':unit('0.001',1),'km':unit(1000,1),'m2':unit(1,2),'cm2':unit('0.0001',2),'mm2':unit('0.000001',2),'m3':unit(1,3),'L':unit('0.001',3),'kg':unit(1,0,1),'g':unit('0.001',0,1),'s':unit(1,0,0,1),'min':unit(60,0,0,1),'h':unit(3600,0,0,1),'N':unit(1,1,1,-2),'kN':unit(1000,1,1,-2),'Pa':unit(1,-1,1,-2),'MPa':unit(1000000,-1,1,-2),'J':unit(1,2,1,-2),'W':unit(1,2,1,-3),'A':unit(1,0,0,0,1),'K':unit(1,0,0,0,0,1),'mol':unit(1,0,0,0,0,0,1),'cd':unit(1,0,0,0,0,0,0,1)}
def evaluate(expr,variables=None):
    variables={} if variables is None else variables
    if not isinstance(expr,str) or len(expr)>512 or len(variables)>32: raise ValueError('input budget')
    env=dict(U)
    for k,v in variables.items():
        if k in env or not re.fullmatch('[A-Za-z][A-Za-z0-9_]*',k) or not isinstance(v,Q): raise ValueError('invalid variable')
        env[k]=v
    expr=expr.strip(); pos=0; count=0
    while pos<len(expr):
        m=TOKEN.match(expr,pos)
        if not m: raise ValueError('unsupported token')
        pos=m.end();count+=1
        if count>128: raise ValueError('token budget')
    def walk(n,depth=0):
        if depth>24: raise ValueError('depth budget')
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            raw=ast.get_source_segment(expr,n)
            if not re.fullmatch(r'[0-9]{1,64}(?:\.[0-9]{1,64})?',raw): raise ValueError('literal')
            return Q(F(raw))
        if isinstance(n,ast.Name) and n.id in env: return env[n.id]
        if isinstance(n,ast.UnaryOp) and type(n.op) in (ast.UAdd,ast.USub):
            a=walk(n.operand,depth+1); return Q(-a.value if isinstance(n.op,ast.USub) else a.value,a.dim)
        if isinstance(n,ast.BinOp):
            a,b=walk(n.left,depth+1),walk(n.right,depth+1)
            if isinstance(n.op,ast.Add): return a.add(b)
            if isinstance(n.op,ast.Sub): return a.add(b,-1)
            if isinstance(n.op,ast.Mult): return a.mul(b)
            if isinstance(n.op,ast.Div): return a.mul(b,-1)
            if isinstance(n.op,ast.Pow): return a.power(b)
        raise ValueError('unsupported expression')
    return walk(ast.parse(expr,mode='eval').body)
def convert(expr,target):
    a,b=evaluate(expr),evaluate(target)
    if a.dim!=b.dim or b.value<=0: raise ValueError('invalid target')
    return bounded(a.value/b.value)
CASES=[('1*m+50*cm','m','3/2'),('240*m2*180*mm*(1+7*percent)','m3','5778/125'),('4*m*120*mm*2.8*m-0.9*m*120*mm*2.1*m','m3','2793/2500'),('12*kN/(300*mm*200*mm)','MPa','1/5'),('72*km/h','m/s','20'),('2*L','m3','1/500'),('1*N*m','J','1'),('100*J/(2*s)','W','50'),('2500*kg/m3*2*m3','kg','5000'),('1*m2','mm2','1000000'),('1*MPa','N/mm2','1'),('1*kg*m/s**2','N','1')]
BAD=['1*m+1*kg','m2-m','m**kg','m**(1/2)','m**17','1/0','m+1','Celsius','f(m)','m.attr','1e3*m','m**-17','(m**16)**16','True']
class Tests(unittest.TestCase):
    def test_reference(self):
        for e,t,r in CASES: self.assertEqual(str(convert(e,t)),r,e)
    def test_reject(self):
        for e in BAD:
            with self.subTest(e=e),self.assertRaises((ValueError,ZeroDivisionError,SyntaxError)): evaluate(e)
    def test_target(self):
        for t in ['kg','0*m','-m']:
            with self.assertRaises(ValueError): convert('m',t)
    def test_variable(self): self.assertEqual(evaluate('area*thickness',{'area':evaluate('240*m2'),'thickness':evaluate('180*mm')}),evaluate('43.2*m3'))
    def test_shadow(self):
        with self.assertRaises(ValueError): evaluate('m',{'m':Q(F(2))})
    def test_identity(self):
        for n in range(1,51): self.assertEqual(convert(f'{n}*cm','mm'),10*n)
    def test_dimensionless(self): self.assertEqual(evaluate('m/m'),Q(F(1)))
    def test_budget(self):
        with self.assertRaises(ValueError): evaluate('1+'*300+'1')
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    data={'version':'0.9.0-rc5.3.1-dimensions-lab','state':'EXACT_DIMENSIONAL_ALGEBRA_LAB_PASSED','reference_cases':[{'expression':e,'target':t,'expected':v,'actual':str(convert(e,t))} for e,t,v in CASES],'rejection_cases':len(BAD),'identity_cases':50,'unit_tests':r.testsRun,'engineering_verified':False,'production_ready':False,'training_authorized':False,'scientific_claims_verified':0,'network_calls':0}
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
    path=dest/('rc531_dimensions_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f: json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('REFERENCE CASES:',len(CASES));print('REJECTION CASES:',len(BAD));print('IDENTITY CASES: 50');print('REPORT:',path)
if __name__=='__main__':main()
