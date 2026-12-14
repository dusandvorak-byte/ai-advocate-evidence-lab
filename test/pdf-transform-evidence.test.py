"""Synthetic same-run capture / final-audit / exact-byte reuse regression."""
import copy
import hashlib
from pathlib import Path
import tempfile
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pdf_transform_snapshot import capture_inputs, build_reuse_plan, CHECKS
from pdf_transform_runtime import comparable_entries, compare_fresh_results, verified_candidate_bytes


class TransformEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.web = self.root / "web"
        self.stage = self.root / "stage"
        self.rel = "documents/test.pdf"
        self.original = b"%PDF-1.4\nsynthetic archived bytes\n%%EOF\n"
        self.output = b"%PDF-1.4\nsynthetic public bytes\n%%EOF\n"
        self.source_sha = hashlib.sha256(self.original).hexdigest()
        self.output_sha = hashlib.sha256(self.output).hexdigest()
        self.write(self.web / self.rel, self.original)
        self.write(self.stage / self.rel, self.output)
        self.write(self.stage / "web" / self.rel, self.output)
        self.origin = dict(repository="dusandvorak-byte/ai-advocate-evidence-lab",
            workflow=".github/workflows/trusted-pdf-shard-diagnostic.yml",
            run_id=1, run_attempt=1, source_commit="1"*40)
        self.rows = {self.rel: [{"id": "test", "public": {"pdf": self.rel}}]}
        self.options = dict(policy_sha="a"*64, identity="b"*64, engine_sha="c"*64,
                            path_policy_sha="d"*64, origin=self.origin)
        self.snapshot = self.capture()
        self.report = {
            "schema_version": "1.1-sliced", "checkout_commit": "1"*40, "github_event_sha": "1"*40,
            "expected_pr_head_commit": "1"*40, "base_is_ancestor": True,
            "summary": {"hard_failure_count": 0, "hard_failures": [],
                        "human_content_privacy_review_still_required": True, "all_final_staged_pdf_count": 2},
            "registry_web_stage_reconciliation": {"staged_set_exact_match": True,
                                                 "id69_absent_from_final_release_state": True},
            "privacy_hardening": {"schema_version": "1.2", "policy_sha256": "a"*64,
                                 "authenticated_private_policy_identity": "b"*64, "hard_failure_count": 0,
                                 "hard_failures": [], "documents": [{
                                     "id": "test", "registered": True, "public_path": self.rel,
                                     "input_sha256": self.source_sha, "output_sha256": self.output_sha,
                                     "changed": True, "page_count": 1, "strategy": "redact",
                                     "redaction_matches": [{"page": 1, "rule": "synthetic"}],
                                     "trigger_reasons": ["private_match"], "text_fallback": None,
                                     "known_private_identifier_hits_after": [],
                                     "decoded_private_identifier_hits_after": [],
                                 }]},
            "all_final_web_pdfs": [{
                "published_path": p, "sha256": self.output_sha, "page_count": 1, "derivative": True,
                "registry_ids": ["test"], "xmp_present": False,
                "checks": {k: True for k in CHECKS | {"derivative_xmp_removed"}}
            } for p in (self.rel, "web/" + self.rel)],
        }

    def write(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def capture(self, **overrides):
        return capture_inputs(web=self.web, by_path=self.rows, **(self.options | overrides))

    def plan(self):
        return build_reuse_plan(snapshot=self.snapshot, report=self.report, stage=self.stage,
                                expected_origin=self.origin)

    def test_exact_audited_redaction_and_unchanged_input(self):
        plan = self.plan()
        self.assertEqual(len(plan["entries"]), 1)
        self.assertFalse(plan["authorization_granted"])
        self.assertFalse(plan["skip_scan_granted"])
        row = comparable_entries(self.capture(), plan)[self.rel]
        self.assertEqual(verified_candidate_bytes(self.web / self.rel, row, self.stage), self.output)
        self.assertEqual((self.web / self.rel).read_bytes(), self.original)

    def test_clean_unchanged_requires_two_exact_audits_and_fresh_inspection(self):
        self.report["privacy_hardening"]["documents"] = []
        for row in self.report["all_final_web_pdfs"]:
            row["sha256"] = self.source_sha
        for path in (self.stage / self.rel, self.stage / "web" / self.rel):
            self.write(path, self.original)
        plan = self.plan()
        self.assertEqual(len(plan["entries"]), 1)
        row = plan["entries"][0]
        self.assertEqual(row["strategy"], "unchanged_clean")
        self.assertEqual(verified_candidate_bytes(self.web / self.rel, row, self.stage), self.original)
        clean = dict(source_sha256=self.source_sha, page_count=1, reasons=[], xmp_present=False,
                     decoded_scan_ok=True, decoded_private_hits=[], text_scan_ok=True,
                     qpdf_structurally_valid=True, pdf_revision_markers_bound=True,
                     pdf_single_revision_only=True)
        for inspection, expected in (({}, 0), (clean, 1),
                                     (dict(clean, reasons=["private_match"]), 0),
                                     (dict(clean, xmp_present=True), 0)):
            stats = compare_fresh_results(self.snapshot, plan, [], self.web, {self.rel: inspection})
            self.assertEqual(stats["exact_matches"], expected)
            self.assertEqual(stats["skipped"], 0)
        self.report["all_final_web_pdfs"][1]["sha256"] = self.output_sha
        self.assertEqual(self.plan()["entries"], [])

    def test_changed_policy_tool_context_or_source_is_miss(self):
        plan = self.plan()
        for field in ("policy_sha", "identity", "engine_sha", "path_policy_sha"):
            self.assertEqual(comparable_entries(self.capture(**{field: "f"*64}), plan), {})
        self.rows[self.rel][0]["public"]["verification_status"] = "changed"
        self.assertEqual(comparable_entries(self.capture(), plan), {})
        self.rows[self.rel][0]["public"].pop("verification_status")
        self.write(self.web / self.rel, self.original + b"changed")
        self.assertEqual(comparable_entries(self.capture(), plan), {})
        self.assertIsNone(verified_candidate_bytes(self.web / self.rel, plan["entries"][0], self.stage))

    def test_revoked_or_special_path_is_miss(self):
        plan = self.plan()
        self.assertEqual(comparable_entries(self.capture(excluded_paths={self.rel}), plan), {})
        self.rows[self.rel][0]["release_excluded"] = True
        self.assertEqual(comparable_entries(self.capture(), plan), {})

    def test_tampered_mirror_and_audit_are_rejected(self):
        self.write(self.stage / "web" / self.rel, b"tamper")
        with self.assertRaisesRegex(ValueError, "stage bytes"):
            self.plan()
        self.write(self.stage / "web" / self.rel, self.output)
        self.report["all_final_web_pdfs"][0]["checks"].pop("inline_images_absent")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            self.plan()

    def test_failed_audit_or_wrong_source_is_rejected(self):
        self.report["summary"]["hard_failure_count"] = 1
        with self.assertRaisesRegex(ValueError, "audit not clean"):
            self.plan()
        self.report["summary"]["hard_failure_count"] = 0
        self.report["checkout_commit"] = "2"*40
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            self.plan()

    def test_no_fabricated_transform_proof(self):
        row = self.report["privacy_hardening"]["documents"][0]
        for field, value in (("input_sha256", "f"*64), ("text_fallback", {}),
                             ("redaction_matches", []), ("trigger_reasons", ["inspection_timeout"])):
            old = row[field]
            row[field] = value
            self.assertEqual(self.plan()["entries"], [])
            row[field] = old

    def test_shadow_measures_exact_results_and_mismatch(self):
        plan = self.plan()
        current = self.capture()
        self.write(self.web / self.rel, self.output)
        result = dict(rel=self.rel, failures=[], changed=True, before_sha=self.source_sha,
                      after_sha=self.output_sha, before_pages=1, after_pages=1, strategy="redact",
                      matches=[{"page": 1, "rule": "synthetic"}], text_fallback=None)
        stats = compare_fresh_results(current, plan, [result], self.web)
        self.assertEqual((stats["potential_hits"], stats["exact_matches"], stats["skipped"]), (1, 1, 0))
        result["after_sha"] = "f"*64
        stats = compare_fresh_results(current, plan, [result], self.web)
        self.assertEqual(stats["mismatches"], 1)


    def test_shadow_reports_global_identity_miss_without_reuse(self):
        plan = self.plan()
        current = self.capture(engine_sha="f"*64)
        stats = compare_fresh_results(current, plan, [], self.web)
        self.assertEqual(stats["identity_mismatches"], ["engine_sha256"])
        self.assertEqual(stats["prior_entry_count"], 1)
        self.assertEqual(stats["path_identity_matches"], 1)
        self.assertEqual(stats["potential_hits"], 0)
        self.assertEqual(stats["exact_matches"], 0)
        self.assertEqual(stats["skipped"], 0)
        self.assertTrue(stats["fresh_scan_authoritative"])
        self.assertEqual(comparable_entries(current, plan), {})
        self.assertEqual(compare_fresh_results(self.capture(), plan, [], self.web)["identity_mismatches"], [])


class OfflineFragmentIdentityTests(unittest.TestCase):
    def test_exact_detached_head_and_reject_mismatch(self):
        import os
        from unittest.mock import patch
        from fragment_checkout_identity import exact_checkout_sha
        repo = "dusandvorak-byte/ai-advocate-evidence-lab"
        env = dict(EVIDENCE_LAB_OFFLINE_FRAGMENT="1", GITHUB_ACTIONS="true",
                   GITHUB_EVENT_NAME="push", GITHUB_REF="refs/heads/main",
                   GITHUB_REPOSITORY=repo, GITHUB_RUN_ID="1", GITHUB_SHA="a"*40,
                   GITHUB_WORKFLOW_REF=repo+"/.github/workflows/trusted-pdf-shard-diagnostic.yml@refs/heads/main")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, env, clear=True):
            root = Path(tmp)
            (root / ".git").mkdir()
            head = root / ".git/HEAD"
            head.write_text("a"*40+"\n")
            with patch.object(sys, "argv", ["sliced.py", "pdf-shard", "0", "16"]):
                self.assertEqual(exact_checkout_sha(root), "a"*40)
                for bad in ("b"*40+"\n", "ref: refs/heads/main\n"):
                    head.write_text(bad)
                    with self.assertRaises(ValueError):
                        exact_checkout_sha(root)
            head.write_text("a"*40+"\n")
            with patch.object(sys, "argv", ["sliced.py", "assemble", "16"]):
                with self.assertRaises(ValueError):
                    exact_checkout_sha(root)

    def test_incremental_requires_exact_trusted_detached_head_and_mode(self):
        import os
        from unittest.mock import patch
        from fragment_checkout_identity import exact_checkout_sha
        repo = "dusandvorak-byte/ai-advocate-evidence-lab"
        env = dict(EVIDENCE_LAB_OFFLINE_FRAGMENT="1", EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT="1",
                   GITHUB_ACTIONS="true", GITHUB_EVENT_NAME="push", GITHUB_REF="refs/heads/main",
                   GITHUB_REPOSITORY=repo, GITHUB_RUN_ID="1", GITHUB_SHA="a"*40,
                   GITHUB_WORKFLOW_REF=repo+"/.github/workflows/trusted-pdf-shard-diagnostic.yml@refs/heads/main")
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, env, clear=True):
            root = Path(tmp)
            (root / ".git").mkdir()
            head = root / ".git/HEAD"
            head.write_text("a"*40+"\n")
            with patch.object(sys, "argv", ["sliced.py", "incremental"]):
                self.assertEqual(exact_checkout_sha(root), "a"*40)
                for changes in ({"EVIDENCE_LAB_INCREMENTAL_FINAL_AUDIT": "0"},
                                {"GITHUB_REF": "refs/heads/untrusted"},
                                {"GITHUB_SHA": "b"*40}):
                    with patch.dict(os.environ, changes), self.assertRaises(ValueError):
                        exact_checkout_sha(root)
                head.write_text("ref: refs/heads/main\n")
                with self.assertRaises(ValueError):
                    exact_checkout_sha(root)
            head.write_text("a"*40+"\n")
            for args in (["incremental", "extra"], ["assemble", "1"]):
                with patch.object(sys, "argv", ["sliced.py", *args]), self.assertRaises(ValueError):
                    exact_checkout_sha(root)


