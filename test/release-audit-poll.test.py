"""Event-driven exact-SHA handoff; no network, no sleep, no private secrets."""
import sys
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"ops/release-pipeline"))
import select_release as s

SHA="a"*40
HEAD="b"*40
def run(**kwargs):
    return dict({"id":123,"run_attempt":1,"head_sha":SHA,"head_branch":"main",
                 "path":s.WORKFLOW,"event":"push","status":"completed","conclusion":"success",
                 "repository":{"full_name":s.REPO},"head_repository":{"full_name":s.REPO}},**kwargs)

class CompletionTests(unittest.TestCase):
    def test_exact_completion(self):
        self.assertEqual(s.select_run(run(),run(),run(),SHA),123)
        self.assertEqual(s.select_run(None,run(),run(),SHA),123)

    def test_pending_returns_without_wait(self):
        self.assertIsNone(s.select_run(None,None,run(status="in_progress",conclusion=None),SHA))

    def test_wrong_identity_or_failure_rejected(self):
        for changes in ({"head_sha":HEAD},{"head_branch":"feature"},{"id":"123"},
                        {"event":"pull_request"},{"path":"other.yml"},{"head_repository":{"full_name":"other/repo"}},
                        {"conclusion":"failure"},{"conclusion":"cancelled"}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                s.select_run(None,None,run(**changes),SHA)
        with self.assertRaises(ValueError):
            s.select_run(run(),run(run_attempt=2),run(run_attempt=2),SHA)

    def test_superseded_completion_skips(self):
        self.assertIsNone(s.select_run(run(),run(),run(id=124,status="in_progress",conclusion=None),SHA))

    def test_exact_authorization(self):
        data={"schema_version":1,"authorization_scope":"publish-evidence-lab-gh-pages",
              "authorized":True,"authorized_target_sha":SHA}
        self.assertEqual(s.authorization(HEAD,[SHA],[s.AUTH],data),SHA)
        self.assertIsNone(s.authorization(HEAD,[SHA],[s.AUTH,"web/index.html"],data))
        for changed in ({"authorized":False},{"authorized_target_sha":"c"*40},{"schema_version":True}):
            with self.assertRaises(ValueError):
                s.authorization(HEAD,[SHA],[s.AUTH],data|changed)
        with self.assertRaises(ValueError):
            s.authorization(HEAD,[SHA,"c"*40],[s.AUTH],data)

    def test_both_consumers_are_event_driven(self):
        for path in ("publish-gh-pages-branch.yml","validate-evidence-lab-2.yml"):
            text=(ROOT/".github/workflows"/path).read_text(encoding="utf-8")
            self.assertIn("workflow_run:",text)
            self.assertIn("types: [completed]",text)
            self.assertIn("Trusted incremental PDF audit",text)
            self.assertNotIn("SECONDS + 5100",text)
            self.assertNotIn("gh run list",text)
            self.assertNotIn("Počkat na autoritativní",text)
            self.assertIn("python3 ops/release-pipeline/select_release.py",text)

if __name__=="__main__":
    unittest.main(verbosity=2)
