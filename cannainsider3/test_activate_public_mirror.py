"""Isolated tests for the exact append-only Worker activation contract."""
import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch
import json
import io
import zipfile
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("activation",HERE/"activate-public-mirror.py")
a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
OLD="112255f7-8742-424b-b67d-3c76d8d887a3"
NEW="9b7cf1ac-9945-4260-ab45-85fe68d5246e"
FOREIGN="c3f0737e-1a8b-467a-8a99-282a6b5bc5be"
def doc(n):
    b=("%PDF-1.4 "+n).encode()
    return {"id":"doc-"+n,"issue_date":"2026-12-10","user_title":"CZ "+n,"title_en":"EN "+n,
            "document_type":"user_submission","submission_side":"outgoing_from_user_or_alliance",
            "public":{"pdf":"documents/"+n+".pdf","sha256":a.sha(b),"source_public_size_bytes":len(b),
                      "verification_status":"published","approval_receipt":"https://example.test/receipt"}}
def reg(*docs):return {"documents":list(docs),"counts":{"total":len(docs)}}
def uni(*docs):return reg(*[{"id":d["id"],"pdf":"/"+d["public"]["pdf"],"sha256":d["public"]["sha256"]} for d in docs])
def desc(d):return a.sync.descriptor(d,"a"*40,"b"*40,123)
def manifest(*items):return {"schema_version":1,"documents":list(items)}
def receipt(m):
    return {"status":"staged","added":[m["canonical"]["id"]],"pending_activation":[],
            "source_gh_pages_commit":"a"*40,"source_main_commit":"b"*40,"publication_workflow_run":123,
            "r2_readback":[{"id":m["canonical"]["id"],"sha256":m["canonical"]["public"]["sha256"],"size":m["size"],"action":"retained"}]}
class PublicReadRetryTests(unittest.TestCase):
    def make_error(self, code, request):
        return a.sync.urllib.error.HTTPError(request.full_url,code,"fixture",{},io.BytesIO(b""))

    def test_exact_get_retries_transient_status_only(self):
        req=a.sync.urllib.request.Request(a.sync.HOSTS[0]+"/api/registry")
        result=object()
        with patch.object(a.sync.urllib.request,"urlopen",side_effect=[
            self.make_error(503,req),self.make_error(502,req),result]) as op, patch.object(a.sync.time,"sleep") as sleep:
            self.assertIs(a.sync.open_public_get(req,timeout=30),result)
            self.assertEqual(op.call_count,3)
            self.assertTrue(all(call.args==(req,) and call.kwargs=={"timeout":30} for call in op.call_args_list))
            self.assertEqual([call.args for call in sleep.call_args_list],[(1,),(2,)])

    def test_nontransient_and_exhaustion_fail_closed(self):
        req=a.sync.urllib.request.Request(a.sync.HOSTS[0]+"/api/registry")
        for code,count in ((401,1),(403,1),(404,1),(503,3)):
            with self.subTest(code=code), patch.object(a.sync.urllib.request,"urlopen",side_effect=[
                self.make_error(code,req) for _ in range(3)]) as op, patch.object(a.sync.time,"sleep"):
                with self.assertRaises(a.sync.urllib.error.HTTPError):
                    a.sync.open_public_get(req,timeout=30)
                self.assertEqual(op.call_count,count)

    def test_public_read_rejects_mutation_and_unknown_host(self):
        for req in (a.sync.urllib.request.Request(a.sync.HOSTS[0]+"/api/registry",method="POST"),
                    a.sync.urllib.request.Request("https://example.test/api/registry")):
            with patch.object(a.sync.urllib.request,"urlopen") as op:
                with self.assertRaises(ValueError):
                    a.sync.open_public_get(req,timeout=30)
                op.assert_not_called()

    def test_actual_readers_use_same_retry_and_still_validate(self):
        from unittest.mock import MagicMock
        host=a.sync.HOSTS[0];path="/api/registry"
        for reader in (lambda:a.sync.read_host(host,path),lambda:a.read_public(host,path,OLD)):
            resp=MagicMock()
            resp.__enter__.return_value=resp
            resp.status=200
            resp.geturl.return_value=host+path
            resp.headers={"X-CannaInsider-Version":OLD}
            resp.read.return_value=b'{"documents":[]}'
            req=a.sync.urllib.request.Request(host+path)
            with patch.object(a.sync.urllib.request,"urlopen",side_effect=[self.make_error(503,req),resp]) as op, patch.object(a.sync.time,"sleep"):
                reader()
                self.assertEqual(op.call_count,2)
            resp.geturl.return_value=host+"/wrong"
            with patch.object(a.sync.urllib.request,"urlopen",return_value=resp) as op:
                with self.assertRaises(ValueError):
                    reader()
                self.assertEqual(op.call_count,1)

class PublicReadbackMismatchTests(unittest.TestCase):
    def test_returned_200_stale_version_redirect_and_safe_diagnostics(self):
        from contextlib import redirect_stderr
        from types import SimpleNamespace
        host=a.sync.HOSTS[0];path="/en.html";url=host+path
        for status,final,reported,actual in (
                (200,url,OLD,OLD),
                (200,host+"/redirect?code=private#token",NEW,NEW),
                (206,url,NEW,NEW),
                (200,url,None,"missing"),
                (200,url,"sensitive-token","invalid")):
            headers={"CF-Ray":"abcd0123456789ab-WAW","CF-Cache-Status":"HIT","Age":"42"}
            if reported is not None:headers["X-CannaInsider-Version"]=reported
            r=SimpleNamespace(status=status,headers=headers,geturl=lambda:final)
            from contextlib import nullcontext
            err=io.StringIO()
            with (patch.object(a.sync,"open_public_get",return_value=nullcontext(r)),
                  redirect_stderr(err),self.assertRaisesRegex(ValueError,"runtime/status mismatch")):
                a.read_public(host,path,NEW)
            diagnostic=json.loads(next(l for l in err.getvalue().splitlines() if l.startswith("PUBLIC_READBACK_MISMATCH ")).split(" ",1)[1])
            self.assertEqual((diagnostic["status"],diagnostic["final_url_exact"],diagnostic["actual_version"]),
                             (status,final==url,actual))
            self.assertEqual((diagnostic["cf_ray"],diagnostic["cf_cache_status"],diagnostic["age_seconds"]),
                             ("abcd0123456789ab-WAW","HIT",42))
            self.assertNotIn("private",err.getvalue())
            self.assertNotIn("sensitive-token",err.getvalue())
    def test_exact_response_retains_original_content_and_no_mismatch_log(self):
        from contextlib import nullcontext,redirect_stderr
        from types import SimpleNamespace
        host=a.sync.HOSTS[0];path="/en.html";url=host+path
        b=b"required exact content";headers={"X-CannaInsider-Version":NEW}
        r=SimpleNamespace(status=200,headers=headers,geturl=lambda:url,read=lambda _:b)
        err=io.StringIO()
        with patch.object(a.sync,"open_public_get",return_value=nullcontext(r)),redirect_stderr(err):
            self.assertEqual(a.read_public(host,path,NEW),(b,headers))
        self.assertNotIn("PUBLIC_READBACK_MISMATCH",err.getvalue())

class Failed319ProbeTests(unittest.TestCase):
    def test_preview_requires_enabled_provider_exact_immutable_url(self):
        suffix=a.WORKER+".test-account.workers.dev"
        worker={"subdomain":{"previews_enabled":True,"preview_url_suffix":suffix}}
        url="https://"+a.FAILED_319_VERSION[:8]+"-"+suffix
        self.assertEqual(a.failed_319_preview_origin(worker,{"urls":[url]}),url)
        for malformed in (url+"/en.html",url+"?token=redacted",url+".example.org",url.replace("https:","http:")):
            self.assertIsNone(a.failed_319_preview_origin(worker,{"urls":[malformed]}))
        worker["subdomain"]["previews_enabled"]=False
        self.assertIsNone(a.failed_319_preview_origin(worker,{"urls":[url]}))
    def test_inactive_preview_sends_only_direct_get_and_no_auth_or_redirect(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        calls=[]
        origin="https://"+a.FAILED_319_VERSION[:8]+"-"+a.WORKER+".test-account.workers.dev"
        def open_get(req,timeout):
            calls.append((req.get_method(),req.full_url,set(req.headers)))
            raise a.urllib.error.HTTPError(req.full_url,302,"redirect",{"Location":"https://other.invalid/private?token=secret"},io.BytesIO(b""))
        with patch.object(a.urllib.request,"build_opener",return_value=SimpleNamespace(open=open_get)) as op:
            result=a.failed_319_preview_probe(origin)
        self.assertEqual([(m,u) for m,u,_ in calls],[("GET",origin+"/en.html"),("GET",origin+"/snapshot/en.html")])
        self.assertFalse(any("Authorization" in names for _,_,names in calls))
        self.assertIsInstance(op.call_args.args[0],a.sync.R2NoRedirect)
        self.assertTrue(result["live_en"]["redirect_offered"])
        self.assertNotIn("secret",json.dumps(result))
        self.assertFalse(result["snapshot_verified"])

    def test_r2_absent_or_blocked_keeps_independent_preview_report_and_all_provider_calls_get(self):
        from contextlib import redirect_stdout,ExitStack
        env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main",
             "GITHUB_REPOSITORY":a.REPO,"CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test",
             "CANNAINSIDER_WORKER_ID":"b"*32}
        for effect,status in ((False,"verified"),(True,"absent"),(ValueError("private"),"unverified_blocked"),
                              (a.urllib.error.URLError("private"),"unverified_blocked")):
            with self.subTest(status=status),ExitStack() as stack:
                stack.enter_context(patch.dict(a.os.environ,env))
                reads=stack.enter_context(patch.object(a,"cf_read",side_effect=[
                    {"deployments":[{"versions":[{"version_id":a.FAILED_319_OLD,"percentage":100}]}]},
                    {"name":a.WORKER},{"id":a.FAILED_319_VERSION},
                    {"deployments":[{"versions":[{"version_id":a.FAILED_319_OLD,"percentage":100}]}]}]))
                latest=stack.enter_context(patch.object(a,"cf_version_api",return_value={"items":[{"id":a.FAILED_319_VERSION}]}))
                stack.enter_context(patch.object(a,"verify_provider_worker_module"))
                stack.enter_context(patch.object(a,"failed_319_preview_origin",return_value="https://exact.test"))
                stack.enter_context(patch.object(a,"failed_319_preview_probe",return_value={"live_en":{"status":200}}))
                stack.enter_context(patch.object(a,"capture_explorer_rum_scope",return_value={"site_scope_status":"readable"}))
                reads_r2=stack.enter_context(patch.object(a.sync,"r2_read",side_effect=[effect]))
                out=io.StringIO();stack.enter_context(redirect_stdout(out))
                a.capture_failed_editorial_319()
                report=json.loads(out.getvalue().split(" ",1)[1])
                self.assertEqual(report["preview"]["live_en"]["status"],200)
                self.assertEqual(report["r2_comparator_status"],status)
                self.assertNotIn("private",out.getvalue())
                self.assertEqual(reads.call_count,4)
                self.assertEqual([x.args[2] for x in latest.call_args_list],["GET","GET"])
                reads_r2.assert_called_once_with("legacy-public-mirror/"+a.FAILED_319_COMPARATOR+".pdf",
                                                  expected_identity=(a.FAILED_319_COMPARATOR,1423438))

class ShallowOriginalProducerTests(unittest.TestCase):
    ref="389855fe122d914b9802391c51b8fbc3c4c155de"
    repo="/synthetic/checkout"
    def put(self,present,outputs):
        from types import SimpleNamespace
        with patch.object(a.subprocess,"run",return_value=SimpleNamespace(returncode=0 if present else 1)) as probe, patch.object(a,"cli",side_effect=outputs) as git:
            a.ensure_original_worker_commit(self.repo,self.ref)
            self.assertEqual(probe.call_args.args[0][-2:],["-e",self.ref+"^{commit}"])
        return [c.args[0][3:] for c in git.call_args_list]
    def test_present_producer_has_no_remote_lookup_or_fetch(self):
        self.assertEqual(self.put(True,[self.ref.encode()]),[["rev-parse","--verify",self.ref+"^{commit}"]])
    def test_missing_producer_shallow_fetch_only_exact_sha_then_verify_identity(self):
        self.assertEqual(self.put(False,[("https://github.com/"+a.REPO+".git").encode(),b"",self.ref.encode()]),
                         [["remote","get-url","origin"],
                          ["fetch","--no-tags","--no-recurse-submodules","--depth=1","origin",self.ref],
                          ["rev-parse","--verify",self.ref+"^{commit}"]])
    def test_wrong_resolved_git_object_fails_closed(self):
        for state,outputs in ((True,[b"f"*40]),(False,[("https://github.com/"+a.REPO).encode(),b"",b"f"*40])):
            with self.subTest(present=state),self.assertRaisesRegex(ValueError,"producer commit differs"):
                self.put(state,outputs)
    def test_original_and_allowlisted_runtime_pin_before_either_worktree(self):
        for runtime in (a.BOOT_CODE,a.sync.SLALOM_CODE):
            with patch.object(a,"ensure_original_worker_commit") as ensure, patch.object(a.tempfile,"TemporaryDirectory",side_effect=RuntimeError("stop before worktree")):
                with self.assertRaisesRegex(RuntimeError,"stop before worktree"):
                    a.build_original_worker(self.repo,None,None,None,runtime,self.ref)
                self.assertEqual([x.args for x in ensure.call_args_list],[(self.repo,self.ref),(self.repo,runtime)])
        with patch.object(a,"ensure_original_worker_commit") as ensure:
            with self.assertRaisesRegex(ValueError,"unapproved runtime source"):
                a.build_original_worker(self.repo,None,None,None,"f"*40,self.ref)
            ensure.assert_not_called()
    def test_unpinned_origin_or_invalid_commit_cannot_fetch(self):
        from types import SimpleNamespace
        with patch.object(a.subprocess,"run") as probe,patch.object(a,"cli") as git:
            with self.assertRaisesRegex(ValueError,"invalid original"):
                a.ensure_original_worker_commit(self.repo,"refs/heads/main")
            probe.assert_not_called();git.assert_not_called()
            probe.return_value=SimpleNamespace(returncode=1)
            git.return_value=b"https://untrusted.invalid/repo"
            with self.assertRaisesRegex(ValueError,"unexpected original Worker repository origin"):
                a.ensure_original_worker_commit(self.repo,self.ref)
            self.assertEqual(git.call_count,1)


class EditorialLiveSuccessorGuardTests(unittest.TestCase):
    # This focused fixture scripts one pair and its exact internal GET order.
    @patch.object(a.sync,"parallel_reads",new=lambda fn,items,workers=4:[fn(x) for x in items])
    def test_charter_live_removed_new_style_fails_after_strict_snapshot(self):
        host=a.sync.HOSTS[0];p="/news/15122026-014.html"
        style=b'<style id="ci-charter-journal">\n.document-transcript pre{font-size:1.05rem}\n</style>\n'
        live=b"<head><style>.x{color:#111}</style></head><article><pre>authored</pre></article>"
        raw=live.replace(b"</head>",style+b"</head>")
        pairs={(host,"/snapshot"+p):a.sha(raw)}
        for h in a.sync.HOSTS:
            for path in a.EDITORIAL_ASSET_PATHS:pairs.setdefault((h,"/snapshot/"+path),a.sha(raw))
        with patch.object(a,"read_public",side_effect=[(raw,{}),(live,{})]) as read:
            with self.assertRaisesRegex(ValueError,"live Charter typography differs"):
                a.verify_web_readback(pairs,NEW,web={"paths":list(a.EDITORIAL_ASSET_PATHS)})
        self.assertEqual(read.call_count,2)


class EditorialStaticMismatchDiagnosticsTests(unittest.TestCase):
    # This focused fixture scripts one pair and its exact internal GET order.
    @patch.object(a.sync,"parallel_reads",new=lambda fn,items,workers=4:[fn(x) for x in items])
    def assert_probe_error(self,alias_matches):
        host=a.sync.HOSTS[0]
        p="/explorer/index.html"
        verified=b"approved <!doctype html>"
        changed=b"unreviewed response body must never be logged"
        headers={"X-CannaInsider-Version":NEW,"Content-Type":"text/html; charset=utf-8",
                 "Content-Encoding":"gzip","CF-Ray":"abcdef0102030405-PIT"}
        probes={(host,"/snapshot"+p):a.sha(verified)}
        for h in a.sync.HOSTS:
            for name in sorted(a.EDITORIAL_ASSET_PATHS):probes.setdefault((h,"/snapshot/"+name),a.sha(verified))
        returned_index=changed if alias_matches else verified
        with patch.object(a,"read_public",side_effect=[(verified,headers),(returned_index,headers),(changed,headers)]) as reader:
            expected="live static asset differs " if alias_matches else "Explorer directory alias differs "
            with self.assertRaisesRegex(ValueError,expected) as error:
                a.verify_web_readback(probes,NEW,web={"paths":list(a.EDITORIAL_ASSET_PATHS)})
            self.assertEqual([x.args[1] for x in reader.call_args_list],["/snapshot"+p,p,"/explorer/"])
        self.assertNotIn(changed.decode(),str(error.exception))
        d=json.loads(str(error.exception).removeprefix(expected))
        self.assertEqual(d["host"],host)
        self.assertEqual(d["path"],p if alias_matches else "/explorer/")
        if alias_matches:
            self.assertEqual(d["first_difference_offset"],0)
            self.assertEqual(d["common_prefix_bytes"],0)
        else:
            self.assertNotIn("first_difference_offset",d)
        self.assertEqual((d["expected_sha256"],d["expected_size"]),(a.sha(verified),len(verified)))
        self.assertEqual((d["actual_sha256"],d["actual_size"]),(a.sha(changed),len(changed)))
        self.assertEqual((d["actual_version"],d["cf_ray"],d["content_encoding"],d["content_type"]),
                         (NEW,"abcdef0102030405-PIT","gzip","text/html; charset=utf-8"))
    def test_byte_difference_reports_contiguous_non_overlapping_shape_without_content(self):
        for expected,actual,offset,prefix,suffix in ((b"abcSECRETxyz",b"abcINSERTxyz",3,3,4),
              (b"abcxyz",b"abcINSERTxyz",3,3,3),(b"abc",b"abcNEXT",3,3,0),(b"abc",b"abc",None,3,0)):
            with self.subTest(offset=offset):
                d=a.exact_byte_difference(expected,actual)
                self.assertEqual((d["first_difference_offset"],d["common_prefix_bytes"],d["common_suffix_bytes"]),
                                 (offset,prefix,suffix))
                self.assertNotIn("SECRET",json.dumps(d))
                self.assertNotIn("INSERT",json.dumps(d))
        d=a.exact_byte_difference(b"\xef\xbb\xbfx",b"\x1f\x8bx")
        self.assertTrue(d["expected_utf8_bom"] and d["actual_gzip_magic"])
        self.assertFalse(d["expected_gzip_magic"] or d["actual_utf8_bom"])
    def test_equal_live_aliases_cannot_replace_the_audited_hash(self):
        self.assert_probe_error(True)
    def test_exact_alias_comparison_diagnostic_keeps_reference_identity(self):
        self.assert_probe_error(False)

class ExplorerRumScopeTests(unittest.TestCase):
    def test_exact_beacon_size_position_hash_not_markup_or_token(self):
        tag=b'<script defer src="https://static.cloudflareinsights.com/beacon.min.js/v123" data-cf-beacon="TOKEN"> </script>'
        body=b"<body>"+tag+b"</body>"
        d=a.classify_public_rum_beacon(body,None)
        self.assertEqual((d["status"],d["size"],d["offset"],d["sha256"]),
                         ("cloudflare_rum_beacon",len(tag),6,a.sha(tag)))
        self.assertTrue(d["before_body_close"])
        self.assertNotIn("TOKEN",json.dumps(d))
        self.assertEqual(a.classify_public_rum_beacon(b"just text",None),{"status":"not_seen"})
        self.assertEqual(a.classify_public_rum_beacon(body+tag,None)["status"],"ambiguous_multiple_beacons")
    def test_scope_empty_denied_and_multiple_never_reads_arbitrary_ruleset(self):
        from types import SimpleNamespace
        from contextlib import nullcontext
        exact={"auto_install":True,"site_token":"SECRET","ruleset":{"zone_tag":a.EXPLORER_RUM_ZONE,"id":"a"*32,"enabled":True}}
        for outcome,want in (([],"no_exact_zone_site_reported"),([exact,exact],"unverified_ambiguous_zone_sites"),(None,None)):
            calls=[]
            def opener(req,timeout):
                url=req.full_url;calls.append(req)
                if "/rum/site_info/" in url and outcome is None:
                    raise a.urllib.error.HTTPError(url,403,"blocked",{},io.BytesIO(b"private"))
                if url.startswith("https://api.cloudflare.com/"):
                    payload=json.dumps({"success":True,"result":outcome if "/rum/site_info/" in url else []}).encode()
                    return nullcontext(SimpleNamespace(status=200,geturl=lambda:url,read=lambda _:payload))
                return nullcontext(SimpleNamespace(status=200,geturl=lambda:url,read=lambda _:b"<body></body>",
                                                   headers={"X-CannaInsider-Version":a.FAILED_319_OLD}))
            with patch.object(a.urllib.request,"build_opener",return_value=SimpleNamespace(open=opener)):
                result=a.capture_explorer_rum_scope("a"*32,a.EXPLORER_RUM_ZONE,"audit","publish")
            self.assertEqual(result.get("site_status"),want)
            self.assertNotIn("SECRET",json.dumps(result))
            self.assertNotIn("private",json.dumps(result))
            self.assertFalse(any("/rum/v2/" in r.full_url for r in calls))
            self.assertTrue(all(r.get_method()=="GET" for r in calls))
            self.assertTrue(all(not r.has_header("Authorization") for r in calls if "api.cloudflare.com/" not in r.full_url))
            rum_calls=[r.get_header("Authorization") for r in calls if "/rum/site_info/" in r.full_url]
            self.assertEqual(rum_calls,["Bearer audit","Bearer publish"] if outcome is None else ["Bearer audit"])
            if outcome is None:self.assertEqual(result["site_scope_status"],"permission_unverified_or_denied")


