// Read-only consumer of the already published canonical snapshot. Never called by the publisher.
// Fallback translations for previously published records without public English metadata.
// Canonical translations always take precedence; future unknown titles remain marked as Czech.
const titleEn = Object.freeze({
  "doc-cz-dd-2026-10-30-kasacni-msp-18a23": "Cassation appeal to the Supreme Administrative Court against the rejection of the action against interference and the alternative action against administrative inaction, case 18 A 23/2026",
  "doc-cz-dd-2026-10-30-kasacni-ncoz-pp-18a17": "Cassation appeal against the rejection of the action against interference by the National Centre against Organised Crime and the Police Presidium",
  "doc-cz-dd-2026-11-01-os-prostejov-dukazni-doplneni": "Prostějov District Court – urgent supplementary evidence, preliminary inquiry and proposed witnesses before hearings on 30 November 2026",
  "doc-cz-dd-2026-10-28-nsz-kratke-shrnuti-trestniho-podnetu": "Supreme Public Prosecutor’s Office – two-page summary of the filing and response to requests concerning the criminal complaint of 10 October 2026",
  "doc-cz-dd-2026-11-23-os-praha4-10-c-69-2026-ct-doplneni": "Supplement to the claim against Czech Television before the first hearing on 24 November 2026",
  "doc-cz-batch-2026-11-24-11-trestni-stiznost-a-tabulka-okte": "Complaint about Police Presidium procedure and OKTE evidence table",
  "doc-cz-batch-2026-11-24-30-us-nalehavost-kolize-terminu": "Constitutional Court filing on urgency and scheduling conflict"
});
const institutionEn = Object.freeze({
  "CZ-NSZ": "Supreme Public Prosecutor’s Office",
  "CZ-OS-PRO": "Prostějov District Court",
  "CZ-OS-PHA4": "Prague 4 District Court",
  "CZ-PCR-PP": "Police Presidium of the Czech Republic",
  "CZ-CT": "Czech Television",
  "CZ-NSS": "Supreme Administrative Court",
  "CZ-US": "Constitutional Court"
});
// Exact page-bound role evidence describes the addressee, not a dispatch or
// delivery event. Legacy rows retain their historical metadata unless explicitly
// reconciled against the same PDF, same role and exact previous reference.
export function reviewedRecipientEvidence(d,r){
 const v=r?.recipient_evidence_v1;
 if(!v||v.basis!=='source_page_review'||v.pdf_sha256!==d.public?.sha256||
   !/^[a-f0-9]{64}$/.test(v.pdf_sha256||'')||!Number.isInteger(v.page)||v.page<1||
   (Number.isInteger(d.public.source_public_page_count)&&v.page>d.public.source_public_page_count))return null;
 return {recipient_basis:'source_page_review',recipient_source_page:v.page,recipient_source_sha256:v.pdf_sha256,
   recipient_delivery:'not_independently_verified',recipient_dispatch:'not_independently_verified'};
}
export function projectSlalom(registry, baseline, manifest, institutionRegistry) {
  const fail = m => { throw Error("Slalom projection: "+m); };
  const require = (ok,m) => {if(!ok)fail(m);};
  const dateOK = v => typeof v==="string" && /^\d{4}-\d{2}-\d{2}$/.test(v) && Number.isFinite(Date.parse(v+"T00:00:00Z")) && new Date(v+"T00:00:00Z").toISOString().slice(0,10)===v;
  const hex=v=>typeof v==="string"&&/^[a-f0-9]{64}$/.test(v);
  const pdfOK=v=>typeof v==="string"&&/^documents\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.pdf$/.test(v)&&!v.split("/").includes("..");
  const docs=registry.documents, old=baseline.rows, institutions=institutionRegistry.institutions;
  require(Array.isArray(docs)&&Array.isArray(old)&&Array.isArray(institutions)&&Array.isArray(manifest.public_pdf_links),"invalid snapshot");
  const byId=new Map(docs.map(d=>[d.id,d])), names=new Map(institutions.map(i=>[i.id,i])), paths=new Set(manifest.public_pdf_links);
  require(byId.size===docs.length&&names.size===institutions.length,"duplicate registry ID");
  const existing=new Set(old.map(r=>r.document_id)), rowIds=new Set(old.map(r=>r.id));
  require(rowIds.size===old.length&&existing.size===baseline.filings,"invalid baseline counts");
  const published=d=>d&&d.release_excluded!==true&&pdfOK(d.public?.pdf)&&paths.has(d.public.pdf)&&hex(d.public.sha256)&&/^published(?:;|$)/.test(d.public.verification_status||"");
  const rows=old.map(r=>{
    const d=byId.get(r.document_id);
    require(d&&d.submission_side==="outgoing_from_user_or_alliance"&&published(d)&&d.public.pdf===r.pdf&&d.public.sha256===r.pdf_sha256&&d.issue_date===r.date,"baseline disagrees with public registry: "+r.document_id);
    const result={...r},roles=d.justice_slalom?.recipients||d.recipients,matches=Array.isArray(roles)?roles.filter(v=>v?.institution_id===r.recipient_id&&v.role===r.role):[];
    if(matches.length===1){
      const chosen=matches[0],proof=reviewedRecipientEvidence(d,chosen);
      if(proof){
        Object.assign(result,proof);
        const prev=chosen.recipient_evidence_v1.reconcile_prior_reference;
        if(typeof prev==='string'&&prev&&chosen.reference===''&&
           (r.reference===prev||(r.reference===''&&r.related_reference===prev))){
          result.reference='';result.related_reference=prev;
        }
      }
    }
    return result;
  });
  const usedPaths=new Set(rows.map(r=>r.pdf)), usedHashes=new Set(rows.map(r=>r.pdf_sha256));
  const usedSources=new Set([...existing].map(id=>byId.get(id)?.public?.source_original_sha256).filter(hex));
  const pending=[], added=[];
  for(const d of docs){
    if(d.submission_side!=="outgoing_from_user_or_alliance"||existing.has(d.id)||!dateOK(d.issue_date)||d.issue_date<"2026-07-01")continue;
    const skip=reason=>pending.push({id:d.id,date:d.issue_date,reason});
    // A valid appeal or alliance submission is an independent filing too. Attachments and other document types remain pending, never inferred.
    if(!['user_submission','appeal','alliance_submission'].includes(d.document_type)){skip("not_independent_submission");continue;}
    if(!published(d)){skip("no_verified_public_pdf");continue;}
    if(!/^doc-[a-z0-9-]+$/.test(d.id)){skip("invalid_document_id");continue;}
    const recipients=d.justice_slalom?.recipients||d.recipients;
    if(!Array.isArray(recipients)||!recipients.length){skip("recipient_metadata_missing");continue;}
    if(recipients.some(r=>!r||typeof r!=='object')||new Set(recipients.map(r=>r.institution_id)).size!==recipients.length||recipients.some(r=>!names.has(r.institution_id)||!/^[A-Za-z0-9-]+$/.test(r.institution_id)||!["primary","copy","simultaneous","through"].includes(r.role)||!(r.subject_cs||d.user_title))){skip("recipient_metadata_incomplete");continue;}
    // A role that explicitly claims source-page evidence must not silently
    // become ordinary metadata if its exact PDF/page proof is invalid. Hold
    // this NEW filing atomically rather than exposing a partial recipient
    // set as complete. Independent valid filings and all baseline historic
    // rows retain their established identity; absent evidence on legitimate
    // legacy metadata is not the same as an invalid explicit proof.
    if(recipients.some(r=>Object.hasOwn(r,'recipient_evidence_v1')&&!reviewedRecipientEvidence(d,r))){skip("recipient_evidence_invalid");continue;}
    if(usedPaths.has(d.public.pdf)||usedHashes.has(d.public.sha256)||(hex(d.public.source_original_sha256)&&usedSources.has(d.public.source_original_sha256))){skip("possible_duplicate");continue;}
    const kind=hex(d.public.source_original_sha256)&&d.public.source_original_sha256===d.public.sha256?"original":"redacted_public_copy";
    const newRows=recipients.map((r,i)=>{
      const institution=names.get(r.institution_id);
      const oldName=old.find(x=>x.recipient_id===r.institution_id);
      return {id:d.id+"--"+r.institution_id,document_id:d.id,archive_number:d.justice_slalom?.archive_number??null,recipient_order:i,date:d.issue_date,recipient_id:r.institution_id,recipient_cs:institution.name_cs||institution.name,recipient_en:institution.name_en||institutionEn[r.institution_id]||oldName?.recipient_en||institution.name,role:r.role,reference:r.reference||"",...(r.basis==="owner_attestation"?{recipient_basis:r.basis}:{}),...(reviewedRecipientEvidence(d,r)||{}),...(typeof r.unit_cs==="string"&&r.unit_cs?{recipient_unit_cs:r.unit_cs}:{}),"subject_cs":r.subject_cs||d.user_title,subject_en:r.subject_en||d.title_en||titleEn[d.id]||null,pdf:d.public.pdf,pdf_sha256:d.public.sha256,pdf_kind:kind,projection_only:true,date_basis:"issue_date"};
    });
    require(newRows.every(r=>!rowIds.has(r.id)),"duplicate addressee row");
    for(const r of newRows){rowIds.add(r.id);rows.push(r);}
    existing.add(d.id);usedPaths.add(d.public.pdf);usedHashes.add(d.public.sha256);if(hex(d.public.source_original_sha256))usedSources.add(d.public.source_original_sha256);
    added.push(d.id);
  }
  rows.sort((a,b)=>b.date.localeCompare(a.date)||(b.archive_number??-1)-(a.archive_number??-1)||a.document_id.localeCompare(b.document_id)||a.recipient_order-b.recipient_order);
  rows.forEach((r,i)=>{r.number=rows.length-i;});
  return {schema_version:"readonly-1",filings:existing.size,rows,added,pending};
}
