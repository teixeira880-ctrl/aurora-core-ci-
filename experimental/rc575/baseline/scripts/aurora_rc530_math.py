"""Aurora RC5.3.0: bounded exact rational arithmetic, laboratory only."""
import argparse, ast, json, re, unittest
from fractions import Fraction
from pathlib import Path
from datetime import datetime

TOKEN = re.compile(r'\s*(?:[0-9]+(?:\.[0-9]+)?|[A-Za-z][A-Za-z0-9_]*|\*\*|[()+*/-])')

def bounded(x):
    if max(x.numerator.bit_length(), x.denominator.bit_length()) > 4096:
        raise ValueError('numeric budget exceeded')
    return x

def calculate(expression, variables=None):
    variables = {} if variables is None else variables
    if not isinstance(expression,str) or len(expression)>512 or len(variables)>32:
        raise ValueError('input budget exceeded')
    expression=expression.strip(); pos=0; tokens=[]
    while pos<len(expression):
        m=TOKEN.match(expression,pos)
        if not m: raise ValueError('unsupported token')
        tokens.append(m.group().strip()); pos=m.end()
    if len(tokens)>128: raise ValueError('token budget exceeded')
    tree=ast.parse(expression,mode='eval')
    def walk(n,depth=0):
        if depth>24: raise ValueError('depth budget exceeded')
        if isinstance(n,ast.Constant) and type(n.value) in (int,float):
            raw=ast.get_source_segment(expression,n)
            if not re.fullmatch(r'[0-9]{1,64}(?:\.[0-9]{1,64})?',raw): raise ValueError('invalid literal')
            return bounded(Fraction(raw))
        if isinstance(n,ast.Name):
            v=variables.get(n.id)
            if not isinstance(v,str) or not re.fullmatch(r'-?[0-9]{1,64}(?:\.[0-9]{1,64})?',v): raise ValueError('missing or invalid variable')
            return bounded(Fraction(v))
        if isinstance(n,ast.UnaryOp) and type(n.op) in (ast.UAdd,ast.USub):
            a=walk(n.operand,depth+1); return -a if isinstance(n.op,ast.USub) else a
        if isinstance(n,ast.BinOp):
            a,b=walk(n.left,depth+1),walk(n.right,depth+1)
            if isinstance(n.op,ast.Add): r=a+b
            elif isinstance(n.op,ast.Sub): r=a-b
            elif isinstance(n.op,ast.Mult): r=a*b
            elif isinstance(n.op,ast.Div): r=a/b
            elif isinstance(n.op,ast.Pow):
                if b.denominator!=1 or abs(b)>32: raise ValueError('exponent budget exceeded')
                r=a**int(b)
            else: raise ValueError('unsupported operator')
            return bounded(r)
        raise ValueError('unsupported syntax')
    return walk(tree.body)

CASES=[('0.1+0.2',{},'3/10'),('1/3+1/6',{},'1/2'),('2+3*4',{},'14'),('(2+3)*4',{},'20'),('2**-3',{},'1/8'),('-2**2',{},'-4'),('area*thickness*(1+waste)',{'area':'240','thickness':'0.18','waste':'0.07'},'5778/125'),('4*0.12*2.8-0.9*0.12*2.1',{},'2793/2500')]
BAD=['1/0','x+1','2**33','2**(1/2)','f(1)','x.attr','1e3','1//2','[1]','True','2**(2**32)','0**-1','1_000']
class Tests(unittest.TestCase):
    def test_reference(self):
        for e,v,r in CASES:
            with self.subTest(e=e): self.assertEqual(str(calculate(e,v)),r)
    def test_reject(self):
        for e in BAD:
            with self.subTest(e=e):
                with self.assertRaises((ValueError,ZeroDivisionError,SyntaxError)): calculate(e)
    def test_budget(self):
        with self.assertRaises(ValueError): calculate('1+'*300+'1')
        with self.assertRaises(ValueError): calculate('('+('9'*64)+')**32**2')
    def test_variable(self):
        with self.assertRaises(ValueError): calculate('x',{'x':'NaN'})
    def test_precision(self): self.assertEqual(calculate('0.123456789012345678901'),Fraction('0.123456789012345678901'))
    def test_identity(self):
        for n in range(1,51): self.assertEqual(calculate('x/7*7',{'x':str(n)}),n)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,required=True); a=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful(): raise SystemExit(1)
    cases=[{'expression':e,'variables':v,'expected':r,'actual':str(calculate(e,v))} for e,v,r in CASES]
    report={'version':'0.9.0-rc5.3.0-math-lab','state':'EXACT_RATIONAL_ARITHMETIC_LAB_PASSED','reference_cases':cases,'rejection_cases':len(BAD),'identity_cases':50,'unit_tests':result.testsRun,'dimensional_verified':False,'scientific_claims_verified':0,'engineering_verified':False,'production_ready':False,'training_authorized':False,'network_calls':0}
    dest=a.root/'learning'/'evaluations'; dest.mkdir(parents=True,exist_ok=True)
    path=dest/('rc530_math_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
    print('STATE:',report['state']); print('REFERENCE CASES:',len(cases)); print('REJECTION CASES:',len(BAD)); print('IDENTITY CASES: 50'); print('REPORT:',path)
if __name__=='__main__': main()