class PinnedExplorerRumTests(unittest.TestCase):
    host="https://cannainsider.eu"
    index="/explorer/index.html"
    tail=b"</body></html>\n"
    prefix=b"<!doctype html><html><body>audited original Explorer"
    raw=prefix+tail
    tag=b"<script>"+b"x"*349+b"</script>"
    headers={"X-CannaInsider-Version":NEW,"Content-Type":"text/html; charset=utf-8"}
    def test_exact_pinned_tag_and_optional_lf_only(self):
        from contextlib import redirect_stderr,redirect_stdout
        self.assertEqual(len(self.tag),366)
        self.assertEqual(a.EXPLORER_EXACT_RUM_SHA256,"8145d92c4eba0d04a147026653b971b44ce2dbec200264c94a232ce7d651a409")
        observed=io.StringIO()
        out=io.StringIO()
        with (patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(self.tag)),
              redirect_stderr(observed),redirect_stdout(out)):
            a.verify_live_explorer_html(self.host,self.index,self.raw,self.raw,self.headers)
            self.assertEqual(observed.getvalue(),"")
            for newline in (b"",b"\n"):
                live=self.prefix+self.tag+newline+self.tail
                a.verify_live_explorer_html(self.host,self.index,self.raw,live,self.headers)
        self.assertEqual(out.getvalue(),"")
        rows=[json.loads(line.split(" ",1)[1]) for line in observed.getvalue().splitlines()]
        self.assertEqual([x["inserted_bytes"] for x in rows],[366,367])
        self.assertTrue(all(x["app_sha256"]==a.sha(self.raw) and x["rum_sha256"]==a.sha(self.tag) for x in rows))
        self.assertNotIn(self.tag.decode(),observed.getvalue())

    def test_every_other_decoration_or_mutation_fails(self):
        invalid=[self.prefix+self.tag.replace(b"x",b"y",1)+self.tail,
                 self.prefix+self.tag*2+self.tail,self.prefix+self.tag+b"\n\n"+self.tail,
                 self.prefix+b"\n"+self.tag+self.tail,self.tag+self.raw,self.raw+self.tag,
                 b"X"+self.prefix[1:]+self.tag+self.tail,self.prefix+self.tag+self.tail[:-1]+b"!",
                 self.prefix+self.tag[:-1]+self.tail,self.prefix+self.tag+b" "+self.tail]
        with patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(self.tag)):
            for bad in invalid:
                with self.subTest(size=len(bad)),self.assertRaisesRegex(ValueError,"live static asset differs"):
                    a.verify_live_explorer_html(self.host,self.index,self.raw,bad,self.headers)
            approved_already_beacon=self.prefix+self.tag+self.tail
            with self.assertRaisesRegex(ValueError,"live static asset differs"):
                a.verify_live_explorer_html(self.host,self.index,approved_already_beacon,self.prefix+self.tag*2+self.tail,self.headers)
            repeated=self.prefix+self.tail+self.tail
            with self.assertRaisesRegex(ValueError,"live static asset differs"):
                a.verify_live_explorer_html(self.host,self.index,repeated,self.prefix+self.tail+self.tag+self.tail,self.headers)
            with self.assertRaisesRegex(ValueError,"verifier scope"):
                a.verify_live_explorer_html(self.host,"/news/index.html",self.raw,self.prefix+self.tag+self.tail,self.headers)

    # This focused fixture scripts one pair and its exact internal GET order.
    @patch.object(a.sync,"parallel_reads",new=lambda fn,items,workers=4:[fn(x) for x in items])
    def test_independent_live_and_alias_with_immutable_snapshot(self):
        p="/snapshot"+self.index
        probes={(self.host,p):a.sha(self.raw)}
        for h in a.sync.HOSTS:
            for name in sorted(a.EDITORIAL_ASSET_PATHS):probes.setdefault((h,"/snapshot/"+name),a.sha(self.raw))
        decorated=self.prefix+self.tag+b"\n"+self.tail
        class NextAsset(Exception):pass
        for live,alias in ((self.raw,decorated),(decorated,self.raw)):
            with (patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(self.tag)),
                  patch.object(a,"read_public",side_effect=[(self.raw,self.headers),(live,self.headers),(alias,self.headers),NextAsset()]) as read,
                  self.assertRaises(NextAsset)):
                a.verify_web_readback(probes,NEW,web={"paths":list(a.EDITORIAL_ASSET_PATHS)})
            self.assertEqual([x.args[1] for x in read.call_args_list[:3]],[p,self.index,"/explorer/"])
        with (patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(self.tag)),
              patch.object(a,"read_public",return_value=(decorated,self.headers)) as read,
              self.assertRaisesRegex(ValueError,"audited static asset readback mismatch")):
            a.verify_web_readback(probes,NEW,web={"paths":list(a.EDITORIAL_ASSET_PATHS)})
        self.assertEqual(read.call_count,1)


    # This focused fixture scripts one pair and its exact internal GET order.
    @patch.object(a.sync,"parallel_reads",new=lambda fn,items,workers=4:[fn(x) for x in items])
    def test_existing_historical_alias_uses_verified_snapshot_without_extra_fetch(self):
        p="/snapshot/explorer/index.html"
        digest=a.sha(self.raw)
        probes={(self.host,p):digest}
        for h in a.sync.HOSTS:
            for name in sorted(a.EDITORIAL_ASSET_PATHS):probes.setdefault((h,"/snapshot/"+name),digest)
        descriptor={"files":{name:{"sha256":digest,"size":len(self.raw)} for name in a.EDITORIAL_ASSET_PATHS}}
        decorated=self.prefix+self.tag+self.tail
        class NextAsset(Exception):pass
        with (patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(self.tag)),patch.object(a,"verify_web_readback"),
              patch.object(a,"read_public",side_effect=[(self.raw,self.headers),(decorated,self.headers),NextAsset()]) as read,
              self.assertRaises(NextAsset)):
            a.editorial_readback(probes,NEW,descriptor)
        self.assertEqual([x.args[1] for x in read.call_args_list[:2]],["/snapshot/web/explorer/index.html","/web/explorer/"])
        with (patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(self.tag)),patch.object(a,"verify_web_readback"),
              patch.object(a,"read_public",return_value=(decorated,self.headers)) as read,
              self.assertRaisesRegex(ValueError,"retained editorial historical alias differs")):
            a.editorial_readback(probes,NEW,descriptor)
        self.assertEqual(read.call_count,1)

class VerifiedSnapshotReuseTests(unittest.TestCase):
    def test_provider_capture_reuses_snapshot_but_reads_fresh_exact_state(self):
        same=(OLD,reg(doc("x")),uni(doc("x")))
        changed=(OLD,reg(doc("x"),doc("y")),uni(doc("x"),doc("y")))
        def provider(*args):
            if args[-1].endswith("/deployments"):return {"deployments":[{}]}
            return {}
        for later,ok in ((same,True),(changed,False),((NEW,*same[1:]),False)):
            with self.subTest(ok=ok,later_version=later[0]),patch.object(a,"parse_active",return_value=OLD),patch.object(a,"sanitize_live_config",return_value=({},[])),patch.object(a.sync,"parallel_reads",side_effect=lambda fn,paths,workers=4:[fn(x) for x in paths]):
                from unittest.mock import Mock
                live=Mock(return_value=later)
                if ok:
                    self.assertEqual(a.capture_live_configuration("acct","token","a"*32,"b"*32,reader=provider,live=live,validated_snapshot=same),(OLD,{},[]))
                else:
                    with self.assertRaises(ValueError):
                        a.capture_live_configuration("acct","token","a"*32,"b"*32,reader=provider,live=live,validated_snapshot=same)
                live.assert_called_once()

    def test_direct_inputs_rejects_mixed_recovery_and_live_snapshots(self):
        s=a.sync;snapshot=(OLD,reg(doc("x")),uni(doc("x")))
        with patch.object(s,"direct_authorization",return_value=({},b"")),patch.object(s,"receipt_for",return_value={}),patch.object(s,"live_registry") as live:
            with self.assertRaises(ValueError):
                s.direct_inputs("a"*40,b"",1,recovery_snapshot=snapshot,validated_snapshot=snapshot)
            live.assert_not_called()

    def test_direct_inputs_reuses_only_explicit_same_phase_snapshot(self):
        s=a.sync;snapshot=(OLD,reg(doc("x")),uni(doc("x")))
        # Stop exactly at the independently trusted receipt/anchor check.
        class Stop(Exception):pass
        for kwargs,count in (({},1),({"validated_snapshot":snapshot},0)):
            with self.subTest(kwargs=kwargs),patch.object(s,"direct_authorization",return_value=({},b"")),patch.object(s,"receipt_for",return_value={}),patch.object(s,"live_registry",return_value=snapshot) as live,patch.object(s,"resolve_direct_anchor",side_effect=Stop) as anchor:
                with self.assertRaises(Stop):s.direct_inputs("a"*40,b"",1,**kwargs)
                self.assertEqual(live.call_count,count)
                anchor.assert_called_once_with({},*snapshot)

