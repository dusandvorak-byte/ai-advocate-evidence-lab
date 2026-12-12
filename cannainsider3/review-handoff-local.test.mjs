import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,rm,realpath,symlink,unlink,readFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {CHECK_IDS} from './review-handoff.mjs';
import {inspectLocalReviewDirectory} from './review-handoff-local.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
async function fixture(t,blocked=true){
 const root=await mkdtemp(join(await realpath(tmpdir()),'el-synthetic-review-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 const source=Buffer.from('%PDF-synthetic-source'),copy=Buffer.from('%PDF-synthetic-copy');
 const metadata=Buffer.from(JSON.stringify({document_id:'doc-test-only',public_sha256:sha(copy)}));
 const policy=sha('test-policy');
 const checks=[];
 for(const id of CHECK_IDS){
  const evidence=Buffer.from('synthetic '+id);
  if(blocked&&id==='AA-11'){checks.push({id,status:'BLOCKED',evidence_sha256:null});continue;}
  checks.push({id,status:'PASS',evidence_sha256:sha(evidence)});
  await writeFile(join(root,id+'.evidence'),evidence);
 }
 const report={schema_version:1,review_id:'EL-AA-LOCAL-TEST',document_id:'doc-test-only',source_sha256:sha(source),source_byte_length:source.length,public_sha256:sha(copy),public_byte_length:copy.length,metadata_sha256:sha(metadata),policy_sha256:policy,checks,verdict:blocked?'BLOCKED':'APPROVED'};
 for(const [name,b] of Object.entries({'source.pdf':source,'public-copy.pdf':copy,'metadata.json':metadata,'review.json':JSON.stringify(report)}))await writeFile(join(root,name),b);
 return {root,policy,run:()=>inspectLocalReviewDirectory(root,policy)};
}
test('blocked local handoff checks all available evidence without authorization',async t=>{const f=await fixture(t);const r=await f.run();assert.equal(r.reported_verdict,'BLOCKED');assert.deepEqual(r.blocked_checks,['AA-11']);assert.equal(r.evidence_bytes_matched.length,13);assert.equal(r.publication_authorized,false);assert.equal(r.evidence_authenticity_verified,false);});
test('all-pass local handoff still needs independent authorization',async t=>{const f=await fixture(t,false);const r=await f.run();assert.equal(r.reported_verdict,'APPROVED');assert.equal(r.evidence_bytes_matched.length,14);assert.equal(r.publication_authorized,false);});
test('modified evidence rejected',async t=>{const f=await fixture(t);await writeFile(join(f.root,'AA-01.evidence'),'tampered');await assert.rejects(f.run);});
test('missing evidence rejected',async t=>{const f=await fixture(t);await unlink(join(f.root,'AA-01.evidence'));await assert.rejects(f.run);});
test('changed PDF rejected',async t=>{const f=await fixture(t);await writeFile(join(f.root,'public-copy.pdf'),'%PDF-changed');await assert.rejects(f.run);});
test('oversized evidence rejected',async t=>{const f=await fixture(t);await writeFile(join(f.root,'AA-01.evidence'),Buffer.alloc(2*1024*1024+1));await assert.rejects(f.run);});
test('symlink evidence rejected even when exact bytes match',async t=>{const f=await fixture(t);const target=join(f.root,'other.evidence');await writeFile(target,await readFile(join(f.root,'AA-01.evidence')));await unlink(join(f.root,'AA-01.evidence'));await symlink(target,join(f.root,'AA-01.evidence'));await assert.rejects(f.run);});
test('symlink directory rejected',async t=>{const f=await fixture(t);const parent=await mkdtemp(join(await realpath(tmpdir()),'el-synthetic-link-'));t.after(()=>rm(parent,{recursive:true,force:true}));const alias=join(parent,'alias');await symlink(f.root,alias,'dir');await assert.rejects(()=>inspectLocalReviewDirectory(alias,f.policy));});
