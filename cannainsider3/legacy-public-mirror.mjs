// Read-only mirror of an already authorized, published legacy release.
// No native approval, database write, private binding, or GitHub origin fetch.
import manifest from './legacy-public-mirror.json' with {type:'json'};
import {hasAttachmentContext,validDocumentIssueDate,attachmentEvidenceDate} from '../scripts/attachment-record-date.mjs';
const origin='legacy_verified_publication';
const sha=/^[a-f0-9]{64}$/;
export const mirrorTimelineDate=d=>hasAttachmentContext(d)?attachmentEvidenceDate(d):d.issue_date;
export function checkedMirror(item){
 const d=item.canonical,p=d.public;
 if(!/^doc-[a-z0-9-]+$/.test(d.id)||!/^documents\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.pdf$/.test(p.pdf)||!sha.test(p.sha256)||
    p.verification_status!=='published'||item.object_key!=='legacy-public-mirror/'+p.sha256+'.pdf'||!Number.isSafeInteger(item.size)||item.size<=0||
    p.source_public_size_bytes!==item.size||!d.title_en||!d.user_title||!validDocumentIssueDate(d))throw Error('Legacy mirror descriptor');
 return Object.freeze({...item,path:'/'+p.pdf});
}
export const mirrors=Object.freeze(manifest.documents.map(checkedMirror));
export function findMirror(path){
 const normalized=path.startsWith('/web/documents/')?path.slice(4):path;
 return mirrors.find(m=>m.path===normalized);
}
function objectMatches(obj,item){
 if(!obj||obj.size!==item.size)return false;
 const md=obj.customMetadata||{};
 return (md.sha256===undefined||md.sha256===item.canonical.public.sha256)
  &&(md.source_commit===undefined||md.source_commit===(item.source_gh_pages_commit??manifest.source_gh_pages_commit));
}
export async function readVerifiedMirror(env,item){
 // Wrangler uploads ordinary public objects without custom metadata. The
 // immutable release descriptor, content-addressed key and actual byte hash,
 // not optional object metadata, are the authority.
 if(item.object_key!=='legacy-public-mirror/'+item.canonical.public.sha256+'.pdf')return null;
 const obj=await env.PUBLIC_PDF.get(item.object_key);
 if(!objectMatches(obj,item))return null;
 const bytes=await obj.arrayBuffer();
 if(bytes.byteLength!==item.size)return null;
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 return digest===item.canonical.public.sha256?bytes:null;
}
export async function availableMirrors(env){
 // Admit only actual exact bytes, not merely a HEAD or mutable metadata.
 if(typeof env.PUBLIC_PDF?.get!=='function')return [];
 const results=[];
 // Bound concurrent object reads rather than opening one connection per
 // mirror. A missing or invalid object never becomes a registry entry.
 for(let i=0;i<mirrors.length;i+=2){
  const pair=await Promise.all(mirrors.slice(i,i+2).map(async m=>{
   try{if((await readVerifiedMirror(env,m))!==null)return m;}
   catch{/* do not expose storage errors or bytes */}
   console.warn('legacy_mirror_unavailable',m.canonical.id);
   return null;
  }));
  results.push(...pair.filter(Boolean));
 }
 return results;
}
export function mergeLegacyMirrors(reg,available,archivePaths){
 const docs=[...reg.documents];
 let added=0;
 for(const m of available){
  const d=m.canonical,p=d.public;
  const existing=docs.find(n=>n.id===d.id);
  if(existing){
   if(existing.pdf!==m.path||existing.sha256!==p.sha256||existing.date!==mirrorTimelineDate(d))throw Error('Legacy mirror ID collision');
   continue; // existing exact native row wins; never duplicate
  }
  if(docs.some(n=>n.pdf===m.path)||archivePaths.has(m.path)||archivePaths.has('/web'+m.path))throw Error('Legacy mirror path collision');
  docs.push({id:d.id,date:mirrorTimelineDate(d),title_cs:d.user_title,title_en:d.title_en,pdf:m.path,html:p.html,sha256:p.sha256,registry_sha256:p.sha256,integrity:'registry_hash_match',side:d.submission_side,document_type:d.document_type,institution_id:d.institution_id,issue_date:d.issue_date,origin});
  added++;
 }
 if(!added)return reg;
 docs.sort((a,b)=>b.date.localeCompare(a.date)||a.id.localeCompare(b.id));
 return {...reg,documents:docs,counts:{...reg.counts,total:docs.length,legacy_public_mirrors:added}};
}
export function legacyCanonical(n){
 const m=mirrors.find(x=>x.canonical.id===n.id);
 if(!m||n.origin!==origin||n.pdf!==m.path||n.sha256!==m.canonical.public.sha256||n.date!==mirrorTimelineDate(m.canonical)||n.issue_date!==m.canonical.issue_date||
    n.title_cs!==m.canonical.user_title||n.title_en!==m.canonical.title_en)throw Error('Legacy canonical identity');
 return {...structuredClone(m.canonical),publication_origin:origin};
}
export async function serveLegacyMirror(request,env,item){
 const headers={'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'};
 const fail=()=>new Response(null,{status:503,headers});
 if(!['GET','HEAD'].includes(request.method))return new Response(null,{status:405,headers:{...headers,Allow:'GET, HEAD'}});
 try{
  const bytes=await readVerifiedMirror(env,item);
  if(bytes===null)return fail();
  const digest=item.canonical.public.sha256;
  return new Response(request.method==='HEAD'?null:bytes,{headers:{...headers,'Content-Type':'application/pdf','Content-Length':String(item.size),'Content-Disposition':'inline',ETag:'"'+digest+'"'}});
 }catch{return fail();}
}
