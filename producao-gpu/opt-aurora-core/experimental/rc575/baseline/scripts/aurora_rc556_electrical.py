"""RC5.5.6: ideal synthetic DC resistor networks, exact SI arithmetic."""
import argparse, hashlib, json, unittest
from datetime import datetime
from pathlib import Path
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate
from aurora_rc530_math import bounded
from aurora_rc554_fluids import gate, conditions, flags
ASSUMPTIONS={'ideal_voltage_source','steady_dc','linear_resistors','constant_resistance','ideal_wires','synthetic'}
UNITS={'V':evaluate('W/A'),'ohm':evaluate('W/A**2'),'mA':evaluate('A/1000'),'kOhm':evaluate('1000*W/A**2')}
def qty(expr, target):
    try: q=evaluate(expr,UNITS)
    except (SyntaxError,ZeroDivisionError,TypeError) as e: raise ValueError('quantity') from e
    if q.dim!=evaluate(target,UNITS).dim: raise ValueError('dimension')
    return q.value

def circuit(voltage,resistors,topology,assumptions):
    gate(assumptions,ASSUMPTIONS)
    if topology not in ('SERIES','PARALLEL') or not isinstance(resistors,list) or not 1<=len(resistors)<=32: raise ValueError('topology or budget')
    v=qty(voltage,'V'); rs=[qty(r,'ohm') for r in resistors]
    if v<0 or any(r<=0 for r in rs): raise ValueError('domain')
    if topology=='SERIES':
        eq=F(0)
        for r in rs: eq=bounded(eq+r)
    else:
        g=F(0)
        for r in rs: g=bounded(g+bounded(1/r))
        eq=bounded(1/g)
    current=bounded(v/eq); rows=[]; total_p=F(0); total_i=F(0); total_v=F(0)
    for r in rs:
        i=current if topology=='SERIES' else bounded(v/r)
        u=bounded(i*r) if topology=='SERIES' else v
        p=bounded(u*i)
        if p!=bounded(i*i*r): raise ValueError('power mismatch')
        total_p=bounded(total_p+p);total_i=bounded(total_i+i);total_v=bounded(total_v+u)
        rows.append(dict(resistance_ohm=str(r),voltage_V=str(u),current_A=str(i),power_W=str(p)))
    power=bounded(v*current); residual=bounded(total_p-power)
    kvl=bounded(total_v-v) if topology=='SERIES' else None
    kcl=bounded(total_i-current) if topology=='PARALLEL' else None
    if residual or kvl or kcl: raise ValueError('conservation')
    return dict(topology=topology,equivalent_resistance_ohm=str(eq),source_voltage_V=str(v),source_current_A=str(current),source_power_W=str(power),branches=rows,power_residual_W=str(residual),series_voltage_residual_V=None if kvl is None else str(kvl),parallel_current_residual_A=None if kcl is None else str(kcl),**flags())
def run(topology='SERIES',voltage='12*V',resistors=None,assumptions=None):
    return circuit(voltage,['6*ohm','3*ohm'] if resistors is None else resistors,topology,conditions(ASSUMPTIONS) if assumptions is None else assumptions)
class Tests(unittest.TestCase):
    def test_series(self):
        r=run();self.assertEqual((r['equivalent_resistance_ohm'],r['source_current_A'],r['source_power_W']),('9','4/3','16'));self.assertEqual([x['voltage_V'] for x in r['branches']],['8','4']);self.assertEqual(r['series_voltage_residual_V'],'0')
    def test_parallel(self):
        r=run('PARALLEL');self.assertEqual((r['equivalent_resistance_ohm'],r['source_current_A'],r['source_power_W']),('2','6','72'));self.assertEqual([x['current_A'] for x in r['branches']],['2','4']);self.assertEqual(r['parallel_current_residual_A'],'0')
    def test_generated(self):
        for n in range(1,51):
            for t,eq,i in [('SERIES',F(2*n),F(3)),('PARALLEL',F(n,2),F(12))]:
                r=run(t,f'{6*n}*V',[f'{n}*ohm']*2);self.assertEqual(F(r['equivalent_resistance_ohm']),eq);self.assertEqual(F(r['source_current_A']),i);self.assertEqual(F(r['source_power_W']),6*n*i);self.assertEqual(r['power_residual_W'],'0')
    def test_zero(self):
        for t in ('SERIES','PARALLEL'): self.assertEqual(run(t,'0*V')['source_power_W'],'0')
    def test_single(self):
        for t in ('SERIES','PARALLEL'): self.assertEqual(run(t,resistors=['3*ohm'])['source_current_A'],'4')
    def test_units(self): self.assertEqual(run(resistors=['0.006*kOhm','3*W/A**2'])['equivalent_resistance_ohm'],'9')
    def test_dimensions(self):
        for v,r in [('12*W',['3*ohm']),('12*V',['3*A'])]:
            with self.assertRaises(ValueError):run(voltage=v,resistors=r)
    def test_domain(self):
        for v,r in [('-1*V',['1*ohm']),('1*V',['0*ohm']),('1*V',['-1*ohm'])]:
            with self.assertRaises(ValueError):run(voltage=v,resistors=r)
    def test_budget(self):
        for r in ([],['1*ohm']*33):
            with self.assertRaises(ValueError):run(resistors=r)
    def test_conditions(self):
        for a in ({},conditions(ASSUMPTIONS)|{'synthetic':1},conditions(ASSUMPTIONS)|{'approved':True}):
            with self.assertRaises(ValueError):run(assumptions=a)
    def test_invalid(self):
        for v in ('1/0*V','__import__(x)','1+'*300+'V'):
            with self.assertRaises(ValueError):run(voltage=v)
        with self.assertRaises(ValueError):run('MIXED')
    def test_gate(self):
        for t in ('SERIES','PARALLEL'):
            for k in flags(): self.assertIs(run(t)[k],False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True,type=Path);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data=dict(state='SYNTHETIC_DC_RESISTIVE_CIRCUIT_LAB_PASSED',unit_tests=r.testsRun,generated_cases=100,results=dict(series=run(),parallel=run('PARALLEL')),network_calls=0,module_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),**flags())
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True);out=dest/f'rc556_electrical_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with out.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2)
    print('STATE:',data['state']);print('GENERATED CASES: 100');print(json.dumps(data['results'],indent=2));print('REPORT:',out)
if __name__=='__main__':main()
