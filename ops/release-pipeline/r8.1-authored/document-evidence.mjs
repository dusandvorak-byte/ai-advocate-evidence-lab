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
const citationType='odkazuje_na';
export function citationProof(source,target){
 if(!source||!target||source.id===target.id)return null;
 const rows=source.documentRelationEvidence,links=source.registerLinks;
 if(!Array.isArray(rows)||!Array.isArray(links)||links.filter(x=>x?.type===citationType&&x.target===target.id).length!==1)return null;
 const matches=rows.filter(x=>x?.target_id===target.id);
 if(matches.length!==1)return null;
 const x=matches[0],valid=(d,h,p)=>!d.releaseExcluded&&typeof d.url==='string'&&d.url.startsWith('/documents/')&&h===d.publicSha&&/^[a-f0-9]{64}$/.test(h||'')&&Number.isSafeInteger(p)&&p>0&&p<=10000&&(!Number.isInteger(d.publicPageCount)||p<=d.publicPageCount);
 return x.type===citationType&&x.basis==='source_page_review'&&valid(source,x.source_sha256,x.source_page)&&valid(target,x.target_sha256,x.target_page)?x:null;
}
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
 JUDICIAL_CHALLENGE:['Žaloba proti rozhodnutí','Action challenging a decision'],
 PROCEDURAL_COMPLAINT:['Procesní stížnost','Procedural complaint'],
 OBJECTION_TO_HANDLING:['Námitka postupu','Objection to handling'],
 RECAPITULATION:['Rekapitulace / souvislost','Recapitulation / context'],
 EVIDENCE_CONTEXT:['Důkazní souvislost','Evidentiary context']
});
const stateMeaning=new Set(['DIRECT_DECISION','DIRECT_RESPONSE','DIRECT_RESPONSE_MULTI','PARTIAL_RESPONSE','PROCEDURAL_STEP','PARTIAL_ROUTING','ROUTING','PROCEDURAL_ACK','RECAPITULATION']);
const ownMeaning=new Set(['PROCEDURAL_REPLY','PROCEDURAL_SUPPLEMENT','REMEDY_SUPPLEMENT','SUPERVISORY_REQUEST','FORMAL_REMEDY','JUDICIAL_CHALLENGE','PROCEDURAL_COMPLAINT','OBJECTION_TO_HANDLING','EVIDENCE_CONTEXT']);
const IN='incoming_from_state_or_public_institution',OUT='outgoing_from_user_or_alliance';
const english=()=>globalThis.location?.search&&new URLSearchParams(globalThis.location.search).get('lang')==='en';
export function relationEvidenceLabel(source,type,target,lang=english()?'en':'cs'){
 if(type==='navazuje_na'&&lang==='en')return 'follows up on';
 if(type===citationType){
  const proof=citationProof(source,target);
  return proof?(lang==='en'?'Documentary reference · source p. ':'Důkazní odkaz · zdroj str. ')+proof.source_page+(lang==='en'?', target p. ':', cíl str. ')+proof.target_page:(lang==='en'?'Recorded reference; source proof unavailable':'Evidovaný odkaz; zdrojový důkaz nedoložen');
 }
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
 if(a.semantic==='JUDICIAL_CHALLENGE'&&w.document_id!==other.id)return unknown;
 return godotMeaning[a.semantic][lang==='en'?1:0]+' · '+(lang==='en'?'Evidence, p. ':'Důkaz, str. ')+w.page;
}
export function evidenceType(doc,fallback,lang='cs'){
 const en=lang==='en',kind=doc.classification?.subtype,basis=doc.classification?.typingBasis;
 if(basis==='explicit_authorship_basis'&&kind==='author_letter')return en?'Author’s letter · context':'Autorský dopis · kontext';
 if(basis==='reviewed_public_copy_exact_hash'&&kind==='analysis')return en?'Author’s analysis':'Autorská analýza';
 if(basis==='reviewed_public_copy_exact_hash'&&kind==='cassation_complaint')return en?'Cassation complaint (document type)':'Kasační stížnost (druh listiny)';
 return doc.id===jointFilingId&&doc.kind==='user_submission'?(en?'Evidence supplement':'Důkazní doplnění'):fallback;
}
export function evidenceDirection(doc,lang='cs'){
 const en=lang==='en',basis=doc.classification?.typingBasis;
 if(doc.classification?.family==='author_content'&&['explicit_authorship_basis','reviewed_public_copy_exact_hash'].includes(basis))return en?'Author content; dispatch not established':'Autorský obsah; odeslání nedoloženo';
 if(en)return ({outgoing_from_user_or_alliance:'Outgoing from the author or alliance',incoming_from_state_or_public_institution:'Incoming from a public authority or institution',incoming_from_private_institution:'Incoming from a private institution'})[doc.submissionSide]||'Direction not recorded';
 return Object.hasOwn(directions,doc.submissionSide)?directions[doc.submissionSide]:'Směr v registru neuveden';
}
export function publicationEvidence(doc){
 if(!doc.url)return doc.html?{state:'registered-html',label:'Veřejný HTML odkaz v registru; dostupnost zde neověřena'}:{state:'no-public-url',label:'Bez veřejného odkazu v registru'};
 if(doc.id===proof.id&&doc.url===proof.pdf&&doc.publicSha===proof.sha256)
  return {state:'matching-readback',label:'Ověřeno na obou adresách',proof};
 return {state:'registered-url',label:'Veřejný odkaz v registru; dostupnost zde neověřena'};
}
// Separate truthful navigation from the general case graph. Neither common
// file/reference/date nor archive position creates a parent-child relationship.
export function attachmentContext(doc,docs){
 const byId=new Map(docs.filter(d=>!d.releaseExcluded).map(d=>[d.id,d]));
 const attachment=d=>['state_record_attachment','user_submission_attachment'].includes(d.kind);
 const parentsOf=d=>{
  if(!attachment(d))return [];
  const ids=new Set((d.registerLinks??[]).filter(r=>r.type==='priloha_k').map(r=>r.target));
  if(d.attachmentParent)ids.add(d.attachmentParent);
  return [...ids].filter(id=>id!==d.id&&byId.has(id));
 };
 return {parents:parentsOf(doc).map(id=>byId.get(id)),children:[...byId.values()].filter(d=>d.id!==doc.id&&parentsOf(d).includes(doc.id))};
}
export function evidenceRelations(doc,docs){
 const byId=new Map(docs.map(x=>[x.id,x]));
 const one=(source,type,target,displayTarget)=>{
  const proof=type===citationType?citationProof(source,target):null;
  return {kind:relationEvidenceLabel(source,type,target),target:displayTarget,...(proof?{sourceEvidence:{url:source.url,page:proof.source_page},targetEvidence:{url:target.url,page:proof.target_page}}:{})};
 };
 const outgoing=(doc.registerLinks??[]).map(x=>one(doc,x.type,byId.get(x.target),byId.get(x.target)??null));
 const incoming=docs.flatMap(d=>(d.registerLinks??[]).filter(l=>l.target===doc.id).map(l=>one(d,l.type,doc,d)));
 return {outgoing,incoming};
}

