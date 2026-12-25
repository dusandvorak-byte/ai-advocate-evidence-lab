"""Narrow, side-effect-free adapters for the existing serialized Publisher.

The protected workflow must bind the supplied prior receipt, auth/capsule, exact
provider reads and both HTTP transports. This module does not send requests.
"""
import hashlib
import json

HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
ALIASES=("data/documents-2026.json","web/data/documents-2026.json")

def req(value,message):
    if not value: raise ValueError(message)

def sha(b):return hashlib.sha256(b).hexdigest()

def encode(o):return json.dumps(o,ensure_ascii=False,separators=(",",":")).encode()

def same_hosts(observations):
    req(set(observations)==set(HOSTS),"both canonical hosts required")

def capture_context(contract, *, capsule_bytes, authorization_bytes, authorization_commit,
                    target_revision, manifest_sha256, prior_receipt, provider_active, provider_latest,
                    provider_module_sha256, d1_row, public, known_institutions, date_ledger_raw=None):
    """Acquire only then pass exact read-only snapshots from the authenticated current session."""
    cap=contract.verify_capsule(capsule_bytes,authorization_bytes,date_ledger_raw=date_ledger_raw)
    req(("recipient_corrections" in cap or "date_corrections" in cap) and cap["documents"]==[],"not a metadata correction")
    same_hosts(public)
    req(prior_receipt.get("status")=="live_readback_verified"
        and [row.get("host") for row in prior_receipt.get("hosts",[])]==list(HOSTS)
        and cap["prior_release_sha"]==prior_receipt["target_sha"]
        and provider_active==provider_latest==prior_receipt["runtime_version"]==cap["prior_worker_version"]
        and contract.matches(contract.SHA,provider_module_sha256)
        and provider_module_sha256==prior_receipt.get("runtime_module_sha256"),
        "prior receipt or exact provider module/active/latest differs")
    req(all(contract.matches(contract.COMMIT,x) for x in (target_revision,authorization_commit))
        and target_revision!=cap["prior_release_sha"] and contract.matches(contract.SHA,manifest_sha256),
        "invalid protected correction identity")
    req(set(d1_row)=={"revision","snapshot_sha256","canonical_json","slalom_json","document_count"}
        and d1_row["revision"]==cap["prior_release_sha"] and type(d1_row["document_count"]) is int
        and d1_row["document_count"]>0,"invalid exact D1 pointer snapshot")
    old_c=d1_row["canonical_json"].encode();old_s=d1_row["slalom_json"].encode();snap=sha(old_c+b"\0"+old_s)
    req(snap==d1_row["snapshot_sha256"] and all(r.get("registry_count")==d1_row["document_count"]
                     for r in prior_receipt["hosts"]),"prior D1 bytes or receipt count mismatch")
    registry=None; prior_public_canonical=None
    for host in HOSTS:
        version,release,body,canonical_body=public[host]
        req(version==provider_active and release.get("version")==provider_active
            and release.get("runtime_revision")==d1_row["revision"]
            and release.get("runtime_snapshot_sha256")==snap and release.get("scope")=="d1-authoritative"
            and isinstance(body,bytes) and (registry is None or body==registry)
            and isinstance(canonical_body,bytes) and (prior_public_canonical is None or canonical_body==prior_public_canonical),
            "mixed or unverified public state")
        registry=body; prior_public_canonical=canonical_body
    rows=contract.by_id(json.loads(registry,object_pairs_hook=contract.unique))
    old=json.loads(old_c,object_pairs_hook=contract.unique)
    req(len(rows)==d1_row["document_count"]==len(old["documents"])
        and set(rows)==set(contract.by_id(old)),"prior registry identity")
    public_old=json.loads(prior_public_canonical,object_pairs_hook=contract.unique)
    pub_index=contract.by_id(public_old); raw_index=contract.by_id(old)
    req(set(rows)==set(pub_index),"prior public canonical registry identity")
    for x in contract.metadata_changes(cap):
        key=x["id"]; reg=rows.get(key,{}); pp=pub_index.get(key,{}).get("public") or {}; r=raw_index.get(key,{}).get("public") or {}
        req(reg.get("pdf")==x["pdf"] and pp.get("pdf")==r.get("pdf")==x["pdf"][1:]
            and reg.get("sha256")==pp.get("sha256")==r.get("sha256")==x["sha256"],
            "selected correction PDF identity differs")
    req(isinstance(known_institutions,list) and all(isinstance(x,str) for x in known_institutions)
        and len(set(known_institutions))==len(known_institutions),"invalid exact institutional registry")
    context={"prior_revision":d1_row["revision"],"prior_worker_version":provider_active,
            "prior_snapshot_sha256":snap,"prior_document_count":d1_row["document_count"],
            "registry_sha256":sha(registry),"prior_runtime_module_sha256":provider_module_sha256,
            "target_revision":target_revision,"authorization_commit":authorization_commit,
            "capsule_sha256":sha(capsule_bytes),"manifest_sha256":manifest_sha256,
            "canonical_json":d1_row["canonical_json"],"slalom_json":d1_row["slalom_json"],
            "prior_public_canonical_json":prior_public_canonical.decode(),
            "institution_ids":known_institutions}
    if "date_corrections" in cap:
        # Keep exact old unified transport for deterministic date-only readback.
        # The provider-authenticated raw D1 snapshot remains a distinct input.
        context["prior_public_registry_json"]=registry.decode()
        context["date_review_sha256"]=cap["date_corrections"]["publication_review_sha256"]
    return context


def prepare_public_copy_sha_review(contract, *, capsule_bytes, authorization_bytes, authorization_commit,
                                   reviewed_ledger_raw, protected_receipt_raw, protected_evidence_raw,
                                   prior_receipt, provider_active, provider_latest, provider_module_sha256,
                                   d1_row, public, git_registry_raw, old_git, new_git, pdf_observations):
    """Same Publisher prior-receipt/provider anchor, review-only A10 planning.
    Not invoked by any production transaction, stage, CAS or workflow.
    """
    req(set(d1_row)=={"revision","snapshot_sha256","canonical_json","slalom_json","document_count"}
        and type(d1_row["document_count"]) is int and d1_row["document_count"]>0,
        "invalid raw D1 prior")
    req(prior_receipt.get("status")=="live_readback_verified"
        and [row.get("host") for row in prior_receipt.get("hosts",[])]==list(HOSTS)
        and all(row.get("registry_count")==d1_row["document_count"] for row in prior_receipt["hosts"])
        and prior_receipt.get("target_sha")==d1_row["revision"]
        and provider_active==provider_latest==prior_receipt["runtime_version"]
        and contract.matches(contract.SHA,provider_module_sha256)
        and provider_module_sha256==prior_receipt.get("runtime_module_sha256"),
        "prior receipt/provider identity differs")
    canonical_raw=d1_row["canonical_json"].encode();slalom_raw=d1_row["slalom_json"].encode()
    req(sha(canonical_raw+b"\0"+slalom_raw)==d1_row["snapshot_sha256"]
        and len(json.loads(canonical_raw,object_pairs_hook=contract.unique)["documents"])==d1_row["document_count"],
        "raw D1 snapshot/count differs")
    context={"revision":d1_row["revision"],"worker_version":provider_active,
             "snapshot_sha256":d1_row["snapshot_sha256"]}
    cap=contract.verify_public_copy_sha_review_capsule(capsule_bytes,authorization_bytes,
        reviewed_ledger_raw=reviewed_ledger_raw,protected_receipt_raw=protected_receipt_raw,
        authenticated_authorization_commit=authorization_commit,protected_evidence_raw=protected_evidence_raw,
        context=context)
    module=contract.public_copy_sha_reconciliation_module()
    return module.plan(reviewed_ledger_raw,receipt_raw=protected_receipt_raw,
        authenticated_receipt_sha=cap[contract.PUBLIC_COPY_SHA_RECONCILIATION]["protected_provenance_receipt_sha256"],
        authenticated_new_authorization=authorization_commit,protected_evidence_raw=protected_evidence_raw,
        context=context,canonical_raw=canonical_raw,slalom_raw=slalom_raw,
        git_registry_raw=git_registry_raw,public=public,old_git=old_git,new_git=new_git,
        pdf_observations=pdf_observations)


