"""Audited asset transport and the Publisher's append-only recovery state."""
import base64
import hashlib
import mimetypes
import uuid
from pathlib import Path


def _asset_ddl():
    """Only these reviewed statements can run in the production prepare phase."""
    root = Path(__file__).resolve().parent
    scripts = []
    for name, digest in (
        ("reservation", "8a61ebdc832c34116824bee3f339a9a6a40d38a5eb8d85e737abca72543114fe"),
        ("recovery", "aa70e2578f32b2b93c15f6d44b893d28dc120d6376e1451368ef1cec80c90deb"),
    ):
        sql = (root / ("publisher-asset-" + name + ".sql")).read_text(encoding="utf-8")
        if hashlib.sha256(sql.encode()).hexdigest() != digest:
            raise ValueError("unreviewed Publisher asset schema")
        scripts.append(sql)
    recovery, trigger = scripts[1].split("CREATE TRIGGER ", 1)
    return {
        "publisher_asset_attempts": scripts[0].strip(),
        "publisher_asset_recovery": recovery.strip(),
        "reserve_recovery_attempt": "CREATE TRIGGER " + trigger.strip(),
    }


def pending_asset_schema(query):
    """Accept an empty schema or an exact prefix after a lost DDL response."""
    ddl = _asset_ddl()
    rows = query(
        "SELECT name,sql FROM sqlite_master WHERE lower(name) IN "
        "('publisher_asset_attempts','publisher_asset_recovery','reserve_recovery_attempt') "
        "OR (type='trigger' AND lower(tbl_name) IN "
        "('publisher_asset_attempts','publisher_asset_recovery'))"
    )
    existing = {r["name"]: r["sql"] for r in rows}
    if len(existing) != len(rows) or set(existing) != set(list(ddl)[:len(rows)]):
        raise ValueError("unexpected Publisher asset schema or trigger")
    for name, sql in existing.items():
        expected = ddl[name].replace(" IF NOT EXISTS", "")
        if not isinstance(sql, str) or " ".join(sql.split()).rstrip(";") != " ".join(expected.split()).rstrip(";"):
            raise ValueError("incompatible Publisher asset schema")
    return list(ddl.values())[len(existing):]


def prepare_asset_schema(query, guard):
    """One D1 statement per request. Never retry a write with unknown outcome."""
    pending = pending_asset_schema(query)
    while pending:
        guard()
        query(pending[0])
        remaining = pending_asset_schema(query)
        if remaining != pending[1:]:
            raise ValueError("unverified Publisher asset schema transition")
        pending = remaining
    guard()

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
        parts = []
        for digest in bucket:
            raw, mime = files[digest]
            parts.extend(((f'--{boundary}\r\nContent-Disposition: form-data; name="{digest}"; filename="{digest}"\r\nContent-Type: {mime}\r\n\r\n').encode(), base64.b64encode(raw), b"\r\n"))
        parts.append(f"--{boundary}--\r\n".encode())
        body = b"".join(parts)
        del parts
        guard()
        status, result = send(jwt, body, "multipart/form-data; boundary=" + boundary)
        del body
        if index == len(buckets)-1:
            if status != 201 or not isinstance(result.get("jwt"), str) or not result["jwt"]:
                raise ValueError("missing completion token; do not retry")
            jwt = result["jwt"]
        elif status != 202 or result != {}:
            raise ValueError(
                f"Invalid intermediate asset response: HTTP {status}, "
                f"bucket {index+1}/{len(buckets)}; reconcile before retry"
            )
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


