import test from 'node:test';
import assert from 'node:assert/strict';
import worker,{mergeRegistry} from './unified-preview-worker.mjs';
import {renderLatestRecords} from '../scripts/render-latest-records.mjs';
import baseline from './archive-registry-baseline.json' with { type: 'json' };
const doc=baseline.documents.find(x=>x.pdf&&x.integrity==='registry_hash_match');
const native={id:doc.id,url_path:doc.pdf,sha256:doc.sha256,timeline_date:doc.date,title_cs:'mirror',title_en:'mirror'};
const fresh={id:'doc-test-new',url_path:'/documents/test-new.pdf',sha256:'a'.repeat(64),timeline_date:'2026-12-12',title_cs:'New <safe>',title_en:'New English'};
const paths=new Set(baseline.archive_pdf_paths);
test('full historical registry preserved, exact mirrors deduplicated',()=>{const r=mergeRegistry(baseline,[native,fresh],paths);assert.equal(r.documents.length,393);assert.equal(r.counts.native_mirrors,1);assert.equal(r.documents[0].id,fresh.id);assert.equal(r.documents.find(x=>x.id===doc.id).title_cs,doc.title_cs);assert.equal(r.documents.filter(x=>x.integrity==='no_pdf').length,24);});
test('conflicting mirror hash or path fails closed',()=>{assert.throws(()=>mergeRegistry(baseline,[{...native,sha256:'b'.repeat(64)}],paths));assert.throws(()=>mergeRegistry(baseline,[{...fresh,url_path:doc.pdf}],paths));assert.throws(()=>mergeRegistry(baseline,[{...fresh,url_path:'/documents/collision.pdf'}],new Set(['/web/documents/collision.pdf'])));});
test('duplicates, traversal, missing English refused',()=>{assert.throws(()=>mergeRegistry(baseline,[fresh,fresh],paths));assert.throws(()=>mergeRegistry(baseline,[{...fresh,url_path:'/documents/../private/x.pdf'}],paths));assert.throws(()=>mergeRegistry(baseline,[{...fresh,title_en:''}],paths));});
test('canonical view escapes text and preserves content outside the panel',()=>{const r=mergeRegistry(baseline,[fresh],paths);const docs=r.documents.map(x=>({id:x.id,user_title:x.title_cs,title_en:x.title_en,issue_date:x.date,public:{pdf:x.pdf}}));const h=renderLatestRecords('<main><section id="latest-records">archive</section><p>outside</p></main>',docs,'cs',{publicRows:r.documents});assert.match(h,/New &lt;safe&gt;/);assert.match(h,/<p>outside<\/p>/);assert.doesNotMatch(h,/canna3-live-publications/);assert.throws(()=>renderLatestRecords('<main></main>',docs,'cs'));});
const env=(failDb=false)=>({ASSETS:{fetch:async r=>{const p=new URL(r.url).pathname;if(p==='/data/documents-2026.json')return Response.json({documents:baseline.documents.map(d=>({id:d.id,user_title:d.title_cs,title_en:d.title_en,issue_date:d.date,submission_side:d.side,document_type:d.document_type,public:{pdf:d.pdf?.slice(1)??null,sha256:d.registry_sha256}}))});if(p==='/data/institutions.json')return Response.json({institutions:[]});return p==='/index.html'?new Response('<main><section id="latest-records">archive</section></main>'):new Response(null,{status:404});}},DB:{prepare:q=>({all:async()=>{if(failDb)throw Error('down');return {results:q.includes('native_document_metadata')?[]:[fresh]};}})}});
test('new API and homepage show same registry, raw snapshot unchanged',async()=>{const e=env();const get=p=>worker.fetch(new Request('https://x.test'+p),e);const r=await get('/api/registry');assert.equal((await r.json()).counts.total,393);const home=await(await get('/')).text();assert.match(home,/data-canonical-document-count="393"/);assert.match(home,/latest-record-older/);assert.doesNotMatch(home,/canna3-live-publications/);assert.doesNotMatch(await(await get('/snapshot/index.html')).text(),/canna3-live-publications/);assert.match(await(await get('/chronology/?lang=en')).text(),/New English/);});
test('database outage does not block frozen homepage',async()=>{const e=env(true);const r=await worker.fetch(new Request('https://x.test/'),e);assert.equal(r.status,200);assert.match(await r.text(),/historický archiv zůstává dostupný/);const api=await worker.fetch(new Request('https://x.test/api/registry'),e);assert.equal(api.status,503);});

test('canonical and unified public API agree on ID, digest and unclassified direction',async()=>{const e=env();const get=p=>worker.fetch(new Request('https://x.test'+p),e);const u=await (await get('/api/registry')).json(),c=await (await get('/data/documents-2026.json')).json();assert.equal(c.documents.length,u.counts.total);const n=u.documents.find(x=>x.id===fresh.id),d=c.documents.find(x=>x.id===fresh.id);assert.equal(n.sha256,d.public.sha256);assert.equal(n.side,d.submission_side);assert.equal(d.submission_side,'unclassified');assert.equal(d.issue_date,null);assert.deepEqual(await(await get('/web/data/documents-2026.json')).json(),c);});

