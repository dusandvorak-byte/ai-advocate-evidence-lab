"""Public-only capsule and cold-start reconciliation primitives.

Callers must obtain the authorization from a trusted protected release source,
not from an arbitrary capsule producer. This module never authorizes privacy
by itself, reads private Drive data, uploads objects or deploys a Worker.
"""
import datetime
import hashlib
import json
import re
import unicodedata

SHA = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
VERSION = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
ID = re.compile(r"doc-[a-z0-9-]+")
PATH = re.compile(r"documents/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+[.]pdf")
WEB_PATH = re.compile(r"(?:(?:live\-dockets\.js|explorer/app\.mjs|explorer/case\-cards\.mjs|explorer/curated\-labels\.mjs|explorer/document\-evidence\.mjs|explorer/index\.html|explorer/registry\.mjs|explorer/spisovna\.css|explorer/thematic\.mjs)|index[.]html|en[.]html|news-feed[.]js|kc/index[.]html|(?:zpravy|news)/[A-Za-z0-9_.-]+[.]html)")
V9_COVER_PATH="assets/editorial/charta-77-redakcni-ilustrace.webp"
REVIEWED_CATALOG_PATH="data/institutions.json"
REVIEWED_A35_PATH="auto-translate.js"
REVIEWED_HOME_LAYOUT_PATH="home-layout.css"
REVIEWED_SITE_SEARCH_PATH="site-search.js"
V9_COVER_INVENTORY=frozenset(('en.html', 'explorer/app.mjs', 'explorer/case-cards.mjs', 'explorer/curated-labels.mjs', 'explorer/document-evidence.mjs', 'explorer/index.html', 'explorer/registry.mjs', 'explorer/spisovna.css', 'explorer/thematic.mjs', 'index.html', 'live-dockets.js', 'news/15122026-014.html', 'news/index.html', 'zpravy/15122026-014.html', 'zpravy/index.html')+(V9_COVER_PATH,))
V9_EXACT_EXTENSION_INVENTORIES=tuple(V9_COVER_INVENTORY|addition for addition in
   (set(),{REVIEWED_CATALOG_PATH},{REVIEWED_A35_PATH},{REVIEWED_CATALOG_PATH,REVIEWED_A35_PATH},{REVIEWED_CATALOG_PATH,REVIEWED_A35_PATH,REVIEWED_HOME_LAYOUT_PATH},{REVIEWED_CATALOG_PATH,REVIEWED_A35_PATH,REVIEWED_HOME_LAYOUT_PATH,REVIEWED_SITE_SEARCH_PATH}))

ARTIFACT_SHA = re.compile(r"[0-9a-f]{64}")
SCOPE = "publish-cannainsider-capsule"
ISSUE_DATE=re.compile(r"\d{4}-\d{2}-\d{2}")
INSTITUTION_ID=re.compile(r"(?:CZ|EU)-[A-Z0-9]+(?:-[A-Z0-9]+)*")
RECIPIENT_FILING_TYPES={"user_submission","appeal","alliance_submission"}
DATE_SOURCE_PATH=".release/cannainsider-source/date-corrections.json"
# One owner-reviewed evidence ledger, not caller-supplied arbitrary date assertions.
DATE_REVIEW_SHA256="055de3a00f4ac74c714861c5faafe2e6dc2ff94887242a029ee075399b314465"


def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def unique(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, "duplicate JSON key")
        out[key] = value
    return out

def parse(raw):
    require(isinstance(raw, bytes) and 0 < len(raw) <= 256 * 1024,
            "invalid public contract size")
    return json.loads(raw, object_pairs_hook=unique)

def matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def exact_keys(obj, keys):
    require(isinstance(obj, dict) and set(obj) == set(keys),
            "unexpected contract fields")

def date_ledger_from_inventory(raw,cap):
    require("date_corrections" in cap and cap.get("documents")==[],"not a typed date inventory")
    inventory=parse(raw)
    exact_keys(inventory,{"schema_version","date_corrections","publication_review_json"})
    require(type(inventory["schema_version"]) is int and inventory["schema_version"]==1
            and inventory["date_corrections"]==cap["date_corrections"]
            and isinstance(inventory["publication_review_json"],str),"date source inventory differs")
    ledger=inventory["publication_review_json"].encode()
    require(digest(ledger)==DATE_REVIEW_SHA256==cap["date_corrections"]["publication_review_sha256"],
            "date ledger does not match the reviewed protected digest")
    return ledger

