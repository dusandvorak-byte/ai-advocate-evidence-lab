"""Fetch only allowlisted QPDF source and Debian update assets by exact hash."""
import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen


DEBIAN_SECURITY = "https://security.debian.org/debian-security/pool/updates/main/z/zlib/"
GLIBC_SECURITY = "https://security.debian.org/debian-security/pool/updates/main/g/glibc/"
ASSETS = {
    # DLA-4975-1: exact amd64 checksums from the authenticated Bookworm
    # Security Packages index (InRelease SHA256:
    # abcd3556ae4749b222a1d0c87410693dcf7151543911007858f536db2bbe18c3).
    "libc6-runtime": (
        GLIBC_SECURITY + "libc6_2.36-9+deb12u15_amd64.deb",
        "292f3899f35d62b04d97a519d099ed474bcf8208b4c2a367a80ed577810c2064",
    ),
    "libc-bin-runtime": (
        GLIBC_SECURITY + "libc-bin_2.36-9+deb12u15_amd64.deb",
        "3459e7cff90df2252857d38839cd19260b770e92dacca5696a8be4833a726a5f",
    ),
    "libc6-dev": (
        GLIBC_SECURITY + "libc6-dev_2.36-9+deb12u15_amd64.deb",
        "0101ea7f485cbdb2e3ef5053052489746be5982212258113a0fbf5aff3732c61",
    ),
    "libc-dev-bin": (
        GLIBC_SECURITY + "libc-dev-bin_2.36-9+deb12u15_amd64.deb",
        "53ffb0ceb1c5fd3c3337c7226a416ae8e7ac27482e822df5e17a7f00834fe405",
    ),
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
