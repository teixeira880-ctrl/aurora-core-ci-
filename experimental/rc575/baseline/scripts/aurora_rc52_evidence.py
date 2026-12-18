"""Offline bibliographic triage; never promotes metadata to verified claims."""
import argparse, datetime, json, re, unittest
from pathlib import Path
from aurora_rc50_research import read, require, GATES
from aurora_rc51_explorer import QUERIES

GROUPS = {
 'CYP_SCHEMA': [r'\bcype\b', r'\bifc\b', r'\b(export|interoperability|schema)\w*\b'],
 'ROOM_TOPOLOGY': [r'\b(room|floor plan|floorplan)\w*\b', r'\b(boundar|polygon|topolog|graph)\w*\b', r'\b(detect|reconstruct|extract|segment)\w*\b']
}
DOI = re.compile(r'10\.\d{4,9}/[^\s\x00-\x1f]+', re.I)

def triage(report):
    require(report.get('state')=='PUBLIC_METADATA_RETRIEVED','Online report required')
    for key in (*GATES,'external_project_data_sent','research_claims_verified','code_executed'):
        require(report.get(key) is False,'Unsafe gate: '+key)
    rows=report['results']
    require(len(rows)==2 and {r['mission_id'] for r in rows}==set(QUERIES),'Unexpected missions')
    results=[]
    for row in rows:
        k=row['mission_id']; require(row['public_query']==QUERIES[k] and row['provider']=='Crossref' and row['state']=='METADATA_RETRIEVED','Invalid provenance')
        require(re.fullmatch('[a-f0-9]{64}',row.get('response_sha256','')) is not None,'Missing response hash')
        require(isinstance(row['items'],list) and len(row['items'])<=5,'Item limit')
        seen=set(); items=[]
        for item in row['items']:
            require(item.get('full_text_read') is False and item.get('claim_verified') is False and item.get('state')=='UNVERIFIED_METADATA_CANDIDATE','Unsafe item')
            doi=item['doi']; title=item['title']; require(isinstance(doi,str) and len(doi)<=512 and DOI.fullmatch(doi) is not None,'Invalid DOI')
            require(isinstance(title,str) and 0<len(title)<=2000,'Invalid title')
            if doi.casefold() in seen:continue
            seen.add(doi.casefold())
            hits=[i+1 for i,p in enumerate(GROUPS[k]) if re.search(p,title,re.I)]
            items.append(dict(doi=doi,title=title,matched_groups=hits,lexical_score=len(hits),priority='TITLE_MATCH_CANDIDATE' if len(hits)>=2 else 'WEAK_OR_UNCLEAR_TITLE_MATCH',full_text_read=False,claim_verified=False,independence_verified=False))
        items.sort(key=lambda x:(-x['lexical_score'],x['doi'].casefold()))
        results.append(dict(mission_id=k,items=items,state='FULL_TEXT_AND_METHOD_REVIEW_REQUIRED'))
    return dict(version='0.9.0-rc5.2-evidence-triage-lab',state='METADATA_TRIAGE_COMPLETED',results=results,unique_dois=len({i['doi'].casefold() for r in results for i in r['items']}),claims_verified=0,missions_resolved=0,network_calls=0,**{k:False for k in GATES})

class Tests(unittest.TestCase):
    def fixture(self):
        return dict(state='PUBLIC_METADATA_RETRIEVED',results=[dict(mission_id=k,public_query=q,provider='Crossref',state='METADATA_RETRIEVED',response_sha256='a'*64,items=[dict(doi='10.1234/example',title='Room boundary detection from floor plans',state='UNVERIFIED_METADATA_CANDIDATE',full_text_read=False,claim_verified=False)]) for k,q in QUERIES.items()],**{k:False for k in (*GATES,'external_project_data_sent','research_claims_verified','code_executed')})
    def test_match(self):self.assertEqual(triage(self.fixture())['results'][1]['items'][0]['lexical_score'],3)
    def test_weak(self):self.assertEqual(triage(self.fixture())['results'][0]['items'][0]['lexical_score'],0)
    def test_duplicate(self):
        r=self.fixture();r['results'][0]['items']*=2;self.assertEqual(len(triage(r)['results'][0]['items']),1)
    def test_gate(self):self.assertRaises(ValueError,triage,dict(self.fixture(),production_ready=True))
    def test_preview(self):self.assertRaises(ValueError,triage,dict(self.fixture(),state='PUBLIC_RESEARCH_PREVIEW'))
    def test_claim(self):
        r=self.fixture();r['results'][0]['items'][0]['claim_verified']=True;self.assertRaises(ValueError,triage,r)
    def test_doi(self):
        r=self.fixture();r['results'][0]['items'][0]['doi']='bad';self.assertRaises(ValueError,triage,r)
    def test_no_promotion(self):self.assertEqual(triage(self.fixture())['claims_verified'],0)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path);p.add_argument('--test',action='store_true');a=p.parse_args()
    if not unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Tests)).wasSuccessful():raise SystemExit(1)
    if a.test:return
    if not a.root:p.error('--root required')
    ev=a.root/'learning/evaluations';source=ev/'rc51_explorer_20261202-005543-389715.json';r,h=read(source);result=triage(r);require(read(source)[1]==h,'Source changed');result.update(source_report=source.name,source_sha256=h)
    target=ev/f'rc52_evidence_{datetime.datetime.now():%Y%m%d-%H%M%S-%f}.json'
    with target.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,allow_nan=False)
    for row in result['results']:
        print(row['mission_id'])
        for i in row['items']:print(' ',i['lexical_score'],i['doi'],ascii(i['title']))
    print('STATE:',result['state']);print('UNIQUE DOIS:',result['unique_dois']);print('CLAIMS VERIFIED: 0');print('REPORT:',target)
if __name__=='__main__':main()
