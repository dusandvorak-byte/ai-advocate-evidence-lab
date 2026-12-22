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
    # Verified Debian Security InRelease and amd64 Packages index, exact assets.
    # InRelease SHA256: abcd3556ae4749b222a1d0c87410693dcf7151543911007858f536db2bbe18c3
    # Packages.xz SHA256: 65fe9c8470051f38be54ef7b52aabe0f4fc09b39322e3e4b86e42bad3122b301
    'security-bsdutils': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/bsdutils_2.38.1-5+deb12u4_amd64.deb', '2bb15378c26a9f49594838ce8cfa060716db686ad5c2f19948544885d4c1e4f0'),
    'security-libblkid1': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/libblkid1_2.38.1-5+deb12u4_amd64.deb', '20d0e4391f05a7223e446cc119ef32d5c94c8de0428ce670f46596bf21f7cc32'),
    'security-libexpat1': ('https://security.debian.org/debian-security/pool/updates/main/e/expat/libexpat1_2.5.0-1+deb12u6_amd64.deb', 'ab185e13e7c2d81f727424f3d9df1437ddf514ecff897783f02d736d98979ee6'),
    'security-libmount1': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/libmount1_2.38.1-5+deb12u4_amd64.deb', '95d66e64efcc91e3fb727d566e6e2c5d4eff03384bf9d18ccd64b21488e4d0cb'),
    'security-libpam-modules': ('https://security.debian.org/debian-security/pool/updates/main/p/pam/libpam-modules_1.5.2-6+deb12u3_amd64.deb', '70df6c0f65623896680c3b1199b980fdac9f2274bdfcb24685eca1100644db1d'),
    'security-libpam-modules-bin': ('https://security.debian.org/debian-security/pool/updates/main/p/pam/libpam-modules-bin_1.5.2-6+deb12u3_amd64.deb', '085074025fc11242d320d0aea861f614e075cf80a273024666b950ffe0411f51'),
    'security-libpam-runtime': ('https://security.debian.org/debian-security/pool/updates/main/p/pam/libpam-runtime_1.5.2-6+deb12u3_all.deb', '7781327aaebee1fc215eeb280385385122a424b964169ca48763f26390aba509'),
    'security-libpam0g': ('https://security.debian.org/debian-security/pool/updates/main/p/pam/libpam0g_1.5.2-6+deb12u3_amd64.deb', '2cc3411d70739d7f09ee8f1dd145903320294e36bf6bda3cb56dd25eb9a8505f'),
    'security-libsmartcols1': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/libsmartcols1_2.38.1-5+deb12u4_amd64.deb', 'ddfca769625cfe74ff5f5ee7382caba0c9818e5a207b8cf36f6a242b537a806e'),
    'security-libtiff6': ('https://security.debian.org/debian-security/pool/updates/main/t/tiff/libtiff6_4.5.0-6+deb12u5_amd64.deb', '8ffc61f326b597829ece47ca4b1474c0ea78642afc5871da6629f5f22a4a0c7a'),
    'security-libuuid1': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/libuuid1_2.38.1-5+deb12u4_amd64.deb', '315500f13c5e74bffd953a7aa4ee5a524dfc3e01f385556953f68eac2f5d13eb'),
    'security-libzstd1': ('https://security.debian.org/debian-security/pool/updates/main/libz/libzstd/libzstd1_1.5.4+dfsg2-5+deb12u1_amd64.deb', '67dc1ee693e5c22b1a2be2bb70d8244b040836ce3f5dd79e006f7806bc3d9f1c'),
    'security-login': ('https://security.debian.org/debian-security/pool/updates/main/s/shadow/login_4.13.1+dfsg1-0+deb12u1_amd64.deb', 'ac9301a38a247104e733d1237de1bf335f7a3c17d390dac7205552e6e5deca58'),
    'security-mount': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/mount_2.38.1-5+deb12u4_amd64.deb', 'ffb73d361b2761e273051eac749c924740f5c8023d2fefa18382ebc3be05f823'),
    'security-passwd': ('https://security.debian.org/debian-security/pool/updates/main/s/shadow/passwd_4.13.1+dfsg1-0+deb12u1_amd64.deb', 'f20781e7c046a253514c16d0d3ef2acf7961151952cf3d1e3b44f6d05a6f27f9'),
    'security-util-linux': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/util-linux_2.38.1-5+deb12u4_amd64.deb', '8ebae6da0fee123e5204defcf0726459b8b7780eebe51a2d9c0c7d7389674485'),
    'security-util-linux-extra': ('https://security.debian.org/debian-security/pool/updates/main/u/util-linux/util-linux-extra_2.38.1-5+deb12u4_amd64.deb', '21b3b3e3cab69fa0eb0a0d7ff77845b66e0fc3aa7a685c289ad003e8077b0178'),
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
