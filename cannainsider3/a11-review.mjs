// Pure, review-only A11 candidate inside the existing codebase. No provider
// transport, file writes, production capsule or authorization. The existing
// Publisher continues to reject unknown production metadata lanes.
import {createHash} from 'node:crypto';
import {projectGodot,reviewedGodotSemantic} from './runtime-godot.mjs';
import {projectLiveSlalom} from './runtime-live-slalom-projection.mjs';
const pins=Object.freeze({
 canonical:'165221d9d1c800289814cbabb6a5c1ee2d0eb1e9abfff59bccc0f66d6d9eb93e',
 unified:'d1a5f94af9979089362ac1f66fabe79d8f34e4c8f89c3c12671abb73b5e4c833',
 slalom:'498bd8de6ad54b651f4ba6461952b548870b086251e370cefc402f922932e1a8',
 institutions:'041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',
 pairs:'ef30bde11ebf2d235646d3f1871b70d156b23443ddba57bfcd431fe2759d58f5',
 roles:'df59545c0be7e457e06cbcc06ff84705f3be6f36b75789f29c58ef5cc0b0a90e',
 missing:'298936dbd3ec75a369f7f51d34707722f15f5489a6796cf70ab20331c4bd9033',
 legacy:'cd22ac0d7d4c96b00d5cda6a178299ef48a6a36d0fd154c6db2c43c6de3f661f'
});
const hash=b=>createHash('sha256').update(b).digest('hex');
const demand=(v,m)=>{if(!v)throw Error('A11 review: '+m)};
const key=(a,b,c)=>[a,b,c].join('|');
const IN='incoming_from_state_or_public_institution',OUT='outgoing_from_user_or_alliance';
const ID=/^doc-[a-z0-9-]+$/,SHA=/^[a-f0-9]{64}$/,PDF=/^documents\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.pdf$/;
const exactKeys=(v,ks)=>v&&Object.keys(v).sort().join('|')===ks.slice().sort().join('|');
function proof(d,pdf,sha,page){
 demand(d&&d.release_excluded!==true&&PDF.test(pdf)&&SHA.test(sha)&&d.public?.pdf===pdf&&d.public.sha256===sha,'PDF identity differs');
 if(page!==undefined)demand(Number.isInteger(page)&&page>0&&(!Number.isInteger(d.public.source_public_page_count)||page<=d.public.source_public_page_count),'invalid source page');
}
const relTarget=r=>r.target_id||r.document_id||r.target;
const pairsOf=p=>new Map(p.rows.flatMap(r=>[...r.sources.map(d=>[key(r.doc.id,'reaction',d.id),{state:r.doc,related:d,field:'reaction'}]),...r.remedies.map(d=>[key(r.doc.id,'remedy',d.id),{state:r.doc,related:d,field:'remedy'}])]));
function appendEvidence(d,other,field,semantic,w,rest){
 const value={field,related_id:other.id,semantic,basis:'source_page_review',
  witness:{document_id:w.id,pdf_sha256:w.sha256,page:w.page},other:{document_id:rest.id,pdf_sha256:rest.sha256}};
 d.godot_relation_evidence_v1??=[];
 demand(!d.godot_relation_evidence_v1.some(x=>x.field===field&&x.related_id===other.id),'duplicate semantic pair');
 d.godot_relation_evidence_v1.push(value);
 demand(reviewedGodotSemantic(d,other,field).semantic===semantic,'unsupported semantic direction or evidence');
}
const roleProof=(d,sha,page,extra={})=>({basis:'source_page_review',pdf_sha256:sha,page,...extra});
const roleList=d=>d.justice_slalom?.recipients||d.recipients;
const noRoles=d=>!roleList(d)?.length&&!d.justice_slalom?.recipients&&!d.recipients;
function assertUnchanged(before,after,fields){
 const a=structuredClone(after);for(const field of fields){
  if(Object.hasOwn(before,field))a[field]=before[field];else delete a[field];
 }
 demand(JSON.stringify(a)===JSON.stringify(before),'unrelated canonical field changed');
}
/** Synthetic/local replay only. Never accept this output as production authority. */
export function buildA11Candidate(input,{scope,semanticOverrides={},missingSemantics={}}){
 const {canonical,unified,slalom,institutions,pairs,roles,missing,legacy}=input;
 const names=Array.isArray(institutions)?institutions:institutions.institutions;
 const original=projectGodot(canonical,unified,names),edges=pairsOf(original);
 demand(canonical.documents.length===scope.documents&&original.rows.length===scope.godot&&edges.size===scope.pairs&&pairs.length===scope.pairs,'unexpected predecessor scope');
 demand(slalom.rows.length===scope.slalomRows&&slalom.filings===scope.slalomFilings&&slalom.projection_pending_count===scope.slalomPending,'unexpected Slalom predecessor');
 const candidate=structuredClone(canonical),docs=new Map(candidate.documents.map(d=>[d.id,d])),oldDocs=original.byId,known=new Set(names.map(x=>x.id)),allowedChanges=new Map();
 const changed=(id,field)=>{if(!allowedChanges.has(id))allowedChanges.set(id,new Set());allowedChanges.get(id).add(field)};
 const seen=new Set(),pending=[];let classified=0;
 for(const l of pairs){
  const k=key(l.godot_row,l.current_field,l.target),v=edges.get(k);
  demand(v&&!seen.has(k)&&l.publish===false,'unknown, duplicate or authorized pair');seen.add(k);
  const old=docs.get(v.state.id),other=docs.get(v.related.id);
  if(l.state==='SOURCE_PAGE_REVIEW_CANDIDATE'){
   const w=l.witness,o=l.other_endpoint;demand(w&&o&&w.id!==o.id&&[old.id,other.id].includes(w.id)&&[old.id,other.id].includes(o.id),'unbound witness/other endpoint');
   proof(docs.get(w.id),w.pdf,w.sha256,w.page);proof(docs.get(o.id),o.pdf,o.registry_sha256);
   const semantic=Object.hasOwn(semanticOverrides,l.id)?semanticOverrides[l.id]:l.proposed_semantic;
   if(semantic!==null){appendEvidence(old,other,l.current_field,semantic,{id:w.id,sha256:w.sha256,page:w.page},{id:o.id,sha256:o.registry_sha256});changed(old.id,'godot_relation_evidence_v1');classified++}
   else pending.push({id:l.id,reason:'AMBIGUOUS_SOURCE_SCOPE'});
  }else{
   demand(['HOLD_A10_ENDPOINT','HOLD_TARGET_IDENTITY','HOLD_NO_PUBLIC_PDF_ENDPOINT'].includes(l.state),'unrecognized hold disposition');pending.push({id:l.id,reason:l.state});
  }
 }
 demand(seen.size===edges.size&&classified===scope.classified&&pending.length===scope.hold,'classification scope differs');
 const newSeen=new Set(),missingHolds=[];let addedMissing=0;
 for(const l of missing){
  demand(l.publish===false&&['OWNER_REVIEW_REQUIRED','HOLD_EXACT_REFERENCE'].includes(l.status)&&l.a10_duplicate===false&&l.latest_dual_host_readback===true&&l.candidate_type==='reakce_na'&&Array.isArray(l.current_types)&&!l.current_types.length,'missing pair not independently reviewed');
  const source=docs.get(l.source),target=docs.get(l.target);demand(source&&target&&source.id!==target.id,'missing endpoint');
  const pair=[source.id,target.id].sort().join('|');demand(!newSeen.has(pair),'duplicate new pair');newSeen.add(pair);
  demand(!(source.relations||[]).some(r=>relTarget(r)===target.id)&&!(target.relations||[]).some(r=>relTarget(r)===source.id),'relation already exists in either direction');
  for(const [d,e] of [[source,l.source_evidence],[target,l.target_evidence]]){demand(e?.id===d.id&&e.url==='https://cannainsider.eu/'+d.public?.pdf,'evidence URL mismatch');proof(d,d.public.pdf,e.sha256,e.page)}
  if(l.status==='HOLD_EXACT_REFERENCE'){missingHolds.push({id:l.id,reason:l.status});continue}
  const state=source.submission_side===IN?source:target,other=state===source?target:source,field=state===source?'reaction':'remedy';
  demand(state.submission_side===IN&&other.submission_side===OUT&&Object.hasOwn(missingSemantics,l.id),'new relation direction/meaning not reviewed');
  source.relations??=[];source.relations.push({type:'reakce_na',target_id:target.id});changed(source.id,'relations');
  appendEvidence(state,other,field,missingSemantics[l.id],{id:source.id,sha256:l.source_evidence.sha256,page:l.source_evidence.page},{id:target.id,sha256:l.target_evidence.sha256});
  changed(state.id,'godot_relation_evidence_v1');addedMissing++;
 }
 demand(addedMissing===scope.missing&&missingHolds.length===scope.missingHolds&&missing.length===scope.missing+scope.missingHolds,'new relation/hold count differs');
 const roleGroups=new Map(),oldIds=new Set(slalom.rows.map(r=>r.document_id)),roleKeys=new Set();
 for(const r of roles){
  const d=docs.get(r.document_id);demand(d&&ID.test(d.id)&&d.submission_side===OUT&&['user_submission','appeal','alliance_submission'].includes(d.document_type)&&d.issue_date===r.date,'not the reviewed filing');
  proof(d,r.pdf,r.pdf_sha256,r.source_page);
  demand(noRoles(d)&&!oldIds.has(d.id)&&known.has(r.institution_id)&&['primary','copy','simultaneous','through'].includes(r.role)&&r.publish===false&&r.provenance==='public_source_page_review'&&r.dispatch==='not independently verified'&&r.delivery==='not independently verified','unverified or duplicate recipient');
  demand(typeof r.reference==='string'&&typeof r.subject_cs==='string'&&r.subject_cs&&typeof r.subject_en==='string'&&r.subject_en,'invalid recipient values');
  const k=key(d.id,r.institution_id,'');demand(!roleKeys.has(k),'duplicate role');roleKeys.add(k);
  const arr=roleGroups.get(d.id)||[];demand(r.recipient_order===arr.length,'recipient order mismatch');
  arr.push({institution_id:r.institution_id,role:r.role,reference:r.reference,subject_cs:r.subject_cs,subject_en:r.subject_en,recipient_evidence_v1:roleProof(d,r.pdf_sha256,r.source_page)});
  roleGroups.set(d.id,arr);
 }
 demand(roles.length===scope.roles&&roleGroups.size===scope.roleDocs,'role scope differs');
 for(const [id,arr] of roleGroups){docs.get(id).recipients=arr;changed(id,'recipients')}
 // Canonical reconciliation of one already-projected role, not a new filing.
 const x=legacy.legacy_projection_only,d=docs.get(x?.document_id),base=slalom.rows.filter(r=>r.id===x?.id);
 demand(x&&legacy.existing_rows===scope.slalomRows&&legacy.canonical_role_reference_matches===scope.slalomRows-1&&base.length===1&&d&&noRoles(d)&&d.submission_side===OUT&&known.has(x.recipient_id)&&x.role==='primary'&&x.publish===false,'unreviewed role reconciliation');
 const prior=base[0];proof(d,x.source_pdf,x.sha256,x.page);
 demand(prior.document_id===d.id&&prior.recipient_id===x.recipient_id&&prior.role===x.role&&prior.reference===x.reference&&x.reference&&prior.pdf_sha256===x.sha256,'legacy projection identity differs');
 d.recipients=[{institution_id:x.recipient_id,role:'primary',reference:'',recipient_evidence_v1:roleProof(d,x.sha256,x.page,{reconcile_prior_reference:x.reference})}];changed(d.id,'recipients');
 // Check every non-target record and every non-whitelisted field.
 demand(candidate.documents.length===canonical.documents.length,'changed registry membership');
 for(const row of candidate.documents)assertUnchanged(oldDocs.get(row.id),row,allowedChanges.get(row.id)||[]);
 const godot=projectGodot(candidate,unified,names),newEdges=pairsOf(godot);
 demand(godot.rows.length===original.rows.length&&newEdges.size===edges.size+scope.missing&&[...edges.keys()].every(k=>newEdges.has(k)),'loss/duplication of raw Godot pairs');
 const projected=projectLiveSlalom(slalom,candidate,unified,names);
 demand(projected.rows.length===scope.slalomRows+scope.roles&&projected.filings===scope.slalomFilings+scope.roleDocs&&projected.projection_pending_count===scope.slalomPending-scope.roleDocs,'Slalom count mismatch');
 const byRow=new Map(projected.rows.map(r=>[r.id,r]));
 demand(byRow.size===projected.rows.length,'duplicated projected rows');
 const priorIds=new Set(slalom.rows.map(r=>r.id));demand(projected.rows.filter(r=>priorIds.has(r.id)).map(r=>r.id).join('|')===slalom.rows.map(r=>r.id).join('|'),'existing Slalom ordering changed');
 for(const r of slalom.rows){
  const n=byRow.get(r.id);demand(n,'lost old row');
  if(r.id===x.id)demand(n.role===r.role&&n.recipient_id===r.recipient_id&&n.pdf_sha256===r.pdf_sha256&&n.reference===''&&n.related_reference===r.reference,'legacy canonical role did not reconcile');
  else {const a={...r},b={...n};delete a.number;delete b.number;demand(JSON.stringify(a)===JSON.stringify(b),'unrelated existing Slalom row changed')}
 }
 return {status:'REVIEW_ONLY_NOT_AUTHORIZED_FOR_WRITE',production_authorized:false,canonical:candidate,godot,slalom:projected,
  counts:{classifications:classified,unknown:pending.length,newPairs:scope.missing,roles:scope.roles,roleDocs:scope.roleDocs,legacyRoles:1,missingHolds:missingHolds.length},pending,missingHolds};
}
// The actual A11 attached source ledger is pinned byte-for-byte; tests use
// buildA11Candidate only with synthetic data. No production authorization.
export function prepareA11Review(raw){
 demand(exactKeys(raw,Object.keys(pins)),'unexpected review inputs');
 const input={};
 for(const [k,v] of Object.entries(pins)){demand(Buffer.isBuffer(raw[k])&&hash(raw[k])===v,'sealed '+k+' differs');input[k]=JSON.parse(raw[k])}
 return buildA11Candidate(input,{scope:{documents:492,godot:220,pairs:89,classified:61,hold:28,missing:2,missingHolds:2,roles:15,roleDocs:9,slalomRows:349,slalomFilings:212,slalomPending:22},
  semanticOverrides:{G066:'ROUTING',G043:null},
  missingSemantics:{'A07-R01':'PROCEDURAL_ACK','A07-R02':'PROCEDURAL_REPLY'}});
}
