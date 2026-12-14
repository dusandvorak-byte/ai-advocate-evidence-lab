import test from 'node:test';import assert from 'node:assert/strict';import {projectCanonical,godotAdditions,attachGodot,correctArchiveRegistryRow} from './canonical-live.mjs';
const a={id:'doc-old',submission_side:'incoming_from_state_or_public_institution',public:{pdf:'documents/old.pdf',sha256:'b'.repeat(64)}};
const base={documents:[a],normalization:{merged_document_count:1}};
const n={id:'doc-new',origin:'fastpublish',pdf:'/documents/new.pdf',sha256:'a'.repeat(64),date:'2026-12-03',title_cs:'Nové',title_en:'New'};
const unified={baseline_commit:'test',documents:[{id:a.id,origin:'archive'},n]};
const inst=[{id:'CZ-MS-PHA',name:'Městský soud v Praze'}];
const m={document_id:n.id,public_sha256:n.sha256,document_type:'user_submission',submission_side:'outgoing_from_user_or_alliance',institution_id:'CZ-MS-PHA',reference:'Ref'};
test('old records and audit unchanged; explicit outgoing metadata counted',()=>{const p=projectCanonical(base,unified,[m],inst);assert.deepEqual(p.documents[0],a);assert.equal(p.normalization.merged_document_count,1);assert.deepEqual(p.live_projection.counts,{total:2,incoming:1,outgoing:1,unclassified:0});assert.equal(p.documents[1].issue_date,null);assert.equal(godotAdditions(p,inst).length,0);});
test('unknown metadata remains unclassified, not incoming',()=>{const p=projectCanonical(base,unified,[],inst);assert.equal(p.live_projection.counts.unclassified,1);assert.equal(godotAdditions(p,inst).length,0);});
test('mismatched hash or direction fails',()=>{assert.throws(()=>projectCanonical(base,unified,[{...m,public_sha256:'c'.repeat(64)}],inst));assert.throws(()=>projectCanonical(base,unified,[{...m,submission_side:'incoming_from_state_or_public_institution'}],inst));});
test('native incoming requires explicit issue date, never guesses from timeline date',()=>{const p=projectCanonical(base,unified,[{...m,document_type:'state_record',submission_side:'incoming_from_state_or_public_institution'}],inst);assert.equal(godotAdditions(p,inst).length,0);p.documents[1].issue_date='2026-12-03';const add=godotAdditions(p,inst);assert.equal(add.length,1);const h='<p>193 reakcí státní lásky</p><table id="chronologie-seznam"><tbody>'+Array.from({length:193},(_,i)=>'<tr data-row-number="'+(193-i)+'"></tr>').join('')+'</tbody></table>';const result=attachGodot(h,add,'cs');assert.match(result,/194 reakcí státní lásky/);assert.match(result,/data-row-number="194"/);assert.match(result,/Městský soud v Praze/);assert.equal(attachGodot(h,[],'cs'),h);});

const kprId='doc-cz-kpr-2026-08-07-kpr-5772-2026-2',kprPath='/documents/report-04082026-010/15-kpr-5772-2026-2-2026-08-07.pdf',kprSha='1446e41acf36b0117f2b1c46a2e4ac63d0f80b196b94b6442230e5aa17f5b743',kprBase='69a15a580ad403ad425ac23cf13986e3224a87b5';
const kprRow={id:kprId,pdf:kprPath,sha256:kprSha,registry_sha256:null,integrity:'registry_hash_missing',origin:'archive'};
test('KPR correction binds exact frozen identity and leaves other rows untouched',()=>{
 const fixed=correctArchiveRegistryRow(kprRow,kprBase);
 assert.deepEqual(fixed,{...kprRow,registry_sha256:kprSha,integrity:'registry_hash_match'});
 assert.equal(kprRow.registry_sha256,null);
 assert.equal(correctArchiveRegistryRow(fixed,kprBase),fixed);
 assert.equal(correctArchiveRegistryRow(a,kprBase),a);
 for(const bad of [{pdf:'/documents/other.pdf'},{sha256:'f'.repeat(64)},{registry_sha256:'f'.repeat(64)}])assert.throws(()=>correctArchiveRegistryRow({...kprRow,...bad},kprBase));
 assert.throws(()=>correctArchiveRegistryRow(kprRow,'wrong'));
});
test('canonical projection changes exactly the KPR SHA, not immutable source',()=>{
 const old={id:kprId,public:{pdf:kprPath.slice(1),sha256:null},issue_date:'2026-08-07'};
 const b={documents:[old,a]},u={baseline_commit:kprBase,documents:[correctArchiveRegistryRow(kprRow,kprBase),{id:a.id,origin:'archive'}]};
 assert.deepEqual(projectCanonical(b,u,[],inst).documents,[{...old,public:{...old.public,sha256:kprSha}},a]);
 assert.equal(old.public.sha256,null);
 assert.throws(()=>projectCanonical({documents:[{...old,public:{...old.public,sha256:'f'.repeat(64)}},a]},u,[],inst));
 assert.throws(()=>projectCanonical(b,{...u,documents:[kprRow,{id:a.id,origin:'archive'}]},[],inst));
});

