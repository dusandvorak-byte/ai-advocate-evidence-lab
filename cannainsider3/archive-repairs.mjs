// Read-only replacement overlay for already verified public GitHub releases.
// No intake, approval, D1 mutation, GitHub-origin proxy or private object access.
import manifest from './archive-repairs.json' with {type:'json'};
const sha=/^[a-f0-9]{64}$/,commit=/^[a-f0-9]{40}$/,id=/^doc-[a-z0-9-]+$/;
const path=/^\/documents\/(?:[A-Za-z0-9_-]+\/)+[A-Za-z0-9_.-]+\.pdf$/;
const require=(v,m)=>{if(!v)throw Error(m);};
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const object=(o)=>o&&typeof o==='object'&&!Array.isArray(o);
const keys=(o,expected)=>object(o)&&Object.keys(o).sort().join(',')===expected.slice().sort().join(',');
const copy=o=>structuredClone(o);
const keyFor=h=>'legacy-public-mirror/'+h+'.pdf';
const fields=['id','path','archive_sha256','source_gh_pages_commit','size','public','object_key'];
const allowedPublic=new Set(['pdf','sha256','source_original_sha256','source_public_size_bytes',
 'source_public_page_count','verification_status','public_copy_note','approval_receipt','repair_history']);
export function validateRepairs(input){
 require(keys(input,['schema_version','repairs'])&&input.schema_version===1&&Array.isArray(input.repairs),'repair manifest shape');
 const ids=new Set(),paths=new Set(),digests=new Set();
 return input.repairs.map(m=>{
  const p=m.public;
  require(keys(m,fields)&&id.test(m.id)&&path.test(m.path)&&sha.test(m.archive_sha256)&&
    commit.test(m.source_gh_pages_commit)&&Number.isSafeInteger(m.size)&&m.size>0&&m.size<=64*1024*1024&&
    keys(p,[...allowedPublic])&&p.pdf===m.path.slice(1)&&sha.test(p.sha256)&&sha.test(p.source_original_sha256)&&
    p.sha256!==m.archive_sha256&&p.source_public_size_bytes===m.size&&
    Number.isSafeInteger(p.source_public_page_count)&&p.source_public_page_count>0&&
    ['verified_byte_identical_original','published'].includes(p.verification_status)&&
    typeof p.public_copy_note==='string'&&typeof p.approval_receipt==='string'&&
    m.object_key===keyFor(p.sha256)&&!ids.has(m.id)&&!paths.has(m.path)&&!digests.has(p.sha256),'repair descriptor identity');
  require(Array.isArray(p.repair_history)&&p.repair_history.length>0&&p.repair_history.length<=100,'repair receipt chain');
  let prior=null;
  for(const r of p.repair_history){
   require(object(r)&&r.id===m.id&&r.path===p.pdf&&sha.test(r.old_sha256)&&sha.test(r.new_sha256)&&
     r.old_sha256!==r.new_sha256&&r.source_original_sha256===p.source_original_sha256&&
     (!prior||prior===r.old_sha256)&&['byte_identical','targeted_redaction'].includes(r.fidelity)&&
     (r.fidelity==='byte_identical')===(r.new_sha256===r.source_original_sha256)&&
     typeof r.owner_approval==='string'&&typeof r.independent_review==='string'&&
     r.owner_approval!==r.independent_review,'repair chain identity');
   prior=r.new_sha256;
  }
  const last=p.repair_history.at(-1);
  require(last.new_sha256===p.sha256&&last.size===m.size&&last.pages===p.source_public_page_count&&
    last.owner_approval===p.approval_receipt&&
    (last.fidelity==='byte_identical')===(p.verification_status==='verified_byte_identical_original'),'repair final identity');
  ids.add(m.id);paths.add(m.path);digests.add(p.sha256);
  return Object.freeze(copy(m));
 });
}
export const repairs=Object.freeze(validateRepairs(manifest));
export function findRepair(p,items=repairs){
 // archivePath() rejects encoded separators and traversal before routing.
 // Decode ordinary encoded characters before matching, so the static asset
 // fallback can never expose obsolete bytes via a differently spelled URL.
 if(typeof p!=='string'||/%(?:2e|2f|5c)/i.test(p))return undefined;
 let normalized;
 try{normalized=decodeURIComponent(p);}catch{return undefined;}
 if(normalized.startsWith('/ai-advocate-evidence-lab/'))normalized=normalized.slice('/ai-advocate-evidence-lab'.length);
 if(normalized.startsWith('/web/documents/'))normalized=normalized.slice(4);
 if(!path.test(normalized))return undefined;
 return items.find(m=>m.path===normalized);
}
export function assertArchiveTarget(reg,m){
 const rows=reg.documents.filter(d=>d.id===m.id);
 require(rows.length===1,'repair target missing or duplicated');
 const old=rows[0];
 require(old.origin==='archive'&&old.pdf===m.path&&old.sha256===m.archive_sha256&&
   old.registry_sha256===m.archive_sha256&&old.integrity==='registry_hash_match'&&
   reg.documents.filter(d=>d.pdf===m.path).length===1&&
   !reg.documents.some(d=>d.id!==m.id&&d.sha256===m.public.sha256),'repair target collision');
 return old;
}
export async function readRepair(env,m){
 require(m.object_key===keyFor(m.public.sha256),'repair object key mismatch');
 const o=await env.PUBLIC_PDF.get(m.object_key);
 if(!o||o.size!==m.size)return null;
 const md=o.customMetadata||{};
 if((md.sha256!==undefined&&md.sha256!==m.public.sha256)||
    (md.source_commit!==undefined&&md.source_commit!==m.source_gh_pages_commit))return null;
 const bytes=await o.arrayBuffer();
 if(bytes.byteLength!==m.size)return null;
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 return digest===m.public.sha256?bytes:null;
}
export async function availableRepairs(env,reg,items=repairs){
 for(const m of items)assertArchiveTarget(reg,m);
 for(let i=0;i<items.length;i+=2){
  const pair=items.slice(i,i+2);
  const bytes=await Promise.all(pair.map(m=>readRepair(env,m)));
  // Never publish a registry describing replacement bytes that are unavailable.
  require(bytes.every(b=>b!==null),'repair object unavailable');
 }
 return items;
}
export function mergeRepairs(reg,items){
 if(!items.length)return reg;
 for(const m of items)assertArchiveTarget(reg,m);
 const byId=new Map(items.map(m=>[m.id,m]));
 return {...reg,documents:reg.documents.map(d=>{
  const m=byId.get(d.id);if(!m)return d;
  return {...d,sha256:m.public.sha256,registry_sha256:m.public.sha256,integrity:'registry_hash_match',
    archive_repair:true,source_gh_pages_commit:m.source_gh_pages_commit};
 }),counts:{...reg.counts,archive_repairs:items.length}};
}
export function applyCanonicalRepairs(base,reg,items=repairs){
 if(!items.length)return base;
 const byId=new Map(items.map(m=>[m.id,m]));
 const seen=new Set();
 const documents=base.documents.map(d=>{
  const m=byId.get(d.id);if(!m)return d;
  const p=d.public,n=reg.documents.find(row=>row.id===d.id);
  require(!seen.has(d.id)&&n?.archive_repair===true&&n.pdf===m.path&&n.sha256===m.public.sha256&&
    p?.pdf===m.path.slice(1)&&p.sha256===m.archive_sha256&&
    p.source_original_sha256===m.public.source_original_sha256,'canonical repair source identity mismatch');
  seen.add(d.id);
  // Do not change identity, title, direction, issue date, case links or original provenance.
  const next={...d,public:{...p,...copy(m.public)}};
  if(object(d.justice_slalom)&&'public_sha256' in d.justice_slalom){
   require([null,m.archive_sha256].includes(d.justice_slalom.public_sha256),'stale slalom digest');
   next.justice_slalom={...d.justice_slalom,public_sha256:m.public.sha256};
  }
  return next;
 });
 require(seen.size===items.length,'canonical repair target missing');
 return {...base,documents,live_projection:{...base.live_projection,archive_repairs:items.length}};
}
export function applySlalomRepairs(base,items=repairs){
 if(!items.length)return base;
 const byId=new Map(items.map(m=>[m.id,m]));
 return {...base,rows:base.rows.map(row=>{
  const m=byId.get(row.document_id);
  if(!m)return row;
  require(row.pdf===m.path.slice(1)&&row.pdf_sha256===m.archive_sha256,
    'filing repair identity mismatch');
  return {...row,pdf_sha256:m.public.sha256,
    pdf_kind:m.public.verification_status==='verified_byte_identical_original'?
      'verified_byte_identical_original':'reviewed_public_copy'};
 })};
}
export async function serveRepair(request,env,m){
 const headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
 try{
  if(!['GET','HEAD'].includes(request.method))return new Response(null,{status:405,headers:{...headers,Allow:'GET, HEAD'}});
  const b=await readRepair(env,m);
  if(b===null)return new Response(null,{status:503,headers});
  return new Response(request.method==='HEAD'?null:b,{headers:{...headers,'Content-Type':'application/pdf',
    'Content-Length':String(m.size),'Content-Disposition':'inline',ETag:'"'+m.public.sha256+'"'}});
 }catch{return new Response(null,{status:503,headers});}
}
