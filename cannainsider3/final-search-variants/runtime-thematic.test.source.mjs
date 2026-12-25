import test from 'node:test';
import assert from 'node:assert/strict';
import {projectGodot,attachLiveGodot,godotUnavailable,canonicalForUnrenderedAttachments,attachExplicitLiveAnnexes} from './runtime-godot.mjs';
import {projectSlalom} from './runtime-justice-slalom-projection.mjs';
import {projectLiveSlalom,attachProjectedSlalom} from './runtime-live-slalom-projection.mjs';
const IN='incoming_from_state_or_public_institution',OUT='outgoing_from_user_or_alliance';
const institution={id:'CZ-COURT',name:'Soud',name_en:'Court'};
const hs='abcdef';
const doc=(id,{side=IN,type='state_record',date='2026-11-25',relations=[],recipient,hash='a',pdf=true}={})=>({id:'doc-'+id,issue_date:date,institution_id:'CZ-COURT',user_title:'CZ '+id,title_en:'EN '+id,reference:'Ref '+id,submission_side:side,document_type:type,relations,public:pdf?{pdf:'documents/'+id+'.pdf',sha256:hash.repeat(64),verification_status:'published',source_original_sha256:hash.repeat(64)}:{pdf:null,sha256:null},...(recipient?{recipients:recipient}:{})});
const old=doc('old',{hash:hs[0],relations:[{type:'reakce_na',target_id:'doc-filing'}]}),appeal=doc('appeal',{side:OUT,type:'appeal',hash:hs[1],relations:[{type:'reakce_na',target:'doc-old'}],recipient:[{institution_id:institution.id,role:'primary'}]}),filing=doc('filing',{side:OUT,type:'user_submission',hash:hs[2],recipient:[{institution_id:institution.id,role:'copy'}]}),fresh=doc('fresh',{type:'official_response',date:'2026-12-15',hash:hs[3],relations:[{type:'reakce_na',target_id:'doc-appeal'}]}),order=doc('order',{type:'court_order',date:'2026-06-01',hash:hs[4]}),attachment=doc('attachment',{type:'state_record_attachment',hash:hs[5]}),noPdf=doc('nopdf',{pdf:false});
const registry=rows=>({documents:rows,counts:{total:rows.length}});
const canonical=registry([old,appeal,filing,fresh,order,attachment,noPdf]);
const unified=registry(canonical.documents.map(d=>({id:d.id,issue_date:d.issue_date,pdf:d.public.pdf?'/'+d.public.pdf:null,sha256:d.public.sha256,registry_sha256:d.public.sha256,origin:'archive'})));
function historic(en){const id=en?'en-chronology-list':'chronologie-seznam',a=en?'en-':'';return '<main><p class="justice-slalom-intro">1 '+(en?'responses of state love':'reakcí státní lásky')+'</p><table id="'+id+'"'+(en?' data-english-chronology-count="1"':'')+'><thead><tr><th>Table</th></tr></thead><tbody><tr id="'+a+'doc-old" '+(en?'data-document-id':'data-state-love-id')+'="doc-old" data-row-number="1"><td>1</td><td>25.11.</td><td>Historical authority</td><td>Ref</td><td>Historical authored description · <a href="listiny/doc-old.html">Evidence page</a></td><td class="state-love-relation-cell"'+(en?'':'>')+'<span class="state-love-related" data-related-document-id="doc-filing">Historical relation · <a href="documents/filing.pdf">PDF</a></span></td><td class="state-love-relation-cell"><span class="state-love-related" data-related-document-id="doc-appeal">Historical remedy · <a href="documents/appeal.pdf">PDF</a></span></td></tr></tbody></table><p>outside</p></main>';}
test('current incoming state, official response and court order, not attachments or outgoing',()=>{
 const p=projectGodot(canonical,unified,[institution]);assert.deepEqual(p.rows.map(r=>r.doc.id),['doc-fresh','doc-nopdf','doc-old','doc-order']);const o=p.rows.find(r=>r.doc.id==='doc-old');assert.deepEqual(o.sources.map(d=>d.id),['doc-filing']);assert.deepEqual(o.remedies.map(d=>d.id),['doc-appeal']);assert.deepEqual(p.rows[0].sources.map(d=>d.id),['doc-appeal']);
});
test('CZ/EN preserve historical anchors and evidence, repair malformed EN, and use only exact public PDF paths',()=>{
 for(const en of [false,true]){const output=attachLiveGodot(historic(en),canonical,unified,[institution],en?'en':'cs');assert.equal((output.match(/data-row-number=/g)||[]).length,4);assert.match(output,/Historical authored description/);assert.match(output,/Historical relation/);assert.match(output,/Historical remedy/);assert.match(output,/href="\/ai-advocate-evidence-lab\/documents\/old.pdf"/);assert.doesNotMatch(output,/href="listiny\/doc-old.html"/);assert.doesNotMatch(output,/class="state-love-relation-cell"<span/);assert.match(output,/data-related-document-id="doc-appeal"/);assert.match(output,/data-row-number="4"/);assert.match(output,/<p>outside<\/p>/);assert(!output.includes('id="'+(en?'en-':'')+'doc-attachment"'));assert.match(output,en?/No public PDF/:/PDF nezveřejněno/);if(en)assert.match(output,/data-english-chronology-count="4"/);}
});
test('Godot failure is explicit; ID/path/hash loss or relation loss not silently accepted',()=>{
 const bad=structuredClone(unified);bad.documents[0].sha256='f'.repeat(64);assert.throws(()=>attachLiveGodot(historic(false),canonical,bad,[institution],'cs'),/PDF identity/);const less=structuredClone(canonical);less.documents[0].relations=[];assert.throws(()=>attachLiveGodot(historic(false),less,unified,[institution],'cs'),/historical relation absent/);assert.match(godotUnavailable(historic(false),'cs'),/nikoli aktuální úplný registr/);assert.match(godotUnavailable(historic(true),'en'),/not the current complete registry/);
});
test('existing attachment card keeps its exact link without blocking Godot or duplicating the attachment',()=>{
 const html='<main><li data-attachment-id="doc-attachment"><a href="/ai-advocate-evidence-lab/documents/attachment.pdf">Archive</a></li></main>';assert.deepEqual(canonicalForUnrenderedAttachments(html,canonical).documents.map(d=>d.id),canonical.documents.filter(d=>d.id!==attachment.id).map(d=>d.id));assert.throws(()=>canonicalForUnrenderedAttachments(html.replace('attachment.pdf','wrong.pdf'),canonical),/attachment identity mismatch/);assert.throws(()=>canonicalForUnrenderedAttachments(html.replace('</main>',html.slice(6,-7)+'</main>'),canonical),/attachment identity mismatch/);
});
test('approved explicit D1 annex visible separately without legacy origin, covering date or main count change',()=>{
 const annex={...attachment,parent_document_id:old.id,annex_index:1,relations:[{type:'priloha_k',target_id:old.id}],public:{...attachment.public,approval_receipt:'exact authorized public identity'}};
 const c=registry(canonical.documents.map(d=>d.id===annex.id?annex:d));
 for(const en of [false,true]){
  const lang=en?'en':'cs',godot=attachLiveGodot(historic(en),c,unified,[institution],lang),out=attachExplicitLiveAnnexes(godot,c,unified,lang);
  assert.match(out,/data-attachment-id="doc-attachment"/);assert.match(out,/documents\/attachment.pdf/);assert.match(out,new RegExp('href="#'+(en?'en-':'')+'doc-old"'));
  assert.equal((out.match(/data-row-number=/g)||[]).length,4);assert.equal((out.match(/data-attachment-id=/g)||[]).length,1);assert.equal(attachExplicitLiveAnnexes(out,c,unified,lang),out);
  assert.match(out,en?/Date of issue alone is not evidence of delivery/:/Datum vydání samo neprokazuje doručení/);
  const broken=structuredClone(unified);broken.documents.find(d=>d.id===annex.id).sha256='0'.repeat(64);assert.throws(()=>attachExplicitLiveAnnexes(godot,c,broken,lang),/PDF identity/);
  const unapproved=structuredClone(c);delete unapproved.documents.find(d=>d.id===annex.id).public.approval_receipt;assert.equal(attachExplicitLiveAnnexes(godot,unapproved,unified,lang),godot);
  const unrelated=structuredClone(c);unrelated.documents.find(d=>d.id===annex.id).relations=[];assert.equal(attachExplicitLiveAnnexes(godot,unrelated,unified,lang),godot);
 }
});
const recipient=(id,role)=>({institution_id:id,role});
const oldRow={id:'doc-filing--CZ-COURT',document_id:'doc-filing',number:1,archive_number:10,date:filing.issue_date,recipient_id:institution.id,recipient_order:0,recipient_cs:'Soud',recipient_en:'Court',role:'copy',reference:'',subject_cs:'CZ',subject_en:'EN',pdf:filing.public.pdf,pdf_kind:'original',pdf_sha256:filing.public.sha256};
const base={schema_version:'1.0',filings:1,rows:[oldRow],native_new_rows:0,native_row_ids:[]};
function slalomMarkup(){return '<main><!-- JUSTICE-SLALOM:BEGIN --><p class="justice-slalom-intro">Old</p><table><tbody><tr data-slalom-id="'+oldRow.id+'" data-row-number="1" data-document-id="'+oldRow.document_id+'" data-recipient-id="'+oldRow.recipient_id+'" data-filing-date="'+oldRow.date+'"><td class="slalom-number">1</td><td><a href="/'+oldRow.pdf+'">Historical label</a></td></tr></tbody></table><!-- JUSTICE-SLALOM:END --></main>';}
test('Slalom admits approved appeal and alliance roles but never derives addressees from author, title, institution or attachments',()=>{
 const missing=doc('missing',{side:OUT,type:'appeal',hash:'a'}),alliance=doc('alliance',{side:OUT,type:'alliance_submission',hash:'d',recipient:[recipient(institution.id,'through')]}),outAttachment=doc('outattachment',{side:OUT,type:'user_submission_attachment',hash:'e',recipient:[recipient(institution.id,'copy')]}),invalid=doc('invalid',{side:OUT,type:'appeal',hash:'f',recipient:[recipient('CZ-UNKNOWN','primary')]});
 const d=[filing,appeal,missing,alliance,outAttachment,invalid],p=projectSlalom(registry(d),base,{public_pdf_links:d.map(x=>x.public.pdf)},{institutions:[institution]});assert.equal(p.rows.length,3);assert.deepEqual(new Set(p.added),new Set(['doc-appeal','doc-alliance']));assert.deepEqual(p.pending.map(x=>x.reason),['recipient_metadata_missing','not_independent_submission','recipient_metadata_incomplete']);assert.equal(p.rows.find(r=>r.document_id==='doc-alliance').role,'through');assert.equal(p.rows.find(r=>r.document_id==='doc-filing').role,'copy');assert.equal(p.rows.find(r=>r.document_id==='doc-filing').pdf_sha256,oldRow.pdf_sha256);
});
test('pending categories are view-only; exact public JSON receipt fields and existing rows retain shape',()=>{
 const noRec=doc('missing',{side:OUT,type:'appeal',hash:'a'}),docs=[filing,noRec],c=registry(docs),u=registry(docs.map(d=>({id:d.id,pdf:'/'+d.public.pdf,sha256:d.public.sha256,origin:'archive'})));const s=projectLiveSlalom(base,c,u,[institution]);const json=JSON.parse(JSON.stringify(s));assert.deepEqual(json,{...base,native_row_ids:[],projection_new_rows:0,projection_pending_count:1});assert.equal(s.projection_pending_summary.recipient_metadata_missing,1);assert.match(attachProjectedSlalom(slalomMarkup(),s,'cs'),/1 čeká na ověřené adresáty/);assert.match(attachProjectedSlalom(slalomMarkup(),s,'en'),/1 awaiting verified recipient metadata/);assert.match(attachProjectedSlalom(slalomMarkup(),s,'cs'),/Datum listiny není samo o sobě dokladem odeslání nebo doručení/);
});

