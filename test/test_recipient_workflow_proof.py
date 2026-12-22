"""Execute the existing workflow's real inline proof verifier with a synthetic Actions API."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

HERE=Path(__file__).resolve().parents[1]
W=(HERE/'.github/workflows/cannainsider-publish.yml').read_text()
REPO='dusandvorak-byte/ai-advocate-evidence-lab'
COMMIT=re.compile('[a-f0-9]{40}')
def sha(raw):return hashlib.sha256(raw).hexdigest()

def embedded(marker):
    i=W.index(marker)
    start=W.rfind("python3 - <<'PYCODE'\n",0,i)+len("python3 - <<'PYCODE'\n")
    end=W.index('\n          PYCODE',i)
    return '\n'.join(line[10:] for line in W[start:end].splitlines())

class WorkflowProof(unittest.TestCase):
    def execute(self, *, field=None, producer=None, wrong_artifact=False, wrong_zip=False,
                wrong_inner=False, extra_member=False, wrong_registry=False, wrong_ref=False):
        auth='a'*40; source='b'*40; target='c'*40; prior='d'*40
        worker='12345678-4321-4321-4321-123456789012'
        cap=json.dumps({'source_sha':source}).encode()
        snapshot='1'*64; registry='2'*64; module='3'*64
        proof=dict(status='recipient_dry_run_verified',run_id=123,run_attempt=2,authorization_sha=auth,
                   source_sha=source,capsule_sha256=sha(cap),target_revision=target,prior_receipt_run=345,
                   prior_revision=prior,prior_worker_version=worker,prior_snapshot_sha256=snapshot,
                   registry_sha256=registry,prior_runtime_module_sha256=module,context_sha256='4'*64,
                   manifest_sha256='5'*64)
        if field:proof.update(field)
        raw=json.dumps(proof).encode()
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as archive:
            archive.writestr('proof.json',raw)
            if extra_member:archive.writestr('unexpected.json',b'{}')
        archive=buf.getvalue()
        run=dict(id=123,run_attempt=2,path='.github/workflows/cannainsider-publish.yml',
                 status='completed',conclusion='success',head_branch='main',event='workflow_dispatch',
                 head_sha=auth,repository={'full_name':REPO},head_repository={'full_name':REPO})
        if producer:run.update(producer)
        item=dict(id=456,size_in_bytes=len(archive),expired=False,digest='sha256:'+sha(archive),
                  name='cannainsider-recipient-dry-run-123-2')
        if wrong_artifact:item['name']='cannainsider-recipient-dry-run-123-1'
        def api(path,raw=False):
            return {'actions/runs/123/attempts/2':run,
                    'actions/runs/123/artifacts?per_page=100':{'total_count':1,'artifacts':[item]},
                    'actions/artifacts/456/zip':archive[:-1]+b'x' if wrong_zip else archive}[path]
        fake=SimpleNamespace(api=api,REPO=REPO,COMMIT=COMMIT,direct_revision=lambda auth: prior if wrong_ref else target,
                             capsule_contract=SimpleNamespace(unique=dict))
        def fake_loader(_module):
            pass
        fake_spec=SimpleNamespace(loader=SimpleNamespace(exec_module=fake_loader))
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);out=p/'outputs'
            (p/'capsule.json').write_bytes(cap)
            (p/'plan.json').write_text(json.dumps(dict(runtime_revision=prior,runtime_version=worker,
                runtime_snapshot_sha256=snapshot,registry_sha256='0'*64 if wrong_registry else registry,
                prior_runtime_module_sha256=module)))
            env=dict(PROOF_RUN='123',PROOF_ATTEMPT='2',PROOF_ARTIFACT='456',AUTH_SHA=auth,GITHUB_SHA=auth,
                     GITHUB_REPOSITORY=REPO,METADATA_PRIOR_RECEIPT='345',RUNNER_TEMP=td,GITHUB_OUTPUT=str(out),
                     PROOF_ZIP_SHA=sha(archive),PROOF_INNER_SHA='f'*64 if wrong_inner else sha(raw))
            with patch.dict(os.environ,env,clear=True),patch('importlib.util.spec_from_file_location',return_value=fake_spec),patch('importlib.util.module_from_spec',return_value=fake):
                exec(compile(embedded("dry-run producer identity differs"),'<workflow proof>','exec'),{})
            return out.read_text()

    def test_exact_good_proof(self):
        self.assertIn("proven_context_sha256="+'4'*64,self.execute())

    def test_rejects_producer_artifact_and_integrity_drift(self):
        for case in [dict(producer={'conclusion':'failure'}),dict(producer={'head_sha':'0'*40}),
                     dict(producer={'run_attempt':1}),dict(wrong_artifact=True),dict(wrong_zip=True),
                     dict(wrong_inner=True),dict(extra_member=True)]:
            with self.subTest(case=case),self.assertRaises(ValueError):self.execute(**case)

    def test_rejects_source_target_snapshot_or_scope_drift(self):
        for case in [dict(field={'source_sha':'0'*40}),dict(field={'target_revision':'0'*40}),
                     dict(field={'capsule_sha256':'0'*64}),dict(field={'prior_receipt_run':340}),
                     dict(field={'prior_worker_version':'foreign'}),dict(field={'prior_snapshot_sha256':'0'*64}),
                     dict(field={'prior_runtime_module_sha256':'0'*64}),dict(wrong_registry=True),dict(wrong_ref=True)]:
            with self.subTest(case=case),self.assertRaises(ValueError):self.execute(**case)

    def test_proof_gate_before_upload_and_isolated_git(self):
        self.assertIn('test "$context_sha" = "$PROVEN_RECIPIENT_CONTEXT"\n          python3',W)
        self.assertIn('if [[ "$RECIPIENT_DRY_RUN" == true && "$RECIPIENT_APPLY" != true ]]; then\n              CANNAINSIDER_RECIPIENT_GIT_WRITE=',W)
        self.assertIn('(false && github.event_name',W)
        self.assertIn('/recipient-read-only/proof.json',W)
        self.assertNotIn('/recipient-read-only/context.json',W)
        self.assertIn('if: github.event_name == \'pull_request\' || inputs.operation == \'recipient_metadata_only\'',W)

if __name__=='__main__':unittest.main()
