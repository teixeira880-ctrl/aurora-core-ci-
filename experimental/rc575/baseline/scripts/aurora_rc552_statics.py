"""RC5.5.2: exact equilibrium for ideal simply supported synthetic beams."""
import argparse, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate
from aurora_rc530_math import bounded
ASSUMPTIONS={'simply_supported','vertical_downward_loads','static','synthetic_geometry','bilateral_ideal_supports'}
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def qty(expr,unit):
    q=evaluate(expr)
    if q.dim!=evaluate(unit).dim: raise ValueError('incompatible dimensions')
    return q.value

def calculate(length,points,distributed,assumptions):
    if not isinstance(assumptions,dict) or set(assumptions)!=ASSUMPTIONS or any(v is not True for v in assumptions.values()): raise ValueError('conditions')
    L=qty(length,'m')
    if L<=0: raise ValueError('positive span required')
    if not isinstance(points,list) or not isinstance(distributed,list) or len(points)+len(distributed)>64: raise ValueError('load budget')
    forces=[]; segments=[]
    for p in points:
        if not isinstance(p,dict) or set(p)!={'force','x'}: raise ValueError('point schema')
        P,x=qty(p['force'],'N'),qty(p['x'],'m')
        if P<0 or not 0<=x<=L: raise ValueError('point domain')
        forces.append((P,x))
    for d in distributed:
        if not isinstance(d,dict) or set(d)!={'intensity','start','end'}: raise ValueError('segment schema')
        w,a,b=qty(d['intensity'],'N/m'),qty(d['start'],'m'),qty(d['end'],'m')
        if w<0 or not 0<=a<b<=L: raise ValueError('segment domain')
        segments.append((w,a,b))
    total=bounded(sum((P for P,x in forces),F(0))+sum((w*(b-a) for w,a,b in segments),F(0)))
    moment=bounded(sum((P*x for P,x in forces),F(0))+sum((w*(b-a)*(a+b)/2 for w,a,b in segments),F(0)))
    B=bounded(moment/L); A=bounded(total-B)
    # Alternative direct integration about each support, without equivalent load centroids.
    left=bounded(sum((P*(L-x) for P,x in forces),F(0))+sum((w*(L*(b-a)-(b*b-a*a)/2) for w,a,b in segments),F(0)))
    right=bounded(sum((P*x for P,x in forces),F(0))+sum((w*(b*b-a*a)/2 for w,a,b in segments),F(0)))
    residuals=(bounded(A+B-total),bounded(B*L-right),bounded(A*L-left))
    if any(residuals) or min(A,B)<0: raise ValueError('equilibrium check failed')
    return dict(reaction_A_N=str(A),reaction_B_N=str(B),total_load_N=str(total),force_residual_N=str(residuals[0]),moment_A_residual_Nm=str(residuals[1]),moment_B_residual_Nm=str(residuals[2]),engineering_verified=False,production_ready=False,training_authorized=False)
def point(p='20*kN',x='2.4*m'): return dict(force=p,x=x)
def udl(w='5*kN/m',a='0*m',b='6*m'): return dict(intensity=w,start=a,end=b)
def run(p=None,d=None,L='6*m'): return calculate(L,[] if p is None else p,[] if d is None else d,conditions())
class Tests(unittest.TestCase):
    def test_reference(self):
        r=run([point()],[udl()]);self.assertEqual((r['reaction_A_N'],r['reaction_B_N'],r['total_load_N']),('27000','23000','50000'))
    def test_partial(self):
        r=run(d=[udl('2*kN/m','1*m','3*m')]);self.assertEqual((F(r['reaction_A_N']),F(r['reaction_B_N'])),(F(8000,3),F(4000,3)))
    def test_endpoints(self):
        r=run([point('1*kN','0*m'),point('2*kN','6*m')]);self.assertEqual((r['reaction_A_N'],r['reaction_B_N']),('1000','2000'))
    def test_zero(self): self.assertEqual(run()['total_load_N'],'0')
    def test_split(self): self.assertEqual(run(d=[udl()]),run(d=[udl(b='2*m'),udl(a='2*m')]))
    def test_order(self): self.assertEqual(run([point(),point(x='1*m')]),run([point(x='1*m'),point()]))
    def test_units(self): self.assertEqual(run([point()]),run([point('20000*N','2400*mm')]))
    def test_invalid(self):
        for p,d,L in [([point('-1*N')],[],'6*m'),([point(x='7*m')],[],'6*m'),([],[udl(a='3*m',b='2*m')],'6*m'),([],[udl(w='2*N')],'6*m'),([],[],'0*m'),([point(x='1*kg')],[],'6*m'),([point()|{'approved':True}],[],'6*m'),([],[udl(b='7*m')],'6*m')]:
            with self.assertRaises(ValueError):run(p,d,L)
    def test_budget(self):
        with self.assertRaises(ValueError):run([point()]*65)
    def test_conditions(self):
        with self.assertRaises(ValueError):calculate('6*m',[],[],conditions()|{'static':1})
    def test_generated(self):
        for n in range(1,51):
            r=run([point(f'{n}*N','1*m')],[udl(f'{n}*N/m','0*m','4*m')],'4*m');self.assertEqual(F(r['reaction_A_N']),F(11*n,4));self.assertEqual(F(r['reaction_B_N']),F(9*n,4))
    def test_gate(self):
        r=run([point()],[udl()]);self.assertTrue(all(r[k]=='0' for k in ('force_residual_N','moment_A_residual_Nm','moment_B_residual_Nm')));self.assertIs(r['engineering_verified'],False);self.assertIs(r['production_ready'],False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(state='SYNTHETIC_STATIC_EQUILIBRIUM_LAB_PASSED',unit_tests=r.testsRun,generated_cases=50,results=run([point()],[udl()]),engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc552_statics_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
