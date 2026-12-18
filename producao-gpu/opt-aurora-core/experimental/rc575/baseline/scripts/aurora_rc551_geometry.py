"""RC5.5.1: exact rectangular section geometry, synthetic laboratory only."""
import argparse, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate
from aurora_rc530_math import bounded

ASSUMPTIONS={'axis_aligned','nonoverlapping','common_cartesian_frame','synthetic_geometry'}
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def rect(x='0*m',y='0*m',w='2*m',h='3*m'): return dict(x=x,y=y,width=w,height=h)
def calculate(rectangles, assumptions):
    if not isinstance(assumptions,dict) or set(assumptions)!=ASSUMPTIONS or any(v is not True for v in assumptions.values()): raise ValueError('conditions')
    if not isinstance(rectangles,list) or not 1<=len(rectangles)<=32: raise ValueError('rectangle budget')
    parts=[]
    for r in rectangles:
        if not isinstance(r,dict) or set(r)!={'x','y','width','height'}: raise ValueError('schema')
        q=[evaluate(r[k]) for k in ('x','y','width','height')]
        if any(v.dim!=evaluate('m').dim for v in q): raise ValueError('length required')
        x,y,w,h=[v.value for v in q]
        if w<=0 or h<=0: raise ValueError('positive size required')
        for a,b,c,d in parts:
            if max(x,a)<min(x+w,a+c) and max(y,b)<min(y+h,b+d): raise ValueError('overlap')
        parts.append((x,y,w,h))
    A=bounded(sum(w*h for x,y,w,h in parts))
    X=bounded(sum(w*h*(x+w/2) for x,y,w,h in parts)/A)
    Y=bounded(sum(w*h*(y+h/2) for x,y,w,h in parts)/A)
    ix=bounded(sum(w*h**3/12+w*h*(y+h/2-Y)**2 for x,y,w,h in parts))
    iy=bounded(sum(h*w**3/12+w*h*(x+w/2-X)**2 for x,y,w,h in parts))
    ixy=bounded(sum(w*h*(x+w/2-X)*(y+h/2-Y) for x,y,w,h in parts))
    if ix<=0 or iy<=0 or ix*iy<=ixy**2: raise ValueError('inertia check')
    return dict(area_m2=str(A),centroid_x_m=str(X),centroid_y_m=str(Y),Ix_m4=str(ix),Iy_m4=str(iy),Ixy_m4=str(ixy),polar_area_m4=str(bounded(ix+iy)),engineering_verified=False,production_ready=False,training_authorized=False)

def fixture(): return [rect(w='2*m',h='1*m'),rect(y='1*m',w='1*m',h='2*m')]
class Tests(unittest.TestCase):
    def test_reference(self):
        r=calculate([rect()],conditions());self.assertEqual([r[k] for k in ('area_m2','centroid_x_m','centroid_y_m','Ix_m4','Iy_m4','Ixy_m4')],['6','1','3/2','9/2','2','0'])
    def test_composite(self):
        r=calculate(fixture(),conditions());self.assertEqual([r[k] for k in ('area_m2','centroid_x_m','centroid_y_m','Ix_m4','Iy_m4','Ixy_m4')],['4','3/4','5/4','37/12','13/12','-3/4'])
    def test_split(self): self.assertEqual(calculate([rect(w='1*m'),rect(x='1*m',w='1*m')],conditions()),calculate([rect()],conditions()))
    def test_translation(self):
        a=calculate([rect()],conditions());b=calculate([rect(x='-5*m',y='7*m')],conditions());self.assertEqual(a['Ix_m4'],b['Ix_m4']);self.assertEqual(a['Iy_m4'],b['Iy_m4']);self.assertEqual(b['centroid_x_m'],'-4')
    def test_overlap(self):
        with self.assertRaises(ValueError):calculate([rect(),rect(x='1*m')],conditions())
    def test_units(self): self.assertEqual(calculate([rect(w='2000*mm',h='300*cm')],conditions()),calculate([rect()],conditions()))
    def test_invalid(self):
        for r in (rect(w='0*m'),rect(h='-1*m'),rect(x='1*kg'),rect(w='1'),rect()|{'approved':True}):
            with self.assertRaises(ValueError):calculate([r],conditions())
    def test_conditions(self):
        with self.assertRaises(ValueError):calculate([rect()],conditions()|{'synthetic_geometry':1})
    def test_budget(self):
        for rs in ([],[rect()]*33):
            with self.assertRaises(ValueError):calculate(rs,conditions())
    def test_order(self):self.assertEqual(calculate(fixture(),conditions()),calculate(fixture()[::-1],conditions()))
    def test_generated(self):
        for n in range(1,51):
            r=calculate([rect(w=f'{n}*m',h='2*m')],conditions());self.assertEqual(F(r['area_m2']),2*n);self.assertEqual(F(r['Ix_m4']),F(2*n,3));self.assertEqual(F(r['Iy_m4']),F(n**3,6))
    def test_gate(self):
        r=calculate(fixture(),conditions());self.assertIs(r['engineering_verified'],False);self.assertIs(r['production_ready'],False)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(state='SYNTHETIC_RECTANGULAR_SECTION_LAB_PASSED',unit_tests=r.testsRun,generated_cases=50,results=calculate(fixture(),conditions()),engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc551_geometry_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
