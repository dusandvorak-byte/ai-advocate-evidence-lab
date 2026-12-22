"""Non-authorizing A/B on pinned, already published PDF bytes only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import urllib.parse
import urllib.request

import run_isolated_pdf_preflight as runtime

HOSTS = {"cannainsider.eu", "www.cannainsider.eu"}
SAMPLES = (
    ("OUT-02", "/documents/2026-12-14/2026-12-14-msp-stav-ctyr-spz.pdf",
     "452baecae1ee4a05648113c7b8423e1e987a64f91391ae070aa98ae090ab34b6", 17388, 2),
    ("OUT-03", "/documents/2026-12-13/2026-12-13-ms-praha-9-a-84-2026-odstraneni-vady.pdf",
     "b97852b47eb0a192aa78dfc7f7d38cee6a170c3904f6ed98524957df04a13641", 229274, 2),
    ("OUT-07", "/documents/2026-12-13/2026-12-13-mk-doplneni-podnetu-67010-2026.pdf",
     "d069e10370f62367dbd3cde73fb73fb6b4478cb9cf97204844b6144c88023844", 215033, 3),
    ("OUT-09", "/documents/2026-12-10/2026-12-10-nss-10-as-210-2026-doplneni-kasacni-stiznosti.pdf",
     "c01ac6de36ecbbea7aa6f638b507641a4233626e4a477b84e5c1e48251bf9b7f", 187544, 6),
)
FIELDS = ("schema", "status", "candidate_sha256", "candidate_size_bytes", "pages", "text_pages",
          "qpdf_backend", "policy_sha256", "decoded_streams", "metadata_streams", "decoded_bytes",
          "revision_profile", "navigation", "document_id", "source_revision_id", "policy_authenticated",
          "publication_authorized", "published", "contextual_review_required")
INVENTORY = r"""
import hashlib, importlib.metadata as md, importlib.util, json, re, shutil, subprocess, sysconfig
from pathlib import Path
def hashes(files):
    out = {}
    for p in sorted(set(files)):
        with p.open('rb') as f:
            out[str(p)] = hashlib.file_digest(f, 'sha256').hexdigest()
    return out
fmt = '${db:Status-Abbrev}\t${binary:Package}\t${Version}\t${source:Package}\t${source:Version}\n'
rows = subprocess.check_output(['dpkg-query', '-W', '-f='+fmt], text=True, timeout=8)
installed = [line.split('\t')[1:] for line in rows.splitlines() if line.startswith('ii ')]
assert installed and not any(re.match(r'^(libpoppler|poppler-utils|mupdf-tools|libqpdf29)', row[0]) for row in installed)
distributions = list(md.distributions())
python_packages = {d.metadata['Name']: d.version for d in distributions}
pylibs = [Path(d.locate_file(f)).resolve() for d in distributions for f in (d.files or ())
          if re.search(r'\.so(?:\.|$)', f.name) and Path(d.locate_file(f)).is_file()]
qpdf = Path('/opt/cannainsider-qpdf')
assert any('/pymupdf/' in str(p) for p in pylibs) and (qpdf/'bin/qpdf').is_file()
libs = [p for p in (qpdf/'lib').iterdir() if p.is_file() and not p.is_symlink()]
linkage = json.loads(subprocess.check_output(
    ['/usr/local/bin/python', '-IB', '/runtime-candidate/verify_qpdf_linkage.py'],
    text=True, timeout=22))
assert linkage['gnutls_linked'] is False

installer_absent = (all(importlib.util.find_spec(x) is None for x in ('pip', 'ensurepip'))
                    and all(shutil.which(x) is None for x in ('pip', 'pip3', 'pip3.12'))
                    and not any(x.lower() == 'pip' for x in python_packages))
fixture_package_files_absent = (
    all(importlib.util.find_spec(x) is None for x in ('PIL', 'reportlab'))
    and not {'pillow', 'reportlab'} & {x.lower() for x in python_packages}
    and all(not (Path(sysconfig.get_path('platlib')) / x).exists()
            for x in ('PIL', 'pillow.libs', 'reportlab')))
print(json.dumps({'os_package_columns': ['binary','version','source','source_version'],
      'os_packages': installed,
      'python_packages': python_packages,
      'bundled_native_hashes': hashes([qpdf/'bin/qpdf',*libs,*pylibs]),
      'runtime_installer_absent': installer_absent,
      'fixture_package_files_absent': fixture_package_files_absent,
      'qpdf_linkage': linkage,
      'excluded_parsers_absent': all(not Path('/usr/bin/'+x).exists()
          for x in ('pdfinfo','pdftotext','pdfdetach','mutool'))}, sort_keys=True))