class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.x,self.y=doc("x"),doc("y")
        self.mx,self.my=desc(self.x),desc(self.y)
        self.r=receipt(self.my)
    def select(self,old=None,new=None,r=None,target=None,c=None,u=None):
        return a.select_append(old or manifest(self.mx),new or manifest(self.mx,self.my),r or self.r,target or reg(self.x,self.y),c or reg(self.x),u or uni(self.x))
    def test_exact_zero_document_web_only_activation_preserves_append_guard(self):
        old=manifest(self.mx)
        r={"status":"no_append_delta","added":[],"pending_activation":[],"deferred":[],"r2_readback":[]}
        self.assertEqual(a.select_append(old,old,r,reg(self.x),reg(self.x),uni(self.x),web_only=True),[])
        with self.assertRaises(ValueError):
            a.select_append(old,old,r,reg(self.x),reg(self.x),uni(self.x))
        for k in ("added","pending_activation","deferred","r2_readback"):
            with self.subTest(k=k),self.assertRaises(ValueError):
                a.select_append(old,old,{**r,k:["unexpected"]},reg(self.x),reg(self.x),uni(self.x),web_only=True)
        with self.assertRaises(ValueError):
            a.select_append(old,manifest(self.mx,self.my),self.r,reg(self.x,self.y),reg(self.x),uni(self.x),web_only=True)
        with self.assertRaises(ValueError):
            a.select_append(old,old,r,reg(self.x),reg({**self.x,"user_title":"changed"}),uni(self.x),web_only=True)

    def test_historical_registry_integrity_diagnostics(self):
        for registry in ("canonical", "api"):
            for field in ("title", "extra"):
                c=reg(self.x)
                u=uni(self.x)
                target=c if registry=="canonical" else u
                target["documents"][0]={**target["documents"][0],field:"changed"}
                def get(host,path,version):
                    return json.dumps(c if path=="/data/documents-2026.json" else u).encode(),{}
                with patch.object(a,"read_public",side_effect=get):
                    with self.assertRaisesRegex(ValueError,"registry="+registry+" id=doc-x fields="+field):
                        a.verify_live(reg(self.x),uni(self.x),[],NEW)
    def test_historical_registry_key_order_is_not_drift(self):
        c=reg(dict(reversed(list(self.x.items()))))
        u=uni(self.x)
        u["documents"][0]=dict(reversed(list(u["documents"][0].items())))
        def get(host,path,version):
            return json.dumps(c if path=="/data/documents-2026.json" else u).encode(),{}
        with patch.object(a,"read_public",side_effect=get):
            self.assertEqual(a.verify_live(reg(self.x),uni(self.x),[],NEW),1)
    def test_slalom_history_preserves_prior_rows_and_metadata(self):
        baseline={"filings":1,"rows":[{"id":"one","document_id":"doc-x","number":1,"pdf_sha256":"a"*64}]}
        a.verify_slalom_history(baseline,baseline,[])
        for field in ("pdf_sha256","number"):
            altered={"filings":1,"rows":[{**baseline["rows"][0],field:"changed"}]}
            with self.assertRaisesRegex(ValueError,"historical Slalom row changed"):
                a.verify_slalom_history(baseline,altered,[])
        added={"filings":2,"rows":[{"id":"two","document_id":"doc-y","number":2},*baseline["rows"]]}
        with self.assertRaisesRegex(ValueError,"unexpected new Slalom relation"):
            a.verify_slalom_history(baseline,added,[])
        a.verify_slalom_history(baseline,added,[self.my])
    def test_slalom_missing_recipient_only_exact_pending_increment(self):
        baseline={"filings":1,"projection_pending_count":15,"rows":[{"id":"one","document_id":"doc-x","number":1,"pdf_sha256":"a"*64}]}
        after={**baseline,"projection_pending_count":16}
        a.verify_slalom_history(baseline,after,[self.my])
        for changed,delta in (({**after,"projection_pending_count":17},[self.my]),(baseline,[self.my]),
                              ({**after,"filings":2},[self.my]),(after,[]),
                              (after,[{"canonical":{**self.y,"submission_side":"incoming_from_state_or_public_institution"}}]),
                              (after,[{"canonical":{**self.y,"recipients":[{"institution_id":"CZ-OS-PRO"}]}}])):
            with self.subTest(changed=changed,delta=delta),self.assertRaisesRegex(ValueError,"Slalom projection changed"):
                a.verify_slalom_history(baseline,changed,delta)
        a.verify_slalom_history(baseline,{**baseline,"projection_pending_count":17},[self.my,desc(doc("z"))])
        a.verify_slalom_history(baseline,baseline,[])
    def test_slalom_mixed_submission_and_appeals_exact_pending_increment(self):
        # The read-only projection marks every eligible-date non-independent
        # outgoing filing pending, even if it has recipient metadata.
        baseline={"filings":1,"projection_pending_count":15,"rows":[{"id":"one","document_id":"doc-x","number":1,"pdf_sha256":"a"*64}]}
        appeal1={**doc("appeal-one"),"document_type":"appeal"}
        appeal2={**doc("appeal-two"),"document_type":"appeal","recipients":[{"institution_id":"CZ-OS-PRO"}]}
        incoming={**doc("incoming"),"document_type":"appeal","submission_side":"incoming_from_state_or_public_institution"}
        early={**doc("early"),"document_type":"appeal","issue_date":"2026-06-30"}
        invalid={**doc("invalid"),"document_type":"appeal","issue_date":"2026-11-31"}
        delta=[self.my,*[{"canonical":d} for d in (appeal1,appeal2,incoming,early,invalid)]]
        after={**baseline,"projection_pending_count":18}
        a.verify_slalom_history(baseline,after,delta)
        for changed in ({**after,"projection_pending_count":16},
                        {**after,"projection_pending_count":19},
                        {**after,"filings":2},
                        {**after,"rows":[{**baseline["rows"][0],"pdf_sha256":"b"*64}]}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                a.verify_slalom_history(baseline,changed,delta)
        a.verify_slalom_history(baseline,baseline,[])
    def test_exact_append_and_pending_activation(self):
        self.assertEqual(self.select(),[self.my])
        r={**self.r,"added":[],"pending_activation":["doc-y"]}
        self.assertEqual(self.select(r=r),[self.my])
    def test_no_unreviewed_or_already_live_record(self):
        with self.assertRaises(ValueError):self.select(new=manifest(self.my,self.mx))
        with self.assertRaises(ValueError):self.select(target=reg(self.x,doc("z")))
        with self.assertRaises(ValueError):self.select(c=reg(self.x,self.y),u=uni(self.x,self.y))
        with self.assertRaises(ValueError):self.select(r={**self.r,"r2_readback":[]})
        with self.assertRaises(ValueError):self.select(r={**self.r,"added":["doc-z"]})
    def test_active_provider_shape(self):
        self.assertEqual(a.parse_active({"versions":[{"version_id":OLD,"percentage":100}]}),OLD)
        for obj in ({},{"versions":[{"version_id":OLD,"percentage":50},{"version_id":NEW,"percentage":50}]},{"versions":[{"version_id":"invalid","percentage":100}]}):
            with self.assertRaises(ValueError):a.parse_active(obj)
    def test_activate_success_with_propagation_delay(self):
        state=[OLD];calls=[];reads=[]
        def deploy(v):calls.append(v);state[0]=v
        def readback(v):
            reads.append(v)
            if len(reads)==1:raise ValueError("edge lag")
            return 407
        self.assertEqual(a.activate_transaction(lambda:state[0],deploy,readback,lambda _:self.fail("rollback"),lambda:None,OLD,NEW,lambda _:None),407)
        self.assertEqual(calls,[NEW]);self.assertEqual(reads,[NEW,NEW])
    def test_failed_live_verification_rolls_back_and_checks_hosts(self):
        state=[OLD];calls=[];restored=[]
        def deploy(v):calls.append(v);state[0]=v
        def fail(_):raise ValueError("new PDF differs")
        with self.assertRaisesRegex(ValueError,"restored and verified"):
            a.activate_transaction(lambda:state[0],deploy,fail,restored.append,lambda:None,OLD,NEW,lambda _:None)
        self.assertEqual(calls,[NEW,OLD]);self.assertEqual(restored,[OLD])
    def test_concurrent_writer_never_overwritten(self):
        state=[OLD];calls=[]
        def deploy(v):calls.append(v);state[0]=v
        def fail(_):state[0]=FOREIGN;raise ValueError("other deployment")
        with self.assertRaisesRegex(ValueError,"another version"):
            a.activate_transaction(lambda:state[0],deploy,fail,lambda _:self.fail("rollback"),lambda:None,OLD,NEW,lambda _:None)
        self.assertEqual(calls,[NEW]);self.assertEqual(state[0],FOREIGN)
    def test_lost_deploy_acknowledgement_never_retried(self):
        calls=[]
        def deploy(v):calls.append(v);raise TimeoutError("lost ack")
        with self.assertRaisesRegex(RuntimeError,"acknowledgement lost"):
            a.activate_transaction(lambda:OLD,deploy,lambda _:None,lambda _:None,lambda:None,OLD,NEW,lambda _:None)
        self.assertEqual(calls,[NEW])
    def test_readback_both_hosts_both_pdf_aliases_and_prior_rows(self):
        calls=[]
        def get(host,path,version):
            self.assertEqual(version,NEW);calls.append((host,path))
            if path=="/data/documents-2026.json":return json.dumps(reg(self.x,self.y)).encode(),{}
            if path=="/api/registry":return json.dumps(uni(self.x,self.y)).encode(),{}
            return b"%PDF-1.4 y",{"Content-Type":"application/pdf"}
        with patch.object(a,"read_public",side_effect=get):
            self.assertEqual(a.verify_live(reg(self.x),uni(self.x),[self.my],NEW),2)
        self.assertEqual(len(calls),8)
        self.assertEqual({p for h,p in calls if p.endswith(".pdf")},{"/documents/y.pdf","/web/documents/y.pdf"})
        def wrong(host,path,version):
            b,h=get(host,path,version)
            return (b"wrong",h) if path.endswith(".pdf") else (b,h)
        with patch.object(a,"read_public",side_effect=wrong):
            with self.assertRaisesRegex(ValueError,"PDF readback mismatch"):a.verify_live(reg(self.x),uni(self.x),[self.my],NEW)
        calls.clear()
        with patch.object(a,"read_public",side_effect=get):
            self.assertEqual(a.verify_live(reg(self.x),uni(self.x),[self.my],NEW,verify_pdf_bytes=False),2)
        self.assertEqual(len(calls),4)
        self.assertTrue(all(not p.endswith(".pdf") for _,p in calls))
        # The metadata-only first phase does not waive historical drift checks.
        original={**self.x,"user_title":"changed"}
        with patch.object(a,"read_public",side_effect=get):
            with self.assertRaisesRegex(ValueError,"prior registry row changed"):
                a.verify_live(reg(original),uni(self.x),[self.my],NEW,verify_pdf_bytes=False)
    def test_resume_approval_only_renews_receipt(self):
        import copy
        original={"source_sha":"a"*40,"prior_release_sha":"b"*40,"prior_worker_version":OLD,
                  "documents":[a.sync.capsule_contract.public_identity(self.y)]}
        renewed={**original,"source_sha":"c"*40}
        newer=copy.deepcopy(self.y);newer["public"]["approval_receipt"]="renewed approval"
        a.sync.recovery_approval_matches(original,renewed,reg(self.y),reg(newer))
        for bad in ({**renewed,"prior_worker_version":FOREIGN},{**renewed,"documents":[]}):
            with self.assertRaises(ValueError):a.sync.recovery_approval_matches(original,bad,reg(self.y),reg(newer))
        newer["user_title"]="changed"
        with self.assertRaises(ValueError):a.sync.recovery_approval_matches(original,renewed,reg(self.y),reg(newer))
    def test_resume_pointer_guard_and_rollback(self):
        import sqlite3
        target="a"*40;prior="b"*40;foreign="c"*40
        db=sqlite3.connect(":memory:");db.row_factory=sqlite3.Row
        query=lambda sql:[dict(r) for r in db.execute(sql).fetchall()]
        self.assertIsNone(a.resume_prior_pointer(query,prior,[None,None]))
        db.executescript("CREATE TABLE runtime_release (revision TEXT); CREATE TABLE runtime_pointer (singleton INTEGER PRIMARY KEY,revision TEXT);")
        self.assertIsNone(a.resume_prior_pointer(query,prior,[None,None]))
        query(a.resume_pointer_sql(None,target))
        self.assertEqual(query("SELECT revision FROM runtime_pointer"),[{"revision":target}])
        query(a.resume_pointer_sql(None,target,restore=True))
        self.assertEqual(query("SELECT revision FROM runtime_pointer"),[])
        db.execute("INSERT INTO runtime_pointer VALUES(1,?)",(prior,))
        self.assertEqual(a.resume_prior_pointer(query,prior,[prior,prior]),prior)
        query(a.resume_pointer_sql(prior,target))
        db.execute("UPDATE runtime_pointer SET revision=?",(foreign,))
        query(a.resume_pointer_sql(prior,target,restore=True))
        self.assertEqual(query("SELECT revision FROM runtime_pointer"),[{"revision":foreign}])
        with self.assertRaises(ValueError):a.resume_prior_pointer(query,prior,[prior,prior])
        with self.assertRaises(ValueError):a.resume_prior_pointer(query,prior,[prior,None])
    def test_resume_r2_reads_exact_bytes_and_never_uploads(self):
        pdf=b"%PDF-1.4 y"
        with patch.object(a.sync,"git_blob",return_value=pdf),patch.object(a.sync,"r2_read",return_value=False) as read:
            a.verify_resume_r2([self.my],{})
            read.assert_called_once_with(self.my["object_key"],pdf)
        with patch.object(a.sync,"git_blob",return_value=pdf),patch.object(a.sync,"r2_read",return_value=True):
            with self.assertRaises(ValueError):a.verify_resume_r2([self.my],{})
        with patch.object(a.sync,"git_blob",return_value=b"changed"):
            with self.assertRaises(ValueError):a.verify_resume_r2([self.my],{})
    def test_dedicated_d1_query_uses_exact_database_and_no_redirects(self):
        class Response(io.BytesIO):
            def __enter__(self):return self
            def __exit__(self,*args):self.close()
        response=Response(json.dumps({"success":True,"errors":[],"result":[{"success":True,"results":[{"authorized":1}]}]}).encode())
        class Opener:
            def open(self,req,timeout):
                self.req=req
                return response
        opener=Opener()
        with patch.object(a.urllib.request,"build_opener",return_value=opener) as factory:
            self.assertEqual(a.cf_d1_query("a"*32,"dedicated-test-token",OLD,"SELECT 1 AS authorized"),[{"authorized":1}])
            self.assertIsInstance(factory.call_args.args[0],a.NoRedirect)
        self.assertEqual(opener.req.full_url,"https://api.cloudflare.com/client/v4/accounts/"+"a"*32+"/d1/database/"+OLD+"/query")
        self.assertEqual(opener.req.get_header("Authorization"),"Bearer dedicated-test-token")
        with self.assertRaises(ValueError):a.cf_d1_query("a"*32,"",OLD,"SELECT 1")
        with self.assertRaises(ValueError):a.cf_d1_query("a"*32,"dedicated-test-token","invalid","SELECT 1")
    def test_exact_review_requires_manifest_only_and_real_bot(self):
        merge,head,base="a"*40,"b"*40,"c"*40
        manifest_bytes=b"exact";r={**self.r,"staging_commit":base}
        state={"code_review":{"commit_sha":head,"status":"completed","has_unresolved_findings":False}}
        comments=[{"user":{"login":"chatgpt-codex-connector[bot]"},"body":"<!-- codex-review-state:v1 "+json.dumps(state)+" -->"}]
        routes={"pulls/7":{"merged":True,"base":{"ref":a.sync.STAGING},"head":{"repo":{"full_name":a.REPO},"sha":head},"merge_commit_sha":merge},
                "git/commits/"+merge:{"parents":[{"sha":base},{"sha":head}]},
                "pulls/7/files?per_page=100":[{"filename":a.MANIFEST}],"issues/7/comments?per_page=100":comments}
        with patch.object(a.sync,"api",side_effect=lambda path:routes[path]),patch.object(a,"git_file",return_value=manifest_bytes):
            self.assertEqual(a.verify_review(7,merge,r,manifest_bytes),merge)
            routes["pulls/7/files?per_page=100"].append({"filename":"unrelated.mjs"})
            with self.assertRaisesRegex(ValueError,"unrelated"):a.verify_review(7,merge,r,manifest_bytes)
            routes["pulls/7/files?per_page=100"].pop()
            comments[0]["user"]["login"]="ordinary-user"
            with self.assertRaisesRegex(ValueError,"review not confirmed"):a.verify_review(7,merge,r,manifest_bytes)
    def test_capsule_adapter_reuses_incremental_plan(self):
        contract=a.sync.capsule_contract
        capsule={"schema_version":1,"source_sha":"b"*40,"prior_release_sha":"c"*40,
                 "prior_worker_version":OLD,"documents":[contract.public_identity(self.y)]}
        raw=json.dumps(capsule).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":contract.SCOPE,
                                  "authorized":True,"authorized_target_sha":"b"*40,
                                  "capsule_sha256":contract.digest(raw)}).encode()
        frozen={"archive_pdf_paths":[]}
        result=a.sync.capsule_plan(raw,authorization,reg(self.x),reg(self.x,self.y),
                                  manifest(self.mx),frozen,reg(self.x),uni(self.x),
                                  "a"*40,"b"*40,123)
        self.assertEqual(result[1],[self.my])
        self.assertEqual(result[2:],[[],[],[]] if isinstance(result[2:],list) else ([],[],[]))
        target=reg(self.x,self.y)
        result=a.sync.capsule_plan(raw,authorization,target,target,manifest(self.mx,self.my),
                                  frozen,target,uni(self.x,self.y),"a"*40,"b"*40,123)
        self.assertEqual(result[1:],([],[],[],["doc-y"]))
        with self.assertRaises(ValueError):
            a.sync.capsule_plan(raw,authorization,reg(self.x),reg(self.x,self.y,doc("z")),
                                manifest(self.mx),frozen,reg(self.x),uni(self.x),
                                "a"*40,"b"*40,123)
    def test_trusted_attempt_artifact_identity_and_no_foreign_workflow(self):
        head="a"*40
        raw=b"exact receipt"
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as archive:
            archive.writestr("activation-attempt.json",raw)
        blob=buf.getvalue()
        run={"path":a.ATTEMPT_WORKFLOW,"head_branch":"main","head_sha":head,
             "event":"workflow_dispatch","run_attempt":1,
             "repository":{"full_name":a.REPO},"head_repository":{"full_name":a.REPO}}
        item={"id":12,"name":"cannainsider-activation-attempt-7-1","expired":False,
              "size_in_bytes":len(blob),"digest":"sha256:"+a.sha(blob)}
        routes={"actions/runs/7":run,"compare/"+head+"..."+head:{"status":"identical"},
                "actions/runs/7/artifacts?per_page=100":{"total_count":1,"artifacts":[item]},
                "actions/artifacts/12/zip":blob}
        with patch.object(a.sync,"api",side_effect=lambda path,**kw:routes[path]),patch.object(a.sync,"branch",return_value=head):
            self.assertEqual(a.trusted_attempt(7,1,head),raw)
            item["digest"]="sha256:"+"0"*64
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                a.trusted_attempt(7,1,head)
            run["head_branch"]="untrusted"
            with self.assertRaisesRegex(ValueError,"trusted main publisher"):
                a.trusted_attempt(7,1,head)
    def test_durable_adapter_reuses_existing_transaction(self):
        cap={"source_sha":"b"*40,"prior_release_sha":"c"*40,"prior_worker_version":OLD}
        p=a.sync.capsule_contract
        attempt=p.make_attempt(cap,"d"*40,"e"*40,b"capsule",b"manifest",b"config",NEW)
        state=[OLD];calls=[]
        def deploy(v):
            calls.append(v);state[0]=v
        with patch.object(a,"trusted_attempt",return_value=p.attempt_bytes(attempt)):
            self.assertEqual(a.activate_durable_attempt(attempt,7,1,"f"*40,
                lambda:state[0],deploy,lambda v:v==NEW,lambda v:v==OLD,lambda:None),True)
        self.assertEqual(calls,[NEW])
        with patch.object(a,"trusted_attempt",return_value=b"bad"):
            with self.assertRaises(ValueError):
                a.activate_durable_attempt(attempt,7,1,"f"*40,lambda:state[0],
                    deploy,lambda v:True,lambda v:True,lambda:None)
        self.assertEqual(calls,[NEW])
    def code_only_config(self):
        return {"name":a.WORKER,"main":"versioned-preview-worker.mjs",
                "r2_buckets":[{"binding":"PUBLIC_PDF","bucket_name":a.sync.BUCKET,"jurisdiction":"eu"}],
                "routes":[{"pattern":"cannainsider.eu/*"},{"pattern":"www.cannainsider.eu/*"}],
                "assets":{"binding":"ASSETS","run_worker_first":True},
                "version_metadata":{"binding":"CF_VERSION_METADATA"},
                "d1_databases":[{"binding":"DB","database_id":"example"}],
                "compatibility_date":"2026-01-01","compatibility_flags":[]}
    def test_asset_release_classifier_keeps_document_fast_path(self):
        self.assertEqual(a.classify_asset_release({
            "documents/x.pdf","web/documents/x.pdf","data/documents-2026.json",
            "web/data/documents-2026.json",".source-commit","web/.source-commit"}),"document-only")

    def test_asset_release_classifier_allows_only_article_navigation_surface(self):
        self.assertEqual(a.classify_asset_release({
            "zpravy/15122026-014.html","news/15122026-014.html","news-feed.js","index.html"}),
            "approved-web-change")
        with self.assertRaisesRegex(ValueError,"unreviewed asset release scope"):
            a.classify_asset_release({"scripts/routine_publication.py","index.html"})

    def test_audited_web_asset_delta_is_narrow_and_exact(self):
        old={"index.html":{"type":"blob","mode":"100644","sha":"1"*40},
             "documents/x.pdf":{"type":"blob","mode":"100644","sha":"2"*40}}
        new={**old,"index.html":{"type":"blob","mode":"100644","sha":"3"*40},
             "zpravy/15122026-014.html":{"type":"blob","mode":"100644","sha":"4"*40}}
        with patch.object(a.sync,"release_tree",side_effect=[old,new]):
            mode,entries=a.audited_web_asset_delta("a"*40,"b"*40)
        self.assertEqual(mode,"approved-web-change")
        self.assertEqual(set(entries),{"index.html","zpravy/15122026-014.html"})
        bad={**new,"scripts/unrelated.py":{"type":"blob","mode":"100644","sha":"5"*40}}
        with patch.object(a.sync,"release_tree",side_effect=[old,bad]):
            with self.assertRaisesRegex(ValueError,"unreviewed asset release scope"):
                a.audited_web_asset_delta("a"*40,"b"*40)

    def test_audited_web_anchor_pins_trusted_audit_artifact(self):
        capsule={"web_assets":{"source_sha":"b"*40,"audit_run":77,"artifact_sha256":"a"*64,
                 "paths":["index.html","zpravy/15122026-014.html"]}}
        run={"head_sha":"b"*40}
        artifacts={"artifacts":[{"id":9,"name":"trusted-public-tree-"+"b"*40,
                    "digest":"sha256:"+"a"*64,"expired":False}]}
        auth={"authorized":True,"authorization_scope":"publish-evidence-lab-gh-pages","authorized_target_sha":"b"*40}
        with patch.object(a.sync,"run_checked",return_value=run), \
             patch.object(a.sync,"api",return_value=artifacts), \
             patch.object(a.sync,"json_raw",return_value=auth), \
             patch.object(a.sync,"branch",return_value="c"*40):
            web,artifact=a.audited_web_anchor(capsule)
        self.assertEqual(web["audit_run"],77)
        self.assertEqual(artifact["id"],9)

    def test_direct_web_anchor_requires_exact_protected_capsule(self):
        capsule={"source_sha":"b"*40,"documents":[],"web_assets":{"source_sha":"b"*40,
                 "audit_run":77,"artifact_sha256":"a"*64,"paths":["index.html"]}}
        run={"head_sha":"b"*40}
        artifacts={"artifacts":[{"id":9,"name":"trusted-public-tree-"+"b"*40,
                    "digest":"sha256:"+"a"*64,"expired":False}]}
        with patch.object(a.sync,"run_checked",return_value=run), \
             patch.object(a.sync,"api",return_value=artifacts), \
             patch.object(a.sync,"direct_authorization",return_value=(capsule,b"exact")) as verify, \
             patch.object(a.sync,"json_raw",side_effect=AssertionError("legacy writer must not be used")):
            web,item=a.audited_web_anchor(capsule,"c"*40,b"capsule")
            verify.assert_called_once_with("c"*40,b"capsule")
            self.assertEqual(item["id"],9)
        with patch.object(a.sync,"run_checked",return_value=run), \
             patch.object(a.sync,"api",return_value=artifacts), \
             patch.object(a.sync,"direct_authorization",return_value=({},b"wrong")):
            with self.assertRaises(ValueError):
                a.audited_web_anchor(capsule,"c"*40,b"capsule")

    def test_audited_web_projection_selects_release_site_and_rejects_tampering(self):
        source="b"*40
        home=b'<div class="justice-slalom-shell state-love-shell home-rollup justice-slalom state-love-panel"></div><a data-nav-current-article href="zpravy/15122026-014.html">Latest</a>'
        en=b'<a data-nav-current-article href="news/15122026-014.html">Latest</a>'
        paths=["index.html","en.html","zpravy/15122026-014.html","news/15122026-014.html"]
        files={"release-site/index.html":home,"release-site/en.html":en,
               "release-site/zpravy/15122026-014.html":b"CZ",
               "release-site/news/15122026-014.html":b"EN",
               "release-site/.source-commit":source.encode(),
               "release-site/web/.source-commit":source.encode(),
               "project-memory/private.json":b"not a public asset",
               "web/index.html":b"wrong tree"}
        def archive(entries):
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,"w") as z:
                for p,data in entries.items():z.writestr(p,data)
            return stream.getvalue()
        with tempfile.TemporaryDirectory() as tmp:
            dest=pathlib.Path(tmp)/"public"
            raw=archive(files)
            web={"source_sha":source,"artifact_sha256":a.sha(raw),"paths":paths}
            probes=a.audited_web_projection(raw,web,dest)
            self.assertEqual((dest/"index.html").read_bytes(),home)
            self.assertFalse((dest/"project-memory").exists())
            self.assertEqual(len(probes),len(a.sync.HOSTS)*len(paths))
            self.assertEqual(probes[(a.sync.HOSTS[0],"/snapshot/news/15122026-014.html")],a.sha(b"EN"))
            for entries in ({**files,"../escape":b"x"},{**files,"release-site/web/.source-commit":b"wrong"},
                            {k:v for k,v in files.items() if k!="release-site/news/15122026-014.html"}):
                bad=archive(entries)
                with self.assertRaises(ValueError):
                    a.audited_web_projection(bad,{**web,"artifact_sha256":a.sha(bad)},pathlib.Path(tmp)/"bad")
            with self.assertRaises(ValueError):
                a.audited_web_projection(raw,{**web,"artifact_sha256":"0"*64},pathlib.Path(tmp)/"bad")

    def test_web_upload_uses_valid_routes_strict_dry_run_and_single_api_path(self):
        from types import SimpleNamespace
        cfg={"main":"versioned-preview-worker.mjs","assets":{"binding":"ASSETS"},
             "routes":[{"pattern":"cannainsider.eu/*"},{"pattern":"www.cannainsider.eu/*"}]}
        before=json.loads(json.dumps(cfg))
        args=SimpleNamespace(checkout=HERE,wrangler=HERE/"wrangler.js")
        web={"source_sha":"b"*40}
        calls=[]
        def run(command,**kw):
            upload_cfg=json.loads(pathlib.Path(command[command.index("--config")+1]).read_text())
            self.assertEqual(upload_cfg["routes"],["cannainsider.eu/*","www.cannainsider.eu/*"])
            self.assertIn("--strict",command)
            self.assertIn("--keep-vars",command)
            self.assertIn("--dry-run",command)
            self.assertNotIn("WRANGLER_OUTPUT_FILE_PATH",kw["env"])
            calls.append("dry-run")
        def strict(bundle,assets):
            self.assertEqual(bundle,b"worker")
            self.assertEqual(assets.name,"public")
            calls.append("strict-api")
            return NEW
        with patch.object(a.sync,"api",return_value=b"archive"),patch.object(a,"audited_web_projection",return_value={"probe":"digest"}), \
             patch.object(a,"build_keep_assets_bundle",return_value=b"worker"),patch.object(a,"cli",side_effect=run):
            self.assertEqual(a.upload_audited_web_assets(args,cfg,web,{"id":7},"tag",lambda:None,b"manifest","c"*40,strict),
                             (NEW,{"probe":"digest"}))
            self.assertEqual(cfg,before)
            self.assertEqual(calls,["dry-run","strict-api"])
            with self.assertRaises(ValueError):
                a.upload_audited_web_assets(args,{**cfg,"routes":[{"pattern":"other.example/*"}]},web,{"id":7},
                                            "tag",lambda:None,b"manifest","c"*40,strict)
            self.assertEqual(calls,["dry-run","strict-api"])
        with patch.object(a.sync,"api",return_value=b"archive"),patch.object(a,"audited_web_projection",return_value={}), \
             patch.object(a,"build_keep_assets_bundle",return_value=b"worker"),patch.object(a,"cli",side_effect=RuntimeError("dry-run failed")) as runner:
            with self.assertRaisesRegex(RuntimeError,"dry-run failed"):
                a.upload_audited_web_assets(args,cfg,web,{"id":7},"tag",lambda:None,b"manifest","c"*40,strict)
            self.assertEqual(runner.call_count,1)
            self.assertEqual(calls,["dry-run","strict-api"])

    def test_asset_manifest_exact_bytes_aliases_and_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            for name in ("index.html","en.html","style.css"):
                (root/name).write_bytes(b"identical")
            manifest,objects=a.asset_manifest(root)
            self.assertEqual(set(manifest),{"/index.html","/en.html","/style.css"})
            self.assertEqual(manifest["/index.html"],manifest["/en.html"])
            self.assertNotEqual(manifest["/index.html"],manifest["/style.css"])
            digest=manifest["/index.html"]["hash"]
            self.assertEqual(len(digest),32)
            self.assertEqual(objects[digest][:3],(a.sha(b"identical"),9,"text/html"))
            body,ctype=a.asset_bucket_multipart([digest],objects)
            self.assertIn(b'name="'+digest.encode()+b'"',body)
            self.assertIn(b"Content-Type: text/html",body)
            self.assertIn(a.base64.b64encode(b"identical"),body)
            self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
            objects[digest][3].write_bytes(b"modified!")
            with self.assertRaisesRegex(ValueError,"bytes changed"):
                a.asset_bucket_multipart([digest],objects)

    def test_asset_manifest_refuses_special_controls_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/"index.html").write_bytes(b"x")
            for name in (".assetsignore","_headers","_redirects","_worker.js"):
                path=root/name;path.write_bytes(b"x")
                with self.assertRaisesRegex(ValueError,"special asset controls"):
                    a.asset_manifest(root)
                path.unlink()
            path=root/"unreviewed";path.symlink_to(root/"index.html")
            with self.assertRaisesRegex(ValueError,"symlink"):
                a.asset_manifest(root)

    def test_asset_inventory_requires_complete_provider_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp)
            (root/"index.html").write_bytes(b"one")
            (root/"en.html").write_bytes(b"two")
            manifest,_=a.asset_manifest(root);keys=[v["hash"] for v in manifest.values()]
            calls=[]
            def session(body):
                self.assertEqual(json.loads(body),{"manifest":manifest})
                return 200,{"jwt":"upload.jwt","buckets":[[keys[0]],[keys[1]]]}
            def bucket(jwt,body,ctype):
                self.assertEqual(jwt,"upload.jwt");calls.append(body)
                return (202,None) if len(calls)==1 else (201,{"jwt":"completion.jwt"})
            self.assertEqual(a.upload_asset_inventory(root,session,bucket,lambda:None),"completion.jwt")
            self.assertEqual(len(calls),2)
            for buckets in ([[keys[0],keys[0]]],[[keys[0]],["foreign"]],[[]],["malformed"]):
                with self.assertRaises(ValueError):
                    a.upload_asset_inventory(root,lambda body:(200,{"jwt":"upload.jwt","buckets":buckets}),
                        lambda *args:self.fail("invalid bucket must not upload"),lambda:None)
            self.assertEqual(a.upload_asset_inventory(root,lambda body:(200,{"jwt":"cached.jwt","buckets":[]}),
                lambda *args:self.fail("empty buckets"),lambda:None),"cached.jwt")
            for response in ((201,{"jwt":"premature.jwt"}),(202,{"jwt":"premature.jwt"}),(200,None)):
                with self.assertRaises(ValueError):
                    a.upload_asset_inventory(root,session,lambda *args:response,lambda:None)
            with self.assertRaisesRegex(ValueError,"completion"):
                a.upload_asset_inventory(root,lambda body:(200,{"jwt":"upload.jwt","buckets":[[keys[0]]]}),
                    lambda *args:(202,None),lambda:None)

    def test_strict_web_version_guards_config_and_latest_before_and_after_upload(self):
        bindings=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text"}]
        cfg=self.code_only_config();tag="mirror-"+"a"*40
        cfg["assets"].update(html_handling="none",not_found_handling="none")
        latest=[OLD];active=[OLD];events=[];changed=[None]
        def meta(v):
            assets={"serve_directly":False,"raw_run_worker_first":True,"base_path":"/"}
            if v==NEW:assets.update(html_handling="none",not_found_handling="none")
            return {"id":v,"annotations":{"workers/tag":tag},
                "resources":{"bindings":bindings,"script_runtime":{"compatibility_date":"2026-01-01","assets":assets}}}
        def configuration(v):
            return ({**cfg,"compatibility_date":"2026-02-02"} if changed[0]==v else cfg),bindings
        def upload(body,ctype):
            self.assertNotIn(b'"keep_assets"',body)
            self.assertIn(b'"jwt":"completion.jwt"',body)
            self.assertIn(b'"type":"inherit"',body)
            self.assertIn(b'"run_worker_first":true',body)
            events.append("version");latest[0]=NEW
            return {"id":NEW}
        def session(body):
            events.append("session")
            return 200,{"jwt":"completion.jwt","buckets":[]}
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);(root/"index.html").write_bytes(b"article")
            def go(s=session):
                return a.upload_strict_version(OLD,lambda:active[0],lambda:latest[0],meta,upload,cfg,
                    bindings,b"worker",tag,lambda:None,asset_directory=root,asset_session=s,
                    asset_bucket=lambda *args:self.fail("unexpected bucket"),configuration=configuration)
            changed[0]=OLD
            with self.assertRaisesRegex(ValueError,"configuration changed"):go()
            self.assertEqual(events,[])
            changed[0]=None;latest[0]=FOREIGN
            with self.assertRaisesRegex(ValueError,"not latest"):go()
            self.assertEqual(events,[])
            latest[0]=OLD
            def drifting_session(body):
                latest[0]=FOREIGN
                return session(body)
            with self.assertRaisesRegex(ValueError,"not latest"):go(drifting_session)
            self.assertEqual(events,["session"])
            latest[0]=OLD;events.clear()
            self.assertEqual(go(),NEW)
            self.assertEqual(events,["session","version"])
            self.assertEqual(active[0],OLD)
            with self.assertRaises(ValueError):go()
            self.assertEqual(events,["session","version"])
            latest[0]=OLD;events.clear();changed[0]=NEW
            with self.assertRaisesRegex(ValueError,"routing or resource IDs changed"):go()
            self.assertEqual(events,["session","version"])
            self.assertEqual(active[0],OLD)

    def test_web_resource_metadata_only_allows_explicit_none_serialization(self):
        import copy
        cfg=self.code_only_config()
        cfg["assets"].update(html_handling="none",not_found_handling="none")
        prior={"bindings":[{"name":"ASSETS","type":"assets"}],"script_runtime":{
            "compatibility_date":"2026-01-01","usage_model":"standard",
            "assets":{"serve_directly":False,"raw_run_worker_first":True,"base_path":"/"}}}
        candidate=copy.deepcopy(prior)
        candidate["script_runtime"]["assets"].update(html_handling="none",not_found_handling="none")
        a.verify_uploaded_resources(prior,candidate,cfg,web_assets=True)
        a.verify_uploaded_resources(prior,prior,cfg)
        a.verify_uploaded_resources(candidate,candidate,cfg,web_assets=True)
        with self.assertRaisesRegex(ValueError,"script_runtime"):
            a.verify_uploaded_resources(prior,candidate,cfg)
        for key in ("html_handling","not_found_handling"):
            approved=copy.deepcopy(cfg);del approved["assets"][key]
            with self.assertRaises(ValueError):
                a.verify_uploaded_resources(prior,candidate,approved,web_assets=True)
            bad=copy.deepcopy(prior);bad["script_runtime"]["assets"][key]="different"
            with self.assertRaises(ValueError):
                a.verify_uploaded_resources(bad,candidate,cfg,web_assets=True)
        for key,value in (("html_handling","auto-trailing-slash"),("not_found_handling","single-page-application"),
                          ("serve_directly",True),("raw_run_worker_first",False),("base_path","/other")):
            bad=copy.deepcopy(candidate);bad["script_runtime"]["assets"][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                a.verify_uploaded_resources(prior,bad,cfg,web_assets=True)
        bad=copy.deepcopy(candidate);bad["script_runtime"]["usage_model"]="different"
        with self.assertRaises(ValueError):
            a.verify_uploaded_resources(prior,bad,cfg,web_assets=True)
        bad=copy.deepcopy(candidate);bad["bindings"]=[]
        with self.assertRaisesRegex(ValueError,"bindings"):
            a.verify_uploaded_resources(prior,bad,cfg,web_assets=True)

    def test_asset_and_version_api_use_only_allowlisted_provider_endpoints(self):
        from unittest.mock import MagicMock
        account="a"*32;token="fake.account.token";jwt="fake.upload.jwt"
        response=MagicMock()
        response.__enter__.return_value=response
        response.status=200
        response.read.return_value=b'{"success":true,"errors":[],"result":{"jwt":"fake.completion","buckets":[]}}'
        opener=MagicMock();opener.open.return_value=response
        with patch.object(a.urllib.request,"build_opener",return_value=opener) as build:
            self.assertEqual(a.cf_asset_api(account,token,"session",b"{}","application/json")[0],200)
            req=opener.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://api.cloudflare.com/client/v4/accounts/"+account+
                "/workers/scripts/"+a.WORKER+"/assets-upload-session")
            self.assertEqual(req.get_method(),"POST")
            self.assertEqual(req.get_header("Authorization"),"Bearer "+token)
            self.assertIsInstance(build.call_args.args[0],a.NoRedirect)
            a.cf_asset_api(account,jwt,"bucket",b"multipart","multipart/form-data; boundary=example")
            req=opener.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://api.cloudflare.com/client/v4/accounts/"+account+"/workers/assets/upload?base64=true")
            self.assertEqual(req.get_header("Authorization"),"Bearer "+jwt)
            a.cf_version_api(account,token,"POST","?bindings_inherit=strict",b"multipart","multipart/form-data")
            req=opener.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://api.cloudflare.com/client/v4/accounts/"+account+
                "/workers/scripts/"+a.WORKER+"/versions?bindings_inherit=strict")
            self.assertEqual(req.get_method(),"POST")
            count=opener.open.call_count
            for operation in ("deploy","script","other"):
                with self.assertRaises(ValueError):a.cf_asset_api(account,token,operation,b"{}","application/json")
            with self.assertRaises(ValueError):a.cf_version_api(account,token,"PUT","")
            with self.assertRaises(ValueError):a.cf_version_api(account,token,"POST","")
            self.assertEqual(opener.open.call_count,count)

    def test_asset_mode_cannot_weaken_keep_assets_contract(self):
        bindings=[{"name":"ASSETS","type":"assets"}]
        metadata=a.keep_assets_metadata(self.code_only_config(),bindings,bindings,"mirror-"+"a"*40)
        metadata["assets"]["jwt"]="completion.jwt"
        with self.assertRaises(ValueError):a.version_multipart(metadata,b"worker")
        with self.assertRaises(ValueError):a.audited_assets_version_multipart(metadata,b"worker")
        del metadata["keep_assets"]
        self.assertIn(b'"jwt":"completion.jwt"',a.audited_assets_version_multipart(metadata,b"worker")[0])
        del metadata["assets"]["jwt"]
        with self.assertRaises(ValueError):a.audited_assets_version_multipart(metadata,b"worker")

    def test_snapshot_accept_is_limited_to_archival_bytes(self):
        for path in ("/snapshot/index.html","/index.html","/api/release"):
            url=a.sync.HOSTS[0]+path
            with patch.object(a.urllib.request,"urlopen") as op:
                r=op.return_value.__enter__.return_value
                r.status=200;r.geturl.return_value=url;r.headers={"X-CannaInsider-Version":OLD}
                r.read.return_value=b"fixture"
                self.assertEqual(a.read_public(a.sync.HOSTS[0],path,OLD)[0],b"fixture")
                self.assertEqual(op.call_args.args[0].get_header("Accept"),"application/octet-stream" if path.startswith("/snapshot/") else None)
                r.headers={}
                with self.assertRaises(ValueError):a.read_public(a.sync.HOSTS[0],path,OLD)

    def test_injected_snapshot_bytes_rejected_even_with_correct_visible_link(self):
        path="/snapshot/index.html"
        b=b'<a data-nav-current-article href="zpravy/15122026-014.html">Latest</a>'
        with patch.object(a,"read_public",return_value=(b+b"<script></script>",{})):
            with self.assertRaisesRegex(ValueError,"snapshot/index.html"):
                a.verify_web_readback({(host,path):a.sha(b) for host in a.sync.HOSTS},OLD,web={"paths":["index.html"]})

    def test_web_resume_requires_both_hosts_and_unchanged_document_authority(self):
        cap={"web_assets":{"paths":["index.html"]},"prior_release_sha":"a"*40,"prior_worker_version":OLD,"documents":[]}
        record={"target_sha":"a"*40,"prior_version":OLD,"new_version":NEW}
        receipt={"status":"no_append_delta","added":[],"pending_activation":[],"deferred":[],"r2_readback":[]}
        probes={(h,"/snapshot/index.html"):"b"*64 for h in a.sync.HOSTS}
        def verify(c=cap,r=record,s=receipt,m="nothing_new",d=(),p=probes):
            return a.web_resume_record(c,r,s,m,d,p)
        self.assertEqual(len(verify()["snapshots"]),2)
        for kwargs in (dict(c=dict(cap,documents=[{}])),dict(r=dict(record,target_sha="f"*40)),
                       dict(r=dict(record,prior_version=NEW)),dict(s=dict(receipt,added=["x"])),
                       dict(m="append"),dict(d=[{}]),dict(p=dict(list(probes.items())[:1])),
                       dict(p={k:"" for k in probes})):
            with self.assertRaises(ValueError):verify(**kwargs)

    def test_web_readback_checks_raw_snapshot_and_dynamic_public_projection(self):
        article=b'<style>p{color:black}</style><article><pre>exact text</pre><a href="x">link</a></article>'
        home=b'<a data-nav-current-article href="zpravy/15122026-014.html">Latest</a>'
        raw={"/snapshot/index.html":home,"/snapshot/zpravy/15122026-014.html":article}
        live={"/index.html":home+b"<p>dynamic registry</p>","/zpravy/15122026-014.html":article}
        probes={(host,p):a.sha(v) for host in a.sync.HOSTS for p,v in raw.items()}
        web={"paths":["index.html","zpravy/15122026-014.html"]}
        def get(h,p,v):return (raw[p] if p in raw else live[p],{})
        with patch.object(a,"read_public",side_effect=get):
            a.verify_web_readback(probes,OLD,web=web)
            live["/zpravy/15122026-014.html"]=article.replace(b"exact text",b"changed")
            with self.assertRaises(ValueError):a.verify_web_readback(probes,OLD,web=web)
            live["/zpravy/15122026-014.html"]=article
            live["/index.html"]=home.replace(b"15122026",b"11092026")
            with self.assertRaises(ValueError):a.verify_web_readback(probes,OLD,web=web)

    def test_web_only_source_keeps_document_revision_and_exact_audit_source(self):
        cap={"source_sha":"a"*40,"documents":[],"web_assets":{"source_sha":"a"*40}}
        self.assertEqual(a.sync.authorized_release_source(cap,"b"*40,"b"*40,"c"*40),"a"*40)
        with self.assertRaises(ValueError):
            a.sync.authorized_release_source(cap,"b"*40,"d"*40,"c"*40)
        with self.assertRaises(ValueError):
            a.sync.authorized_release_source({**cap,"web_assets":{"source_sha":"e"*40}},"b"*40,"b"*40,"c"*40)
        with self.assertRaises(ValueError):
            a.sync.authorized_release_source({"source_sha":"a"*40,"documents":[{}]},"b"*40,"d"*40,"c"*40)

    def test_keep_assets_payload_no_local_archive_or_secrets(self):
        cfg=self.code_only_config()
        bindings=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text","text":"private-value"}]
        expected=[{"name":"ASSETS","type":"assets"},{"name":"TOKEN","type":"secret_text"}]
        meta=a.keep_assets_metadata(cfg,bindings,expected,"mirror-"+"a"*40)
        self.assertIs(meta["keep_assets"],True)
        self.assertEqual(meta["assets"],{"config":{"run_worker_first":True}})
        self.assertNotIn("jwt",meta["assets"])
        self.assertNotIn("private-value",json.dumps(meta))
        self.assertIn({"name":"TOKEN","type":"inherit"},meta["bindings"])
        body,ctype=a.version_multipart(meta,b"export default {}")
        self.assertIn(b'"keep_assets":true',body)
        self.assertIn(b'export default {}',body)
        self.assertNotIn(b"private-value",body)
        self.assertTrue(ctype.startswith("multipart/form-data; boundary="))
        cfg["assets"]["directory"]="/old/archive"
        with self.assertRaises(ValueError):
            a.keep_assets_metadata(cfg,bindings,expected,"mirror-"+"a"*40)
    def test_keep_assets_upload_guards_and_no_traffic_switch(self):
        bindings=[{"name":"ASSETS","type":"assets"}]
        resources={"bindings":bindings,"script_runtime":{"compatibility_date":"2026-01-01"}}
        tag="mirror-"+"a"*40
        latest=[OLD]; calls=[]
        def metadata(v):
            return {"id":v,"resources":resources,"annotations":{"workers/tag":tag}}
        def upload(body,ctype):
            calls.append(body);latest[0]=NEW
            return {"id":NEW}
        def go():
            return a.upload_keep_assets(OLD,lambda:OLD,lambda:latest[0],metadata,upload,
                self.code_only_config(),bindings,b"export default {}",tag,lambda:None)
        latest[0]=FOREIGN
        with self.assertRaisesRegex(ValueError,"not latest"):
            go()
        self.assertEqual(calls,[])
        latest[0]=OLD
        self.assertEqual(go(),NEW)
        self.assertEqual(len(calls),1)
        with self.assertRaises(ValueError):
            go()
        self.assertEqual(len(calls),1)
    def test_keep_assets_reject_provider_runtime_drift(self):
        bindings=[{"name":"ASSETS","type":"assets"}]; latest=[OLD]
        tag="mirror-"+"a"*40
        def meta(v):
            return {"id":v,"annotations":{"workers/tag":tag},
                    "resources":{"bindings":bindings,"script_runtime":{"compatibility_date":v}}}
        def upload(body,ctype):
            latest[0]=NEW
            return {"id":NEW}
        with self.assertRaisesRegex(ValueError,"script_runtime"):
            a.upload_keep_assets(OLD,lambda:OLD,lambda:latest[0],meta,upload,
                self.code_only_config(),bindings,b"export default {}",tag,lambda:None)
    def test_sanitize_exact_live_config(self):
        rows=[{"name":"ASSETS","type":"assets"},{"name":"DB","type":"d1","database_id":OLD},
              {"name":"PUBLIC_PDF","type":"r2_bucket","bucket_name":a.sync.BUCKET,"jurisdiction":"eu"},
              {"name":"CF_VERSION_METADATA","type":"version_metadata"},
              {"name":"PRIVATE_VALUE","type":"plain_text","text":"do-not-export"},
              {"name":"SECRET","type":"secret_text","text":"private-secret"}]
        worker={"name":a.WORKER}
        v={"id":OLD,"bindings":rows,"compatibility_date":"2026-01-01T00:00:00Z",
           "compatibility_flags":[],"assets":{"config":{"run_worker_first":True,
           "html_handling":"auto-trailing-slash"},"jwt":"never-export"},"author_email":"private@example.test"}
        routes=[{"pattern":p,"script":a.WORKER} for p in ("cannainsider.eu/*","www.cannainsider.eu/*")]
        cfg,bindings=a.sanitize_live_config(worker,v,routes,OLD)
        self.assertEqual(cfg["compatibility_date"],"2026-01-01")
        omitted={k:value for k,value in v.items() if k!="compatibility_flags"}
        self.assertEqual(a.sanitize_live_config(worker,omitted,routes,OLD),(cfg,bindings))
        explicit={**v,"compatibility_flags":["nodejs_compat"]}
        self.assertEqual(a.sanitize_live_config(worker,explicit,routes,OLD)[0]["compatibility_flags"],["nodejs_compat"])
        for malformed in (None,"nodejs_compat",[1],["BAD FLAG"]):
            with self.assertRaises(ValueError):
                a.sanitize_live_config(worker,{**v,"compatibility_flags":malformed},routes,OLD)
        self.assertEqual(cfg["d1_databases"][0]["database_id"],OLD)
        self.assertEqual(cfg["assets"]["html_handling"],"auto-trailing-slash")
        serial=json.dumps([cfg,bindings])
        for private in ("do-not-export","private-secret","never-export","private@example.test"):
            self.assertNotIn(private,serial)
        self.assertIn({"name":"SECRET","type":"secret_text"},bindings)
        with self.assertRaises(ValueError):
            a.sanitize_live_config(worker,{**v,"id":NEW},routes,OLD)
        with self.assertRaises(ValueError):
            a.sanitize_live_config(worker,v,routes[:1],OLD)
        with self.assertRaises(ValueError):
            a.sanitize_live_config(worker,{**v,"assets":{"config":{}}},routes,OLD)
    def direct_cap(self):
        return {"schema_version":1,"source_sha":"b"*40,"prior_release_sha":"c"*40,
                "prior_worker_version":OLD,"documents":[a.sync.capsule_contract.public_identity(self.y)]}
    def test_direct_plan_exact_append_and_noop(self):
        cap=self.direct_cap()
        status,target=a.sync.direct_plan(cap,reg(self.x),reg(self.y),reg(self.x),uni(self.x))
        self.assertEqual(status,"prepared")
        self.assertEqual(target,reg(self.x,self.y))
        self.assertEqual(a.sync.direct_plan(cap,target,reg(self.y),target,uni(self.x,self.y)),
                         ("nothing_new",target))
        for source in (reg(self.y,doc("z")),reg({**self.y,"public":{**self.y["public"],"sha256":"0"*64}})):
            with self.assertRaises(ValueError):
                a.sync.direct_plan(cap,reg(self.x),source,reg(self.x),uni(self.x))
        with self.assertRaises(ValueError):
            a.sync.direct_plan(cap,target,reg(self.y),reg(self.x),uni(self.x))
    def test_direct_source_reads_only_new_pdf_and_reuses_alias_blob(self):
        s=a.sync;cap=self.direct_cap();auth="a"*40;prior="c"*40
        pdf=b"%PDF-1.4 y";blob=s.git_object_sha(pdf)
        old=json.dumps(reg(self.x)).encode()
        base={"documents/x.pdf":{"type":"blob","mode":"100644","sha":"d"*40}}
        source={s.SOURCE_PREFIX+"data/documents-2026.json":{"type":"blob","mode":"100644","sha":"e"*40},
                s.SOURCE_PREFIX+"documents/y.pdf":{"type":"blob","mode":"100644","sha":blob}}
        receipt={"status":"live_readback_verified","target_sha":prior,"runtime_version":OLD}
        reads=[]
        def get(rel,tree):
            reads.append(rel)
            if tree is base:
                self.assertIn(rel,("data/documents-2026.json","web/data/documents-2026.json"))
                return old
            if rel.endswith("documents-2026.json"):return json.dumps(reg(self.y)).encode()
            self.assertEqual(rel,s.SOURCE_PREFIX+"documents/y.pdf")
            return pdf
        with patch.object(s,"direct_authorization",return_value=(cap,b"auth")),patch.object(s,"receipt_for",return_value=receipt),patch.object(s,"live_registry",return_value=(OLD,reg(self.x),uni(self.x))),patch.object(s,"release_tree",side_effect=lambda ref:base if ref==prior else source),patch.object(s,"git_blob",side_effect=get):
            _,_,_,status,target,_,entries,new_blobs=s.direct_inputs(auth,b"capsule",7)
        self.assertEqual(status,"prepared")
        self.assertEqual(entries["documents/y.pdf"],blob)
        self.assertEqual(entries["web/documents/y.pdf"],blob)
        self.assertEqual(len(entries),6)
        self.assertEqual(len(new_blobs),2)
        self.assertNotIn("documents/x.pdf",reads)
        self.assertEqual(target,reg(self.x,self.y))
    def test_direct_revision_preserves_every_other_tree_entry(self):
        s=a.sync
        old={"documents/x.pdf":{"mode":"100644","type":"blob","sha":"a"*40}}
        entries={"documents/y.pdf":"b"*40,"web/documents/y.pdf":"b"*40}
        actual={**old,**{p:{"mode":"100644","type":"blob","sha":h} for p,h in entries.items()}}
        s.verify_revision_tree(old,actual,entries)
        with self.assertRaises(ValueError):
            s.verify_revision_tree(old,{**actual,"unrelated":{"mode":"100644","type":"blob","sha":"c"*40}},entries)
        with self.assertRaises(ValueError):
            s.verify_revision_tree(old,{**actual,"documents/x.pdf":{"mode":"100644","type":"blob","sha":"c"*40}},entries)
    def test_web_only_authorization_needs_no_document_source_handoff(self):
        s=a.sync;auth="a"*40;source="b"*40;parent="f"*40
        cap={"schema_version":1,"source_sha":source,"prior_release_sha":"c"*40,
             "prior_worker_version":OLD,"documents":[],
             "web_assets":{"source_sha":source,"audit_run":77,"artifact_sha256":"d"*64,
                           "paths":["index.html","zpravy/15122026-014.html"]}}
        raw=json.dumps(cap).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":s.capsule_contract.SCOPE,
              "authorized":True,"authorized_target_sha":source,"capsule_sha256":s.digest(raw)}).encode()
        routes={"git/commits/"+auth:{"parents":[{"sha":parent}]},
                "compare/"+parent+"..."+auth:{"status":"ahead","total_commits":1,"files":[
                    {"filename":s.AUTH_PATH,"status":"modified"},{"filename":s.CAPSULE_PATH,"status":"modified"}]}}
        with patch.object(s,"branch",return_value=auth), \
             patch.object(s,"raw",side_effect=lambda p,ref:authorization if p==s.AUTH_PATH else raw), \
             patch.object(s,"api",side_effect=lambda p:routes[p]):
            self.assertEqual(s.direct_authorization(auth,raw)[0],cap)
        cap["web_assets"]["source_sha"]="e"*40
        bad=json.dumps(cap).encode()
        bad_auth=json.dumps({"schema_version":1,"authorization_scope":s.capsule_contract.SCOPE,
              "authorized":True,"authorized_target_sha":source,"capsule_sha256":s.digest(bad)}).encode()
        with patch.object(s,"branch",return_value=auth), \
             patch.object(s,"raw",side_effect=lambda p,ref:bad_auth if p==s.AUTH_PATH else bad), \
             patch.object(s,"api",side_effect=lambda p:routes[p]), \
             self.assertRaisesRegex(ValueError,"web-only source differs"):
            s.direct_authorization(auth,bad)

    def test_direct_authorization_isolated_source_and_authorization_commits(self):
        s=a.sync;cap=self.direct_cap();auth="a"*40;source="b"*40;parent="f"*40
        raw=json.dumps(cap).encode()
        authorization=json.dumps({"schema_version":1,"authorization_scope":s.capsule_contract.SCOPE,
              "authorized":True,"authorized_target_sha":source,"capsule_sha256":s.digest(raw)}).encode()
        routes={"git/commits/"+auth:{"parents":[{"sha":source}]},
                "compare/"+source+"..."+auth:{"status":"ahead","total_commits":1,"files":[
                    {"filename":s.AUTH_PATH,"status":"modified"},{"filename":s.CAPSULE_PATH,"status":"modified"}]},
                "git/commits/"+source:{"parents":[{"sha":parent}]},
                "compare/"+parent+"..."+source:{"status":"ahead","total_commits":1,"files":[
                    {"filename":s.SOURCE_PREFIX+"documents/y.pdf","status":"added"}]}}
        with patch.object(s,"branch",return_value=auth),patch.object(s,"raw",side_effect=lambda p,ref:authorization if p==s.AUTH_PATH else raw),patch.object(s,"api",side_effect=lambda p:routes[p]):
            self.assertEqual(s.direct_authorization(auth,raw)[0],cap)
            routes["compare/"+parent+"..."+source]["files"].append({"filename":"unrelated.py","status":"modified"})
            with self.assertRaisesRegex(ValueError,"source handoff changes unrelated"):
                s.direct_authorization(auth,raw)
    def test_direct_noop_creates_no_git_objects(self):
        s=a.sync;cap=self.direct_cap()
        with patch.object(s,"direct_inputs",return_value=(cap,7,{"target_sha":"c"*40},"nothing_new",reg(self.x,self.y),{}, {},{})),patch.object(s,"write_api") as write:
            result=s.make_direct_revision("a"*40,b"capsule",7,True)
            self.assertEqual(result["status"],"nothing_new")
            write.assert_not_called()
    def test_prior_manifest_is_bound_to_successful_receipt(self):
        s=a.sync;raw=b"exact manifest"
        with patch.object(s,"trusted_artifact",return_value=raw):
            self.assertEqual(s.prior_manifest_bytes(7,{"manifest_sha256":s.digest(raw)},None),raw)
            with self.assertRaises(ValueError):s.prior_manifest_bytes(7,{"manifest_sha256":"0"*64},None)
    def test_recovery_context_exact_artifact_and_terminal_run(self):
        cap=self.direct_cap()
        candidate=b'{"documents":[]}'
        attempt=a.sync.capsule_contract.make_attempt(cap,"a"*40,"d"*40,b"capsule",candidate,b"config",NEW)
        probes={(h,p):"e"*64 for h in a.sync.HOSTS for p in a.PROBE_PATHS}
        ctx=a.make_recovery_context(attempt,{"status":"staged"},candidate,reg(self.x),uni(self.x),probes)
        raw=a.sync.capsule_contract.attempt_bytes(attempt)
        with patch.object(a.sync,"api",return_value={"status":"completed"}),patch.object(a,"trusted_attempt",return_value=raw),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(ctx).encode()):
            rec,loaded,b,hashes,target_hashes=a.read_recovery_context(7,2,"d"*40)
            self.assertEqual((rec,loaded,b,hashes),(attempt,ctx,candidate,probes))
        with patch.object(a.sync,"api",return_value={"status":"in_progress"}),patch.object(a,"trusted_attempt",return_value=raw),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(ctx).encode()):
            with self.assertRaisesRegex(ValueError,"not terminal"):
                a.read_recovery_context(7,2,"d"*40)
            self.assertEqual(a.read_recovery_context(7,2,"d"*40,require_terminal=False)[0],attempt)
        for tampered in ({**ctx,"manifest_base64":"eA=="},{**ctx,"assets":ctx["assets"][:-1]},{**ctx,"attempt":{**attempt,"new_version":FOREIGN}}):
            with patch.object(a.sync,"api",return_value={"status":"completed"}),patch.object(a,"trusted_attempt",return_value=raw),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(tampered).encode()):
                with self.assertRaises(ValueError):a.read_recovery_context(7,2,"d"*40)
    def test_exact_cloud_slalom_transition_and_foreign_version_refusal(self):
        s=a.sync
        c,u=reg(self.x),uni(self.x)
        old={"status":"live_readback_verified","target_sha":s.DIRECT_BOOT_RELEASE,
             "runtime_version":s.DIRECT_BOOT_VERSION,"hosts":[{"registry_count":409},{"registry_count":409}]}
        pr={"merged":True,"merge_commit_sha":s.SLALOM_MERGE,"head":{"sha":s.SLALOM_REVIEWED_HEAD}}
        with patch.object(s,"SLALOM_CANONICAL_SHA",s.snapshot_digest(c)),patch.object(s,"SLALOM_UNIFIED_SHA",s.snapshot_digest(u)),patch.object(s,"api",return_value=pr):
            self.assertIs(s.resolve_direct_anchor(old,s.DIRECT_BOOT_VERSION,c,u),old)
            derived=s.resolve_direct_anchor(old,s.SLALOM_VERSION,c,u)
            self.assertEqual(derived["code_commit"],s.SLALOM_CODE)
            self.assertEqual(derived["runtime_transition_from"],s.DIRECT_BOOT_VERSION)
            self.assertEqual(derived["runtime_version"],s.SLALOM_VERSION)
            self.assertEqual(old["runtime_version"],s.DIRECT_BOOT_VERSION)
            for v,canonical,unified in ((FOREIGN,c,u),(s.SLALOM_VERSION,reg(self.y),u),(s.SLALOM_VERSION,c,uni(self.y))):
                with self.assertRaises(ValueError):s.resolve_direct_anchor(old,v,canonical,unified)
            pr["merged"]=False
            with self.assertRaises(ValueError):s.resolve_direct_anchor(old,s.SLALOM_VERSION,c,u)
    def test_wrangler_generated_readme_and_map_not_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=pathlib.Path(tmp)
            module=dest/"versioned-preview-worker.js"
            module.write_bytes(b"export default {}")
            (dest/"README.md").write_text("Wrangler generated build instructions")
            (dest/"versioned-preview-worker.js.map").write_text("{}")
            self.assertEqual(a.read_single_worker_bundle(dest),b"export default {}")
            for name in ("worker.mjs","extra.mjs","extra.wasm","unknown.txt","extra.js.map","nested/README.md"):
                unexpected=dest/name
                unexpected.parent.mkdir(exist_ok=True)
                unexpected.write_bytes(b"unexpected")
                with self.assertRaisesRegex(ValueError,"not a single ES module"):
                    a.read_single_worker_bundle(dest)
                unexpected.unlink()
            module.unlink()
            with self.assertRaisesRegex(ValueError,"not a single ES module"):
                a.read_single_worker_bundle(dest)
            module.write_bytes(b"")
            with self.assertRaisesRegex(ValueError,"empty Worker"):
                a.read_single_worker_bundle(dest)
    def test_editorial_worker_only_its_own_exact_root_map_is_auxiliary(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=pathlib.Path(tmp)
            module=dest/"versioned-editorial-worker.js"
            mapfile=dest/"versioned-editorial-worker.js.map"
            expected=b"export default {}\n//# sourceMappingURL=versioned-editorial-worker.js.map"
            module.write_bytes(expected)
            mapfile.write_text('{"version":3}')
            (dest/"README.md").write_text("Wrangler generated build instructions")
            def read(entry="versioned-editorial-worker.mjs"):
                return a.read_single_worker_bundle(dest,entry=entry)
            with self.assertRaisesRegex(ValueError,"not a single ES module"):
                a.read_single_worker_bundle(dest)  # Ordinary build must never adopt this file.
            self.assertEqual(read(),expected)
            for name in ("extra.js.map","versioned-preview-worker.js.map","versioned-preview-worker.js",
                         "worker.mjs","unknown.txt","nested/versioned-editorial-worker.js.map"):
                extra=dest/name
                extra.parent.mkdir(exist_ok=True)
                extra.write_text("unexpected")
                with self.subTest(extra=name),self.assertRaisesRegex(ValueError,"not a single ES module"):
                    read()
                extra.unlink()
            with self.assertRaisesRegex(ValueError,"unexpected Worker entry"):
                read("foo.mjs")
            mapfile.unlink()
            self.assertEqual(read(),expected)  # Sidecar is optional.
            mapfile.mkdir()
            with self.assertRaisesRegex(ValueError,"unexpected non-file"):
                read()
            mapfile.rmdir()
            mapfile.symlink_to(module)
            with self.assertRaisesRegex(ValueError,"unexpected symlink"):
                read()
            mapfile.unlink()
            module.unlink()
            module.symlink_to(dest/"README.md")
            with self.assertRaisesRegex(ValueError,"unexpected symlink"):
                read()

class ResourceInventoryTests(unittest.TestCase):
    def test_inventory_pagination(self):
        from urllib.parse import urlparse, parse_qs
        from unittest.mock import MagicMock
        db = "12345678-1234-1234-1234-123456789abc"
        calls = []
        def response(req, timeout):
            url = urlparse(req.full_url)
            q = parse_qs(url.query)
            scope = req.get_header("Cf-r2-jurisdiction")
            calls.append((url.path, q, scope))
            self.assertEqual(req.get_method(), "GET")
            if url.path.endswith("/r2/buckets"):
                if scope == "eu":
                    second = "cursor" in q
                    result = {"buckets":[{"name":"private-b" if second else "private-a","jurisdiction":"eu"}]}
                    info = {"total_count":2, **({} if second else {"cursor":"next"})}
                else:
                    result, info = {"buckets":[]}, {"total_count":0}
            elif url.path.endswith("/d1/database"):
                page = int(q["page"][0])
                result = [{"uuid":db if page==1 else "other-id","jurisdiction":"eu"}]
                info = {"page":page,"total_count":2,"per_page":100}
            else:
                result, info = {"uuid":db,"jurisdiction":"eu"}, {}
            cm = MagicMock()
            cm.__enter__.return_value.read.return_value = json.dumps(
                {"success":True,"result":result,"result_info":info}).encode()
            return cm
        with patch.object(a.urllib.request, "build_opener") as opener:
            opener.return_value.open.side_effect = response
            report = a.capture_resource_inventory("a"*32,"fake-token",{"d1_databases":[{"database_id":db}]})
        self.assertTrue(report["complete"])
        self.assertEqual(report["r2"]["eu"]["jurisdiction_counts"], {"eu":2})
        self.assertEqual(report["d1"]["jurisdiction_counts"], {"eu":2})
        self.assertEqual(len(calls), 9)
        self.assertNotIn("private-", json.dumps(report))


    def test_public_inventory_redacts_private_metadata(self):
        report = {"captured_at":"2026-12-16", "complete":True,
                  "r2":{"eu":{"status":"ok","buckets":[{"name":"PRIVATE_BUCKET","jurisdiction":"eu"}]}},
                  "d1":{"status":"ok","databases":[{"uuid":"PRIVATE_UUID","name":"PRIVATE_DB"}]},
                  "production_d1":{"status":"ok","uuid":"PRIVATE_UUID","name":"PRIVATE_DB"}}
        result = a.sanitize_resource_inventory(report, {})
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertEqual(result["r2"]["eu"]["jurisdiction_counts"], {"eu":1})
        self.assertEqual(result["d1"]["jurisdiction_counts"], {"unverified":1})
        self.assertEqual(result["production_d1"]["jurisdiction"], "unverified")

    def test_permission_failure_does_not_confirm_eu(self):
        report = {"captured_at":"2026-12-16", "complete":False,
                  "r2":{"eu":{"status":"unverified"}},
                  "d1":{"status":"unverified"},
                  "production_d1":{"status":"unverified"}}
        result = a.sanitize_resource_inventory(report, {})
        self.assertFalse(result["complete"])
        self.assertEqual(result["r2"]["eu"]["jurisdiction_counts"], {})
        self.assertEqual(result["production_d1"]["jurisdiction"], "unverified")

class R2AbsenceTests(unittest.TestCase):
    def test_only_explicit_absence(self):
        for status,code,allowed in [(404,"NoSuchKey",True),(404,10007,True),(404,10006,False),(404,10000,False),(401,10007,False),(403,10007,False),(429,10007,False),(500,10007,False),(403,"NoSuchKey",False),(429,"NoSuchKey",False),(500,"NoSuchKey",False)]:
            with self.subTest(status=status,code=code):
                err=a.sync.urllib.error.HTTPError("https://example.test",status,"error",{},io.BytesIO(json.dumps({"errors":[{"code":code}]}).encode()))
                with patch.dict(a.sync.os.environ,{"CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test"}), patch.object(a.sync.urllib.request,"build_opener") as opener:
                    opener.return_value.open.side_effect=err
                    if allowed:self.assertTrue(a.sync.r2_object_absent("legacy-public-mirror/"+"b"*64+".pdf"))
                    else:
                        with self.assertRaises(ValueError):a.sync.r2_object_absent("legacy-public-mirror/"+"b"*64+".pdf")

    def test_exact_present_eu_r2_read_only_hash_and_size(self):
        from contextlib import nullcontext
        from types import SimpleNamespace
        body=b"private fixture never logged"
        key="legacy-public-mirror/"+a.sha(body)+".pdf"
        with patch.dict(a.sync.os.environ,{"CLOUDFLARE_ACCOUNT_ID":"a"*32,"CLOUDFLARE_API_TOKEN":"test"}), patch.object(a.sync.urllib.request,"build_opener") as opener:
            opener.return_value.open.return_value=nullcontext(SimpleNamespace(status=200,read=lambda _:body))
            self.assertFalse(a.sync.r2_read(key,expected_identity=(a.sha(body),len(body))))
            self.assertEqual(opener.return_value.open.call_args.args[0].get_method(),"GET")
            self.assertEqual(opener.return_value.open.call_args.args[0].get_header("Cf-r2-jurisdiction"),"eu")
            for candidate,expected_size in ((body[:-1]+b"!",len(body)),(body,len(body)+1)):
                opener.return_value.open.return_value=nullcontext(SimpleNamespace(status=200,read=lambda _:candidate))
                with self.assertRaisesRegex(ValueError,"digest or size mismatch"):
                    a.sync.r2_read(key,expected_identity=(a.sha(body),expected_size))

class PerformanceRegressionTests(unittest.TestCase):
    @patch.dict(a.os.environ,{"CANNAINSIDER_ORPHAN_PUBLIC_READ":"false"})
    def test_live_registry_parallel_reads_are_fresh_and_fail_closed(self):
        import threading
        s=a.sync; x=doc("x")
        def batch(drift=False):
            barrier=threading.Barrier(6)
            def read(host,path):
                barrier.wait(timeout=3)
                version=NEW if drift and host==s.HOSTS[1] and path=="/api/registry" else OLD
                return ({"/api/release":{"version":OLD},"/data/documents-2026.json":reg(x),
                         "/api/registry":uni(x)}[path],version)
            return read
        with patch.object(s,"read_host",side_effect=batch()) as reader:
            self.assertEqual(s.live_registry(),(OLD,reg(x),uni(x)))
            self.assertEqual(reader.call_count,6)
        with patch.object(s,"read_host",side_effect=batch(True)) as reader:
            with self.assertRaisesRegex(ValueError,"runtime version changed"):
                s.live_registry()
            self.assertEqual(reader.call_count,6)

    @patch.dict(a.os.environ,{"CANNAINSIDER_ORPHAN_PUBLIC_READ":"true"})
    def test_orphan_live_registry_serial_reads_still_check_all_six_and_fail_closed(self):
        s=a.sync; x=doc("x"); paths=("/api/release","/data/documents-2026.json","/api/registry")
        expected=[(host,path) for host in s.HOSTS for path in paths]
        def read(host,path,drift=False):
            version=NEW if drift and host==s.HOSTS[1] and path=="/api/registry" else OLD
            return ({"/api/release":{"version":OLD},"/data/documents-2026.json":reg(x),"/api/registry":uni(x)}[path],version)
        with patch.object(s,"read_host",side_effect=read) as reader:
            self.assertEqual(s.live_registry(),(OLD,reg(x),uni(x)))
            self.assertEqual([call.args for call in reader.call_args_list],expected)
        with patch.object(s,"read_host",side_effect=lambda host,path:read(host,path,True)) as reader:
            with self.assertRaisesRegex(ValueError,"runtime version changed"):s.live_registry()
            self.assertEqual([call.args for call in reader.call_args_list],expected)

    def test_verified_blob_alias_cache_checks_descriptor_and_rejects_bad_bytes(self):
        import base64
        s=a.sync;b=b"public test";key=s.git_object_sha(b)
        row={"type":"blob","mode":"100644","sha":key,"size":len(b)}
        tree={"a":row,"web/a":dict(row),"unsafe":{**row,"mode":"120000"}}
        response={"sha":key,"size":len(b),"encoding":"base64","content":base64.b64encode(b).decode()}
        with patch.dict(s._BLOB_CACHE,{},clear=True),patch.object(s,"_blob_cache_bytes",0):
            with patch.object(s,"api",return_value=response) as api:
                self.assertEqual(s.git_blob("a",tree),b)
                self.assertEqual(s.git_blob("web/a",tree),b)
                self.assertEqual(api.call_count,1)
                with self.assertRaises(ValueError):s.git_blob("unsafe",tree)
            s._BLOB_CACHE.clear();s._blob_cache_bytes=0
            with patch.object(s,"api",return_value={**response,"content":base64.b64encode(b"X"*len(b)).decode()}):
                with self.assertRaisesRegex(ValueError,"Git blob differs"):s.git_blob("a",tree)
                self.assertFalse(s._BLOB_CACHE)

    def test_legacy_missing_issue_date_only_exact_materialization(self):
        old_doc=doc("x"); fresh=doc("fresh")
        old=uni(old_doc)
        old["documents"][0]["date"]=old_doc["issue_date"]
        additions=[{"canonical":fresh,"size":1}]
        for scenario in ("exact", "wrong", "extra", "existing", "different_date", "rollback"):
            with self.subTest(scenario=scenario):
                before=json.loads(json.dumps(old))
                row=before["documents"][0]
                if scenario=="existing": row["issue_date"]="2026-01-01"
                if scenario=="different_date": row["date"]="2026-01-01"
                projection={**row,"issue_date":old_doc["issue_date"]}
                if scenario=="wrong": projection["issue_date"]="2026-01-02"
                if scenario=="extra": projection["title_cs"]="unexpected"
                forward=scenario!="rollback"
                canon=reg(old_doc,fresh) if forward else reg(old_doc)
                unified=uni(old_doc,fresh) if forward else uni(old_doc)
                unified["documents"][0]=projection
                unified["counts"]={"total":len(unified["documents"])}
                def read(host,path,v):
                    data={"/api/release":{"runtime_revision":"a"*40},
                          "/data/documents-2026.json":canon,"/api/registry":unified}[path]
                    return json.dumps(data).encode(),{}
                with patch.object(a,"read_public",side_effect=read):
                    if scenario=="exact":
                        self.assertEqual(a.verify_live(reg(old_doc),before,additions,NEW,"a"*40,verify_pdf_bytes=False),2)
                    else:
                        with self.assertRaisesRegex(ValueError,"prior registry row changed"):
                            a.verify_live(reg(old_doc),before,additions if forward else [],NEW,"a"*40,verify_pdf_bytes=False)

    def test_prior_issue_date_drift_still_fails_without_pdf_check(self):
        x=doc("x");old=uni(x);old["documents"][0]["issue_date"]="2026-01-01"
        new=json.loads(json.dumps(old));new["documents"][0]["issue_date"]="2026-01-02"
        def read(host,path,v):
            row={"/api/release":{"runtime_revision":"a"*40},"/data/documents-2026.json":reg(x),
                 "/api/registry":new}[path]
            return json.dumps(row).encode(),{}
        with patch.object(a,"read_public",side_effect=read):
            with self.assertRaisesRegex(ValueError,"prior registry row changed.*issue_date"):
                a.verify_live(reg(x),old,[],OLD,"a"*40,verify_pdf_bytes=False)

class OrphanRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.body=b"export default {}"
        self.cfg={"assets":{}}
        self.bindings=[]
        self.tag="mirror-"+"a"*40
        self.resources={"bindings":[],"script_runtime":{"compatibility_date":"2026-01-01"}}
        self.meta={OLD:{"id":OLD,"resources":self.resources},NEW:{"id":NEW,"resources":self.resources,"annotations":{"workers/tag":self.tag}}}
        self.details={OLD:{"id":OLD,"number":5},NEW:{"id":NEW,"number":6,"created_on":"2026-12-22T01:02:00Z","main_module":"worker.mjs","modules":[{"name":"worker.mjs","content_type":"application/javascript+module","content_sha256":a.sha(self.body),"content_base64":a.base64.b64encode(self.body).decode()}]}}
        self.active=OLD;self.latest=NEW
    def verify(self,guard=lambda:None):
        with patch.object(a.sync.capsule_contract,"verify_bindings"):
            return a.verify_orphan_candidate(OLD,lambda:self.active,lambda:self.latest,self.meta.__getitem__,self.details.__getitem__,
                 lambda v:(self.cfg,self.bindings),self.cfg,self.bindings,self.body,self.tag,guard,("2026-12-22T01:00:00Z","2026-12-22T01:03:00Z"))
    def test_exact_orphan_repeated_read_is_idempotent(self):
        self.assertEqual(self.verify(),NEW);self.assertEqual(self.verify(),NEW)
    def test_tag_alone_and_changed_bundle_are_rejected(self):
        mod=self.details[NEW]["modules"][0];mod["content_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"bundle identity"):self.verify()
        mod["content_sha256"]=a.sha(self.body);mod["content_base64"]=a.base64.b64encode(b"foreign").decode()
        with self.assertRaisesRegex(ValueError,"actual module bytes"):self.verify()
        self.details[NEW].pop("modules")
        with self.assertRaisesRegex(ValueError,"single Worker"):self.verify()
    def test_documented_get_response_digest_absent_or_present_exact(self):
        module=self.details[NEW]["modules"][0]
        self.assertEqual(self.verify(),NEW)
        del module["content_sha256"]
        self.assertEqual(self.verify(),NEW)
        self.assertEqual(a.verify_provider_worker_module(self.details[NEW],NEW,a.sha(self.body)),a.sha(self.body))
        for bad in (None,"","0"*64):
            module["content_sha256"]=bad
            with self.assertRaisesRegex(ValueError,"supplied provider digest"):self.verify()
        del module["content_sha256"]
        module["content_base64"]=a.base64.b64encode(b"valid but different").decode()
        with self.assertRaisesRegex(ValueError,"decoded SHA-256"):self.verify()
    def test_wrong_name_mime_or_invalid_base64_never_accepted(self):
        module=self.details[NEW]["modules"][0]
        for key,value in (("name","wrong.mjs"),("content_type","application/javascript"),("content_base64","secret!notbase64"),("content_base64",None)):
            original=module[key];module[key]=value
            with self.assertRaisesRegex(ValueError,"module name, MIME or base64"):self.verify()
            module[key]=original
    def test_proof_checks_exact_bytes_even_if_digest_function_collision(self):
        detail=self.details[NEW];module=detail["modules"][0]
        module.pop("content_sha256")
        module["content_base64"]=a.base64.b64encode(b"different bytes").decode()
        expected=a.sha(self.body)
        with patch.object(a,"sha",return_value=expected):
            with self.assertRaisesRegex(ValueError,"exact byte comparison"):
                a.verify_provider_worker_module(detail,NEW,expected,expected_bundle=self.body)
    def test_diagnostics_do_not_log_raw_module_or_arbitrary_fields(self):
        import contextlib
        output=io.StringIO();detail=self.details[NEW];module=detail["modules"][0]
        secret="private-token-marker";module["content_base64"]=a.base64.b64encode(secret.encode()).decode()
        module["content_sha256"]=secret;module["name"]=secret;module[secret]=secret
        with contextlib.redirect_stderr(output), contextlib.redirect_stdout(io.StringIO()) as stdout:
            with self.assertRaises(ValueError):self.verify()
        self.assertEqual(stdout.getvalue(),"")
        logged=output.getvalue()
        self.assertNotIn(secret,logged);self.assertNotIn(module["content_base64"],logged)
        self.assertIn(a.sha(secret.encode()),logged);self.assertIn(a.sha(self.body),logged)
    def test_module_success_has_no_machine_output_pollution(self):
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
            self.verify()
        self.assertEqual(stdout.getvalue(),"")
        self.assertIn(a.sha(self.body),stderr.getvalue())
    def test_foreign_latest_or_active_and_nonadjacent_version_rejected(self):
        self.details[NEW]["number"]=8
        with self.assertRaisesRegex(ValueError,"immediate successor"):self.verify()
        self.details[NEW]["number"]=6
        calls=[]
        def drift():
            calls.append(1)
            if len(calls)==2:self.latest=FOREIGN
        with self.assertRaisesRegex(ValueError,"foreign active or latest"):self.verify(drift)
        self.latest=NEW;self.active=FOREIGN
        with self.assertRaisesRegex(ValueError,"anchor changed"):self.verify()
    def test_creation_time_mismatch_rejected(self):
        self.details[NEW]["created_on"]="2026-12-22T01:03:01Z"
        with self.assertRaisesRegex(ValueError,"creation outside"):self.verify()
    def test_d1_pointer_and_public_readback_never_accept_foreign_state(self):
        prior="1"*40;target="2"*40
        queries=[];current=prior;target_rows=[]
        def query(sql):
            queries.append(sql)
            return [{"revision":current}] if "runtime_pointer" in sql else target_rows
        for _ in range(2):
            self.assertTrue(a.verify_orphan_d1(query,lambda:[prior,prior],prior,target))
        self.assertTrue(all(q.startswith("SELECT ") for q in queries))
        current="3"*40
        with self.assertRaisesRegex(ValueError,"D1 pointer changed"):
            a.verify_orphan_d1(query,lambda:[prior,prior],prior,target)
        current=prior
        with self.assertRaisesRegex(ValueError,"prior live revision changed"):
            a.verify_orphan_d1(query,lambda:[prior,target],prior,target)
        target_rows=[{"revision":target}]
        with self.assertRaisesRegex(ValueError,"target already staged"):
            a.verify_orphan_d1(query,lambda:[prior,prior],prior,target)

    def test_r2_read_only_retained_verification(self):
        d=doc("foo");m=desc(d);body=b"%PDF-1.4 foo";payload={a.sha(body):body}
        with patch.object(a.sync,"r2_read",return_value=False) as read, patch.object(a.sync,"stage_objects") as stage:
            self.assertEqual(a.sync.verify_existing_objects([m],payload)[0]["action"],"retained")
            read.assert_called_once_with(m["object_key"],body);stage.assert_not_called()
        with patch.object(a.sync,"r2_read",return_value=True), patch.object(a.sync,"stage_objects") as stage:
            with self.assertRaisesRegex(ValueError,"no upload"):a.sync.verify_existing_objects([m],payload)
            stage.assert_not_called()

class IndependentOrphanProofTests(unittest.TestCase):
    def test_digest_bound_d1_snapshot_only_and_no_pdf_read(self):
        c=reg(doc("foo"));slalom={"rows":[]};cb=json.dumps(c,ensure_ascii=False);sb=json.dumps(slalom)
        d={"revision":"1"*40,"authorization_sha":"2"*40,"manifest_sha256":"a"*64,
           "snapshot_sha256":a.sha(cb.encode()+b"\x00"+sb.encode()),"canonical_json":cb,"slalom_json":sb,"document_count":1}
        receipt={"target_sha":d["revision"],"authorization_sha":d["authorization_sha"],"manifest_sha256":d["manifest_sha256"],
                 "hosts":[{"registry_count":1},{"registry_count":1}]}
        calls=[]
        def query(sql):calls.append(sql);return [d]
        with patch.object(a.sync,"live_registry") as public, patch.object(a.sync,"r2_read") as storage:
            digest,canonical,identities=a.orphan_snapshot_for_manifest(query,receipt)
            self.assertEqual(digest,d["snapshot_sha256"]);self.assertEqual(canonical,c)
            self.assertEqual(identities["documents"],[{"id":"doc-foo","pdf":"/documents/foo.pdf","sha256":c["documents"][0]["public"]["sha256"]}])
            public.assert_not_called();storage.assert_not_called()
        self.assertEqual(len(calls),1);self.assertTrue(calls[0].startswith("SELECT "))
        d["canonical_json"]=cb+" "
        with self.assertRaisesRegex(ValueError,"content digest mismatch"):a.orphan_snapshot_for_manifest(query,receipt)
        d["canonical_json"]=cb;d["revision"]="3"*40
        with self.assertRaisesRegex(ValueError,"snapshot receipt mismatch"):a.orphan_snapshot_for_manifest(query,receipt)
    def test_orphan_proof_artifact_required_and_wrong_run_rejected(self):
        h="a"*40;old="b"*40
        run={"event":"workflow_dispatch","head_sha":h}
        proof={"status":"orphan_verified_inactive_read_only","original_run":2,"original_attempt":1,"original_head":old,
               "authorization_sha":old,"target_sha":"c"*40,"prior_worker_version":OLD,"new_version":NEW,"prior_release_sha":"d"*40,
               "snapshot_sha256":"1"*64,"manifest_sha256":"2"*64,"module_sha256":"3"*64,"capsule_sha256":"4"*64,
               "config_sha256":"5"*64,"prior_receipt_run":1,"r2_readback":[{"id":"doc-foo"}]}
        def api(path):
            if path.startswith("compare/"):return {"status":"identical"}
            return {"total_count":1,"jobs":[{"name":"prove-orphan","conclusion":"success"}]}
        with patch.object(a.sync,"run_checked",return_value=run),patch.object(a.sync,"api",side_effect=api),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(proof).encode()):
            self.assertEqual(a.read_orphan_proof(3,old,2,1,h),proof)
            with self.assertRaisesRegex(ValueError,"proof artifact identity"):a.read_orphan_proof(3,old,99,1,h)
            with self.assertRaisesRegex(ValueError,"proof run required"):a.read_orphan_proof(None,old,2,1,h)
    def test_lightweight_anchor_rejects_split_version_or_snapshot(self):
        proof={"prior_worker_version":OLD,"prior_release_sha":"a"*40,"snapshot_sha256":"b"*64}
        row={"version":OLD,"runtime_revision":"a"*40,"runtime_snapshot_sha256":"b"*64,"scope":"d1-authoritative"}
        with patch.object(a,"read_public",return_value=(json.dumps(row).encode(),{})) as read:
            self.assertEqual(a.verify_orphan_public_anchor(OLD,proof),OLD)
            self.assertEqual(read.call_count,2);self.assertEqual({call.args[1] for call in read.call_args_list},{"/api/release"})
        with patch.object(a,"read_public",side_effect=[(json.dumps(row).encode(),{}),(json.dumps({**row,"runtime_snapshot_sha256":"c"*64}).encode(),{})]):
            with self.assertRaisesRegex(ValueError,"anchor changed"):a.verify_orphan_public_anchor(OLD,proof)

    def test_orphan_public_read_mode_is_sequential_without_reducing_coverage(self):
        canonical=reg(doc("foo"));unified=uni(doc("foo"));version=OLD;calls=[]
        def read(host,path):
            calls.append((host,path))
            return ({"version":version} if path=="/api/release" else canonical if path=="/data/documents-2026.json" else unified,version)
        with patch.dict(a.os.environ,{"CANNAINSIDER_ORPHAN_PUBLIC_READ":"true"}),patch.object(a.sync,"read_host",side_effect=read),patch.object(a.sync,"parallel_reads") as parallel:
            self.assertEqual(a.sync.live_registry(),(version,canonical,unified))
            parallel.assert_not_called()
        self.assertEqual(calls,[(host,path) for host in a.sync.HOSTS for path in ("/api/release","/data/documents-2026.json","/api/registry")])

class OptimizedOrphanTests(unittest.TestCase):
    def test_strict_supersede_one_post_and_foreign_latest_no_post(self):
        bindings=[{"name":"ASSETS","type":"assets"}]
        resources={"bindings":bindings,"script_runtime":{"compatibility_date":"2026-01-01"}}
        tag="mirror-"+"a"*40;cfg={"name":a.WORKER,"main":"versioned-preview-worker.mjs","r2_buckets":[{"binding":"PUBLIC_PDF","bucket_name":a.sync.BUCKET,"jurisdiction":"eu"}],"routes":[{"pattern":"cannainsider.eu/*"},{"pattern":"www.cannainsider.eu/*"}],"assets":{"binding":"ASSETS","run_worker_first":True},"version_metadata":{"binding":"CF_VERSION_METADATA"},"d1_databases":[{"binding":"DB","database_id":"example"}],"compatibility_date":"2026-01-01","compatibility_flags":[]}
        latest=[FOREIGN];active=[OLD];calls=[];verified=[];acks=[]
        def metadata(v):return {"id":v,"resources":resources,"annotations":{"workers/tag":tag}}
        def upload(body,ctype):
            calls.append(body);latest[0]=NEW;return {"id":NEW}
        def go():return a.upload_strict_version(OLD,lambda:active[0],lambda:latest[0],metadata,upload,
                cfg,bindings,b"export default {}",tag,lambda:None,configuration=lambda v:(cfg,bindings),
                superseded=FOREIGN,verify_superseded=lambda:verified.append(True),post_ack=acks.append)
        self.assertEqual(go(),NEW);self.assertEqual(len(calls),1);self.assertGreater(len(verified),1);self.assertEqual(acks,[NEW])
        self.assertIn(b'"keep_assets":true',calls[0])
        with self.assertRaisesRegex(ValueError,"not latest"):go()
        self.assertEqual(len(calls),1)
        latest[0]=FOREIGN;active[0]=NEW
        with self.assertRaisesRegex(ValueError,"not latest"):go()
        self.assertEqual(len(calls),1)
        # A provider detail failure after a successful POST must retain the
        # exact returned UUID and prevent any second POST on retry.
        latest[0]=FOREIGN;active[0]=OLD;acks.clear();calls.clear()
        def bad_metadata(v):
            if v==NEW:raise ValueError("provider detail unavailable")
            return metadata(v)
        with self.assertRaisesRegex(ValueError,"provider detail unavailable"):
            a.upload_strict_version(OLD,lambda:active[0],lambda:latest[0],bad_metadata,upload,
                cfg,bindings,b"export default {}",tag,lambda:None,configuration=lambda v:(cfg,bindings),
                superseded=FOREIGN,verify_superseded=lambda:None,post_ack=acks.append)
        self.assertEqual(acks,[NEW]);self.assertEqual(len(calls),1)
        with self.assertRaisesRegex(ValueError,"not latest"):go()
        self.assertEqual(len(calls),1)
    def test_public_preflight_reuse_requires_exact_run_identity_bytes_and_fresh_both_anchors(self):
        d=doc("foo");canonical=reg(d);unified=uni(d);unified["documents"][0]["issue_date"]=d["issue_date"]
        proof={"authorization_sha":"d"*40,"prior_worker_version":OLD,"prior_release_sha":"a"*40,"snapshot_sha256":"b"*64}
        release={"version":OLD,"runtime_revision":"a"*40,"runtime_snapshot_sha256":"b"*64,"scope":"d1-authoritative"}
        with tempfile.TemporaryDirectory() as root:
            env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":a.REPO,
                "GITHUB_REF":"refs/heads/main","GITHUB_JOB":"verify-release","GITHUB_RUN_ID":"12","GITHUB_RUN_ATTEMPT":"1",
                "GITHUB_SHA":"c"*40,"AUTH_SHA":"d"*40,"ORPHAN_PROOF_RUN":"11","CANNAINSIDER_ORPHAN_PUBLIC_READ":"true",
                "RUNNER_TEMP":root}
            calls=[]
            def read(host,path):
                calls.append((host,path));return (release if path=="/api/release" else canonical if path=="/data/documents-2026.json" else unified,OLD)
            def read_raw(host,path):
                value,version=read(host,path);return json.dumps(value).encode(),version
            with patch.dict(a.os.environ,env,clear=True),patch.object(a.sync,"read_host_raw",side_effect=read_raw),patch.object(a.sync,"read_host",side_effect=read):
                rec=a.sync.capture_public_preflight(proof);path=pathlib.Path(root)/"public-preflight.json"
                self.assertEqual(sum(p!="/api/release" for h,p in calls),4)
                a.os.environ["CANNAINSIDER_PUBLIC_PREFLIGHT"]="true";a.os.environ["CANNAINSIDER_PUBLIC_PREFLIGHT_SHA256"]=a.sha(path.read_bytes())
                calls.clear()
                self.assertEqual(a.sync.live_registry(),(OLD,canonical,unified));self.assertEqual(a.sync.live_registry(),(OLD,canonical,unified))
                self.assertEqual(calls,[(h,"/api/release") for _ in range(2) for h in a.sync.HOSTS])
                with patch.object(a.sync,"read_host",return_value=({**release,"runtime_snapshot_sha256":"0"*64},OLD)):
                    with self.assertRaisesRegex(ValueError,"current anchor changed"):a.sync.live_registry()
                raw=path.read_bytes();path.write_bytes(raw+b" ")
                with self.assertRaisesRegex(ValueError,"bytes changed"):a.sync.live_registry()
                path.write_bytes(raw);a.os.environ["GITHUB_RUN_ATTEMPT"]="2"
                with self.assertRaisesRegex(ValueError,"run identity"):a.sync.live_registry()
    def test_wrong_durable_intent_run_and_changed_module_rejected(self):
        version=OLD;sha="a"*64;record={"status":"optimized_worker_upload_intent","run_id":12,"attempt":1,"head":"b"*40,
        "proof_run":11,"authorization_sha":"c"*40,"prior_worker_version":OLD,"superseded_version":FOREIGN,
        "superseded_module_sha256":sha,"target_sha":"d"*40,"manifest_sha256":sha,"config_sha256":sha,"capsule_sha256":sha,
        "module_sha256":"e"*64,"snapshot_sha256":sha,"probes":[],"slalom":{"rows":[]}}
        env={"GITHUB_RUN_ID":"12","GITHUB_RUN_ATTEMPT":"1","GITHUB_SHA":"b"*40}
        with patch.dict(a.os.environ,env),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(record).encode()):
            self.assertEqual(a.read_optimized_intent(12,1,"b"*40)[1],record)
            with self.assertRaisesRegex(ValueError,"same protected"):a.read_optimized_intent(12,2,"b"*40)
        record["module_sha256"]=sha
        with patch.dict(a.os.environ,env),patch.object(a.sync,"trusted_artifact",return_value=json.dumps(record).encode()):
            with self.assertRaisesRegex(ValueError,"intent identity"):a.read_optimized_intent(12,1,"b"*40)

