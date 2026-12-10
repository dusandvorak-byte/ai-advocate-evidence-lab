#!/usr/bin/env python3
"""Measure approved staging publication from command start to verified HTTP bytes.
Only use an already approved PDF and an authorized publishing command.
No credentials are logged; command output is suppressed.
"""
import argparse
import hashlib
import pathlib
import subprocess
import time
import urllib.request
import urllib.error
import urllib.parse

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf", required=True, type=pathlib.Path)
    p.add_argument("--sha256", required=True, help="Previously approved digest")
    p.add_argument("--url", required=True)
    p.add_argument("command", nargs=argparse.REMAINDER)
    a = p.parse_args()
    u = urllib.parse.urlsplit(a.url)
    if u.scheme != "https" or u.hostname != "cannainsider-3-staging.openroyalacademy.workers.dev" or u.username or u.password or u.port not in (None, 443):
        p.error("Only the isolated HTTPS staging host is permitted")
    data = a.pdf.read_bytes()
    if not data.startswith(b"%PDF-") or hashlib.sha256(data).hexdigest() != a.sha256.lower():
        p.error("Local PDF differs from approved digest")
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        p.error("Authorized publishing command required")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(NoRedirect())
    # Require a previously absent URL; an existing PDF cannot prove new publication.
    # Fail closed on connectivity, authorization, redirects and server errors.
    try:
        req = urllib.request.Request(a.url, headers={"Cache-Control": "no-cache, no-store", "Accept-Encoding": "identity"})
        with opener.open(req, timeout=5):
            raise SystemExit("FAIL: target already exists; use a new approved staging URL")
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            raise SystemExit(f"FAIL: preflight expected HTTP 404, got {exc.code}")
    except OSError:
        raise SystemExit("FAIL: staging preflight unavailable")
    start = time.monotonic()
    try:
        subprocess.run(cmd, check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (subprocess.SubprocessError, OSError):
        raise SystemExit("FAIL: publishing command failed or timed out")
    while time.monotonic() - start < 120:
        remaining = 120 - (time.monotonic() - start)
        try:
            req = urllib.request.Request(a.url, headers={"Cache-Control": "no-cache", "Accept-Encoding": "identity"})
            with opener.open(req, timeout=min(5, remaining)) as r:
                body = r.read(len(data)+1)
                if r.status == 200 and r.headers.get_content_type() == "application/pdf" and hashlib.sha256(body).hexdigest() == a.sha256.lower():
                    elapsed = time.monotonic() - start
                    if elapsed <= 120:
                        print(f"PASS: HTTP 200, SHA-256 verified, {elapsed:.3f}s")
                        return
        except (OSError, urllib.error.URLError):
            pass
        time.sleep(min(1, max(0, 120-(time.monotonic()-start))))
    raise SystemExit("FAIL: verified HTTP PDF not obtained within 120s")

if __name__ == "__main__":
    main()
