// Independent point-in-time, public-PDF readback: not a Publisher authorization.
const proof = {
  "id": "doc-cz-dd-2026-10-06-ms-praha-18a17-18a23-dukazni-doplneni",
  "pdf": "/documents/justice-slalom/2026-10/098-podani-2026-10-06-ms-praha-18a17-18a23.pdf",
  "sha256": "b4a5b9c66e830db994c49697859182ee476d244c1ba886669e9bca5d437827f6",
  "size": 218699,
  "checkedAt": "2026-12-21T23:28:17+00:00",
  "hosts": [
    "cannainsider.eu",
    "www.cannainsider.eu"
  ]
};
export const jointFilingId=proof.id;
const directions={
 outgoing_from_user_or_alliance:'Odchozí podání',
 incoming_from_state_or_public_institution:'Příchozí od orgánu nebo veřejné instituce',
 incoming_from_private_institution:'Příchozí od soukromé instituce',
};
const relationNames={
 priloha_k:'příloha k', reakce_na:'reaguje na', navazuje_na:'navazuje na',
 souvisi:'souvisí s','souvisí':'souvisí s', doklada:'dokládá',
 reacts_to:'reaguje na', reaction_to:'reakce na', odpoved_na:'odpověď na', follows:'navazuje na', resolves:'řeší', ma_prilohu:'má přílohu', priloha:'příloha',
};
export const relationLabel=t=>Object.hasOwn(relationNames,t)?relationNames[t]:'Typ v registru: '+t;
// The drawer and graph must not turn a raw Godot edge into a procedural
// conclusion. Use the same explicit semantic vocabulary and endpoint proofs
// as the homepage, preserving the original edge type for provenance.
const godotMeaning=Object.freeze({
 DIRECT_DECISION:['Rozhodnutí o návrhu','Decision on request'],
 DIRECT_RESPONSE:['Přímá odpověď','Direct response'],
 DIRECT_RESPONSE_MULTI:['Společná reakce na více podání','Joint response to multiple filings'],
 PARTIAL_RESPONSE:['Dílčí odpověď','Partial response'],
 PROCEDURAL_STEP:['Procesní krok','Procedural step'],
 PARTIAL_ROUTING:['Dílčí postoupení','Partial referral'],
 ROUTING:['Postoupení pro nepříslušnost','Referral for lack of competence'],
 PROCEDURAL_ACK:['Potvrzení přijetí / evidence','Acknowledgement / registration'],
 PROCEDURAL_REPLY:['Procesní vyjádření','Procedural reply'],
 PROCEDURAL_SUPPLEMENT:['Procesní doplnění','Procedural supplement'],
 REMEDY_SUPPLEMENT:['Doplnění opravného prostředku','Supplement to an existing remedy'],
 SUPERVISORY_REQUEST:['Žádost o dohled / přezkum','Request for supervision / review'],
 FORMAL_REMEDY:['Formální opravný prostředek','Formal remedy'],
 PROCEDURAL_COMPLAINT:['Procesní stížnost','Procedural complaint'],
 OBJECTION_TO_HANDLING:['Námitka postupu','Objection to handling'],
 RECAPITULATION:['Rekapitulace / souvislost','Recapitulation / context'],
 EVIDENCE_CONTEXT:['Důkazní souvislost','Evidentiary context']
});
const stateMeaning=new Set(['DIRECT_DECISION','DIRECT_RESPONSE','DIRECT_RESPONSE_MULTI','PARTIAL_RESPONSE','PROCEDURAL_STEP','PARTIAL_ROUTING','ROUTING','PROCEDURAL_ACK','RECAPITULATION']);
const ownMeaning=new Set(['PROCEDURAL_REPLY','PROCEDURAL_SUPPLEMENT','REMEDY_SUPPLEMENT','SUPERVISORY_REQUEST','FORMAL_REMEDY','PROCEDURAL_COMPLAINT','OBJECTION_TO_HANDLING','EVIDENCE_CONTEXT']);
const IN='incoming_from_state_or_public_institution',OUT='outgoing_from_user_or_alliance';
export function relationEvidenceLabel(source,type,target,lang=globalThis.location?.search&&new URLSearchParams(globalThis.location.search).get('lang')==='en'?'en':'cs'){
 const state=source?.submissionSide===IN&&target?.submissionSide===OUT?source:target?.submissionSide===IN&&source?.submissionSide===OUT?target:null;
 const eventDate=state&&(state.verifiedIssueDate&&state.dateContext?.date?state.dateContext.date:state.date);
 if(!state||state.releaseExcluded||!['reakce_na','podani_na_ktere_organ_reaguje'].includes(type)||state.kind==='state_record_attachment'||
    (type==='podani_na_ktere_organ_reaguje'&&state===source)||typeof eventDate!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(eventDate)||eventDate<'2026-05-01')return relationLabel(type);
 const other=state===source?target:source,field=state===source||type==='podani_na_ktere_organ_reaguje'?'reaction':'remedy';
 const unknown=lang==='en'?'Recorded link; meaning not established':'Evidovaná vazba; význam nedoložen';
 const matches=(state.godotRelationEvidence??[]).filter(x=>x?.related_id===other.id&&x?.field===field);
 if(matches.length!==1)return unknown;
 const a=matches[0],allowed=field==='reaction'?stateMeaning:ownMeaning;
 const w=a.witness,o=a.other,docs=new Map([[state.id,state],[other.id,other]]),wd=docs.get(w?.document_id),od=docs.get(o?.document_id);
 const valid=(e,d)=>d&&!d.releaseExcluded&&typeof d.url==='string'&&/^\/documents\//.test(d.url)&&/^[a-f0-9]{64}$/.test(e?.pdf_sha256||'')&&e.pdf_sha256===d.publicSha;
 if(a.basis!=='source_page_review'||!allowed.has(a.semantic)||!Object.hasOwn(godotMeaning,a.semantic)||!w||!o||w.document_id===o.document_id||!valid(w,wd)||!valid(o,od)||!Number.isInteger(w.page)||w.page<1||(Number.isInteger(wd.publicPageCount)&&w.page>wd.publicPageCount))return unknown;
 return godotMeaning[a.semantic][lang==='en'?1:0]+' · '+(lang==='en'?'Evidence, p. ':'Důkaz, str. ')+w.page;
}
export function evidenceType(doc, fallback) {
 return doc.id===jointFilingId&&doc.kind==='user_submission'?'Důkazní doplnění':fallback;
}
export function evidenceDirection(doc){
 return Object.hasOwn(directions,doc.submissionSide)?directions[doc.submissionSide]:'Směr v registru neuveden';
}
export function publicationEvidence(doc){
 if(!doc.url)return doc.html?{state:'registered-html',label:'Veřejný HTML odkaz v registru; dostupnost zde neověřena'}:{state:'no-public-url',label:'Bez veřejného odkazu v registru'};
 if(doc.id===proof.id&&doc.url===proof.pdf&&doc.publicSha===proof.sha256)
  return {state:'matching-readback',label:'Ověřeno na obou adresách',proof};
 return {state:'registered-url',label:'Veřejný odkaz v registru; dostupnost zde neověřena'};
}
export function evidenceRelations(doc,docs){
 const byId=new Map(docs.map(x=>[x.id,x]));
 const outgoing=(doc.registerLinks??[]).map(x=>({kind:relationEvidenceLabel(doc,x.type,byId.get(x.target)),target:byId.get(x.target)??null}));
 const incoming=docs.flatMap(d=>(d.registerLinks??[]).filter(l=>l.target===doc.id)
  .map(l=>({kind:relationEvidenceLabel(d,l.type,doc),target:d})));
 return {outgoing,incoming};
}

