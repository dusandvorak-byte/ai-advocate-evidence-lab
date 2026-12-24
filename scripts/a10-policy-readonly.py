"""Exact already-public A10 copy inspection. No hardening, no private text output."""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"[a-f0-9]{64}")
RUN = re.compile(r"[1-9][0-9]*")
MAX = 32 * 1024 * 1024
# Fixed stage codes only: never print exception text, URLs, credentials or private matches.
STAGES=frozenset(("START","INPUT_CONTEXT","IMMUTABLE_LEDGER","PROOF_RUN_METADATA",
    "PROOF_ARTIFACT_METADATA","PROOF_JOB_STATUS","PROOF_DOWNLOAD","PROOF_BYTES",
    "PROOF_SCOPE","LIVE_ANCHOR_BEFORE","LIVE_PDF_PAIRS","LIVE_ANCHOR_AFTER",
    "EXACT_PAYLOAD_COUNT","OFFLINE_POLICY_SCAN"))
_STAGE="START"
def mark(stage):
    global _STAGE
    if stage not in STAGES:raise ValueError("invalid stage")
    _STAGE=stage
    print("A10 read-only stage: "+stage,flush=True)
def safe_failure(error):
    # Categories contain no error strings, identifiers, private values or URLs.
    kind="validation" if isinstance(error,(ValueError,TypeError,KeyError)) else "other"
    info={"stage":_STAGE,"category":kind}
    if isinstance(error,HTTPError):
        info["category"]="http"
        if type(error.code) is int and 400<=error.code<=599:info["http_status"]=error.code
    elif isinstance(error,(URLError,TimeoutError)):info["category"]="transport"
    elif isinstance(error,subprocess.CalledProcessError):info["category"]="command"
    return info
def req(ok, msg):
    if not ok: raise ValueError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def pairs(rows):
    d={}
    for k,v in rows:
        req(k not in d,"duplicate key")
        d[k]=v
    return d
def read_json(raw): return json.loads(raw, object_pairs_hook=pairs)
def module(name, path):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def scope():
    proof=module("a10_exact",ROOT/"cannainsider3/public-copy-sha-readonly-proof.py")
    raw=(ROOT/proof.SOURCE_PATH).read_bytes()
    return proof,proof.scope(raw)
def inputs():
    e=os.environ
    req(e.get("GITHUB_ACTIONS")=="true" and e.get("GITHUB_REPOSITORY")=="dusandvorak-byte/ai-advocate-evidence-lab"
        and e.get("GITHUB_EVENT_NAME")=="workflow_dispatch" and e.get("GITHUB_REF")=="refs/heads/main"
        and e.get("GITHUB_JOB")=="a10-policy-readonly","wrong protected context")
    req(RUN.fullmatch(e["A10_PROOF_RUN"]) and HEX.fullmatch(e["A10_PROOF_SHA"]),"invalid proof input")
    return Path(e["RUNNER_TEMP"])/"a10-policy-input"
def validate(raw,picks,m,source,run,attempt):
    p=read_json(raw)
    req(p.get("source_sha")==source and p.get("run_id")==run and p.get("run_attempt")==attempt and
        p.get("status")=="a10_readonly_exact_sha_evidence_verified" and p.get("production_authority") is False
        and p.get("private_policy_provenance_receipt_issued") is False and
        p.get("review_ledger_sha256")==m.REVIEW_SHA and p.get("prior_receipt_sha256")==m.PRIOR_RECEIPT_SHA and
        p.get("release")==dict(version=m.PRIOR_VERSION,runtime_revision=m.PRIOR_REV,runtime_snapshot_sha256=m.PRIOR_SNAPSHOT,scope="d1-authoritative")
        and p.get("changed_scope")==dict(canonical=21,api=42,slalom=3) and p.get("document_count")==m.CURRENT_DOCUMENT_COUNT
        and p.get("pdf_writes")==p.get("r2_writes")==0,"A10 proof binding differs")
    rows={r["id"]:r for r in p["records"]}
    req(len(rows)==len(p["records"])==21 and set(rows)==set(picks),"A10 proof coverage differs")
    for k,q in picks.items():
        r=rows[k]
        req(all(r.get(x)==q.get(x) for x in ("id","path","old_sha256","new_sha256","source_original_sha256"))
            and r["verification_status"]==q["public_copy_status"] and r["hosts_verified"]==list(m.HOSTS)
            and r["affected_slalom_rows"]==sorted(q["affected_slalom_rows"])
            and r["private_policy_provenance_re_attestation"]=="PENDING","proof row differs")
    return p
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*a,**kw): return None
def public(host,path,version):
    # Match the already verified canonical Publisher readback identity;
    # keep this preparation proof stricter: no redirects, 32 MiB cap,
    # exact Worker version, and no new retry or credential scope.
    req(host in ("https://cannainsider.eu","https://www.cannainsider.eu")
        and (path=="/api/release" or re.fullmatch(r"/documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+[.]pdf",path)),
        "public GET scope differs")
    url=host+path
    request=Request(url,headers={"Cache-Control":"no-cache",
        "User-Agent":"CannaInsider-public-sync-readback/1.0","Accept-Encoding":"identity"})
    with build_opener(NoRedirect()).open(request,timeout=30) as response:
        req(response.status==200 and response.url==url
            and response.headers.get("X-CannaInsider-Version")==version,"public exact GET differs")
        raw=response.read(MAX+1);req(0<len(raw)<=MAX,"public size invalid");return raw
