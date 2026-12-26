"""Exact normal document authorization reads; no network or publication."""
import importlib.util
import json
from pathlib import Path
import unittest
import threading
import tempfile
import sys
from unittest.mock import patch
spec=importlib.util.spec_from_file_location('public_sync',Path(__file__).with_name('sync-public-mirrors.py'))
sync=importlib.util.module_from_spec(spec);spec.loader.exec_module(sync)
A='a'*40; S='b'*40; B='c'*40
CAP={'source_sha':S,'documents':[{'id':'doc-synthetic'}]}
RAW=json.dumps(CAP).encode()
class TestPhase(unittest.TestCase):
 def setUp(self):
  self.head=A
  self.calls=[]
  def api(path,raw=False):
   self.calls.append((path,raw))
   if path=='git/ref/heads/main':return {'object':{'sha':self.head}}
   if path=='contents/'+sync.AUTH_PATH+'?ref='+A:return b'auth exact'
   if path=='contents/'+sync.CAPSULE_PATH+'?ref='+A:return RAW
   if path=='git/commits/'+A:return {'parents':[{'sha':S}]}
   if path=='git/commits/'+S:return {'parents':[{'sha':B}]}
   if path=='compare/'+S+'...'+A:return {'status':'ahead','total_commits':1,'files':[{'filename':sync.AUTH_PATH,'status':'modified'},{'filename':sync.CAPSULE_PATH,'status':'modified'}]}
   if path=='compare/'+B+'...'+S:return {'status':'ahead','total_commits':1,'files':[{'filename':sync.SOURCE_PREFIX+'synthetic.pdf','status':'added'}]}
   raise AssertionError(path)
  self.api=patch.object(sync,'api',side_effect=api);self.api.start();self.addCleanup(self.api.stop)
  self.ver=patch.object(sync.capsule_contract,'verify_capsule',return_value=CAP);self.verify=self.ver.start();self.addCleanup(self.ver.stop)
 def call(self,reads=None,phase='sync-stage',raw=RAW,**kw):
  return sync.direct_authorization(A,raw,immutable_reads=reads,phase=phase,**kw)
 def test_exact_reuse_reruns_authorization_and_fresh_main(self):
  self.assertEqual(self.call(),(CAP,b'auth exact'));self.assertEqual(self.call(),(CAP,b'auth exact'))
  baseline=len(self.calls);self.calls.clear();self.verify.reset_mock()
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW)
  self.assertEqual(self.call(m),self.call(m))
  self.assertEqual(baseline,14);self.assertEqual(len(self.calls),8)
  self.assertEqual(sum(p=='git/ref/heads/main' for p,_ in self.calls),2)
  self.assertEqual(self.verify.call_count,2)
 def test_fresh_moved_main_rejected_even_memo_hit(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m);self.head=B
  with self.assertRaisesRegex(Exception,'not current protected main'):self.call(m)
 def test_cross_phase_rejected(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  with self.assertRaisesRegex(Exception,'cross phase'):self.call(m,'activate-commit')
 def test_changed_capsule_rejected(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  with self.assertRaisesRegex(Exception,'cross phase'):self.call(m,raw=RAW+b' ')
 def test_recovery_rejected(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW)
  with self.assertRaisesRegex(Exception,'normal same-head'):self.call(m,recovery_head=A)
 def test_new_phase_fresh_reads(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  m2=sync._normal_document_authorization_reads('activate-prepare',A,RAW);self.call(m2,'activate-prepare')
  self.assertEqual(len(self.calls),14)
 def test_memo_not_for_mutable_api(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW)
  for key in [('api','git/ref/heads/main'),('api','compare/main...'+A),('raw',sync.AUTH_PATH,'main')]:
   with self.assertRaisesRegex(Exception,'nonimmutable'):m.read(key,lambda:None)
 def test_direct_inputs_entrypoint(self):
  rawcap=json.dumps({**CAP,'prior_release_sha':B,'documents':[{'id':'doc-synthetic','pdf':'documents/synthetic.pdf'}]}).encode()
  # exact phase memo must be used with the same source/capsule. Exercise real direct_inputs, mock read-only transport and plan payload.
  with patch.object(sync,"raw",side_effect=lambda path,commit: rawcap if path==sync.CAPSULE_PATH else b'auth exact'),patch.object(sync.capsule_contract,"verify_capsule",return_value=json.loads(rawcap)),patch.object(sync,"receipt_for",return_value={"runtime_version":"version","target_sha":B}),patch.object(sync,"resolve_direct_anchor",side_effect=lambda r,*_:r),patch.object(sync,"release_tree",side_effect=lambda commit:{sync.SOURCE_PREFIX+"data/documents-2026.json":{},sync.SOURCE_PREFIX+"documents/synthetic.pdf":{}} if commit==S else {}),patch.object(sync,"git_blob",return_value=b'{"documents":[]}'),patch.object(sync,"direct_plan",return_value=("nothing_new",{"documents":[]})):
   m=sync._normal_document_authorization_reads('sync-plan',A,rawcap)
   sync.direct_authorization(A,rawcap,immutable_reads=m,phase='sync-plan')
   result=sync.direct_inputs(A,rawcap,11,validated_snapshot=("version",{"documents":[]},{"documents":[]}),immutable_reads=m,phase='sync-plan')
   self.assertEqual(result[3],"nothing_new");self.assertEqual(m.calls,2)
   self.assertEqual(sum(p=='git/ref/heads/main' for p,_ in self.calls),2)
 def test_parallel_pair_is_fresh_and_both_complete(self):
  barrier=threading.Barrier(2);seen=[]
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  evidence=sync._ReceiptEvidence(11,("workflow",A,1,"push"),b'{"runtime_version":"version"}')
  def receipt(r,evidence=False):
   self.assertEqual((r,evidence),(11,True));barrier.wait(2);seen.append("receipt");return proof
  proof=evidence
  def live():
   barrier.wait(2);seen.append("live");return ("version",{"documents":[]},{"documents":[]})
  with patch.object(sync,"receipt_for",side_effect=receipt),patch.object(sync,"live_registry",side_effect=live):
   actual=sync.fresh_phase_receipt_and_live(11,m,"sync-stage")
  self.assertCountEqual(seen,["receipt","live"])
  self.assertEqual(actual,(proof,("version",{"documents":[]},{"documents":[]})))
  version,c,u=actual[1]
  self.assertEqual(sync.resolve_direct_anchor(json.loads(actual[0].raw),version,c,u),{"runtime_version":"version"})
 def test_parallel_receipt_failure_completes_other_and_aborts(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  barrier=threading.Barrier(2);live_done=threading.Event()
  def receipt(*args,**kw):
   barrier.wait(2);raise ValueError("receipt digest mismatch")
  def live():
   barrier.wait(2);live_done.set();return ("version",{}, {})
  with patch.object(sync,"receipt_for",side_effect=receipt),patch.object(sync,"live_registry",side_effect=live):
   with self.assertRaisesRegex(Exception,"receipt digest mismatch"):
    sync.fresh_phase_receipt_and_live(11,m,"sync-stage")
  self.assertTrue(live_done.is_set())
 def test_parallel_live_failure_completes_receipt_and_aborts(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  barrier=threading.Barrier(2);receipt_done=threading.Event()
  def receipt(*args,**kw):
   barrier.wait(2);receipt_done.set();return sync._ReceiptEvidence(11,("workflow",A,1,"push"),b"{}")
  def live():
   barrier.wait(2);raise ValueError("apex/www disagree")
  with patch.object(sync,"receipt_for",side_effect=receipt),patch.object(sync,"live_registry",side_effect=live):
   with self.assertRaisesRegex(Exception,"apex/www disagree"):
    sync.fresh_phase_receipt_and_live(11,m,"sync-stage")
  self.assertTrue(receipt_done.is_set())
 def test_parallel_live_drift_rejected_by_existing_anchor(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW);self.call(m)
  proof=sync._ReceiptEvidence(11,("workflow",A,1,"push"),b'{"runtime_version":"old"}')
  with patch.object(sync,"receipt_for",return_value=proof),patch.object(sync,"live_registry",return_value=("new",{},{})):
   got,live=sync.fresh_phase_receipt_and_live(11,m,"sync-stage")
  with self.assertRaisesRegex(Exception,"not the active version"):
   sync.resolve_direct_anchor(json.loads(got.raw),*live)
 def test_real_sync_main_rejects_live_drift_before_output_or_mutation(self):
  with tempfile.TemporaryDirectory() as d:
   cap=Path(d)/"capsule.json";cap.write_bytes(RAW);output=Path(d)/"staged"
   proof=sync._ReceiptEvidence(11,("workflow",A,1,"push"),b'{"runtime_version":"old"}')
   argv=["sync-public-mirrors.py","--expected-public-revision",B,"--publication-run","12","--output",str(output),"--direct-capsule","--receipt-run","11","--authorization-ref",A,"--capsule",str(cap)]
   with patch.object(sys,"argv",argv),patch.object(sync,"direct_guard"),patch.object(sync,"receipt_for",return_value=proof) as receipt,patch.object(sync,"live_registry",return_value=("new",{},{})) as live,patch.object(sync,"stage_objects") as mutate:
    with self.assertRaisesRegex(Exception,"not the active version"):sync.main()
    receipt.assert_called_once_with(11,evidence=True);live.assert_called_once_with();mutate.assert_not_called()
   self.assertFalse(output.exists())
 def test_real_sync_main_rejects_wrong_receipt_run_before_output_or_mutation(self):
  with tempfile.TemporaryDirectory() as d:
   cap=Path(d)/"capsule.json";cap.write_bytes(RAW);output=Path(d)/"staged"
   proof=sync._ReceiptEvidence(12,("workflow",A,1,"push"),b'{"runtime_version":"version"}')
   argv=["sync-public-mirrors.py","--expected-public-revision",B,"--publication-run","13","--output",str(output),"--direct-capsule","--receipt-run","11","--authorization-ref",A,"--capsule",str(cap)]
   with patch.object(sys,"argv",argv),patch.object(sync,"direct_guard"),patch.object(sync,"receipt_for",return_value=proof) as receipt,patch.object(sync,"live_registry",return_value=("version",{},{})) as live,patch.object(sync,"stage_objects") as mutate,patch.object(sync,"prior_manifest_bytes") as manifest:
    with self.assertRaisesRegex(Exception,"parallel phase receipt evidence differs"):sync.main()
    receipt.assert_called_once_with(11,evidence=True);live.assert_called_once_with();mutate.assert_not_called();manifest.assert_not_called()
   self.assertFalse(output.exists())
 def test_parallel_cannot_cross_phase_or_precede_authorization(self):
  m=sync._normal_document_authorization_reads('sync-stage',A,RAW)
  with patch.object(sync,"receipt_for") as receipt,patch.object(sync,"live_registry") as live:
   with self.assertRaisesRegex(Exception,"current-phase"):
    sync.fresh_phase_receipt_and_live(11,m,"sync-stage")
   self.call(m)
   with self.assertRaisesRegex(Exception,"current-phase"):
    sync.fresh_phase_receipt_and_live(11,m,"activate-prepare")
   receipt.assert_not_called();live.assert_not_called()
 def test_not_web_or_metadata(self):
  for key in ('web_assets','recipient_corrections','date_corrections','archive_restoration_v1'):
   self.assertIsNone(sync._normal_document_authorization_reads('sync-stage',A,json.dumps({**CAP,key:{}}).encode()))
if __name__=='__main__':unittest.main()
