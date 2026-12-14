"""Archive-repair lane. Exact replacements only; never authorizes publication.

The input supplement and PDF are already independently reviewed PUBLIC bytes.
The authenticated existing production scanner and final release gates still run.
Private candidates must never enter a public Git branch.
"""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import re
import sys
import subprocess

BATCH = re.compile(r"project-memory/documents-2026-supplement-repair-[a-zA-Z0-9-]+\.json")
PATH = re.compile(r"documents/(?:[A-Za-z0-9_-]+/)+[A-Za-z0-9_-]+\.pdf")
HEX = re.compile(r"[a-f0-9]{64}")
ID = re.compile(r"doc-[a-z0-9-]+")
RECEIPT = re.compile(r"https://github\.com/dusandvorak-byte/ai-advocate-evidence-lab/(?:issues|pull)/[1-9][0-9]*#issuecomment-[1-9][0-9]*")
FIELDS = frozenset({"id","path","old_sha256","new_sha256","source_original_sha256",
                    "size","pages","fidelity","owner_approval","independent_review"})
# Existing special-purpose generators and exact releases retain their validators.
# No generic override of specialized provenance, attachments, or related PDFs.
SPECIAL_PUBLIC = frozenset({"source_text","source_sha256","public_copy_manifest",
    "fidelity_class","fidelity_note","public_derivative_page_count","redacted_original_sha256",
    "approved_prior_public_sha256","response_pdf","response_sha256",
    "sha256_provenance","sha256_provenance_status"})
NOTE_ORIGINAL = "Public PDF restored from verified source; byte-identical with archived original."
NOTE_REDACTED = "Public PDF restored from independently reviewed targeted privacy copy; not byte-identical with archived original."

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def validate_receipt(r):
    require(isinstance(r,dict) and set(r)==FIELDS,"repair receipt shape")
    require(isinstance(r["id"],str) and ID.fullmatch(r["id"]) and
            isinstance(r["path"],str) and PATH.fullmatch(r["path"]),"repair identity")
    require(all(isinstance(r[k],str) and HEX.fullmatch(r[k]) for k in
                ("old_sha256","new_sha256","source_original_sha256")),"repair digests")
    require(r["old_sha256"]!=r["new_sha256"] and r["old_sha256"]!=r["source_original_sha256"],
            "repair must replace a non-original public copy")
    require(type(r["size"]) is int and 0<r["size"]<=64*1024*1024 and
            type(r["pages"]) is int and 0<r["pages"]<=10000,"repair size/page count")
    require(r["fidelity"] in ("byte_identical","targeted_redaction") and
            (r["fidelity"]=="byte_identical")== (r["new_sha256"]==r["source_original_sha256"]),
            "repair fidelity mismatch")
    require(all(isinstance(r[k],str) and RECEIPT.fullmatch(r[k]) for k in
                ("owner_approval","independent_review")) and
            r["owner_approval"]!=r["independent_review"],"two separate review references required")
    return r

def review_identity(r):
    # A canonical, digest-only statement. The two comment authors must have
    # actually reviewed these precise bytes, not a document name or category.
    fields={k:r[k] for k in sorted(FIELDS-{"owner_approval","independent_review"})}
    return sha(json.dumps(fields,sort_keys=True,separators=(",",":")).encode())

def verify_reviews(r,api):
    validate_receipt(r)
    roles=(("owner_approval","APPROVED_ARCHIVE_REPAIR_V1"),
           ("independent_review","REVIEWED_ARCHIVE_REPAIR_V1"))
    authors=[]
    for field,marker in roles:
        url=r[field]
        number,comment=re.search(r"/(?:issues|pull)/(\d+)#issuecomment-(\d+)$",url).groups()
        record=api("issues/comments/"+comment)
        require(record.get("id")==int(comment) and record.get("html_url")==url and
                record.get("issue_url")=="https://api.github.com/repos/dusandvorak-byte/ai-advocate-evidence-lab/issues/"+number,
                "review reference identity mismatch")
        author=(record.get("user") or {}).get("login")
        require(isinstance(author,str) and author,"missing review author")
        if field=="owner_approval":
            require(author=="dusandvorak-byte" and record.get("author_association")=="OWNER",
                    "owner approval author mismatch")
        else:
            require(author!="dusandvorak-byte" and
                    (record.get("author_association") in ("OWNER","MEMBER","COLLABORATOR") or
                     author=="chatgpt-codex-connector[bot]"),"independent reviewer identity mismatch")
        # A normal code-review receipt is NOT approval of sensitive PDF bytes.
        # The exact content-review attestation must be authored separately.
        require(marker+" "+review_identity(r) in (record.get("body") or "").splitlines(),
                "exact review attestation missing")
        authors.append(author)
    require(authors[0]!=authors[1],"review not independent")