def git_alias_delta(contract, cap, context, prior_git_registry, candidate_registry, existing_tree, git_blob_oid):
    """One exact allowed Git blob into two aliases; no PDF/assets/source marker changes."""
    contract.verify_metadata_correction(cap,prior_git_registry,candidate_registry,set(context["institution_ids"]))
    req(all(existing_tree.get(p,{}).get("type")=="blob" and existing_tree[p].get("mode")=="100644"
            for p in ALIASES),"prior canonical aliases not tracked regular Git blobs")
    body=encode(candidate_registry)+b"\n"
    blob=git_blob_oid(body)
    req(contract.matches(contract.COMMIT,blob),"invalid exact Git blob identity")
    return dict.fromkeys(ALIASES,blob),{blob:body}

def verify_no_r2_readback(contract, cap, context, target_registry, target_snapshot_sha,
                         prior_slalom, observed, activated_worker, verified_module_sha256):
    """Exact both-host post-switch checks; deliberately no PDF or R2 fetch."""
    same_hosts(observed)
    req(contract.matches(contract.VERSION,activated_worker) and contract.matches(contract.SHA,target_snapshot_sha)
        and contract.matches(contract.SHA,verified_module_sha256),"verified Worker successor or target snapshot missing")
    before=json.loads(context["canonical_json"],object_pairs_hook=contract.unique)
    contract.verify_metadata_correction(cap,before,target_registry,set(context["institution_ids"]))
    if "date_corrections" in cap:
        return verify_date_readback(contract,cap,context,target_registry,target_snapshot_sha,prior_slalom,observed,
                                    activated_worker,verified_module_sha256)

    if contract.copy_note_review(cap["recipient_corrections"]):
        public_before=json.loads(context["prior_public_canonical_json"],object_pairs_hook=contract.unique)
        for h in HOSTS:
            version,release,registry_raw,canonical_raw,new_slalom=observed[h]
            req(version==activated_worker==release.get("version")
                and release.get("runtime_revision")==context["target_revision"]
                and release.get("runtime_snapshot_sha256")==target_snapshot_sha
                and release.get("scope")=="d1-authoritative"
                and sha(registry_raw)==context["registry_sha256"],"copy-note correction changed release or registry")
            contract.verify_recipient_correction(cap,public_before,
                json.loads(canonical_raw,object_pairs_hook=contract.unique),set(context["institution_ids"]))
            req(new_slalom==prior_slalom,"copy-note correction changed Slalom")
        return {"status":"recipient_metadata_live_readback_verified","target_sha":context["target_revision"],
                "worker_version":activated_worker,"runtime_module_sha256":verified_module_sha256,
                "runtime_snapshot_sha256":target_snapshot_sha,"registry_sha256":context["registry_sha256"],
                "changed_metadata_records":11,"changed_documents":0,"downloaded_pdfs":0,"r2_writes":0}

    if contract.party_reference_review(cap["recipient_corrections"]):
        patch=cap["recipient_corrections"][0]
        key=patch["id"]+"--CZ-MSP"
        prior_rows=prior_slalom["rows"]
        req(isinstance(prior_rows,list) and len({r["id"] for r in prior_rows})==len(prior_rows)
            and [r.get("number") for r in prior_rows]==list(range(len(prior_rows),0,-1))
            and all(type(r.get("number")) is int for r in prior_rows)
            and all(type(prior_slalom.get(k)) is int and prior_slalom[k]>=0
                    for k in ("filings","projection_pending_count","projection_new_rows"))
            and len({r["document_id"] for r in prior_rows})==prior_slalom["filings"],
            "invalid prior Slalom identity or counters")
        found=[r for r in prior_rows if r["id"]==key]
        req(len(found)==1,"exact prior Slalom reference row missing")
        row=found[0]
        req(row.get("document_id")==patch["id"] and row.get("recipient_id")=="CZ-MSP"
            and row.get("recipient_order")==4 and row.get("recipient_basis")=="owner_attestation"
            and row.get("role")=="simultaneous" and row.get("date")==patch["issue_date"]
            and row.get("pdf")==patch["pdf"][1:] and row.get("pdf_sha256")==patch["sha256"]
            and row.get("projection_only") is True and row.get("reference")=="MSP-898/2026-OP-OSV/16",
            "prior Slalom reference identity differs")
        expected={**prior_slalom,"rows":[{**r,"reference":""} if r["id"]==key else r for r in prior_rows]}
        public_before=json.loads(context["prior_public_canonical_json"],object_pairs_hook=contract.unique)
        for h in HOSTS:
            version,release,registry_raw,canonical_raw,new_slalom=observed[h]
            req(version==activated_worker==release.get("version")
                and release.get("runtime_revision")==context["target_revision"]
                and release.get("runtime_snapshot_sha256")==target_snapshot_sha
                and release.get("scope")=="d1-authoritative"
                and sha(registry_raw)==context["registry_sha256"],"reference-only readback changed release or registry")
            contract.verify_recipient_correction(cap,public_before,
                json.loads(canonical_raw,object_pairs_hook=contract.unique),set(context["institution_ids"]))
            req(new_slalom==expected,"reference-only Slalom readback differs from exact one-cell delta")
        return {"status":"recipient_metadata_live_readback_verified","target_sha":context["target_revision"],
                "worker_version":activated_worker,"runtime_module_sha256":verified_module_sha256,
                "runtime_snapshot_sha256":target_snapshot_sha,"registry_sha256":context["registry_sha256"],
                "changed_metadata_records":1,"changed_documents":0,"downloaded_pdfs":0,"r2_writes":0}

    changes={r["id"]:r for r in cap["recipient_corrections"]}
    mutable_fields={"rows","filings","projection_pending_count","projection_new_rows"}
    unchanged= {k:v for k,v in prior_slalom.items() if k not in mutable_fields}
    def numbered(rows):
        return [r.get("number") for r in rows]==list(range(len(rows),0,-1)) and all(type(r.get("number")) is int for r in rows)
    def count(value):
        return type(value) is int and value>=0
    req(all(count(prior_slalom.get(k)) for k in ("filings","projection_pending_count","projection_new_rows"))
        and numbered(prior_slalom["rows"]),"invalid prior Slalom numbering or counters")
    old_rows={r["id"]:{k:v for k,v in r.items() if k!="number"} for r in prior_slalom["rows"]}
    req(len(old_rows)==len(prior_slalom["rows"]),"ambiguous old Slalom row IDs")
    expected_add={k+"--"+r["institution_id"]:(k,v,order,r)
                  for k,v in changes.items() for order,r in enumerate(contract.correction_recipients(v))}
    new_filing_count=len({k for k,_,_,_ in expected_add.values()})
    for h in HOSTS:
        version,release,registry_raw,canonical_raw,new_slalom=observed[h]
        req(version==activated_worker==release.get("version")
            and release.get("runtime_revision")==context["target_revision"]
            and release.get("runtime_snapshot_sha256")==target_snapshot_sha
            and release.get("scope")=="d1-authoritative"
            and sha(registry_raw)==context["registry_sha256"],
            "recipient metadata readback changed Worker, registry or canonical rows")
        contract.verify_recipient_correction(cap,json.loads(context["prior_public_canonical_json"],object_pairs_hook=contract.unique),
                    json.loads(canonical_raw,object_pairs_hook=contract.unique),set(context["institution_ids"]))
        rows={r["id"]:{k:v for k,v in r.items() if k!="number"} for r in new_slalom["rows"]}
        req(len(rows)==len(new_slalom["rows"]) and numbered(new_slalom["rows"])
            and all(count(new_slalom.get(k)) for k in ("filings","projection_pending_count","projection_new_rows"))
            and {k:v for k,v in new_slalom.items() if k not in mutable_fields}==unchanged
            and set(rows)-set(old_rows)==set(expected_add) and all(rows.get(k)==v for k,v in old_rows.items())
            and new_slalom["filings"]==prior_slalom["filings"]+new_filing_count
            and new_slalom["projection_pending_count"]==prior_slalom["projection_pending_count"]-new_filing_count
            and new_slalom["projection_new_rows"]==prior_slalom["projection_new_rows"]+len(expected_add),
            "unexpected Slalom recipient changes")
        for new_id,(key,row,order,r) in expected_add.items():
            projected=rows[new_id]
            req(projected["document_id"]==key and projected["recipient_id"]==r["institution_id"]
                and projected["recipient_order"]==order and projected["role"]==r["role"]
                and projected["date"]==row["issue_date"] and projected["pdf"]==row["pdf"][1:]
                and projected["pdf_sha256"]==row["sha256"]
                and (projected.get("reference") or "")==(r.get("reference") or "")
                and projected.get("recipient_basis")==r.get("basis")
                and projected.get("recipient_unit_cs")==r.get("unit_cs"),
                "new Slalom row differs from exact reviewed filing/recipient")
    req(observed[HOSTS[0]][4]==observed[HOSTS[1]][4],"host Slalom projections differ")
    return {"status":"recipient_metadata_live_readback_verified","target_sha":context["target_revision"],
            "worker_version":activated_worker,"runtime_module_sha256":verified_module_sha256,
            "runtime_snapshot_sha256":target_snapshot_sha,
            "registry_sha256":context["registry_sha256"],"changed_metadata_records":len(changes),
            "changed_documents":0,"downloaded_pdfs":0,"r2_writes":0}


