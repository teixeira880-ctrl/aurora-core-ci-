"""RC5.0: offline research mission planner; no execution or approval."""
import argparse, datetime, hashlib, json, unittest
from pathlib import Path
VERSION='0.9.0-rc5.0-research-orchestrator-lab'
RULES={
'CYP_SCHEMA':('PUBLIC_RESEARCH_AND_AUTHORIZED_EXPORT', 'CYPE IFC Builder official documentation IFC export', ['Official documentation','Authorized export and comparison']),
'FLOOR_IDENTITY':('LOCAL_EVIDENCE_REQUIRED',None,['Approved floor schedule','Verified elevations']),
'UNITS_SCALE':('LOCAL_EVIDENCE_REQUIRED',None,['Independent dimensions','Verified scale']),
'REGISTRATION':('LOCAL_EVIDENCE_REQUIRED',None,['Reference points','Registration residuals']),
'PHYSICAL_IDENTITY':('LOCAL_EVIDENCE_REQUIRED',None,['Reviewed element identity','Duplicate audit']),
'STRUCTURAL_CONTINUITY':('EXPERT_REVIEW_REQUIRED',None,['Structural drawings','Engineer review']),
'BRANCHED_TOPOLOGY':('LOCAL_EXPERIMENT_REQUIRED',None,['Source handles','Reviewed topology']),
'ROOM_TOPOLOGY':('PUBLIC_METHOD_RESEARCH_AND_LOCAL_VALIDATION','Planar graph polygonization room boundary openings algorithm',['Published method','Synthetic regression tests','Verified room schedule']),
'RIGHTS_AND_APPROVAL':('HUMAN_APPROVAL_REQUIRED',None,['Document use permission','Dependency license inventory'])}
GATES=('production_ready','measurement_authorized','training_authorized','engineering_verified','license_audit_complete','semantic_complete')
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p):
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=128*1024*1024,'Unsafe or missing input')
    b=p.read_bytes();return json.loads(b.decode('utf-8-sig')),digest(b)
def plan(gaps):
    require(isinstance(gaps,list) and 0<len(gaps)<=1000,'Invalid research queue')
    seen=set(); tasks=[]
    for g in gaps:
        key=g['id'];require(isinstance(key,str) and key and key not in seen,'Duplicate or invalid gap');seen.add(key)
        require(g['state'] in ('UNKNOWN','UNCERTAIN') and g.get('auto_approval') is False and g.get('research_status')=='PENDING','Unsafe gap state')
        require(isinstance(g['evidence_nodes'],list) and bool(g['evidence_nodes']),'Missing evidence')
        route,query,criteria=RULES.get(key,('MANUAL_TRIAGE_REQUIRED',None,['Reviewed research plan']))
        tasks.append(dict(id=key,state='PLANNED_NOT_EXECUTED',uncertainty=g['state'],route=route,public_query_candidate=query,external_disclosure_authorized=False,evidence_nodes=g['evidence_nodes'],question=g['question'],proposed_method=g['proposed_method'],acceptance_criteria=g['acceptance_criteria'],required_evidence=criteria,blocks=g['blocks'],auto_approval=False))
    return tasks
def run(root,checkpoint):
    ev=root/'learning/evaluations'; require(Path(checkpoint).name==checkpoint and '/' not in checkpoint and '\\' not in checkpoint,'Invalid checkpoint name')
    r,h=read(ev/checkpoint);require(r['state']=='OMNIVISION_EVIDENCE_CHECKPOINT_PASSED','Invalid checkpoint')
    for k in GATES:require(r.get(k) is False,'Unsafe gate '+k)
    manifest=r['reports'];require(len(manifest)==r['report_count']==19,'Incomplete evidence')
    for n,d in manifest.items():
        require(Path(n).name==n and '/' not in n and '\\' not in n,'Unsafe manifest path')
        require(read(ev/n)[1]==d,'Changed evidence '+n)
    tasks=plan(r['research_queue']);require(len(tasks)==9,'Unexpected queue coverage')
    require(read(ev/checkpoint)[1]==h,'Checkpoint changed')
    return dict(version=VERSION,state='RESEARCH_MISSIONS_PLANNED',checkpoint=checkpoint,checkpoint_sha256=h,verified_report_count=len(manifest),missions=tasks,additional_backlog=r['additional_gaps'],network_calls=0,research_executed=False,code_executed=False,external_disclosure_authorized=False,**{k:False for k in GATES})
class Tests(unittest.TestCase):
    def gap(self,key='CYP_SCHEMA'):
        return dict(id=key,state='UNKNOWN',auto_approval=False,research_status='PENDING',evidence_nodes=['n'],question='q',proposed_method='m',acceptance_criteria='a',blocks=['b'])
    def test_public(self):self.assertIsNotNone(plan([self.gap()])[0]['public_query_candidate'])
    def test_local(self):self.assertIsNone(plan([self.gap('UNITS_SCALE')])[0]['public_query_candidate'])
    def test_unknown(self):self.assertEqual(plan([self.gap('NEW')])[0]['route'],'MANUAL_TRIAGE_REQUIRED')
    def test_duplicate(self):self.assertRaises(ValueError,plan,[self.gap(),self.gap()])
    def test_approval(self):self.assertRaises(ValueError,plan,[dict(self.gap(),auto_approval=True)])
    def test_no_evidence(self):self.assertRaises(ValueError,plan,[dict(self.gap(),evidence_nodes=[])])
    def test_private(self):self.assertNotIn('secret',plan([dict(self.gap(),question='secret')])[0]['public_query_candidate'])
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');p.add_argument('--checkpoint',default='rc49_omnivision_20261202-005243-309151.json');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    try:
        r=run(a.root,a.checkpoint);target=a.root/'learning/evaluations'/f'rc50_research_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
        with target.open('x',encoding='utf-8') as f:json.dump(r,f,indent=2,allow_nan=False)
        for m in r['missions']:print(m['id'],m['route'])
        print('STATE:',r['state']);print('MISSIONS:',len(r['missions']));print('REPORT:',target)
    except Exception as e:raise SystemExit('BLOCKED: '+str(e))
if __name__=='__main__':main()