class PublicEndpointCheckpointTests(unittest.TestCase):
    def setUp(self):
        d=doc("foo");self.c=reg(d);self.u=uni(d);self.u["documents"][0]["issue_date"]=d["issue_date"]
        self.proof={"authorization_sha":"d"*40,"prior_worker_version":OLD,"prior_release_sha":"a"*40,"snapshot_sha256":"b"*64}
        self.rel={"version":OLD,"runtime_revision":"a"*40,"runtime_snapshot_sha256":"b"*64,"scope":"d1-authoritative"}
        self.env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REPOSITORY":a.REPO,
            "GITHUB_REF":"refs/heads/main","GITHUB_JOB":"verify-release","GITHUB_RUN_ID":"12","GITHUB_RUN_ATTEMPT":"1",
            "GITHUB_SHA":"c"*40,"AUTH_SHA":"d"*40,"ORPHAN_PROOF_RUN":"11","CANNAINSIDER_ORPHAN_PUBLIC_READ":"true"}
        self.calls=[]
    def read(self,host,path):
        self.calls.append((host,path))
        return json.dumps(self.rel if path=="/api/release" else self.c if path=="/data/documents-2026.json" else self.u).encode(),OLD
    def failure(self,host,path):return a.sync.urllib.error.HTTPError(host+path,503,"fixture",{},io.BytesIO(b""))
    def test_partial_then_resume_only_missing_actual_endpoint(self):
        missing=(a.sync.HOSTS[1],"/api/registry")
        with tempfile.TemporaryDirectory() as first,tempfile.TemporaryDirectory() as second:
            def read1(host,path):
                if (host,path)==missing:
                    self.calls.append((host,path));raise self.failure(host,path)
                return self.read(host,path)
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":first},clear=True),patch.object(a.sync,"read_host_raw",side_effect=read1):
                self.assertIsNone(a.sync.capture_public_preflight(self.proof))
                saved=json.loads((pathlib.Path(first)/"public-preflight-checkpoint.json").read_bytes())
                self.assertEqual(saved["status"],"partial");self.assertEqual(len(saved["routes"]),5)
                self.assertEqual(len([p for h,p in self.calls if p!="/api/release"]),4)
                rows=a.sync.validate_checkpoint(saved,a.sync.checkpoint_identity(self.proof))
            self.calls.clear()
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":second,"GITHUB_RUN_ID":"13"},clear=True),patch.object(a.sync,"trusted_preflight_checkpoint",return_value=rows),patch.object(a.sync,"read_host_raw",side_effect=self.read):
                full=a.sync.capture_public_preflight(self.proof,12)
                self.assertEqual(full["canonical"],self.c);self.assertEqual(full["unified"],self.u)
                self.assertEqual([k for k in self.calls if k[1]!="/api/release"],[missing])
                saved2=json.loads((pathlib.Path(second)/"public-preflight-checkpoint.json").read_bytes())
                self.assertEqual(saved2["status"],"complete");self.assertEqual(len(saved2["routes"]),6)
                retained=[r for r in saved2["routes"] if r["path"]!="/api/release" and (r["host"],r["path"])!=missing]
                self.assertTrue(all(r["source_run"]==12 for r in retained))
    def test_transient_release_failure_preserves_prior_exact_rows_without_heavy_reads(self):
        with tempfile.TemporaryDirectory() as first,tempfile.TemporaryDirectory() as second:
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":first},clear=True),patch.object(a.sync,"read_host_raw",side_effect=self.read):
                full=a.sync.capture_public_preflight(self.proof);saved=json.loads((pathlib.Path(first)/"public-preflight-checkpoint.json").read_bytes())
                rows=a.sync.validate_checkpoint(saved,a.sync.checkpoint_identity(self.proof));self.assertEqual(len(rows),6)
            self.calls.clear()
            def fail_release(host,path):
                self.calls.append((host,path))
                if host==a.sync.HOSTS[0]:raise self.failure(host,path)
                return json.dumps(self.rel).encode(),OLD
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":second,"GITHUB_RUN_ID":"13"},clear=True),patch.object(a.sync,"trusted_preflight_checkpoint",return_value=rows),patch.object(a.sync,"read_host_raw",side_effect=fail_release):
                self.assertIsNone(a.sync.capture_public_preflight(self.proof,12))
                saved2=json.loads((pathlib.Path(second)/"public-preflight-checkpoint.json").read_bytes())
                self.assertEqual(saved2["status"],"partial");self.assertEqual(len(saved2["routes"]),6)
                self.assertTrue(all(p=="/api/release" for h,p in self.calls))
    def test_wrong_version_and_hash_invalidate_no_fallback(self):
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":root},clear=True),patch.object(a.sync,"read_host_raw",return_value=(json.dumps(self.rel).encode(),FOREIGN)):
                with self.assertRaisesRegex(ValueError,"endpoint identity"):a.sync.capture_public_preflight(self.proof)
                saved=json.loads((pathlib.Path(root)/"public-preflight-checkpoint.json").read_bytes())
                self.assertEqual(saved["status"],"invalid")
                with self.assertRaisesRegex(ValueError,"prior identity differs or invalid"):a.sync.validate_checkpoint(saved,a.sync.checkpoint_identity(self.proof))
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":root},clear=True),patch.object(a.sync,"read_host_raw",side_effect=self.read):
                a.sync.capture_public_preflight(self.proof)
                saved=json.loads((pathlib.Path(root)/"public-preflight-checkpoint.json").read_bytes());saved["routes"][0]["body_sha256"]="0"*64
                with self.assertRaisesRegex(ValueError,"byte digest mismatch"):a.sync.validate_checkpoint(saved,a.sync.checkpoint_identity(self.proof))
    def test_prior_source_producer_has_no_writes_and_exact_trusted_artifact(self):
        with tempfile.TemporaryDirectory() as root:
            with patch.dict(a.os.environ,{**self.env,"RUNNER_TEMP":root},clear=True),patch.object(a.sync,"read_host_raw",side_effect=self.read):
                a.sync.capture_public_preflight(self.proof)
                checkpoint=(pathlib.Path(root)/"public-preflight-checkpoint.json").read_bytes();identity=a.sync.checkpoint_identity(self.proof)
            run={"path":a.sync.DIRECT_PUBLISH,"head_branch":"main","event":"workflow_dispatch","status":"completed","conclusion":"failure",
                "repository":{"full_name":a.REPO},"head_repository":{"full_name":a.REPO},"head_sha":"c"*40,"run_attempt":1}
            jobs=[{"name":"verify-release","conclusion":"failure","steps":[{"name":"Verify exact authorized append without write credentials","conclusion":"failure"},{"name":"Retain public endpoint checkpoint even on partial failure","conclusion":"success"}]},
                  *[{"name":n,"conclusion":"skipped"} for n in ("create-public-revision","production","final-readback")]]
            def api(path):
                if path.startswith("compare/"):return {"status":"identical"}
                if path.endswith("/jobs?per_page=100"):return {"total_count":len(jobs),"jobs":jobs}
                return run
            with patch.dict(a.os.environ,{**self.env,"GITHUB_RUN_ID":"13"},clear=True),patch.object(a.sync,"api",side_effect=api),patch.object(a.sync,"raw",return_value=b"same auth"),patch.object(a.sync,"trusted_artifact",return_value=checkpoint):
                self.assertEqual(len(a.sync.trusted_preflight_checkpoint(12,identity,"c"*40)),6)
                jobs[2]["conclusion"]="success"
                with self.assertRaisesRegex(ValueError,"write boundary"):a.sync.trusted_preflight_checkpoint(12,identity,"c"*40)

