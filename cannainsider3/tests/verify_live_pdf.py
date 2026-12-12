"""Verify an explicitly approved staging PDF against its expected SHA-256.
Pass the Unix timestamp recorded immediately before publication starts.
No credentials, uploads, redirects or production requests are permitted.
"""
import argparse
import hashlib
import re
import time
import urllib.request
from urllib.parse import urlsplit

HOST = "cannainsider-3-staging.openroyalacademy.workers.dev"

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("url")
    p.add_argument("sha256")
    p.add_argument("started", type=float)
    a = p.parse_args()
    u = urlsplit(a.url)
    if u.scheme != "https" or u.netloc != HOST or u.fragment:
        p.error("Only the exact HTTPS staging host is permitted")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", a.sha256):
        p.error("Expected SHA-256 must contain 64 hex digits")
    if not 0 <= time.time() - a.started < 120:
        p.error("Publication start must be within the preceding 120 seconds")
    opener = urllib.request.build_opener(NoRedirect())
    remaining = 120 - (time.time() - a.started)
    req = urllib.request.Request(a.url, headers={"Cache-Control": "no-cache", "Accept-Encoding": "identity"})
    with opener.open(req, timeout=remaining) as response:
        if response.status != 200 or response.headers.get_content_type() != "application/pdf":
            raise SystemExit("FAIL: expected HTTP 200 application/pdf")
        digest = hashlib.sha256()
        first = response.read(5)
        if first != b"%PDF-":
            raise SystemExit("FAIL: invalid PDF signature")
        digest.update(first)
        while True:
            if time.time() - a.started > 120:
                raise SystemExit("FAIL: publication deadline exceeded")
            chunk = response.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    elapsed = time.time() - a.started
    if digest.hexdigest() != a.sha256.lower() or elapsed > 120:
        raise SystemExit("FAIL: SHA-256 mismatch or deadline exceeded")
    print(f"PASS HTTP 200 PDF SHA-256={digest.hexdigest()} elapsed={elapsed:.3f}s")

if __name__ == "__main__":
    main()
