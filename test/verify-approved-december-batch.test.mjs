import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,writeFile,mkdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {verifyBatch,verifyReceipt} from '../scripts/verify-approved-december-batch.mjs';
import {readFile} from 'node:fs/promises';
const sha=b=>createHash('sha256').update(b).digest('hex');
const decision="https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-7670159766";
const candidate=Buffer.from('%PDF-1.7 candidate'),original=Buffer.from('%PDF-1.7 private source');
const p={id:'a',path:'documents/a.pdf',date:'2026-12-11',sha:sha(candidate),size:candidate.length,source:sha(original),sourceSize:original.length};
const doc={id:p.id,issue_date:p.date,public:{pdf:p.path,sha256:p.sha,source_original_sha256:p.source,source_public_size_bytes:p.size,approval_receipt:decision}};
async function fixture(t){
 const root=await mkdtemp(join(tmpdir(),'dec-batch-'));
 t.after(()=>rm(root,{recursive:true,force:true}));
 const registry=join(root,'registry.json');
 await writeFile(registry,JSON.stringify({documents:[]}));
 await mkdir(join(root,'documents'));
 return {root,registryPaths:[registry],items:[p],registry};
}
test('exact receipt and rejection of changed evidence',async()=>{
 const r=JSON.parse(await readFile('.release/pending/december-five-exact-review.json','utf8'));
 assert.equal(verifyReceipt(r),r.stage_approved_copies);
 assert.throws(()=>verifyReceipt({...r,context_receipt_sha256:'0'.repeat(64)}));
 assert.throws(()=>verifyReceipt({...r,rows:r.rows.slice(1)}));
});
test('held state rejects even renamed approved bytes',async t=>{
 const x=await fixture(t); await verifyBatch({...x,stage:false});
 await writeFile(join(x.root,'renamed.bin'),candidate);
 await assert.rejects(verifyBatch({...x,stage:false}));
});
test('exact release requires registry and bytes and blocks original',async t=>{
 const x=await fixture(t);
 await writeFile(x.registry,JSON.stringify({documents:[doc]}));
 await writeFile(join(x.root,p.path),candidate);
 await verifyBatch({...x,stage:true});
 await writeFile(join(x.root,'renamed.bin'),original);
 await assert.rejects(verifyBatch({...x,stage:true}));
});
test('changed bytes or registry rejected',async t=>{
 const x=await fixture(t);
 await writeFile(x.registry,JSON.stringify({documents:[doc]}));
 await writeFile(join(x.root,p.path),Buffer.alloc(candidate.length,65));
 await assert.rejects(verifyBatch({...x,stage:true}));
});
test('staged mirror required',async t=>{
 const x=await fixture(t);
 await writeFile(x.registry,JSON.stringify({documents:[doc]}));
 await writeFile(join(x.root,p.path),candidate);
 await assert.rejects(verifyBatch({...x,stage:true,mirrored:true}));
 await mkdir(join(x.root,'web','documents'),{recursive:true});
 await writeFile(join(x.root,'web',p.path),candidate);
 await verifyBatch({...x,stage:true,mirrored:true});
});