def approved_date_push(repo,before,after):
    """Read-only classification of exact date proof source and authorization
    commits. Never permits files, PDFs, registry, scripts, or publication."""
    import subprocess
    def git(*args):
        return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL,timeout=15)
    def paths(base,head):
        return git("diff","--name-only","--no-renames","-z",base,head).split(b"\0")[:-1]
    def blob(ref,path):
        entry=git("ls-tree","-z",ref,"--",path)
        require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+b"\0",entry),"date proof path not exact regular blob")
        return git("show",ref+":"+path)
    def source(ref):
        inventory=parse(blob(ref,DATE_SOURCE_PATH))
        cap={"documents":[],"date_corrections":inventory["date_corrections"]}
        ledger=date_ledger_from_inventory(blob(ref,DATE_SOURCE_PATH),cap)
        require(cap["date_corrections"]==date_correction_module().reviewed_corrections(ledger),
                "date source inventory differs from exact reviewed proof")
        return ledger
    try:
        if not (matches(COMMIT,before) and matches(COMMIT,after) and git("rev-parse",after+"^1").strip()==before.encode()):return False
        changed=paths(before,after)
        if changed==[DATE_SOURCE_PATH.encode()]:
            source(after);return True
        auth_path=".release/cannainsider-capsule-authorization.json"
        cap_path=".release/cannainsider-public-capsule.json"
        if len(changed)!=2 or set(changed)!={auth_path.encode(),cap_path.encode()}:return False
        source_parent=git("rev-parse",before+"^1").strip().decode()
        if paths(source_parent,before)!=[DATE_SOURCE_PATH.encode()]:return False
        cap=verify_capsule(blob(after,cap_path),blob(after,auth_path),date_ledger_raw=source(before))
        return cap.get("source_sha")==before and "date_corrections" in cap
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
        return False

def date_correction_module():
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location("publisher_date_correction",Path(__file__).with_name("publisher_date_correction.py"))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def relation_correction_module():
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location("publisher_relation_correction",Path(__file__).with_name("publisher_relation_correction.py"))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def verify_relation_review_capsule(raw, ledger_raw, receipt_raw):
    """Explicit local review entry. Never substitute for verify_capsule in a workflow."""
    cap=parse(raw)
    relation_correction_module().validate_preview_capsule(cap,ledger_raw,receipt_raw)
    return cap


PUBLIC_COPY_SHA_RECONCILIATION = "public_copy_sha_reconciliation_v1"
PUBLIC_COPY_SHA_READY20 = "public_copy_sha_reconciliation_20_v1"
PUBLIC_COPY_SHA_RECONCILIATION_WORKER = "public_copy_sha_reconciliation_worker_20_v1"

def public_copy_sha_reconciliation_module():
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location("publisher_public_copy_sha_reconciliation",Path(__file__).with_name("publisher_public_copy_sha_reconciliation.py"))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

def verify_public_copy_sha_review_capsule(raw, trusted_authorization, *, reviewed_ledger_raw,
                                           protected_receipt_raw, authenticated_authorization_commit,
                                           protected_evidence_raw, context):
    """Review-only A10 verifier. Not accepted by the active verify_capsule.
    The existing protected authorization/receipt/provider readers must supply
    exact authenticated bytes. No GitHub, provider, R2 or activation access.
    """
    cap=parse(raw);auth=parse(trusted_authorization)
    exact_keys(cap,{"schema_version","source_sha","prior_release_sha","prior_worker_version",
                    "documents",PUBLIC_COPY_SHA_RECONCILIATION})
    exact_keys(auth,{"schema_version","authorization_scope","authorized","authorized_target_sha","capsule_sha256"})
    require(type(cap["schema_version"]) is int and cap["schema_version"]==1
            and type(auth["schema_version"]) is int and auth["schema_version"]==1
            and auth["authorization_scope"]==SCOPE and auth["authorized"] is True
            and auth["authorized_target_sha"]==cap["source_sha"]
            and auth["capsule_sha256"]==digest(raw),"review capsule is not exactly authorized")
    require(cap["documents"]==[] and matches(COMMIT,cap["source_sha"])
            and cap["prior_release_sha"]==context["revision"]
            and cap["prior_worker_version"]==context["worker_version"]
            and matches(COMMIT,authenticated_authorization_commit),"A10 anchor or exclusive lane differs")
    review=cap[PUBLIC_COPY_SHA_RECONCILIATION]
    exact_keys(review,{"review_ledger_sha256","protected_provenance_receipt_sha256"})
    module=public_copy_sha_reconciliation_module()
    require(review["review_ledger_sha256"]==digest(reviewed_ledger_raw)==module.REVIEW_SHA
            and matches(SHA,review["protected_provenance_receipt_sha256"]),
            "A10 immutable ledger/receipt digest differs")
    ledger,picks=module.exact_review(reviewed_ledger_raw)
    module.validate_protected_receipt(protected_receipt_raw,review["protected_provenance_receipt_sha256"],
        authenticated_authorization_commit,protected_evidence_raw,context,picks)
    return cap


A11_COMBINED_METADATA = "a11_combined_metadata_v1"

# Independent HTML-only correction; never enter generic append/recipient/date
# or A11's exact previous reviewed transaction.
HTML19_METADATA = "public_html_metadata_19_v1"

