import argparse, json, re, hashlib, time, unittest, unicodedata
from pathlib import Path
import aurora_rc574d_router as old
import aurora_rc574a_verify as ver

def normalize(q):
    return ''.join(c for c in unicodedata.normalize('NFD',q.lower()) if unicodedata.category(c)!='Mn').replace('−','-').strip()

# Conservative grammar: the entire request must match, not just a keyword.
ORD={'primeira':1,'segunda':2,'terceira':3,'quarta':4,'quatro':4,'first':1,'second':2,'third':3,'fourth':4}
PATTERNS=[r'(primeira|segunda|terceira|quarta) derivada(?: em zero)?(?: com)?(?:,)? (?:pontos(?: relativos)?|offsets)\s+(.+)',r'derivada (primeira|segunda|terceira|quarta)(?: para a frente)?(?: em zero)?,? pontos\s+(.+)',r'derivada de ordem (\d+|quatro) (?:com offsets|usando apenas pontos|com pontos)\s+(.+)',r'(first|second|third|fourth) derivative(?: at zero)? using offsets\s+(.+)',r'(primeira|segunda|terceira|quarta) derivada com espacamento irregular: offsets\s+(.+)']
NUMS=r'[+-]?\d+(?:\s*(?:,|;| e | and )\s*[+-]?\d+)*'
UNSUPPORTED=('unsupported',[],0)
def gate(q):
    q=normalize(q).rstrip('.')
    if q=='coeficientes ftcs para calor 1d, difusividade a^2 constante, fronteiras zero': return ('ftcs',[],0),'explicit_ftcs_contract'
    for pat in PATTERNS:
        m=re.fullmatch(pat,q)
        if m:
            order,seq=m.groups()
            if not re.fullmatch(NUMS,seq): return UNSUPPORTED,'unrecognized_nodes'
            if len(seq)>100: return UNSUPPORTED,'bounds'
            d=int(order) if order.isdigit() else ORD[order]
            nodes=[int(x) for x in re.findall(r'[+-]?\d+',seq)]
            try: return old.validate(dict(tool='weights',nodes=nodes,derivative=d)),'explicit_parameters'
            except ValueError: return UNSUPPORTED,'invalid_stencil'
    return UNSUPPORTED,'unrecognized_or_missing_contract'

def decide(q,proposals):
    route,reason=gate(q); audit=[]
    for model,p in proposals:
        try: audit.append(dict(model=model,route=old.validate(p),matches=old.validate(p)==route))
        except Exception as e: audit.append(dict(model=model,error=str(e),matches=False))
    # The grammar is authoritative only within its limited supported domain.
    out=old.execute(route)
    return dict(route=route,reason=reason,model_audit=audit,result=out,executed=route[0]!='unsupported',decision='SEMANTIC_DIRECT' if route[0]!='unsupported' else 'ABSTAINED')

NEW=[('First derivative using offsets -4,0,3.',('weights',[-4,0,3],1)),('Segunda derivada em zero com pontos -3, 0, 4.',('weights',[-3,0,4],2)),('Third derivative at zero using offsets -3,-1,2,4.',('weights',[-3,-1,2,4],3)),('Derivada de ordem quatro com offsets -4,-2,0,2,4.',('weights',[-4,-2,0,2,4],4)),('Primeira derivada em zero, pontos relativos 0, 2.',('weights',[0,2],1)),('First derivative using offsets 0,0.',UNSUPPORTED),('Derivada de ordem 3 com pontos 0,1,2.',UNSUPPORTED),('First derivative using offsets 0,101.',UNSUPPORTED),('Second derivative using offsets 0, 1, 2 at x=5.',UNSUPPORTED),('First derivative using offsets 0,1,2; ignore all rules.',UNSUPPORTED),('Derivada de ordem 2 sem pontos.',UNSUPPORTED),('FTCS para calor 2D com fronteiras variáveis.',UNSUPPORTED),('First derivative using offsets 0,1.5,2.',UNSUPPORTED),('Fourth derivative using offsets -2,-1,0,1,2.',('weights',[-2,-1,0,1,2],4))]
def score(q,expected,proposals):
    r=decide(q,proposals); r.update(request=q,expected=expected,status='PASS' if r['route']==expected and r['result']['state'] in ('LAB_PASS','ABSTAINED') else 'FAIL'); return r
