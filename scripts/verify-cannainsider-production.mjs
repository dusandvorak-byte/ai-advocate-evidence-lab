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
const out01Marker='<meta name="ci-chronology-technical-parts" content="out01-v1">';
const out01Parent='doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni';
const out01Original='33e5db7f0c5e21b74d8220343abe50b74293513f0ddd5ee281ebd4fb05abead4';
const out01Pins=[
 ['d0dc0e3352bc59959e43feb750965e2c9a430ce97b2d34a5a69c08cd99dd836b',21],
 ['7a56277f04c027867fc6e7fb0b45ca62068f8d946d62f9cc46fa868ceaf4dd0a',48],
 ['b05fbba2cd61452077dc0967fe7addbee4127d47f3ad8a3aade6a206967dfcd9',63],
 ['a4ac9b8563bb8f51ff36e1852926cfe253b5cf51dfd004691efce8a89447e463',78],
 ['4e358291e796bbc686100ffe96a84174fc50ab95761ad43bec6b95cbcfd66349',93],
 ['0b1c9d9c440c36353bdb6fa8e927c2b24639a96b58399295037af4e3fcc3365d',107]
];
function exactTechnicalParts(canonicalRows,unifiedRows){
 const parts=out01Pins.map(([hash,last],i)=>{
  const id=out01Parent+(i?'-part-0'+(i+1):''),first=i?out01Pins[i-1][1]+1:1;
  const pdf='documents/2026-12-15/'+out01Parent.slice(7)+'-part-0'+(i+1)+'.pdf';
  const d=canonicalRows.get(id),u=unifiedRows.get(id),p=d?.public;
  assert.ok(d&&d.release_excluded!==true&&d.issue_date==='2026-12-15'&&d.reference==='29 A 93/2026'&&d.submission_side==='outgoing_from_user_or_alliance'&&d.institution_id==='CZ-KS-BRN'&&d.received_date===null,'OUT01 exact source identity '+id);
  assert.ok(p?.source_original_sha256===out01Original&&p.pdf===pdf&&p.sha256===hash&&p.source_public_page_count===last-first+1&&u?.pdf==='/'+pdf&&u.registry_sha256===hash,'OUT01 exact public PDF identity '+id);
  assert.ok(typeof p.approval_receipt==='string'&&p.approval_receipt.includes('Six consecutive parts represent one source document. Part '+(i+1)+'/6, source pages '+first+'–'+last+' of 107; not an independent filing or newly appended court annex.'),'OUT01 source pages '+id);
  assert.ok(i?d.document_type==='user_submission_attachment'&&d.annex_index===i&&d.parent_document_id===out01Parent&&d.relations?.filter(r=>r.type==='priloha_k'&&r.target_id===out01Parent).length===1&&!d.justice_slalom?.recipients?.length:d.document_type==='alliance_submission'&&!d.parent_document_id,'OUT01 source membership '+id);
  return {id,pdf:'/'+pdf,number:i+1,first,last};
 });
 assert.equal([...canonicalRows.values()].filter(d=>d.public?.source_original_sha256===out01Original).length,6,'OUT01 exact source membership count');
 return parts;
}
function exactTechnicalMarkup(parts,lang){
 const en=lang==='en';
 return '<details data-technical-parts><summary>'+(en?'6 technical parts · one 107-page submission':'6 technických částí · 107 stran jednoho podání')+'</summary><p>'+(en?'Not separate filings or new procedural annexes. Dispatch and delivery are not independently established.':'Nejde o samostatná podání ani nové procesní přílohy. Odeslání ani doručení není nezávisle doloženo.')+'</p>'+parts.map(p=>'<div data-technical-part-id="'+esc(p.id)+'"'+(p.number===1?'':' id="'+esc(p.id)+'"')+'><a href="'+esc(p.pdf)+'">'+(en?'Part ':'Část ')+p.number+' · '+(en?'source pages ':'původní strany ')+p.first+'–'+p.last+' · PDF</a> · <a href="/explorer/?lang='+lang+'&amp;view=all#'+encodeURIComponent(p.id)+'">'+(en?'Record':'Listina')+'</a></div>').join('')+'</details>';
}
export function verifyChronologyContext(html,reg,canon,lang,grouped=false){
 const direction=d=>d.submission_side==='incoming_from_state_or_public_institution'?'state':
  d.submission_side==='outgoing_from_user_or_alliance'?'out':
  d.submission_side==='incoming_from_private_institution'?'private':'unknown';
 const canonicalRows=registryMap(canon),unifiedRows=new Map(reg.documents.map(d=>[d.id,d]));
 assert.equal(unifiedRows.size,reg.documents.length,'Chronology unified duplicate ID');
 assert.deepEqual([...canonicalRows.keys()].sort(),[...unifiedRows.keys()].sort(),'Chronology registry membership differs');
 const parts=grouped?exactTechnicalParts(canonicalRows,unifiedRows):[];
 const continuations=new Set(parts.slice(1).map(p=>p.id));
 const logicalIds=[...canonicalRows.keys()].filter(id=>!continuations.has(id));
 const counts={all:logicalIds.length,state:0,out:0,private:0,unknown:0};
 const rows=[...html.matchAll(/<li id="(doc-[a-z0-9-]+)" data-document-id="(doc-[a-z0-9-]+)" data-direction="(state|out|private|unknown)">([\s\S]*?)<\/li>/g)];
 assert.equal(rows.length,logicalIds.length,'Chronology row count');
 assert.equal((html.match(/data-document-id=/g)||[]).length,rows.length,'Chronology extra context rows');
 const seen=new Set();
 for(const [,id,declared,side,body] of rows){
  assert.equal(id,declared,'Chronology unstable row ID');
  assert.ok(canonicalRows.has(id)&&!continuations.has(id)&&!seen.has(id),'Chronology unknown/duplicate ID '+id);seen.add(id);
  assert.equal(side,direction(canonicalRows.get(id)),'Chronology direction differs '+id);counts[side]++;
  const d=unifiedRows.get(id),path=d.pdf||d.html;
  if(path)assert.ok(body.includes('<a href="'+esc(path)+'">'),'Chronology original record link differs '+id);
  else assert.ok(!body.includes('<a href="'),'Chronology invents document link '+id);
 }
 assert.deepEqual([...seen].sort(),logicalIds.sort(),'Chronology logical membership differs');
 const technical=[...html.matchAll(/<details data-technical-parts>[\s\S]*?<\/details>/g)];
 assert.equal(technical.length,grouped?1:0,'Chronology technical group count');
 assert.equal((html.match(/data-technical-part-id=/g)||[]).length,parts.length,'Chronology exact nested membership count');
 if(grouped){
  const main=rows.find(row=>row[1]===out01Parent);
  assert.ok(main&&main[4].includes(exactTechnicalMarkup(parts,lang)),'OUT01 exact links, ranges and parent placement');
  assert.equal(technical[0][0],exactTechnicalMarkup(parts,lang),'OUT01 exact technical markup');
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
 // Exact grouped renderer distinguishes logical listins from registered records.
 // Preserve the legacy wording and enforce both counts in each locale.
 const n=counts.all,rawCount=canonicalRows.size,expectedSummary=lang==='en'
  ? `Showing ${n} records of ${n} ${grouped?`logical entries (${rawCount} registered records)`:'total'}. Sorted by the documented chronology date (issue date when it is the chronology date). `
  : `Zobrazeno ${n} položek z ${n} ${grouped?`položek (${rawCount} evidenčních záznamů)`:'listin'}. Řazení podle doloženého data chronologie (datum vydání, pokud je datem chronologie). `;
 assert.equal(summary.length,1,'Chronology visible count paragraph missing or duplicated');
 assert.equal(summary[0][1],expectedSummary,'Chronology visible count differs');
 return counts;
}
// Only semantic failures after authenticated-version chronology GETs have
// this typed error. Transport/status/version errors deliberately remain retryable.
export class ChronologyContractMismatch extends Error {
 constructor(cause){super('Chronology semantic invariant failed: '+cause.message,{cause});this.name='ChronologyContractMismatch';}
}
export const CHRONOLOGY_CONTRACT_EXIT=78;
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
  // The protected retained home assets are separately byte verified before this
  // final gate. Read both actual snapshot markers, never infer grouping from a
  // reduced row count; a missing/partial group fails closed.
  let grouped=false;
  if(chronologyContext){
   const homes=await boundedReads(['/snapshot/index.html','/snapshot/en.html'],async p=>(await get(p)).text(),2);
   const markers=homes.map(x=>x.split(out01Marker).length-1);
   assert.ok(markers[0]===markers[1]&&markers[0]<=1,'Chronology retained grouping markers differ');
   grouped=markers[0]===1;
  }
  const pages={};
  await timed('final.chronology_pair',()=>boundedReads(['cs','en'],async lang=>{
   pages[lang]=await(await get('/chronology/?lang='+lang)).text();
   assert.ok(pages[lang].includes('lang="'+lang+'"'),host+' chronology language '+lang);
   if(chronologyContext){
    try{verifyChronologyContext(pages[lang],reg,canon,lang,grouped);}
    catch(e){if(e instanceof assert.AssertionError)throw new ChronologyContractMismatch(e);throw e;}
   }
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
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 try{await main();}
 catch(e){if(e instanceof ChronologyContractMismatch){console.error(e);process.exitCode=CHRONOLOGY_CONTRACT_EXIT;}else throw e;}
}

