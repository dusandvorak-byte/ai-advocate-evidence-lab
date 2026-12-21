"""Require the new QPDF runtime to load distro-owned shared dependencies."""
import hashlib
import json
from pathlib import Path
import re
import subprocess


ROOT = Path("/opt/cannainsider-qpdf")
BIN = ROOT / "bin/qpdf"
LIB = ROOT / "lib/libqpdf.so.30.4.4"
DEPENDENCIES = {"libcrypto.so.3": "libssl3", "libjpeg.so.62": "libjpeg62-turbo",
                "libz.so.1": "zlib1g"}


def cmd(*args):
    return subprocess.check_output(args, timeout=10, text=True)


def sha(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def main():
    require(cmd(str(BIN), "--version").splitlines()[0] == "qpdf version 12.4.4",
            "Wrong QPDF version")
    listing = cmd("ldd", str(BIN))
    require("not found" not in listing, "QPDF dependency did not resolve")
    links = dict(re.findall(r"^\s*(\S+)\s+=>\s+(/\S+)\s+\(", listing, flags=re.M))
    require(not any("gnutls" in name.lower() for name in links),
            "QPDF is still linked against GnuTLS")
    require("libqpdf.so.30" in links and Path(links["libqpdf.so.30"]).resolve() == LIB,
            "Loader is resolving a different QPDF library")
    runtime_libs = {}
    for soname, pkg in DEPENDENCIES.items():
        require(soname in links, f"Missing required shared dependency: {soname}")
        actual = Path(links[soname]).resolve()
        files = cmd("dpkg-query", "-L", pkg).splitlines()
        require(any(Path(f).resolve() == actual for f in files if f.startswith("/")),
                f"Loaded library does not belong to the distribution package: {soname}")
        runtime_libs[soname] = {"package": pkg, "path": str(actual), "sha256": sha(actual),
                                "package_version": cmd("dpkg-query", "-W", "-f=${Version}", pkg)}
    require(runtime_libs["libz.so.1"]["package_version"] == "1:1.2.13.dfsg-1+deb12u1",
            "The tested loader is not using the pinned Debian zlib security update")
    require({p.name for p in (ROOT / "lib").iterdir()} == {"libqpdf.so.30", LIB.name},
            "Unexpected bundled libraries in the QPDF subtree")
    print(json.dumps({"qpdf": "12.4.4", "binary_sha256": sha(BIN), "libqpdf_sha256": sha(LIB),
                      "gnutls_linked": False, "distribution_dependencies": runtime_libs},
                     sort_keys=True))


if __name__ == "__main__":
    main()
