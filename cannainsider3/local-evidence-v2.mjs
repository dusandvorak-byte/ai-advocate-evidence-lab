// Private evidence handoff v2. Pure verification only, never production authority.
// Caller must supply independently trusted/pinned receipt digests from the private
// control plane, not from request JSON. This adapter does NOT authenticate a local
// author or turn supplementary checks into the existing production deep audit.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const hash=x=>createHash('sha256').update(x).digest('hex');
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const labels=['identity','precheck','linked','structure','metadata','registry','consent'];
function checked(bytes,pin){
 assert.ok(Buffer.isBuffer(bytes)&&bytes.length>0&&bytes.length<=1024*1024,'Invalid evidence bytes');
 assert.ok(digest(pin)&&hash(bytes)===pin,'Untrusted or changed evidence');
 const obj=JSON.parse(bytes.toString('utf8'));assert.ok(obj&&typeof obj==='object'&&!Array.isArray(obj));
 return obj;
}
function index(rows,key){
 assert.ok(Array.isArray(rows)&&rows.length>0);
 const map=new Map();
 for(const r of rows){const k=r[key];assert.ok(typeof k==='string'&&k&&!map.has(k),'Duplicate/missing identity');map.set(k,r);}
 return map;
}
export function inspectLocalEvidenceV2({evidence,trustedDigests,artifacts}){
 assert.deepEqual(Object.keys(evidence).sort(),[...labels].sort());
 assert.deepEqual(Object.keys(trustedDigests).sort(),[...labels].sort());
 const e=Object.fromEntries(labels.map(k=>[k,checked(evidence[k],trustedDigests[k])]));
 const {identity,precheck,linked,structure,metadata,registry,consent}=e;
 assert.equal(identity.schema,'policy-identity-comparison-v1');
 assert.equal(identity.local_canonical_policy_matches_authenticated_ci,true);
 assert.equal(identity.policy_identity_match_proof_only,true);
 assert.equal(linked.schema,'policy-linked-local-precheck-v1');
 assert.equal(linked.policy_identity_receipt_sha256,trustedDigests.identity);
 assert.equal(linked.preliminary_receipt_sha256,trustedDigests.precheck);
 assert.equal(linked.owner_consent_sha256,trustedDigests.consent);
 assert.equal(linked.authenticated_policy_file_matches_precheck,true);
 assert.equal(precheck.policy_file_sha256,identity.local_policy_file_sha256);
 assert.ok(digest(precheck.policy_file_sha256));
 assert.equal(linked.preliminary_policy_matches,0);
 assert.equal(metadata.owner_consent_sha256,trustedDigests.consent);
 assert.equal(metadata.staging_sha256,trustedDigests.registry);
 assert.equal(registry.owner_conditional_consent_sha256,trustedDigests.consent);
 assert.equal(structure.schema,'local-qpdf-library-structure-confirmation-v2');
 assert.equal(structure.malware_scan,false);
 assert.equal(structure.linux_sealed_qpdf_check,false);
 assert.equal(structure.poppler_check,false);
 assert.equal(precheck.policy_authenticated,false);
 assert.equal(precheck.qpdf_sealed_scan_performed,false);
 assert.equal(precheck.malware_scan_performed,false);
 assert.equal(linked.existing_required_deep_inspection_completed,false);
 assert.equal(linked.effective_v2_production_active,false);
 assert.equal(consent.owner_conditional_consent,true);
 for(const x of [identity,precheck,linked,metadata,registry,structure])assert.equal(x.publication_authorized??x.production_authorized,false);
 assert.equal(consent.production_authorized,false);
 const m=index(metadata.items,'id'),d=index(registry.documents,'id'),p=index(precheck.items,'sha256'),s=index(structure.rows,'sha256'),c=index(consent.items,'public_candidate_sha256');
 assert.ok(artifacts instanceof Map);
 const n=m.size;
 assert.ok(n===d.size&&n===p.size&&n===s.size&&n===c.size&&n===artifacts.size&&n===linked.exact_copies_verified,'Evidence scope mismatch');
 const seen=new Set(),rows=[];
 for(const [id,r] of m){
   const doc=d.get(id),a=artifacts.get(id),h=r.public_sha256,src=r.source_sha256;
   assert.ok(doc&&a&&digest(h)&&digest(src)&&!seen.has(h),'Unknown or duplicate document');
   seen.add(h);
   assert.ok(Buffer.isBuffer(a.sourceBytes)&&Buffer.isBuffer(a.publicBytes),'Exact bytes required');
   assert.equal(hash(a.sourceBytes),src);assert.equal(hash(a.publicBytes),h);
   assert.equal(doc.public.sha256,h);assert.equal(doc.public.source_original_sha256,src);
   assert.equal(doc.public.source_original_size_bytes,a.sourceBytes.length);
   assert.equal(doc.public.source_public_size_bytes,a.publicBytes.length);
   assert.equal(doc.issue_date,r.issue_date);assert.equal(doc.received_date,r.received_date);
   assert.equal(doc.reference,r.reference);
   assert.equal(r.source_and_copy_integrity_verified,true);assert.equal(r.exact_owner_consent_verified,true);assert.equal(r.live_duplicate,false);
   assert.equal(r.production_authorized,false);
   const pr=p.get(h),st=s.get(h),co=c.get(h);
   assert.ok(pr&&st&&co,'Missing checks');
   assert.equal(co.source_sha256,src);assert.equal(co.date,r.issue_date);
   assert.equal(pr.preliminary_no_hits,true);
   for(const k of ['raw_hit_count','text_hit_count','decoded_object_hit_count'])assert.equal(pr[k],0);
   assert.equal(st.local_structural_precheck_pass,true);
   assert.equal(st.active_content_hits,0);assert.equal(st.qpdf_warning_count,0);
   assert.ok(Number.isInteger(r.pdf_pages)&&r.pdf_pages>0);
   assert.equal(pr.pages,r.pdf_pages);assert.equal(st.pages,r.pdf_pages);
   rows.push(Object.freeze({id,sourceSha256:src,publicSha256:h,issueDate:r.issue_date,
     privacyEvidenceSha256:trustedDigests.linked,structureEvidenceSha256:trustedDigests.structure,
     metadataEvidenceSha256:trustedDigests.metadata,reviewMode:'owner-with-documented-privacy-checks',
     malwareScanStatus:'not-performed',localEvidenceConsistent:true,publicationAuthorized:false}));
 }
 return Object.freeze({scope:'private-v2-evidence-handoff-only',rows:Object.freeze(rows),
  independentEvidenceVerified:false,existingProductionAuditSatisfied:false,publicationAuthorized:false});
}