def verify_date_readback(contract,cap,context,target_registry,target_snapshot_sha,prior_slalom,observed,
                         activated_worker,verified_module_sha256):
    """One typed metadata delta, no R2/PDF activity and unchanged Slalom."""
    module=contract.date_correction_module()
    prior=context["prior_public_registry_json"].encode()
    req(sha(prior)==context["registry_sha256"]
        and context["date_review_sha256"]==cap["date_corrections"]["publication_review_sha256"],
        "date proof or old transport differs")
    expected_registry=encode(module.corrected_unified(cap,json.loads(prior,object_pairs_hook=contract.unique),target_registry))
    old_public=json.loads(context["prior_public_canonical_json"],object_pairs_hook=contract.unique)
    expected_public=encode(module.corrected_registry(cap,old_public))
    for h in HOSTS:
        version,release,registry_raw,canonical_raw,new_slalom=observed[h]
        req(version==activated_worker==release.get("version")
            and release.get("runtime_revision")==context["target_revision"]
            and release.get("runtime_snapshot_sha256")==target_snapshot_sha
            and release.get("scope")=="d1-authoritative"
            and registry_raw==expected_registry and canonical_raw==expected_public
            and new_slalom==prior_slalom,
            "date-only live state differs from exact projected transport or Slalom")
    return {"status":"date_metadata_live_readback_verified","target_sha":context["target_revision"],
            "worker_version":activated_worker,"runtime_module_sha256":verified_module_sha256,
            "runtime_snapshot_sha256":target_snapshot_sha,
            "registry_sha256":sha(expected_registry),"changed_metadata_records":len(contract.metadata_changes(cap)),
            "changed_documents":0,"downloaded_pdfs":0,"r2_writes":0}

def bind_revision_anchor(receipt, live):
    """Same Worker is insufficient when metadata-only D1 revisions are possible."""
    req(receipt.get("runtime_version")==live.get("version")
        and receipt.get("target_sha")==live.get("runtime_revision")
        and receipt.get("runtime_snapshot_sha256")==live.get("runtime_snapshot_sha256")
        and live.get("scope")=="d1-authoritative","receipt does not bind active Worker and D1 snapshot")
    return receipt


def corrected_retained_manifest(contract, cap, context, target_registry, prior_manifest):
    """Code-only Worker successor: only approved recipient metadata changes in manifest."""
    old=json.loads(context["canonical_json"],object_pairs_hook=contract.unique)
    contract.verify_metadata_correction(cap,old,target_registry,set(context["institution_ids"]))
    prior=contract.by_id(old); after=contract.by_id(target_registry)
    approved={r["id"] for r in contract.metadata_changes(cap)}
    no_origin=lambda row:{k:v for k,v in row.items() if k!="publication_origin"}
    kept=[]
    ids=set()
    for entry in prior_manifest["documents"]:
        row=entry["canonical"]; key=row["id"]
        req(key not in ids and key in prior,"invalid retained mirror identity")
        ids.add(key)
        req(no_origin(prior[key])==row,"retained mirror differs from authoritative prior: "+key)
        if key in approved:
            kept.append({**entry,"canonical":no_origin(after[key])})
        else:kept.append(entry)
    result={**prior_manifest,"documents":kept}
    if contract.copy_note_review(cap.get("recipient_corrections")):
        import importlib.util
        from pathlib import Path
        spec=importlib.util.spec_from_file_location("public_copy_contract",Path(__file__).with_name("public_copy_contract.py"))
        alias=importlib.util.module_from_spec(spec);spec.loader.exec_module(alias)
        req(not alias.validate_manifest(prior_manifest),"copy-note correction already applied")
        alias.verify_registry(target_registry)
        result[alias.MARKER]=alias.VALUE
    return result


# REVIEW-ONLY entry points. Existing production capture_context and
# verify_capsule do NOT dispatch relation_corrections. Protected D1 tests and
# separate owner approval are required before wiring a production dispatcher.
RELATION_REVIEW_SNAPSHOT='6f0acdab63139a39f8caf80c9058abac8f506ea0aa88780ffbb88e3b2eaa8ebe'
RELATION_REVIEW_RELEASE_BODY_SHA='2d0010c1d88ab88c0adee2c9c02658fdb1e016cbfda89d4e96db410baa680394'

def relation_review_projection(contract, cap, ledger_raw, receipt_raw, unified_raw, canonical_raw, raw_d1):
    """Testable pure shared projection, not authenticated production context."""
    mod=contract.relation_correction_module()
    public_prior=mod.public_anchor(cap,unified_raw,canonical_raw,ledger_raw,receipt_raw)
    return {
        "canonical":mod.corrected_registry(cap,raw_d1,public_prior,ledger_raw,receipt_raw),
        "public_canonical":mod.corrected_registry(cap,public_prior,public_prior,ledger_raw,receipt_raw),
        "classification":mod.validate_classification(mod.load(ledger_raw),public_prior,raw_d1),
        "registry_sha256":sha(unified_raw),
        "changed_documents":0,"r2_writes":0,"recipient_writes":0,
        "status":"relation_review_projection_not_production",
    }

def capture_relation_review_context(contract, *, capsule_bytes, ledger_raw, receipt_raw, state_receipt_raw,
                                    provider_active, provider_latest, provider_module_sha256,
                                    d1_row, public):
    """Bind the same protected inputs as capture_context without allowing writes.
    public is {host: (release_raw, registry_raw, public_canonical_raw, slalom_raw)}.
    The prior release response is separately pinned by independent readback.
    """
    cap=contract.verify_relation_review_capsule(capsule_bytes,ledger_raw,receipt_raw)
    receipt=contract.relation_correction_module().load(receipt_raw)
    contract.relation_correction_module().validate_state_receipt(ledger_raw,receipt_raw,state_receipt_raw)
    same_hosts(public)
    req(provider_active==provider_latest==cap["prior_worker_version"]==receipt["runtime_version"]
        and provider_module_sha256==receipt.get("runtime_module_sha256"),
        "stale Worker or module identity")
    req(set(d1_row)=={"revision","snapshot_sha256","canonical_json","slalom_json","document_count"}
        and d1_row["revision"]==cap["prior_release_sha"] and d1_row["document_count"]==cap["relation_corrections"]["document_count"],
        "stale or invalid raw D1 identity")
    c=d1_row["canonical_json"].encode();s=d1_row["slalom_json"].encode()
    req(sha(c+b"\0"+s)==d1_row["snapshot_sha256"]==RELATION_REVIEW_SNAPSHOT==cap["relation_corrections"]["base_snapshot_sha256"],
        "unproven authoritative D1 snapshot")
    old=None
    for host in HOSTS:
        release,unified,canonical,slalom=public[host]
        req(sha(release)==RELATION_REVIEW_RELEASE_BODY_SHA==cap["relation_corrections"]["base_release_sha256"]
            and sha(slalom)==cap["relation_corrections"]["base_slalom_sha256"],
            "stale or unproven public release identity")
        info=contract.relation_correction_module().load(release)
        req(info.get("version")==provider_active and info.get("runtime_revision")==d1_row["revision"]
            and info.get("runtime_snapshot_sha256")==d1_row["snapshot_sha256"]
            and info.get("scope")=="d1-authoritative","public release differs")
        req(old is None or old==public[host],"host transport mismatch")
        old=public[host]
    result=relation_review_projection(contract,cap,ledger_raw,receipt_raw,old[1],old[2],
                                      contract.relation_correction_module().load(c))
    return {**result,"state_receipt_sha256":sha(state_receipt_raw),"prior_raw_slalom":s,"prior_public_slalom":old[3],
            "prior_public_registry":old[1],"prior_snapshot_sha256":d1_row["snapshot_sha256"]}


def verify_relation_review_readback(contract,cap,ledger_raw,receipt_raw,prior_public,
                                    expected_public,raw_registry,raw_canonical,raw_slalom):
    """Verify exact post-projection transports, no provider/PDF/R2 request.
    Only review output; no production receipt or gate advancement."""
    mod=contract.relation_correction_module()
    registry,canonical,slalom=prior_public
    old=mod.public_anchor(cap,registry,canonical,ledger_raw,receipt_raw)
    mod.verify_exact_delta(cap,old,expected_public,old,ledger_raw,receipt_raw)
    req(raw_registry==registry and raw_slalom==slalom and sha(slalom)==cap["relation_corrections"]["base_slalom_sha256"],
        "relation lane changed unified registry or Slalom bytes")
    req(mod.load(raw_canonical)==expected_public,"unexpected canonical readback delta")
    return {"status":"relation_review_readback_pass","changed_documents":0,"r2_writes":0}