// Executed when this test is installed into the exact pinned Worker checkout.
// Direct local module tests do not require the historical Worker dependency tree.
import {existsSync} from 'node:fs';
test('all allowlisted live routes follow the selected D1 snapshot, one read and no writes, including rollback',{skip:!existsSync(new URL('./unified-preview-worker.mjs',import.meta.url))},async()=>{
 const {default:worker}=await import('./unified-preview-worker.mjs');
 const native=[old,filing,appeal,fresh].map(d=>({id:d.id,url_path:'/'+d.public.pdf,sha256:d.public.sha256,timeline_date:d.issue_date,title_cs:d.user_title,title_en:d.title_en}));
 let active=false,reads=0;const sqls=[];
 const env={DB:{prepare(q){sqls.push(q);assert.match(q,/^SELECT /);return {all:async()=>{if(q.includes('FROM runtime_pointer')){reads++;const docs=active?[old,filing,appeal,fresh]:[old,filing,appeal];return {results:[{revision:'a'.repeat(40),snapshot_sha256:'b'.repeat(64),canonical_json:JSON.stringify(registry(docs)),slalom_json:JSON.stringify(base),document_count:docs.length}]};}if(q.includes('FROM publications'))return{results:native};throw Error('unexpected query '+q);}};}},ASSETS:{async fetch(req){const p=new URL(req.url).pathname;if(p==='/data/institutions.json')return Response.json({institutions:[institution]});if(!p.endsWith('.html'))return new Response(null,{status:404});const en=p.includes('news/')||p.endsWith('en.html');const html=historic(en).replace('<main>','<main><section id="latest-records">archive</section><!-- STATE-LOVE-HOME:BEGIN -->').replace('</table><p>outside','</table><!-- STATE-LOVE-HOME:END --><p>outside');const markup=html.replace('</main>',slalomMarkup().replace(/^<main>|<\/main>$/g,'')+'</main>');return new Response(markup,{headers:{'Content-Type':'text/html'}});}}};
 for(const state of [false,true,false]){active=state;for(const p of ['/','/en.html','/kc/','/kc/en.html','/zpravy/04082026-010.html','/news/04082026-010.html','/ai-advocate-evidence-lab/zpravy/04082026-010.html','/web/news/04082026-010.html']){
  const before=reads,r=await worker.fetch(new Request('https://sandbox.test'+p),env);assert.equal(r.status,200,p);assert.equal(reads-before,1,p);const h=await r.text(),t=/<table id="(?:en-chronology-list|chronologie-seznam)"[^>]*>[\s\S]*?<\/table>/.exec(h)?.[0];assert(t,p);assert.equal((t.match(/data-row-number=/g)||[]).length,active?2:1,p);assert.equal(t.includes('doc-fresh'),active,p);assert.doesNotMatch(t,/"<span/);assert.equal((h.match(/data-slalom-id=/g)||[]).length,2,p);assert.match(h,/data-related-document-id="doc-filing"/);assert.match(h,/data-slalom-id="doc-appeal--CZ-COURT"/);assert.doesNotMatch(h,/godot-archive-warning/);
 }}
 assert(sqls.every(q=>q.startsWith('SELECT ')));
});


test('registry reads use exact D1 membership and immutable transport, never download historical PDFs',{skip:!existsSync(new URL('./unified-preview-worker.mjs',import.meta.url))},async()=>{
 const {default:worker}=await import('./unified-preview-worker.mjs');
 const {mirrors}=await import('./legacy-public-mirror.mjs');
 const {default:baseline}=await import('./archive-registry-baseline.json',{with:{type:'json'}});
 const archiveIds=new Set(baseline.documents.map(d=>d.id));
 const mirror=mirrors.find(m=>!archiveIds.has(m.canonical.id));assert(mirror,'verified mirror fixture required');
 const exact={...mirror.canonical,publication_origin:'legacy_verified_publication'};
 let docs=[exact],gets=0;
 const env={PUBLIC_PDF:{get:async()=>{gets++;return null;}},DB:{prepare(q){return{all:async()=>({results:q.includes('runtime_pointer')?[{revision:'a'.repeat(40),snapshot_sha256:'b'.repeat(64),canonical_json:JSON.stringify(registry(docs)),slalom_json:JSON.stringify({rows:[]}),document_count:docs.length}]:[]})};}},ASSETS:{fetch:async()=>Response.json({institutions:[institution]})}};
 const get=p=>worker.fetch(new Request('https://sandbox.test'+p),env);
 for(const path of ['/api/registry','/data/documents-2026.json','/web/data/documents-2026.json']){
   const response=await get(path);assert.equal(response.status,200,path);const result=await response.json();assert.equal(result.documents.length,1);assert.equal(result.documents[0].id,exact.id);assert.equal(gets,0,path);
 }
 assert.equal((await get(mirror.path)).status,503);assert.equal(gets,1);
 docs=[{...exact,public:{...exact.public,sha256:'0'.repeat(64)}}];assert.equal((await get('/api/registry')).status,503);assert.equal(gets,1);
 docs=[{...exact,id:'doc-no-transport-fixture'}];assert.equal((await get('/api/registry')).status,503);assert.equal(gets,1);
});

// R498 correction: contradictory historic positions cannot change live numbering.
test('Godot same-date tie-order and numbering are identical in both languages',()=>{
 const A=doc('aaa'),Z=doc('zzz'),C=registry([Z,A]),U=registry(C.documents.map(d=>({id:d.id,pdf:'/'+d.public.pdf,sha256:d.public.sha256,registry_sha256:d.public.sha256,issue_date:d.issue_date})));
 const make=(en,order)=>'<table id="'+(en?'en-chronology-list':'chronologie-seznam')+'"><tbody>'+order.map((d,i)=>'<tr id="'+(en?'en-':'')+d.id+'" '+(en?'data-document-id':'data-state-love-id')+'="'+d.id+'" data-row-number="'+(2-i)+'"><td>'+String(2-i)+'</td><td>25.11.</td><td>Preserved '+d.id+'</td><td>Ref</td><td><a href="'+d.public.pdf+'">Evidence</a></td><td></td><td></td></tr>').join('')+'</tbody></table>';
 const parse=h=>[...h.matchAll(/data-(?:document|state-love)-id="([^"]+)" data-row-number="(\d+)"/g)].map(m=>[m[1],m[2]]);
 const cs=attachLiveGodot(make(false,[Z,A]),C,U,[institution],'cs'),en=attachLiveGodot(make(true,[A,Z]),C,U,[institution],'en');
 assert.deepEqual(parse(cs),[['doc-aaa','2'],['doc-zzz','1']]);assert.deepEqual(parse(cs),parse(en));
 assert.match(cs,/Preserved doc-aaa/);assert.match(en,/Preserved doc-zzz/);
});
