import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/cannainsider-publish.yml"

class PublisherActivationOrderTest(unittest.TestCase):
    def test_d1_preparation_does_not_switch_live_pointer(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")

        start = workflow.index(
            "      - name: Persist D1 rollback anchor BEFORE authority switch"
        )
        end = workflow.index(
            "      - name: Activate prepared version and verify production, or roll back",
            start
        )

        preparation = workflow[start:end]
        commands = [
            line for line in preparation.splitlines()
            if "python3 cannainsider3/d1-runtime-state.py" in line
        ]

        self.assertEqual(len(commands), 1)
        self.assertIn(
            "--stage-only",
            commands[0],
            "D1 preparation must not change the live runtime pointer"
        )

    def test_recovery_never_overwrites_foreign_pointer(self):
        from pathlib import Path
        workflow = Path(".github/workflows/cannainsider-publish.yml").read_text(encoding="utf-8")
        recovery = workflow.split("  recover-production:",1)[1]
        recovery = recovery.split('echo "Recovery: $status"',1)[0]
        self.assertNotIn("UPDATE runtime_pointer",recovery)
        self.assertNotIn("DELETE FROM runtime_pointer",recovery)
        self.assertNotIn("INSERT INTO runtime_pointer",recovery)
        self.assertIn("SELECT revision FROM runtime_pointer",recovery)
        activation = Path("cannainsider3/activate-public-mirror.py").read_text(encoding="utf-8")
        self.assertIn("def recovery_restore():",activation)
        self.assertIn("recovery_restore()",activation)


    def test_web_only_recovery_preserves_document_revision(self):
        activation = (
            ROOT / "cannainsider3/activate-public-mirror.py"
        ).read_text(encoding="utf-8")

        recovery = activation.split(
            "                elif recovering:",1
        )[1]

        self.assertIn(
            "web-only recovery changed document revision",
            recovery
        )
        self.assertIn(
            "web-only D1 pointer mismatch",
            recovery
        )
        self.assertIn(
            "rows==[{\"revision\":target}]",
            recovery
        )
        self.assertIn(
            "verify_web_pointer()",
            recovery
        )

    def test_recovery_deployment_checks_foreign_pointer(self):
        activation = (
            ROOT / "cannainsider3/activate-public-mirror.py"
        ).read_text(encoding="utf-8")

        self.assertIn(
            "foreign D1 pointer before recovery deployment",
            activation
        )

if __name__ == "__main__":
    unittest.main()