// All explicit source triples, including a recorded edge to a missing target.
// A common case membership or reference never creates an explicit edge.
export function graphProjection(center,docs,context=false,filter='all'){
 const byId=new Map(docs.map(x=>[x.id,x])), byOther=new Map(), missing=[];
 const add=(source,type,target)=>{
  if(filter!=='all'&&(filter==='citation')!==(type===citationType))return;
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
 const en=english(),here=en?'related record':'tato listina',centerName=en?'central record':'výchozí listina';
 for(const item of byOther.values())item.label=item.edges.map(e=>[e.direction==='incoming'?here:centerName,e.label,e.direction==='incoming'?centerName:here].join(' → ')).join('; ');
 if(context&&filter==='all')for(const d of docs){
  if(d.id===center.id||explicit.has(d.id))continue;
  const ids=(center.caseIds??[]).filter(id=>(d.caseIds??[]).includes(id));
  const sharedRef=center.group&&d.group===center.group?center.group:(center.reference&&d.reference===center.reference?center.reference:null);
  if(ids.length||sharedRef)byOther.set(d.id,{doc:d,mode:'reference',edges:[],label:[ids.length?(en?'shared case membership: ':'společné kanonické členství: ')+ids.join(', '):'',sharedRef?(en?'shared reference: ':'společná značka: ')+sharedRef:''].filter(Boolean).join('; ')});
 }
 return {items:[...byOther.values()],missing};
}

const graphEsc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export function renderGraphEdge(e){return '<li data-edge-source="'+graphEsc(e.source)+'" data-edge-type="'+graphEsc(e.type)+'" data-edge-target="'+graphEsc(e.target)+'">'+graphEsc(e.source)+' → '+graphEsc(e.label)+' ['+graphEsc(e.type)+'] → '+graphEsc(e.target)+'</li>';}