def patch_for(old,r):
    validate_receipt(r)
    p=old.get("public") or {}
    require(old.get("id")==r["id"] and old.get("release_excluded") is not True and
            p.get("pdf")==r["path"] and p.get("sha256")==r["old_sha256"] and
            p.get("source_original_sha256")==r["source_original_sha256"],"stale or foreign repair")
    require(not (SPECIAL_PUBLIC & set(p)),"specialized source requires separately reviewed recovery")
    if r["fidelity"]=="byte_identical":
        require(p.get("source_original_size_bytes") in (None,r["size"]) and
                p.get("source_original_page_count") in (None,r["pages"]),"original size/page identity mismatch")
    history=deepcopy(p.get("repair_history",[]))
    require(isinstance(history,list),"repair history shape")
    if history:
        require(history[-1].get("new_sha256")==r["old_sha256"],"broken repair history")
    history.append(deepcopy(r))
    patch={"id":r["id"],"public":{
        "pdf":r["path"],"sha256":r["new_sha256"],"source_original_sha256":r["source_original_sha256"],
        "source_public_size_bytes":r["size"],"source_public_page_count":r["pages"],
        "verification_status":"verified_byte_identical_original" if r["fidelity"]=="byte_identical" else "published",
        "public_copy_note":NOTE_ORIGINAL if r["fidelity"]=="byte_identical" else NOTE_REDACTED,
        "approval_receipt":r["owner_approval"],"repair_history":history}}
    # Prior status/provenance of the public copy must not be presented as the
    # status of the replacement. Original source identity is not rewritten.
    for key in ("sha256_provenance","sha256_provenance_status"):
        if key in p:
            patch["public"][key]=None
    if isinstance(old.get("justice_slalom"),dict) and "public_sha256" in old["justice_slalom"]:
        js=deepcopy(old["justice_slalom"])
        require(js["public_sha256"] in (None,r["old_sha256"]),"stale filing PDF link")
        js["public_sha256"]=r["new_sha256"]
        patch["justice_slalom"]=js
    new=apply_patch(old,patch)
    # Detect unmodelled digest references in the document outside the explicit
    # public version history. Fail closed instead of guessing at their meaning.
    check=deepcopy(new)
    check["public"].pop("repair_history",None)
    require(r["old_sha256"] not in json.dumps(check,sort_keys=True),"unmodelled previous digest reference")
    return patch

def apply_patch(old,patch):
    result=deepcopy(old)
    result["public"].update(deepcopy(patch["public"]))
    if "justice_slalom" in patch:
        result["justice_slalom"]=deepcopy(patch["justice_slalom"])
    return result

def validate_batch(data,before,historic,protected):
    require(isinstance(data,dict) and set(data)=={"schema_version","publication_lane","documents","repairs"} and
            data["schema_version"]==1 and data["publication_lane"]=="archive_repair","repair batch shape")
    receipts=data["repairs"];docs=data["documents"]
    require(isinstance(receipts,list) and isinstance(docs,list) and 0<len(receipts)==len(docs)<=50,"repair batch size")
    byid={d["id"]:d for d in before["documents"]}
    require(len(byid)==len(before["documents"]),"duplicate baseline IDs")
    ids=set();paths=set();digests=set();out={}
    for r,patch in zip(receipts,docs):
        validate_receipt(r)
        key,rel=r["id"],r["path"]
        require(key in byid and key not in protected and rel not in protected and
                key not in ids and rel not in paths and r["new_sha256"] not in digests,"protected, absent or duplicate repair")
        require(historic.get(rel)==r["old_sha256"] and
                sum(v==r["old_sha256"] for v in historic.values())==1 and
                r["new_sha256"] not in historic.values(),"historical path/digest collision")
        require(sum((d.get("public") or {}).get("pdf")==rel for d in byid.values())==1,"PDF ownership collision")
        expected=patch_for(byid[key],r)
        require(patch==expected,"repair patch exceeds authorized fields or differs from prior state")
        out[key]=apply_patch(byid[key],expected)
        ids.add(key);paths.add(rel);digests.add(r["new_sha256"])
    return out

def update_hardening(report,receipts):
    result=deepcopy(report)
    for r in receipts:
        found=[x for x in result["documents"] if x.get("public_path")==r["path"] or x.get("id")==r["id"]]
        require(all(x.get("public_path")==r["path"] and x.get("id")==r["id"] and
                    x.get("registered") is True and x.get("output_sha256")==r["old_sha256"] for x in found),
                "historical hardening ownership mismatch")
        result["documents"]=[x for x in result["documents"] if x not in found]
    rows=result["documents"]
    result.update(derivative_count=len(rows),
        changed_derivative_count=sum(bool(x["changed"]) for x in rows),
        registered_hardened_count=sum(bool(x["registered"] and x["changed"]) for x in rows),
        unregistered_hardened_count=sum(bool(not x["registered"] and x["changed"]) for x in rows),
        text_fallback_count=sum(bool(x.get("text_fallback")) for x in rows))
    return result

