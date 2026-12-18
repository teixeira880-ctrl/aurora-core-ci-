"""Aurora RC5.3.4: bounded polynomial root isolation by exact rational bisection."""
import argparse, json, re, unittest
from fractions import Fraction
from datetime import datetime
from pathlib import Path


def number(s):
    if not isinstance(s,str) or not re.fullmatch(r'-?[0-9]{1,24}(?:\.[0-9]{1,24})?',s):
        raise ValueError('expected bounded decimal string')
    return Fraction(s)


def bounded(x):
    if max(x.numerator.bit_length(), x.denominator.bit_length()) > 8192:
        raise ValueError('rational budget exceeded')
    return x


def solve(coefficients, lower, upper, tolerance='0.00000001', max_iterations=128):
    # Coefficients in descending degree order; no arbitrary code or expressions.
    if not isinstance(coefficients,(list,tuple)) or not 2 <= len(coefficients) <= 9:
        raise ValueError('degree must be 1..8')
    c=tuple(number(s) for s in coefficients)
    if c[0]==0: raise ValueError('leading coefficient zero')
    a,b,t=map(number,(lower,upper,tolerance))
    if not a<b or not 0<t or max(abs(a),abs(b))>10**12 or t<Fraction(1,10**24):
        raise ValueError('invalid interval or tolerance')
    if type(max_iterations) is not int or not 1<=max_iterations<=256:
        raise ValueError('invalid iteration budget')
    def f(x):
        v=Fraction(0)
        for k in c: v=bounded(v*x+k)
        return v
    fa,fb=f(a),f(b)
    def output(state,iterations):
        m=(a+b)/2
        return {'state':state,'iterations':iterations,'lower':str(a),'upper':str(b),
                'estimate':str(m),'residual':str(f(m)),
                'absolute_error_bound':str((b-a)/2) if state!='NO_SIGN_BRACKET' else None,
                'root_existence_certified':state!='NO_SIGN_BRACKET',
                'unique_root_certified':False,'tolerance_met':state in ('EXACT_ROOT','BRACKET_TOLERANCE_MET')}
    if fa==0: b=a; return output('EXACT_ROOT',0)
    if fb==0: a=b; return output('EXACT_ROOT',0)
    if (fa>0)==(fb>0): return output('NO_SIGN_BRACKET',0)
    for i in range(max_iterations+1):
        if (b-a)/2<=t: return output('BRACKET_TOLERANCE_MET',i)
        if i==max_iterations: return output('ITERATION_LIMIT',i)
        m=(a+b)/2; fm=f(m)
        if fm==0: a=b=m; return output('EXACT_ROOT',i+1)
        if (fa>0)==(fm>0): a,fa=m,fm
        else: b,fb=m,fm
    raise AssertionError('unreachable')

CASES=[(['1','0','-2'],'1','2',2,2),(['1','0','0','-2'],'1','2',2,3),(['1','0','-2'],'-2','-1',2,2),(['1','-3'],'0','5',3,1),(['1','0','-4'],'0','4',4,2),(['1','0','0','-8'],'0','4',8,3)]

def check_reference(case):
    c,a,b,target,power=case
    r=solve(c,a,b); lo,hi=Fraction(r['lower']),Fraction(r['upper'])
    # Independent reference invariant: monotone power on the known sign branch.
    x,y=sorted((abs(lo),abs(hi)))
    assert x**power<=target<=y**power and r['tolerance_met']
    assert Fraction(r['absolute_error_bound'])<=Fraction('0.00000001')
    return r

BAD=[([], '0','1'),(['0','1'],'0','1'),(['1','NaN'],'0','1'),(['1','0'],'1','0'),(['1','0'],'0','0'),(['1','0'],'0','Infinity'),(['1','0'],'0','1000000000001'),(['1']*10,'0','1')]

class Tests(unittest.TestCase):
    def test_reference(self):
        for c in CASES: check_reference(c)
    def test_invalid(self):
        for c,a,b in BAD:
            with self.assertRaises(ValueError): solve(c,a,b)
    def test_exact_endpoint(self): self.assertEqual(solve(['1','-2'],'2','3')['state'],'EXACT_ROOT')
    def test_even_root_not_excluded(self):
        r=solve(['1','-2','1'],'0','2'); self.assertEqual(r['state'],'NO_SIGN_BRACKET'); self.assertIsNone(r['absolute_error_bound'])
    def test_no_root(self): self.assertEqual(solve(['1','0','1'],'-1','1')['state'],'NO_SIGN_BRACKET')
    def test_iteration_limit(self):
        r=solve(['1','0','-2'],'1','2',max_iterations=1); self.assertEqual(r['state'],'ITERATION_LIMIT'); self.assertFalse(r['tolerance_met']); self.assertTrue(r['root_existence_certified'])
    def test_budget(self):
        for t in ('0','-1','0.0000000000000000000000001'):
            with self.assertRaises(ValueError): solve(['1','0'],'-1','1',t)
        with self.assertRaises(ValueError): solve(['1','0'],'-1','1',max_iterations=True)
    def test_generated(self):
        for n in range(1,51):
            r=solve(['1','0',str(-n)],'0','10'); a,b=Fraction(r['lower']),Fraction(r['upper']); self.assertTrue(a*a<=n<=b*b and r['tolerance_met'])
    def test_multiple(self):
        r=solve(['1','0','-1','0'],'-2','2'); self.assertFalse(r['unique_root_certified'])


def main():
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,required=True); a=p.parse_args()
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not result.wasSuccessful(): raise SystemExit(1)
    report={'version':'0.9.0-rc5.3.4-numerical-lab','state':'POLYNOMIAL_ROOT_BRACKET_LAB_PASSED','reference_cases':[check_reference(c) for c in CASES],'invalid_input_cases':len(BAD),'generated_cases':50,'unit_tests':result.testsRun,'engineering_verified':False,'production_ready':False,'training_authorized':False,'network_calls':0}
    dest=a.root/'learning'/'evaluations'; dest.mkdir(parents=True,exist_ok=True)
    path=dest/('rc534_numerical_'+datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    with path.open('x',encoding='utf-8') as f: json.dump(report,f,indent=2)
    print('STATE:',report['state']); print('REFERENCE CASES:',len(CASES)); print('INVALID INPUT CASES:',len(BAD)); print('GENERATED CASES: 50'); print('REPORT:',path)
if __name__=='__main__': main()
