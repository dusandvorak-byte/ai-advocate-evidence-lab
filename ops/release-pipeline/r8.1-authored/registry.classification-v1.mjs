import {CURATED} from './curated-labels.mjs';
const ID=/^[a-zA-Z0-9_-]{1,200}$/;
const CASE_ID=/^[^\x00-\x1f\x7f]{1,250}$/u;
const DATE=/^\d{4}-\d{2}-\d{2}$/;
const TYPES=new Set(['state_record','user_submission','state_record_attachment','appeal','official_response','user_submission_attachment','court_order','alliance_submission','private_institution_reply','author_analysis']);
const LABELS=new Map(CURATED.map(d=>[d.id,d]));
const WORKER_VERSION=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
const LINK_TYPES=new Set(['priloha_k','reakce_na','navazuje_na']);
function requireValue(value,message){if(!value)throw Error(message);}
function verifiedDate(value) {
  if(value==null||value==='')return null;
  requireValue(typeof value==='string' && DATE.test(value), 'Invalid date');
  const d=new Date(value+'T00:00:00Z');
  requireValue(Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===value,'Invalid date');
  return value;
}
// Only explicit publication verification metadata may be shown. It is not
// the first-publication date. Missing, inconsistent or non-UTC values are
// omitted without changing the document date or blocking the registry.
export function verifiedPublicationDate(canonical,unified){
 const sources=[canonical,canonical?.public,unified].filter(Boolean);
 const supplied=key=>sources.filter(x=>Object.hasOwn(x,key)).map(x=>x[key]);
 const at=supplied('publication_verified_at'),day=supplied('publication_verified_date');
 if(!at.length||!day.length||!at.every(v=>v===at[0])||!day.every(v=>v===day[0]))return null;
 const timestamp=at[0],date=day[0];
 if(typeof timestamp!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?(?:Z|\+00:00)$/.test(timestamp)||typeof date!=='string'||!DATE.test(date))return null;
 try{
  const instant=new Date(timestamp);if(!Number.isFinite(instant.getTime())||instant.toISOString().slice(0,19)!==timestamp.slice(0,19))return null;
  verifiedDate(date);
  const parts=new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Prague',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(instant);
  const fields=Object.fromEntries(parts.map(p=>[p.type,p.value]));if(`${fields.year}-${fields.month}-${fields.day}`!==date)return null;
  return {at:timestamp,date};
 }catch{return null;}
}
function index(registry) {
  const rows=registry?.documents;
  requireValue(Array.isArray(rows)&&rows.length>0&&rows.length<=10000,'Incomplete or oversized registry');
  const map=new Map();
  for(const row of rows){
    requireValue(typeof row?.id==='string'&&ID.test(row.id)&&!map.has(row.id),'Malformed or duplicate ID');
    map.set(row.id,row);
  }
  return map;
}
const text=(value,n)=>typeof value==='string'?value.trim().slice(0,n):'';
function pdfPath(value){
  if(!value)return null;
  requireValue(typeof value==='string'&&/^\/documents\/[\p{L}\p{N}_./%-]+\.pdf$/iu.test(value),'Unexpected PDF URL');
  let decoded;try{decoded=decodeURIComponent(value)}catch{throw Error('Invalid PDF encoding')}
  requireValue(/^\/documents\/[\p{L}\p{N}_./-]+\.pdf$/iu.test(decoded)&&!decoded.split('/').slice(1).some(x=>!x||x==='.'||x==='..'),'Unexpected PDF URL');
  return value;
}
function publicHtml(value){
  if(!value)return null;
  requireValue(typeof value==='string','Invalid HTML URL');
  const path='/'+value.replace(/^\/+/, '').replace(/^web\//,'');
  requireValue(/^\/listiny\/[\p{L}\p{N}_./%-]+\.html$/iu.test(path)&&/^\/listiny\/[\p{L}\p{N}_./-]+\.html$/iu.test(decodeURIComponent(path))&&!decodeURIComponent(path).split('/').slice(1).some(x=>!x||x==='.'||x==='..'),'Unexpected HTML URL');
  return path;
}
// Display only: canonical institution IDs remain the keys for filtering.
export function institutionDisplay(doc,language='cs'){
 if(doc.identityReview)return language==='en'?'Recorded institution disputed':'Evidovaná instituce je sporná';
 const value=doc.institutionDisplay;
 if(value?.cs){
  const name=language==='en'?(value.en||value.cs):value.cs;
  return value.short&&value.short!==name?name+' ('+value.short+')':name;
 }
 return doc.institutionId?(language==='en'?'Institution name not recorded':'Název instituce nedoložen'):(language==='en'?'Institution not recorded':'Instituce neuvedena');
}
export function recordActorEvidence(row,roles,names){
 const recipients=roles.map(r=>{
  const pool=r.source==='justice_slalom'?row.justice_slalom?.recipients:row.recipients;
  const matches=(Array.isArray(pool)?pool:[]).filter(x=>x?.institution_id===r.actorId&&Object.hasOwn(classificationRoles,x.role)&&classificationRoles[x.role]===r.role);
  const raw=matches.length===1?matches[0]:null,name=names.get(r.actorId);
  const ev=raw?.recipient_evidence_v1;
  const proof=ev?.basis==='source_page_review'&&/^[a-f0-9]{64}$/.test(row.public?.sha256||'')&&ev.pdf_sha256===row.public.sha256&&Number.isInteger(ev.page)&&ev.page>0&&(!Number.isInteger(row.public?.source_public_page_count)||ev.page<=row.public.source_public_page_count);
  const invalidEvidence=Boolean(raw&&Object.hasOwn(raw,'recipient_evidence_v1')&&!proof);
  return {...r,nameCs:name?.cs||'',nameEn:name?.en||'',reference:text(raw?.reference,250),basis:text(raw?.basis,100),unitCs:text(raw?.unit_cs,300),ambiguous:matches.length!==1,invalidEvidence,sourcePage:proof?ev.page:null,relatedReference:proof&&raw.reference===''?text(ev.reconcile_prior_reference,500):''};
 });
 const unknownRoles=[row.recipients,row.justice_slalom?.recipients].flatMap(x=>Array.isArray(x)?x:[]).filter(x=>!Object.hasOwn(classificationRoles,x?.role)||typeof x?.institution_id!=='string').length;
 return {authorCs:text(row.author_cs,500),authorEn:text(row.author_en,500),recipients,unknownRoles};
}
// Group raw pair identities BEFORE any evidence validation. Invalid or
// conflicting duplicates may never increase certainty by disappearing. The
// raw relation is retained independently in registerLinks; only its optional
// semantic proof is withheld for an ambiguous/invalid group.
export function godotEvidenceProjection(all){
 if(!Array.isArray(all)||all.length>200)return [];
 const groups=new Map();
 for(const row of all){
  if(!['reaction','remedy'].includes(row?.field)||typeof row.related_id!=='string'||!ID.test(row.related_id))continue;
  const key=row.field+'\0'+row.related_id;
  if(groups.has(key))groups.set(key,null);else groups.set(key,row);
 }
 const valid=v=>v&&typeof v.document_id==='string'&&ID.test(v.document_id)&&/^[a-f0-9]{64}$/.test(v.pdf_sha256||'');
 return [...groups.values()].filter(x=>x?.basis==='source_page_review'&&typeof x.semantic==='string'&&/^[A-Z_]{1,60}$/.test(x.semantic)&&valid(x.witness)&&valid(x.other)&&Number.isInteger(x.witness.page)&&x.witness.page>0).map(x=>({basis:x.basis,field:x.field,related_id:x.related_id,semantic:x.semantic,witness:{document_id:x.witness.document_id,pdf_sha256:x.witness.pdf_sha256,page:x.witness.page},other:{document_id:x.other.document_id,pdf_sha256:x.other.pdf_sha256}}));
}
// SP03: hold whenever the field is present. Component claims require exact
// sorted canonical JSON digest and exact ID/PDF before any detail is shown.
const identityPins=new WeakSet();
export async function verifyIdentityReview(canonical){
 const claimants=canonical.documents.filter(d=>Object.hasOwn(d,'source_identity_review_v1'));
 claimants.forEach(d=>identityPins.delete(d));
 if(claimants.length!==1)return;
 const d=claimants[0],v=d.source_identity_review_v1;
 if(d.id!=='doc-cz-mv-2026-07-15-mv-108890-3-tp-2026'||d.public?.pdf!=='documents/report-04082026-010/podnet-uoou-prezkum-mv-ku-2026-07-15.pdf'||d.public?.sha256!=='a37a255eafefdb32f59976422b1f75c88e020d0d44efb610f4e160c7b2066a14'||!v)return;
 const sorted=x=>Array.isArray(x)?'['+x.map(sorted).join(',')+']':x&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+sorted(x[k])).join(',')+'}':JSON.stringify(x);
 try{const hash=new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sorted(v))));if([...hash].map(x=>x.toString(16).padStart(2,'0')).join('')==='33f64993e0b9d12b6f7003ea499a4060b480149659c2621a1fe3c3ab3f7001cd'){const freeze=x=>{if(x&&typeof x==="object"){Object.values(x).forEach(freeze);Object.freeze(x);}};freeze(d);identityPins.add(d);}}catch{/* No source-detail claim on failure. */}
}
export function sourceIdentityReview(row){
 if(!Object.hasOwn(row,'source_identity_review_v1'))return null;
 const v=row.source_identity_review_v1,held={status:'hold',components:[]};
 if(!v||!identityPins.has(row))return held;
 return {...held,components:v.component_observations.map(x=>({pages:x.pages,date:x.document_date,subtype:x.subtype,recipient:x.intended_recipient})),citation:v.target_citation.reference};
}
export function project(api,canonical,institutionSource=null){
  const a=index(api),b=index(canonical);
  const claimants=[...b.values()].filter(d=>Object.hasOwn(d,'source_identity_review_v1'));if(claimants.length>1)claimants.forEach(d=>identityPins.delete(d));
  requireValue(a.size===b.size,'Source versions disagree');
  for(const id of a.keys())requireValue(b.has(id),'Source versions disagree');
  const institutionNames=new Map();
  for(const [id,r] of a){const d=LABELS.get(id);if(d&&r.institution_id)institutionNames.set(r.institution_id,d.agency);}
  // Optional existing public institution labels are joined only by exact ID.
  // A missing or malformed dictionary never blocks the authenticated registry.
  const searchableInstitutions=new Map(), institutionLabels=new Map(), institutionRows=institutionSource?.institutions;
  if(Array.isArray(institutionRows)&&institutionRows.length<=1000){
    const seen=new Set();let valid=true;
    for(const inst of institutionRows){if(typeof inst?.id!=='string'||!ID.test(inst.id)||seen.has(inst.id)||typeof inst.name!=='string'){valid=false;break;}seen.add(inst.id);const cs=text(inst.name,300),short=text(inst.short_name,150),en=text(inst.name_en,300);institutionLabels.set(inst.id,{cs,short,en});searchableInstitutions.set(inst.id,[cs,short,en].filter(Boolean));}
    if(!valid){searchableInstitutions.clear();institutionLabels.clear();}
  }
  return [...a].map(([id,r])=>{
    const m=b.get(id), curated=LABELS.get(id), identityReview=sourceIdentityReview(m);
    const url=pdfPath(r.pdf);
    // Source API is the visibility authority, including records that deliberately lack a public PDF.
    requireValue(Boolean(url)===Boolean(m?.public?.pdf),'Sources disagree about PDF availability');
    if(url){requireValue(m?.public?.pdf===url.slice(1)||m?.public?.pdf===url,'Sources disagree about PDF');requireValue(/^[a-f0-9]{64}$/.test(r.sha256??'')&&m.public?.sha256===r.sha256,'Sources disagree about PDF hash');}
    const html=publicHtml(m.public?.html);
    const caseIds=m.case_ids??[];
    requireValue(Array.isArray(caseIds)&&caseIds.every(x=>typeof x==='string'&&CASE_ID.test(x)),'Malformed canonical case membership');
    requireValue(r.institution_id===m.institution_id,'Institution mismatch');
    requireValue(r.document_type===m.document_type,'Document type mismatch');
    if(Object.hasOwn(r,'source_identity_hold'))requireValue(r.source_identity_hold===Boolean(identityReview),'Identity hold mismatch');
    // The unified API publishes the long canonical enum as side. Any
    // supplied alias must agree independently; missing fields are not inferred.
    for(const key of ['side','submission_side'])if(Object.hasOwn(r,key))
      requireValue(r[key]===(m.submission_side??null),'Submission side mismatch');
    const date=verifiedDate(m.issue_date), receivedDate=verifiedDate(m.received_date);
    let timelineDate=null;try{timelineDate=verifiedDate(m.timeline_date)}catch{/* optional context date is not evidence if malformed */}
    const timelineDateBasis=text(m.timeline_date_basis,1000);
    // Preserve the exact registry issue_date for source parity; its
    // display meaning is narrower for these explicitly identified records.
    const policeBatch=/^doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-[2-5]$/.test(id)&&date==='2026-11-04'&&[2,3,4,5].includes(m.annex_index)&&m.evidence_note==='Datum označuje dávku policejní odpovědi, nikoli samostatné datum vydání přílohy. Nezávislý produkční audit dosud nepotvrzen.';
    const pdfCreation=id==='doc-cz-dd-charta-77-50-let-pote'&&date==='2026-12-15'&&timelineDate===date&&timelineDateBasis==='Datum vytvoření PDF podle metadat (15. 12. 2026); datum podpisu nebo odeslání není v listině výslovně uvedeno. Výroční setkání 6. 1. 2027 je předmětem dopisu.';
    const coveringLetter=!date&&timelineDate==='2026-12-09'&&timelineDateBasis==='dated covering letter MSP-898/2026-OP-OSV/16, not issue or receipt date';
    // An undated attachment can carry its recorded parent's issue date as
    // context only. A matching explicit parent identity and source date are
    // required; no missing attachment issue/receipt date is synthesized.
    const parent=typeof m.parent_document_id==='string'&&m.parent_document_id!==id?b.get(m.parent_document_id):null;
    const parentContext=!date&&timelineDate&&r.document_type==='state_record_attachment'&&m.document_type==='state_record_attachment'
      &&m.timeline_date_basis==='parent_document_issue_date'&&parent?.issue_date===timelineDate;
    // This exact public transcription preserves the source date printed in the
    // underlying RŘ KÚ 54/2021; the 2026 registry fields record police evidence.
    const methodologyHash='e48f9ef213cc03f3151cf5cf863d6a79e4d510e2d039e3d8aa5b792df7ec2c14';
    const dateProof=m.issue_date_evidence;
    const typedMethodology=date==='2021-11-11'&&timelineDate===receivedDate
      &&timelineDateBasis==='recorded_received_date_and_covering_police_reply_not_issue_date'
      &&dateProof?.basis==='verified_public_text_transcription_not_original'&&dateProof?.page===1
      &&dateProof?.quote==='ze dne 11. listopadu 2021,'&&dateProof?.pdf_sha256===methodologyHash;
    const datedMethodology=id==='doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021'
      &&(date==='2026-08-20'||typedMethodology)&&receivedDate==='2026-08-20'&&m.public?.sha256===methodologyHash
      &&m.public?.verification_status==='generated_public_copy_from_verified_text; not_byte_identical_original';
    const verifiedIssueDate=datedMethodology?'2021-11-11':null;
    const dateContext=datedMethodology?{date:receivedDate,label:'Datum evidence policejní odpovědi',note:'20. srpna 2026 je datum evidence, nikoli datum původního rozkazu. Veřejné PDF je ověřený textový přepis, nikoli originál ani faksimile.'}:policeBatch?{date,label:'Datum dávky policejní odpovědi',note:'Samostatné datum vydání přílohy nedoloženo.'}:pdfCreation?{date,label:'Datum vytvoření PDF',note:'Datum podpisu nebo odeslání nedoloženo.'}:coveringLetter?{date:timelineDate,label:'Datum průvodní listiny MSp',note:'Datum vydání ani doručení přílohy nedoloženo.'}:parentContext?{date:timelineDate,label:'Datum průvodní (rodičovské) listiny',note:'Nejde o datum vydání ani doručení přílohy.'}:null;

    requireValue(date===verifiedDate(r.issue_date),'Issue date mismatch');
    const reference=text(m.reference,250);
    const links=new Map();
    const add=(type,target)=>{if(LINK_TYPES.has(type)&&a.has(target)&&target!==id)links.set(type+':'+target,{type,target});};
    const recorded=new Map();
    for(const relation of Array.isArray(m.relations)?m.relations:[]){
      const type=relation?.type, target=relation?.target_id??relation?.target;
      requireValue(typeof type==='string'&&/^[^\x00-\x1f\x7f]{1,250}$/u.test(type)&&typeof target==='string'&&CASE_ID.test(target)&&target!==id,'Malformed recorded relation');
      recorded.set(JSON.stringify([type,target]),{type,target});
      add(type,target);
    }
    if(m.annex_index)add('priloha_k',m.parent_document_id);
    const classification=classifyRecord(m,{dateContext,verifiedIssueDate,publicationVerification:verifiedPublicationDate(m,r)});
    return {id,...(identityReview?{identityReview,rawTitleCs:text(r.title_cs,400),rawTitleEn:text(r.title_en,400)}:{}),pilotId:curated?.pilotId??id,caseId:curated?.caseId??'',agency:institutionLabels.get(r.institution_id)?.cs||institutionNames.get(r.institution_id)||'Instituce neuvedena',kind:TYPES.has(r.document_type)?r.document_type:'other',classification,actorEvidence:recordActorEvidence(m,classification.roles,institutionLabels),
      title:identityReview?'Sporná identita listiny – k revizi':curated?.title??(text(r.title_cs,400)||text(r.title_en,400)||id),
      titleCs:identityReview?'Sporná identita listiny – k revizi':text(r.title_cs,400),titleEn:identityReview?'Disputed record identity – under review':text(r.title_en,400),
      topics:Array.isArray(m.topics)?m.topics.filter(x=>typeof x==='string').map(x=>text(x,250)).filter(Boolean):[],
      institutionDisplay:institutionLabels.get(r.institution_id)??null,
      institutionId:text(r.institution_id,150),institutionNames:searchableInstitutions.get(r.institution_id)??[],
      caseIds:[...caseIds],
      submissionSide:text(m.submission_side,100),registerLinks:[...recorded.values()],
      attachmentParent:['state_record_attachment','user_submission_attachment'].includes(m.document_type)&&parent?parent.id:null,
      // Project only bounded structural source-page metadata. It is not a
      // second relation registry and never creates an edge. The consumer must
      // independently match both endpoints to their exact current PDF SHA.
      godotRelationEvidence:godotEvidenceProjection(m.godot_relation_evidence_v1),
      publicPageCount:Number.isInteger(m.public?.source_public_page_count)&&m.public.source_public_page_count>0?m.public.source_public_page_count:null,
      releaseExcluded:m.release_excluded===true,
      publicSha:url&&typeof r.sha256==='string'&&/^[a-f0-9]{64}$/.test(r.sha256)&&m.public?.sha256===r.sha256?r.sha256:null,
      differentFromSource:Boolean(url&&typeof r.sha256==='string'&&/^[a-f0-9]{64}$/.test(r.sha256)&&m.public?.sha256===r.sha256&&/^[a-f0-9]{64}$/.test(m.public?.source_original_sha256??'')&&m.public.source_original_sha256!==r.sha256),
      reference:reference==='sine'?'':reference,searchAlias:curated?.searchAlias??'',links:[...links.values()],date,receivedDate,url,html,
      publicationVerification:verifiedPublicationDate(m,r),
      source:'Veřejný registr CannaInsideru',
      summary:'Název a metadata pocházejí z veřejného registru nebo jsou zkráceným pracovním popisem. Nejde o ověření obsahu ani závěrů.',
      timelineDate,timelineDateBasis,dateContext,verifiedIssueDate,group:/\b54\/2021\b/.test(reference)?'54/2021':null};
  });
}
export const sourcePaths=['/api/registry','/data/documents-2026.json'];
async function getJSON(fetcher,path,signal,bound=8_000_000){
  const res=await fetcher(path,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal});
  requireValue(res.ok&&/^application\/json\b/i.test(res.headers.get('content-type')||''),'Registry is unavailable');
  requireValue(Number(res.headers.get('content-length'))<=bound,'Registry response is too large');
  const reader=res.body.getReader(), decoder=new TextDecoder('utf-8',{fatal:true});
  let text='',size=0;
  try {
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      size+=value.byteLength;requireValue(size<=bound,'Registry response is too large');
      text+=decoder.decode(value,{stream:true});
    }
    const version=res.headers.get('x-cannainsider-version');
    requireValue(version===null||WORKER_VERSION.test(version),'Invalid registry Worker version');
    return {data:JSON.parse(text+decoder.decode()),version};
  } finally {await reader.cancel().catch(()=>{});}
}
export async function acquire(fetcher=globalThis.fetch){
  const ctrl=new AbortController(), timer=setTimeout(()=>ctrl.abort(),10000);
  const labelsController=new AbortController(), labelsTimer=setTimeout(()=>labelsController.abort(),2500);
  const labels=getJSON(fetcher,'/data/institutions.json',labelsController.signal,262144).catch(()=>null).finally(()=>clearTimeout(labelsTimer));
  try{
    const responses=await Promise.all(sourcePaths.map(path=>getJSON(fetcher,path,ctrl.signal)));
    const [api,canonical]=responses;
    requireValue(api.version===canonical.version,'Registry Worker versions disagree');
    requireValue(api.version!==null,'Missing registry Worker version');
    const catalog=await labels;
    // Optional labels must belong to the same edition; retain stable IDs on fallback.
    await verifyIdentityReview(canonical.data);
    const docs=project(api.data,canonical.data,catalog?.version===api.version?catalog.data:null);
    Object.defineProperty(docs,'sourceVersion',{value:api.version});
    return docs;
  }finally{clearTimeout(timer);ctrl.abort();clearTimeout(labelsTimer);labelsController.abort();}
}