class OptimizedHistoricalResumeTests(unittest.TestCase):
    def setUp(self):
        self.auth="a"*40;self.producer="b"*40;self.head="c"*40;self.target="d"*40
        self.attempt=a.sync.capsule_contract.make_attempt({"source_sha":"e"*40,"prior_release_sha":"f"*40,"prior_worker_version":OLD},self.target,self.auth,b"capsule",b"manifest",b"config",NEW)
        self.original={"path":a.ATTEMPT_WORKFLOW,"head_branch":"main","repository":{"full_name":a.REPO},
            "head_repository":{"full_name":a.REPO},"head_sha":self.producer,"run_attempt":1,"status":"completed","event":"workflow_dispatch","conclusion":"failure"}
        self.proof={"run":7,"attempt":1,"head":self.auth,"module_sha256":"1"*64,"proof_run":8,"superseded_version":FOREIGN,
                    "superseded_module_sha256":"2"*64}
        self.independent={"status":"orphan_verified_inactive_read_only","original_run":7,"original_attempt":1,"original_head":self.auth,
            "authorization_sha":self.auth,"target_sha":self.target,"manifest_sha256":self.attempt["manifest_sha256"],
            "capsule_sha256":self.attempt["capsule_sha256"],"config_sha256":self.attempt["config_sha256"],
            "prior_worker_version":OLD,"new_version":FOREIGN,"module_sha256":"2"*64,"snapshot_sha256":"3"*64,
            "r2_readback":[]}
        self.intent={"status":"optimized_worker_upload_intent","run_id":9,"attempt":1,"head":self.producer,"proof_run":8,
             "authorization_sha":self.auth,"target_sha":self.target,"prior_worker_version":OLD,"superseded_version":FOREIGN,
             "superseded_module_sha256":"2"*64,"module_sha256":"1"*64,"manifest_sha256":self.attempt["manifest_sha256"],
             "capsule_sha256":self.attempt["capsule_sha256"],"config_sha256":self.attempt["config_sha256"],
             "snapshot_sha256":"3"*64,"probes":[],"slalom":{"rows":[]}}
        self.intent_raw=json.dumps(self.intent).encode();self.proof["intent_sha256"]=a.sha(self.intent_raw)
        self.ack={"status":"provider_upload_acknowledged_unverified","run_id":9,"attempt":1,"head":self.producer,
            "authorization_sha":self.auth,"target_sha":self.target,"prior_worker_version":OLD,"superseded_version":FOREIGN,
            "new_version":NEW,"intent_sha256":self.proof["intent_sha256"],"expected_module_sha256":"1"*64,"manifest_sha256":self.attempt["manifest_sha256"]}
        self.context={"attempt":self.attempt,"orphan_proof":self.proof,"slalom":{"rows":[]},"assets":[],"sync_receipt":{"r2_readback":[]}}
    def test_actual_producer_not_older_authorization_and_foreign_rejected(self):
        def api(path):return {"status":"ahead"} if path.startswith("compare/") else self.original
        def raw(path,ref):return b"capsule" if path==a.sync.CAPSULE_PATH else b"approved"
        recovery=(self.attempt,self.context,b"",{}, {})
        with patch.object(a.sync,"api",side_effect=api),patch.object(a.sync,"raw",side_effect=raw),patch.object(a,"read_recovery_context",return_value=recovery) as read:
            self.assertEqual(a.read_authorized_recovery_context(9,1,self.auth,self.head),(self.producer,recovery))
            read.assert_called_once_with(9,1,self.producer)
            self.original["head_branch"]="foreign"
            with self.assertRaisesRegex(ValueError,"not trusted protected main"):a.read_authorized_recovery_context(9,1,self.auth,self.head)
            self.original["head_branch"]="main"
            with patch.object(a.sync,"raw",side_effect=lambda path,ref:b"changed" if ref==self.producer else b"capsule"):
                with self.assertRaisesRegex(ValueError,"authorization or capsule differs"):a.read_authorized_recovery_context(9,1,self.auth,self.head)
    def artifact(self,r,n,f,*x):
        if n=="cannainsider-orphan-proof":self.assertEqual(r,8);return json.dumps(self.independent).encode()
        if n=="cannainsider-optimized-intent-1":self.assertEqual(r,9);return self.intent_raw
        if n=="cannainsider-optimized-upload-ack-1":self.assertEqual(r,9);return json.dumps(self.ack).encode()
        raise AssertionError(n)
    def test_exact_intent_ack_and_independent_proof_new_version_mismatch_rejected(self):
        with patch.object(a.sync,"run_checked",return_value={"event":"workflow_dispatch"}),patch.object(a.sync,"trusted_artifact",side_effect=self.artifact):
            self.assertEqual(a.sync.verified_optimized_history(9,1,self.producer,self.attempt,self.proof),(self.independent,self.intent))
            self.ack["new_version"]=FOREIGN
            with self.assertRaisesRegex(ValueError,"acknowledgement mismatch"):
                a.sync.verified_optimized_history(9,1,self.producer,self.attempt,self.proof)
    def test_historical_resume_receipt_resolves_original_optimized_producer(self):
        receipt={**self.attempt,"status":"live_readback_verified","runtime_version":NEW,"code_commit":a.sync.SLALOM_CODE,
                 "hosts":[{"host":h} for h in a.sync.HOSTS],"orphan_proof":self.proof,"orphan_adoption_attempt":1,
                 "recovery_head":self.head,"recovered_head":self.producer,"recovered_run":9,"recovered_attempt":1}
        final={**self.original,"head_sha":self.head,"conclusion":"success"}
        old={**self.original,"head_sha":self.auth}
        def api(path):
            if path.startswith("compare/"):return {"status":"ahead"}
            return {"actions/runs/10":final,"actions/runs/9":self.original,"actions/runs/7":old}[path]
        def artifact(r,n,f,*args):
            if n=="cannainsider-production-receipt":self.assertEqual(r,10);return json.dumps(receipt).encode()
            if n=="cannainsider-activation-attempt-9-1":self.assertEqual(r,9);return a.sync.capsule_contract.attempt_bytes(self.attempt)
            if n=="cannainsider-activation-context-9-1":self.assertEqual(r,9);return json.dumps(self.context).encode()
            return self.artifact(r,n,f,*args)
        with patch.object(a.sync,"api",side_effect=api),patch.object(a.sync,"run_checked",return_value={"event":"workflow_dispatch"}),patch.object(a.sync,"trusted_artifact",side_effect=artifact),patch.object(a.sync,"raw",return_value=b"same"),patch.object(a.sync,"direct_revision",return_value=self.target):
            self.assertEqual(a.sync.receipt_for(10),receipt)
            receipt["recovered_head"]=self.auth
            with self.assertRaisesRegex(ValueError,"producer mismatch"):a.sync.receipt_for(10)

class SamePhaseReceiptEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.s=a.sync
        self.auth="1"*40;self.target="2"*40
        self.run={"path":self.s.DIRECT_PUBLISH,"head_sha":self.auth,"head_branch":"main","run_attempt":1,
                  "event":"workflow_dispatch","status":"completed","conclusion":"success",
                  "repository":{"full_name":self.s.REPO},"head_repository":{"full_name":self.s.REPO}}
        self.record={"authorization_sha":self.auth,"target_sha":self.target,"runtime_version":NEW,
                     "status":"live_readback_verified","manifest_sha256":"3"*64,"code_commit":self.s.SLALOM_CODE,
                     "hosts":[{"host":h} for h in self.s.HOSTS]}
    def test_exact_fresh_root_receipt_and_revision_required(self):
        raw=lambda *args:json.dumps(self.record).encode()
        with patch.object(self.s,"api",return_value=self.run),patch.object(self.s,"run_checked",return_value=self.run) as checked,patch.object(self.s,"trusted_artifact",side_effect=raw) as artifact,patch.object(self.s,"direct_revision",return_value=self.target) as revision:
            evidence=self.s.receipt_for(41,evidence=True)
            self.assertEqual(self.s.reuse_checked_receipt(41,evidence),self.record)
            self.assertEqual(checked.call_count,2)
            self.assertEqual(artifact.call_count,2)
            self.assertEqual(revision.call_count,2)
            with self.assertRaisesRegex(ValueError,"exact run"):self.s.reuse_checked_receipt(42,evidence)
            with self.assertRaisesRegex(ValueError,"exact run"):self.s.reuse_checked_receipt(41,self.record)
            self.run["run_attempt"]=2
            with self.assertRaisesRegex(ValueError,"identity changed"):self.s.reuse_checked_receipt(41,evidence)
            self.run["run_attempt"]=1
            self.record["runtime_version"]=OLD
            with self.assertRaisesRegex(ValueError,"bytes changed"):self.s.reuse_checked_receipt(41,evidence)
            self.record["runtime_version"]=NEW;revision.return_value="4"*40
            with self.assertRaisesRegex(ValueError,"revision moved"):self.s.reuse_checked_receipt(41,evidence)
            revision.return_value=self.target;checked.side_effect=ValueError("not a successful trusted main workflow")
            with self.assertRaisesRegex(ValueError,"not a successful"):self.s.reuse_checked_receipt(41,evidence)
    def test_direct_inputs_reuses_only_explicit_same_phase_proof_and_fresh_live_snapshot(self):
        class Stop(Exception):pass
        snapshot=(NEW,{},{});evidence=object()
        with patch.object(self.s,"direct_authorization",return_value=({},b"")),patch.object(self.s,"receipt_for") as full,patch.object(self.s,"reuse_checked_receipt",return_value=self.record) as reuse,patch.object(self.s,"live_registry",return_value=snapshot) as live,patch.object(self.s,"resolve_direct_anchor",side_effect=Stop):
            with self.assertRaises(Stop):self.s.direct_inputs(self.auth,b"",41,receipt_evidence=evidence)
            reuse.assert_called_once_with(41,evidence);full.assert_not_called();live.assert_called_once_with()
            with self.assertRaisesRegex(ValueError,"exact run id"):self.s.direct_inputs(self.auth,b"",receipt_evidence=evidence)