def seal_relation_review_proof(contract,cap,context,ledger_raw,receipt_raw):
    """Emit only digests and exact selected public relations, never raw D1 bytes.
    A proof cannot authorize or schedule production."""
    mod=contract.relation_correction_module()
    rec=mod.validate_preview_capsule(cap,ledger_raw,receipt_raw)
    req(context["status"]=="relation_review_projection_not_production"
        and context["prior_snapshot_sha256"]==rec["base_snapshot_sha256"]
        and context["state_receipt_sha256"]==rec["state_receipt_sha256"]
        and sha(context["prior_public_registry"])==rec["base_registry_sha256"]
        and sha(context["prior_public_slalom"])==rec["base_slalom_sha256"],
        "invalid authenticated relation review context")
    raw=encode(context["canonical"]);slalom=context["prior_raw_slalom"]
    successor=sha(raw+b"\0"+slalom)
    req(successor!=context["prior_snapshot_sha256"],"review is a no-op")
    rows=mod.by_id(context["public_canonical"])
    return {"status":"relation_metadata_protected_read_only_review",
            "prior_worker_version":cap["prior_worker_version"],"prior_revision":cap["prior_release_sha"],
            "prior_snapshot_sha256":rec["base_snapshot_sha256"],"target_snapshot_sha256":successor,
            "prior_receipt_sha256":rec["prior_receipt_sha256"],"relation_review_sha256":rec["relation_review_sha256"],
            "state_receipt_sha256":rec["state_receipt_sha256"],"state_receipt_run":rec["state_receipt_run"],
            "source_readback_sha256":rec["source_readback_sha256"],"registry_sha256":rec["base_registry_sha256"],
            "public_slalom_sha256":rec["base_slalom_sha256"],"document_count":rec["document_count"],
            "affected":[{"id":x["id"],"relations":rows[x["id"]]["relations"]} for x in rec["corrections"]],
            "classification":mod.validate_classification(mod.load(ledger_raw),context["public_canonical"],context["canonical"]),
            "changed_metadata_records":len(rec["corrections"]),"changed_documents":0,
            "r2_reads":0,"r2_writes":0,"recipient_writes":0,"production_authority":False}

# A11 exact combined relation/reference/recipient proof. This adapter does not
# register a new operation with the production dispatcher or accept an owner
# authorization itself. Future A10-successor receipt and canonical pins must
# be explicitly rebound; #483's literals deliberately fail closed afterwards.
A11_PUBLIC_PATHS={"release":"/api/release","registry":"/api/registry",
                  "canonical":"/data/documents-2026.json","slalom":"/data/justice-slalom.json",
                  "institutions":"/data/institutions.json"}
A11_EXPECTED_PUBLIC_CANONICAL_SHA="6a42a2bf25eacf501aa44e49bc1fa62973056faa41a1afb023d8ac15d9aa80f2"
A11_EXPECTED_PUBLIC_SLALOM_SHA="20ef01d9e3a4065e4c1b9e39012b858952e713f4e98a6503a8d37c9dd451ce23"
A11_EXPECTED_MANIFEST_SHA="95dedc72628137fa6ceecebac441d360ab3dc44dfa527ad0dffdca5968993910"
A11_EXACT_A10_MARKER_SHA="d3813e6c3ddd732ca0a11e853e5582b35035d111add83835715826fe87d971c9"
A11_SCOPE="a11_combined_metadata_v1"
A11_EXPECTED_WEB_DIGESTS={'en.html': '918dcaf261e8d0d369efc8d9407ff8368a0a6466be9f3f415652d7d1f957475e',
 'explorer/app.mjs': 'c4a7ed24f78466dab8dc643cd4ab48b77b41fa651122cde25e3d453937db2e95',
 'explorer/case-cards.mjs': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
 'explorer/curated-labels.mjs': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
 'explorer/document-evidence.mjs': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
 'explorer/registry.mjs': '385d27d24b6e445f7df4c52aad1a7ed1ccd1021158ebc8109e128f041a75fc05',
 'explorer/spisovna.css': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
 'explorer/thematic.mjs': '41a6c1e5797c46db1ec58f55b749756f625993915aa03a54bcf125ab4506fc03',
 'index.html': '0b20b04d13679a7d2484c7ef4e218f203927cd097d0816f4a456e56cdc85b7c3'}



def capture_a11_review_context(contract, *, ledger_raw,receipt_raw,manifest_raw,
                               provider_active,provider_latest,provider_module_sha256,
                               d1_row,public):
    """Consume only existing protected provider reads; no requests or writes.
    Raw canonical/Slalom appear only in in-memory transaction context, never
    in the sealed review proof. The public predecessor is exact independently
    authenticated bytes from BOTH hostnames (with exact version headers).
    """
    mod=contract.relation_correction_module();same_hosts(public)
    a,b=public[HOSTS[0]],public[HOSTS[1]]
    req(set(a)==set(b)==set(A11_PUBLIC_PATHS) and a==b,"A11 public host inventory differs")
    raw={}
    for key in A11_PUBLIC_PATHS:
        body,version=a[key]
        req(isinstance(body,bytes) and version==provider_active,"A11 mixed public Worker observations")
        raw[key]=body
    ledger,public_prior,_=mod.a11_public_anchor(ledger_raw,receipt_raw,raw)
    receipt=mod.load(receipt_raw);pins=ledger['predecessor'];release=mod.load(raw['release'])
    req(provider_active==provider_latest==receipt['runtime_version']==release['version']
        and provider_module_sha256==receipt['runtime_module_sha256'],"A11 stale Worker/module identity")
    req(set(d1_row)=={"revision","snapshot_sha256","canonical_json","slalom_json","document_count"}
        and d1_row['revision']==receipt['target_sha']==release['runtime_revision']==pins['runtime_revision']
        and d1_row['document_count']==ledger['document_count']==492,
        "A11 missing or stale raw D1 pointer")
    c=d1_row['canonical_json'].encode();s=d1_row['slalom_json'].encode()
    req(sha(c+b'\0'+s)==d1_row['snapshot_sha256']==release['runtime_snapshot_sha256']==pins['runtime_snapshot_sha256'],
        "A11 raw D1 bytes do not bind current release snapshot")
    # Replay of existing D1 append_live_snapshot strips derived projection
    # rows. Its old runtime was independently re-rendered byte-for-byte; raw
    # authenticated D1 substrate must match this exact reconstruction now.
    old_public_slalom=mod.load(raw['slalom'])
    substrate={k:v for k,v in old_public_slalom.items() if k not in ('projection_new_rows','projection_pending_count')}
    base=[r for r in old_public_slalom['rows'] if r.get('projection_only') is not True]
    substrate.update(rows=base,filings=len({r['document_id'] for r in base}))
    req(len(base)==282 and substrate['filings']==165 and mod.load(s)==substrate,
        "A11 authenticated raw Slalom substrate differs from verified replay")
    prior=mod.load(c);corrected=mod.a11_exact_review_projection(prior,ledger_raw,receipt_raw,raw)
    mod.verify_a11_exact_review_delta(prior,corrected,ledger_raw,receipt_raw,raw)
    corrected_public=mod.a11_exact_review_projection(public_prior,ledger_raw,receipt_raw,raw)
    manifest=mod.a11_retained_manifest_review(prior,corrected,manifest_raw,ledger_raw,receipt_raw,raw)
    target_manifest=encode(manifest)+b'\n';target_c=encode(corrected);target_snapshot=sha(target_c+b'\0'+s)
    req(sha(target_manifest)==A11_EXPECTED_MANIFEST_SHA and sha(encode(corrected_public))==A11_EXPECTED_PUBLIC_CANONICAL_SHA
        and target_snapshot!=d1_row['snapshot_sha256'],"A11 projection/manifest differs from tested candidate")
    # The unified transport and raw Slalom substrate are unchanged. Existing
    # reviewed runtime dynamically materializes precisely 364 projected rows.
    return {"status":"a11_combined_review_projection_not_authorized","ledger_sha256":sha(ledger_raw),
            "prior_receipt_sha256":sha(receipt_raw),"prior_receipt_run":pins['release_run'],
            "prior_worker_version":provider_active,"prior_module_sha256":provider_module_sha256,
            "prior_revision":d1_row['revision'],"prior_snapshot_sha256":d1_row['snapshot_sha256'],
            "target_snapshot_sha256":target_snapshot,"prior_manifest_sha256":sha(manifest_raw),"target_manifest_sha256":sha(target_manifest),
            "prior_builder_sha":receipt['authorization_sha'],"base_code_commit":receipt['code_commit'],
            "prior_canonical":c,"prior_raw_slalom":s,"target_canonical":target_c,"target_manifest":target_manifest,
            "prior_public":raw,"target_public_canonical":corrected_public,
            "document_count":492,"metadata_changed":64,"retained_changed":19,
            "slalom_rows":364,"slalom_filings":221,"slalom_pending":13}



