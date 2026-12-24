"""CI acceptance for a synthetic PDF only. Never consumes an approval or writes production."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import run_isolated_pdf_preflight as runtime

FIXTURE = "JVBERi0xLjcKJcK1wrYKCjEgMCBvYmoKPDwvVHlwZS9DYXRhbG9nL1BhZ2VzIDIgMCBSPj4KZW5kb2JqCgoyIDAgb2JqCjw8L1R5cGUvUGFnZXMvQ291bnQgMS9LaWRzWzQgMCBSXT4+CmVuZG9iagoKMyAwIG9iago8PC9Gb250PDwvaGVsdiA1IDAgUj4+Pj4KZW5kb2JqCgo0IDAgb2JqCjw8L1R5cGUvUGFnZS9NZWRpYUJveFswIDAgNTk1IDg0Ml0vUm90YXRlIDAvUmVzb3VyY2VzIDMgMCBSL1BhcmVudCAyIDAgUi9Db250ZW50c1s2IDAgUl0+PgplbmRvYmoKCjUgMCBvYmoKPDwvVHlwZS9Gb250L1N1YnR5cGUvVHlwZTEvQmFzZUZvbnQvSGVsdmV0aWNhL0VuY29kaW5nL1dpbkFuc2lFbmNvZGluZz4+CmVuZG9iagoKNiAwIG9iago8PC9MZW5ndGggOTAvRmlsdGVyL0ZsYXRlRGVjb2RlPj4Kc3RyZWFtCnja4yrkcgrhMlQwAEJDBXMjBXNzA4WQXC79jNScMgVDQ4WQNIVoG1Njc0uzVHMTMwszUyBpaWZsZACkTc2NzU2MDMyMzdLAsqYg0i42xIvLNYQrkAsApaIUkQplbmRzdHJlYW0KZW5kb2JqCgp4cmVmCjAgNwowMDAwMDAwMDAwIDY1NTM1IGYgCjAwMDAwMDAwMTYgMDAwMDAgbiAKMDAwMDAwMDA2MiAwMDAwMCBuIAowMDAwMDAwMTE0IDAwMDAwIG4gCjAwMDAwMDAxNTUgMDAwMDAgbiAKMDAwMDAwMDI2MiAwMDAwMCBuIAowMDAwMDAwMzUxIDAwMDAwIG4gCgp0cmFpbGVyCjw8L1NpemUgNy9Sb290IDEgMCBSL0lEWzwwQkMyOTk2RkMyOTIzRDVCMUVDMkJGQzNCN0MyQUQ0RD48NjA5QTZENTZGRjYyMUVDRUI3QjY5RjM1QjBGMjIwOEY+XT4+CnN0YXJ0eHJlZgo1MDkKJSVFT0YK"
CGROUP = (
    "test \"$(cat /sys/fs/cgroup/memory.max)\" = 805306368 && "
    "test \"$(cat /sys/fs/cgroup/memory.swap.max)\" = 0 && "
    "test \"$(cat /sys/fs/cgroup/cpu.max)\" = '100000 100000' && "
    "test \"$(cat /sys/fs/cgroup/pids.max)\" = 32 && "
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def no_remaining_container():
    result = subprocess.check_output(
        ["docker", "container", "ls", "--all", "--quiet", "--filter",
         "name=cannainsider-preflight-"], timeout=12)
    if result.strip():
        raise RuntimeError("an Inspector container remains")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image-id", required=True)
    parser.add_argument("--archive-sha256", required=True)
    parser.add_argument("--development-without-poppler", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runtime.require(bool(runtime.HEX.fullmatch(args.archive_sha256)), "invalid archive SHA-256")
    runtime.require(bool(runtime.re.fullmatch(r"sha256:[a-f0-9]{64}", args.image_id)), "invalid image id")
    inventory = ("test ! -e /usr/bin/pdfinfo && test ! -e /usr/bin/pdfdetach && "
                 "test ! -e /usr/bin/pdftotext && test ! -e /usr/bin/mutool && "
                 "test ! -e /usr/lib/x86_64-linux-gnu/libpoppler.so.126 && "
                 if args.development_without_poppler else "dpkg-query -W poppler-utils mupdf-tools && ")
    deps = subprocess.check_output([
        "docker", "run", "--rm", "--pull=never", "--network", "none", "--read-only",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "65534:65534",
        "--memory", str(runtime.MEMORY), "--memory-swap", str(runtime.MEMORY), "--cpus", "1",
        "--pids-limit", str(runtime.PIDS), "--entrypoint", "/bin/sh", args.image_id, "-ec",
        inventory +
        "test ! -e /usr/bin/qpdf && qpdf --version | grep -Fx 'qpdf version 12.4.4' && "
        "python -I -c 'import fitz,pypdf; print(fitz.VersionBind,fitz.VersionFitz,pypdf.__version__)'"
    ], text=True, timeout=40)
    module = Path(__file__).with_name("private_pdf_preflight.py")
    policy = module.with_name("private-pdf-policy.json")
    with tempfile.TemporaryDirectory(prefix="rehearse-520-") as work:
        root = Path(work)
        pdf = root / "synthetic.pdf"
        pdf.write_bytes(base64.b64decode(FIXTURE, validate=True))
        before = sha(pdf)
        intake = root / "intake.json"
        identity = {"sha256": before, "size_bytes": pdf.stat().st_size, "revision_id": "synthetic-CI"}
        proof = {"schema": "cannainsider-private-cloud-intake-v1", "status": "intake_bytes_verified",
                 "materialized_bytes_verified": True, "connector_snapshot_match": True,
                 "candidate": identity, "document_id": "synthetic-CI"}
        original = runtime.INNER
        checks = {}
        for case, pages, body, budget in (
            ("accepted", 1, CGROUP + original, 40),
            ("wrong_page_count", 2, CGROUP + original, 40),
            ("deadline_cleanup", 1, CGROUP + "sleep 15; " + original, 1),
        ):
            intake.write_text(json.dumps({**proof, "declared_page_count": pages}), encoding="utf-8")
            runtime.INNER = body
            try:
                raw = runtime.run_isolated(args.image_id, module, pdf, intake, policy,
                                           sha(module), before, sha(policy), budget,
                                           development_local_image=True,
                                           development_without_poppler=args.development_without_poppler)
            except RuntimeError as err:
                expected = {"wrong_page_count": "Docker command failed: container",
                            "deadline_cleanup": "Inspector container deadline exceeded"}.get(case)
                if expected != str(err):
                    raise
            else:
                if case != "accepted":
                    raise RuntimeError("negative CI case returned a receipt")
                result = json.loads(raw)
                runtime.require(result["pages"] == 1 and result["publication_authorized"] is False
                                and result["qpdf_backend"] == "qpdf_cli", "unexpected receipt")
                checks["receipt_sha256"] = hashlib.sha256(raw).hexdigest()
            finally:
                runtime.INNER = original
                no_remaining_container()
                runtime.require(sha(pdf) == before, "synthetic PDF changed")
            checks[case] = "pass"
        proof = {"schema": "cannainsider-inspector-synthetic-ci-v1", "commit": os.getenv("GITHUB_SHA"),
                 "run_id": os.getenv("GITHUB_RUN_ID"), "image_id": args.image_id,
                 ("base_image_archive_sha256" if args.development_without_poppler else "image_archive_sha256"): args.archive_sha256,
                 "synthetic_pdf_sha256": before,
                 "module_sha256": sha(module), "policy_sha256": sha(policy), "checks": checks,
                 "inside_cgroup": {"memory_max": 805306368, "swap_max": 0,
                                   "cpu_max": "100000 100000", "pids_max": 32},
                 "native_and_python_versions": deps.splitlines(),
                 "development_without_poppler": args.development_without_poppler,
                 "production_ready": False, "publication_authorized": False}
        args.output.write_text(json.dumps(proof, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(json.dumps(proof, sort_keys=True))


if __name__ == "__main__":
    main()