class ReconcileAlreadyActiveEditorialTests(unittest.TestCase):
    def setUp(self):
        self.target="a"*40
        self.prior={"status":"live_readback_verified","target_sha":self.target,
                    "authorization_sha":"b"*40,"manifest_sha256":"c"*64,
                    "hosts":[{"registry_count":1},{"registry_count":1}]}
        canonical=json.dumps({"documents":[{"id":"doc-cz-2026-12-01-test"}]})
        slalom=json.dumps({"rows":[]})
        self.snapshot=a.sha(canonical.encode()+b"\x00"+slalom.encode())
        self.row={"revision":self.target,"authorization_sha":self.prior["authorization_sha"],
                  "manifest_sha256":self.prior["manifest_sha256"],"snapshot_sha256":self.snapshot,
                  "canonical_json":canonical,"slalom_json":slalom,"document_count":1}
        self.pointer=NEW
        self.latest=NEW
        self.calls=[]
    def query(self,sql):
        self.calls.append(sql)
        self.assertTrue(sql.startswith("SELECT "))
        self.assertNotIn(";",sql)
        return [self.row]
    def public(self,host):
        self.calls.append(host)
        return {"version":NEW,"runtime_revision":self.target,"runtime_snapshot_sha256":self.snapshot,"scope":"d1-authoritative"}
    def receipt(self,v):
        self.calls.append("strict full readback")
        return {"status":"live_readback_verified","runtime_version":v,"target_sha":self.target,
                "changed_documents":0,"downloaded_pdfs":0}
    def execute(self,readback=None):
        with patch.object(a,"cli",side_effect=AssertionError("no mutation command in receipt-only verifier")) as cli:
            try:return a.reconcile_active_web_snapshot(self.query,lambda:self.pointer,lambda:self.latest,
                lambda:self.calls.append("source_guard"),self.public,readback or self.receipt,self.target,NEW,self.prior)
            finally:cli.assert_not_called()
    def test_exact_document_authority_before_after_and_no_write(self):
        r=self.execute()
        self.assertEqual(r["runtime_version"],NEW)
        self.assertEqual(self.calls.count("source_guard"),2)
        self.assertEqual(self.calls.count("strict full readback"),1)
        self.assertEqual([x for x in self.calls if x in a.sync.HOSTS],list(a.sync.HOSTS)*2)
        self.assertEqual(sum(x.startswith("SELECT ") for x in self.calls),2)
    def test_active_latest_or_d1_drift_fails_before_receipt(self):
        self.latest=OLD
        with self.assertRaisesRegex(ValueError,"active version drift"):self.execute()
        self.latest=NEW
        self.row["authorization_sha"]="z"*40
        with self.assertRaisesRegex(ValueError,"snapshot receipt mismatch"):self.execute()
        self.assertNotIn("strict full readback",self.calls)
    def test_post_readback_provider_and_d1_drift_stops_without_mutation(self):
        def changed_version(v):
            self.pointer=OLD
            return self.receipt(v)
        with self.assertRaisesRegex(ValueError,"active version drift"):self.execute(changed_version)
        self.pointer=NEW
        def changed_bytes(v):
            self.row["slalom_json"]='{"rows":[{}]}'
            return self.receipt(v)
        with self.assertRaisesRegex(ValueError,"snapshot content digest mismatch"):self.execute(changed_bytes)
    def test_failed_live_verifier_propagates_without_fallback(self):
        def fail(_):raise RuntimeError("fresh readback unavailable")
        with self.assertRaisesRegex(RuntimeError,"fresh readback unavailable"):self.execute(fail)
        self.assertEqual(self.calls.count("source_guard"),1)


