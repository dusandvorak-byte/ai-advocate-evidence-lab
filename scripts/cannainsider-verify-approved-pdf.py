#!/usr/bin/env python3
"""Read-only preflight: compare approved manifest digest, local PDF and live staging PDF.
Never modifies a manifest, uploads a file, or follows redirects.
"""
import argparse
import hashlib
import re
import time
import urllib.request
import urllib.error
from pathlib import Path
from urllib.parse import urlsplit

HOST = "cannainsider-3-staging.openroyalacademy.workers.dev"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("approved_sha256", help="Digest from independently approved manifest")
    p.add_argument("local_pdf", type=Path)
    p.add_argument("staging_url")
    a = p.parse_args()
    expected = a.approved_sha256.lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected):
        p.error("Invalid approved SHA-256")
    u = urlsplit(a.staging_url)
    if u.scheme != "https" or u.netloc != HOST or not u.path.startswith("/documents/") or u.query or u.fragment:
        p.error("Only exact HTTPS staging document URLs are permitted")
    local = a.local_pdf.read_bytes()
    actual = hashlib.sha256(local).hexdigest()
    print("local_sha256:", actual)
    if not local.startswith(b"%PDF-") or actual != expected:
        p.exit(2, "Local PDF does not match approved manifest; no upload permitted.\n")
    start = time.monotonic()
    try:
        with urllib.request.build_opener(NoRedirect()).open(a.staging_url, timeout=30) as response:
            if response.status != 200 or response.headers.get_content_type() != "application/pdf":
                p.exit(3, "Unexpected HTTP status or content type\n")
            live = response.read()
    except (OSError, urllib.error.URLError) as exc:
        p.exit(3, f"Live staging request failed: {exc}\n")
    digest = hashlib.sha256(live).hexdigest()
    print("live_sha256:", digest)
    print("verification_seconds:", round(time.monotonic()-start, 3))
    if not live.startswith(b"%PDF-") or digest != expected:
        p.exit(4, "Live PDF does not match approved manifest\n")
    print("PASS: approved, local and live bytes match. This is verification time, not publication time.")

if __name__ == "__main__":
    main()
