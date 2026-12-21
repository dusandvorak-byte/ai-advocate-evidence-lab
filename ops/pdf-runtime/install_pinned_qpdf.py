"""Install only the SHA-pinned QPDF upstream Linux amd64 CLI test bundle."""
import hashlib
import io
import os
from pathlib import Path
import platform
import sys
import urllib.request
from zipfile import ZipFile

VERSION = "12.4.4"
ARCHIVE = f"qpdf-{VERSION}-bin-linux-x86_64.zip"
URL = f"https://github.com/qpdf/qpdf/releases/download/v{VERSION}/{ARCHIVE}"
SHA256 = "97a6a97d983827e9e89694b02936c41bd832af0646a7dd0058825cb4f6da4f04"
MEMBERS = {
    "bin/qpdf", "lib/libffi.so.8", "lib/libgnutls.so.30", "lib/libhogweed.so.6",
    "lib/libidn2.so.0", "lib/libjpeg.so.8", "lib/libnettle.so.8", "lib/libp11-kit.so.0",
    "lib/libqpdf.so.30.4.4", "lib/libtasn1.so.6", "lib/libunistring.so.2",
}
SONAME = "libqpdf.so.30"
LIBRARY = "libqpdf.so.30.4.4"


def install(data, prefix):
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError("QPDF archive SHA-256 mismatch")
    with ZipFile(io.BytesIO(data)) as archive:
        names = archive.namelist()
        if len(set(names)) != len(names) or not MEMBERS <= set(names):
            raise ValueError("unexpected QPDF archive member inventory")
        if archive.read("lib/" + SONAME) != LIBRARY.encode("ascii"):
            raise ValueError("unexpected QPDF library alias")
        prefix.mkdir()
        (prefix / "bin").mkdir()
        (prefix / "lib").mkdir()
        for name in sorted(MEMBERS):
            dest = prefix / name
            dest.write_bytes(archive.read(name))
            dest.chmod(0o755 if name.startswith("bin/") else 0o644)
        os.symlink(LIBRARY, prefix / "lib" / SONAME)


def main():
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise RuntimeError("the QPDF CI bundle is pinned for Linux x86_64 only")
    if len(sys.argv) != 2:
        raise RuntimeError("expected exactly one install prefix")
    with urllib.request.urlopen(URL, timeout=30) as resp:
        data = resp.read(8 * 1024**2 + 1)
    if len(data) > 8 * 1024**2:
        raise ValueError("QPDF release archive exceeded size limit")
    install(data, Path(sys.argv[1]))


if __name__ == "__main__":
    main()
