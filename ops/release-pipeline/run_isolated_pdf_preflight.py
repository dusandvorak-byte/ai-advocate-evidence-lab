#!/usr/bin/env python3
"""Run the private structural inspector in Docker; no output authorizes publication."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import uuid

HEX = re.compile(r"[a-f0-9]{64}")
IMAGE = re.compile(r"(?:[a-z0-9][a-z0-9._:/-]*/)[a-z0-9][a-z0-9._/-]*@sha256:[a-f0-9]{64}")
PUBLISHER_IMAGE = re.compile(
    r"ghcr\.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:[a-f0-9]{64}"
)
PUBLISHER_BACKEND = "qpdf-pypdf-pymupdf-poppler-free-v1"
MEMORY = 768 * 1024**2
CPUS = 1_000_000_000
PIDS = 32
OUTPUT = 1024**2
SIBLING = Path(__file__).with_name("private_pdf_preflight.py")
INNER = (
    'timeout --signal=TERM --kill-after=3s "$2" python -I /input/inspector.py --pdf /input/document.pdf '
    "--intake /input/intake.json --policy /input/policy.json "
    '--policy-sha256 "$1" --output /tmp/receipt.json >/dev/null '
    "&& cat /tmp/receipt.json"
)


def require(seen, message):
    if not seen:
        raise RuntimeError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_regular(path, maximum):
    with open(path, "rb") as source:
        st = os.fstat(source.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_size <= maximum, "input size or type rejected")
        data = source.read(maximum + 1)
    require(len(data) <= maximum, "input size rejected")
    return data


@dataclass(frozen=True)
class PublisherRuntimeBinding:
    image: str
    module_sha256: str
    policy_sha256: str
    binding_sha256: str

    def validate(self, image, module_sha, policy_sha, intake_sha):
        require(bool(PUBLISHER_IMAGE.fullmatch(self.image)) and
                all(isinstance(v, str) and HEX.fullmatch(v) for v in
                    (self.binding_sha256, self.module_sha256, self.policy_sha256, intake_sha)),
                "invalid exact Publisher runtime or intake pin")
        require((image, module_sha, policy_sha) ==
                (self.image, self.module_sha256, self.policy_sha256), "runtime binding mismatch")


def read_publisher_binding(path, trusted_binding_sha):
    """The authenticated Publisher supplies this pin, never a document or its caller."""
    require(isinstance(trusted_binding_sha, str) and HEX.fullmatch(trusted_binding_sha),
            "missing trusted Publisher binding pin")
    raw = read_regular(path, 16384)
    require(digest(raw) == trusted_binding_sha, "Publisher binding byte hash differs")
    value = json.loads(raw)
    require(isinstance(value, dict) and set(value) ==
            {"schema", "backend", "image", "module_sha256", "policy_sha256"}
            and value["schema"] == "cannainsider-publisher-runtime-binding-v1"
            and value["backend"] == PUBLISHER_BACKEND
            and all(isinstance(value[k], str) for k in ("image", "module_sha256", "policy_sha256"))
            and PUBLISHER_IMAGE.fullmatch(value["image"])
            and all(HEX.fullmatch(value[k]) for k in ("module_sha256", "policy_sha256")),
            "invalid Publisher runtime binding")
    return PublisherRuntimeBinding(value["image"], value["module_sha256"],
                                   value["policy_sha256"], trusted_binding_sha)


def docker(args, timeout=12, output_limit=OUTPUT):
    """Bound even daemon/client output; killing this client is not container cleanup."""
    deadline = time.monotonic() + timeout
    buffers = [bytearray(), bytearray()]
    with subprocess.Popen(["docker", *args], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ, 0)
                selector.register(child.stderr, selectors.EVENT_READ, 1)
                while selector.get_map():
                    remaining = deadline - time.monotonic()
                    require(remaining > 0, "Docker command timed out")
                    for key, _ in selector.select(remaining):
                        chunk = os.read(key.fd, 65536)
                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue
                        buf = buffers[key.data]
                        require(len(buf) + len(chunk) <= output_limit, "Docker output limit exceeded")
                        buf.extend(chunk)
            remaining = deadline - time.monotonic()
            require(remaining > 0, "Docker command timed out")
            return child.wait(timeout=remaining), bytes(buffers[0]), bytes(buffers[1])
        finally:
            if child.poll() is None:
                child.kill()


def checked(args, timeout=12):
    rc, out, _ = docker(args, timeout)
    require(rc == 0, "Docker command failed: " + args[0])
    return out


def remove_container(name):
    # A failed forced removal is acceptable only if Docker can confirm absence.
    docker(["container", "rm", "--force", name])
    remaining = checked(["container", "ls", "--all", "--quiet", "--filter", "name=^/" + name + "$"])
    require(not remaining.strip(), "container cleanup not confirmed")


def attest(details, stage, local_image_id):
    host, config = details["HostConfig"], details["Config"]
    require(details.get("Image") == local_image_id and config.get("User") == "65534:65534",
            "image or user differs")
    expected = {"NetworkMode": "none", "ReadonlyRootfs": True, "Privileged": False,
                "Init": True, "Memory": MEMORY, "MemorySwap": MEMORY, "NanoCpus": CPUS,
                "PidsLimit": PIDS, "IpcMode": "private"}
    require(all(host.get(k) == v for k, v in expected.items()), "container controls differ")
    require("ALL" in (host.get("CapDrop") or []) and not host.get("CapAdd")
            and any(s in (host.get("SecurityOpt") or []) for s in
                    ("no-new-privileges", "no-new-privileges:true")),
            "container privileges differ")
    require(not host.get("Devices") and host.get("LogConfig", {}).get("Type") == "none"
            and host.get("RestartPolicy", {}).get("Name") == "no", "device, logs or restart policy differs")
    mounts = details.get("Mounts", [])
    require(all(m.get("Type") in {"bind", "tmpfs"} and m.get("Destination") in {"/input", "/tmp"}
                for m in mounts), "unexpected mount")
    bind = [m for m in mounts if m.get("Destination") == "/input"]
    require(len(bind) == 1 and bind[0].get("Type") == "bind"
            and bind[0].get("Source") == str(stage) and bind[0].get("RW") is False
            and set(host.get("Tmpfs") or {}) == {"/tmp"}
            and set(host["Tmpfs"]["/tmp"].split(",")) ==
            {"rw", "noexec", "nosuid", "nodev", "size=64m", "mode=1777"}, "input mount or tmpfs differs")


def run_isolated(image, module, pdf, intake, policy, module_sha, pdf_sha, policy_sha, timeout,
                 *, development_local_image=False, development_without_poppler=False,
                 publisher_binding=None, expected_intake_sha256=None):
    if development_local_image:
        require(bool(re.fullmatch(r"sha256:[a-f0-9]{64}", image)), "CI requires an exact local image ID")
    else:
        require(bool(IMAGE.fullmatch(image)), "a locally available repository@sha256 image is required")
    require(not development_without_poppler or development_local_image,
            "development Poppler-free mode requires a synthetic CI image")
    require((publisher_binding is None) == (expected_intake_sha256 is None),
            "Publisher binding and authenticated intake pin must be supplied together")
    if publisher_binding is not None:
        require(not development_local_image and not development_without_poppler
                and isinstance(publisher_binding, PublisherRuntimeBinding),
                "Publisher-bound mode cannot use development inputs")
        publisher_binding.validate(image, module_sha, policy_sha, expected_intake_sha256)
    body = INNER
    if publisher_binding is not None:
        body = body.replace(" --output /tmp/receipt.json",
                            " --publisher-poppler-free --output /tmp/receipt.json")
    if development_without_poppler:
        body = body.replace(" --output /tmp/receipt.json",
                            " --development-without-poppler --output /tmp/receipt.json")
    require(all(HEX.fullmatch(v) for v in (module_sha, pdf_sha, policy_sha)), "invalid pinned SHA-256")
    require(1 <= timeout <= 120, "deadline out of range")
    info = checked(["info", "--format", "{{.OSType}} {{.CgroupVersion}} {{.MemoryLimit}} {{.SwapLimit}} {{.CPUCfsQuota}} {{.PidsLimit}}"])
    require(info.strip() == b"linux 2 true true true true",
            "Linux cgroup v2 with memory, swap, CPU and PID controls is required")
    img = json.loads(checked(["image", "inspect", image]))[0]
    id_bound = image == img["Id"] if development_local_image else image in img.get("RepoDigests", [])
    require(id_bound and re.fullmatch(r"sha256:[a-f0-9]{64}", img["Id"]),
            "pinned image is not verified locally")
    require(not img.get("Config", {}).get("Volumes"), "image declares volumes")
    payloads = {"inspector.py": read_regular(module, 1024**2),
                "document.pdf": read_regular(pdf, 64 * 1024**2),
                "intake.json": read_regular(intake, 1024**2),
                "policy.json": read_regular(policy, 1024**2)}
    for name, expected in (("inspector.py", module_sha), ("document.pdf", pdf_sha),
                           ("policy.json", policy_sha)):
        require(digest(payloads[name]) == expected, "input pin mismatch: " + name)
    if publisher_binding is not None:
        require(digest(payloads["intake.json"]) == expected_intake_sha256,
                "authenticated intake receipt pin differs")
        bound_intake = json.loads(payloads["intake.json"])
        require(isinstance(bound_intake, dict) and
                bound_intake.get("schema") == "cannainsider-private-cloud-intake-v1" and
                bound_intake.get("status") == "intake_bytes_verified" and
                bound_intake.get("materialized_bytes_verified") is True and
                bound_intake.get("connector_snapshot_match") is True and
                isinstance(bound_intake.get("document_id"), str) and bool(bound_intake["document_id"]),
                "missing verified private intake")
        bound_candidate = bound_intake["candidate"]
        require(bound_candidate["sha256"] == pdf_sha
                and bound_candidate["size_bytes"] == len(payloads["document.pdf"])
                and isinstance(bound_candidate.get("revision_id"), str)
                and bool(bound_candidate["revision_id"]), "private intake identity differs")
    name = "cannainsider-preflight-" + uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix="cannainsider-preflight-", dir="/tmp") as work:
        stage = Path(work) / "input"
        stage.mkdir(mode=0o755)
        for fname, data in payloads.items():
            dest = stage / fname
            dest.write_bytes(data)
            dest.chmod(0o444)
        try:
            checked(["container", "create", "--name", name, "--pull=never", "--restart=no",
                     "--init", "--user", "65534:65534", "--network", "none", "--ipc", "private",
                     "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
                     "--memory", str(MEMORY), "--memory-swap", str(MEMORY), "--cpus", "1",
                     "--pids-limit", str(PIDS), "--log-driver", "none",
                     "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777",
                     "--mount", f"type=bind,source={stage},target=/input,readonly",
                     "--entrypoint", "/bin/sh", image, "-ec", body, "inspector", policy_sha, f"{timeout}s"])
            details = json.loads(checked(["container", "inspect", name]))[0]
            attest(details, stage, img["Id"])
            try:
                raw = checked(["container", "start", "--attach", name], timeout=timeout + 5)
            except RuntimeError as err:
                if str(err) == "Docker command timed out":
                    raise RuntimeError("Inspector container deadline exceeded") from err
                raise
            state = json.loads(checked(["container", "inspect", "--format", "{{json .State}}", name]))
            require(state.get("Status") == "exited" and state.get("ExitCode") == 0
                    and state.get("OOMKilled") is False, "inspector did not exit cleanly")
        finally:
            remove_container(name)
        receipt = json.loads(raw)
        required = {"schema": "cannainsider-cloud-simple-pdf-preflight-v1",
                    "status": "development_preflight_completed", "candidate_sha256": pdf_sha,
                    "candidate_size_bytes": len(payloads["document.pdf"]), "policy_sha256": policy_sha}
        require(isinstance(receipt, dict) and all(receipt.get(k) == v for k, v in required.items())
                and receipt.get("publication_authorized") is False and receipt.get("published") is False
                and receipt.get("contextual_review_required") is True
                and receipt.get("policy_authenticated") is False
                and receipt.get("development_candidate") is True, "unexpected inspector receipt")
        if development_without_poppler:
            require("qpdf_pypdf_text_and_structure_development" in receipt.get("checks", []),
                    "receipt lacks replacement cross-check")
        require(digest(read_regular(pdf, 64 * 1024**2)) == pdf_sha, "input changed during inspection")
        if publisher_binding is not None:
            require("qpdf_pypdf_text_and_structure_bound" in receipt.get("checks", [])
                    and receipt.get("document_id") == bound_intake["document_id"]
                    and receipt.get("source_revision_id") == bound_candidate["revision_id"],
                    "bound backend or receipt source does not match")
            require(digest(read_regular(intake, 1024**2)) == expected_intake_sha256,
                    "intake receipt changed during inspection")
            # This attests host isolation and pins only. It does not upgrade the
            # inspector receipt into approval or a publication authorization.
            receipt["publisher_runtime_binding"] = {
                "schema": "cannainsider-publisher-bound-structural-evidence-v1",
                "binding_sha256": publisher_binding.binding_sha256,
                "image": image, "local_image_id": img["Id"], "module_sha256": module_sha,
                "intake_sha256": expected_intake_sha256, "backend": PUBLISHER_BACKEND,
                "production_ready": False, "publication_authorized": False,
            }
            return (json.dumps(receipt, sort_keys=True, indent=2) + "\n").encode()
        return raw


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pdf", "intake", "policy", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("image", "module-sha256", "pdf-sha256", "policy-sha256"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--publisher-binding", type=Path)
    parser.add_argument("--trusted-binding-sha256")
    parser.add_argument("--authenticated-intake-sha256")
    parser.add_argument("--timeout", type=int, default=60)
    values = parser.parse_args()
    require(bool(shutil.which("docker")), "Docker runtime is unavailable")
    require(not values.output.exists(), "output already exists")

    def cancelled(*_):
        # A handled signal exits through the mandatory container cleanup.
        raise RuntimeError("inspection cancelled")

    signal.signal(signal.SIGTERM, cancelled)
    signal.signal(signal.SIGINT, cancelled)
    pins = (values.publisher_binding, values.trusted_binding_sha256, values.authenticated_intake_sha256)
    require(all(p is None for p in pins) or all(p is not None for p in pins),
            "Publisher mode requires the binding file and both trusted pins")
    binding = read_publisher_binding(values.publisher_binding, values.trusted_binding_sha256) if pins[0] is not None else None
    raw = run_isolated(values.image, SIBLING, values.pdf, values.intake, values.policy,
                       values.module_sha256, values.pdf_sha256, values.policy_sha256, values.timeout,
                       publisher_binding=binding, expected_intake_sha256=values.authenticated_intake_sha256)
    fd = os.open(values.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as target:
        target.write(raw)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as err:
        # Private PDF contents and native diagnostics must not be copied to external logs.
        safe = str(err) if type(err) is RuntimeError else type(err).__name__
        raise SystemExit("isolated preflight blocked: " + safe)
