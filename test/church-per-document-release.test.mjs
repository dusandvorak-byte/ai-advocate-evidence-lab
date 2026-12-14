import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,mkdir,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {expectedIds,validateSelection} from '../scripts/validate-church-selection.mjs';
const hash=b=>createHash('sha256').update(b).digest('hex');
async function fixture(t){
 const root=await mkdtemp(join(tmpdir(),'church-release-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 await mkdir(join(root,'documents'));
 const bytes=Buffer.from('%PDF-1.4 synthetic fixture');
 const public_path='documents/item1.pdf',public_sha256=hash(bytes),source_sha256=hash('source 1');
 await writeFile(join(root,public_path),bytes);
 const m={schema_version:1,selection_approved:true,privacy_review_complete:false,excluded:[9,18,22,23,41,42,43],surface_policy:{publish_pending_privacy_review:false},documents:expectedIds.map(id=>({id,source_sha256:hash('source '+id),status:'pending_privacy_review'}))};
 Object.assign(m.documents[0],{status:'reviewed',public_path,public_sha256,issue_date:'2026-12-03',title_cs:'Synthetic',title_en:'Synthetic',review_receipt:{schema_version:1,source_sha256,public_path,public_sha256,public_size_bytes:bytes.length,text_review_complete:true,visual_review_complete:true,provenance_review_complete:true,privacy_review_complete:true,review_date:'2026-12-12',review_basis:'Synthetic evidence only'}});
 return {root,m,bytes,check:(opts={})=>validateSelection(m,{webRoot:root,...opts})};
}
test('one approved document is independently eligible with 35 pending',async t=>{const f=await fixture(t);assert.deepEqual((await f.check({requireIds:[1]})).map(d=>d.id),[1]);});
test('full-batch gate still rejects incomplete selection',async t=>{const f=await fixture(t);await assert.rejects(f.check({fullBatch:true}));});
test('pending or excluded IDs cannot be requested',async t=>{const f=await fixture(t);await assert.rejects(f.check({requireIds:[2]}));await assert.rejects(f.check({requireIds:[9]}));});
test('review status alone is not evidence',async t=>{const f=await fixture(t);delete f.m.documents[0].review_receipt;await assert.rejects(f.check());});
test('text-only review is insufficient',async t=>{const f=await fixture(t);f.m.documents[0].review_receipt.visual_review_complete=false;await assert.rejects(f.check());});
test('receipt cannot refer to different source or public bytes',async t=>{const f=await fixture(t);f.m.documents[0].review_receipt.source_sha256=hash('wrong');await assert.rejects(f.check());});
test('mutated PDF fails even if still starts with PDF magic',async t=>{const f=await fixture(t);await writeFile(join(f.root,'documents/item1.pdf'),Buffer.from('%PDF-1.4 other'));await assert.rejects(f.check());});
test('pending document cannot acquire a public URL',async t=>{const f=await fixture(t);f.m.documents[1].public_path='documents/item1.pdf';await assert.rejects(f.check());});
test('unapproved selection and false complete batch fail',async t=>{const f=await fixture(t);f.m.selection_approved=false;await assert.rejects(f.check());f.m.selection_approved=true;f.m.privacy_review_complete=true;await assert.rejects(f.check());});
test('path traversal and duplicate requested IDs fail',async t=>{const f=await fixture(t);await assert.rejects(f.check({requireIds:[1,1]}));f.m.documents[0].public_path='documents/../item1.pdf';await assert.rejects(f.check());});
