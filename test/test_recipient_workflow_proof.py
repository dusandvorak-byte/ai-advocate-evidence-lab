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
        git_gate=W.split("  create-public-revision:",1)[1].split("\n    runs-on:",1)[0]
        apply_gate=W.split("  production:",1)[1].split("\n    runs-on:",1)[0]
        for gate in (git_gate,apply_gate):
            self.assertIn("inputs.recipient_apply",gate)
            self.assertIn("needs.verify-release.outputs.proven_context_sha256 != ''",gate)
            self.assertIn("needs.verify-release.outputs.proven_revision != ''",gate)
        self.assertIn("needs.verify-release.outputs.proven_revision == needs.create-public-revision.outputs.public_revision",apply_gate)
        self.assertIn('/recipient-read-only/proof.json',W)
        self.assertNotIn('/recipient-read-only/context.json',W)
        self.assertIn('if: github.event_name == \'pull_request\' || inputs.operation == \'recipient_metadata_only\'',W)


class RecipientRecovery(unittest.TestCase):
    def execute(self, *, change=None, op="recover", original=None, dry_run=None, proof_change=None, prepared=False, nonrecipient=False):
        auth='a'*40; source='b'*40; old='c'*40; target='d'*40; ref='e'*40
        worker='12345678-4321-4321-4321-123456789012'
        capsule=json.dumps(dict(recipient_corrections=[{}],source_sha=source,prior_release_sha=old,prior_worker_version=worker)).encode()
        if nonrecipient:
            capsule=json.dumps(dict(documents=[{}],source_sha=source)).encode()
        attempt=json.dumps(dict(target_sha=target,authorization_sha=auth,source_sha=source,prior_release_sha=old,
                            prior_version=worker,capsule_sha256=sha(capsule),manifest_sha256='1'*64)).encode()
        context=dict(mode='recipient_metadata_only',status='recipient_inactive_prepared',run_id=123,run_attempt=2,
                     prior_manifest_ref=ref,attempt_sha256=sha(attempt),recipient_context_sha256='2'*64,
                     prior_snapshot_sha256='3'*64,prior_receipt_run=345)
        if change:context.update(change)
        inner=dict(status='recipient_dry_run_verified',authorization_sha=auth,source_sha=source,target_revision=target,
                   capsule_sha256=sha(capsule),context_sha256='2'*64,prior_receipt_run=345,prior_snapshot_sha256='3'*64,
                   prior_worker_version=worker,prior_revision=old,run_id=456,run_attempt=1,manifest_sha256='1'*64,
                   registry_sha256='4'*64,prior_runtime_module_sha256='5'*64)
        if dry_run:inner.update(dry_run)
        inner=json.dumps(inner).encode()
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as archive:archive.writestr('proof.json',inner)
        b=b.getvalue()
        binding=dict(authorization_sha=auth,target_revision=target,capsule_sha256=sha(capsule),context_sha256='2'*64,
                     run_id=123,run_attempt=2,dry_run_id=456,dry_run_attempt=1,dry_run_artifact_id=789,
                     dry_run_zip_sha256=sha(b),dry_run_inner_sha256=sha(inner))
        if proof_change:binding.update(proof_change)
        old_run=dict(status='completed',event='workflow_dispatch',id=123,run_attempt=2)
        old_run['conclusion']='failure'
        if original:old_run.update(original)
        proof_run=dict(status='completed',event='workflow_dispatch',id=456,run_attempt=1,conclusion='success',
                       head_sha=auth,head_branch='main',path='.github/workflows/cannainsider-publish.yml',
                       repository={'full_name':REPO},head_repository={'full_name':REPO})
        item=dict(id=789,name='cannainsider-recipient-dry-run-456-1',expired=False,size_in_bytes=len(b),digest='sha256:'+sha(b))
        def api(path,raw=False):
            return {'actions/runs/123/attempts/2':old_run,'actions/runs/456/attempts/1':proof_run,
                    'actions/runs/456/artifacts?per_page=100':{'artifacts':[item],'total_count':1},
                    'actions/artifacts/789/zip':b}[path]
        def artifact(run,name,filename,limit):
            self.assertEqual(run,123)
            records={('cannainsider-activation-context-123-2','activation-context.json'):context,
                     ('cannainsider-recipient-apply-proof-123-2','recipient-apply-proof.json'):binding}
            return json.dumps(records[name,filename]).encode()
        def require(ok,message):
            if not ok:raise ValueError(message)
        fake=SimpleNamespace(sync=SimpleNamespace(api=api,REPO=REPO,SHA=re.compile('[a-f0-9]{64}'),COMMIT=COMMIT,
                              trusted_artifact=artifact,capsule_contract=SimpleNamespace(unique=dict,validate_attempt=lambda x:x)),
                             recovery_context_name=lambda r,a:f'cannainsider-activation-context-{r}-{a}',
                             trusted_attempt=lambda r,a,h:attempt,
                             load=lambda path:json.loads(Path(path).read_bytes()),require=require)
        spec=SimpleNamespace(loader=SimpleNamespace(exec_module=lambda m:None))
        marker=W.index("original recipient apply attempt is not complete and exact")
        delimiter="python3 - <<'PY'\n"
        start=W.rfind(delimiter,0,marker)+len(delimiter)
        end=W.index('\n          PY\n',marker)
        body=compile('\n'.join(line[10:] for line in W[start:end].splitlines()),'<recipient recovery>','exec')
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'out'
            (Path(td)/'capsule.json').write_bytes(capsule)
            env=dict(RECIPIENT_RESUME_PREPARED='true' if prepared else 'false',RECOVERY_OPERATION=op,ORIGINAL_RUN='123',ORIGINAL_ATTEMPT='2',AUTH_SHA=auth,RUNNER_TEMP=td,
                     GITHUB_OUTPUT=str(out))
            with patch.dict(os.environ,env,clear=True),patch('importlib.util.spec_from_file_location',return_value=spec),patch('importlib.util.module_from_spec',return_value=fake):
                with self.assertRaises(SystemExit) as exc:
                    exec(body,{})
                self.assertEqual(exc.exception.code,0)
            return out.read_text()

    def test_exact_same_attempt_and_proof_bind_target(self):
        self.assertIn('target='+'d'*40,self.execute())

    def test_rejects_alternate_or_tampered_recovery(self):
        for case in [dict(op='resume'),dict(op='reconcile_active'),dict(original={'status':'in_progress'}),
                     dict(change={'run_attempt':1}),dict(change={'recipient_context_sha256':'0'*64}),
                     dict(change={'attempt_sha256':'0'*64}),dict(dry_run={'prior_snapshot_sha256':'0'*64}),
                     dict(proof_change={'dry_run_inner_sha256':'0'*64}),dict(proof_change={'dry_run_zip_sha256':'0'*64})]:
            with self.subTest(case=case),self.assertRaises(ValueError):self.execute(**case)

    def test_prepared_resume_output_only_for_exact_failed_recipient_apply(self):
        self.assertIn('recipient_resume_prepared=true',self.execute(prepared=True))
        self.assertNotIn('recipient_resume_prepared=',self.execute())
        for case in [dict(nonrecipient=True),dict(op='resume'),dict(op='reconcile_active'),
                     dict(op='publish'),dict(original={'conclusion':'success'}),
                     dict(original={'status':'in_progress'}),dict(original={'conclusion':'skipped'}),
                     dict(original={'run_attempt':1})]:
            with self.subTest(case=case),self.assertRaises(ValueError):self.execute(prepared=True,**case)

    def test_dispatch_adds_flag_only_after_protected_prepare(self):
        s=W.split('  recover-production:',1)[1]
        self.assertIn('VERIFIED_RECIPIENT_RESUME_PREPARED: ${{ steps.prepare.outputs.recipient_resume_prepared }}',s)
        self.assertIn('test "$RECOVERY_OPERATION" = recover\n            test "$VERIFIED_RECIPIENT_RESUME_PREPARED" = true\n            resume_args=(--recipient-resume-prepared)',s)
        self.assertIn('|| "$RECIPIENT_RESUME_PREPARED" == true ]]; then test "$status" = published',s)
        self.assertIn("if: inputs.recipient_resume_prepared && inputs.operation != 'recover'",W)

    def test_recovery_binds_apply_proof_before_first_write(self):
        self.assertLess(W.index('Retain sealed apply binding before any provider write'),W.index('Prepare exact metadata-only Worker'))
        self.assertIn('--recover "${resume_args[@]}"',W)
        self.assertNotIn('--stage-r2',W.split('  recover-production:',1)[1])

if __name__=='__main__':unittest.main()