// Legal Evidence Classification Standard v1.0: read-only metadata projection.
const classificationTypes=Object.freeze({
 user_submission:["submission",null],alliance_submission:["submission",null],
 appeal:["remedy",null],official_response:["authority_act",null],
 state_record_attachment:["evidence","attachment"],user_submission_attachment:["evidence","attachment"],
 author_analysis:["author_content","analysis"],private_institution_reply:["other","other_recorded_type"],
 state_record:["other",null],court_order:["other",null]
});
const classificationRoles=Object.freeze({primary:"main_recipient",copy:"cc_recipient",simultaneous:"parallel_recipient",through:"intermediary"});
export function classifyRecord(row,{dateContext=null,verifiedIssueDate=null,publicationVerification=null}={}){
 const originalType=typeof row.document_type==="string"?row.document_type:null;
 const identityHold=Object.hasOwn(row,"source_identity_review_v1");
 let [family,subtype]=(Object.hasOwn(classificationTypes,originalType)?classificationTypes[originalType]:null)??["other",null];
 // This exact already-reviewed authorship basis is explicit metadata, not
 // a title heuristic. It does not establish a procedural submission.
 const authoredLetter=originalType==="user_submission"&&row.id==="doc-cz-dd-charta-77-50-let-pote"&&row.submission_side_basis==="Autorský dopis Mgr. Dušana Dvořáka signatářům Charty 77; odeslání není doloženo."&&row.public?.sha256==="bd1a622798618711393634165dae5a08d60cc9c5abe026639c2242bb1242b3e0";
 if(authoredLetter){family="author_content";subtype="author_letter"}
 // Exact source-reviewed document type, not a title heuristic or proof of dispatch.
 const reviewedType={
  'doc-cz-dd-2026-11-03-okte-srovnavaci-analyza':['39f0d44822491eb1df818ee419934e6e0ce27c3db0343ba8f1f125b29b5e6d2c','author_content','analysis'],
  'doc-cz-dd-2026-10-30-kasacni-ncoz-pp-18a17':['e6050ee05a6e778316b650e99c922b9bd3bf93c445844624c05f5bab42a4889a','remedy','cassation_complaint'],
  'doc-cz-dd-2026-10-30-kasacni-msp-18a23':['6dd8a3d4902eed49b1b20da14282fbc994e14685dcdaebf9c140cd6a6de69586','remedy','cassation_complaint']
 }[row.id],reviewed=Array.isArray(reviewedType)&&originalType==='user_submission'&&row.public?.sha256===reviewedType[0];
 if(reviewed){family=reviewedType[1];subtype=reviewedType[2]}
 // These are broad documented enums; neither title nor reference creates a subtype.
 const valid=v=>{if(typeof v!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(v))return null;try{const d=new Date(v+"T00:00:00Z");return d.toISOString().slice(0,10)===v?v:null}catch{return null}};
 const roles=[],seen=new Set;
 for(const [source,items] of [["recipients",row.recipients],["justice_slalom",row.justice_slalom?.recipients]])for(const item of Array.isArray(items)?items:[]){
  const id=item?.institution_id,role=Object.hasOwn(classificationRoles,item?.role)?classificationRoles[item.role]:null;if(typeof id!=="string"||!role)continue;
  const key=JSON.stringify([id,role,source]);if(seen.has(key))continue;seen.add(key);roles.push({actorId:id,role,source,support:"registry_metadata"});
 }
 const pdf=row.public?.pdf,hash=row.public?.sha256,hasPdf=typeof pdf==="string"&&typeof hash==="string"&&/^[a-f0-9]{64}$/.test(hash);
 const purpose=identityHold?{broad:"unknown",basis:"unknown",candidates:[],candidateBasis:"unknown",outcome:"not_established"}:purposeEvidence(row,{family,subtype,reviewed,authoredLetter});
 if(identityHold){family="other";subtype=null;roles.length=0;}
 return {originalType,family,subtype,purpose,typingBasis:identityHold?"source_identity_hold":authoredLetter?"explicit_authorship_basis":reviewed?"reviewed_public_copy_exact_hash":subtype?"canonical_enum":family!=="other"?"canonical_family_only":"insufficient_specific_type",
  direction:identityHold?null:typeof row.submission_side==="string"?row.submission_side:null,
  roles,caseMembership:Array.isArray(row.case_ids)?row.case_ids.map(id=>({id,support:"canonical_registry_membership"})):[],
  dates:{issued:verifiedIssueDate||(!dateContext?valid(row.issue_date):null),received:valid(row.received_date),filing:null,sent:null,delivery:null,legalForce:null,
   context:dateContext?{date:dateContext.date,basis:dateContext.note}:row.timeline_date?{date:valid(row.timeline_date),basis:row.timeline_date_basis??null}:null,
   publicationVerified:publicationVerification?.date??null},
  source:{pdfIdentity:hasPdf?"registered_hash":"missing_pdf_or_hash",review:identityHold?"identity_hold":"not_recorded",publication:publicationVerification?"verified_date_recorded":hasPdf?"public_link_recorded":"not_recorded"},
  events:[],relations:(Array.isArray(row.relations)?row.relations:[]).map(r=>({type:r.type,target:r.target_id??r.target,support:"registry_relation_not_independent_proof"}))};
}
// Purpose is a reader-facing hypothesis from recorded metadata, never a new
// procedural event, determination, relation, or proof of dispatch. No title
// pattern is promoted to a legal subtype or outcome.
const purposeLabels={
 unknown:["Účel nedoložen","Purpose not established"],
 submit:["Předložit podání či stanovisko","Submit a filing or statement"],
 remedy:["Napadnout či přezkoumat akt","Challenge or seek review of an act"],
 evidence:["Připojit podklad","Attach supporting material"],
 analysis:["Předložit autorskou analýzu","Provide an author's analysis"],
 letter:["Sdělit autorský názor","Communicate an author's view"],
 reply:["Poskytnout odpověď","Provide a response"],
 authority:["Zaznamenat postup orgánu; konkrétní účel nedoložen","Record an authority's act; specific purpose unknown"],
 court:["Zaznamenat soudní úkon; konkrétní účel nedoložen","Record a court act; specific purpose unknown"],
 infoRequest:["Získat informace","Request information"],
 infoResponse:["Vyřídit informační žádost","Respond to an information request"],
 delay:["Řešit tvrzenou nečinnost nebo průtahy","Address alleged inactivity or delay"],
 reviewRequest:["Požádat o přezkum","Request review"],
 challenge:["Napadnout konkrétní akt","Challenge a specific act"],
 supplement:["Doplnit podání nebo podklady","Supplement a filing or evidence"],
 notification:["Informovat o postupu","Notify about procedural progress"],
 decision:["Rozhodnout o věci nebo procesním kroku","Decide a matter or procedural step"],
 procedureRequest:["Požádat o procesní krok","Request a procedural step"],
 criminalReport:["Oznámit podezření z trestného činu","Report a suspected offence"]
};
const broadPurpose={user_submission:"submit",alliance_submission:"submit",appeal:"remedy",state_record_attachment:"evidence",user_submission_attachment:"evidence",author_analysis:"analysis",official_response:"reply",private_institution_reply:"reply",state_record:"authority",court_order:"court"};
const reviewedPurposeTypes=new Set(["challenge","criminalReport","decision","delay","infoRequest","infoResponse","notification","procedureRequest","reviewRequest","supplement"]);
// Exact per-record PDF-page evidence; no purpose is promoted to dispatch,
// legal outcome, relation, or document type. All present malformed fields
// fail closed, including duplicate or conflicting components.
export function reviewedPurposeEvidence(row){
 const e=row?.purpose_evidence_v1;
 if(!row||!Object.hasOwn(row,"purpose_evidence_v1"))return null;
 const shape=(v,keys)=>v&&typeof v==="object"&&!Array.isArray(v)&&Object.keys(v).sort().join()===keys;
 if(!shape(e,"basis,components,pdf_sha256")||e.basis!=="source_page_review"||!/^documents\/.+\.pdf$/iu.test(row.public?.pdf||"")||! /^[a-f0-9]{64}$/.test(e.pdf_sha256||"")||e.pdf_sha256!==row.public?.sha256||!Array.isArray(e.components)||!e.components.length||e.components.length>16)return [];
 const seen=new Set(),out=[];
 for(const p of e.components){
  if(!shape(p,"label_cs,page,subtype,type")||!reviewedPurposeTypes.has(p.type)||typeof p.subtype!=="string"||! /^[a-z0-9_]{1,100}$/.test(p.subtype)||typeof p.label_cs!=="string"||! /^[^\x00-\x1f\x7f]{1,200}$/u.test(p.label_cs)||!p.label_cs.trim()||!Number.isInteger(p.page)||p.page<1||(Number.isInteger(row.public?.source_public_page_count)&&p.page>row.public.source_public_page_count))return [];
  const key=p.type+"\0"+p.subtype;if(seen.has(key))return [];seen.add(key);out.push({type:p.type,subtype:p.subtype,labelCs:p.label_cs,page:p.page});
 }
 return out;
}
export function purposeEvidence(row,{family,subtype,reviewed=false,authoredLetter=false}={}){
 const raw=typeof row?.document_type==="string"?row.document_type:null;
 const broad=authoredLetter?"letter":reviewed&&subtype==="analysis"?"analysis":reviewed&&subtype==="cassation_complaint"?"remedy":Object.hasOwn(broadPurpose,raw)?broadPurpose[raw]:"unknown";
 const basis=authoredLetter?"explicit_authorship_basis":reviewed?"reviewed_type_exact_hash":broad==="unknown"?"unknown":"registry_metadata";
 // Rule applies only to explicit words in the recorded title; never references
 // or topic membership alone. Multiple different proposed purposes are shown
 // as separate, unconfirmed candidates, not an arbitrary winner.
 const title=typeof row?.user_title==="string"?row.user_title.normalize("NFC").toLocaleLowerCase("cs-CZ").slice(0,800):"";
 const outgoing=["user_submission","alliance_submission","appeal"].includes(raw)&&!authoredLetter&&family!=="author_content";
 const incoming=["state_record","court_order","official_response","private_institution_reply"].includes(raw);
 const verified=reviewedPurposeEvidence(row);
 if(verified!==null)return {broad,basis,candidates:[],candidateBasis:"unknown",outcome:"not_established",verified,verifiedStatus:verified.length?"source_page_review":"invalid_source_evidence"};
 const candidates=[];
 const add=(code,re)=>{if(re.test(title)&&!candidates.includes(code))candidates.push(code)};
 if(outgoing){
  add("infoRequest",/žádost o (?:poskytnutí )?informac|žádost podle (?:zákona )?č?\.?\s*106\/1999/u);
  add("delay",/nečinnost|průtah/u);
  add("reviewRequest",/žádost o (?:[^–:;]{0,40} )?přezkum|podnět k přezkum/u);
  add("challenge",/kasační stížnost|odvolání proti|rozklad proti|námitk[ay] proti|odpor proti/u);
  add("supplement",/doplnění (?:podání|žaloby|stížnosti|rozkladu|odvolání|návrhu)|důkazní doplnění/u);
 }
 if(incoming){
  add("infoResponse",/poskytnutí informac|odmítnutí (?:části )?(?:informační )?žádosti|vyřízení informační žádosti/u);
  add("notification",/vyrozumění|oznámení|prodloužení lhůty/u);
  add("decision",/^rozhodnutí|^usnesení|^rozsudek/u);
 }
 return {broad,basis,candidates, candidateBasis:candidates.length?"title_candidate_only":"unknown",outcome:"not_established"};
}
export function purposeSummary(p,lang="cs"){
 const i=lang==="en"?1:0, label=k=>(Object.hasOwn(purposeLabels,k)?purposeLabels[k]:purposeLabels.unknown)[i];
 const basis={registry_metadata:[ "Podle evidovaného typu","From the registered type"],explicit_authorship_basis:["Podle výslovně evidovaného autorství","From explicitly recorded authorship"],reviewed_type_exact_hash:["Podle zdrojově ověřeného typu a přesného hashe; ne právní účinek","From the reviewed record type and exact hash; not legal effect"],unknown:["Bez dostatečných údajů","Insufficient evidence"]};
 return {verified:(Array.isArray(p?.verified)?p.verified:[]).map(v=>({label:label(v.type),sourceLabel:v.labelCs,page:v.page})),verifiedBasis:p?.verifiedStatus==="source_page_review"?(i?"Verified against the public PDF page; specific source label in Czech":"Doloženo z uvedené strany veřejné listiny"):p?.verifiedStatus==="invalid_source_evidence"?(i?"Source-purpose evidence inconsistent; not established":"Nesoulad dokladu účelu; účel nedoložen"):null,broad:label(p?.broad),basis:(Object.hasOwn(basis,p?.basis)?basis[p.basis]:basis.unknown)[i],candidates:(Array.isArray(p?.candidates)?p.candidates:[]).filter(k=>Object.hasOwn(purposeLabels,k)).map(label),candidateBasis:i?"Only a candidate from the title; not independently verified":"Pouze návrh z názvu; nezávisle neověřeno",outcome:i?"Actual result, dispatch and legal force not established":"Skutečný výsledek, odeslání ani právní moc nedoloženy"};
}
const classificationLabels={
 submission:["Podání","Submission"],remedy:["Opravné prostředky","Remedies"],authority_act:["Úkony orgánu","Authority acts"],decision:["Rozhodnutí","Decisions"],evidence:["Důkazní podklady","Evidence materials"],legal_source:["Právní zdroje","Legal sources"],author_content:["Autorský obsah","Author content"],other:["Ostatní","Other"],attachment:["Příloha","Attachment"],analysis:["Analýza","Analysis"],author_letter:["Autorský dopis","Author’s letter"],cassation_complaint:["Kasační stížnost","Cassation complaint"],other_recorded_type:["Jiný doložený typ","Other recorded type"]
};
export function classificationSummary(c,lang="cs"){
 const i=lang==="en"?1:0,unknown=i?"Subtype not established":"Podtyp nedoložen";
 if(c?.typingBasis==="source_identity_hold")return i?"Disputed identity – no procedural role assigned":"Sporná identita – bez přiřazené procesní role";
 const broad=c?.family==="other"&&["state_record","court_order"].includes(c.originalType);
 return broad?(i?"Authority act / decision – exact type not established":"Úkon orgánu / rozhodnutí – přesný typ nedoložen"):(classificationLabels[c?.family]??classificationLabels.other)[i]+" · "+(classificationLabels[c?.subtype]?.[i]??unknown);
}