// All explicit source triples, including a recorded edge to a missing target.
// A common case membership or reference never creates an explicit edge.
export function graphProjection(center,docs,context=false){
 const byId=new Map(docs.map(x=>[x.id,x])), byOther=new Map(), missing=[];
 const add=(source,type,target)=>{
  const outgoing=source===center.id, otherId=outgoing?target:source;
  const e={source,type,target,direction:outgoing?'outgoing':'incoming',label:relationEvidenceLabel(byId.get(source),type,byId.get(target))};
  if(!byId.has(otherId)){missing.push(e);return;}
  if(!byOther.has(otherId))byOther.set(otherId,{doc:byId.get(otherId),mode:'relation',edges:[]});
  byOther.get(otherId).edges.push(e);
 };
 for(const row of docs) for(const rel of row.registerLinks??[]){
  if(row.id===center.id||rel.target===center.id)add(row.id,rel.type,rel.target);
 }
 const explicit=new Set(byOther.keys());
 for(const item of byOther.values())item.label=item.edges.map(e=>e.direction==='incoming'?'tato listina → '+e.label+' → výchozí listina':'výchozí listina → '+e.label+' → tato listina').join('; ');
 if(context)for(const d of docs){
  if(d.id===center.id||explicit.has(d.id))continue;
  const ids=(center.caseIds??[]).filter(id=>(d.caseIds??[]).includes(id));
  const sharedRef=center.group&&d.group===center.group?center.group:(center.reference&&d.reference===center.reference?center.reference:null);
  if(ids.length||sharedRef)byOther.set(d.id,{doc:d,mode:'reference',edges:[],label:[ids.length?'společné kanonické členství: '+ids.join(', '):'',sharedRef?'společná značka: '+sharedRef:''].filter(Boolean).join('; ')});
 }
 return {items:[...byOther.values()],missing};
}

const graphEsc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function renderGraphEdge(e){return '<li data-edge-source="'+graphEsc(e.source)+'" data-edge-type="'+graphEsc(e.type)+'" data-edge-target="'+graphEsc(e.target)+'">'+graphEsc(e.source)+' → '+graphEsc(e.label)+' ['+graphEsc(e.type)+'] → '+graphEsc(e.target)+'</li>';}
