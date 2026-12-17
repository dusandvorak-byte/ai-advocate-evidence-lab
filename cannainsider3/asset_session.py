"""Draft asset-session transport; not enabled in production."""
import base64
import hashlib
import mimetypes
import uuid

def upload_session(root, register, send, guard):
    manifest, files = {}, {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError("symlink in audited assets")
        if not path.is_file():
            continue
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()[:32]
        name = "/" + path.relative_to(root).as_posix()
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
        if digest in files and files[digest] != (raw, mime):
            raise ValueError("asset hash or MIME collision")
        files[digest] = (raw, mime)
        manifest[name] = {"hash": digest, "size": len(raw)}
    if not manifest:
        raise ValueError("empty asset manifest")
    guard()
    session = register({"manifest": manifest})
    jwt, buckets = session["jwt"], session["buckets"]
    if not isinstance(jwt, str) or not jwt or not isinstance(buckets, list):
        raise ValueError("invalid upload session")
    seen = set()
    for bucket in buckets:
        if not isinstance(bucket, list) or not bucket:
            raise ValueError("invalid bucket")
        for digest in bucket:
            if digest not in files or digest in seen:
                raise ValueError("unexpected asset hash")
            seen.add(digest)
    for index, bucket in enumerate(buckets):
        boundary = "canna-" + uuid.uuid4().hex
        body = b""
        for digest in bucket:
            raw, mime = files[digest]
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{digest}"; filename="{digest}"\r\nContent-Type: {mime}\r\n\r\n').encode() + base64.b64encode(raw) + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        guard()
        status, result = send(jwt, body, "multipart/form-data; boundary=" + boundary)
        if index == len(buckets)-1:
            if status != 201 or not isinstance(result.get("jwt"), str) or not result["jwt"]:
                raise ValueError("missing completion token; do not retry")
            jwt = result["jwt"]
        elif status != 200:
            raise ValueError("unexpected intermediate status")
    guard()
    return jwt

def reserve_attempt(database, anchor, tag):
    """Persist a single attempt before any provider mutation; never auto-release."""
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(database, timeout=30)) as db:
        with db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS asset_attempts (anchor TEXT PRIMARY KEY, tag TEXT NOT NULL)")
            result=db.execute("INSERT OR IGNORE INTO asset_attempts VALUES (?,?)",(anchor,tag))
            return result.rowcount==1
