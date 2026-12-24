"""Pure, fail-closed A10 public-copy SHA reconciliation candidate.

No provider access, R2 writes, activation, authorization, workflow dispatch or SQL.
Not wired into live Publisher. The existing authenticated capsule, receipt,
provider and HTTP readers must supply exact verified bytes; a review JSON or
this function alone is never authorization.
"""
import copy
import hashlib
import json
import re

KIND = "public_copy_sha_reconciliation_v1"
REVIEW_SHA = "7eb3079185e45da17412d24b434e709ed30544a7fb3283d281ac76dd2482dd17"
HOSTS = ("https://cannainsider.eu", "https://www.cannainsider.eu")
FROZEN = "69a15a580ad403ad425ac23cf13986e3224a87b5"
BASELINE = "b0063618a8d6501308ea4c5f33f48663d5988b98"
AUDIT_SOURCE = "fb885e281c61c2d6942232f62e06691c356ac8de"
OLD_AUTHORIZATION = "283c7e57742008a7140003a3dfff625de2e9b048"
HISTORICAL_AUDIT = 49285275606
HISTORICAL_TRANSPORT = 49290121179
HEX = re.compile(r"[0-9a-f]{64}")
COMMIT = re.compile(r"[0-9a-f]{40}")
VERSION = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
ID = re.compile(r"doc-[a-zA-Z0-9_-]+")
PATH = re.compile(r"documents/[A-Za-z0-9._/-]+\.pdf")

def req(value, message):
    if not value:
        raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git_blob(raw):
    return hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()

def unique(pairs):
    out = {}
    for key, value in pairs:
        req(key not in out, "duplicate JSON key")
        out[key] = value
    return out

def load(raw):
    req(isinstance(raw, bytes) and 0 < len(raw) <= 32*1024*1024, "invalid proof/snapshot bytes")
    return json.loads(raw, object_pairs_hook=unique)

def idx(rows, field, label):
    req(isinstance(rows, list) and all(isinstance(row, dict) for row in rows), "invalid "+label)
    req(all(isinstance(row.get(field), str) and row[field] for row in rows), "invalid "+label+" id")
    out = {row[field]:row for row in rows}
    req(len(out)==len(rows), "duplicate "+label+" id")
    return out

def exact_review(ledger_raw):
    req(sha(ledger_raw)==REVIEW_SHA, "A10 immutable scope changed")
    ledger = load(ledger_raw)
    req(ledger.get("schema")=="a10-public-copy-metadata-reconciliation-review-v1"
        and ledger.get("production_authorized") is False, "not the review-only ledger")
    picks = idx(ledger["records"], "id", "review")
    req(len(picks)==21 and sum(len(r["affected_slalom_rows"]) for r in picks.values())==3, "A10 scope count")
    for key, row in picks.items():
        p = row["path"]
        req(ID.fullmatch(key) and PATH.fullmatch(p) and all(x not in ("", ".", "..") for x in p.split("/"))
            and HEX.fullmatch(row["old_sha256"]) and HEX.fullmatch(row["new_sha256"])
            and row["old_sha256"]!=row["new_sha256"]
            and COMMIT.fullmatch(row["historical_frozen_git_blob_sha1"])
            and COMMIT.fullmatch(row["audited_git_blob_sha1"])
            and row["historical_frozen_commit"]==FROZEN and row["audited_baseline_commit"]==BASELINE
            and row["publish"] is False
            and row["status"]=="PROPOSED_METADATA_RECONCILIATION_OWNER_GATE_REQUIRED", "invalid review row")
    req(len({r["path"] for r in picks.values()})==21 and len({r["new_sha256"] for r in picks.values()})==21, "duplicate path or successor SHA")
    return ledger, picks

def expected_pairs(picks):
    return sorted([{"id":r["id"], "pdf":r["path"], "prior_public_sha256":r["old_sha256"],
                    "successor_public_sha256":r["new_sha256"], "source_original_sha256":r.get("source_original_sha256"),
                    "old_blob":r["historical_frozen_git_blob_sha1"], "new_blob":r["audited_git_blob_sha1"],
                    "slalom_ids":sorted(r["affected_slalom_rows"])} for r in picks.values()], key=lambda r:r["id"])