def rebind_a11_after_authenticated_a10(contract,a10,*,ledger_raw,old_receipt_raw,successor_receipt_raw,
        successor_run,manifest_raw,a10_ledger_raw,provider_active,provider_latest,provider_module_sha256,d1_row,public,
        old_manifest_raw=None,a10_transport=None):
    """Only #483 -> authenticated A10 20 exact SHA corrections.
    Caller must obtain BOTH receipts and manifest artifacts via existing
    receipt_for(evidence=True). Exact legacy same-Worker case remains only a
    compatible historical proof; new A10 Worker requires an exact marker,
    authenticated original/target module/build identities, and no PDF writes.
    Prove old canonical/API/raw D1 byte hashes by reversing precisely A10,
    replay sealed A11 changes, reapply A10 and retain exact marker.
    """
    mod=contract.relation_correction_module();old=mod.load(old_receipt_raw);successor=mod.load(successor_receipt_raw)
    new_worker=successor.get('mode')=='a10_metadata_worker_v1'
    req(sha(old_receipt_raw)==mod.A11_COMBINED_RECEIPT_SHA and type(successor_run) is int and successor_run>0
        and successor_run!=mod.A11_COMBINED_REVIEW_RUN and successor.get('mode') in (a10.OPERATION,'a10_metadata_worker_v1')
        and successor.get('status')=='live_readback_verified' and successor.get('baseline_sha')==old['target_sha']
        and successor.get('runtime_version')==provider_active==provider_latest
        and successor.get('runtime_module_sha256')==provider_module_sha256
        and successor.get('manifest_sha256')==sha(manifest_raw)
        and successor.get('editorial_overlay')==old['editorial_overlay'] and successor.get('code_commit')==old['code_commit']
        and successor.get('changed_metadata_records')==20 and successor.get('held_id')==a10.HELD
        and all(successor.get(k)==0 for k in ('changed_documents','downloaded_pdfs','pdf_writes','r2_writes'))
        and successor.get('target_sha')==successor.get('runtime_revision')==d1_row['revision']!=old['target_sha']
        and successor.get('runtime_snapshot_sha256')==d1_row['snapshot_sha256']
        and sha(d1_row['canonical_json'].encode()+b'\0'+d1_row['slalom_json'].encode())==d1_row['snapshot_sha256'],
        "A11 exact authenticated A10 successor differs")
    if new_worker:
        req(a10_transport is not None and isinstance(old_manifest_raw,bytes)
            and sha(old_manifest_raw)==old['manifest_sha256']==successor.get('prior_manifest_sha256')
            and successor.get('prior_worker_version')==old['runtime_version']!=provider_active
            and successor.get('prior_runtime_module_sha256')==old['runtime_module_sha256']!=provider_module_sha256
            and successor.get('prior_builder_sha')==old['authorization_sha']
            and contract.matches(contract.COMMIT,successor.get('runtime_builder_sha'))
            and successor['runtime_builder_sha']!=old['authorization_sha']
            and successor.get('worker_writes')==1,
            "A11 new A10 Worker exact lineage differs")
        a10_transport.verify_successor_manifest(old_manifest_raw,manifest_raw)
        req(a10_transport.verify_manifest(mod.load(manifest_raw)) is True,"A11 exact A10 manifest marker absent")
        marker=mod.load(manifest_raw)[a10_transport.MARKER]
        req(a10_transport.MARKER=='a10_transport_reconciliation_v1' and marker==a10_transport.marker() and sha(encode(marker))==A11_EXACT_A10_MARKER_SHA,
            "A11 unreviewed persistent A10 transport marker")
        raw_original_manifest=old_manifest_raw
    else:
        req(successor.get('worker_writes')==0 and provider_active==old['runtime_version']
            and provider_module_sha256==old['runtime_module_sha256'] and sha(manifest_raw)==old['manifest_sha256']
            and (old_manifest_raw is None or old_manifest_raw==manifest_raw),"A11 legacy same-Worker A10 lineage differs")
        raw_original_manifest=manifest_raw
    same_hosts(public);current=public[HOSTS[0]]
    req(set(current)==set(A11_PUBLIC_PATHS) and current==public[HOSTS[1]]
        and all(v==provider_active for _,v in current.values()),"A11 successor public transports differ")
    live={k:b for k,(b,v) in current.items()};release=mod.load(live['release'])
    req(release=={'version':provider_active,'runtime_revision':d1_row['revision'],'runtime_snapshot_sha256':d1_row['snapshot_sha256'],'scope':'d1-authoritative'}
        and sha(live['canonical'])==successor['canonical_sha256']==a10.TARGET_PUBLIC_SHA['canonical']
        and sha(live['registry'])==successor['registry_sha256']==a10.TARGET_PUBLIC_SHA['api']
        and sha(live['slalom'])==successor['slalom_sha256']==a10.TARGET_PUBLIC_SHA['slalom'],
        "A11 live A10 successor exact public digests differ")
    reviewed=a10.reviewed_inventory(a10_ledger_raw)
    changed={r['id'] for r in reviewed['corrections']}
    req(not changed&{r['id'] for r in mod.load(ledger_raw)['endpoints']},"A11/A10 proof endpoints overlap")
    raw_old=encode(a10.target_registry(reviewed,mod.load(d1_row['canonical_json'].encode()),reverse=True))
    old_live={**live,'canonical':encode(a10.target_registry(reviewed,mod.load(live['canonical']),reverse=True)),
         'registry':encode(a10.target_registry(reviewed,mod.load(live['registry']),api=True,reverse=True)),
         'release':encode({'version':old['runtime_version'],'runtime_revision':old['target_sha'],
                          'runtime_snapshot_sha256':a10.PRIOR_SNAPSHOT,'scope':'d1-authoritative'})}
    old_d1={**d1_row,'revision':old['target_sha'],'snapshot_sha256':a10.PRIOR_SNAPSHOT,'canonical_json':raw_old.decode()}
    old_public={h:{k:(b,old['runtime_version']) for k,b in old_live.items()} for h in HOSTS}
    base=capture_a11_review_context(contract,ledger_raw=ledger_raw,receipt_raw=old_receipt_raw,manifest_raw=raw_original_manifest,
        provider_active=old['runtime_version'],provider_latest=old['runtime_version'],provider_module_sha256=old['runtime_module_sha256'],
        d1_row=old_d1,public=old_public)
    raw_target=encode(a10.target_registry(reviewed,mod.load(base['target_canonical'])))
    public_target=a10.target_registry(reviewed,base['target_public_canonical'])
    req(not changed&{r['canonical']['id'] for r in mod.load(base['target_manifest'])['documents']},
        "A11/A10 retained manifest intersects")
    target_manifest=base['target_manifest'];extras={}
    if new_worker:
        unmarked=mod.load(target_manifest);req(sha(target_manifest)==A11_EXPECTED_MANIFEST_SHA and a10_transport.MARKER not in unmarked,
            "A11 exact unmarked retained mirror delta differs")
        marked={**unmarked,a10_transport.MARKER:marker}
        req(a10_transport.verify_manifest(marked) is True,"A11 target cannot retain exact A10 marker")
        target_manifest=encode(marked)+b'\n'
        extras={'a10_marker_sha256':sha(encode(marker)),'a10_original_builder_sha':old['authorization_sha']}
    return {**base,**extras,'prior_receipt_sha256':sha(successor_receipt_raw),'prior_receipt_run':successor_run,
         'prior_revision':d1_row['revision'],'prior_snapshot_sha256':d1_row['snapshot_sha256'],
         'prior_worker_version':provider_active,'prior_module_sha256':provider_module_sha256,
         'prior_builder_sha':successor['runtime_builder_sha'] if new_worker else base['prior_builder_sha'],
         'prior_manifest_sha256':sha(manifest_raw),'target_manifest_sha256':sha(target_manifest),'target_manifest':target_manifest,
         'prior_canonical':d1_row['canonical_json'].encode(),'prior_public':live,
         'target_snapshot_sha256':sha(raw_target+b'\0'+base['prior_raw_slalom']),
         'target_canonical':raw_target,'target_public_canonical':public_target,
         'target_public_canonical_sha256':sha(encode(public_target)),
         'original_worker_receipt_sha256':sha(old_receipt_raw)}

