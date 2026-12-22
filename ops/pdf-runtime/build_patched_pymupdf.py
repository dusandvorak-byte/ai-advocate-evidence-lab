"""Rebuild the P0 PyMuPDF wheel from pinned upstream sources and fixes.

Call fetch with network access in a disposable build-only stage; call build in
a separate Docker RUN --network=none. Never use this as a publication gate.
"""
import argparse
from email.parser import BytesParser
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import sysconfig
import tarfile
import urllib.parse
import urllib.request
import venv
import zipfile

PINS_FILE = Path(__file__).with_name("pymupdf-source-pins.json")
HTTPS_HOSTS = {
    "github.com", "patch-diff.githubusercontent.com",
    "release-assets.githubusercontent.com", "files.pythonhosted.org",
}
LIMIT = 110 * 1024 * 1024


def allowed(url):
    p = urllib.parse.urlsplit(url)
    return p.scheme == "https" and p.hostname in HTTPS_HOSTS and not p.username and not p.password


class TrustedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError("Unexpected upstream redirect host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def validate(folder, row):
    p = folder / row["file"]
    if not p.is_file() or p.stat().st_size > LIMIT or digest(p) != row["sha256"]:
        raise ValueError(f"Unverified build input: {row['file']}")
    return p


def fetch(folder, rows):
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    opener = urllib.request.build_opener(TrustedRedirect)
    for row in rows:
        path = folder / row["file"]
        if path.exists():
            validate(folder, row)
            continue
        if not allowed(row["url"]):
            raise ValueError("Unexpected upstream input host")
        tmp = path.with_suffix(path.suffix + ".partial")
        size = 0
        request = urllib.request.Request(row["url"], headers={"User-Agent": "CannaInsider-pinned-runtime-build/1.0"})
        try:
            with opener.open(request, timeout=60) as response, tmp.open("xb") as out:
                while data := response.read(1024 * 1024):
                    size += len(data)
                    if size > LIMIT:
                        raise ValueError("Oversized build input")
                    out.write(data)
            if digest(tmp) != row["sha256"]:
                raise ValueError("Pinned upstream bytes differ")
            tmp.rename(path)
        finally:
            tmp.unlink(missing_ok=True)
        validate(folder, row)


def unpack(path, folder, expected):
    folder.mkdir(mode=0o700)
    with tarfile.open(path, "r:gz") as src:
        items = src.getmembers()
        if len(items) > 40000 or sum(x.size for x in items if x.isfile()) > 750 * 1024 * 1024:
            raise ValueError("Oversized source archive")
        if not items or {x.name.split("/", 1)[0] for x in items} != {expected}:
            raise ValueError("Unexpected source archive root")
        src.extractall(folder, members=items, filter="data")
    return folder / expected


def prepare(inputs, work, pins):
    work.mkdir(mode=0o700, parents=True, exist_ok=True)
    for row in pins["sources"] + pins["patches"] + pins["build_wheels"]:
        validate(inputs, row)
    mupdf, pymupdf = [
        unpack(inputs / x["file"], work / x["kind"], x["root"])
        for x in pins["sources"]
    ]
    for row in pins["patches"]:
        cwd = mupdf / "thirdparty" / row["component"]
        patch = inputs / row["file"]
        subprocess.run(["git", "apply", "--check", str(patch)], cwd=cwd, check=True)
        subprocess.run(["git", "apply", str(patch)], cwd=cwd, check=True)
    return mupdf, pymupdf


def build(inputs, work, out, pins):
    mu, py = prepare(inputs, work, pins)
    envdir = work / "venv"
    venv.EnvBuilder(with_pip=True).create(envdir)
    bin_dir = envdir / "bin"
    pybin = bin_dir / "python"
    # pipcl resolves python-config next to the venv interpreter. A venv does
    # not install it. Invoke the pinned base interpreter's tool at its real
    # path so that it computes the base include prefix, not the venv prefix.
    base_config = (Path(sys.base_exec_prefix) / "bin"
                   / f"python{sys.version_info.major}.{sys.version_info.minor}-config")
    header = Path(sysconfig.get_path("include")) / "Python.h"
    if not base_config.is_file() or not os.access(base_config, os.X_OK) or not header.is_file():
        raise RuntimeError("Pinned builder is missing matching CPython build tools")
    config = bin_dir / "python-config"
    config.write_text(f'#!/bin/sh\nexec {shlex.quote(str(base_config))} "$@"\n', encoding="utf-8")
    config.chmod(0o700)
    includes = subprocess.check_output([config, "--includes"], text=True).split()
    if "-I" + str(header.parent) not in includes:
        raise RuntimeError("CPython builder tool did not report the pinned headers")
    home = work / "home"
    home.mkdir(mode=0o700)
    env = {
        "HOME": str(home), "PATH": str(bin_dir) + ":/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "PIP_NO_INDEX": "1",
        "PIP_DISABLE_PIP_VERSION_CHECK": "1", "PYMUPDF_SETUP_MUPDF_BUILD": str(mu),
        "PYMUPDF_SETUP_MUPDF_BUILD_TYPE": "release", "PYMUPDF_SETUP_MUPDF_TESSERACT": "1",
        "PYMUPDF_SETUP_SWIG": str(bin_dir / "swig"),
    }
    out.mkdir(mode=0o700)
    subprocess.run([pybin, "-m", "pip", "install", "--no-index", "--no-deps",
                    *(inputs / x["file"] for x in pins["build_wheels"])], env=env, check=True)
    subprocess.run([pybin, "-m", "pip", "wheel", "--no-index", "--no-deps",
                    "--no-build-isolation", "--wheel-dir", out, py], env=env, check=True)
    # The pinned upstream release uses its core-only distribution when
    # the optional layout and LLM source trees are not supplied.
    wheels = list(out.glob("*.whl"))
    if len(wheels) != 1 or not wheels[0].name.startswith("pymupdf_lite-2.3-"):
        raise ValueError("Expected one locally rebuilt PyMuPDF Lite 2.3 wheel")
    with zipfile.ZipFile(wheels[0]) as wheel:
        metadata = BytesParser().parsebytes(wheel.read("pymupdf_lite-2.3.dist-info/METADATA"))
    if metadata["Name"].lower().replace("_", "-") != "pymupdf-lite" or metadata["Version"] != "2.3":
        raise ValueError("Unexpected rebuilt wheel distribution metadata")
    proof = dict(
        schema="cannainsider-patched-pymupdf-build-v1", source_pins_sha256=digest(PINS_FILE),
        wheel=wheels[0].name, wheel_sha256=digest(wheels[0]), distribution="pymupdf-lite",
        patched_advisories=[x["advisory"] for x in pins["patches"]],
        production_ready=False, publication_authorized=False,
    )
    (out / "build-proof.json").write_text(json.dumps(proof, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("fetch", "prepare", "build"))
    parser.add_argument("--inputs", required=True, type=lambda s: Path(s).resolve())
    parser.add_argument("--work", type=lambda s: Path(s).resolve())
    parser.add_argument("--out", type=lambda s: Path(s).resolve())
    args = parser.parse_args()
    pins = json.loads(PINS_FILE.read_text())
    rows = pins["sources"] + pins["patches"] + pins["build_wheels"]
    if len({r["file"] for r in rows}) != len(rows):
        raise ValueError("Duplicate pinned input names")
    if args.step == "fetch":
        fetch(args.inputs, rows)
    elif args.step == "prepare":
        prepare(args.inputs, args.work, pins)
    else:
        build(args.inputs, args.work, args.out, pins)


if __name__ == "__main__":
    main()
