"""Detached activation tests; no provider/Git mutations."""
import json
from pathlib import Path
import unittest

import test_recipient_metadata_transaction as fixtures

activation=fixtures.mod("activation",Path(__file__).with_name("activate-public-mirror.py"))
tx=fixtures.tx
fmod=fixtures.fixture


class RecipientActivationTests(unittest.TestCase):
    def setUp(self):
        self.fx=fixtures.ContextManifestReadbackTest()
        self.fx.setUp()
        self.addCleanup(self.fx.doCleanups)

    def test_candidate_exact_retained_manifest_and_context(self):
        a=self.fx
        old_doc={k:v for k,v in a.doc.items() if k!="publication_origin"}
        manifest={"schema_version":1,"documents":[{"canonical":old_doc,"object_key":"unchanged","size":12}]}
        initial=a.context()
        target=tx.corrected_retained_manifest(fixtures.contract,a.cap,initial,a.target,manifest)
        expected=tx.encode(target)+b"\n"
        ctx=tx.encode({**initial,"manifest_sha256":tx.sha(expected)})
        args=(a.f.cap.read_bytes(),a.f.auth.read_bytes(),fmod.AUTH,fmod.TARGET,tx.encode(manifest))
        passed=activation.recipient_activation_candidate(ctx,tx.sha(ctx),*args)
        self.assertEqual(passed[2],expected)
        self.assertEqual(passed[3],a.target)
        self.assertEqual(passed[4],tx.sha(tx.encode(passed[3])+b"\0"+a.f.slalom))
        with self.assertRaises(Exception):
            activation.recipient_activation_candidate(ctx+b" ",tx.sha(ctx),*args)
        with self.assertRaises(Exception):
            activation.recipient_activation_candidate(ctx,tx.sha(ctx),*args[:-1],tx.encode({**manifest,"foreign":True}))

    def test_capture_is_read_only_and_rejects_mixed_host_and_raw_pointer(self):
        a=self.fx
        module=b"provider-proven exact code"
        digest=tx.sha(module)
        import base64
        old_doc={k:v for k,v in a.doc.items() if k!="publication_origin"}
        manifest=tx.encode({"documents":[{"canonical":old_doc,"object_key":"unchanged","size":12}]})
        receipt={**a.prior_receipt,"manifest_sha256":tx.sha(manifest),"runtime_module_sha256":digest}
        row=a.ops["d1_row"];calls=[]
        def query(sql):
            self.assertEqual(sql,activation.RECIPIENT_D1_READ)
            calls.append(sql)
            return [row]
        def public(host,path):
            outputs=(tx.encode(a.release),a.registry,a.f.canonical,tx.encode({"institutions":[{"id":"CZ-CAK"}]}))
            return outputs[activation.RECIPIENT_PUBLIC_PATHS.index(path)],fmod.ANCHOR
        args=dict(capsule_raw=a.f.cap.read_bytes(),authorization_raw=a.f.auth.read_bytes(),
                  authorization=fmod.AUTH,revision=fmod.TARGET,prior_receipt=receipt,prior_manifest_raw=manifest,
                  guard=lambda:None,active=lambda:fmod.ANCHOR,latest=lambda:fmod.ANCHOR,
                  details=lambda v:{"id":v,"main_module":"worker.mjs","modules":[{"name":"worker.mjs",
                     "content_type":"application/javascript+module","content_base64":base64.b64encode(module).decode()}]},
                  query=query,public=public)
        ctx,output=activation.capture_recipient_inputs(**args)
        self.assertEqual(len(calls),2)
        self.assertEqual(json.loads(ctx)["manifest_sha256"],tx.sha(output))
        self.assertEqual(json.loads(ctx)["prior_snapshot_sha256"],row["snapshot_sha256"])
        with self.assertRaises(Exception):
            activation.capture_recipient_inputs(**{**args,"public":lambda h,p:(public(h,p)[0],"foreign")})
        with self.assertRaises(Exception):
            activation.capture_recipient_inputs(**{**args,"query":lambda _: [{**row,"slalom_json":"{}"}]})

    def test_prepare_proves_unchanged_source_and_uploads_only_exact_module(self):
        from unittest.mock import patch
        import base64
        a=self.fx
        anchor=fmod.ANCHOR; successor="11234567-0123-0123-0123-0123456789ab"
        uploaded=[]; comparisons=[]
        prior_manifest=b"prior"; candidate=b"corrected"; overlay=b"retained editorial"
        bundle=lambda manifest,data: b"same application\0"+manifest+b"\0"+data
        old_module=bundle(prior_manifest,overlay)
        new_module=bundle(candidate,overlay)
        ctx={**a.context(),"prior_runtime_module_sha256":tx.sha(old_module),"manifest_sha256":tx.sha(candidate)}
        prior={**a.prior_receipt,"runtime_module_sha256":tx.sha(old_module),"code_commit":activation.sync.SLALOM_CODE,
               "editorial_overlay":{"verified":"fixture"}}
        def details(v):
            module=old_module if v==anchor else new_module
            return {"id":v,"main_module":"worker.mjs","assets":{"asset_manifest_sha256":"a"*64},
                    "modules":[{"name":"worker.mjs","content_type":"application/javascript+module",
                                "content_base64":base64.b64encode(module).decode()}]}
        def strict(*args,**kwargs):
            self.assertEqual(set(kwargs),{"configuration"})
            self.assertEqual(args[7],new_module)
            uploaded.append(successor)
            return successor
        kw=dict(code_commit=prior["code_commit"],build=bundle,active=lambda:anchor,
            latest=lambda:uploaded[-1] if uploaded else anchor,details=details,metadata=lambda v:{},
            configuration=lambda v:comparisons.append(v),upload=lambda *_:None,cfg={},bindings={},
            guard=lambda:None,git_reader=lambda *_:None)
        with patch.object(activation.editorial_payload,"retain_overlay_from_verified_receipt",return_value=overlay), patch.object(activation,"upload_strict_version",side_effect=strict):
            result=activation.prepare_recipient_inactive(ctx,a.cap,prior,prior_manifest,candidate,**kw)
            self.assertEqual(result,(successor,tx.sha(new_module),prior["editorial_overlay"]))
            uploaded.clear()
            with self.assertRaises(Exception):
                activation.prepare_recipient_inactive(ctx,a.cap,prior,prior_manifest,candidate,**{**kw,"build":lambda *_:b"not same code"})
            self.assertEqual(uploaded,[])

    def test_prepared_switch_rolls_back_exact_pair_after_failed_readback(self):
        a=self.fx
        old={"revision":fmod.OLD,"authorization_sha":"b"*40,"manifest_sha256":"a"*64,
             "snapshot_sha256":a.f.snapshot,"document_count":1}
        new={**old,"revision":fmod.TARGET,"snapshot_sha256":"1"*64}
        worker=["old"]; pointer=[old]; deploys=[]; calls=[]
        def sql(statement):
            calls.append(statement)
            pointer[0]=new if pointer[0]==old else old
        def deploy(version):
            worker[0]=version
            deploys.append(version)
        options=dict(prior_worker="old",target_worker="new",prior=old,target=new,
            active=lambda:worker[0],latest=lambda:"new",pointer=lambda:pointer[0],query=sql,
            deploy=deploy,guard=lambda:None,rollback_readback=lambda:deploys.append("verified"))
        def fail():raise ValueError("readback changed")
        with self.assertRaisesRegex(ValueError,"readback changed"):
            activation.commit_recipient_prepared(**options,readback=fail)
        self.assertEqual(deploys,["new","old","verified"])
        self.assertEqual(pointer,[old]); self.assertEqual(len(calls),2)
        deploys.clear();calls.clear()
        self.assertEqual(activation.commit_recipient_prepared(**options,readback=lambda:"verified"),"verified")
        self.assertEqual(deploys,["new"]);self.assertEqual(len(calls),1)
        self.assertEqual(activation.commit_recipient_prepared(**options,readback=lambda:"verified"),"verified")
        self.assertEqual(deploys,["new"]);self.assertEqual(len(calls),1)

    def test_durable_switch_rejects_replayed_attempt_and_locally_modified_context(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import os
        a=self.fx
        ctx=tx.encode(a.context())
        new="11234567-0123-0123-0123-0123456789ab"
        con=activation.sync.capsule_contract
        attempt=con.make_attempt(a.cap,fmod.TARGET,fmod.AUTH,a.f.cap.read_bytes(),b"manifest",b"config",new)
        attempt_raw=con.attempt_bytes(attempt)
        state={"status":"recipient_inactive_prepared","mode":"recipient_metadata_only","run_id":301,"run_attempt":2,
               "recipient_context_sha256":tx.sha(ctx),"attempt_sha256":tx.sha(attempt_raw),"prior_receipt_run":345,
               "prior_snapshot_sha256":"a"*64,"target_snapshot_sha256":"b"*64,"runtime_module_sha256":"6"*64,
               "code_commit":"fixture","editorial_overlay":{},"prior_slalom":{},"prior_d1_identity":{},
               "prior_manifest_ref":"fixture","prior_public_canonical_json":"{}", "prior_public_canonical_sha256":tx.sha(b"{}"),
               "prior_registry_sha256":"a"*64,"institution_ids":[]}
        args=SimpleNamespace(attempt_run=301,attempt_number=2,authorization_ref=fmod.AUTH,
               attempt_output=SimpleNamespace(read_bytes=lambda:attempt_raw),recipient_context_sha256=tx.sha(ctx),
               prior_receipt_run=345)
        with patch.dict(os.environ,{"GITHUB_RUN_ID":"301","GITHUB_RUN_ATTEMPT":"2"}), patch.object(activation,"trusted_attempt",return_value=attempt_raw), patch.object(activation.sync,"trusted_artifact",return_value=tx.encode(state)):
            self.assertEqual(activation.recipient_durable_state(args,ctx,attempt),state)
            with self.assertRaises(Exception):
                activation.recipient_durable_state(args,ctx+b" ",attempt)
            args.attempt_number=1
            with self.assertRaises(Exception):
                activation.recipient_durable_state(args,ctx,attempt)

    def test_recovery_rehydrates_exact_original_context_from_raw_d1(self):
        a=self.fx
        ctx=a.context()
        raw=a.f.cap.read_bytes()
        manifest=b"exact-candidate"
        ctx["manifest_sha256"]=tx.sha(manifest)
        attempt=activation.sync.capsule_contract.make_attempt(a.cap,fmod.TARGET,fmod.AUTH,raw,manifest,b"config",
            "11234567-0123-0123-0123-0123456789ab")
        state={"prior_public_canonical_json":ctx["prior_public_canonical_json"],"prior_public_canonical_sha256":tx.sha(ctx["prior_public_canonical_json"].encode()),
            "prior_registry_sha256":ctx["registry_sha256"],"institution_ids":ctx["institution_ids"],
            "prior_snapshot_sha256":ctx["prior_snapshot_sha256"],"recipient_context_sha256":tx.sha(tx.encode(ctx)+b"\n"),
            "prior_d1_identity":{"authorization_sha":"b"*40,"manifest_sha256":"a"*64}}
        row={**a.ops["d1_row"],**state["prior_d1_identity"]}
        kw=dict(state=state,attempt=attempt,receipt=a.prior_receipt,prior_row=row,raw=raw)
        self.assertEqual(activation.recipient_rederive_recovery_context(**kw),tx.encode(ctx)+b"\n")
        with self.assertRaises(Exception):
            activation.recipient_rederive_recovery_context(**{**kw,"prior_row":{**row,"slalom_json":"{}"}})
        with self.assertRaises(Exception):
            activation.recipient_rederive_recovery_context(**{**kw,"state":{**state,"prior_registry_sha256":"1"*64}})

    def test_recovery_exact_states_and_failed_successor_rollback(self):
        old={"revision":fmod.OLD,"authorization_sha":"b"*40,"manifest_sha256":"a"*64,
             "snapshot_sha256":"9"*64,"document_count":1}
        new={**old,"revision":fmod.TARGET,"snapshot_sha256":"1"*64}
        for worker,latest,prev,fail,expected,calls in (
                ("old","old",old,False,None,["rollback-read"]),
                ("old","new",old,False,None,["rollback-read"]),
                ("old","new",new,False,"receipt",["new","read"]),
                ("new","new",new,False,"receipt",["read"]),
                ("new","new",old,False,None,["old","rollback-read"]),
                ("new","new",new,True,None,["read","cas","old","rollback-read"]),
                ("foreign","new",old,False,"error",[])):
            with self.subTest(worker=worker,latest=latest,pointer=prev,fail=fail):
                log=[]; traffic=[worker]; pointer=[prev]
                def query(_):
                    log.append("cas");pointer[0]=old
                def deploy(v):
                    log.append(v);traffic[0]=v
                def readback():
                    log.append("read")
                    if fail:raise ValueError("foreign readback")
                    return "receipt"
                options=dict(prior_worker="old",target_worker="new",prior=old,target=new,active=lambda:traffic[0],
                    latest=lambda:latest,pointer=lambda:pointer[0],query=query,deploy=deploy,guard=lambda:None,
                    readback=readback,rollback_readback=lambda:log.append("rollback-read"))
                if expected=="error":
                    with self.assertRaises(Exception):activation.recover_recipient_prepared(**options)
                else:self.assertEqual(activation.recover_recipient_prepared(**options),expected)
                self.assertEqual(log,calls)

    def test_web_only_resume_tolerates_only_peer_serving_same_d1_snapshot(self):
        from unittest.mock import patch
        old,new="old","new"; revision="7"*40; snap="a"*64; host="https://www.cannainsider.eu"
        previous={"version":old,"scope":"d1-authoritative","runtime_revision":revision,"runtime_snapshot_sha256":snap}
        successor={**previous,"version":new}
        reads=[(tx.encode(previous),old),(tx.encode(successor),new)]
        reads=iter(reads)
        with patch.object(activation,"read_recipient_public",side_effect=lambda *_:next(reads)):
            checks=[]
            body,headers=activation.recipient_wait_for_propagation(
                lambda:activation.read_web_activation_pair(host,"/api/release",new,old,new,revision,snap),
                lambda:checks.append("provider-and-pointer"),sleep=lambda _:None,clock=lambda:0)
            self.assertEqual(headers["X-CannaInsider-Version"],new)
            self.assertEqual(json.loads(body),successor)
            self.assertEqual(len(checks),2)
        for release,version in ((previous,"third"),({**previous,"runtime_snapshot_sha256":"b"*64},old),
                                ({**previous,"runtime_revision":"8"*40},old),({**previous,"scope":"mixed"},old)):
            with patch.object(activation,"read_recipient_public",return_value=(tx.encode(release),version)):
                with self.assertRaisesRegex(ValueError,"foreign"):
                    activation.recipient_wait_for_propagation(
                        lambda:activation.read_web_activation_pair(host,"/api/release",new,old,new,revision,snap),
                        lambda:self.fail("foreign identity cannot be retried"),sleep=lambda _:None,clock=lambda:0)
        self.assertEqual(activation.verified_web_activation_pointer([{"revision":revision,"snapshot_sha256":snap}],revision),snap)
        with self.assertRaisesRegex(ValueError,"revision/snapshot mismatch"):
            activation.verified_web_activation_pointer([{"revision":revision,"snapshot_sha256":"b"*64}],revision,snap)

    def test_fresh_web_only_propagation_rejects_append_or_manifest_changes(self):
        revision="a"*40
        cap={"web_assets":{"paths":["index.html"]},"documents":[],"prior_release_sha":revision}
        receipt={"status":"no_append_delta","added":[],"pending_activation":[],"deferred":[],"r2_readback":[]}
        baseline=b'{"documents":[{"id":"retained","object_key":"fixed"}]}'
        args=(cap,[],receipt,revision,revision,b'{"documents": [{"id":"retained", "object_key":"fixed"}]}',baseline)
        activation.require_exact_web_only_baseline(*args)
        for pos,bad in ((0,{**cap,"documents":[{"id":"entered"}]}),(1,[{"id":"entered"}]),
                        (2,{**receipt,"r2_readback":[{"id":"anything"}]}),(3,"b"*40),
                        (5,b'{"documents":[{"id":"retained","object_key":"different"}]}')):
            changed=list(args); changed[pos]=bad
            with self.assertRaisesRegex(ValueError,"changed document"):
                activation.require_exact_web_only_baseline(*changed)

    def test_exact_pointer_cas_and_rollback(self):
        a=self.fx
        c,s=a.f.canonical.decode(),a.f.slalom.decode()
        prior={"revision":fmod.OLD,"authorization_sha":"b"*40,"manifest_sha256":"a"*64,
               "snapshot_sha256":a.f.snapshot,"document_count":1}
        target={**prior,"revision":fmod.TARGET,"snapshot_sha256":"1"*64}
        self.assertEqual(activation.recipient_verified_pointer({**prior,"canonical_json":c,"slalom_json":s},prior,c,s),prior)
        with self.assertRaises(Exception):
            activation.recipient_verified_pointer({**prior,"canonical_json":c+" ","slalom_json":s},prior,c,s)
        pointer=[prior]
        def update(sql):
            self.assertIn(" WHERE singleton=1 ",sql)
            pointer[0]=target if pointer[0]==prior else prior
        activation.recipient_compare_and_switch(update,lambda:None,lambda:pointer[0],prior,target)
        self.assertEqual(pointer[0],target)
        activation.recipient_compare_and_switch(update,lambda:None,lambda:pointer[0],prior,target,rollback=True)
        self.assertEqual(pointer[0],prior)
        with self.assertRaises(Exception):
            activation.recipient_compare_and_switch(lambda _:None,lambda:None,lambda:pointer[0],prior,target)

    def test_recovery_is_not_a_blind_retry(self):
        c=activation.recipient_classify_recovery
        self.assertEqual(c("old","candidate",{},"old","candidate",{},{"new":1}),"prepared_inactive")
        self.assertEqual(c("candidate","candidate",{"new":1},"old","candidate",{},{"new":1}),"switched_pending_readback")
        self.assertEqual(c("foreign","candidate",{},"old","candidate",{},{"new":1}),"foreign")


class DateRuntimeSafetyTests(unittest.TestCase):
    def test_runtime_overlay_selects_only_complete_typed_manifest(self):
        self.assertFalse(activation.date_runtime_enabled(b'{"documents":[{"canonical":{"id":"doc-old"}}]}'))
        row={"id":"doc-date","public":{"sha256":"a"*64},"publication_verified_at":"2026-12-20T12:00:00Z",
             "publication_verified_date":"2026-12-20","publication_verification":{
                "basis":"successful_protected_production_append_readback_both_hosts","pdf_sha256":"a"*64}}
        self.assertTrue(activation.date_runtime_enabled(tx.encode({"documents":[{"canonical":row}]})))
        for bad in ({k:v for k,v in row.items() if k!="publication_verified_date"},
                    {**row,"publication_verification":{"pdf_sha256":"b"*64}}):
            with self.assertRaises(ValueError):activation.date_runtime_enabled(tx.encode({"documents":[{"canonical":bad}]}))
    def test_date_readback_rejects_missing_godot_and_ambiguous_runtime(self):
        with self.assertRaises(ValueError):
            activation.verify_date_runtime_html(b"<html>not a live chronology</html>",{"documents":[]},"cs",home=True)


if __name__=="__main__":
    unittest.main()
