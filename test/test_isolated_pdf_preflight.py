import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[1] / "ops/release-pipeline/run_isolated_pdf_preflight.py"
spec = importlib.util.spec_from_file_location("isolated", SRC)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

IMAGE = "ghcr.io/example/pdf-runtime@sha256:" + "a" * 64
ID = "sha256:" + "b" * 64


class IsolationContract(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        home = Path(work.name)
        self.files = [home / n for n in ("module", "pdf", "intake", "policy")]
        for f in self.files:
            f.write_bytes(f.name.encode())
        self.pins = [m.digest(self.files[n].read_bytes()) for n in (0, 1, 3)]
        self.calls = []
        self.failure = None
        self.leftover = False
        self.no_cpu = False
        self.alias = False
        self.mutate = False
        self.receipt = {"schema": "cannainsider-cloud-simple-pdf-preflight-v1",
                        "status": "development_preflight_completed", "candidate_sha256": self.pins[1],
                        "candidate_size_bytes": 3, "policy_sha256": self.pins[2],
                        "published": False, "publication_authorized": False,
                        "development_candidate": True, "contextual_review_required": True,
                        "policy_authenticated": False}

    def daemon(self, args, timeout=12):
        self.calls.append(args)
        def ok(x): return 0, json.dumps(x).encode(), b""
        if args[0] == "info":
            return 0, (b"linux 2 true true false true" if self.no_cpu else b"linux 2 true true true true"), b""
        if args[:2] == ["image", "inspect"]:
            return ok([{"Id": ID, "RepoDigests": [] if self.alias else [IMAGE], "Config": {}}])
        action = args[1]
        if action == "create":
            if self.failure == "create":
                raise RuntimeError("create timed out")
            self.stage = args[args.index("--mount") + 1].split(",")[1].removeprefix("source=")
            self.name = args[args.index("--name") + 1]
            self.assertIn("--pull=never", args)
            self.assertIn(m.INNER, args)
            self.assertEqual(args[args.index("--user") + 1], "65534:65534")
            self.assertNotIn("--env-file", args)
            return 0, b"created", b""
        if action == "inspect":
            if "--format" in args:
                return ok({"Status": "exited", "ExitCode": 0, "OOMKilled": self.failure == "oom"})
            return ok([{"Image": ID, "Config": {"User": "65534:65534"},
                        "HostConfig": {"NetworkMode": "none" if self.failure != "inspect" else "bridge",
                                       "ReadonlyRootfs": True, "Privileged": False, "Init": True,
                                       "Memory": m.MEMORY, "MemorySwap": m.MEMORY, "NanoCpus": m.CPUS,
                                       "PidsLimit": m.PIDS, "IpcMode": "private", "CapDrop": ["ALL"],
                                       "SecurityOpt": ["no-new-privileges"],
                                       "LogConfig": {"Type": "none"}, "RestartPolicy": {"Name": "no"},
                                       "Tmpfs": {"/tmp": "rw,noexec,nosuid,nodev,size=64m,mode=1777"}},
                        "Mounts": [{"Source": self.stage, "Destination": "/input", "RW": False,
                                    "Type": "bind"}]}])
        if action == "start":
            if self.failure == "timeout":
                raise RuntimeError("Docker command timed out")
            if self.mutate:
                self.files[1].write_bytes(b"changed")
            if self.failure == "start":
                return 2, b"", b"private details"
            return ok(self.receipt)
        if action == "rm":
            self.assertIn("--force", args)
            return 0, b"", b""
        if action == "ls":
            return 0, b"leftover" if self.leftover else b"", b""
        raise AssertionError(args)

    def invoke(self, image=IMAGE):
        with patch.object(m, "docker", side_effect=self.daemon):
            return m.run_isolated(image, *self.files, *self.pins, 5)

    def actions(self):
        return [a[1] for a in self.calls if a[0] == "container"]

    def test_receipt_unchanged_after_removal(self):
        self.assertEqual(json.loads(self.invoke()), self.receipt)
        self.assertEqual(self.actions(), ["create", "inspect", "start", "inspect", "rm", "ls"])

    def test_timeout_start_error_or_oom_always_remove(self):
        for failure in ("timeout", "start", "oom"):
            with self.subTest(failure=failure):
                self.calls.clear()
                self.failure = failure
                with self.assertRaises(RuntimeError):
                    self.invoke()
                self.assertEqual(self.actions()[-2:], ["rm", "ls"])

    def test_create_interruption_always_checks_cleanup(self):
        self.failure = "create"
        with self.assertRaisesRegex(RuntimeError, "create timed out"):
            self.invoke()
        self.assertEqual(self.actions(), ["create", "rm", "ls"])

    def test_mismatch_refused_without_start(self):
        self.failure = "inspect"
        with self.assertRaisesRegex(RuntimeError, "controls differ"):
            self.invoke()
        self.assertEqual(self.actions(), ["create", "inspect", "rm", "ls"])

    def test_cleanup_failure_blocks_usable_receipt(self):
        self.leftover = True
        with self.assertRaisesRegex(RuntimeError, "cleanup not confirmed"):
            self.invoke()

    def test_missing_aggregate_control_blocks_before_create(self):
        self.no_cpu = True
        with self.assertRaisesRegex(RuntimeError, "CPU and PID"):
            self.invoke()
        self.assertEqual(self.actions(), [])

    def test_mutable_or_wrong_image_refused_before_create(self):
        with self.assertRaisesRegex(RuntimeError, "repository@sha256"):
            self.invoke("ghcr.io/example/pdf-runtime:latest")
        self.alias = True
        with self.assertRaisesRegex(RuntimeError, "not verified locally"):
            self.invoke()
        self.assertEqual(self.actions(), [])

    def test_wrong_input_before_and_after(self):
        self.pins[1] = "c" * 64
        with self.assertRaisesRegex(RuntimeError, "input pin mismatch"):
            self.invoke()
        self.assertEqual(self.actions(), [])
        self.pins[1] = m.digest(self.files[1].read_bytes())
        self.mutate = True
        with self.assertRaisesRegex(RuntimeError, "input changed"):
            self.invoke()
        self.assertEqual(self.actions()[-2:], ["rm", "ls"])

    def test_receipt_cannot_authorize(self):
        self.receipt["publication_authorized"] = True
        with self.assertRaisesRegex(RuntimeError, "unexpected inspector receipt"):
            self.invoke()
        self.assertEqual(self.actions()[-2:], ["rm", "ls"])


if __name__ == "__main__":
    unittest.main()
