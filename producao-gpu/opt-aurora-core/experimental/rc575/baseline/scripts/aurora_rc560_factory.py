"""RC5.6.0: bounded engine specification gate; no generated code execution."""
import argparse, ast, hashlib, json, re, unittest
from pathlib import Path
from datetime import datetime
from fractions import Fraction as F
from aurora_rc531_dimensions import evaluate, Q, U

FIELDS={'id','formula','inputs','output_unit','conditions','references','cases','scope'}
NAME=re.compile(r'[A-Za-z][A-Za-z0-9_]{0,47}\Z')
FLAGS={'engineering_verified':False,'production_ready':False,'training_authorized':False,'code_execution_authorized':False}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def canonical(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def unit(s):
    require(isinstance(s,str) and 0<len(s)<=128,'unit')
    # Units only, positive scale; no arbitrary names or numeric scale factors.
    tree=ast.parse(s,mode='eval')
    def walk(n):
        if isinstance(n,ast.Name): require(n.id in U,'unknown unit')
        elif isinstance(n,ast.BinOp) and isinstance(n.op,(ast.Mult,ast.Div)):
            walk(n.left);walk(n.right)
        elif isinstance(n,ast.BinOp) and isinstance(n.op,ast.Pow):
            walk(n.left);require(isinstance(n.right,ast.Constant) and type(n.right.value)==int and 0<=n.right.value<=16,'unit power')
        else: raise ValueError('unit syntax')
    walk(tree.body);return evaluate(s)
def number(s):
    require(isinstance(s,str) and re.fullmatch(r'-?[0-9]{1,64}(?:\.[0-9]{1,64})?(?:/[1-9][0-9]{0,63})?',s) is not None,'number')
    return F(s)
def spec(s):
    require(type(s)==dict and set(s)==FIELDS,'schema')
    require(len(canonical(s))<=32768,'spec budget')
    require(s['scope']=='SYNTHETIC_LAB','scope')
    require(isinstance(s['id'],str) and NAME.fullmatch(s['id']),'id')
    ins=s['inputs'];require(type(ins)==dict and 1<=len(ins)<=16,'inputs')
    units={}; bounds={}
    for n,v in ins.items():
        require(isinstance(n,str) and NAME.fullmatch(n) and n not in U,'input name')
        require(type(v)==dict and set(v)=={'unit','min','max'},'input schema')
        units[n]=unit(v['unit']);lo,hi=number(v['min']),number(v['max']);require(lo<=hi,'bounds');bounds[n]=(lo,hi)
    out=unit(s['output_unit']); formula=s['formula']
    require(isinstance(formula,str) and 0<len(formula)<=512,'formula budget')
    tree=ast.parse(formula,mode='eval');names={n.id for n in ast.walk(tree) if isinstance(n,ast.Name)}
    require(names==set(ins),'formula variable coverage')
    for key in ('conditions','references'):
        v=s[key];require(type(v)==list and 1<=len(v)<=16 and all(type(x)==str and 0<len(x)<=256 for x in v),key)
    cases=s['cases'];require(type(cases)==list and 3<=len(cases)<=32,'case count')
    seen=set();results=[]
    for c in cases:
        require(type(c)==dict and set(c)=={'inputs','expected'},'case schema')
        vals=c['inputs'];require(type(vals)==dict and set(vals)==set(ins),'case inputs')
        nums={n:number(v) for n,v in vals.items()};key=tuple(sorted(nums.items()));require(key not in seen,'duplicate case');seen.add(key)
        require(all(bounds[n][0]<=v<=bounds[n][1] for n,v in nums.items()),'out of range')
        result=evaluate(formula,{n:Q(v*units[n].value,units[n].dim) for n,v in nums.items()})
        require(result.dim==out.dim,'output dimension')
        actual=result.value/out.value;require(actual==number(c['expected']),'reference mismatch')
        results.append({'actual':str(actual),'expected':str(number(c['expected']))})
    return {'state':'SPECIFICATION_CANDIDATE_LAB_CHECKED','spec_sha256':hashlib.sha256(canonical(s)).hexdigest(),'cases':results,'conditions_verified':False,'sources_authenticated':False,'domain_proven':False,**FLAGS}
def fixture():
    return {'id':'mass_from_density_volume','formula':'density*volume','inputs':{'density':{'unit':'kg/m3','min':'1','max':'3000'},'volume':{'unit':'m3','min':'0','max':'10'}},'output_unit':'kg','conditions':['Homogeneous material; constant density'],'references':['SYNTHETIC_REFERENCE_ONLY'],'cases':[{'inputs':{'density':'500','volume':'2'},'expected':'1000'},{'inputs':{'density':'1000','volume':'0'},'expected':'0'},{'inputs':{'density':'2500','volume':'3'},'expected':'7500'}],'scope':'SYNTHETIC_LAB'}
class Tests(unittest.TestCase):
    def test_reference(self): self.assertEqual(len(spec(fixture())['cases']),3)
    def test_flags(self): self.assertTrue(all(spec(fixture())[k] is False for k in FLAGS))
    def test_scope(self): self.reject(fixture()|{'scope':'REAL_PROJECT'})
    def test_extra(self): self.reject(fixture()|{'production_ready':True})
    def test_dimension(self): self.reject(fixture()|{'output_unit':'m'})
    def test_injection(self): self.reject(fixture()|{'formula':'density*volume+__import__("os")'})
    def test_missing_variable(self): self.reject(fixture()|{'formula':'density'})
    def test_mismatch(self):
        s=fixture();s['cases'][0]['expected']='999';self.reject(s)
    def test_range(self):
        s=fixture();s['cases'][0]['inputs']['volume']='11';self.reject(s)
    def test_duplicate(self):
        s=fixture();s['cases'][1]=s['cases'][0];self.reject(s)
    def test_unit(self): self.reject(fixture()|{'output_unit':'2*kg'})
    def test_conditions(self): self.reject(fixture()|{'conditions':[]})
    def test_zero_division(self): self.reject(fixture()|{'formula':'density*volume/volume'})
    def reject(self,s):
        with self.assertRaises((ValueError,SyntaxError,ZeroDivisionError)):spec(s)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
    r=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests))
    if not r.wasSuccessful():raise SystemExit(1)
    data={'state':'ENGINE_SPECIFICATION_GATE_LAB_PASSED','unit_tests':r.testsRun,'specification':fixture(),'result':spec(fixture()),'network_calls':0,'generated_code_executed':False,'approved_engines':0,**FLAGS}
    dest=a.root/'learning'/'evaluations';dest.mkdir(parents=True,exist_ok=True)
    path=dest/f'rc560_factory_{datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with path.open('x',encoding='utf-8') as f:json.dump(data,f,indent=2,allow_nan=False)
    print('STATE:',data['state']);print('REFERENCE CASES:',len(data['result']['cases']));print('APPROVED ENGINES: 0');print('REPORT:',path)
if __name__=='__main__':main()