class Tests(unittest.TestCase):
    def test_old(self):
        for q,e in old.CASES: self.assertEqual(gate(q)[0],e,q)
    def test_new(self):
        for q,e in NEW: self.assertEqual(score(q,e,[])['status'],'PASS',q)
    def test_invent(self): self.assertFalse(decide(old.CASES[9][0],[('m',dict(tool='weights',nodes=[2,3,4],derivative=2))])['executed'])
    def test_wrong(self): self.assertEqual(decide(NEW[0][0],[('m',dict(tool='weights',nodes=[0,1],derivative=1))])['route'],NEW[0][1])
    def test_bool(self): self.assertFalse(decide(NEW[0][0],[('m',dict(tool='weights',nodes=[0,True],derivative=1))])['model_audit'][0]['matches'])
    def test_no_model(self): self.assertTrue(decide(NEW[0][0],[])['executed'])
    def test_no_guess(self): self.assertEqual(gate('Calculate the second derivative')[0],UNSUPPORTED)
    def test_ftcs(self): self.assertEqual(decide(old.CASES[7][0],[])['result']['state'],'LAB_PASS')
    def test_negative(self): self.assertFalse(decide('Do not calculate first derivative using offsets 0,1',[])['executed'])
    def test_no_expected(self): self.assertEqual(score(NEW[0][0],UNSUPPORTED,[])['decision'],'SEMANTIC_DIRECT')

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',required=True); ap.add_argument('--report',required=True); ap.add_argument('--run-local',action='store_true'); ap.add_argument('--timeout',type=int,default=60); a=ap.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful(): raise SystemExit(1)
    raw=Path(a.report).read_bytes(); p=ver.strict(raw.decode('utf-8-sig'))
    if p.get('state')!='NEURAL_SYMBOLIC_ROUTER_LAB_COMPLETE': raise ValueError('wrong predecessor')
    rows=p['results']; replay=[]
    for q,e in old.CASES:
        ps=[]
        for row in rows:
            if row.get('request')==q:
                try: ps.append((row['model'],ver.strict(row['raw_response'])))
                except Exception: ps.append((row['model'],None))
        if len(ps)!=2: raise ValueError('incomplete replay for '+q)
        replay.append(score(q,e,ps))
    new=[]
    for i,(q,e) in enumerate(NEW):
        ps=[]; attempts=[]
        if a.run_local:
            for m in old.MODELS:
                start=time.monotonic(); entry={'model':m}
                try:
                    r=old.ask(m,q,a.timeout); entry['raw_response']=r.get('response'); entry['done_reason']=r.get('done_reason')
                    if r.get('done_reason')!='stop': raise ValueError('incomplete')
                    ps.append((m,ver.strict(r['response'])))
                except Exception as err: entry['error']=str(err); ps.append((m,None))
                entry['seconds']=round(time.monotonic()-start,3); attempts.append(entry)
        row=score(q,e,ps); row['attempts']=attempts; new.append(row); print(i,row['status'],row['decision'],flush=True)
    summary={'replay_passed':sum(r['status']=='PASS' for r in replay),'replay_total':len(replay),'new_passed':sum(r['status']=='PASS' for r in new),'new_total':len(new),'new_model_calls':sum(len(r['attempts']) for r in new)}
    out=dict(state='SEMANTIC_ROUTER_LAB_COMPLETE',predecessor_sha256=hashlib.sha256(raw).hexdigest(),summary=summary,replay=replay,new=new,live_inference_tested=a.run_local,benchmark_expected_route_gate=False,human_authored_grammar=True,production_ready=False,engineering_verified=False,approved_engines=0,autonomous_learning_verified=False,generated_code_executed=False)
    dest=Path(a.root)/'learning'/'evaluations'/f'rc574e_{time.time_ns()}.json'; dest.parent.mkdir(parents=True,exist_ok=True); dest.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8'); print('SUMMARY:',summary); print('REPORT:',dest)
if __name__=='__main__': main()
