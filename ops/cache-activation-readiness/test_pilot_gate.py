"""Exercise the actual production route-selection shell with synthetic events."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

WORKFLOW=Path(__file__).resolve().parents[2]/".github/workflows/trusted-pdf-shard-diagnostic.yml"

class PilotGateTests(unittest.TestCase):
    def exercise(self,event,requested):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"out"
            env=dict(os.environ,GITHUB_EVENT_NAME=event,REQUEST_RECOVERY=requested,GITHUB_OUTPUT=str(out))
            block=WORKFLOW.read_text().split("      - name: Select routine append or explicit recovery\n",1)[1]
            block=block.split("\n      - name:",1)[0].split("        run: |\n",1)[1]
            code="\n".join(line[10:] for line in block.splitlines())
            subprocess.run(["bash","-c",code],env=env,check=True,capture_output=True,text=True)
            return out.read_text().strip()
    def test_push_is_always_incremental(self):
        for value in ("","true","false","1"):
            self.assertEqual(self.exercise("push",value),"mode=incremental")
    def test_manual_recovery_requires_true(self):
        self.assertEqual(self.exercise("workflow_dispatch","true"),"mode=recovery")
        for value in ("","false","1","true; exit 0"):
            self.assertEqual(self.exercise("workflow_dispatch",value),"mode=incremental")
    def test_no_silent_fallback(self):
        text=WORKFLOW.read_text()
        self.assertIn("if: steps.route.outputs.mode == 'recovery'",text)
        self.assertIn("if: steps.route.outputs.mode == 'incremental'",text)
        self.assertNotIn("steps.tree_reuse.outputs.mode",text)
        self.assertNotIn("Materialize trusted public tree",text)

if __name__=="__main__":
    unittest.main()
