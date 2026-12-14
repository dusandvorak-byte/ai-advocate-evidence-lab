import {hasAttachmentContext} from '../scripts/attachment-record-date.mjs';
// Read-only unified migration preview. Original frozen bytes remain under /snapshot/.
import {loadCanonical,godotAdditions,attachGodot,correctArchiveRegistryRow,attachPublishedAttachments} from './canonical-live.mjs';
import {loadSlalom} from './native-slalom.mjs';
import {projectLiveSlalom,attachProjectedSlalom} from './live-slalom-projection.mjs';
import {renderLatestRecords,recordIssueDate,recordDisplayDate} from '../scripts/render-latest-records.mjs';
import frozen,{archivePath} from './archive-preview-worker.mjs';
import baseline from './archive-registry-baseline.json' with { type: 'json' };
import {availableMirrors,mergeLegacyMirrors,findMirror,serveLegacyMirror} from './legacy-public-mirror.mjs';
import {repairs,findRepair,assertArchiveTarget,mergeRepairs,applyCanonicalRepairs,applySlalomRepairs,serveRepair} from './archive-repairs.mjs';
const safeId=/^doc-[a-z0-9-]+$/;
const safePdf=/^\/documents\/[A-Za-z0-9_./-]+\.pdf$/;
const sha=/^[a-f0-9]{64}$/;
const day=/^\d{4}-\d{2}-\d{2}$/;
const headers={'X-Content-Type-Options':'nosniff','X-Robots-Tag':'noindex, nofollow','Cache-Control':'no-store'};
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
const send=(body,method,type,status=200)=>new Response(method==='HEAD'?null:body,{status,headers:{...headers,'Content-Type':type}});
const fail=(status)=>send(null,'GET','text/plain; charset=utf-8',status);
const nonempty=s=>typeof s==='string'&&s.trim();
export function mergeRegistry(base,native,archivePaths){
 if(base?.schema_version!==1||!Array.isArray(base.documents)||!Array.isArray(native))throw Error('Registry shape');
 const byId=new Map(),byPath=new Map();
 for(const d of base.documents){
   if(!safeId.test(d.id)||byId.has(d.id)||!day.test(d.date)||!nonempty(d.title_cs))throw Error('Baseline identity');
   byId.set(d.id,{...correctArchiveRegistryRow(d,base.baseline_commit),origin:'archive'});
   if(d.pdf){if(!safePdf.test(d.pdf)||byPath.has(d.pdf)||!sha.test(d.sha256))throw Error('Baseline PDF identity');byPath.set(d.pdf,d.id);}
 }
 const seen=new Set(),newRows=[];
 for(const n of native){
   if(!safeId.test(n.id)||seen.has(n.id)||!safePdf.test(n.url_path)||archivePath(n.url_path)!==n.url_path||!sha.test(n.sha256)||!day.test(n.timeline_date)||!nonempty(n.title_cs)||!nonempty(n.title_en))throw Error('Native identity');
   seen.add(n.id);
   const old=byId.get(n.id);
   if(old){
     if(old.pdf!==n.url_path||old.sha256!==n.sha256||old.date!==n.timeline_date)throw Error('Native conflicts with archive');
     continue; // retain historical titles, metadata and evidence classification
   }
   if(byPath.has(n.url_path)||archivePaths.has(n.url_path)||archivePaths.has('/web'+n.url_path))throw Error('Native path collision');
   const d={id:n.id,date:n.timeline_date,title_cs:n.title_cs,title_en:n.title_en,pdf:n.url_path,html:null,sha256:n.sha256,registry_sha256:n.sha256,integrity:'native_registry',side:null,document_type:null,institution_id:null,origin:'fastpublish'};
   byId.set(n.id,d);byPath.set(n.url_path,n.id);newRows.push(d);
 }
 const docs=[...byId.values()].sort((a,b)=>b.date.localeCompare(a.date)||a.id.localeCompare(b.id));
 return {schema_version:1,baseline_commit:base.baseline_commit,documents:docs,counts:{total:docs.length,archive:base.documents.length,native_new:newRows.length,native_mirrors:native.length-newRows.length}};
}
const archivePaths=new Set(baseline.archive_pdf_paths);
async function loadNative(env){
 const r=await env.DB.prepare('SELECT id,url_path,sha256,timeline_date,title_cs,title_en FROM publications ORDER BY timeline_date DESC,id').all();
 if(!Array.isArray(r.results))throw Error('Native query failed');
 return mergeRegistry(baseline,r.results,archivePaths);
}
async function load(env){
 const base=mergeLegacyMirrors(await loadNative(env),await availableMirrors(env),archivePaths);
 // The immutable deployment manifest is populated only after exact public
 // GitHub/R2 readback. Do not fetch the entire repaired archive on each
 // registry request; each requested PDF is independently hash-verified.
 return mergeRepairs(base,repairs);
}
async function loadRepairedCanonical(env,url,reg){
 const {canonical,institutions}=await loadCanonical(env,url,reg);
 return {canonical:applyCanonicalRepairs(canonical,reg),institutions};
}
async function liveSlalom(env,url,context){
 const base=applySlalomRepairs(await loadSlalom(env,url));
 // Native prefix is produced by mergeSlalom from its independently validated
 // recipient query; preserve those exact identities even on projection failure.
 const fallback={...base,native_row_ids:base.rows.slice(0,base.native_new_rows).map(r=>r.id)};
 try{
  const {registry,canonical,institutions}=await (context?context():loadSlalomContext(env,url));
  return projectLiveSlalom(fallback,canonical,registry,institutions);
 }catch(e){console.warn('live_slalom_projection_unavailable',e?.name||'Error');return fallback;}
}
async function loadSlalomContext(env,url){
 const registry=await load(env);
 const {canonical,institutions}=await loadRepairedCanonical(env,url,registry);
 return {registry,canonical,institutions};
}
async function renderSlalomSurface(html,env,url,lang,context){
 if(!html.includes('<!-- JUSTICE-SLALOM:BEGIN -->'))return html;
 try{return attachProjectedSlalom(html,await liveSlalom(env,url,context),lang);}
 catch(e){
  console.warn('live_slalom_render_unavailable',e?.name||'Error');
  const warning=lang==='en'?'Live filing registry temporarily unavailable; archived filings remain accessible.':'Živý registr podání je dočasně nedostupný; archiv podání zůstává dostupný.';
  return html.replace('<!-- JUSTICE-SLALOM:BEGIN -->','<p role="status">'+esc(warning)+'</p><!-- JUSTICE-SLALOM:BEGIN -->');
 }
}
function label(d,lang){
 const en=lang==='en';return en&&d.title_en?esc(d.title_en):esc(d.title_cs)+(en?' <small lang="en">(original Czech title)</small>':'');
}
function entry(d,lang){
 const title=label(d,lang),path=d.pdf||d.html;
 const link=path?'<a href="'+esc(path)+'">'+title+'</a>':title;
 const warning=d.integrity==='registry_hash_missing'?(lang==='en'?' — historical registry hash not recorded':' — historický hash v registru chybí'):d.integrity==='no_pdf'?(lang==='en'?' — no PDF in archive':' — bez PDF v archivu'):'';
 const context=d.covering_date?(lang==='en'?'Covering record dated: ':'Datum průvodní listiny: ')+'<time datetime="'+esc(d.covering_date)+'">'+esc(d.covering_date)+'</time> · '+(d.issue_date?(lang==='en'?'Issue date: ':'Datum vydání: ')+esc(d.issue_date):(lang==='en'?'Issue date unknown':'Datum vydání nedoloženo')):null;
 return '<li>'+(context??(d.date?'<time datetime="'+esc(d.date)+'">'+esc(d.date)+'</time>':(lang==='en'?'Issue date unknown':'Datum listiny neznámé')))+' — '+link+esc(warning)+'</li>';
}
function timeline(reg,canonical,lang){
 const dates=new Map(canonical.documents.map(d=>[d.id,{date:recordDisplayDate(d),issue_date:recordIssueDate(d),covering_date:hasAttachmentContext(d)?d.timeline_date:null}]));
 const records=reg.documents.map(d=>({...d,...dates.get(d.id)})).sort((a,b)=>(b.date??'').localeCompare(a.date??'')||a.id.localeCompare(b.id));
 const en=lang==='en';
 return '<!doctype html><html lang="'+lang+'"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>CannaInsider 3.0 – '+(en?'Chronology':'Chronologie')+'</title><style>body{font:16px system-ui;max-width:64rem;margin:2rem auto;padding:0 1rem;line-height:1.55}li{margin:.65rem 0}a{color:inherit}</style><main><h1>CannaInsider 3.0 – '+(en?'Chronology':'Chronologie')+'</h1><p>'+reg.counts.total+(en?' records; newest first.':' položek; nejnovější nahoře.')+'</p><p><a href="'+(en?'/en.html':'/')+'">'+(en?'Home':'Úvodní stránka')+'</a> · <a href="/chronology/?lang='+(en?'cs':'en')+'">'+(en?'Česky':'English')+'</a></p><ol>'+records.map(d=>entry(d,lang)).join('')+'</ol></main></html>';
}
function homePath(path){
 if(/^\/(?:web\/)?(?:kc\/)?(?:index\.html)?$/.test(path))return 'cs';
 if(/^\/(?:web\/)?(?:kc\/)?en\.html$/.test(path))return 'en';
 return null;
}
export default {async fetch(request,env){
 const method=request.method,url=new URL(request.url);
 if(!['GET','HEAD'].includes(method))return new Response(null,{status:405,headers:{...headers,Allow:'GET, HEAD'}});
 // Explicitly reserved dynamic endpoint, not routed through generic archive validation.
 const exactApi=url.pathname==='/api/registry'||url.pathname==='/ai-advocate-evidence-lab/api/registry';
 const path=exactApi?'/api/registry':archivePath(url.pathname);
 if(path===null)return fail(404);
 try{
  if(path==='/api/registry'){
   const reg=await load(env);
   const {canonical}=await loadRepairedCanonical(env,url,reg);
   const byId=new Map(canonical.documents.map(d=>[d.id,d]));
   const documents=reg.documents.map(d=>{const c=byId.get(d.id);return d.origin==='fastpublish'?{...d,side:c.submission_side,document_type:c.document_type,institution_id:c.institution_id,issue_date:c.issue_date}:d;});
   return send(JSON.stringify({...reg,documents}),method,'application/json; charset=utf-8');
  }
  if(path==='/data/documents-2026.json'||path==='/web/data/documents-2026.json'){
   const {canonical}=await loadRepairedCanonical(env,url,await load(env));return send(JSON.stringify(canonical),method,'application/json; charset=utf-8');
  }
  if(path==='/data/justice-slalom.json'||path==='/web/data/justice-slalom.json'){
   return send(JSON.stringify(await liveSlalom(env,url)),method,'application/json; charset=utf-8');
  }
  if(path==='/chronology'||path==='/chronology/'){
   const reg=await load(env);const {canonical}=await loadRepairedCanonical(env,url,reg);
   return send(timeline(reg,canonical,url.searchParams.get('lang')==='en'?'en':'cs'),method,'text/html; charset=utf-8');
  }
  if(path.startsWith('/snapshot/')){
   const p=path.slice('/snapshot'.length);
   if(archivePath(p)!==p||p.startsWith('/snapshot/'))return fail(404);
   const a=new URL(url);a.pathname=p.endsWith('/')?p+'index.html':p;
   const response=await env.ASSETS.fetch(new Request(a,request));
   const h=new Headers(response.headers);for(const [k,v] of Object.entries(headers))h.set(k,v);
   return new Response(method==='HEAD'?null:response.body,{status:response.status,headers:h});
  }
  const replacement=findRepair(path);
  if(replacement){
   // An exact reviewed archive replacement wins only at the two live aliases.
   // Snapshot paths were handled above; no fallback to obsolete bytes on error.
   assertArchiveTarget(await loadNative(env),replacement);
   return serveRepair(request,env,replacement);
  }
  const mirror=findMirror(path);
  if(mirror){
   // Validate against the historical/native registry first, without fetching
   // any unrelated R2 objects. An exact native row still wins. The requested
   // mirror is independently authenticated once by serveLegacyMirror.
   const reg=mergeLegacyMirrors(await loadNative(env),[mirror],archivePaths);
   const row=reg.documents.find(d=>d.id===mirror.canonical.id);
   if(row?.origin==='legacy_verified_publication')return serveLegacyMirror(request,env,mirror);
   if(!row)return fail(503);
  }
  const article=/^\/(?:web\/)?(zpravy|news)\/04082026-010\.html$/.exec(path);
  if(article){
   const response=await frozen.fetch(new Request(url,{method:'GET',headers:request.headers}),env);
   if(!response.ok)return response;
   const original=await response.text(),lang=article[1]==='news'?'en':'cs';
   // Share the context promise, but independently retain Slalom when it fails.
   const context=loadSlalomContext(env,url);
   let html=original;
   try{const {canonical,institutions}=await context;html=attachPublishedAttachments(attachGodot(original,godotAdditions(canonical,institutions),lang),canonical,lang);}
   catch(e){console.warn('article_registry_unavailable',e?.name||'Error');}
   return send(await renderSlalomSurface(html,env,url,lang,()=>context),method,'text/html; charset=utf-8');
  }
  const lang=homePath(path);
  if(lang){
   const get=new Request(url,{method:'GET',headers:request.headers});
   const response=await frozen.fetch(get,env);
   if(!response.ok)return response;
   const original=await response.text();
   const context=loadSlalomContext(env,url);
   let html=original;
   try{
    const {registry,canonical,institutions}=await context;
    html=renderLatestRecords(original,canonical.documents,lang,{institutions,publicRows:registry.documents,chronologyHref:'/chronology/?lang='+lang});
    if(original.includes('<!-- STATE-LOVE-HOME:BEGIN -->')){try{html=attachGodot(html,godotAdditions(canonical,institutions),lang);}catch(e){console.warn('native_godot_unavailable',e?.name||'Error');}}
   }catch(e){
    console.warn('unified_registry_unavailable',e?.name||'Error');
    const warning=lang==='en'?'Live chronology temporarily unavailable; archived content is still accessible.':'Živá chronologie je dočasně nedostupná; historický archiv zůstává dostupný.';
    html=original.replace('<section id="latest-records"','<p role="status">'+esc(warning)+'</p><section id="latest-records"');
   }
   return send(await renderSlalomSurface(html,env,url,lang,()=>context),method,'text/html; charset=utf-8');
  }
  return frozen.fetch(request,env);
 }catch(e){console.warn('unified_preview_failed',e?.name||'Error');return fail(503);}
}};