class WorkflowOptInTests(unittest.TestCase):
    def test_default_shadow_and_explicit_reuse_only(self):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        workflow = (root / ".github/workflows/trusted-pdf-shard-diagnostic.yml").read_text()
        start = workflow.index("      - name: Prepare optional transformation measurement or explicit reuse")
        end = workflow.index("      - name: Materialize trusted public tree", start)
        step = workflow[start:end]
        self.assertIn("if: vars.EVIDENCE_LAB_PDF_TRANSFORM_SHADOW == '1'", step)
        self.assertIn("PDF_TRANSFORM_REUSE_OPT_IN: ${{ vars.EVIDENCE_LAB_PDF_TRANSFORM_REUSE }}", step)
        # Reuse the isolated production-shell harness: no network or private policy.
        spec = importlib.util.spec_from_file_location("pilot_gate", root / "ops/cache-activation-readiness/test_pilot_gate.py")
        pilot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(pilot)
        harness = pilot.PilotGateTests()
        for flag, expected in ((None, "shadow"), ("", "shadow"), ("0", "shadow"),
                               ("true", "shadow"), ("1", "reuse"), ("1; exit 1", "shadow")):
            with self.subTest(flag=flag):
                self.assertEqual(harness.exercise(opt_in=flag), expected)
                self.assertEqual(harness.exercise(opt_in=flag, fetch_ok=False), "shadow")
                self.assertEqual(harness.exercise(opt_in=flag, diagnostic_ok=False), "shadow")

    def test_fresh_final_audit_not_conditional_on_reuse(self):
        workflow = (Path(__file__).resolve().parents[1] /
                    ".github/workflows/trusted-pdf-shard-diagnostic.yml").read_text()
        self.assertIn("python3 scripts/audit-release-evidence-sliced.py incremental", workflow)
        self.assertNotIn("matrix:\n        shard:", workflow)
        self.assertIn("python3 scripts/audit-release-evidence-sliced.py assemble 1", workflow)
        self.assertIn("node scripts/verify-approved-ct-pilot.mjs --staged", workflow)
        self.assertEqual(workflow.count("PDF_TRANSFORM_REUSE_OPT_IN"), 2)


class CompatibleBaselineSelectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import importlib.util
        root = Path(__file__).resolve().parents[1]
        spec = importlib.util.spec_from_file_location("transform_fetch", root / "scripts/fetch-pdf-transform-evidence.py")
        cls.fetch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.fetch)

    def setUp(self):
        self.rows = [{"run_id": i, "sha": str(i) * 40} for i in (3, 2, 1)]

    def test_newer_nonfresh_plan_does_not_mask_ready_baseline(self):
        called = []
        def readiness(run_id, sha):
            called.append((run_id, sha))
            return run_id == 2
        self.assertEqual(self.fetch.choose_compatible(iter(self.rows), True, readiness), self.rows[1])
        self.assertEqual(called, [(3, "3"*40), (2, "2"*40)])

    def test_no_ready_baseline_falls_back_to_newest_compatible_shadow(self):
        self.assertEqual(self.fetch.choose_compatible(iter(self.rows), True, lambda *_: False), self.rows[0])
        self.assertIsNone(self.fetch.choose_compatible(iter(()), True, lambda *_: False))

    def test_readiness_search_is_bounded(self):
        called = []
        rows = [{"run_id": i, "sha": str(i) * 40} for i in (5, 4, 3, 2, 1)]
        def readiness(run_id, _):
            called.append(run_id)
            return run_id == 2
        self.assertEqual(self.fetch.choose_compatible(iter(rows), True, readiness), rows[0])
        self.assertEqual(called, [5, 4, 3])

    def test_disabled_opt_in_does_not_probe_older_runs(self):
        def forbidden(*_):
            self.fail("readiness queried without opt-in")
        self.assertEqual(self.fetch.choose_compatible(iter(self.rows), False, forbidden), self.rows[0])

    def test_readiness_must_be_fresh_and_bound_to_exact_run(self):
        import json
        from unittest.mock import patch
        row = dict(scope="shadow-cache-eligibility-diagnostic", source_sha="2"*40,
                   audit_run_id=2, eligible=True, reuse_authorized=False,
                   fresh_final_audit_required=True, potential_hits=4,
                   exact_matches=4, mismatches=0, identity_mismatches=[])
        for changes, expected in (({}, True), ({"audit_run_id": 3}, False),
                                   ({"source_sha": "1"*40}, False),
                                   ({"fresh_final_audit_required": False}, False),
                                   ({"mismatches": 1}, False), ({"potential_hits": 0}, False)):
            with self.subTest(changes=changes), patch.object(self.fetch.subprocess, "check_output",
                                                            return_value=json.dumps(row | changes)):
                self.assertEqual(self.fetch.verified_shadow_ready(2, "2"*40), expected)
        with patch.object(self.fetch.subprocess, "check_output", side_effect=self.fetch.subprocess.TimeoutExpired("test", 1)):
            self.assertFalse(self.fetch.verified_shadow_ready(2, "2"*40))


if __name__ == "__main__":
    unittest.main()