def verify_html19_capsule(raw, trusted_authorization, *, reviewed_ledger_raw, protected_review_raw):
    import publisher_html_metadata as module
    require(module.KIND==HTML19_METADATA,"HTML19 typed contract differs")
    return module.verify_capsule(raw,trusted_authorization,reviewed_ledger_raw,protected_review_raw,scope=SCOPE)


def verify_a11_capsule(raw, trusted_authorization):
    """Exclusive protected A11 lane; generic verify_capsule still refuses.
    This checks contract identity only. Existing protected producer retrieval
    and a fresh exact D1+public capture MUST verify every nested digest before
    an inactive upload or write. No caller-supplied records or paths.
    """
    cap,auth=parse(raw),parse(trusted_authorization)
    exact_keys(cap,{"schema_version","source_sha","prior_release_sha","prior_worker_version","documents",A11_COMBINED_METADATA})
    exact_keys(auth,{"schema_version","authorization_scope","authorized","authorized_target_sha","capsule_sha256"})
    require(type(cap["schema_version"]) is int and cap["schema_version"]==1 and cap["documents"]==[]
         and matches(COMMIT,cap["source_sha"]) and matches(COMMIT,cap["prior_release_sha"]) and matches(VERSION,cap["prior_worker_version"])
         and type(auth["schema_version"]) is int and auth["schema_version"]==1 and auth["authorization_scope"]==SCOPE
         and auth["authorized"] is True and auth["authorized_target_sha"]==cap["source_sha"] and auth["capsule_sha256"]==digest(raw),
         "A11 exact owner authorization missing")
    scope=cap[A11_COMBINED_METADATA]
    hashes={"review_ledger_sha256","protected_review_sha256","prior_receipt_sha256","prior_snapshot_sha256",
            "target_snapshot_sha256","prior_manifest_sha256","target_manifest_sha256","prior_module_sha256",
            "prior_overlay_sha256","target_overlay_sha256","target_public_slalom_sha256","target_overlay_descriptor_sha256","target_runtime_module_sha256"}
    commits={"prior_builder_sha","target_builder_sha","base_code_commit"}
    numbers={"protected_review_run","prior_receipt_run"}
    exact_keys(scope,hashes|commits|numbers|{"web_assets"})
    require(all(matches(SHA,scope[k]) for k in hashes) and all(matches(COMMIT,scope[k]) for k in commits)
        and all(type(scope[k]) is int and scope[k]>0 for k in numbers)
        and scope["target_builder_sha"]==cap["source_sha"]
        and scope["prior_builder_sha"]!=scope["target_builder_sha"]
        and scope["prior_snapshot_sha256"]!=scope["target_snapshot_sha256"]
        and scope["prior_manifest_sha256"]!=scope["target_manifest_sha256"]
        and scope["prior_overlay_sha256"]!=scope["target_overlay_sha256"]
        and scope["review_ledger_sha256"]==relation_correction_module().A11_COMBINED_SHA,
        "A11 scope identity differs")
    web=scope["web_assets"]
    exact_keys(web,{"source_sha","audit_run","artifact_sha256","paths"})
    require(matches(COMMIT,web["source_sha"]) and type(web["audit_run"]) is int and web["audit_run"]>0
        and matches(SHA,web["artifact_sha256"]) and isinstance(web["paths"],list) and len(web["paths"])==19
        and web["paths"]==sorted(V9_COVER_INVENTORY|{REVIEWED_CATALOG_PATH,REVIEWED_A35_PATH,REVIEWED_HOME_LAYOUT_PATH}),
        "A11 exact audited editorial inventory differs")
    return cap