class ReconcileActiveTests(unittest.TestCase):
    def setUp(self):
        self.target="a"*40; self.auth="b"*40;self.manifest="c"*64
        self.row={"authorization_sha":self.auth,"manifest_sha256":self.manifest,"document_count":451,
                  "canonical_json":"{}","slalom_json":"{}"}
        self.row["snapshot_sha256"]=a.sha(b"{}\x00{}")
        self.plan={"snapshot_sha256":self.row["snapshot_sha256"],"document_count":451}
        self.pointer=self.target;self.version=NEW;self.public_snapshot=self.plan["snapshot_sha256"]
        self.readbacks=0;self.queries=[];self.head_ok=True;self.after_readback=None
    def query(self,sql):
        self.assertTrue(sql.startswith("SELECT "));self.queries.append(sql)
        return [{"revision":self.pointer}] if "runtime_pointer" in sql else [self.row]
    def public(self,host):
        return {"version":NEW,"runtime_revision":self.target,"runtime_snapshot_sha256":self.public_snapshot,"scope":"d1-authoritative"}
    def guard(self):
        a.require(self.head_ok,"source moved")
    def readback(self,v):
        self.readbacks+=1
        if self.after_readback:self.after_readback()
        return {"status":"live_readback_verified","target_sha":self.target,"runtime_version":v}
    def reconcile(self):
        return a.reconcile_active_snapshot(self.query,lambda:self.version,lambda:NEW,self.guard,self.public,self.readback,
                                           self.target,NEW,self.auth,self.manifest,self.plan)
    def test_read_only_one_readback(self):
        self.assertEqual(self.reconcile()["status"],"live_readback_verified")
        self.assertEqual(self.readbacks,1);self.assertEqual(len(self.queries),4)
    def test_foreign_active_rejected(self):
        self.version=FOREIGN
        with self.assertRaisesRegex(ValueError,"active version drift"):self.reconcile()
        self.assertEqual(self.readbacks,0)
    def test_wrong_d1_pointer_rejected(self):
        self.pointer="d"*40
        with self.assertRaisesRegex(ValueError,"D1 pointer differs"):self.reconcile()
        self.assertEqual(self.readbacks,0)
    def test_corrupt_d1_payload_rejected(self):
        self.row["canonical_json"]="different"
        with self.assertRaisesRegex(ValueError,"active D1 snapshot differs"):self.reconcile()
        self.assertEqual(self.readbacks,0)
    def test_wrong_public_snapshot_rejected(self):
        self.public_snapshot="d"*64
        with self.assertRaisesRegex(ValueError,"public D1 snapshot differs"):self.reconcile()
        self.assertEqual(self.readbacks,0)
    def test_post_readback_source_drift_rejected(self):
        self.after_readback=lambda:setattr(self,"head_ok",False)
        with self.assertRaisesRegex(ValueError,"source moved"):self.reconcile()
        self.assertEqual(self.readbacks,1)


class GlobalScrollReadbackTests(unittest.TestCase):
    host="https://cannainsider.eu"
    raw=b"<!doctype html><html><body>audited Explorer</body></html>\n"
    end=b"</body></html>\n"
    headers={"X-CannaInsider-Version":NEW,"Content-Type":"text/html; charset=utf-8"}
    def test_exact_terminal_scroll_and_existing_RUM_only(self):
        prefix=self.raw[:-len(self.end)];mark=a.SCROLL_MARKUP
        a.verify_live_explorer_html(self.host,"/explorer/",self.raw,prefix+mark+self.end,self.headers,global_scroll=True)
        rum=b"<script>"+b"x"*349+b"</script>"
        with patch.object(a,"EXPLORER_EXACT_RUM_SHA256",a.sha(rum)):
            for lf in (b"",b"\n"):
                a.verify_live_explorer_html(self.host,"/explorer/",self.raw,prefix+mark+rum+lf+self.end,self.headers,global_scroll=True)
            for bad in (self.raw,prefix+mark*2+self.end,mark+self.raw,prefix+mark+b"extra"+self.end,
                        prefix+mark+rum[:-1]+self.end,prefix+b"x"+mark+self.end):
                with self.subTest(bad=bad[:30]),self.assertRaises(ValueError):
                    a.verify_live_explorer_html(self.host,"/explorer/",self.raw,bad,self.headers,global_scroll=True)
        with self.assertRaises(ValueError):
            a.verify_live_explorer_html(self.host,"/explorer/",self.raw,prefix+mark+self.end,self.headers)
    def test_recovery_stdout_is_single_json_after_scroll_proofs(self):
        from contextlib import redirect_stdout,redirect_stderr
        raw=b"scroll fixture";pin=a.sha(raw);mime="text/javascript"
        path="/fixture.js";canary=doc("scroll-receipt");pdf=b"%PDF-1.4 scroll-receipt"
        pub=canary["public"]
        def read(host,path,method,version,status,*,peer=None):
            return (raw if method=="GET" else b""),{"X-CannaInsider-Version":version,
                "Content-Type":mime,"Content-Length":str(len(raw)),"X-Content-Type-Options":"nosniff"}
        def pdf_read(host,path,version):
            return pdf,{"Content-Type":"application/pdf","X-CannaInsider-Version":version}
        out,diagnostics=io.StringIO(),io.StringIO()
        with patch.object(a,"SCROLL_ASSETS",{path:(pin,len(raw),mime)}),patch.object(
            a,"SCROLL_PDF_SAMPLE",(canary["id"],"/"+pub["pdf"],pub["sha256"],len(pdf))),redirect_stdout(out),redirect_stderr(diagnostics):
            a.verify_scroll_assets(NEW,True,reader=read)
            a.verify_scroll_pdf(NEW,reg(canary),read=pdf_read)
            print(json.dumps({"status":"published","runtime_version":NEW}))
        self.assertEqual(json.loads(out.getvalue()),{"status":"published","runtime_version":NEW})
        self.assertIn("R8_1_SCROLL_ASSETS ",diagnostics.getvalue())
        self.assertIn("R8_1_SCROLL_PDF ",diagnostics.getvalue())
    def test_exact_current_resource_pins_and_HEAD(self):
        import subprocess
        module=(HERE/"global-scroll.mjs").as_uri()
        js="import {scrollAsset} from "+json.dumps(module)+";process.stdout.write(Buffer.from(await scrollAsset(new Request(process.argv[1])).arrayBuffer()));"
        bodies={p:subprocess.check_output(["node","--input-type=module","-e",js,"https://cannainsider.eu"+p]) for p in a.SCROLL_ASSETS}
        calls=[]
        def read(host,path,method,version,status,*,peer=None):
            calls.append((host,path,method,status,peer));body=bodies[path];mime=a.SCROLL_ASSETS[path][2]
            return (body if method=="GET" else b""),{"X-CannaInsider-Version":version,"Content-Type":mime,"Content-Length":str(len(body)),"X-Content-Type-Options":"nosniff"}
        a.verify_scroll_assets(NEW,True,peer=OLD,reader=read)
        self.assertEqual(len(calls),len(a.sync.HOSTS)*len(a.SCROLL_ASSETS)*2)
        for host,path,method,status,peer in calls:self.assertEqual((status,peer),(200,OLD))
        calls.clear();a.verify_scroll_assets(OLD,False,peer=NEW,reader=read)
        self.assertTrue(all(x[2:]==("HEAD",404,NEW) for x in calls));self.assertEqual(len(calls),4)
        def wrong(host,path,method,version,status,*,peer=None):
            raw,h=read(host,path,method,version,status,peer=peer)
            return raw,{**h,"Content-Type":"text/html"}
        with self.assertRaisesRegex(ValueError,"MIME/nosniff"):
            a.verify_scroll_assets(NEW,True,reader=wrong)
        def changed(host,path,method,version,status,*,peer=None):
            raw,h=read(host,path,method,version,status,peer=peer)
            return (b"x"+raw[1:] if method=="GET" else raw),h
        with self.assertRaisesRegex(ValueError,"bytes mismatch"):
            a.verify_scroll_assets(NEW,True,reader=changed)
        def foreign(host,path,method,version,status,*,peer=None):
            raw,h=read(host,path,method,version,status,peer=peer)
            return raw,{**h,"X-CannaInsider-Version":FOREIGN}
        with self.assertRaisesRegex(ValueError,"version changed"):
            a.verify_scroll_assets(NEW,True,reader=foreign)
    def test_raw_alias_404_boundaries_and_negative_canary(self):
        descriptor={"files":{"explorer/index.html":{"sha256":a.sha(self.raw)}}};calls=[]
        def read(host,path,version):
            calls.append((path,"GET",version));self.assertEqual(path,"/ai-advocate-evidence-lab/snapshot/explorer/index.html")
            return self.raw,self.headers
        def head(host,path,method,version,status,*,peer=None):
            calls.append((path,method,version));self.assertEqual((method,status,peer),("HEAD",404,OLD))
            return b"",{"X-CannaInsider-Version":NEW}
        a.verify_scroll_snapshot_aliases(NEW,descriptor,read=read,peer=OLD,reader=head)
        self.assertEqual(len(calls),6)
        broken=lambda *args: (self.raw+a.SCROLL_MARKUP,self.headers)
        with self.assertRaisesRegex(ValueError,"historical alias"):
            a.verify_scroll_snapshot_aliases(NEW,descriptor,read=broken,reader=head)
        canary=doc("scroll-canary");pub=canary["public"];raw=b"%PDF-1.4 scroll-canary";calls=[]
        def pdf_read(host,path,version):
            calls.append(host);return raw,{"Content-Type":"application/pdf","X-CannaInsider-Version":version}
        with patch.object(a,"SCROLL_PDF_SAMPLE",(canary["id"],"/"+pub["pdf"],pub["sha256"],len(raw))):
            a.verify_scroll_pdf(NEW,reg(canary),read=pdf_read);self.assertEqual(set(calls),set(a.sync.HOSTS))
            with self.assertRaisesRegex(ValueError,"PDF canary differs"):
                a.verify_scroll_pdf(NEW,reg(canary),read=lambda *args:(raw+b"x",{"Content-Type":"application/pdf"}))
    def test_reuse_existing_API_reads_and_refuse_wrong_mime(self):
        c=reg(doc("scroll-canary"));u=uni(*c["documents"]);calls=[]
        def read(host,path,version):
            calls.append((host,path))
            return json.dumps(c if path=="/data/documents-2026.json" else u).encode(),{"Content-Type":"application/json"}
        self.assertEqual(a.verify_live(c,u,[],NEW,scroll_guard=True,read=read),1)
        self.assertEqual(len(calls),len(a.sync.HOSTS)*2)
        with self.assertRaisesRegex(ValueError,"registry MIME differs"):
            a.verify_live(c,u,[],NEW,scroll_guard=True,read=lambda *args:(b"{}",{"Content-Type":"text/html"}))

class BoundedEditorialParallelReadbackTests(unittest.TestCase):
    """Use real bounded workers; every successful pair is independently read."""
    def instrument(self, responses, failure=None):
        import threading
        import time
        from collections import Counter
        lock=threading.Lock()
        stats={"active":0,"max":0,"calls":Counter()}
        def read(host,path,version):
            self.assertIn(host,a.sync.HOSTS)
            self.assertEqual(version,NEW)
            with lock:
                stats["active"]+=1
                stats["max"]=max(stats["max"],stats["active"])
                stats["calls"][host,path]+=1
            try:
                time.sleep(0.015)
                if failure is not None:
                    failure(host,path)
                return responses[path],{"Content-Type":"text/html","X-CannaInsider-Version":NEW}
            finally:
                with lock:stats["active"]-=1
        return read,stats

    def test_web_checks_every_snapshot_and_live_endpoint_with_four_workers(self):
        names=["assets/test-%d.txt" % n for n in range(8)]
        responses={prefix+name:name.encode() for name in names for prefix in ("/","/snapshot/")}
        probes={(h,"/snapshot/"+p):a.sha(responses["/snapshot/"+p]) for h in a.sync.HOSTS for p in names}
        read,stats=self.instrument(responses)
        a.verify_web_readback(probes,NEW,web={"paths":names},read=read)
        expected={(h,p) for h in a.sync.HOSTS for p in responses}
        self.assertEqual(set(stats["calls"]),expected)
        self.assertTrue(all(n==1 for n in stats["calls"].values()))
        self.assertEqual(stats["max"],4)
        self.assertEqual(stats["active"],0)
        # One changed live body must still fail closed.
        responses["/assets/test-4.txt"]=b"different"
        with self.assertRaisesRegex(ValueError,"live static asset differs"):
            a.verify_web_readback(probes,NEW,web={"paths":names},read=read)
        self.assertEqual(stats["active"],0)

    def test_web_parallel_failures_are_reported_in_inventory_order_and_joined(self):
        import time
        names=["assets/first.txt","assets/second.txt","assets/third.txt"]
        responses={prefix+name:name.encode() for name in names for prefix in ("/","/snapshot/")}
        probes={(h,"/snapshot/"+p):a.sha(responses["/snapshot/"+p]) for h in a.sync.HOSTS for p in names}
        def fail(host,path):
            if host==a.sync.HOSTS[0] and path=="/snapshot/assets/first.txt":
                time.sleep(0.045)
                raise ValueError("first exact verification failure")
            if host==a.sync.HOSTS[0] and path=="/snapshot/assets/second.txt":
                raise ValueError("second faster exact verification failure")
        read,stats=self.instrument(responses,fail)
        with self.assertRaisesRegex(ValueError,"first exact verification failure"):
            a.verify_web_readback(probes,NEW,web={"paths":names},read=read)
        self.assertEqual(stats["active"],0)

    def test_historical_aliases_are_fresh_exact_and_bounded(self):
        names=a.editorial_payload.PATHS
        html=b"<html><body></body></html>\n"
        responses={"/snapshot/web/"+name:(html if name=="explorer/index.html" else name.encode()) for name in names}
        responses["/web/explorer/"]=html
        descriptor={"files":{name:{"sha256":a.sha(responses["/snapshot/web/"+name]),
                   "size":len(responses["/snapshot/web/"+name])} for name in names}}
        probes=a.editorial_target_probes(descriptor)
        read,stats=self.instrument(responses)
        with patch.object(a,"verify_web_readback") as primary:
            a.editorial_readback(probes,NEW,descriptor,read=read)
        primary.assert_called_once()
        expected={(h,p) for h in a.sync.HOSTS for p in responses}
        self.assertEqual(set(stats["calls"]),expected)
        self.assertTrue(all(n==1 for n in stats["calls"].values()))
        self.assertEqual(stats["max"],4)
        self.assertEqual(stats["active"],0)
        responses["/snapshot/web/explorer/app.mjs"]=b"different"
        with patch.object(a,"verify_web_readback"),self.assertRaisesRegex(ValueError,"retained editorial historical alias differs"):
            a.editorial_readback(probes,NEW,descriptor,read=read)
        self.assertEqual(stats["active"],0)


class BoundedSpecialEditorialReadbackTests(unittest.TestCase):
    def run_fixture(self, selected, wrong=None):
        import collections, threading, time, types
        p=types.SimpleNamespace(COVER_PATH='cover.webp',CATALOG_PATH='catalog.json',A35_PATH='a35.js',HOME_LAYOUT_PATH='layout.css',SITE_SEARCH_PATH='search.js',PATHS=())
        assets=(p.COVER_PATH,p.CATALOG_PATH,p.A35_PATH,p.HOME_LAYOUT_PATH,p.SITE_SEARCH_PATH)
        bodies={x:x.encode() for x in assets}
        mimes=dict(zip(assets,('image/webp','application/json','application/javascript','text/css','application/javascript')))
        p.inventory=lambda files:set(files)
        def text_or_cover(path,raw):
            if raw!=bodies[path]:raise ValueError('wrong bytes')
        p.text_or_cover=text_or_cover
        hosts=a.sync.HOSTS;link=b'<link id="approved">';calls=collections.Counter();lock=threading.Lock();active=peak=0
        expected=collections.Counter()
        for host in hosts:
            for i,asset in enumerate(assets):
                if asset not in selected:continue
                for prefix in (('', '/web/', '/snapshot/') if i<2 else ('','/web/','/ai-advocate-evidence-lab/','/snapshot/')):
                    expected[host,(prefix or '/')+asset]+=1
                expected[host,'/snapshot/web/'+asset]+=1
            if p.HOME_LAYOUT_PATH in selected:
                for name in ('index.html','en.html'):
                    for prefix in ('/','/snapshot/'):expected[host,prefix+name]+=1
            if p.A35_PATH in selected:
                for name in ('index.html','en.html'):expected[host,'/kc/'+name]+=1
        def read(host,path,version):
            nonlocal active,peak
            self.assertEqual(version,NEW)
            with lock:calls[host,path]+=1;active+=1;peak=max(peak,active)
            try:
                time.sleep(.002);name=path.split('/')[-1]
                if path.startswith('/kc/'):
                    lang,label=('cs','Státu lásky čas: ověřený přehled') if name=='index.html' else ('en','State Love Time: verified overview')
                    raw=('<article><span>GODOT ONLINE</span><h3><a href="/explorer/?view=godot&amp;lang='+lang+'">'+label+'</a></h3></article>').encode();headers={}
                elif name in ('index.html','en.html'):raw=link;headers={'Content-Type':'text/html'}
                else:raw=bodies[name];headers={'Content-Type':mimes[name],'X-Content-Type-Options':'nosniff'}
                return (b'bad' if wrong==(host,path) else raw),headers
            finally:
                with lock:active-=1
        probes={(h,'/snapshot/'+path):a.sha(bodies[path]) for h in hosts for path in selected}
        desc={'files':{path:{'size':len(bodies[path]),'sha256':a.sha(bodies[path])} for path in selected}}
        with patch.object(a,'editorial_payload',p),patch.object(a,'editorial_target_probes',return_value=probes),patch.object(a,'verify_web_readback'),patch.object(a,'scroll_enabled',return_value=False),patch.object(a,'editorial_successor_live_validator',return_value=types.SimpleNamespace(HOME_LAYOUT_LINK=link)):
            if wrong is None:a.editorial_readback(probes,NEW,desc,read=read)
            else:
                with self.assertRaises(ValueError):a.editorial_readback(probes,NEW,desc,read=read)
        self.assertEqual(active,0);self.assertLessEqual(peak,4)
        if wrong is None:self.assertEqual(calls,expected)
        return expected,peak
    def test_all_optional_scopes_and_every_corrupt_route(self):
        assets=('cover.webp','catalog.json','a35.js','layout.css','search.js')
        for flags in range(32):
            with self.subTest(flags=flags):self.run_fixture([x for i,x in enumerate(assets) if flags&(1<<i)])
        expected,peak=self.run_fixture(assets);self.assertEqual(sum(expected.values()),58);self.assertGreaterEqual(peak,2)
        for wrong in expected:
            with self.subTest(route=wrong):self.run_fixture(assets,wrong)


class DeterministicChronologyRetryTests(unittest.TestCase):
    def test_exact_semantic_failure_rolls_back_after_one_read(self):
        state=[OLD];deployments=[];reads=[];waits=[];rollbacks=[]
        def deploy(v):deployments.append(v);state[0]=v
        def readback(v):
            reads.append(v)
            raise a.DeterministicChronologyMismatch("fixture")
        with self.assertRaisesRegex(ValueError,"previous version restored and verified"):
            a.activate_transaction(lambda:state[0],deploy,readback,rollbacks.append,lambda:None,OLD,NEW,waits.append)
        self.assertEqual(deployments,[NEW,OLD])
        self.assertEqual(reads,[NEW]);self.assertEqual(waits,[])
        self.assertEqual(rollbacks,[OLD]);self.assertEqual(state[0],OLD)
    def test_transient_failures_still_use_existing_bounded_retries(self):
        state=[OLD];reads=[];waits=[]
        def deploy(v):state[0]=v
        def readback(v):
            reads.append(v)
            if len(reads)<3:raise TimeoutError("fixture")
            return "verified"
        result=a.activate_transaction(lambda:state[0],deploy,readback,lambda _:self.fail("rollback"),lambda:None,OLD,NEW,waits.append)
        self.assertEqual(result,"verified");self.assertEqual(reads,[NEW]*3);self.assertEqual(waits,[5,5])
    def test_exit_code_only_for_exact_final_verifier(self):
        import subprocess
        cmd=["node","/test/scripts/verify-cannainsider-production.mjs","prior","target","x"]
        with patch.object(a,"cli",side_effect=subprocess.CalledProcessError(78,cmd)):
            with self.assertRaises(a.DeterministicChronologyMismatch):a.final_production_verifier_cli(cmd)
        with patch.object(a,"cli",side_effect=subprocess.CalledProcessError(1,cmd)):
            with self.assertRaises(subprocess.CalledProcessError):a.final_production_verifier_cli(cmd)
        with patch.object(a,"cli") as mock:
            with self.assertRaisesRegex(ValueError,"unexpected final production verifier command"):a.final_production_verifier_cli(["node","other.mjs","fixture"])
        mock.assert_not_called()

if __name__=="__main__":unittest.main()
