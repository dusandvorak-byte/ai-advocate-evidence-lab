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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base")
    parser.add_argument("--target", required=True)
    parser.add_argument("--reuse-run", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    require(SHA.fullmatch(args.target) and git("rev-parse", "HEAD").decode().strip() == args.target,
            "Target checkout mismatch")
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