class IsolatedAssetsAPI:
    """Draft HTTP transport. Never targets production."""

    def __init__(self, account, token, worker):
        import re
        if account != "0f0e5d2092a89be0ef3bf82c1f2b62bb":
            raise ValueError("Invalid account")
        if not token or any(c.isspace() for c in token):
            raise ValueError("Invalid authorization")
        if not re.fullmatch(
            r"cannainsider-assets-test-[a-f0-9]{12}", worker
        ):
            raise ValueError("Isolated Worker required")
        self.base = (
            "https://api.cloudflare.com/client/v4/accounts/"
            + account + "/workers"
        )
        self.token = token
        self.worker = worker

    def _post(self, path, token, body, content_type):
        import json
        import urllib.request
        import urllib.error

        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None

        request = urllib.request.Request(
            self.base + path,
            data=body,
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": content_type,
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            opener = urllib.request.build_opener(NoRedirect())
            with opener.open(request, timeout=120) as response:
                status = response.status
                raw = response.read(4 * 1024 * 1024 + 1)
        except urllib.error.HTTPError as error:
            raise ValueError(
                "Cloudflare HTTP " + str(error.code)
                + "; reconcile before retry"
            ) from None
        if len(raw) > 4 * 1024 * 1024:
            raise ValueError("Oversized provider response")
        data = json.loads(raw)
        if data.get("success") is not True or data.get("errors"):
            raise ValueError("Cloudflare operation failed")
        result = data.get("result")
        if not isinstance(result, dict):
            raise ValueError("Invalid provider result")
        return status, result

    def register(self, manifest):
        import json
        return self._post(
            "/scripts/" + self.worker + "/assets-upload-session",
            self.token,
            json.dumps(manifest).encode(),
            "application/json",
        )[1]

    def send(self, jwt, body, content_type):
        return self._post(
            "/assets/upload?base64=true",
            jwt, body, content_type,
        )

    def upload(self, body, content_type):
        return self._post(
            "/scripts/" + self.worker
            + "/versions?bindings_inherit=strict",
            self.token, body, content_type,
        )[1]


class ProductionAssetsAPI(IsolatedAssetsAPI):
    """Exact production target; callable only from the reviewed Publisher."""

    def __init__(self, account, token, worker):
        if account != "7540766bdc2bb6a90073c511ae0643c4":
            raise ValueError("Invalid production account")
        if worker != "cannainsider-3-production":
            raise ValueError("Invalid production Worker")
        if not token or any(c.isspace() for c in token):
            raise ValueError("Invalid authorization")
        self.base = (
            "https://api.cloudflare.com/client/v4/accounts/"
            + account + "/workers"
        )
        self.token = token
        self.worker = worker


def reserve_cloud_attempt(query, anchor, tag):
    """Atomic durable reservation; ambiguous responses require reconciliation."""
    import re
    if not isinstance(anchor, str) or not re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", anchor
    ):
        raise ValueError("Invalid reservation anchor")
    if not isinstance(tag, str) or not re.fullmatch(r"mirror-[0-9a-f]{40}", tag):
        raise ValueError("Invalid reservation tag")
    sql = (
        "INSERT INTO publisher_asset_attempts(anchor,tag) "
        f"VALUES ('{anchor}','{tag}') "
        "ON CONFLICT(anchor) DO NOTHING RETURNING anchor,tag"
    )
    rows = query(sql)
    if rows == [{"anchor": anchor, "tag": tag}]:
        return True
    if rows == []:
        return False
    raise ValueError("Unverified reservation result; reconcile before retry")


def reserve_recovery_attempt(query, anchor, tag, checkpoint):
    """Reserve and persist recovery identity before provider upload."""
    import re

    patterns = {
        "anchor": r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
        "tag": r"mirror-[0-9a-f]{40}",
        "authorization_sha": r"[0-9a-f]{40}",
        "capsule_sha256": r"[0-9a-f]{64}",
        "manifest_sha256": r"[0-9a-f]{64}",
        "archive_sha256": r"[0-9a-f]{64}",
        "bundle_sha256": r"[0-9a-f]{64}",
        "config_sha256": r"[0-9a-f]{64}",
        "run_id": r"[1-9][0-9]{0,19}",
        "run_attempt": r"[1-9][0-9]{0,9}",
    }

    if set(checkpoint) != set(patterns) - {"anchor", "tag"}:
        raise ValueError("Invalid recovery checkpoint fields")

    record = dict(checkpoint, anchor=anchor, tag=tag)

    for key, pattern in patterns.items():
        value = record[key]
        if not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise ValueError("Invalid recovery identity: " + key)

    columns = ",".join(patterns)
    values = ",".join("'" + record[key] + "'" for key in patterns)
    sql = (
        "INSERT INTO publisher_asset_recovery (" + columns + ") "
        "VALUES (" + values + ") RETURNING " + columns
    )

    rows = query(sql)
    if rows != [record]:
        raise ValueError("Unverified checkpoint; reconcile before retry")

    return True