# Exact append-only #504 successor of reviewed #483: six disjoint incoming
# records, unchanged 349 Slalom rows. This is not a general append rebase.
A11_504_RECEIPT_SHA="8ba9e06ee1e9608cdc591fc2e9add56be93107a806560e5f8ffad6e84ff374df"
A11_504_PRIOR_REV="0f6df0bd78d468e6234aa08719abab57fb7cd2be"
A11_504_PRIOR_SNAPSHOT="f54938d8f253154b52f4916a42d3f8d7baf253bf8933813975966cbf397fe324"
A11_504_PRIOR_MANIFEST="a58c9cfa0ec09c85f432ce78d6281ccea05c78b1be4594372ac353a4921a9192"
A11_504_A10_MANIFEST="326b0f3dea8fe65f77280369f14aa25eea6b6c998c05c5b3d21d033a5f6f6ade"
A11_504_A10_SNAPSHOT="9fca8c905efe384cecbd2d03995da6f7a14526f5f357600b03449748bca6ede3"
A11_504_A10_HASHES={"canonical":"cac91725ee8b98b4107fa261d490d917dd10820578186d80e4549b348b93425c",
    "registry":"386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed",
    "slalom":"498bd8de6ad54b651f4ba6461952b548870b086251e370cefc402f922932e1a8"}
A11_504_TARGET_CANONICAL="bfa4bb85170147874e6ad47a1df178cbe854a9f11058903d511e60d4bfd6129e"
A11_504_TARGET_SNAPSHOT="adcc5cae16c639813bd58b965fbcace2d15a8619cbc2d36146ed2f40db4b1ac7"
A11_504_UNMARKED_TARGET_MANIFEST="cad776090b684b20f5f9782bb5da0a3814bbce9ffd78977dbbe36538887db379"
A11_504_MARKED_TARGET_MANIFEST="6c21bf952ee0debd3fe12d3057e03806ecafe3562e882bcb2a6481f3eff5161d"
A11_504_IDS=frozenset({"doc-cz-mk-2013-07-23-mk-34460-2013-oc","doc-cz-mk-2015-04-21-mk-26464-2015-oc",
    "doc-cz-mk-2015-12-02-mk-73197-2015-oc","doc-cz-mk-2025-10-10-mk-81797-2025-socns",
    "doc-cz-mk-2026-06-09-mk-34571-2026-socns","doc-cz-mv-2026-10-12-mv-127234-6-obp-2026"})


def rebind_a11_after_authenticated_a10_504(contract,a10,*,ledger_raw,old_receipt_raw,successor_receipt_raw,
        successor_run,manifest_raw,a10_ledger_raw,provider_active,provider_latest,provider_module_sha256,d1_row,public,
        old_manifest_raw,a10_transport,append_receipt_raw,append_manifest_raw):
    """Authenticate #483 -> six exact #504 appends -> exact A10 20-only receipt.
    Reverse only the sealed A10 cells, prove the earlier 492 projection by
    stripping exactly six independently authenticated appends, replay A11's
    original source proof and merge only its reviewed 64 rows / 19 mirrors.
    """
    import copy
    mod=contract.relation_correction_module();append=mod.load(append_receipt_raw);old=mod.load(old_receipt_raw);successor=mod.load(successor_receipt_raw)
    req(sha(append_receipt_raw)==A11_504_RECEIPT_SHA and sha(append_manifest_raw)==A11_504_PRIOR_MANIFEST
        and sha(old_receipt_raw)==mod.A11_COMBINED_RECEIPT_SHA and sha(old_manifest_raw)==mod.A11_COMBINED_PRIOR_MANIFEST_SHA
        and append['baseline_sha']==old['target_sha'] and append['target_sha']==A11_504_PRIOR_REV
        and append['changed_documents']==append['downloaded_pdfs']==6 and append['editorial_overlay']==old['editorial_overlay']
        and append['code_commit']==old['code_commit'] and all(h['registry_count']==498 for h in append['hosts']),"A11 exact six-document predecessor proof differs")
    req(type(successor_run) is int and successor_run>0 and successor.get('mode')=='a10_metadata_worker_v1'
        and successor.get('status')=='live_readback_verified' and successor.get('baseline_sha')==append['target_sha']
        and successor.get('prior_worker_version')==append['runtime_version']!=provider_active
        and successor.get('prior_runtime_module_sha256')==append['runtime_module_sha256']!=provider_module_sha256
        and successor.get('prior_builder_sha')==append['authorization_sha']
        and successor.get('runtime_version')==provider_active==provider_latest
        and successor.get('runtime_module_sha256')==provider_module_sha256
        and contract.matches(contract.COMMIT,successor.get('runtime_builder_sha')) and successor['runtime_builder_sha']!=append['authorization_sha']
        and successor.get('prior_manifest_sha256')==A11_504_PRIOR_MANIFEST and successor.get('manifest_sha256')==sha(manifest_raw)==A11_504_A10_MANIFEST
        and successor.get('editorial_overlay')==append['editorial_overlay'] and successor.get('code_commit')==append['code_commit']
        and successor.get('changed_metadata_records')==20 and successor.get('held_id')==a10.HELD and successor.get('worker_writes')==1
        and all(successor.get(k)==0 for k in ('changed_documents','downloaded_pdfs','pdf_writes','r2_writes'))
        and successor.get('target_sha')==successor.get('runtime_revision')==d1_row['revision']!=append['target_sha']
        and successor.get('runtime_snapshot_sha256')==d1_row['snapshot_sha256']==A11_504_A10_SNAPSHOT
        and d1_row['document_count']==498 and sha(d1_row['canonical_json'].encode()+b'\0'+d1_row['slalom_json'].encode())==A11_504_A10_SNAPSHOT,
        "A11 exact #504 successor A10 lineage differs")
    a10_transport.verify_successor_manifest(append_manifest_raw,manifest_raw)
    marker=mod.load(manifest_raw).get(a10_transport.MARKER)
    req(a10_transport.verify_manifest(mod.load(manifest_raw)) and sha(encode(marker))==A11_EXACT_A10_MARKER_SHA,"A11 #504 A10 marker differs")
    same_hosts(public);current=public[HOSTS[0]]
    req(set(current)==set(A11_PUBLIC_PATHS) and current==public[HOSTS[1]] and all(v==provider_active for _,v in current.values()),"A11 #504 public transports differ")
    live={k:b for k,(b,v) in current.items()}
    req(live['release']==encode({'version':provider_active,'runtime_revision':d1_row['revision'],'runtime_snapshot_sha256':A11_504_A10_SNAPSHOT,'scope':'d1-authoritative'})
        and all(sha(live[k])==A11_504_A10_HASHES[k] for k in A11_504_A10_HASHES)
        and successor.get('canonical_sha256')==A11_504_A10_HASHES['canonical'] and successor.get('registry_sha256')==A11_504_A10_HASHES['registry']
        and successor.get('slalom_sha256')==A11_504_A10_HASHES['slalom'] and live['canonical']==d1_row['canonical_json'].encode(),"A11 exact #504 A10 public/raw hashes differ")
    reviewed=a10.reviewed_inventory(a10_ledger_raw);corrections={r['id']:r for r in reviewed['corrections']}
    endpoints={r['id'] for r in mod.load(ledger_raw)['endpoints']}
    req(not set(corrections)&endpoints and not A11_504_IDS&(set(corrections)|endpoints),"A11 #504 append or A10 intersects reviewed endpoints")
    def reverse_exact(body,api=False):
        data=mod.load(body);rows=mod.by_id(data);req(len(rows)==498 and A11_504_IDS<=set(rows),"A11 #504 exact six additions absent")
        # Old planner requires exactly 492. Give it only the original rows,
        # retaining full root data then transplant its exact changes back.
        base={**data,'documents':[r for r in data['documents'] if r['id'] not in A11_504_IDS]}
        reversed_=a10.target_registry(reviewed,base,api=api,reverse=True);by=mod.by_id(reversed_)
        return {**data,'documents':[by.get(r['id'],r) for r in data['documents']]}
    c=reverse_exact(live['canonical']);u=reverse_exact(live['registry'],api=True)
    req(sha(encode(c))=="7919d0270e074e122f64a559ef8e5543f8264dce4ed70277ee669558e84a7067"
        and sha(encode(u))=="1be93d62485db7880c55e1286f2e5b6bc7b8d7c8832b122c8a9dc459f2f53418"
        and sha(encode(c)+b'\0'+d1_row['slalom_json'].encode())==A11_504_PRIOR_SNAPSHOT,"A11 exact #504 reversal differs")
    pc=copy.deepcopy(c);pu=copy.deepcopy(u)
    for q in (pc,pu):q['documents']=[r for r in q['documents'] if r['id'] not in A11_504_IDS]
    pc['live_projection']['legacy_public_mirrors']=99;pc['live_projection']['counts']['total']=492;pc['live_projection']['counts']['incoming']=249
    pu['counts']['legacy_public_mirrors']=99;pu['counts']['total']=492
    raw_old=encode(pc);old_public={**live,'canonical':raw_old,'registry':encode(pu),'release':encode({'version':old['runtime_version'],'runtime_revision':old['target_sha'],'runtime_snapshot_sha256':a10.PRIOR_SNAPSHOT,'scope':'d1-authoritative'})}
    old_d1={**d1_row,'revision':old['target_sha'],'snapshot_sha256':a10.PRIOR_SNAPSHOT,'canonical_json':raw_old.decode(),'document_count':492}
    old_projection={h:{k:(b,old['runtime_version']) for k,b in old_public.items()} for h in HOSTS}
    base=capture_a11_review_context(contract,ledger_raw=ledger_raw,receipt_raw=old_receipt_raw,manifest_raw=old_manifest_raw,
        provider_active=old['runtime_version'],provider_latest=old['runtime_version'],provider_module_sha256=old['runtime_module_sha256'],d1_row=old_d1,public=old_projection)
    # Compile exact sealed A11 changes onto the complete current 498 rows,
    # preserving six appends, root metadata, and the already-corrected A10.
    target492=a10.target_registry(reviewed,mod.load(base['target_canonical']));mapped=mod.by_id(target492)
    current_c=mod.load(live['canonical']);target={**current_c,'documents':[mapped.get(r['id'],r) for r in current_c['documents']]}
    old_approved=mod.load(base['target_manifest']);approved={r['canonical']['id']:r for r in old_approved['documents']}
    appended=mod.load(append_manifest_raw);original=mod.load(old_manifest_raw)
    req({**appended,'documents':[r for r in appended['documents'] if r['canonical']['id'] not in A11_504_IDS]}==original
        and len(appended['documents'])==105,"A11 six exact mirror appends differ from original manifest")
    merged={**appended,'documents':[approved.get(r['canonical']['id'],r) for r in appended['documents']]}
    req(sha(encode(merged)+b'\n')==A11_504_UNMARKED_TARGET_MANIFEST,"A11 #504 exact 19-only mirror delta changed")
    marked=encode({**merged,a10_transport.MARKER:marker})+b'\n';target_raw=encode(target)
    req(sha(marked)==A11_504_MARKED_TARGET_MANIFEST and sha(target_raw)==A11_504_TARGET_CANONICAL
        and sha(target_raw+b'\0'+d1_row['slalom_json'].encode())==A11_504_TARGET_SNAPSHOT,"A11 #504 sealed target differs")
    return {**base,'prior_receipt_sha256':sha(successor_receipt_raw),'prior_receipt_run':successor_run,'prior_revision':d1_row['revision'],
        'prior_snapshot_sha256':A11_504_A10_SNAPSHOT,'prior_worker_version':provider_active,'prior_module_sha256':provider_module_sha256,
        'prior_builder_sha':successor['runtime_builder_sha'],'prior_manifest_sha256':A11_504_A10_MANIFEST,'target_manifest_sha256':sha(marked),
        'target_manifest':marked,'prior_canonical':live['canonical'],'prior_public':live,'target_snapshot_sha256':A11_504_TARGET_SNAPSHOT,
        'target_canonical':target_raw,'target_public_canonical':target,'target_public_canonical_sha256':A11_504_TARGET_CANONICAL,'document_count':498,
        'a10_marker_sha256':sha(encode(marker)),'a10_original_builder_sha':append['authorization_sha'],'original_worker_receipt_sha256':sha(old_receipt_raw),
        'a10_504_prior_receipt_sha256':A11_504_RECEIPT_SHA}


