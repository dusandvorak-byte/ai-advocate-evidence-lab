"""Typed date-only projection; no provider access, authorization or mutation."""
import copy
import datetime
import hashlib
import json
import re
from zoneinfo import ZoneInfo
HEX=re.compile(r'^[0-9a-f]{64}$')
COMMIT=re.compile(r'^[0-9a-f]{40}$')
ID=re.compile(r'^doc-[a-z0-9-]+$')
PATH=re.compile(r'^/documents/[A-Za-z0-9._/-]+\.pdf$')
HOSTS=['https://cannainsider.eu','https://www.cannainsider.eu']
PUBLICATION_BASIS='successful_protected_production_append_readback_both_hosts'
FIELDS=('publication_verified_at','publication_verified_date','publication_verification')
def require(c,m):
    if not c:raise ValueError(m)
def match(rx,x):return isinstance(x,str) and rx.fullmatch(x) is not None
def utc_and_prague(value):
    require(isinstance(value,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z',value),'invalid UTC readback timestamp')
    try:t=datetime.datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError as exc:raise ValueError('invalid UTC readback timestamp') from exc
    return t.astimezone(ZoneInfo('Europe/Prague')).date().isoformat()
def validate_ledger(ledger,anchor):
    require(ledger.get('schema')=='cannainsider-publication-verification-review-v1' and ledger.get('review_only') is True and ledger.get('publication_authorized') is False,'not a review-only evidence ledger')
    require(ledger['anchor']['target_revision']==anchor and match(COMMIT,anchor),'stale review anchor; rebind exact current revision before preparing')
    batches={}
    for b in ledger['verified_batches']:
        k=b.get('workflow_run')
        require(type(k) is int and k>0 and k not in batches and b['verified_hosts']==HOSTS and b['authenticated_successful_push'] is True and b['exact_one_commit_diff'] is True and b['exact_current_manifest_group'] is True,'unproven or duplicate production batch')
        require(all(match(HEX,b.get(f)) for f in ('receipt_zip_sha256','receipt_json_sha256','manifest_zip_sha256','manifest_sha256','capsule_sha256')) and all(match(COMMIT,b.get(f)) for f in ('authorization_commit','source_sha','baseline_revision','target_revision')),'invalid exact batch identities')
        require(type(b['receipt_artifact_id']) is int and b['receipt_artifact_id']>0 and type(b['manifest_artifact_id']) is int and b['manifest_artifact_id']>0 and b['verified_in_prague_date']==utc_and_prague(b['verified_at']) and type(b['document_count']) is int and b['document_count']>0,'unverified date or artifact identity')
        batches[k]=b
    records={};counts={k:0 for k in batches}
    for r in ledger['verified_records']:
        key=r.get('id');b=batches.get(r.get('workflow_run'))
        require(match(ID,key) and key not in records and b is not None and r.get('basis')==PUBLICATION_BASIS and match(PATH,r.get('pdf')) and all(x not in ('.','..') for x in r['pdf'].split('/')) and match(HEX,r.get('pdf_sha256')),'unproven or duplicate dated record')
        require(r['verified_publication_at']==b['verified_at'] and r['verified_publication_date_prague']==b['verified_in_prague_date']==utc_and_prague(r['verified_publication_at']) and r['receipt_json_sha256']==b['receipt_json_sha256'] and r['target_revision']==b['target_revision'],'record does not bind exact readback batch')
        counts[r['workflow_run']]+=1;records[key]=(r,b)
    require(all(counts[k]==b['document_count'] for k,b in batches.items()),'receipt batch record coverage differs')
    return records

ORDER="doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021"
PARENT="doc-cz-pcr-krpt-2026-08-20-krpt-203594-7-cj-2026-0700kr"
PDF="/documents/report-04082026-010/67-krpt-priloha-rr-ku-54-2021.pdf"
SHA="e48f9ef213cc03f3151cf5cf863d6a79e4d510e2d039e3d8aa5b792df7ec2c14"
OLD="2026-08-20"; NEW="2021-11-11"
BASIS="recorded_received_date_and_covering_police_reply_not_issue_date"
PROOF={"basis":"verified_public_text_transcription_not_original","pdf_sha256":SHA,"page":1,"quote":"ze dne 11. listopadu 2021,"}
ISSUE={"issue_date":NEW,"issue_date_evidence":PROOF,"timeline_date":OLD,"timeline_date_basis":BASIS}
CAP={"schema_version","source_sha","prior_release_sha","prior_worker_version","documents","date_corrections"}
def req(ok,why):
    if not ok: raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def unique(pairs):
    out={}
    for k,v in pairs:
        req(k not in out,"duplicate JSON key");out[k]=v
    return out
def load(raw):
    req(isinstance(raw,bytes) and 0<len(raw)<=32*1024*1024,"invalid metadata proof bytes")
    return json.loads(raw,object_pairs_hook=unique)
def by_id(reg):
    rows=reg["documents"];out={d["id"]:d for d in rows}
    req(len(out)==len(rows) and all(match(ID,k) for k in out),"duplicate or invalid document identity")
    return out
def reviewed_corrections(ledger_raw):
    ledger=load(ledger_raw)
    recs=validate_ledger(ledger,ledger["anchor"]["target_revision"])
    changes=[]
    for key,(r,b) in recs.items():
        fields={"publication_verified_at":r["verified_publication_at"],"publication_verified_date":r["verified_publication_date_prague"],
          "publication_verification":{"basis":PUBLICATION_BASIS,"workflow_run":b["workflow_run"],"receipt_artifact_id":b["receipt_artifact_id"],
          "receipt_zip_sha256":b["receipt_zip_sha256"],"receipt_json_sha256":b["receipt_json_sha256"],
          "target_revision":b["target_revision"],"pdf_sha256":r["pdf_sha256"],"verified_hosts":b["verified_hosts"]}}
        changes.append({"kind":"publication_readback","id":key,"pdf":r["pdf"],"sha256":r["pdf_sha256"],"prior_issue_date":r["issue_date"],"new_fields":fields})
    req(ORDER not in recs,"unexpected duplicate order evidence")
    changes.append({"kind":"issue_date_precision","id":ORDER,"pdf":PDF,"sha256":SHA,"prior_issue_date":OLD,"new_fields":ISSUE})
    return {"publication_review_sha256":digest(ledger_raw),"corrections":sorted(changes,key=lambda row:row["id"])}
def order_context(row,index):
    parent=index.get(PARENT,{})
    return (row.get("received_date")==OLD and row.get("document_type")=="state_record"
        and row.get("submission_side")=="incoming_from_state_or_public_institution"
        and row.get("public",{}).get("verification_status")=="generated_public_copy_from_verified_text; not_byte_identical_original"
        and {"type":"priloha_k","target_id":PARENT} in row.get("relations",[])
        and parent.get("issue_date")==OLD and parent.get("received_date")==OLD
        and parent.get("reference")=="KRPT-203594-7/ČJ-2026-0700KR")
def corrected_registry(cap,prior):
    req(set(cap)==CAP and cap.get("documents")==[],"not a typed date capsule")
    changes=cap["date_corrections"]["corrections"];patches={r["id"]:r for r in changes};old=by_id(prior)
    req(len(patches)==len(changes) and set(patches)<=set(old),"date correction IDs changed")
    result=[]
    for key,row in old.items():
        c=patches.get(key)
        if c is None:result.append(row);continue
        pub=row.get("public",{});fields=c["new_fields"]
        req(row.get("release_excluded") is not True and pub.get("pdf")==c["pdf"][1:] and pub.get("sha256")==c["sha256"],
           "date correction PDF identity changed")
        if c["kind"]=="publication_readback":
            req(set(fields)==set(FIELDS) and row.get("issue_date")==c["prior_issue_date"]
                and re.match(r"^published(?:;|$)",pub.get("verification_status",""))
                and row.get("publication_date") is None,"existing publication or source date conflicts")
            present={k:row[k] for k in FIELDS if k in row}
            req(not present or present==fields,"verified publication metadata changed")
        elif c["kind"]=="issue_date_precision":
            req(key==ORDER and fields==ISSUE and order_context(row,old),"order provenance or batch context changed")
            present={k:row[k] for k in ISSUE if k in row}
            req(present==fields or present=={"issue_date":OLD},"existing order date metadata differs")
        else: raise ValueError("unapproved date correction type")
        result.append({**row,**copy.deepcopy(fields)})
    return {**prior,"documents":result}
def verify_exact_delta(cap,prior,target):
    req(corrected_registry(cap,prior)==target,"unexpected canonical date delta");return True
def corrected_manifest(cap,prior_raw_d1,target_raw_d1,manifest):
    verify_exact_delta(cap,prior_raw_d1,target_raw_d1)
    old,new=by_id(prior_raw_d1),by_id(target_raw_d1)
    selected={r["id"] for r in cap["date_corrections"]["corrections"]}
    no_origin=lambda row:{k:v for k,v in row.items() if k!="publication_origin"}
    docs=[];seen=set()
    for entry in manifest["documents"]:
        key=entry["canonical"]["id"]
        req(key not in seen and key in old and entry["canonical"]==no_origin(old[key]),"retained manifest differs from exact D1 baseline")
        docs.append({**entry,"canonical":no_origin(new[key])} if key in selected else entry);seen.add(key)
    return {**manifest,"documents":docs}
def corrected_unified(cap,prior,target_canonical):
    """Only transport issue_date changes on order row. Generic date remains the
    evidence chronology. Publication verification fields belong to canonical."""
    ids=by_id(prior);canonical=by_id(target_canonical)
    req(set(ids)==set(canonical),"unified/canonical identity differs")
    changed=[]
    for key,row in ids.items():
        doc=canonical[key];pub=doc.get("public",{});path=pub.get("pdf")
        req(row.get("pdf")==("/"+path if path else None)
            and (not path or row.get("sha256")==pub.get("sha256")),"unified PDF identity differs")
        if key==ORDER:
            req(row.get("issue_date") in (OLD,NEW) and doc.get("issue_date")==NEW,"unified order issue date differs")
            changed.append({**row,"issue_date":NEW})
        else:
            req(row.get("issue_date")==doc.get("issue_date"),"unified source date differs")
            changed.append(row)
    return {**prior,"documents":changed}
