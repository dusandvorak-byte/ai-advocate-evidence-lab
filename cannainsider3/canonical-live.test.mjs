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
