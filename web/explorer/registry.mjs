import {CURATED} from './curated-labels.mjs';
const ID=/^[a-zA-Z0-9_-]{1,200}$/;
const CASE_ID=/^[^\x00-\x1f\x7f]{1,250}$/u;
const DATE=/^\d{4}-\d{2}-\d{2}$/;
const TYPES=new Set(['state_record','user_submission','state_record_attachment','appeal','official_response','user_submission_attachment','court_order','alliance_submission','private_institution_reply']);
const LABELS=new Map(CURATED.map(d=>[d.id,d]));
const LINK_TYPES=new Set(['priloha_k','reakce_na','navazuje_na']);
function requireValue(value,message){if(!value)throw Error(message);}
function verifiedDate(value) {
  if(value==null||value==='')return null;
  requireValue(typeof value==='string' && DATE.test(value), 'Invalid date');
  const d=new Date(value+'T00:00:00Z');
  requireValue(Number.isFinite(d.getTime())&&d.toISOString().slice(0,10)===value,'Invalid date');
  return value;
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
export function project(api,canonical){
  const a=index(api),b=index(canonical);
  requireValue(a.size===b.size,'Source versions disagree');
  for(const id of a.keys())requireValue(b.has(id),'Source versions disagree');
  const institutionNames=new Map();
  for(const [id,r] of a){const d=LABELS.get(id);if(d&&r.institution_id)institutionNames.set(r.institution_id,d.agency);}
  return [...a].map(([id,r])=>{
    const m=b.get(id), curated=LABELS.get(id);
    const url=pdfPath(r.pdf);
    // Source API is the visibility authority, including records that deliberately lack a public PDF.
    requireValue(Boolean(url)===Boolean(m?.public?.pdf),'Sources disagree about PDF availability');
    if(url){requireValue(m?.public?.pdf===url.slice(1)||m?.public?.pdf===url,'Sources disagree about PDF');requireValue(/^[a-f0-9]{64}$/.test(r.sha256??'')&&m.public?.sha256===r.sha256,'Sources disagree about PDF hash');}
    const html=publicHtml(m.public?.html);
    const caseIds=m.case_ids??[];
    requireValue(Array.isArray(caseIds)&&caseIds.every(x=>typeof x==='string'&&CASE_ID.test(x)),'Malformed canonical case membership');
    requireValue(r.institution_id===m.institution_id,'Institution mismatch');
    const date=verifiedDate(m.issue_date), receivedDate=verifiedDate(m.received_date);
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
    return {id,pilotId:curated?.pilotId??id,caseId:curated?.caseId??'',agency:institutionNames.get(r.institution_id)??(text(r.institution_id,150)||'V registru neuvedena'),kind:TYPES.has(r.document_type)?r.document_type:'other',
      title:curated?.title??(text(r.title_cs,400)||text(r.title_en,400)||id),
      caseIds:[...caseIds],
      submissionSide:text(m.submission_side,100),registerLinks:[...recorded.values()],
      publicSha:url&&typeof r.sha256==='string'&&/^[a-f0-9]{64}$/.test(r.sha256)&&m.public?.sha256===r.sha256?r.sha256:null,
      differentFromSource:Boolean(url&&typeof r.sha256==='string'&&/^[a-f0-9]{64}$/.test(r.sha256)&&m.public?.sha256===r.sha256&&/^[a-f0-9]{64}$/.test(m.public?.source_original_sha256??'')&&m.public.source_original_sha256!==r.sha256),
      reference:reference==='sine'?'':reference,searchAlias:curated?.searchAlias??'',links:[...links.values()],date,receivedDate,url,html,
      source:'Veřejný registr CannaInsideru',
      summary:'Název a metadata pocházejí z veřejného registru nebo jsou zkráceným pracovním popisem. Nejde o ověření obsahu ani závěrů.',
      group:/\b54\/2021\b/.test(reference)?'54/2021':null};
  });
}
export const sourcePaths=['/api/registry','/data/documents-2026.json'];
async function getJSON(fetcher,path,signal){
  const res=await fetcher(path,{method:'GET',credentials:'same-origin',cache:'no-store',redirect:'error',headers:{Accept:'application/json'},signal});
  requireValue(res.ok&&/^application\/json\b/i.test(res.headers.get('content-type')||''),'Registry is unavailable');
  const bound=8_000_000;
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
    return JSON.parse(text+decoder.decode());
  } finally {await reader.cancel().catch(()=>{});}
}
export async function acquire(fetcher=globalThis.fetch){
  const ctrl=new AbortController(), timer=setTimeout(()=>ctrl.abort(),10000);
  try{
    const responses=await Promise.all(sourcePaths.map(path=>getJSON(fetcher,path,ctrl.signal)));
    return project(...responses);
  }finally{clearTimeout(timer);ctrl.abort();}
}
