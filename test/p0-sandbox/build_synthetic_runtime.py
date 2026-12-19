import hashlib, importlib, json, os
import subprocess, sys, tempfile
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
wrangler = Path(sys.argv[2]).resolve()
out = Path(sys.argv[3]).resolve()
out.mkdir(parents=True, exist_ok=True)

source = repo / "cannainsider3/activate-public-mirror.py"

assert hashlib.sha256(source.read_bytes()).hexdigest() == "6a9cf4f5cbeac4979b6439d51db697c3884b698dc3f79e5d2896faeb1a83baba"

sys.path.insert(0,str(source.parent))
a = importlib.import_module("activate-public-mirror")

code = "0cc6a6b56df70d70a0f21c39a02911bedf6917fd"
assert code == a.sync.SLALOM_CODE

manifest = (repo/"test/p0-sandbox/sandbox-manifest.json").read_bytes()
assert hashlib.sha256(manifest).hexdigest() == "72c27d11a4a9871c10422bfb0da2f318cd7251df2d6249f61e0cf692070ab6c2"

docs = json.loads(manifest)["documents"]
assert len(docs) == 1
assert docs[0]["canonical"]["id"] == "doc-sandbox-acceptance-215-13"

env = {k:v for k,v in os.environ.items()
       if not k.startswith("CLOUDFLARE_")}
env["WRANGLER_SEND_METRICS"] = "false"

def git(*args):
    return subprocess.check_output(
        ["git","-C",str(repo),*map(str,args)],
        env=env
    )

assert git("remote","get-url","origin").decode().strip() in (
    "https://github.com/"+a.REPO,
    "https://github.com/"+a.REPO+".git"
)

with tempfile.TemporaryDirectory(prefix="canna-cloud-synthetic-") as tmp:
    work = Path(tmp)/"checkout"
    dest = Path(tmp)/"bundle"

    git("fetch","--no-tags","--depth=1","origin",code)
    git("worktree","add","--detach",work,code)

    try:
        assert git("-C",work,"rev-parse","HEAD").decode().strip() == code
        assert not git("-C",work,"status","--porcelain","--untracked-files=all")

        (work/a.MANIFEST).write_bytes(manifest)
        a.install_registry_projection(work)
        a.install_d1_runtime_authority(work)
        a.install_unified_registry_authority(work)

        expected = {
            a.MANIFEST,
            "cannainsider3/canonical-live.mjs",
            "cannainsider3/native-slalom.mjs",
            "cannainsider3/versioned-preview-worker.mjs",
            "cannainsider3/unified-preview-worker.test.mjs",
            "cannainsider3/versioned-preview-worker.test.mjs",
            "cannainsider3/unified-preview-worker.mjs",
            "cannainsider3/runtime-registry-contract.mjs",
            "cannainsider3/runtime-registry-contract.test.mjs",
            "cannainsider3/runtime-authority-integration.test.mjs"
        }

        actual = set(git("-C",work,"diff","--name-only").decode().splitlines())
        added = set(git(
            "-C",work,"ls-files","--others","--exclude-standard"
        ).decode().splitlines())

        assert added == {
            "cannainsider3/runtime-registry-contract.mjs",
            "cannainsider3/runtime-registry-contract.test.mjs",
            "cannainsider3/runtime-authority-integration.test.mjs"
        }

        assert actual | added == expected

        subprocess.run([
            "node","--test",
            str(work/"cannainsider3/runtime-registry-contract.test.mjs"),
            str(work/"cannainsider3/runtime-authority-integration.test.mjs")
        ],cwd=work,env=env,check=True)

        cfg = work/"cannainsider3/wrangler.synthetic.json"
        cfg.write_text(json.dumps({
            "name":"ci-p0-test-59efe3e-b79c62",
            "main":"versioned-preview-worker.mjs",
            "compatibility_date":"2026-12-17",
            "compatibility_flags":[]
        }))

        subprocess.run([
            "node",str(wrangler),"versions","upload",
            "--dry-run","--config",str(cfg),
            "--outdir",str(dest)
        ],cwd=work,env=env,check=True)

        raw = a.read_single_worker_bundle(dest)

        subprocess.run(
            ["node","--input-type=module","--check"],
            input=raw,check=True
        )

        (out/"sandbox-worker.mjs").write_bytes(raw)

        receipt = {
            "status":"cloud_synthetic_bundle_prepared",
            "scope":"sandbox_only",
            "source":code,
            "manifest_sha256":hashlib.sha256(manifest).hexdigest(),
            "sha256":hashlib.sha256(raw).hexdigest(),
            "bytes":len(raw),
            "production_authorized":False,
            "production_writes":0
        }

        (out/"sandbox-bundle-receipt.json").write_text(
            json.dumps(receipt,indent=2),encoding="utf-8"
        )

        print(json.dumps(receipt,indent=2))

    finally:
        git("worktree","remove","--force",work)