def verify_capsule(raw, trusted_authorization, *, date_ledger_raw=None):
    """Validate exact public capsule against independently authenticated bytes."""
    c = parse(raw)
    a = parse(trusted_authorization)
    base={"schema_version", "source_sha", "prior_release_sha", "prior_worker_version", "documents"}
    require(set(c) in (base, base|{"web_assets"}, base|{"recipient_corrections"},base|{"date_corrections"},base|{"archive_restoration_v1"}), "unexpected contract fields")
    exact_keys(a, ("schema_version", "authorization_scope", "authorized",
                   "authorized_target_sha", "capsule_sha256"))
    require(type(c["schema_version"]) is int and c["schema_version"] == 1
            and type(a["schema_version"]) is int and a["schema_version"] == 1
            and a["authorization_scope"] == SCOPE and a["authorized"] is True
            and a["capsule_sha256"] == digest(raw)
            and a["authorized_target_sha"] == c["source_sha"],
            "capsule is not exactly authorized")
    require(matches(COMMIT, c["source_sha"])
            and matches(COMMIT, c["prior_release_sha"])
            and matches(VERSION, c["prior_worker_version"]), "invalid anchor")
    web=c.get("web_assets")
    if web is not None:
        exact_keys(web, ("source_sha","audit_run","artifact_sha256","paths"))
        require(matches(COMMIT,web["source_sha"]) and type(web["audit_run"]) is int and web["audit_run"]>0
                and matches(ARTIFACT_SHA,web["artifact_sha256"])
                and isinstance(web["paths"],list) and 0 < len(web["paths"]) <= 20
                and len(set(web["paths"]))==len(web["paths"])
                and all(matches(WEB_PATH,p) or p in (V9_COVER_PATH,REVIEWED_CATALOG_PATH,REVIEWED_A35_PATH,REVIEWED_HOME_LAYOUT_PATH,REVIEWED_SITE_SEARCH_PATH) for p in web["paths"])
                and (not {V9_COVER_PATH,REVIEWED_CATALOG_PATH,REVIEWED_A35_PATH,REVIEWED_HOME_LAYOUT_PATH,REVIEWED_SITE_SEARCH_PATH}.intersection(web["paths"])
                     or (set(web["paths"]) in V9_EXACT_EXTENSION_INVENTORIES and c["documents"]==[])),
                "invalid audited web asset anchor")
    docs = c["documents"]
    if "date_corrections" in c:
        require(docs==[] and isinstance(date_ledger_raw,bytes) and digest(date_ledger_raw)==DATE_REVIEW_SHA256,
                "date correction requires independently authenticated ledger and exclusive metadata lane")
        expected=date_correction_module().reviewed_corrections(date_ledger_raw)
        require(0<len(expected["corrections"])<=30 and c["date_corrections"]==expected,
                "date metadata differs from exact reviewed proofs")
        return c
    require(date_ledger_raw is None,"date ledger cannot enter another Publisher lane")
    if "archive_restoration_v1" in c:
        require(docs==[],"archive restoration cannot append or change metadata")
        return verify_archive_restoration(c)
    if "recipient_corrections" in c:
        require(docs==[], "recipient correction cannot append documents or web assets")
        validate_recipient_corrections(c["recipient_corrections"])
        return c
    require(isinstance(docs, list) and len(docs) <= 50 and (docs or web is not None), "invalid batch")
    ids, paths, hashes = set(), set(), set()
    for d in docs:
        exact_keys(d, ("id", "pdf", "sha256", "size"))
        require(matches(ID, d["id"]) and matches(PATH, d["pdf"])
                and matches(SHA, d["sha256"]) and type(d["size"]) is int
                and 0 < d["size"] <= 64 * 1024 * 1024, "invalid public PDF identity")
        require(d["id"] not in ids and d["pdf"] not in paths
                and d["sha256"] not in hashes, "duplicate public identity")
        ids.add(d["id"]); paths.add(d["pdf"]); hashes.add(d["sha256"])
    return c

def verify_archive_restoration(c):
    import importlib.util
    from pathlib import Path
    spec=importlib.util.spec_from_file_location("archive_restoration_contract",Path(__file__).resolve().parents[2]/"cannainsider3/restoration_contract.py")
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    require(module.validate_manifest(c),"missing exact restoration intent")
    return c

def by_id(registry):
    rows = registry["documents"]
    out = {}
    for row in rows:
        key = row["id"]
        require(matches(ID, key) and key not in out, "invalid registry identity")
        out[key] = row
    return out

def public_identity(row):
    p = row.get("public") or {}
    return {"id": row["id"], "pdf": p.get("pdf"), "sha256": p.get("sha256"),
            "size": p.get("source_public_size_bytes")}

# Exact protected six-filing, eleven-recipient review; legacy one-primary rows remain unchanged.
REVIEWED_MULTI_RECIPIENT_SHA256 = "b6f6a8486574b355f1d6ca64aff279de03b4c2254754935ae4a7c5d09e1d96f5"
REVIEWED_MULTI_CATALOG_SHA256 = "041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65"

def multi_recipient_review(changes):
    return any(isinstance(row, dict) and "recipients" in row for row in changes)

# Exact source-reviewed three-record party repair, one addressee attested by owner.
# This code is not an authorization; the existing protected capsule and receipt gates still apply.
REVIEWED_PARTY_CORRECTION_SHA256 = "c9104932de268fbc60a7847ad212de7af47015a1b8617b3728960f538db3f2a4"

def party_review(changes):
    return isinstance(changes,list) and len(changes)==3 and digest(json.dumps(
        changes,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False
    ).encode("utf-8"))==REVIEWED_PARTY_CORRECTION_SHA256


# CH-02: exact successor of the already published five-recipient correction.
# The old authorization and digest cannot authorize this different ledger.
REVIEWED_PARTY_REFERENCE_SHA256 = "20a37e387cfdd34b29c200a2e3ba6e6aa2ac3b60bfb34d351f526fa937e01727"
REVIEWED_PARTY_REFERENCE_PRIOR_RECIPIENTS_SHA256 = "0b1994ef7e153b3e8eb05c9dbfe00e6cd0c5b37944b84987626d983d2115decc"