test('both dynamic registries expose the reviewed KPR hash while snapshot stays unchanged',async()=>{
 const e=env(),get=p=>worker.fetch(new Request('https://x.test'+p),e);
 const id='doc-cz-kpr-2026-08-07-kpr-5772-2026-2';
 const prior=baseline.documents.find(x=>x.id===id);
 const u=await (await get('/api/registry')).json(),c=await (await get('/data/documents-2026.json')).json();
 const row=u.documents.find(x=>x.id===id),record=c.documents.find(x=>x.id===id);
 assert.equal(row.integrity,'registry_hash_match');
 assert.equal(row.registry_sha256,prior.sha256);
 assert.equal(record.public.sha256,prior.sha256);
 assert.equal(prior.registry_sha256,null);
 assert.deepEqual(await(await get('/web/data/documents-2026.json')).json(),c);
 const snap=await(await get('/snapshot/data/documents-2026.json')).json();
 assert.equal(snap.documents.find(x=>x.id===id).public.sha256,null);
});

test('exact mirror PDF reads only the requested object; missing bytes fail closed and native collision remains rejected',async()=>{
 const {mirrors}=await import('./legacy-public-mirror.mjs');
 const item=mirrors[1],seen=[];
 const e=env();e.PUBLIC_PDF={async get(key){seen.push(key);return null;}};
 const get=p=>worker.fetch(new Request('https://x.test'+p),e);
 assert.equal((await get(item.path)).status,503);
 assert.deepEqual(seen,[item.object_key]);
 seen.length=0;
 assert.equal((await get('/web'+item.path)).status,503);
 assert.deepEqual(seen,[item.object_key]);
 const collision=env();
 collision.DB={prepare:()=>({all:async()=>({results:[{...fresh,url_path:item.path}]})})};
 collision.PUBLIC_PDF={async get(){throw Error('must not fetch after collision');}};
 assert.equal((await worker.fetch(new Request('https://x.test'+item.path),collision)).status,503);
});

test('Slalom JSON and all six HTML surfaces retain validated native row during projection or canonical failure',async()=>{
 const old={id:'doc-frozen--CZ-X',document_id:'doc-frozen',archive_number:1,number:1,recipient_order:0,date:'2026-07-02',recipient_id:'CZ-X',recipient_cs:'Soud',recipient_en:'Court',role:'primary',reference:'Ref',subject_cs:'Old',subject_en:'Old',pdf:'documents/frozen.pdf',pdf_sha256:'b'.repeat(64),pdf_kind:'original'};
 const n={document_id:fresh.id,sha256:fresh.sha256,public_sha256:fresh.sha256,url_path:fresh.url_path,timeline_date:fresh.timeline_date,title_cs:fresh.title_cs,title_en:fresh.title_en,archive_number:2,recipient_id:'CZ-X',recipient_order:0,recipient_cs:'Soud',recipient_en:'Court',role:'primary',reference:'Ref'};
 const markup='<main><section id="latest-records">archive</section><!-- JUSTICE-SLALOM:BEGIN --><p class="justice-slalom-intro">Old</p><table><tbody><tr data-slalom-id="'+old.id+'" data-row-number="1" data-document-id="'+old.document_id+'" data-recipient-id="'+old.recipient_id+'" data-filing-date="'+old.date+'"><td class="slalom-number">1</td><td><a href="/'+old.pdf+'">Historic label</a></td></tr></tbody></table><!-- JUSTICE-SLALOM:END --></main>';
 for(const fail of ['projection','canonical','institutions','metadata']){
  const e=env(),read=e.ASSETS.fetch;
  e.ASSETS.fetch=async req=>{
   const p=new URL(req.url).pathname;
   if(p==='/data/justice-slalom.json')return Response.json({schema_version:'1.0',filings:1,rows:[old]});
   if((fail==='canonical'&&p==='/data/documents-2026.json')||(fail==='institutions'&&p==='/data/institutions.json'))return new Response(null,{status:503});
   if(p.endsWith('.html'))return new Response(markup);
   return read(req);
  };
  e.DB.prepare=q=>({all:async()=>{
   if(q.includes('JOIN native_filing_recipients'))return {results:[n]};
   if(q.includes('native_document_metadata')){if(fail==='metadata')throw Error('metadata unavailable');return {results:[]};}
   return {results:[fresh]};
  }});
  const get=p=>worker.fetch(new Request('https://x.test'+p),e);
  for(const path of ['/data/justice-slalom.json','/web/data/justice-slalom.json']){
   const res=await get(path);assert.equal(res.status,200,fail+path);
   const j=await res.json();assert.equal(j.filings,2);assert.equal(j.rows.length,2);assert.deepEqual(j.native_row_ids,[fresh.id+'--CZ-X']);assert.equal(j.rows[1].id,old.id);
  }
  for(const path of ['/','/en.html','/kc/','/kc/en.html','/zpravy/04082026-010.html','/news/04082026-010.html']){
   const res=await get(path);assert.equal(res.status,200,fail+path);const html=await res.text();
   assert.match(html,/data-slalom-id="doc-test-new--CZ-X"/,fail+path);assert.match(html,/Historic label/);assert.equal((html.match(/data-slalom-id=/g)||[]).length,2);
  }
 }
});