test('native explicit issue and receipt dates preserved, chronology date independent',()=>{
 const incoming={...m,document_type:'state_record',submission_side:'incoming_from_state_or_public_institution',issue_date:'2026-11-29',received_date:null};
 const p=projectCanonical(base,unified,[incoming],inst),d=p.documents[1];
 assert.equal(d.issue_date,'2026-11-29');assert.equal(d.received_date,null);assert.equal(d.timeline_date,'2026-12-03');
 assert.equal(godotAdditions(p,inst)[0].issue_date,'2026-11-29');
 const q=projectCanonical(base,unified,[{...incoming,received_date:'2026-12-01'}],inst);
 assert.equal(q.documents[1].received_date,'2026-12-01');
});
test('invalid calendar dates rejected rather than normalized',()=>{
 for(const bad of ['2026-02-29','2026-02-30','2026-13-01','0000-01-01','2026-1-01',42]){
  for(const key of ['issue_date','received_date'])assert.throws(()=>projectCanonical(base,unified,[{...m,[key]:bad}],inst),/Invalid explicit metadata date/);
 }
 assert.equal(projectCanonical(base,unified,[{...m,issue_date:'2024-02-29'}],inst).documents[1].issue_date,'2024-02-29');
});
test('known historical native date cannot be overwritten by contradictory metadata',()=>{
 const row={...n,id:'doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428',sha256:'73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548'};
 const u={...unified,documents:[unified.documents[0],row]},meta={...m,document_id:row.id,public_sha256:row.sha256,issue_date:null};
 assert.equal(projectCanonical(base,u,[meta],inst).documents[1].issue_date,'2026-12-03');
 assert.throws(()=>projectCanonical(base,u,[{...meta,issue_date:'2026-12-04'}],inst),/Historical issue date mismatch/);
});

test('production legacy seven-column schema reads without inventing dates; partial schema and other errors fail closed',async()=>{
 const {readNativeMetadata}=await import('./canonical-live.mjs');
 const names=['document_id','public_sha256','document_type','submission_side','institution_id','reference','archive_number'];
 const row={document_id:'doc-legacy',public_sha256:'a'.repeat(64),document_type:'state_record',submission_side:'incoming_from_state_or_public_institution'};
 const make=(columns,error='D1_ERROR: no such column: issue_date: SQLITE_ERROR')=>({prepare(sql){return {async all(){
  if(sql.startsWith('PRAGMA'))return {results:columns.map(name=>({name}))};
  if(sql.includes('issue_date'))throw Error(error);
  return {results:[row]};
 }}}});
 assert.deepEqual((await readNativeMetadata(make(names))).results,[{...row,issue_date:null,received_date:null}]);
 await assert.rejects(readNativeMetadata(make([...names,'received_date'])),/no such column/);
 await assert.rejects(readNativeMetadata(make(names,'database unavailable')),/database unavailable/);
 const modern={prepare(){return {async all(){return {results:[{...row,issue_date:'2026-12-11',received_date:null}]}}}}};
 assert.equal((await readNativeMetadata(modern)).results[0].issue_date,'2026-12-11');
});

test('published attachments have separate bilingual disclosure and never count as Godot decisions',async()=>{
 const {attachPublishedAttachments,godotAdditions}=await import('./canonical-live.mjs');
 const a={id:'doc-synthetic-legislative-attachment',document_type:'state_record_attachment',submission_side:'incoming_from_state_or_public_institution',publication_origin:'legacy_verified_publication',issue_date:null,timeline_date:'2026-12-09',timeline_date_basis:'covering letter',user_title:'Příloha',title_en:'Attachment',public:{pdf:'documents/test.pdf',sha256:'a'.repeat(64),source_original_format:'doc'}};
 const reg={documents:[a,{...a,id:'doc-unpublished',publication_origin:'private'}]};
 const html='<html><main><p>existing</p></main></html>';
 assert.deepEqual(godotAdditions(reg,[]),[]);
 for(const lang of ['cs','en']){
  const out=attachPublishedAttachments(html,reg,lang);
  assert.ok(out.includes('data-attachment-id="'+a.id+'"'));assert.ok(!out.includes('doc-unpublished'));
  assert.ok(out.includes(lang==='en'?'Issue date unknown':'Datum vydání nedoloženo'));
  assert.ok(out.includes(lang==='en'?'not a facsimile':'nikoli faksimile'));
  assert.equal(attachPublishedAttachments(out,reg,lang),out);
 }
});