"""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def download(path, expected, size):
    errors = []
    for host in sorted(HOSTS):
        url = "https://" + host + path
        try:
            opener = urllib.request.build_opener(NoRedirect())
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with opener.open(req, timeout=12) as res:
                runtime.require(res.status == 200 and res.geturl() == url
                                and res.headers.get_content_type() == "application/pdf",
                                "unexpected public PDF response")
                raw = res.read(size + 1)
            runtime.require(len(raw) == size and raw.startswith(b"%PDF-")
                            and hashlib.sha256(raw).hexdigest() == expected,
                            "public PDF byte identity differs")
            return raw
        except (OSError, RuntimeError) as err:
            errors.append(type(err).__name__)
    raise RuntimeError("pinned public sample unavailable: " + ",".join(errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-image", required=True)
    parser.add_argument("--candidate-image", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for image in (args.base_image, args.candidate_image):
        runtime.require(bool(re.fullmatch(r"sha256:[a-f0-9]{64}", image)), "expected exact local image ID")
    inventory = json.loads(runtime.checked([
        "run", "--rm", "--pull=never", "--init", "--read-only", "--network", "none",
        "--user", "65534:65534", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--memory", str(runtime.MEMORY), "--memory-swap", str(runtime.MEMORY),
        "--cpus", "1", "--pids-limit", str(runtime.PIDS), "--entrypoint", "python",
        args.candidate_image, "-IBc", INVENTORY], timeout=30))
    runtime.require(inventory["excluded_parsers_absent"] is True, "excluded parser still installed")
    runtime.require(inventory["runtime_installer_absent"] is True, "package installer still executable")
    runtime.require(inventory["fixture_package_files_absent"] is True, "fixture-only Python packages still installed")
    root = Path(__file__).parent
    inspector = root / "private_pdf_preflight.py"
    policy = root / "private-pdf-policy.json"
    module_sha, policy_sha = [runtime.digest(p.read_bytes()) for p in (inspector, policy)]
    results = []
    with tempfile.TemporaryDirectory(prefix="public-inspector-ab-") as work:
        for label, path, sha, size, pages in SAMPLES:
            pdf = Path(work) / "sample.pdf"
            intake = Path(work) / "intake.json"
            pdf.write_bytes(download(path, sha, size))
            intake.write_text(json.dumps({
                "schema": "cannainsider-private-cloud-intake-v1", "status": "intake_bytes_verified",
                "materialized_bytes_verified": True, "connector_snapshot_match": True,
                "candidate": {"sha256": sha, "size_bytes": size, "revision_id": "PUBLIC-PINNED-CI"},
                "document_id": label, "declared_page_count": pages,
            }), encoding="utf-8")
            results_for_sample = []
            for reduced, image in ((False, args.base_image), (True, args.candidate_image)):
                raw = runtime.run_isolated(image, inspector, pdf, intake, policy, module_sha, sha,
                                           policy_sha, 45, development_local_image=True,
                                           development_without_poppler=reduced)
                results_for_sample.append(json.loads(raw))
            left, right = results_for_sample
            different = [x for x in FIELDS if left.get(x) != right.get(x)]
            runtime.require(not different, label + ": comparison differs in " + ",".join(different))
            runtime.require(runtime.digest(pdf.read_bytes()) == sha, label + ": public bytes changed")
            results.append({"sample": label, "sha256": sha, "pages": pages,
                            "text_pages": right["text_pages"], "comparable_results_match": True})
    evidence = {"schema": "cannainsider-public-ab-native-inventory-v1",
                "run_id": os.getenv("GITHUB_RUN_ID"), "tested_commit": os.getenv("GITHUB_SHA"),
                "base_image_id": args.base_image, "candidate_image_id": args.candidate_image,
                "modules_sha256": module_sha, "policy_sha256": policy_sha,
                "public_samples": results, "native_inventory": inventory,
                "used_private_inputs": False, "runtime_ready": False, "publication_authorized": False}
    args.output.write_text(json.dumps(evidence, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({k:v for k,v in evidence.items() if k != "native_inventory"}, sort_keys=True))


if __name__ == "__main__":
    main()