def validate_protected_receipt(receipt_raw, authenticated_receipt_sha, authenticated_new_authorization, protected_evidence_raw, context, picks):
    """Receipt hash and authorization MUST come from existing protected verifier,
    not from this review packet, a caller-provided boolean, or matching HTTP data.
    Historical authorizer explicitly excluded A10 archive repairs.
    """
    req(isinstance(authenticated_receipt_sha,str) and HEX.fullmatch(authenticated_receipt_sha)
        and isinstance(receipt_raw,bytes) and sha(receipt_raw)==authenticated_receipt_sha,
        "missing exact protected A10 provenance receipt")
    req(isinstance(authenticated_new_authorization,str) and COMMIT.fullmatch(authenticated_new_authorization)
        and authenticated_new_authorization != OLD_AUTHORIZATION, "new exact A10 authorization required")
    r = load(receipt_raw)
    exact = {"schema":KIND, "authorization_commit":authenticated_new_authorization,
             "review_ledger_sha256":REVIEW_SHA, "prior_revision":context["revision"],
             "prior_worker_version":context["worker_version"], "prior_snapshot_sha256":context["snapshot_sha256"],
             "historical_audit_run":HISTORICAL_AUDIT, "historical_transport_run":HISTORICAL_TRANSPORT,
             "historical_authorization_commit":OLD_AUTHORIZATION, "historical_audit_source":AUDIT_SOURCE,
             "historical_transport_commit":BASELINE, "historical_authorization_excludes_this_repair":True,
             "pairs":expected_pairs(picks)}
    req(set(r)==set(exact)|{"protected_provenance_evidence_sha256"} and all(r[k]==v for k,v in exact.items()),
        "protected A10 receipt scope/current predecessor differs")
    req(isinstance(protected_evidence_raw,bytes) and len(protected_evidence_raw)>0
        and r["protected_provenance_evidence_sha256"]==sha(protected_evidence_raw),
        "missing protected provenance evidence identity")
    return r

