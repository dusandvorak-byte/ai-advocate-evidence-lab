"""Reuse only a byte-exact candidate exported by trusted, completed main CI."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import zipfile

REPO = "dusandvorak-byte/ai-advocate-evidence-lab"
WORKFLOW = ".github/workflows/immutable-pdf-runtime.yml"
HELPER = "ops/release-pipeline/verified_runtime_reuse.py"
TEST = "test/test_verified_runtime_reuse.py"
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")
ARTIFACT = "isolated-inspector-candidate"
# The verifier copies these directories into its synthetic fixture. Treat a
# change conservatively; graphical web files are not runtime inputs.
INPUT_PREFIXES = ("ops/pdf-runtime/", "ops/release-pipeline/", "scripts/",
                  "test/", "project-memory/")
INPUT_FILES = {"web/data/documents-2026.json"}
MAX_ARCHIVE = 2 * 1024**3


def require(condition, message):
    if not condition:
        raise ValueError(message)


def git(*args):
    return subprocess.check_output(["git", *args])


def verification_jobs(raw):
    # Compare exact build + verify definitions, ignoring only our scheduling gate.
    start = raw.index("\n  build:\n")
    end = raw.index("\n  publish_image:\n", start)
    jobs = raw[start:end]
    return jobs.replace("\n  build:\n    needs: scope\n    if: needs.scope.outputs.mode == 'build'\n",
                        "\n  build:\n", 1)


def compatible(base, target):
    require(SHA.fullmatch(base) and SHA.fullmatch(target)
            and base != "0" * 40, "Invalid source commit")
    old = git("show", f"{base}:{WORKFLOW}").decode()
    new = git("show", f"{target}:{WORKFLOW}").decode()
    if verification_jobs(old) != verification_jobs(new):
        return False
    paths = git("diff", "--no-renames", "--name-only", "-z", base, target, "--").decode().split("\0")
    return not any(p not in {HELPER, TEST} and
                   (p.startswith(INPUT_PREFIXES) or p in INPUT_FILES) for p in paths)


def api(path):
    return json.loads(subprocess.check_output(["gh", "api", path]))


def select_artifact(run_id, run, jobs, artifacts):
    require(run.get("id") == run_id and run.get("run_attempt") == 1
            and run.get("status") == "completed"
            and run.get("event") in {"push", "workflow_dispatch"}
            and run.get("head_branch") == "main"
            and run.get("path") == WORKFLOW
            and run.get("repository", {}).get("full_name") == REPO
            and run.get("head_repository", {}).get("full_name") == REPO
            and SHA.fullmatch(run.get("head_sha", "")), "Untrusted source CI run")
    repo_id = run["repository"]["id"]
    require(run["head_repository"]["id"] == repo_id, "Source repository mismatch")
    rows = jobs["jobs"]
    require(jobs["total_count"] == len(rows) and len({j["name"] for j in rows}) == len(rows),
            "Ambiguous CI jobs")
    by_name = {j["name"]: j for j in rows}
    for name in ("build", "verify"):
        job = by_name.get(name, {})
        require(job.get("run_id") == run_id and job.get("head_sha") == run["head_sha"]
                and job.get("status") == "completed" and job.get("conclusion") == "success",
                f"Source {name} did not succeed")
    require(run.get("conclusion") == "success" or
            (run.get("conclusion") == "failure"
             and by_name.get("publish_image", {}).get("conclusion") == "failure"
             and all(j["conclusion"] in {"success", "skipped"} for j in rows
                     if j["name"] != "publish_image")), "Source failed outside transport")
    found = [a for a in artifacts["artifacts"] if a["name"] == ARTIFACT]
    require(artifacts["total_count"] == len(artifacts["artifacts"]) and len(found) == 1,
            "Missing or ambiguous verified candidate artifact")
    a = found[0]
    meta = a.get("workflow_run") or {}
    require(a.get("expired") is False and isinstance(a.get("id"), int)
            and 0 < a.get("size_in_bytes", 0) <= MAX_ARCHIVE
            and DIGEST.fullmatch(a.get("digest") or "")
            and meta.get("id") == run_id and meta.get("head_sha") == run["head_sha"]
            and meta.get("head_branch") == "main" and meta.get("repository_id") == repo_id
            and meta.get("head_repository_id") == repo_id, "Artifact identity mismatch or expiry")
    return a


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def extract_candidate(archive, digest, output):
    require(archive.stat().st_size <= MAX_ARCHIVE and "sha256:" + sha256(archive) == digest,
            "Artifact ZIP digest mismatch")
    names = {"runtime.tar.gz", "runtime.tar.gz.sha256", "image-id.txt"}
    with zipfile.ZipFile(archive) as z:
        infos = z.infolist()
        require(len(infos) == 3 and {i.filename for i in infos} == names,
                "Unexpected candidate ZIP entries")
        for i in infos:
            require(not stat.S_ISLNK(i.external_attr >> 16)
                    and 0 < i.file_size <= (MAX_ARCHIVE if i.filename == "runtime.tar.gz" else 256),
                    "Unsafe candidate ZIP entry")
        image = z.read("image-id.txt").decode("ascii").strip()
        manifest = z.read("runtime.tar.gz.sha256").decode("ascii")
        require(DIGEST.fullmatch(image) and re.fullmatch(r"[0-9a-f]{64}  runtime\.tar\.gz\n", manifest),
                "Malformed verified candidate identity")
        expected = manifest.split()[0]
        output.mkdir(parents=True, exist_ok=False)
        with z.open("runtime.tar.gz") as src, (output / "runtime.tar.gz").open("xb") as dst:
            shutil.copyfileobj(src, dst)
        require(sha256(output / "runtime.tar.gz") == expected, "Candidate archive digest mismatch")
        (output / "image-id.txt").write_text(image + "\n")
        return image, expected


def fetch(sha):
    require(SHA.fullmatch(sha) and sha != "0" * 40, "Invalid commit")
    subprocess.run(["git", "fetch", "--no-tags", "--depth=1", "origin", sha], check=True)


def promote(run_id, target, output):
    require(os.environ["GITHUB_REPOSITORY"] == REPO
            and os.environ["GITHUB_REF"] == "refs/heads/main", "Not trusted main")
    prefix = f"repos/{REPO}/actions/runs/{run_id}"
    run = api(prefix)
    a = select_artifact(run_id, run, api(prefix + "/jobs?per_page=100&filter=latest"),
                        api(prefix + "/artifacts?per_page=100"))
    source = run["head_sha"]
    comparison = api(f"repos/{REPO}/compare/{source}...{target}")
    require(comparison.get("status") in {"ahead", "identical"}
            and comparison.get("merge_base_commit", {}).get("sha") == source,
            "Verified source is not an ancestor of approved main")
    fetch(source)
    require(compatible(source, target), "Runtime or verification inputs changed; build and verify first")
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "candidate.zip"
        with archive.open("wb") as f:
            subprocess.run(["gh", "api", f"repos/{REPO}/actions/artifacts/{a['id']}/zip"],
                           stdout=f, check=True)
        require(archive.stat().st_size == a["size_in_bytes"], "Artifact download size mismatch")
        image, archive_sha = extract_candidate(archive, a["digest"], output)
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        print(f"image_id={image}\narchive_sha={archive_sha}", file=f)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
        print(f"Reused verified CI run {run_id}, source {source}, artifact {a['id']}, ZIP {a['digest']}.", file=f)


# Stage 1 producer: emit an exact locally verified dependency-only build identity.
# No package/publication authority is conferred by this evidence.
DEPENDENCY_SCHEMA = "cannainsider-dependency-runtime-input-v1"
PRODUCER_SCHEMA = "cannainsider-dependency-runtime-producer-v1"
CONTEXT = "ops/pdf-runtime"
REVIEWED_RECIPE_BLOB = "161936bf2c364927ee525a941e38c5d28f93133b"
BUILD_INPUTS = frozenset({
    "Dockerfile.candidate", "requirements.candidate.sha256.txt",
    "os-archives.pinned.sha256.txt", "fetch_pinned_qpdf_source.py",
    "build_patched_pymupdf.py", "pymupdf-source-pins.json",
    "verify_qpdf_linkage.py", "install_pinned_qpdf.py",
    "publisher-runtime-binding.md",
})
# The reviewed recipe does not COPY or mount these two wrappers.
VERIFY_ONLY = frozenset({"run-offline-fragment.sh", "run-offline-transform.sh"})
BUILD_RECIPE = {
    "context": CONTEXT,
    "dockerfile": CONTEXT + "/Dockerfile.candidate",
    "base_image": "python@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64",
    "platform": "linux/amd64",
    "invocation": ["docker", "build", "--no-cache", "--label",
                   "org.opencontainers.image.source=https://github.com/" + REPO,
                   "-f", CONTEXT + "/Dockerfile.candidate", "-t",
                   "evidence-runtime:local", CONTEXT],
}


def canonical_bytes(value):
    return (json.dumps(value, ensure_ascii=True, sort_keys=True,
                       separators=(",", ":")) + "\n").encode("ascii")


def duplicate_free(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "Duplicate attestation JSON key")
        result[key] = value
    return result


def exact_json(path):
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 256 * 1024,
            "Missing or oversized attestation sidecar")
    data = path.read_bytes()
    value = json.loads(data, object_pairs_hook=duplicate_free)
    require(data == canonical_bytes(value), "Noncanonical attestation sidecar")
    return value


def dependency_fingerprint(target):
    """Fingerprint only reviewed recipe inputs; report ineligible, never reuse.

    Refuse to infer dependency closure for a different recipe or unknown
    context. Compare actual file bytes and executable modes against Git, so
    the fingerprint is not merely a tree label.
    """
    require(SHA.fullmatch(target) and git("rev-parse", "HEAD").decode().strip() == target,
            "Target checkout mismatch")
    ineligible = {"schema": DEPENDENCY_SCHEMA, "eligible": False}
    if (os.environ.get("RUNNER_ARCH") != "X64" or
            os.environ.get("DOCKER_DEFAULT_PLATFORM", "") not in {"", "linux/amd64"}):
        return dict(ineligible, reason="unreviewed_runner_or_platform")
    try:
        tree = git("ls-tree", "-r", "-z", target, "--", CONTEXT + "/")
        rows = {}
        for record in tree.split(b"\0"):
            if not record:
                continue
            descriptor, path = record.decode("utf-8").split("\t", 1)
            mode, kind, oid = descriptor.split(" ")
            require(path.startswith(CONTEXT + "/") and path not in rows
                    and kind == "blob" and mode in {"100644", "100755"}
                    and SHA.fullmatch(oid), "Unexpected context object")
            rows[path] = (mode, oid)
        expected = {CONTEXT + "/" + p for p in BUILD_INPUTS | VERIFY_ONLY}
        # This also excludes new .dockerignore, Dockerfile-specific ignore
        # and all other unknown or hidden context entries until review.
        require(set(rows) == expected, "Unreviewed dependency context")
        require(rows[CONTEXT + "/Dockerfile.candidate"] == ("100644", REVIEWED_RECIPE_BLOB),
                "Unreviewed Dockerfile dependency closure")
        # Bind the reviewed shell recipe; future consumer must also verify the
        # exact producer workflow blob recorded in its attestation.
        workflow = git("show", f"{target}:{WORKFLOW}").decode("utf-8")
        command = 'docker build --no-cache --label "org.opencontainers.image.source=https://github.com/$GITHUB_REPOSITORY" -f ops/pdf-runtime/Dockerfile.candidate -t evidence-runtime:local ops/pdf-runtime'
        require(sum(line.strip() == command for line in workflow.splitlines()) == 1,
                "Reviewed dependency build invocation differs")
        root = Path(git("rev-parse", "--show-toplevel").decode().strip())
        context = root / CONTEXT
        require(context.is_dir() and not context.is_symlink() and not context.parent.is_symlink(),
                "Unsafe dependency context directory")
        # Current reviewed context is flat. Detect untracked/ignored and
        # directory entries too, because Docker receives the workspace.
        require({CONTEXT + "/" + p.name for p in context.iterdir()} == expected,
                "Unexpected actual dependency context")
        inputs = []
        for path, (mode, oid) in sorted(rows.items()):
            file = root / path
            st = file.lstat()
            require(stat.S_ISREG(st.st_mode)
                    and bool(st.st_mode & 0o111) == (mode == "100755")
                    and st.st_size <= 4 * 1024 * 1024,
                    "Unexpected actual dependency type, mode or size")
            content = file.read_bytes()
            require(hashlib.sha1(b"blob " + str(len(content)).encode() + b"\x00" + content).hexdigest() == oid,
                    "Workspace dependency bytes differ from Git")
            name = path.removeprefix(CONTEXT + "/")
            if name in BUILD_INPUTS:
                inputs.append({"path": path, "mode": mode, "git_blob": oid,
                               "sha256": hashlib.sha256(content).hexdigest(), "size": len(content)})
        identity = {"schema": DEPENDENCY_SCHEMA, "recipe": BUILD_RECIPE,
                    "inputs": inputs}
        return dict(identity, eligible=True,
                    fingerprint_sha256=hashlib.sha256(canonical_bytes(identity)).hexdigest())
    except (ValueError, OSError, subprocess.CalledProcessError, UnicodeError):
        return dict(ineligible, reason="unreviewed_or_unverified_dependency_context")


def write_exact_json(path, value):
    with path.open("xb") as file:
        file.write(canonical_bytes(value))


def normalize_artifact_digest(value):
    value = value.removeprefix("sha256:")
    require(re.fullmatch(r"[0-9a-f]{64}", value), "Invalid provider artifact digest")
    return "sha256:" + value


def producer_evidence(target, export, image, archive_sha, image_platform,
                      artifact_id, artifact_digest):
    """Bind the base actually loaded and checked on a fresh successful job.

    A future consumer must independently authenticate the provider run/jobs,
    immutable workflow definition/commit, both artifacts and their contents.
    This function does not implement that consumer or claim package release.
    """
    require(os.environ.get("GITHUB_REPOSITORY") == REPO
            and os.environ.get("GITHUB_REF") == "refs/heads/main"
            and os.environ.get("GITHUB_EVENT_NAME") == "push"
            and os.environ.get("GITHUB_WORKFLOW_REF") == REPO + "/" + WORKFLOW + "@refs/heads/main"
            and os.environ.get("GITHUB_JOB") == "verify"
            and os.environ.get("DEPENDENCY_BUILD_MODE") == "full-build"
            and os.environ.get("GITHUB_RUN_ATTEMPT") == "1"
            and os.environ.get("GITHUB_SHA") == target
            and re.fullmatch(r"[1-9][0-9]*", os.environ.get("GITHUB_RUN_ID", ""))
            and SHA.fullmatch(target), "Not trusted main producer scope")
    stored = exact_json(export / "dependency-inputs.json")
    observed = dependency_fingerprint(target)
    require(stored == observed, "Dependency fingerprint changed between build and verification")
    if not observed.get("eligible"):
        return None
    require(DIGEST.fullmatch(image) and re.fullmatch(r"[0-9a-f]{64}", archive_sha)
            and image_platform == BUILD_RECIPE["platform"]
            and re.fullmatch(r"[1-9][0-9]*", artifact_id), "Invalid loaded image or artifact identity")
    require((export / "image-id.txt").is_file() and not (export / "image-id.txt").is_symlink()
            and (export / "image-id.txt").stat().st_size == len(image) + 1
            and (export / "image-id.txt").read_bytes() == (image + "\n").encode("ascii"),
            "Build image ID sidecar differs from verified image")
    expected = (archive_sha + "  runtime.tar.gz\n").encode("ascii")
    manifest = export / "runtime.tar.gz.sha256"
    require(manifest.is_file() and not manifest.is_symlink()
            and manifest.stat().st_size == len(expected) and manifest.read_bytes() == expected,
            "Build archive sidecar differs from verified archive")
    payload = export / "runtime.tar.gz"
    require(payload.is_file() and not payload.is_symlink()
            and 0 < payload.stat().st_size <= MAX_ARCHIVE,
            "Invalid exact loaded base archive")
    # Existing verification already checked SHA-256 before Docker load.
    # Recheck at attestation boundary to bind the actual retained bytes.
    require(sha256(payload) == archive_sha, "Producer archive bytes changed")
    workflow_blob = git("rev-parse", f"{target}:{WORKFLOW}").decode().strip()
    require(SHA.fullmatch(workflow_blob), "Invalid producer workflow identity")
    return {"schema": PRODUCER_SCHEMA, "source_run": int(os.environ["GITHUB_RUN_ID"]),
            "source_attempt": 1, "source_commit": target, "producer_mode": "full-build",
            "workflow": WORKFLOW, "workflow_git_blob": workflow_blob, "verification_job": "verify",
            "dependency_fingerprint_sha256": observed["fingerprint_sha256"],
            "dependency_input_record_sha256": hashlib.sha256(canonical_bytes(observed)).hexdigest(),
            "artifact_id": int(artifact_id), "artifact_zip_digest": normalize_artifact_digest(artifact_digest),
            "image_id": image, "archive_sha256": archive_sha, "archive_size": payload.stat().st_size,
            "image_platform": image_platform, "current_verification_completed": True,
            "publication_authorized": False, "runtime_release_authorized": False}


# Stage 2: reuse only the dependency-only base, never a prior verification
# result, package authorization, or private input. Non-eligible/expired or
# unverified evidence falls back to the original full build. A reused run
# cannot attest another producer; independent current verify still runs.
DEPENDENCY_ARTIFACT = "dependency-only-pdf-runtime"
PRODUCER_ARTIFACT = "verified-dependency-runtime-producer"
DEPENDENCY_REPO_ID = 1308955122
DEPENDENCY_WORKFLOW_ID = 432516969
STAGE1_WORKFLOW = "21097ccf4fd782905ae5c88d27feb4ed84ca2630"
STAGE1_HELPER = "764027a25126d95813f6e37f13dfc2831a4a1b45"
PRODUCER_FIELDS = frozenset({"schema", "source_run", "source_attempt", "source_commit",
    "producer_mode", "workflow", "workflow_git_blob", "verification_job",
    "dependency_fingerprint_sha256", "dependency_input_record_sha256", "artifact_id",
    "artifact_zip_digest", "image_id", "archive_sha256", "archive_size", "image_platform",
    "current_verification_completed", "publication_authorized", "runtime_release_authorized"})


def dependency_consumer_scope(target):
    env = os.environ
    return (env.get("GITHUB_REPOSITORY") == REPO
            and env.get("GITHUB_REPOSITORY_ID") == str(DEPENDENCY_REPO_ID)
            and env.get("GITHUB_REF") == "refs/heads/main"
            and env.get("GITHUB_EVENT_NAME") == "push"
            and env.get("GITHUB_WORKFLOW_REF") == REPO + "/" + WORKFLOW + "@refs/heads/main"
            and env.get("GITHUB_JOB") == "build" and env.get("GITHUB_RUN_ATTEMPT") == "1"
            and env.get("GITHUB_ACTOR") == "dusandvorak-byte"
            and env.get("GITHUB_TRIGGERING_ACTOR") == "dusandvorak-byte"
            and env.get("GITHUB_SHA") == target and SHA.fullmatch(target) is not None
            and re.fullmatch(r"[1-9][0-9]*", env.get("GITHUB_RUN_ID", "")) is not None)


def dependency_api(path):
    # Only bounded, authenticated read-only requests; no package permissions.
    raw = subprocess.check_output(["gh", "api", "--method", "GET", path], timeout=20)
    require(len(raw) <= 8 * 1024**2, "Oversized provider response")
    return json.loads(raw, object_pairs_hook=duplicate_free)


def verified_producer_artifacts(run_id, run, jobs, artifacts, now=None):
    """Authenticate the actual successful owner-main FULL build and both artifacts."""
    require(type(run_id) is int and run_id > 0 and run.get("id") == run_id
            and run.get("run_attempt") == 1 and run.get("status") == "completed"
            and run.get("conclusion") == "success" and run.get("event") == "push"
            and run.get("head_branch") == "main" and run.get("path") == WORKFLOW
            and run.get("workflow_id") == DEPENDENCY_WORKFLOW_ID
            and run.get("actor", {}).get("login") == "dusandvorak-byte"
            and run.get("triggering_actor", {}).get("login") == "dusandvorak-byte"
            and run.get("repository", {}).get("full_name") == REPO
            and run.get("repository", {}).get("id") == DEPENDENCY_REPO_ID
            and run.get("head_repository", {}).get("full_name") == REPO
            and run.get("head_repository", {}).get("id") == DEPENDENCY_REPO_ID
            and SHA.fullmatch(run.get("head_sha", "")), "Untrusted dependency producer")
    source = run["head_sha"]
    rows = jobs.get("jobs", [])
    require(jobs.get("total_count") == len(rows) == 4
            and {j["name"] for j in rows} == {"scope", "build", "verify", "publish_image"},
            "Ambiguous producer jobs")
    by_name = {j["name"]:j for j in rows}
    for name in ("scope", "build", "verify", "publish_image"):
        job=by_name[name]
        require(job.get("run_id") == run_id and job.get("head_sha") == source
                and job.get("status") == "completed"
                and job.get("conclusion") == ("skipped" if name == "publish_image" else "success"),
                "Producer job not completed in expected scope")
    expected_steps = {
        "build": ("Build exact dependency-only runtime", "Run actions/upload-artifact@v4"),
        "verify": ("Test fail-closed Publisher binding without private inputs",
                   "Verify current offline wrapper modes and syntax", "Load identical image without installing packages",
                   "Rehearse full Inspector in a bounded container (synthetic only)",
                   "Test Poppler-free candidate using the same reviewed CI base",
                   "Compare verified public PDFs and inventory the reduced image",
                   "Export the exact tested candidate for isolated follow-up",
                   "Store the candidate archive without publishing an image",
                   "Bind exact dependency-only producer after fresh tests",
                   "Retain verified dependency-only producer evidence"),
    }
    for job, names in expected_steps.items():
        steps=by_name[job].get("steps", [])
        for name in names:
            found=[s for s in steps if s.get("name") == name]
            require(len(found)==1 and found[0].get("conclusion")=="success", "Producer proof step missing")
    now = now or datetime.datetime.now(datetime.timezone.utc)
    rows = artifacts.get("artifacts", [])
    require(artifacts.get("total_count") == len(rows) <= 100, "Incomplete producer artifact inventory")
    selected=[]
    for name, cap in ((PRODUCER_ARTIFACT, 512 * 1024), (DEPENDENCY_ARTIFACT, MAX_ARCHIVE)):
        found=[a for a in rows if a.get("name")==name]
        require(len(found)==1, "Missing or ambiguous producer artifact")
        a=found[0];meta=a.get("workflow_run") or {}
        expiry=datetime.datetime.fromisoformat(a["expires_at"].replace("Z", "+00:00"))
        require(a.get("expired") is False and expiry>now+datetime.timedelta(minutes=5)
                and type(a.get("id")) is int and a["id"]>0
                and type(a.get("size_in_bytes")) is int and 0<a["size_in_bytes"]<=cap
                and DIGEST.fullmatch(a.get("digest") or "")
                and meta.get("id")==run_id and meta.get("head_branch")=="main"
                and meta.get("head_sha")==source and meta.get("repository_id")==DEPENDENCY_REPO_ID
                and meta.get("head_repository_id")==DEPENDENCY_REPO_ID,
                "Producer artifact identity or expiration differs")
        selected.append(a)
    require(selected[0]["id"] != selected[1]["id"], "Duplicate producer artifact identity")
    return tuple(selected)


def fetch_verified_zip(a, path):
    # Provider declares exact compressed size. RLIMIT bounds partial/malformed
    # transport even if server sends more, and the final digest binds all bytes.
    from resource import getrlimit, setrlimit, RLIMIT_FSIZE, RLIM_INFINITY
    def limit_file():
        soft, hard = getrlimit(RLIMIT_FSIZE)
        cap = min([a["size_in_bytes"] + 1] + [n for n in (soft, hard) if n != RLIM_INFINITY])
        setrlimit(RLIMIT_FSIZE, (cap, cap))
    with path.open("xb") as output:
        subprocess.run(["gh", "api", "--method", "GET", f"repos/{REPO}/actions/artifacts/{a['id']}/zip"],
                       stdout=output, stderr=subprocess.DEVNULL, check=True, timeout=180, preexec_fn=limit_file)
    require(path.stat().st_size==a["size_in_bytes"] and "sha256:"+sha256(path)==a["digest"],
            "Provider artifact ZIP size or digest differs")


def verified_zip_entries(archive, paths, checks):
    infos=archive.infolist()
    require(len(infos)==len(paths) and {i.filename for i in infos}==set(paths), "Unexpected dependency ZIP paths")
    for i in infos:
        mode=stat.S_IFMT(i.external_attr >> 16)
        require(mode in {0,stat.S_IFREG} and not i.is_dir() and not i.flag_bits & 1
                and 0<i.file_size<=checks[i.filename], "Unsafe dependency ZIP entry")


def canonical_object(raw):
    value=json.loads(raw,object_pairs_hook=duplicate_free)
    require(isinstance(value,dict) and raw==canonical_bytes(value), "Noncanonical dependency evidence")
    return value


def read_producer_evidence(path, metadata):
    require(path.stat().st_size==metadata["size_in_bytes"] and "sha256:"+sha256(path)==metadata["digest"],
            "Producer ZIP differs")
    with zipfile.ZipFile(path) as archive:
        verified_zip_entries(archive, {"dependency-producer.json"}, {"dependency-producer.json":256*1024})
        return canonical_object(archive.read("dependency-producer.json"))


def verify_producer_binding(evidence, run, artifact, observed, source_workflow, source_helper,
                            target_workflow, target_helper):
    require(set(evidence)==PRODUCER_FIELDS and evidence["schema"]==PRODUCER_SCHEMA
            and type(evidence["source_run"]) is int and evidence["source_run"]==run["id"]
            and type(evidence["source_attempt"]) is int and evidence["source_attempt"]==1
            and evidence["source_commit"]==run["head_sha"] and evidence["producer_mode"]=="full-build"
            and evidence["workflow"]==WORKFLOW and evidence["verification_job"]=="verify"
            and evidence["current_verification_completed"] is True
            and evidence["publication_authorized"] is False and evidence["runtime_release_authorized"] is False
            and observed.get("eligible") is True
            and evidence["dependency_fingerprint_sha256"]==observed["fingerprint_sha256"]
            and evidence["dependency_input_record_sha256"]==hashlib.sha256(canonical_bytes(observed)).hexdigest()
            and type(evidence["artifact_id"]) is int and evidence["artifact_id"]==artifact["id"]
            and evidence["artifact_zip_digest"]==artifact["digest"]
            and DIGEST.fullmatch(evidence["image_id"]) and re.fullmatch(r"[0-9a-f]{64}",evidence["archive_sha256"])
            and type(evidence["archive_size"]) is int and 0<evidence["archive_size"]<=MAX_ARCHIVE
            and evidence["image_platform"]==BUILD_RECIPE["platform"], "Producer evidence binding differs")
    require(SHA.fullmatch(source_workflow) and SHA.fullmatch(source_helper)
            and evidence["workflow_git_blob"]==source_workflow
            and (source_workflow,source_helper) in {(STAGE1_WORKFLOW,STAGE1_HELPER),(target_workflow,target_helper)},
            "Producer workflow/helper not the reviewed stage1 or exact current implementation")


def source_dependency_inputs(source, observed):
    # Confirm the producer's actual Git dependency closure, not just its JSON.
    expected={CONTEXT+"/"+p for p in BUILD_INPUTS|VERIFY_ONLY};rows={}
    for record in git("ls-tree","-r","-z",source,"--",CONTEXT+"/").split(b"\0"):
        if not record:continue
        descriptor,path=record.decode("utf-8").split("\t",1);mode,kind,oid=descriptor.split(" ")
        require(path in expected and path not in rows and kind=="blob" and mode in {"100644","100755"}
                and SHA.fullmatch(oid), "Producer dependency tree differs")
        rows[path]=(mode,oid)
    require(set(rows)==expected, "Producer dependency tree incomplete")
    for entry in observed["inputs"]:
        path=entry["path"];raw=git("show", f"{source}:{path}")
        require(rows[path]==(entry["mode"],entry["git_blob"]) and len(raw)==entry["size"]
                and hashlib.sha256(raw).hexdigest()==entry["sha256"], "Producer dependency bytes differ")


def extract_verified_dependency_zip(path, metadata, evidence, observed, output):
    require(path.stat().st_size==metadata["size_in_bytes"] and "sha256:"+sha256(path)==metadata["digest"],
            "Dependency ZIP identity differs")
    expected_input=canonical_bytes(observed)
    manifest=(evidence["archive_sha256"]+"  runtime.tar.gz\n").encode("ascii")
    image=(evidence["image_id"]+"\n").encode("ascii")
    caps={"runtime.tar.gz":evidence["archive_size"],"runtime.tar.gz.sha256":len(manifest),
          "dependency-inputs.json":len(expected_input),"image-id.txt":len(image)}
    with zipfile.ZipFile(path) as archive:
        verified_zip_entries(archive,set(caps),caps)
        for name,expected in (("runtime.tar.gz.sha256",manifest),("dependency-inputs.json",expected_input),("image-id.txt",image)):
            require(archive.read(name)==expected, "Dependency archive sidecar differs")
        require(archive.getinfo("runtime.tar.gz").file_size==evidence["archive_size"], "Dependency archive size differs")
        output.mkdir(mode=0o700,exist_ok=False)
        with archive.open("runtime.tar.gz") as src,(output/"runtime.tar.gz").open("xb") as dst:
            shutil.copyfileobj(src,dst)
        require((output/"runtime.tar.gz").stat().st_size==evidence["archive_size"]
                and sha256(output/"runtime.tar.gz")==evidence["archive_sha256"], "Dependency archive bytes differ")
        for name,value in (("runtime.tar.gz.sha256",manifest),("dependency-inputs.json",expected_input),("image-id.txt",image)):
            with (output/name).open("xb") as dst:dst.write(value)


def materialize_dependency_reuse(target, output):
    """At most six prior completed push runs; verified reuse or ordinary build."""
    # Refuse preexisting output; fallback must not overwrite arbitrary state.
    require(output.is_absolute() and output.name=="runtime-export" and not output.exists()
            and not output.is_symlink() and output.parent.is_dir() and not output.parent.is_symlink(),
            "Unsafe dependency reuse output")
    if not dependency_consumer_scope(target):return False
    try:
        require(output.parent.resolve()==Path(os.environ["RUNNER_TEMP"]).resolve(),"Not current runner temporary output")
        observed=dependency_fingerprint(target)
        if not observed.get("eligible"):return False
        tw=git("rev-parse",f"{target}:{WORKFLOW}").decode().strip()
        th=git("rev-parse",f"{target}:{HELPER}").decode().strip()
        require(SHA.fullmatch(tw) and SHA.fullmatch(th), "Current workflow identity differs")
        runs=dependency_api(f"repos/{REPO}/actions/workflows/{DEPENDENCY_WORKFLOW_ID}/runs?branch=main&event=push&status=success&per_page=6")
        rows=runs.get("workflow_runs",[])
        require(isinstance(rows,list) and len(rows)<=6 and len({r.get("id") for r in rows})==len(rows),"Ambiguous prior runs")
    except (ValueError,TypeError,KeyError,AttributeError,IndexError,OSError,subprocess.SubprocessError,UnicodeError):
        return False
    for row in rows:
        try:
            run_id=row["id"]
            if type(run_id) is not int or run_id<=0 or str(run_id)==os.environ["GITHUB_RUN_ID"]:continue
            prefix=f"repos/{REPO}/actions/runs/{run_id}"
            run=dependency_api(prefix)
            # Skip non-producer runs cheaply; no artifact download until both
            # metadata and exact protected job evidence agree.
            artifacts=dependency_api(prefix+"/artifacts?per_page=100")
            if not any(a.get("name")==PRODUCER_ARTIFACT for a in artifacts.get("artifacts",[])):continue
            proof_meta,base_meta=verified_producer_artifacts(run_id,run,dependency_api(prefix+"/jobs?per_page=100&filter=latest"),artifacts)
            source=run["head_sha"]
            compare=dependency_api(f"repos/{REPO}/compare/{source}...{target}")
            require(compare.get("status") in {"ahead","identical"} and compare.get("merge_base_commit",{}).get("sha")==source,
                    "Producer is not current target ancestor")
            subprocess.run(["git","fetch","--no-tags","--depth=1","origin",source],check=True,timeout=30,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            sw=git("rev-parse",f"{source}:{WORKFLOW}").decode().strip();sh=git("rev-parse",f"{source}:{HELPER}").decode().strip()
            source_dependency_inputs(source,observed)
            with tempfile.TemporaryDirectory(prefix="dependency-reuse-",dir=output.parent) as tmp:
                root=Path(tmp);proof=root/"producer.zip";base=root/"base.zip"
                fetch_verified_zip(proof_meta,proof)
                evidence=read_producer_evidence(proof,proof_meta)
                verify_producer_binding(evidence,run,base_meta,observed,sw,sh,tw,th)
                fetch_verified_zip(base_meta,base)
                export=root/"export";extract_verified_dependency_zip(base,base_meta,evidence,observed,export)
                require(not output.exists() and not output.is_symlink(),"Dependency output appeared during selection")
                export.rename(output)
            print(f"Reused dependency-only full-build producer {run_id}, artifact {base_meta['id']}; current verification still required.")
            return True
        except (ValueError,TypeError,KeyError,AttributeError,IndexError,OSError,RuntimeError,zipfile.BadZipFile,subprocess.SubprocessError,UnicodeError,OverflowError):
            # No partial output survives a failed check. Existing exact full
            # build remains the fallback; report only generic safe category.
            require(not output.exists() and not output.is_symlink(),"Dependency output not clean after rejection")
            continue
    return False



def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base")
    parser.add_argument("--target", required=True)
    parser.add_argument("--reuse-run", type=int)
    parser.add_argument("--output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dependency-fingerprint", action="store_true")
    modes.add_argument("--attest-verified-base", action="store_true")
    modes.add_argument("--reuse-dependency-base", action="store_true")
    parser.add_argument("--dependency-export", type=Path)
    parser.add_argument("--image-id")
    parser.add_argument("--archive-sha256")
    parser.add_argument("--image-platform")
    parser.add_argument("--artifact-id")
    parser.add_argument("--artifact-digest")
    args = parser.parse_args()
    require(SHA.fullmatch(args.target) and git("rev-parse", "HEAD").decode().strip() == args.target,
            "Target checkout mismatch")
    if args.reuse_dependency_base:
        require(args.output is not None and args.reuse_run is None, "Dependency base reuse output required")
        reused=materialize_dependency_reuse(args.target,args.output)
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:
            print("dependency_reused="+("true" if reused else "false"),file=f)
        if not reused:print("Dependency reuse unavailable or ineligible; retaining complete full build.")
        return
    if args.dependency_fingerprint:
        require(args.output is not None and args.reuse_run is None, "Dependency fingerprint output required")
        write_exact_json(args.output, dependency_fingerprint(args.target))
        return
    if args.attest_verified_base:
        require(args.output is not None and args.dependency_export is not None
                and args.reuse_run is None and all((args.image_id, args.archive_sha256,
                        args.image_platform, args.artifact_id, args.artifact_digest)),
                "Verified base attestation inputs required")
        evidence = producer_evidence(args.target, args.dependency_export, args.image_id,
                    args.archive_sha256, args.image_platform, args.artifact_id, args.artifact_digest)
        if evidence is not None:write_exact_json(args.output, evidence)
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print("producer_attestation=" + ("true" if evidence is not None else "false"), file=f)
        return
    if args.reuse_run is not None:
        require(args.reuse_run > 0 and args.output is not None, "A verified run and output are required")
        promote(args.reuse_run, args.target, args.output)
        return
    mode = "build"
    # Uncertain or missing comparison always builds, never declares unchanged.
    if args.base:
        try:
            fetch(args.base)
            if compatible(args.base, args.target):
                mode = "unchanged"
        except (ValueError, subprocess.CalledProcessError, UnicodeError):
            pass
    with open(os.environ["GITHUB_OUTPUT"], "a") as f:
        print(f"mode={mode}", file=f)
    print(f"Runtime scope: {mode}")


if __name__ == "__main__":
    main()
