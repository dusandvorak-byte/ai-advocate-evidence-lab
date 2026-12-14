"""Conservative fingerprint of the PDF audit/hardening implementation and tools.

Unknown dependencies disable reuse. Changing the runner image, installed package
set, script bytes, executable bytes, or policy contract invalidates entries.
"""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def sha_file(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def command(args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, timeout=30).decode("utf-8", errors="strict").strip()


PINNED_RUNTIME = re.compile(
    r"ghcr\.io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:[0-9a-f]{64}"
)
KERNEL_RELEASE = re.compile(r"(\d+)\.(\d+)\.\d+(?:-\d+)?(?:-([A-Za-z][A-Za-z0-9._-]*))?")


def platform_identity(image_os, image_version):
    """Stable transform identity only inside the exact immutable runtime.

    Linux containers share the host kernel: platform.platform() embeds its
    fluctuating patch/build release even with identical pinned user space.
    Keep kernel major/minor ABI family and flavor, system, CPU architecture
    and byte order; unknown kernels keep the full conservative fingerprint.
    All binary/package/script/font/policy identities remain independently
    bound. This never grants audit reuse or waives fresh final validation.
    """
    if image_os != "immutable-pdf-runtime":
        return platform.platform()
    if not PINNED_RUNTIME.fullmatch(image_version or "") or sys.platform != "linux" or platform.system() != "Linux":
        raise ValueError("invalid immutable PDF runtime identity")
    kernel = KERNEL_RELEASE.fullmatch(platform.release())
    if not kernel or not platform.machine():
        return platform.platform()
    return {
        "scope": "immutable-transform-platform-v2",
        "system": platform.system(),
        "machine": platform.machine(),
        "byteorder": sys.byteorder,
        "kernel_abi": ".".join(kernel.group(1, 2)),
        "kernel_flavor": kernel.group(3) or "",
    }


def engine_payload(root=ROOT, *, script_paths=None):
    root = Path(root)
    # Existing transform and shadow callers retain the conservative full scope.
    # Only the reviewed final-audit dependency resolver supplies explicit paths.
    paths = (sorted((root / "scripts").rglob("*.py")) if script_paths is None
             else [root / p for p in script_paths])
    scripts = {p.relative_to(root).as_posix(): sha_file(p) for p in paths}
    if not scripts or not (root / "project-memory/private-redaction-policy-contract.json").is_file():
        raise ValueError("missing dependency closure")
    tools = {}
    for name, args in (("qpdf", ["--version"]), ("pdftotext", ["-v"]), ("mutool", ["-v"])):
        executable = shutil.which(name)
        if not executable:
            raise ValueError("missing required executable: " + name)
        tools[name] = {"sha256": sha_file(executable), "version": command([executable, *args])}
    # Pin OS packages and Python distributions in addition to binary versions.
    distro = command(["dpkg-query", "-W", "-f=${Package}\t${Version}\n"])
    distributions = []
    for dist in importlib.metadata.distributions():
        record = dist.read_text("RECORD")
        if record is None:
            raise ValueError("Python distribution without RECORD")
        distributions.append([dist.metadata["Name"], dist.version, hashlib.sha256(record.encode()).hexdigest()])
    if not distributions:
        raise ValueError("missing Python distribution fingerprint")
    font_paths = [Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"), Path("/usr/share/fonts/dejavu/DejaVuSans.ttf")]
    fonts = {str(p): sha_file(p) for p in font_paths if p.is_file()}
    if not fonts:
        raise ValueError("missing PDF fallback font")
    image = os.environ.get("ImageVersion")
    if not image or not os.environ.get("ImageOS"):
        raise ValueError("unknown runner image")
    payload = {
        "schema": 1, "python": sys.version, "python_binary": sha_file(sys.executable),
        "platform": platform_identity(os.environ["ImageOS"], image), "libc": platform.libc_ver(),
        "image": [os.environ["ImageOS"], image],
        "os_packages_sha256": hashlib.sha256(distro.encode()).hexdigest(),
        "python_distributions": sorted(distributions),
        "scripts": scripts, "tools": tools, "fonts": fonts,
        "policy_contract_sha256": sha_file(root / "project-memory/private-redaction-policy-contract.json"),
        "scoped_v2_policy_contract_sha256": sha_file(root / "project-memory/private-redaction-policy-v2-contract.json"),
    }
    return payload


def canonical_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def engine_fingerprint(root=ROOT):
    return canonical_hash(engine_payload(root))


if __name__ == "__main__":
    payload = engine_payload()
    # Hash-only diagnostics identify future drift without disclosing environment data.
    print(json.dumps({"event": "pdf-engine-component-digests",
                      "components": {k: canonical_hash(v) for k, v in payload.items()}},
                     sort_keys=True), file=sys.stderr)
    print(canonical_hash(payload))
