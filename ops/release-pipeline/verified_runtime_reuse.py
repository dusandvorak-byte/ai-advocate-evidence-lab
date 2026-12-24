"""Reuse only a byte-exact candidate exported by trusted, completed main CI."""
import argparse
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


# Stage 1 only: emit an exact, locally verified dependency-only build identity.
# This is not a cache selector and never authorizes or loads any prior image.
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base")
    parser.add_argument("--target", required=True)
    parser.add_argument("--reuse-run", type=int)
    parser.add_argument("--output", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--dependency-fingerprint", action="store_true")
    modes.add_argument("--attest-verified-base", action="store_true")
    parser.add_argument("--dependency-export", type=Path)
    parser.add_argument("--image-id")
    parser.add_argument("--archive-sha256")
    parser.add_argument("--image-platform")
    parser.add_argument("--artifact-id")
    parser.add_argument("--artifact-digest")
    args = parser.parse_args()
    require(SHA.fullmatch(args.target) and git("rev-parse", "HEAD").decode().strip() == args.target,
            "Target checkout mismatch")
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