def party_reference_review(changes):
    return isinstance(changes,list) and len(changes)==1 and digest(json.dumps(
        changes,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False
    ).encode("utf-8"))==REVIEWED_PARTY_REFERENCE_SHA256


def apply_reviewed_party_reference(row,patch,known_institutions):
    pv=row.get("public") or {}; slalom=row.get("justice_slalom")
    require(row["id"]==patch["id"] and row.get("issue_date")==patch["issue_date"]
            and pv.get("pdf")==patch["pdf"][1:] and pv.get("sha256")==patch["sha256"]
            and row.get("release_excluded") is not True
            and re.match(r"^published(?:;|$)",pv.get("verification_status") or "")
            and row.get("submission_side")=="outgoing_from_user_or_alliance"
            and row.get("document_type") in RECIPIENT_FILING_TYPES
            and isinstance(slalom,dict) and not row.get("recipients")
            and isinstance(slalom.get("recipients"),list)
            and all(r["institution_id"] in known_institutions for r in patch["recipients"]),
            "party reference correction source identity differs")
    prior=slalom["recipients"]
    require(digest(json.dumps(prior,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8"))
            ==REVIEWED_PARTY_REFERENCE_PRIOR_RECIPIENTS_SHA256,
            "party reference correction predecessor differs or already applied")
    return {**row,"justice_slalom":{**slalom,"recipients":patch["recipients"]}}


def correction_recipients(row):
    return row["recipients"] if "recipients" in row else [row["recipient"]] if "recipient" in row else []


def apply_reviewed_party_row(row,patch,known_institutions):
    p=row.get("public") or {}
    require(row["id"]==patch["id"] and row.get("issue_date")==patch["issue_date"]
            and p.get("pdf")==patch["pdf"][1:] and p.get("sha256")==patch["sha256"]
            and row.get("release_excluded") is not True
            and re.match(r"^published(?:;|$)",p.get("verification_status") or ""),
            "party review source identity differs")
    update={}
    for field in ("author_cs","author_en","recipient_id"):
        if field in patch:
            require(row.get(field) in (None,"",patch[field]),"party review would overwrite established metadata")
            if field=="recipient_id":
                require(row.get("submission_side")=="incoming_from_state_or_public_institution"
                        and patch[field] in known_institutions,"invalid incoming addressee")
            else:
                require(row.get("submission_side")=="outgoing_from_user_or_alliance","invalid outgoing author")
            update[field]=patch[field]
    if "recipients" in patch:
        slalom=row.get("justice_slalom",{})
        require(row.get("submission_side")=="outgoing_from_user_or_alliance"
            and row.get("document_type") in RECIPIENT_FILING_TYPES
            and isinstance(slalom,dict) and not slalom.get("recipients") and not row.get("recipients")
            and len(patch["recipients"])==5
            and all(r["institution_id"] in known_institutions for r in patch["recipients"]),
            "party review was not an unassigned eligible five-addressee record")
        update["justice_slalom"]={**slalom,"recipients":patch["recipients"]}
    return {**row,**update}


REVIEWED_COPY_NOTE_SHA256 = "059cff490f1d191f37478154d88ec1508b17e17fb4ee10b5cfad4573036e5c62"

def copy_note_review(changes):
    return isinstance(changes,list) and len(changes)==11 and digest(json.dumps(
        changes,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False
    ).encode("utf-8"))==REVIEWED_COPY_NOTE_SHA256

def apply_reviewed_copy_note(row,patch,known_institutions):
    pv=row.get("public") or {}
    require(row["id"]==patch["id"] and row.get("issue_date")==patch["issue_date"]
            and pv.get("pdf")==patch["pdf"][1:] and pv.get("sha256")==patch["sha256"]
            and pv.get("source_original_sha256")==patch["source_original_sha256"]
            and pv.get("public_copy_note")==patch["prior_public_copy_note"]
            and row.get("release_excluded") is not True
            and re.match(r"^published(?:;|$)",pv.get("verification_status") or ""),
            "copy note correction source identity differs")
    return {**row,"public":{**pv,"public_copy_note":patch["public_copy_note"]}}

def validate_recipient_corrections(changes):
    require(isinstance(changes, list) and 1 <= len(changes) <= 30,
            "invalid recipient correction count")
    if party_review(changes) or party_reference_review(changes) or copy_note_review(changes):
        return {r["id"] for r in changes}
    reviewed = multi_recipient_review(changes)
    if reviewed:
        exact = json.dumps(changes, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        require(len(changes) == 6 and digest(exact) == REVIEWED_MULTI_RECIPIENT_SHA256,
                "multi-recipient corrections differ from the exact reviewed ledger")
    ids=set()
    for correction in changes:
        exact_keys(correction, ("id","issue_date","pdf","sha256","recipients" if reviewed else "recipient"))
        key=correction["id"]; day=correction["issue_date"]; pdf=correction["pdf"]
        require(matches(ID,key) and key not in ids and matches(ISSUE_DATE,day)
                and isinstance(pdf,str) and pdf.startswith("/") and matches(PATH,pdf[1:])
                and all(part not in (".","..") for part in pdf.split("/"))
                and matches(SHA,correction["sha256"]), "invalid recipient correction identity")
        try:
            require(datetime.date.fromisoformat(day).isoformat()==day, "invalid issue date")
        except ValueError as exc:
            raise ValueError("invalid recipient correction issue date") from exc
        recipients=correction_recipients(correction)
        require(isinstance(recipients,list) and 1<=len(recipients)<=3,
                "invalid confirmed recipient count")
        seen=set()
        for order,r in enumerate(recipients):
            roles=("primary",) if order==0 else ("copy","simultaneous")
            require(isinstance(r,dict) and set(r) in ({"institution_id","role"},{"institution_id","role","reference"})
                    and matches(INSTITUTION_ID,r["institution_id"]) and r["role"] in roles
                    and r["institution_id"] not in seen, "invalid confirmed recipient")
            seen.add(r["institution_id"])
            if "reference" in r:
                ref=r["reference"]
                require(isinstance(ref,str) and 0<len(ref)<=120 and ref.strip()==ref
                        and not any(unicodedata.category(ch).startswith("C") for ch in ref), "invalid confirmed reference")
        ids.add(key)
    return ids


def verify_recipient_correction(capsule, prior, target, known_institutions):
    """Match only first verified primary recipient additions on pinned existing rows."""
    require(isinstance(capsule,dict) and "recipient_corrections" in capsule
            and capsule.get("documents")==[] and "web_assets" not in capsule,
            "recipient correction requires its own transaction")
    changes=capsule["recipient_corrections"]; ids=validate_recipient_corrections(changes)
    old=by_id(prior); new=by_id(target)
    require(not ids-set(old) and list(old)==list(new)
            and {k:v for k,v in prior.items() if k!="documents"}==
                {k:v for k,v in target.items() if k!="documents"},
            "recipient correction changed registry structure or identifiers")
    patches={row["id"]:row for row in changes}
    exact_party=party_review(changes)
    exact_reference=party_reference_review(changes)
    exact_copy=copy_note_review(changes)
    for key, row in old.items():
        updated=row
        if key in patches and exact_copy:
            updated=apply_reviewed_copy_note(row,patches[key],known_institutions)
        elif key in patches and exact_party:
            updated=apply_reviewed_party_row(row,patches[key],known_institutions)
        elif key in patches and exact_reference:
            updated=apply_reviewed_party_reference(row,patches[key],known_institutions)
        elif key in patches:
            patch=patches[key]; pv=row.get("public") or {}; proposed=correction_recipients(patch)
            require(row.get("submission_side")=="outgoing_from_user_or_alliance"
                    and row.get("document_type") in RECIPIENT_FILING_TYPES and row.get("release_excluded") is not True
                    and row.get("issue_date")==patch["issue_date"] and pv.get("pdf")==patch["pdf"][1:]
                    and pv.get("sha256")==patch["sha256"]
                    and isinstance(pv.get("verification_status"),str)
                    and re.match(r"^published(?:;|$)",pv["verification_status"])
                    and all(r["institution_id"] in known_institutions for r in proposed),
                    "recipient correction does not reference an eligible existing public filing")
            slalom=row.get("justice_slalom",{})
            require(("recipients" not in row or row["recipients"]==[]) and isinstance(slalom,dict)
                    and ("recipients" not in slalom or slalom["recipients"]==[]),
                    "existing recipients are not an eligible correction")
            updated={**row,"justice_slalom":{**slalom,"recipients":proposed}}
        require(new[key]==updated, "unauthorized canonical recipient delta")
    return "recipient_metadata_only"


def recipient_corrected_registry(capsule, prior, known_institutions):
    """Build from this specific predecessor, never substitute a different snapshot."""
    require(isinstance(capsule,dict) and "recipient_corrections" in capsule,"missing recipient correction")
    validate_recipient_corrections(capsule["recipient_corrections"])
    if party_review(capsule["recipient_corrections"]) or party_reference_review(capsule["recipient_corrections"]) or copy_note_review(capsule["recipient_corrections"]):
        apply=(apply_reviewed_copy_note if copy_note_review(capsule["recipient_corrections"]) else apply_reviewed_party_reference if party_reference_review(capsule["recipient_corrections"]) else apply_reviewed_party_row)
        patches={row["id"]:row for row in capsule["recipient_corrections"]}
        target={**prior,"documents":[apply(row,patches[row["id"]],known_institutions)
            if row["id"] in patches else row for row in prior["documents"]]}
        verify_recipient_correction(capsule,prior,target,known_institutions)
        return target
    patches={row["id"]:correction_recipients(row) for row in capsule["recipient_corrections"]}
    documents=[]
    for row in prior["documents"]:
        receiver=patches.get(row["id"])
        if receiver is None:
            documents.append(row)
        else:
            slalom=row.get("justice_slalom",{})
            require(isinstance(slalom,dict),"invalid predecessor Slalom metadata")
            documents.append({**row,"justice_slalom":{**slalom,"recipients":receiver}})
    target={**prior,"documents":documents}
    verify_recipient_correction(capsule,prior,target,known_institutions)
    return target


def metadata_changes(capsule):
    require(A11_COMBINED_METADATA not in capsule,"A11 exact metadata cannot enter generic correction lane")
    require(HTML19_METADATA not in capsule,"HTML19 exact metadata cannot enter generic correction lane")
    require("relation_corrections" not in capsule,"relation metadata review has no production authority")
    require(not {PUBLIC_COPY_SHA_RECONCILIATION,PUBLIC_COPY_SHA_READY20,PUBLIC_COPY_SHA_RECONCILIATION_WORKER}.intersection(capsule),"A10 metadata review has no production authority in generic correction lane")
    if "date_corrections" in capsule:
        require("recipient_corrections" not in capsule and capsule.get("documents")==[] and "web_assets" not in capsule,
                "mixed date correction transaction")
        return capsule["date_corrections"]["corrections"]
    return capsule["recipient_corrections"]

def metadata_corrected_registry(capsule, prior, known_institutions):
    require(A11_COMBINED_METADATA not in capsule,"A11 exact metadata cannot enter generic correction lane")
    require(HTML19_METADATA not in capsule,"HTML19 exact metadata cannot enter generic correction lane")
    require("relation_corrections" not in capsule,"relation metadata review has no production authority")
    require(not {PUBLIC_COPY_SHA_RECONCILIATION,PUBLIC_COPY_SHA_READY20,PUBLIC_COPY_SHA_RECONCILIATION_WORKER}.intersection(capsule),"A10 metadata review has no production authority in generic correction lane")
    if "date_corrections" in capsule:return date_correction_module().corrected_registry(capsule,prior)
    return recipient_corrected_registry(capsule,prior,known_institutions)

def verify_metadata_correction(capsule, prior, target, known_institutions):
    require(A11_COMBINED_METADATA not in capsule,"A11 exact metadata cannot enter generic correction lane")
    require(HTML19_METADATA not in capsule,"HTML19 exact metadata cannot enter generic correction lane")
    require("relation_corrections" not in capsule,"relation metadata review has no production authority")
    require(not {PUBLIC_COPY_SHA_RECONCILIATION,PUBLIC_COPY_SHA_READY20,PUBLIC_COPY_SHA_RECONCILIATION_WORKER}.intersection(capsule),"A10 metadata review has no production authority in generic correction lane")
    if "date_corrections" in capsule:
        date_correction_module().verify_exact_delta(capsule,prior,target)
        return "date_metadata_only"
    return verify_recipient_correction(capsule,prior,target,known_institutions)

def verify_append(capsule, prior, target):
    """No historical PDF download: compare exact rows and authorized delta."""
    require(not {"recipient_corrections","date_corrections","relation_corrections",PUBLIC_COPY_SHA_RECONCILIATION,PUBLIC_COPY_SHA_READY20,PUBLIC_COPY_SHA_RECONCILIATION_WORKER,A11_COMBINED_METADATA,HTML19_METADATA}.intersection(capsule), "metadata correction cannot enter the append lane")
    require("archive_restoration_v1" not in capsule,"archive restoration cannot enter the append lane")
    old, new = by_id(prior), by_id(target)
    expected = {d["id"]: d for d in capsule["documents"]}
    require(set(old) <= set(new) and all(new[k] == v for k, v in old.items()),
            "historical registry changed")
    delta = set(new) - set(old)
    if not delta:
        require(set(expected) <= set(old)
                and all(public_identity(old[k]) == d for k, d in expected.items()),
                "empty delta does not match the authorized batch")
        return "nothing_new"
    require(delta == set(expected), "unexpected append delta")
    prior_paths = {public_identity(r)["pdf"] for r in old.values()}
    prior_hashes = {public_identity(r)["sha256"] for r in old.values()}
    for key, d in expected.items():
        row = new[key]; p = row.get("public") or {}
        # A fresh append cannot already possess its own production readback.
        # Historical rows were compared unchanged above, so their proof persists.
        proof_fields={"publication_verified_at","publication_verified_date","publication_verification"}
        require(not (proof_fields&set(row) or proof_fields&set(p)),
                "new append cannot claim an already-verified publication readback")
        require(public_identity(row) == d
                and p.get("verification_status") == "published"
                and isinstance(p.get("approval_receipt"), str)
                and p["approval_receipt"].strip()
                and all(isinstance(row.get(k), str) and row[k].strip()
                        for k in ("user_title", "title_en"))
                and d["pdf"] not in prior_paths and d["sha256"] not in prior_hashes
                and not row.get("release_excluded") and not p.get("repair_history"),
                "unapproved or colliding public record")
    return "append"

def verify_pdf(d, root_alias, web_alias):
    require(isinstance(root_alias, bytes) and root_alias.startswith(b"%PDF-")
            and root_alias == web_alias and len(root_alias) == d["size"]
            and digest(root_alias) == d["sha256"], "public PDF aliases differ")

def binding_shape(rows):
    require(isinstance(rows, list) and rows, "missing provider bindings")
    shape = {}
    for row in rows:
        name, kind = row.get("name"), row.get("type")
        require(isinstance(name, str) and name and isinstance(kind, str)
                and kind and name not in shape, "invalid provider binding")
        shape[name] = kind
    return shape

def verify_bindings(expected, live):
    require(binding_shape(expected) == binding_shape(live),
            "production binding names or types changed")

def cold_start_anchor(capsule, active, public_version, prior_receipt):
    """Call only with a trusted prior receipt and freshly fetched live data."""
    old = capsule["prior_worker_version"]
    require(matches(VERSION, old) and active == public_version == old
            and prior_receipt.get("status") == "live_readback_verified"
            and prior_receipt.get("target_sha") == capsule["prior_release_sha"]
            and prior_receipt.get("runtime_version") == old,
            "live production or prior receipt does not match rollback anchor")
    return old

def reconcile_interrupted(old, new, active, readback, rollback, rollback_readback):
    """Reconcile an authenticated attempt, never blindly deploy again.

    All callbacks must address the exact expected provider/hosts. Rollback
    must also enforce the single-writer rule and provider-side current-version
    guard. An ambiguous result raises instead of claiming a terminal state.
    """
    require(matches(VERSION, old) and matches(VERSION, new) and old != new,
            "invalid attempt versions")
    current = active()
    if current == old:
        require(rollback_readback(old) is True and active() == old,
                "previous version not verified")
        return "previous_version_verified"
    require(current == new, "another deployment is active; do not overwrite")
    try:
        require(readback(new) is True and active() == new, "new readback failed")
        return "published"
    except Exception:
        require(active() == new, "another deployment is active; do not overwrite")
        rollback(old)
        require(active() == old and rollback_readback(old) is True
                and active() == old, "rollback not verified")
        return "deployment_failed_rolled_back"

# The durable attempt contains public identifiers only; never provider
# metadata, config contents, original documents or private Drive identifiers.
ATTEMPT_FIELDS = ("schema_version", "source_sha", "target_sha", "prior_release_sha",
                  "authorization_sha", "capsule_sha256", "manifest_sha256",
                  "config_sha256", "prior_version", "new_version")

def make_attempt(capsule, target, authorization_sha, capsule_bytes,
                 manifest_bytes, config_bytes, new):
    record = {"schema_version": 1, "source_sha": capsule["source_sha"],
              "target_sha": target, "prior_release_sha": capsule["prior_release_sha"],
              "authorization_sha": authorization_sha,
              "capsule_sha256": digest(capsule_bytes),
              "manifest_sha256": digest(manifest_bytes),
              "config_sha256": digest(config_bytes),
              "prior_version": capsule["prior_worker_version"], "new_version": new}
    validate_attempt(record)
    return record

def validate_attempt(record):
    exact_keys(record, ATTEMPT_FIELDS)
    require(type(record["schema_version"]) is int and record["schema_version"] == 1,
            "invalid attempt schema")
    require(all(matches(COMMIT, record[k]) for k in
                ("source_sha", "target_sha", "prior_release_sha", "authorization_sha"))
            and all(matches(SHA, record[k]) for k in
                    ("capsule_sha256", "manifest_sha256", "config_sha256"))
            and all(matches(VERSION, record[k]) for k in ("prior_version", "new_version"))
            and record["prior_version"] != record["new_version"], "invalid attempt identity")
    return record

def attempt_bytes(record):
    validate_attempt(record)
    return (json.dumps(record, sort_keys=True, separators=(",", ":"))+"\n").encode()

def verify_durable_attempt(raw, expected):
    """Bytes must come from the trusted artifact API, not a local success flag."""
    record = validate_attempt(parse(raw))
    require(raw == attempt_bytes(expected) and record == expected,
            "durable attempt differs from expected transaction")
    return record

def run_durable_activation(expected, read_durable, active, deploy,
                           readback, rollback_readback, guard, transaction,
                           recovery=False):
    """Require remote readback of exact attempt before switching traffic.

    Recovery never repeats a deployment; when state is ambiguous, stop.
    The existing transaction supplies bounded provider propagation/rollback.
    """
    record = verify_durable_attempt(read_durable(), expected)
    old, new = record["prior_version"], record["new_version"]
    guard()
    current = active()
    if recovery or current == new:
        return reconcile_interrupted(old, new, active, readback, deploy,
                                     rollback_readback)
    require(current == old, "another version is active; do not overwrite")
    return transaction(active, deploy, readback, rollback_readback, guard, old, new)