def prepare():
    mark("INPUT_CONTEXT");d=inputs();mark("IMMUTABLE_LEDGER");m,picks=scope();e=os.environ;run=int(e["A10_PROOF_RUN"])
    def gh(uri): return read_json(subprocess.check_output(["gh","api","repos/"+m.REPO+"/"+uri],timeout=45))
    mark("PROOF_RUN_METADATA");meta=gh("actions/runs/"+str(run));attempt=meta["run_attempt"]
    req(meta["conclusion"]=="success" and meta["event"]=="workflow_dispatch" and meta["head_branch"]=="main"
        and meta["head_repository"]["full_name"]==m.REPO and meta["head_sha"]==e["GITHUB_SHA"]
        and meta["path"]==".github/workflows/cannainsider-publish.yml","wrong proof run")
    name=f"cannainsider-a10-readonly-{run}-{attempt}"
    mark("PROOF_ARTIFACT_METADATA");art=[a for a in gh(f"actions/runs/{run}/artifacts?per_page=100")["artifacts"] if a["name"]==name]
    req(len(art)==1 and not art[0]["expired"],"proof artifact absent")
    mark("PROOF_JOB_STATUS");jobs=gh(f"actions/runs/{run}/jobs?per_page=100")["jobs"]
    req(any(j["name"]=="a10-readonly-review" and j["conclusion"]=="success" for j in jobs),"read-only job not successful")
    mark("PROOF_DOWNLOAD");d.mkdir(mode=0o700)
    subprocess.run(["gh","run","download",str(run),"--repo",m.REPO,"--name",name,"--dir",str(d)],check=True,timeout=60,stdout=subprocess.DEVNULL)
    req(set(x.name for x in d.iterdir())=={"a10-readonly-proof.json"},"unexpected proof artifact")
    mark("PROOF_BYTES");file=d/"a10-readonly-proof.json";req(file.is_file() and not file.is_symlink() and file.stat().st_size<=MAX,"invalid proof file")
    raw=file.read_bytes();req(sha(raw)==e["A10_PROOF_SHA"],"proof SHA differs")
    mark("PROOF_SCOPE");p=validate(raw,picks,m,e["GITHUB_SHA"],run,attempt)
    def anchor():
        for h in m.HOSTS:
            req(read_json(public(h,"/api/release",m.PRIOR_VERSION))==p["release"],"live anchor moved")
    mark("LIVE_ANCHOR_BEFORE");anchor()
    mark("LIVE_PDF_PAIRS")
    for r in picks.values():
        both=[public(h,"/"+r["path"],m.PRIOR_VERSION) for h in m.HOSTS]
        req(both[0]==both[1] and both[0].startswith(b"%PDF-") and sha(both[0])==r["new_sha256"],"public PDF identity differs")
        (d/(r["new_sha256"]+".pdf")).write_bytes(both[0])
    mark("LIVE_ANCHOR_AFTER");anchor()
    mark("EXACT_PAYLOAD_COUNT");req(len(list(d.glob("*.pdf")))==21,"nonunique successor payload")
    print("Exact read-only proof and 21 dual-host PDF payloads verified.")
def checks(f,excluded,digest):
    # Same mandatory checks as existing sliced PDF audit, derivative-only.
    return {
        "excluded_id69_digest_absent":digest!=excluded,
        "pdf_header_prefix_clean":not f["non_whitespace_prefix_before_pdf_header"],
        "pdf_eof_present":f["pdf_eof_present"],
        "pdf_revision_markers_bound":f["pdf_revision_markers_bound"],
        "pdf_single_revision_only":f["pdf_single_revision_only"],
        "qpdf_structurally_valid":f["qpdf_structurally_valid"],
        "pdf_trailing_payload_absent":not f["non_whitespace_suffix_after_pdf_eof"],
        "machine_privacy_not_failed":f["machine_privacy_status"]!="FAIL_PRIVATE_OR_METADATA_CHANNEL",
        "inline_images_absent":f.get("inline_image_stream_count",0)==0,
        "forbidden_identifiers_absent":not f["known_private_identifier_hits"],
        "embedded_files_absent":f["embedded_file_count"]==0,
        "file_attachment_annotations_absent":f["file_attachment_annotation_count"]==0,
        "associated_files_absent":f["associated_file_reference_count"]==0,
        "embedded_file_objects_absent":f["embedded_file_object_count"]==0,
        "suspicious_info_metadata_absent":not f["suspicious_metadata_keys"],
        "xmp_private_or_suspicious_absent":not f["xmp_known_private_identifier_hits"] and not f["xmp_suspicious"],
        "derivative_xmp_removed":not f["xmp_present"],
        "decoded_stream_scan_ok":f["decoded_stream_scan_ok"] is True,
    }