def verify_a11_target_manifest_context(context):
    """Pin new marker-bearing target to original 19-entry delta plus only
    exact authenticated persistent marker. Legacy target remains hard-pinned."""
    raw=context['target_manifest'];req(sha(raw)==context['target_manifest_sha256'],"A11 target manifest bytes differ")
    if 'a10_marker_sha256' not in context:
        req(sha(raw)==A11_EXPECTED_MANIFEST_SHA,"A11 unmarked target digest differs");return
    state=json.loads(raw)
    marker=state.pop('a10_transport_reconciliation_v1',None)
    req(isinstance(marker,dict) and sha(encode(marker))==context['a10_marker_sha256']==A11_EXACT_A10_MARKER_SHA
        and sha(encode(state)+b'\n')==(A11_504_UNMARKED_TARGET_MANIFEST if context.get('a10_504_prior_receipt_sha256')==A11_504_RECEIPT_SHA else A11_EXPECTED_MANIFEST_SHA)
        and context.get('original_worker_receipt_sha256') is not None,
        "A11 retained A10 marker/19-entry target changed")

def seal_a11_review_proof(context,*,protected_source_sha,run_id,run_attempt):
    """Digest-only result; not a production receipt. Keep all raw D1 private."""
    req(context['status']=="a11_combined_review_projection_not_authorized"
        and type(run_id) is int and run_id>0 and type(run_attempt) is int and run_attempt>0
        and isinstance(protected_source_sha,str) and len(protected_source_sha)==40
        and all(x in '0123456789abcdef' for x in protected_source_sha),"A11 invalid protected review identity")
    verify_a11_target_manifest_context(context)
    req(sha(context['prior_canonical']+b'\0'+context['prior_raw_slalom'])==context['prior_snapshot_sha256']
        and sha(context['target_canonical']+b'\0'+context['prior_raw_slalom'])==context['target_snapshot_sha256']
        and sha(encode(context['target_public_canonical']))==context.get('target_public_canonical_sha256',A11_EXPECTED_PUBLIC_CANONICAL_SHA),"A11 raw context drift during sealing")
    fields=("ledger_sha256","prior_receipt_sha256","prior_receipt_run","prior_worker_version","prior_module_sha256",
            "prior_revision","prior_snapshot_sha256","target_snapshot_sha256","prior_manifest_sha256","target_manifest_sha256",
            "prior_builder_sha","base_code_commit","document_count","metadata_changed","retained_changed","slalom_rows","slalom_filings","slalom_pending")
    return {"status":"a11_combined_protected_read_only_review",**{k:context[k] for k in fields},
            "protected_source_sha":protected_source_sha,"run_id":run_id,"run_attempt":run_attempt,
            "prior_public_sha256":{k:sha(v) for k,v in context['prior_public'].items()},
            "target_public_canonical_sha256":context.get("target_public_canonical_sha256",A11_EXPECTED_PUBLIC_CANONICAL_SHA),
            "target_public_slalom_sha256":A11_EXPECTED_PUBLIC_SLALOM_SHA,
            **({"target_runtime_module_sha256":context["target_runtime_module_sha256"]} if "target_runtime_module_sha256" in context else {}),
            "r2_writes":0,"d1_writes":0,"worker_uploads":0,"production_authority":False}


