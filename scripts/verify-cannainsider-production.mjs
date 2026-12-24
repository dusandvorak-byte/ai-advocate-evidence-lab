// Read-only final document publication gate. GitHub Pages supplies expectations only.
// Never accept a source-site response as production verification.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFile,writeFile} from 'node:fs/promises';
import {pathToFileURL} from 'node:url';
const origins=['https://cannainsider.eu','https://www.cannainsider.eu'];
const sha=/^[a-f0-9]{64}$/,commit=/^[a-f0-9]{40}$/;
const path=/^documents\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.pdf$/;
const uuid=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const digest=b=>createHash('sha256').update(b).digest('hex');
const fields=['user_title','title_en','issue_date','received_date','timeline_date','timeline_date_basis','institution_id','reference','document_type','submission_side'];
const publicFields=['pdf','sha256','source_original_sha256','source_public_size_bytes','source_public_page_count','verification_status','repair_history'];
// Bounded read-only jobs. On failure drain all already started reads before
// returning an error to the rollback transaction; never start further work.
async function boundedReads(items,fn,limit=6){
 const results=new Array(items.length);let next=0,failed=false,error;
 async function worker(){
  while(!failed&&next<items.length){
   const i=next++;
   try{results[i]=await fn(items[i]);}catch(e){if(!failed){failed=true;error=e;}}
  }
 }
 await Promise.all(Array.from({length:Math.min(limit,items.length)},worker));
 if(failed)throw error;
 return results;
}
async function timed(label,fn){
 const start=performance.now();let ok=0;
 try{const result=await fn();ok=1;return result;}
 finally{console.error('PERF '+label+' seconds='+((performance.now()-start)/1000).toFixed(3)+' ok='+ok);}
}
const value=(o,k)=>o?.[k]??null;
const canonical=d=>Object.fromEntries([...fields.map(k=>[k,value(d,k)]),['public',Object.fromEntries(publicFields.map(k=>[k,value(d.public,k)]))]]);
const sorted=o=>Array.isArray(o)?o.map(sorted):o&&typeof o==='object'?Object.fromEntries(Object.keys(o).sort().map(k=>[k,sorted(o[k])])):o;
const same=(a,b)=>JSON.stringify(sorted(a))===JSON.stringify(sorted(b));
function registryMap(reg){
 assert.ok(Array.isArray(reg?.documents),'Invalid registry');
 const out=new Map(),paths=new Set();
 for(const d of reg.documents){
  assert.match(d.id,/^doc-[a-z0-9-]+$/);assert.ok(!out.has(d.id),'Duplicate ID '+d.id);
  if(d.public?.pdf){assert.ok(!paths.has(d.public.pdf),'Duplicate PDF path '+d.public.pdf);paths.add(d.public.pdf);}
  out.set(d.id,d);
 }
 return out;
}
export function selectDelta(previous,target){
 const old=registryMap(previous),next=registryMap(target),selected=[];
 for(const [id,d] of old)if(d.public?.pdf){
  assert.ok(next.get(id)?.public?.pdf,'Unreviewed removal of public PDF '+id);
  assert.equal(next.get(id).public.pdf,d.public.pdf,'Public path changed '+id);
 }
 for(const [id,d] of next){
  if(!d.public?.pdf)continue;
  const prior=old.get(id);
  if(prior&&same(canonical(prior),canonical(d)))continue;
  assert.match(d.public.pdf,path);assert.match(d.public.sha256,sha);
  assert.ok(Number.isSafeInteger(d.public.source_public_size_bytes)&&d.public.source_public_size_bytes>0,'Missing exact public byte length '+id);
  assert.ok(d.user_title&&d.title_en,'Missing bilingual title '+id);
  const bytes=!prior||prior.public?.sha256!==d.public.sha256||prior.public?.source_public_size_bytes!==d.public.source_public_size_bytes;
  selected.push({d,bytes});
 }
 return selected;
}
function exactRow(rows,id,label){
 assert.ok(Array.isArray(rows),label+' shape');
 const found=rows.filter(x=>x.id===id);
 assert.equal(found.length,1,label+' missing or duplicated '+id);return found[0];
}
function esc(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
function date(d){return d.document_type==='state_record_attachment'&&d.timeline_date_basis&&d.timeline_date?d.timeline_date:d.issue_date??null;}
// The context generation has an exact semantic readback, using the existing
// two chronology responses only. Older retained generations are unaffected.
export function verifyChronologyContext(html,reg,canon,lang){
 const direction=d=>d.submission_side==='incoming_from_state_or_public_institution'?'state':
  d.submission_side==='outgoing_from_user_or_alliance'?'out':
  d.submission_side==='incoming_from_private_institution'?'private':'unknown';
 const canonicalRows=registryMap(canon),unifiedRows=new Map(reg.documents.map(d=>[d.id,d]));
 assert.equal(unifiedRows.size,reg.documents.length,'Chronology unified duplicate ID');
 assert.deepEqual([...canonicalRows.keys()].sort(),[...unifiedRows.keys()].sort(),'Chronology registry membership differs');
 const counts={all:canonicalRows.size,state:0,out:0,private:0,unknown:0};
 const rows=[...html.matchAll(/<li id="(doc-[a-z0-9-]+)" data-document-id="(doc-[a-z0-9-]+)" data-direction="(state|out|private|unknown)">([\s\S]*?)<\/li>/g)];
 assert.equal(rows.length,canonicalRows.size,'Chronology row count');
 assert.equal((html.match(/data-document-id=/g)||[]).length,rows.length,'Chronology extra context rows');
 const seen=new Set();
 for(const [,id,declared,side,body] of rows){
  assert.equal(id,declared,'Chronology unstable row ID');
  assert.ok(canonicalRows.has(id)&&!seen.has(id),'Chronology unknown/duplicate ID '+id);seen.add(id);
  assert.equal(side,direction(canonicalRows.get(id)),'Chronology direction differs '+id);counts[side]++;
  const d=unifiedRows.get(id),path=d.pdf||d.html;
  if(path)assert.ok(body.includes('<a href="'+esc(path)+'">'),'Chronology original record link differs '+id);
  else assert.ok(!body.includes('<a href="'),'Chronology invents document link '+id);
 }
 const nav=(html.match(/<nav aria-label="(?:Record direction|Směr listin)" class="ci-chron-nav">[\s\S]*?<\/nav>/g)||[]);
 assert.equal(nav.length,1,'Chronology direction navigation missing');
 for(const [side,count] of Object.entries(counts)){
  const href='/chronology/?lang='+lang+'&amp;side='+side;
  const links=[...nav[0].matchAll(/<a (aria-current="page" )?href="([^"]+)">([^<]+)<\/a>/g)].filter(row=>row[2]===href);
  assert.equal(links.length,1,'Chronology missing/duplicate filter '+side);
  assert.equal(Boolean(links[0][1]),side==='all','Chronology incorrect default selection '+side);
  assert.ok(links[0][3].endsWith(' ('+count+')'),'Chronology filter count differs '+side);
 }
 assert.equal((nav[0].match(/<a /g)||[]).length,Object.keys(counts).length,'Chronology unexpected direction filter');
 const summary=[...html.matchAll(/<main><h1>[^<]+<\/h1><p>([^<]+)<\/p>/g)];
 const n=counts.all,expectedSummary=lang==='en'
  ? `Showing ${n} records of ${n} total. Sorted by the documented chronology date (issue date when it is the chronology date). `
  : `Zobrazeno ${n} položek z ${n} listin. Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie). `;
 assert.equal(summary.length,1,'Chronology visible count paragraph missing or duplicated');
 assert.equal(summary[0][1],expectedSummary,'Chronology visible count differs');
 return counts;
}
export async function verifyProduction(previous,target,{fetchImpl=fetch,stamp=String(Date.now()),timeoutMs=30000,webOnly=false,expectedRevision=null,chronologyContext=false}={}){
 const selected=selectDelta(previous,target);
 if(webOnly){assert.equal(selected.length,0,'Web-only cannot change a document');assert.ok(same(previous,target),'Web-only registry changed');assert.match(expectedRevision??'',commit);}
 if(!selected.length&&!webOnly)return {status:'no_document_delta',changed_documents:0,downloaded_pdfs:0,hosts:[]};
 let version=null;const hosts=[];
 // Both production hostnames are mandatory; no source-site fallback.
 const pdfChecks=[];
 for(const host of origins){
  const get=async(p,method='GET')=>{
   const u=new URL(host+p);u.searchParams.set('production_verify',stamp);
   const r=await fetchImpl(u.href,{method,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(timeoutMs)});
   assert.equal(r.status,200,host+' '+method+' '+p);
   const v=r.headers.get('x-cannainsider-version');
   assert.match(v??'',uuid,host+' runtime version missing');
   if(version===null)version=v;else assert.equal(v,version,host+' runtime version changed');
   return r;
  };
  const [reg,canon]=await timed('final.registry_pair',()=>boundedReads(['/api/registry','/data/documents-2026.json'],async p=>(await get(p)).json(),2));
  assert.equal(reg.counts.total,reg.documents.length,'Unified count');
  assert.equal(canon.documents.length,reg.documents.length,'Canonical count');
  if(webOnly){
   const expected=[...registryMap(target).keys()].sort();
   assert.deepEqual([...registryMap(canon).keys()].sort(),expected,host+' canonical ID set');
   assert.deepEqual(reg.documents.map(x=>x.id).sort(),expected,host+' unified ID set');
   const release=await(await get('/api/release')).json();
   assert.equal(release.version,version,host+' release runtime version');
   assert.equal(release.runtime_revision,expectedRevision,host+' D1 revision changed');
   assert.match(release.runtime_snapshot_sha256??'',sha,host+' D1 snapshot hash');
  }
  const pages={};
  await timed('final.chronology_pair',()=>boundedReads(['cs','en'],async lang=>{
   pages[lang]=await(await get('/chronology/?lang='+lang)).text();
   assert.ok(pages[lang].includes('lang="'+lang+'"'),host+' chronology language '+lang);
   if(chronologyContext)verifyChronologyContext(pages[lang],reg,canon,lang);
  },2));
  for(const {d,bytes} of selected){
   const p=d.public,u=exactRow(reg.documents,d.id,host+' unified registry'),c=exactRow(canon.documents,d.id,host+' canonical registry');
   assert.ok(same(canonical(c),canonical(d)),host+' canonical identity mismatch '+d.id);
   assert.equal(u.pdf,'/'+p.pdf);assert.equal(u.sha256,p.sha256);assert.equal(u.registry_sha256,p.sha256);
   assert.equal(u.title_cs,d.user_title);assert.equal(u.title_en,d.title_en);
   assert.equal(u.date,date(d));assert.equal(u.issue_date,d.issue_date??null);
   assert.equal(u.side,d.submission_side);assert.equal(u.document_type,d.document_type);assert.equal(u.institution_id,d.institution_id);
   for(const [lang,title] of [['cs',d.user_title],['en',d.title_en]]){
    assert.ok(pages[lang].includes('<a href="/'+esc(p.pdf)+'">'+esc(title)+'</a>'),host+' chronology link '+lang+' '+d.id);
   }
   for(const alias of ['/'+p.pdf,'/web/'+p.pdf]){
    pdfChecks.push(async()=>{
     const head=await timed('final.pdf_head',()=>get(alias,'HEAD'));assert.match(head.headers.get('content-type')??'',/^application\/pdf\b/i);
     assert.equal(Number(head.headers.get('content-length')),p.source_public_size_bytes,host+' HEAD size '+alias);
     if(bytes){
      await timed('final.pdf_get',async()=>{
       const r=await get(alias);assert.match(r.headers.get('content-type')??'',/^application\/pdf\b/i);
       const b=Buffer.from(await r.arrayBuffer());assert.equal(b.length,p.source_public_size_bytes,host+' PDF size '+alias);
       assert.equal(digest(b),p.sha256,host+' PDF SHA-256 '+alias);
      });
     }
    });
   }
  }
  hosts.push({host,registry_count:reg.documents.length,verified_documents:selected.length});
 }
 await timed('final.pdf_batch',()=>boundedReads(pdfChecks,check=>check()));
 return {status:'live_readback_verified',runtime_version:version,changed_documents:selected.length,downloaded_pdfs:selected.filter(x=>x.bytes).length,hosts};
}
async function main(){
 const [oldPath,targetPath,baselineSha,targetSha,output,...modes]=process.argv.slice(2);
 assert.ok(modes.length===new Set(modes).size&&modes.every(mode=>mode==='--web-only'||mode==='--chronology-context'),'Unknown readback mode');
 const webOnly=modes.includes('--web-only'),chronologyContext=modes.includes('--chronology-context');
 if(webOnly)assert.equal(baselineSha,targetSha,'Web-only document revision changed');
 assert.ok(oldPath&&targetPath&&output,'Usage: node script previous.json target.json baselineCommit targetCommit receipt.json');
 assert.match(baselineSha??'',commit);assert.match(targetSha??'',commit);
 const [previous,target]=await Promise.all([oldPath,targetPath].map(async p=>JSON.parse(await readFile(p,'utf8'))));
 const result={...(await verifyProduction(previous,target,{webOnly,expectedRevision:targetSha,chronologyContext})),baseline_sha:baselineSha,target_sha:targetSha,verified_at:new Date().toISOString()};
 console.log(JSON.stringify(result));
 if(result.status==='live_readback_verified')await writeFile(output,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)await main();

