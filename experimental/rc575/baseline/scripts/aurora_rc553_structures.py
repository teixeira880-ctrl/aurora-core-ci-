"""RC5.5.3: synthetic Euler-Bernoulli beam point response, exact fractions."""
import argparse, hashlib, json, unittest
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
import aurora_rc552_statics as st
import aurora_rc551_geometry as geo
from aurora_rc530_math import bounded
ASSUMPTIONS={'synthetic','linear_elastic','small_deflection','homogeneous','prismatic_rectangle','euler_bernoulli','ideal_simple_supports'}
def conditions(): return dict.fromkeys(ASSUMPTIONS,True)
def calculate(length,width,height,modulus,points,distributed,positions,assumptions):
    if not isinstance(assumptions,dict) or set(assumptions)!=ASSUMPTIONS or any(v is not True for v in assumptions.values()): raise ValueError('conditions')
    L=st.qty(length,'m'); E=st.qty(modulus,'Pa'); h=st.qty(height,'m')
    if E<=0: raise ValueError('positive modulus')
    g=geo.calculate([geo.rect(w=width,h=height)],geo.conditions()); I=F(g['Ix_m4'])
    s=st.calculate(length,points,distributed,st.conditions()); A=F(s['reaction_A_N']); B=F(s['reaction_B_N'])
    if not isinstance(positions,list) or not 1<=len(positions)<=128: raise ValueError('position budget')
    xs=[st.qty(x,'m') for x in positions]
    if any(not 0<=x<=L for x in xs): raise ValueError('position domain')
    ps=[(st.qty(p['force'],'N'),st.qty(p['x'],'m')) for p in points]
    ds=[(st.qty(d['intensity'],'N/m'),st.qty(d['start'],'m'),st.qty(d['end'],'m')) for d in distributed]
    def bracket(x,a,n): return max(x-a,F(0))**n
    def integrated(x): return bounded(A*x**3/6-sum(p*bracket(x,a,3)/6 for p,a in ps)-sum(w*(bracket(x,a,4)-bracket(x,b,4))/24 for w,a,b in ds))
    C=bounded(-integrated(L)/L)
    def moment(x):return bounded(A*x-sum(p*bracket(x,a,1) for p,a in ps)-sum(w*(bracket(x,a,2)-bracket(x,b,2))/2 for w,a,b in ds))
    def displacement(x):return bounded((integrated(x)+C*x)/(E*I))
    if moment(0)!=0 or moment(L)!=0 or displacement(0)!=0 or displacement(L)!=0: raise ValueError('boundary check')
    rows=[]
    for x in xs:
        m=moment(x); y=displacement(x)
        v0=bounded(A-sum(p for p,a in ps if a<x)-sum(w*(bracket(x,a,1)-bracket(x,b,1)) for w,a,b in ds)); v1=bounded(v0-sum(p for p,a in ps if a==x))
        rows.append(dict(x_m=str(x),moment_Nm=str(m),shear_left_N=str(v0) if x>0 else None,shear_right_N=str(v1) if x<L else None,deflection_upward_m=str(y),top_stress_Pa=str(bounded(-m*h/(2*I))),bottom_stress_Pa=str(bounded(m*h/(2*I)))))
    return dict(reaction_A_N=str(A),reaction_B_N=str(B),Ix_m4=str(I),samples=rows,boundary_residuals_zero=True,small_deflection_independently_verified=False,engineering_verified=False,production_ready=False,training_authorized=False)
def run(points=None,distributed=None,positions=None,**kw):
    args=dict(length='6*m',width='200*mm',height='300*mm',modulus='200000*MPa',points=[] if points is None else points,distributed=[] if distributed is None else distributed,positions=['0*m','3*m','6*m'] if positions is None else positions,assumptions=conditions());args.update(kw);return calculate(**args)
class Tests(unittest.TestCase):
    def test_point(self):
        r=run([st.point('12*kN','3*m')]);s=r['samples'][1];self.assertEqual(F(s['moment_Nm']),18000);self.assertEqual(F(s['deflection_upward_m']),F(-12000*216,48)/ (F(200000000000)*F(r['Ix_m4'])));self.assertEqual((s['shear_left_N'],s['shear_right_N']),('6000','-6000'))
    def test_udl(self):
        r=run(distributed=[st.udl()]);s=r['samples'][1];self.assertEqual(F(s['moment_Nm']),22500);self.assertEqual(F(s['deflection_upward_m']),F(-5*5000*6**4,384)/(F(200000000000)*F(r['Ix_m4'])))
    def test_zero(self):self.assertEqual(run()['samples'][1]['deflection_upward_m'],'0')
    def test_boundary(self):
        r=run([st.point()],[st.udl()]);self.assertTrue(r['boundary_residuals_zero']);self.assertIsNone(r['samples'][0]['shear_left_N']);self.assertIsNone(r['samples'][-1]['shear_right_N'])
    def test_superposition(self):
        a=run([st.point()])['samples'][1];b=run(distributed=[st.udl()])['samples'][1];c=run([st.point()],[st.udl()])['samples'][1]
        for k in ('moment_Nm','deflection_upward_m','top_stress_Pa'):self.assertEqual(F(a[k])+F(b[k]),F(c[k]))
    def test_split(self):self.assertEqual(run(distributed=[st.udl()]),run(distributed=[st.udl(b='2*m'),st.udl(a='2*m')]))
    def test_units(self):self.assertEqual(run(width='0.2*m'),run())
    def test_invalid(self):
        for kw in [dict(modulus='0*Pa'),dict(height='-1*m'),dict(modulus='1*m'),dict(positions=['7*m']),dict(positions=[]),dict(positions=['1*m']*129),dict(assumptions=conditions()|{'synthetic':1})]:
            with self.assertRaises(ValueError):run(**kw)
    def test_stress(self):
        s=run([st.point('12*kN','3*m')])['samples'][1];self.assertEqual(F(s['top_stress_Pa']),-6000000);self.assertEqual(F(s['bottom_stress_Pa']),6000000)
    def test_generated(self):
        for n in range(1,51):
            r=run([st.point(f'{n}*N','3*m')]);s=r['samples'][1];self.assertEqual(F(s['moment_Nm']),F(3*n,2));self.assertEqual(F(s['deflection_upward_m']),F(-n*216,48)/(F(200000000000)*F(r['Ix_m4'])))
    def test_gate(self):
        r=run();self.assertTrue(all(r[k] is False for k in ('engineering_verified','production_ready','training_authorized','small_deflection_independently_verified')))
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args();r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(state='SYNTHETIC_BEAM_RESPONSE_LAB_PASSED',unit_tests=r.testsRun,generated_cases=50,results=run([st.point('12*kN','3*m')]),engineering_verified=False,production_ready=False,training_authorized=False,network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest());dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc553_structures_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