def scan():
    mark("OFFLINE_POLICY_SCAN");d=inputs();m,picks=scope();e=os.environ
    p_raw=(d/"a10-readonly-proof.json").read_bytes()
    req(sha(p_raw)==e["A10_PROOF_SHA"],"proof bytes changed")
    p=read_json(p_raw);validate(p_raw,picks,m,e["GITHUB_SHA"],int(e["A10_PROOF_RUN"]),p["run_attempt"])
    req(set(x.name for x in d.iterdir())=={"a10-readonly-proof.json"}|{r["new_sha256"]+".pdf" for r in picks.values()},"input scope differs")
    sys.path.insert(0,str(ROOT/"scripts"))
    from publication_redaction import verified_private_policy_identity
    identity=verified_private_policy_identity()
    audit=module("audit",ROOT/"scripts/audit-release-evidence-2026-11-13.py")
    image=e["EVIDENCE_LAB_PDF_RUNTIME_IMAGE"];engine=e["EVIDENCE_LAB_RUNTIME_ENGINE_SHA256"]
    req(re.fullmatch(r"ghcr[.]io/dusandvorak-byte/ai-advocate-evidence-lab/pdf-runtime@sha256:[a-f0-9]{64}",image)
        and HEX.fullmatch(engine),"runtime identity invalid")
    rows=[]
    for k,r in picks.items():
        path=d/(r["new_sha256"]+".pdf")
        req(path.is_file() and not path.is_symlink() and sha(path.read_bytes())==r["new_sha256"],"candidate SHA differs")
        try:
            facts=audit.pdf_facts(path)
            check=checks(facts,audit.EXCLUDED_ID69_SHA256,r["new_sha256"])
            status=facts["machine_privacy_status"]
            req(status in ("FAIL_PRIVATE_OR_METADATA_CHANNEL","FLAGGED_FOR_HUMAN_CONTENT_REVIEW","NO_OBVIOUS_HIGH_RISK_PATTERN"),"unknown machine status")
        except Exception:
            # Do not log exceptions that may contain private values.
            check={"scanner_completed":False};status="SCANNER_ERROR"
        req(sha(path.read_bytes())==r["new_sha256"],"PDF mutated during scan")
        rows.append(dict(id=k,new_sha256=r["new_sha256"],checks=check,machine_status=status,
            machine_gate_pass=all(check.values()),human_contextual_review="PENDING",production_authority=False))
    req(verified_private_policy_identity()==identity,"policy identity changed")
    # Hash of existing authenticated policy identity, never disclose its HMAC or policy literals.
    out=dict(status="a10_private_machine_review_completed",production_authority=False,scope=21,
        pinned_proof_sha256=e["A10_PROOF_SHA"],proof_run=int(e["A10_PROOF_RUN"]),proof_attempt=p["run_attempt"],
        review_ledger_sha256=m.REVIEW_SHA,release=p["release"],source_sha=e["GITHUB_SHA"],
        runtime_image=image,engine_sha256=engine,policy_identity_sha256=sha(identity.encode()),
        scanner_sha256=sha((ROOT/"scripts/audit-release-evidence-2026-11-13.py").read_bytes()),
        private_policy_provenance_receipt_issued=False,human_privacy_review_required=True,pdf_writes=0,r2_writes=0,records=rows)
    target=ROOT/"review-artifacts/release-audit-fragments/a10-machine-policy.json"
    with target.open("x") as f: json.dump(out,f,separators=(",",":"));f.write("\n")
    print("Targeted private machine checks completed; all 21 human reviews remain pending.")
if __name__=="__main__":
    try:
        req(len(sys.argv)==2 and sys.argv[1] in ("prepare","scan"),"wrong mode")
        {"prepare":prepare,"scan":scan}[sys.argv[1]]()
    except Exception as error:
        # Fixed stage and category only; never leak exception strings.
        raise SystemExit("A10 read-only verification failed; no authorization issued. "+json.dumps(safe_failure(error),sort_keys=True))