def plan(ledger_raw, *, receipt_raw, authenticated_receipt_sha, authenticated_new_authorization, protected_evidence_raw,
         context, canonical_raw, slalom_raw, git_registry_raw, public, old_git, new_git, pdf_observations):
    """Return exact new canonical, Slalom and unified projections and prior/new digest ledger.

    context = exact existing authenticated prior pointer, no stale review anchor.
    public[host] = (version, release_object, canonical_bytes, api_bytes, slalom_bytes).
    old_git/new_git keyed by id = (exact Git commit, path, raw PDF bytes).
    pdf_observations[(host,id)] = (status, final_URL, worker_version, raw PDF bytes).
    HTTP fetch adapter must independently verify provider headers and never
    follow a redirect outside exact URL; this pure function performs no fetch.
    """
    ledger, picks = exact_review(ledger_raw)
    req(set(context)=={"revision","worker_version","snapshot_sha256"} and COMMIT.fullmatch(context["revision"])
        and isinstance(context["worker_version"],str) and VERSION.fullmatch(context["worker_version"])
        and HEX.fullmatch(context["snapshot_sha256"]), "invalid protected predecessor identity")
    req(sha(canonical_raw+b"\0"+slalom_raw)==context["snapshot_sha256"], "raw D1 snapshot mismatch")
    proof = validate_protected_receipt(receipt_raw, authenticated_receipt_sha, authenticated_new_authorization, protected_evidence_raw, context, picks)
    req(set(public)==set(HOSTS),"both exact public hosts required")
    first = next(iter(public.values()))
    for host in HOSTS:
        version, release, pc, pa, ps = public[host]
        req(version==context["worker_version"] and release=={"version":version,"runtime_revision":context["revision"],
            "runtime_snapshot_sha256":context["snapshot_sha256"],"scope":"d1-authoritative"}
            and (pc,pa,ps)==first[2:],"mixed public predecessor")
    rawc, raws = load(canonical_raw), load(slalom_raw)
    canonical, api, slalom = (load(b) for b in first[2:])
    # The reviewed Git registry is pinned independently from live GET.
    req(sha(git_registry_raw)==ledger["bindings"]["current_git_registry_sha256"], "reviewed Git registry bytes changed")
    git = load(git_registry_raw)
    RC,C,A,G = (idx(x["documents"],"id","registry") for x in (rawc,canonical,api,git))
    RS,S = (idx(x["rows"],"id","Slalom") for x in (raws,slalom))
    req(set(RC)==set(C)==set(A) and set(picks)<=set(RC) and api["counts"]["total"]==len(RC),
        "raw/public/API coverage changed")
    for key,r in RC.items():
        p=r.get("public",{}); cp=C[key].get("public",{}); a=A[key]; path=p.get("pdf")
        req(p.get("sha256")==cp.get("sha256")==a.get("registry_sha256")
            and path==cp.get("pdf") and a.get("pdf")==("/"+path if path else None)
            and a.get("sha256")== (p.get("sha256") if path else None), "prior public identity mismatch")
    expected = {(host,key) for host in HOSTS for key in picks}
    req(set(pdf_observations)==expected and set(old_git)==set(new_git)==set(picks), "missing or extra exact PDF evidence")
    for key,r in picks.items():
        p=RC[key]["public"]; cp=C[key]["public"]; gp=G[key]["public"]; path=r["path"];old=r["old_sha256"];new=r["new_sha256"]
        req(p==cp and p.get("pdf")==path and p.get("sha256")==old
            and p.get("verification_status")==r["public_copy_status"]
            and p.get("source_original_sha256")==r.get("source_original_sha256")
            and {**p,"sha256":new}==gp, "wrong old/new or original provenance")
        req(sum(d.get("public",{}).get("pdf")==path for d in RC.values())==1
            and not any(k!=key and d.get("public",{}).get("sha256")==new for k,d in RC.items()), "duplicate path or successor SHA")
        for evidence,commit,digest,blob in ((old_git,FROZEN,old,r["historical_frozen_git_blob_sha1"]),
                                                (new_git,BASELINE,new,r["audited_git_blob_sha1"])):
            ec,ep,body=evidence[key]
            req(ec==commit and ep==path and isinstance(body,bytes) and body.startswith(b"%PDF-")
                and sha(body)==digest and git_blob(body)==blob,"Git PDF evidence not exact")
        for host in HOSTS:
            status,url,version,body=pdf_observations[(host,key)]
            req(type(status) is int and status==200 and url==host+"/"+path and version==context["worker_version"]
                and isinstance(body,bytes) and body.startswith(b"%PDF-") and sha(body)==new, "live PDF not exact reviewed successor")
        matching=sorted(k for k,v in S.items() if v["document_id"]==key)
        rawmatching=sorted(k for k,v in RS.items() if v["document_id"]==key)
        req(matching==rawmatching==sorted(r["affected_slalom_rows"]), "Slalom exact scope differs")
        for sid in matching:
            req(S[sid]["pdf"]==RS[sid]["pdf"]==path and S[sid]["pdf_sha256"]==RS[sid]["pdf_sha256"]==old,
                "Slalom prior bytes differ")
    # Full row metadata is preserved; only SHA fields specified above are changed.
    nc,ns,na,npc,nps=map(copy.deepcopy,(rawc,raws,api,canonical,slalom))
    ni,si,ai,pi,psi=(idx(x[key],"id","target") for x,key in ((nc,"documents"),(ns,"rows"),(na,"documents"),(npc,"documents"),(nps,"rows")))
    for key,r in picks.items():
        new=r["new_sha256"]
        ni[key]["public"]["sha256"]=pi[key]["public"]["sha256"]=new
        ai[key]["sha256"]=ai[key]["registry_sha256"]=new
        for sid in r["affected_slalom_rows"]:si[sid]["pdf_sha256"]=psi[sid]["pdf_sha256"]=new
    return {"schema":KIND,"canonical":nc,"slalom":ns,"public_canonical":npc,"public_registry":na,"public_slalom":nps,
            "receipt_sha256":authenticated_receipt_sha,"provenance_pairs":proof["pairs"],
            "pdf_write_count":0,"r2_write_count":0,"production_activated":False}
