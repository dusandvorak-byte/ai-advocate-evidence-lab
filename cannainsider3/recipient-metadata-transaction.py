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
