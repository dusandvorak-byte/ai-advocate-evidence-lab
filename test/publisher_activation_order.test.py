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
        workflow = WORKFLOW.read_text(encoding="utf-8")
        mutations = [
            line.strip()
            for line in workflow.splitlines()
            if 'sql="' in line and "runtime_pointer" in line
        ]
        self.assertEqual(len(mutations), 2)
        for mutation in mutations:
            self.assertIn(
                "WHERE singleton=1 AND revision='$PUBLIC_SHA'",
                mutation
            )
            self.assertNotIn("ON CONFLICT", mutation)

if __name__ == "__main__":
    unittest.main()
