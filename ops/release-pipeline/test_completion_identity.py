import copy
import unittest
from unittest.mock import patch
import select_release as selector
from completion_identity import select_completed_run, REPO, WORKFLOW

SHA = "a"*40

def run():
    return {"id": 123, "run_attempt": 1, "head_sha": SHA, "head_branch": "main",
            "event": "push", "path": WORKFLOW, "status": "completed", "conclusion": "success",
            "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO}}

class IdentityTests(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(select_completed_run(run(), run(), run(), SHA), 123)

    def test_retry_exact_attempt(self):
        a = run()
        a["run_attempt"] = 2
        self.assertEqual(select_completed_run(a, a, a, SHA), 123)
        with self.assertRaises(ValueError):
            select_completed_run(run(), a, a, SHA)

    def test_invalid_identity_fields(self):
        for key, value in {"head_sha": "b"*40, "head_branch": "feature", "event": "pull_request",
                           "path": ".github/workflows/other.yml", "status": "in_progress",
                           "conclusion": "failure", "repository": {"full_name":"fork/repo"},
                           "head_repository": {"full_name":"fork/repo"}, "id": True,
                           "run_attempt": 0}.items():
            for index in range(3):
                candidates = [run(), run(), run()]
                candidates[index][key] = value
                with self.subTest(key=key,index=index), self.assertRaises(ValueError):
                    select_completed_run(*candidates, SHA)

    def test_superseded(self):
        a = run()
        a["id"] = 124
        with self.assertRaises(ValueError):
            select_completed_run(run(), run(), a, SHA)

    def test_main_moved(self):
        with self.assertRaises(ValueError):
            select_completed_run(run(), run(), run(), "b"*40)

    def test_missing_fields(self):
        for key in run():
            a = run()
            del a[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                select_completed_run(a, run(), run(), SHA)

class A10CompletionTests(unittest.TestCase):
    def make_review(self):
        return {**run(),"event":"workflow_dispatch","display_title":selector.A10_READONLY_TITLE,"created_at":"2026-12-24T04:00:00Z","id":124}
    def jobs(self):
        return {"total_count":5,"jobs":[dict(run_id=124,name=n,status="completed",conclusion=c) for n,c in selector.A10_READONLY_JOBS.items()]}
    def test_exact_authenticated_review(self):
        with patch.object(selector,"api",return_value=self.jobs()) as api:
            self.assertTrue(selector.completed_a10_readonly(self.make_review(),SHA))
            api.assert_called_once_with("actions/runs/124/attempts/1/jobs?per_page=100")
    def test_title_alone_never_excludes(self):
        for j in [dict(total_count=0,jobs=[]),dict(total_count=5,jobs=[{**x,"conclusion":"success"} for x in self.jobs()["jobs"]])]:
            with patch.object(selector,"api",return_value=j), self.assertRaises(ValueError):
                selector.completed_a10_readonly(self.make_review(),SHA)
    def test_failed_pending_never_excluded(self):
        for status,conclusion in [("queued",None),("in_progress",None),("completed","failure")]:
            with patch.object(selector,"api") as api:
                self.assertFalse(selector.completed_a10_readonly({**self.make_review(),"status":status,"conclusion":conclusion},SHA))
                api.assert_not_called()
    def test_match_title_push_not_excluded(self):
        with patch.object(selector,"api") as api:
            self.assertFalse(selector.completed_a10_readonly({**self.make_review(),"event":"push"},SHA))
            api.assert_not_called()
    def test_latest_ordinary_still_selected(self):
        normal={**run(),"created_at":"2026-12-24T03:00:00Z"}
        review=self.make_review()
        with patch.object(selector,"api",side_effect=[{"total_count":2,"workflow_runs":[normal,review]},self.jobs()]):
            self.assertEqual(selector.latest_run(SHA),normal)
    def test_no_fallback_pending_or_failed_normal(self):
        older={**run(),"created_at":"2026-12-24T02:00:00Z"}
        for status,conclusion in [("queued",None),("in_progress",None),("completed","failure")]:
            normal={**run(),"id":125,"created_at":"2026-12-24T05:00:00Z","status":status,"conclusion":conclusion}
            with patch.object(selector,"api",side_effect=[{"total_count":3,"workflow_runs":[older,self.make_review(),normal]},self.jobs()]):
                self.assertEqual(selector.latest_run(SHA),normal)
    def test_bad_attempt_or_run_identity(self):
        j=self.jobs();j["jobs"][0]["run_id"]=999
        with patch.object(selector,"api",return_value=j),self.assertRaises(ValueError):
            selector.completed_a10_readonly(self.make_review(),SHA)
    def test_only_review_does_not_create_audit(self):
        with patch.object(selector,"api",side_effect=[{"total_count":1,"workflow_runs":[self.make_review()]},self.jobs()]):
            self.assertIsNone(selector.latest_run(SHA))

if __name__ == "__main__":
    unittest.main(verbosity=2)