def a11_approved_activation_scope(contract, capsule_raw,authorization_raw, *, context,proof_raw,prior_overlay,target_overlay,target_overlay_descriptor):
    """Admission seam for future exact A11 protected lane. Existing
    verify_capsule deliberately denies A11 today. Never replace that check
    with local approval, user-exported JSON, test fixture, or a code change
    that self-authorizes. Future workflow must fetch proof from exact trusted
    producer artifact and compare provider digest before using this helper.
    """
    cap=contract.verify_a11_capsule(capsule_raw,authorization_raw)
    req(cap.keys()=={"schema_version","source_sha","prior_release_sha","prior_worker_version","documents",A11_SCOPE}
        and cap['documents']==[] and cap['prior_release_sha']==context['prior_revision']
        and cap['prior_worker_version']==context['prior_worker_version'],"A11 cannot enter append/date/recipient/web-only lane")
    proof=json.loads(proof_raw,object_pairs_hook=contract.unique)
    req(proof==seal_a11_review_proof(context,protected_source_sha=proof['protected_source_sha'],
                                     run_id=proof['run_id'],run_attempt=proof['run_attempt']),
        "A11 protected read-only proof differs from re-captured predecessor")
    descriptor=target_overlay_descriptor
    req(set(descriptor)=={'design_source_sha','payload_source_sha','audit_run','artifact_sha256','files'}
        and descriptor['design_source_sha']==descriptor['payload_source_sha']
        and len(descriptor['files'])==19
        and all(descriptor['files'][p]['sha256']==digest for p,digest in A11_EXPECTED_WEB_DIGESTS.items()),
        "A11 target editorial descriptor differs from reviewed exact assets")
    web={'source_sha':descriptor['design_source_sha'],'audit_run':descriptor['audit_run'],
         'artifact_sha256':descriptor['artifact_sha256'],'paths':sorted(descriptor['files'])}
    req(cap[A11_SCOPE]=={"review_ledger_sha256":context['ledger_sha256'],"protected_review_sha256":sha(proof_raw),
        "protected_review_run":proof['run_id'],"prior_receipt_run":context['prior_receipt_run'],
        "prior_receipt_sha256":context['prior_receipt_sha256'],"prior_snapshot_sha256":context['prior_snapshot_sha256'],
        "target_snapshot_sha256":context['target_snapshot_sha256'],"prior_manifest_sha256":context['prior_manifest_sha256'],
        "target_manifest_sha256":context['target_manifest_sha256'],"prior_module_sha256":context['prior_module_sha256'],
        "prior_builder_sha":context['prior_builder_sha'],"target_builder_sha":cap['source_sha'],
        "base_code_commit":context['base_code_commit'],"prior_overlay_sha256":sha(prior_overlay),
        "target_overlay_sha256":sha(target_overlay),"target_public_slalom_sha256":A11_EXPECTED_PUBLIC_SLALOM_SHA,
        "web_assets":web,"target_overlay_descriptor_sha256":sha(encode(descriptor)),
        "target_runtime_module_sha256":context["target_runtime_module_sha256"]},
        "A11 authorization scope does not bind exact protected proof and build identities")
    req(proof['protected_source_sha']==cap['source_sha'] and context['prior_builder_sha']!=cap['source_sha'] and isinstance(prior_overlay,bytes) and isinstance(target_overlay,bytes)
        and prior_overlay and target_overlay and prior_overlay!=target_overlay,"A11 target code/editorial generation did not change")
    return cap


def a11_stage_parts(contract, capsule_raw,authorization_raw, *, context,proof_raw,prior_overlay,target_overlay,target_overlay_descriptor):
    """Reuse existing D1 stage/CAS. No SQL or API transport here."""
    cap=a11_approved_activation_scope(contract,capsule_raw,authorization_raw,context=context,proof_raw=proof_raw,
                                      prior_overlay=prior_overlay,target_overlay=target_overlay,target_overlay_descriptor=target_overlay_descriptor)
    parts={"canonical":context['target_canonical'],"slalom":context['prior_raw_slalom']}
    req(sha(parts['canonical']+b'\0'+parts['slalom'])==cap[A11_SCOPE]['target_snapshot_sha256'],
        "A11 stage bytes differ from authorized target")
    return cap,parts


def make_a11_prepared_state(contract,cap,capsule_raw,context,proof_raw,*,authorization,revision,
                            config_raw,target_version,target_module,run_id,run_attempt):
    """The existing trusted attempt format plus bounded A11 recovery identity.
    Caller must persist both bytes once to the existing protected artifact API.
    No raw D1, PDF or provider config bytes belong in the durable state.
    """
    req(type(run_id) is int and run_id>0 and type(run_attempt) is int and run_attempt>0
        and contract.matches(contract.SHA,target_module) and target_module!=context['prior_module_sha256'],
        "invalid A11 durable attempt identity")
    attempt=contract.make_attempt(cap,revision,authorization,capsule_raw,context['target_manifest'],config_raw,target_version)
    attempt_raw=contract.attempt_bytes(attempt);scope=cap[A11_SCOPE]
    state={"status":"a11_inactive_prepared","mode":A11_SCOPE,"run_id":run_id,"run_attempt":run_attempt,
           "attempt_sha256":sha(attempt_raw),"protected_review_sha256":sha(proof_raw),"source_ledger_sha256":context['ledger_sha256'],
           "prior_receipt_run":context['prior_receipt_run'],"prior_receipt_sha256":context['prior_receipt_sha256'],
           "prior_snapshot_sha256":context['prior_snapshot_sha256'],"target_snapshot_sha256":context['target_snapshot_sha256'],
           "prior_manifest_sha256":context['prior_manifest_sha256'],"target_manifest_sha256":context['target_manifest_sha256'],
           "prior_runtime_module_sha256":context['prior_module_sha256'],"target_runtime_module_sha256":target_module,
           "prior_builder_sha":scope['prior_builder_sha'],"target_builder_sha":scope['target_builder_sha'],"base_code_commit":scope['base_code_commit'],
           "prior_overlay_sha256":scope['prior_overlay_sha256'],"target_overlay_sha256":scope['target_overlay_sha256'],
           "target_overlay_descriptor_sha256":scope['target_overlay_descriptor_sha256'],"target_overlay_source_sha":scope['web_assets']['source_sha'],
           "target_overlay_audit_run":scope['web_assets']['audit_run'],"target_overlay_artifact_sha256":scope['web_assets']['artifact_sha256']}
    return attempt_raw,encode(state)+b'\n'


def verify_a11_durable_state(contract,cap,capsule_raw,context,proof_raw,*,authorization,revision,
                      config_raw,target_version,target_module,run_id,run_attempt,read_durable):
    """Reuse existing exact trusted attempt verifier. The future serialized
    dispatcher must read both files via the authenticated artifact functions,
    never local cached state (also after process restart)."""
    expected_attempt,expected_state=make_a11_prepared_state(contract,cap,capsule_raw,context,proof_raw,
        authorization=authorization,revision=revision,config_raw=config_raw,target_version=target_version,
        target_module=target_module,run_id=run_id,run_attempt=run_attempt)
    observed_attempt,observed_state=read_durable()
    contract.verify_durable_attempt(observed_attempt,contract.parse(expected_attempt))
    req(observed_state==expected_state and json.loads(observed_state,object_pairs_hook=contract.unique)==json.loads(expected_state),
        "A11 immutable prepared state differs from protected artifact")
    return json.loads(observed_state)


def verify_a11_public_readback(context,observed,*,target_version,target_revision,rollback=False):
    """Require both exact hosts and complete metadata/Slalom projection;
    preserve API registry bytes and institutional dictionary. Rollback must
    restore old transport bytes, not just version or document count.
    """
    same_hosts(observed);a,b=observed[HOSTS[0]],observed[HOSTS[1]]
    req(set(a)==set(b)==set(A11_PUBLIC_PATHS) and a==b,"A11 final host observations differ")
    expect_version=context['prior_worker_version'] if rollback else target_version
    expect_revision=context['prior_revision'] if rollback else target_revision
    expect_snapshot=context['prior_snapshot_sha256'] if rollback else context['target_snapshot_sha256']
    req(all(isinstance(body,bytes) and version==expect_version for body,version in a.values()),"A11 final mixed Worker headers")
    live=json.loads(a['release'][0]);req(live.get('version')==expect_version and live.get('runtime_revision')==expect_revision
        and live.get('runtime_snapshot_sha256')==expect_snapshot and live.get('scope')=='d1-authoritative',"A11 final release identity differs")
    if rollback:
        req(all(a[k][0]==context['prior_public'][k] for k in A11_PUBLIC_PATHS),"A11 rollback did not restore exact predecessor")
        return {"status":"a11_exact_rollback_readback","changed_documents":0,"r2_writes":0}
    req(a['registry'][0]==context['prior_public']['registry'] and a['institutions'][0]==context['prior_public']['institutions']
        and sha(a['canonical'][0])==context.get('target_public_canonical_sha256',A11_EXPECTED_PUBLIC_CANONICAL_SHA) and json.loads(a['canonical'][0])==context['target_public_canonical']
        and sha(a['slalom'][0])==A11_EXPECTED_PUBLIC_SLALOM_SHA,"A11 final public projection differs from exact candidate")
    slalom=json.loads(a['slalom'][0]);req(len(slalom['rows'])==364 and slalom['filings']==221
        and slalom['projection_pending_count']==13,"A11 final Slalom scope differs")
    return {"status":"a11_exact_live_readback_verified","changed_metadata_records":64,"retained_mirror_changes":19,
            "changed_documents":0,"r2_writes":0,"slalom_rows":364,"slalom_filings":221,"slalom_pending":13}
