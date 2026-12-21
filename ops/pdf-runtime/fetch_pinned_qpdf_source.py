"""Fetch the publisher's source release only, and verify its release checksum."""
import hashlib
from pathlib import Path
import sys
from urllib.request import urlopen


URL = "https://github.com/qpdf/qpdf/releases/download/v12.4.4/qpdf-12.4.4.tar.gz"
SOURCE_SHA256 = "a01a144904e591f075ffb9e9e559efb52996279badd88ac46d662d3bbc5e36ef"
LIMIT = 25 * 1024 * 1024


def main():
    with urlopen(URL, timeout=30) as response:
        payload = response.read(LIMIT + 1)
    if len(payload) > LIMIT or hashlib.sha256(payload).hexdigest() != SOURCE_SHA256:
        raise SystemExit("QPDF source does not match the pinned official release")
    Path(sys.argv[1]).write_bytes(payload)


if __name__ == "__main__":
    main()