def verify_recovery_safe(root,git=None):
    """Generic reconstruction is unavailable after the first archive repair.

    Full main history detects even deleted receipts. The published branch
    independently detects repairs retained in production after source history
    changes. Any missing evidence is a hard failure, not an empty inventory.
    No unreviewed repair may enter a generic recovery build.
    """
    root=Path(root)
    if git is None:
        def git(*args):
            return subprocess.check_output(["git","-C",str(root),*args],timeout=120)
    require(git("rev-parse","--is-shallow-repository").strip()==b"false",
            "recovery requires complete source history")
    require(not git("log","--full-history","--format=%H","HEAD","--",
                    ":(glob)project-memory/documents-2026-supplement-repair-*.json").strip(),
            "archive repair history requires dedicated reviewed recovery")
    manifest=json.loads((root/"project-memory/document-sources.json").read_bytes())
    require(not any(BATCH.fullmatch(x["path"]) for x in manifest["sources"]),
            "recovery cannot admit repairs")
    require(not list((root/"project-memory").glob("documents-2026-supplement-repair-*.json")),
            "recovery cannot admit unlisted repair receipts")
    # Read the actual current published branch, not a local stale registry.
    git("fetch","--no-tags",
        "https://github.com/dusandvorak-byte/ai-advocate-evidence-lab.git",
        "refs/heads/gh-pages")
    prior=json.loads(git("show","FETCH_HEAD:data/documents-2026.json"))
    require(isinstance(prior.get("documents"),list) and prior["documents"],
            "missing published recovery baseline")
    require(not any("repair_history" in (d.get("public") or {}) for d in prior["documents"]),
            "published archive repair requires dedicated reviewed recovery")

def verify_active(root):
    """Terminal read-only guard for incremental AND recovery builds.
    A historical generator is never allowed to silently replace a repaired PDF.
    """
    root=Path(root)
    manifest=json.loads((root/"project-memory/document-sources.json").read_bytes())
    registry=json.loads((root/"project-memory/documents-2026.json").read_bytes())
    byid={d["id"]:d for d in registry["documents"]}
    require(len(byid)==len(registry["documents"]),"duplicate registry IDs")
    latest={};chains={}
    for source in manifest["sources"]:
        rel=source["path"]
        if not BATCH.fullmatch(rel):continue
        data=json.loads((root/rel).read_bytes())
        require(set(data)=={"schema_version","publication_lane","documents","repairs"} and
                data["schema_version"]==1 and data["publication_lane"]=="archive_repair" and
                source["role"]=="batch" and len(data["documents"])==len(data["repairs"])>0,
                "invalid retained repair supplement")
        ids=set()
        for r,patch in zip(data["repairs"],data["documents"]):
            validate_receipt(r)
            key=r["id"]
            require(key not in ids and patch.get("id")==key,"duplicate retained repair")
            ids.add(key)
            if key in latest:
                prior=latest[key][0]
                require(prior["path"]==r["path"] and prior["new_sha256"]==r["old_sha256"] and
                        prior["source_original_sha256"]==r["source_original_sha256"],"repair chain changed")
            chains.setdefault(key,[]).append(r)
            require(patch.get("public",{}).get("repair_history")==chains[key],"repair chain receipt mismatch")
            latest[key]=(r,patch)
    for key,(r,patch) in latest.items():
        doc=byid.get(key,{})
        require(doc.get("release_excluded") is not True and
                all(doc.get("public",{}).get(k)==v for k,v in patch["public"].items()) and
                ("justice_slalom" not in patch or doc.get("justice_slalom")==patch["justice_slalom"]),
                "retained repair metadata changed")
        target=root/"web"/r["path"]
        require(target.is_file() and not target.is_symlink() and
                target.stat().st_size==r["size"] and sha(target.read_bytes())==r["new_sha256"],
                "retained repair bytes changed")
    return len(latest)

if __name__=="__main__":
    root=Path(__file__).resolve().parents[1]
    if sys.argv[1:]==["--verify-recovery-safe"]:
        verify_recovery_safe(root)
        print("Generic recovery has no archive repair history")
    elif sys.argv[1:]==["--verify-active"]:
        print("Retained archive repairs verified:",verify_active(root))
    else:
        raise SystemExit("Use --verify-active or --verify-recovery-safe; not a publication command.")

