"""RC5.5.4: synthetic incompressible flow and separate static hydrostatics."""
import argparse, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate
from aurora_rc530_math import bounded
FLOW={'steady','incompressible','no_leakage','mean_velocity','newtonian','synthetic'}
STATIC={'fluid_at_rest','constant_density','constant_gravity','synthetic'}
def conditions(keys): return dict.fromkeys(keys,True)
def gate(a,keys):
    if not isinstance(a,dict) or set(a)!=keys or any(v is not True for v in a.values()): raise ValueError('conditions')
def qty(e,u):
    try: q=evaluate(e)
    except (SyntaxError,ZeroDivisionError,TypeError) as exc: raise ValueError('invalid quantity') from exc
    if q.dim!=evaluate(u).dim: raise ValueError('dimensions')
    return q.value
def flags(): return dict(engineering_verified=False,production_ready=False,training_authorized=False)
def flow(area1,area2,velocity1,density,viscosity,hydraulic_diameter2,assumptions):
    gate(assumptions,FLOW)
    a,b,v,r,mu,d=[qty(e,u) for e,u in zip((area1,area2,velocity1,density,viscosity,hydraulic_diameter2),('m2','m2','m/s','kg/m3','Pa*s','m'))]
    if min(a,b,r,mu,d)<=0 or v<0: raise ValueError('domain')
    q=bounded(a*v); v2=bounded(q/b); mass=bounded(r*q); re=bounded(r*v2*d/mu)
    residual=bounded(b*v2-a*v)
    if residual: raise ValueError('continuity')
    return dict(flow_m3_s=str(q),velocity2_m_s=str(v2),mass_flow_kg_s=str(mass),reynolds2=str(re),continuity_residual_m3_s=str(residual),regime='NOT_CLASSIFIED',**flags())
def hydrostatic(density,gravity,depth,assumptions):
    gate(assumptions,STATIC)
    r,g,h=[qty(e,u) for e,u in zip((density,gravity,depth),('kg/m3','m/s**2','m'))]
    if r<=0 or g<=0 or h<0: raise ValueError('domain')
    return dict(pressure_difference_Pa=str(bounded(r*g*h)),**flags())
def run(**kw):
    args=dict(area1='0.02*m2',area2='0.01*m2',velocity1='2*m/s',density='1000*kg/m3',viscosity='0.001*Pa*s',hydraulic_diameter2='0.1*m',assumptions=conditions(FLOW));args.update(kw);return flow(**args)
def hydro(**kw):
    args=dict(density='1000*kg/m3',gravity='9.81*m/s**2',depth='3*m',assumptions=conditions(STATIC));args.update(kw);return hydrostatic(**args)
class Tests(unittest.TestCase):
    def test_reference(self):
        r=run();self.assertEqual(tuple(r[k] for k in ('flow_m3_s','velocity2_m_s','mass_flow_kg_s','reynolds2','continuity_residual_m3_s')),('1/25','4','40','400000','0'))
    def test_hydro(self): self.assertEqual(hydro()['pressure_difference_Pa'],'29430')
    def test_zero(self): self.assertEqual(run(velocity1='0*m/s')['reynolds2'],'0');self.assertEqual(hydro(depth='0*m')['pressure_difference_Pa'],'0')
    def test_units(self): self.assertEqual(run(),run(area1='200*cm2',area2='100*cm2',hydraulic_diameter2='100*mm'))
    def test_dimensions(self):
        for k in ('area1','area2','velocity1','density','viscosity','hydraulic_diameter2'):
            with self.assertRaises(ValueError):run(**{k:'1*K'})
    def test_positive(self):
        for k,u in [('area1','m2'),('area2','m2'),('density','kg/m3'),('viscosity','Pa*s'),('hydraulic_diameter2','m')]:
            for n in (0,-1):
                with self.assertRaises(ValueError):run(**{k:f'{n}*{u}'})
    def test_negative(self):
        with self.assertRaises(ValueError):run(velocity1='-1*m/s')
        with self.assertRaises(ValueError):hydro(depth='-1*m')
    def test_conditions(self):
        for a in ({},conditions(FLOW)|{'steady':1},conditions(FLOW)|{'approved':True}):
            with self.assertRaises(ValueError):run(assumptions=a)
        with self.assertRaises(ValueError):hydro(assumptions=conditions(FLOW))
    def test_generated(self):
        for n in range(1,51):
            r=run(area1=f'{n}*cm2',area2=f'{2*n}*cm2',velocity1='6*m/s');self.assertEqual(F(r['velocity2_m_s']),3);self.assertEqual(F(r['flow_m3_s']),F(6*n,10000));self.assertEqual(r['continuity_residual_m3_s'],'0')
    def test_gate(self):
        for r in (run(),hydro()):
            for k in flags(): self.assertIs(r[k],False)
        self.assertEqual(run()['regime'],'NOT_CLASSIFIED')
    def test_invalid(self):
        for e in ('1/0*m2','m2+','__import__(x)','1+'*300+'m2'):
            with self.assertRaises(ValueError):run(area1=e)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful(): raise SystemExit(1)
    data=dict(state='SYNTHETIC_FLUID_CONTINUITY_HYDROSTATIC_LAB_PASSED',unit_tests=r.testsRun,generated_cases=50,results=dict(flow=run(),hydrostatic=hydro()),network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),**flags())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc554_fluids_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 50');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
