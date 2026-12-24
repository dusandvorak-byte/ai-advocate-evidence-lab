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
 const name=relationLabel;
 const outgoing=(doc.registerLinks??[]).map(x=>({kind:name(x.type),target:byId.get(x.target)??null}));
 const incoming=docs.flatMap(d=>(d.registerLinks??[]).filter(l=>l.target===doc.id)
  .map(l=>({kind:name(l.type),target:d})));
 return {outgoing,incoming};
}

// All explicit source triples, including a recorded edge to a missing target.
// A common case membership or reference never creates an explicit edge.
export function graphProjection(center,docs,context=false){
 const byId=new Map(docs.map(x=>[x.id,x])), byOther=new Map(), missing=[];
 const add=(source,type,target)=>{
  const outgoing=source===center.id, otherId=outgoing?target:source;
  const e={source,type,target,direction:outgoing?'outgoing':'incoming',label:relationLabel(type)};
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
