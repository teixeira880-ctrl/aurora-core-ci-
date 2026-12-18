import json
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch

LAB=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(LAB))
import lab
from client import prepare, validate_upload
from engine_bridge import dispatch
from train import checkpoint_context, validate_resume


class LabTests(unittest.TestCase):
    def test_commercial_provider_execution_blocked_before_imports(self):
        from train import run
        with self.assertRaises(PermissionError):
            run('/nonexistent','/never-created','blocked-test')

    def test_splits_and_manifest_reproducible(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=lab.generate(Path(tmp)/'a'); b=lab.generate(Path(tmp)/'b')
            self.assertEqual(a,b)
            self.assertEqual(a['counts'],{'train':200,'dev':24,'test':12})

    def test_geometry_leakage_refused(self):
        row={'id':'a','prompt':'one','group':'g'}
        with self.assertRaises(ValueError):
            lab.validate_splits([row],[dict(row,id='b',prompt='two')])

    def test_quota_unknown_stale_and_future_refused(self):
        now=datetime.now(timezone.utc)
        for at,hours in ((now-timedelta(hours=2),30),(now+timedelta(seconds=5),30),(now,0.5)):
            with self.subTest(at=at,hours=hours),self.assertRaises(ValueError):
                lab.quota_check({'observed_at':at.isoformat(),'gpu_hours_remaining':hours},0.75,now)

    def test_quota_fresh(self):
        now=datetime.now(timezone.utc)
        self.assertTrue(lab.quota_check({'observed_at':now.isoformat(),'gpu_hours_remaining':1.1},0.75,now))

    def test_quota_nan(self):
        with tempfile.TemporaryDirectory() as tmp,self.assertRaises(ValueError):
            lab.quota_record(Path(tmp)/'q.json',float('nan'),0)

    def test_judge_strict(self):
        expected=lab.call('317.5','22','8')
        self.assertTrue(lab.score(json.dumps(expected),expected))
        for bad in ('answer: '+json.dumps(expected), '{}', 'null', '[]',
                    json.dumps(lab.call('317.5','22','9')),
                    json.dumps({'operation':'concrete_volume','arguments':dict(expected['arguments'],area_m2='NaN')})):
            self.assertFalse(lab.score(bad,expected))

    def test_judge_requires_exact_abstention(self):
        expected=lab.abstain('missing_scale')
        self.assertTrue(lab.score(json.dumps(expected),expected))
        self.assertFalse(lab.score(json.dumps(lab.abstain('missing_dimensions')),expected))

    def test_existing_engine_independent_fraction_oracle(self):
        # Cross product independent of training labels. Fraction oracle never calls the engine.
        count=0
        for a in ('1','12.75','240','317.5'):
            for t in ('0.5','18','22'):
                for e in ('0','7','8.5'):
                    actual=dispatch(lab.call(a,t,e))
                    expected=Fraction(a)*Fraction(t)/100*(1+Fraction(e)/100)
                    self.assertEqual(Fraction(actual['total_volume_m3']),expected)
                    self.assertFalse(actual['llm_required']); count+=1
        self.assertEqual(count,36)

    def test_engine_rejects_bad_requests(self):
        for request in (lab.call('-1','10'),lab.call('1','0'),lab.call('NaN','10'),
                        lab.call('1','10','-1'),{'operation':'eval','arguments':{}},
                        {'operation':'concrete_volume','arguments':{'area_m2':True}}):
            with self.subTest(request=request),self.assertRaises((ValueError,ArithmeticError)):
                dispatch(request)

    def test_notebook_all_cells_compile_and_no_engine_uploaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=lab.build_notebook(tmp)
            nb=json.loads(path.read_text())
            for cell in nb['cells']:
                if cell['cell_type']=='code': compile(''.join(cell['source']),'<notebook>','exec')
            text=path.read_text()
            for forbidden in ('github_pat_', 'ghp_', 'server/compute.py', 'engine_bridge.py', 'kaggle.json'):
                self.assertNotIn(forbidden,text)

    def test_upload_enforces_private_and_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); q=root/'quota.json'; lab.quota_record(q,2,0)
            dest=root/'upload'; prepare('testowner',q,dest)
            self.assertTrue(validate_upload(dest,'testowner')['is_private'])
            meta=json.loads((dest/'kernel-metadata.json').read_text()); meta['is_private']=False
            lab.write_json(dest/'kernel-metadata.json',meta)
            with self.assertRaises(ValueError): validate_upload(dest,'testowner')
            meta['is_private']=True; lab.write_json(dest/'kernel-metadata.json',meta)
            (dest/'client-data.csv').write_text('must not leave host')
            with self.assertRaises(ValueError): validate_upload(dest,'testowner')

    def make_export(self,root):
        root.mkdir()
        lab.write_json(root/'adapter_config.json',{'base_model_name_or_path':'Qwen/Qwen3-4B','peft_type':'LORA'})
        (root/'adapter_model.safetensors').write_bytes(b'integrity fixture, not real model weights')
        lab.write_json(root/'run.json',{'inference':'test fixture'})
        lab.write_json(root/'evaluation.json',{'inference':'test fixture'})
        names=['adapter_config.json','adapter_model.safetensors','run.json','evaluation.json']
        lab.write_json(root/'export-manifest.json',{'files':{n:lab.sha(root/n) for n in names}})

    def test_export_staged_never_activated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_export(root/'source')
            result=lab.import_adapter(root/'source',root/'candidate')
            self.assertFalse(result['activated'])
            with self.assertRaises(ValueError): lab.import_adapter(root/'source',root/'candidate')

    def test_export_corruption_and_traversal_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.make_export(root/'source')
            (root/'source'/'adapter_model.safetensors').write_bytes(b'changed')
            with self.assertRaises(ValueError): lab.import_adapter(root/'source',root/'candidate')
            lab.write_json(root/'source'/'export-manifest.json',{'files':{'../escape':'x'}})
            with self.assertRaises(ValueError): lab.import_adapter(root/'source',root/'candidate')

    def test_checkpoint_recovery_integrity_and_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); checkpoint=root/'checkpoints'/'checkpoint-5'; checkpoint.mkdir(parents=True)
            context=checkpoint_context({'max_steps':20},'f'*40,{'train':'sha'})
            lab.write_json(root/'run.json',{'context':context})
            for name in ('trainer_state.json','optimizer.pt','scheduler.pt','adapter_model.safetensors'):
                (checkpoint/name).write_bytes(b'trusted unit fixture; never deserialized')
            lab.write_json(checkpoint/'checkpoint-integrity.json',{p.name:lab.sha(p) for p in checkpoint.iterdir()})
            self.assertEqual(validate_resume(root,context),checkpoint)
            with self.assertRaises(ValueError): validate_resume(root,dict(context,model_revision='0'*40))
            (checkpoint/'optimizer.pt').write_bytes(b'corrupt')
            with self.assertRaises(ValueError): validate_resume(root,context)


if __name__=='__main__': unittest.main()
