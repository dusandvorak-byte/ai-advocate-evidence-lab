"""Fetch only allowlisted QPDF source and Debian update assets by exact hash."""
import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen


DEBIAN_SECURITY = "https://security.debian.org/debian-security/pool/updates/main/z/zlib/"
ASSETS = {
    # GitHub-maintainer release asset (not an automatically generated tag tarball).
    "qpdf-source": (
        "https://github.com/qpdf/qpdf/releases/download/v12.4.4/qpdf-12.4.4.tar.gz",
        "a01a144904e591f075ffb9e9e559efb52996279badd88ac46d662d3bbc5e36ef",
    ),
    # Package checksums from Debian Bookworm Security's amd64 Packages index.
    "zlib-runtime": (
        DEBIAN_SECURITY + "zlib1g_1.2.13.dfsg-1+deb12u1_amd64.deb",
        "ad9f1ea0537a32c9eaecc619563a9db596a5dee33afce8393b1083f22d301e1d",
    ),
    "zlib-dev": (
        DEBIAN_SECURITY + "zlib1g-dev_1.2.13.dfsg-1+deb12u1_amd64.deb",
        "99de052172986373ee8489feb360fc94aaccf800758884546236a90e70e8c12c",
    ),
}
LIMIT = 25 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("asset", choices=ASSETS)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    url, expected = ASSETS[args.asset]
    with urlopen(url, timeout=30) as response:
        payload = response.read(LIMIT + 1)
    if len(payload) > LIMIT or hashlib.sha256(payload).hexdigest() != expected:
        raise SystemExit(f"{args.asset} does not match the pinned official checksum")
    args.destination.write_bytes(payload)


if __name__ == "__main__":
    main()
