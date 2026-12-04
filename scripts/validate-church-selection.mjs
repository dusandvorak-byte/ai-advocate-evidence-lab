import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
const m = JSON.parse(await readFile('project-memory/church-selection-2026-12-03.json','utf8'));
const expected = [1,2,3,4,5,6,7,8,10,11,12,13,14,15,16,17,19,20,21,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40];
assert.deepEqual(m.documents.map(d=>d.id).sort((a,b)=>a-b),expected);
assert.equal(new Set(m.documents.map(d=>d.source_sha256)).size,36);
let ready=0;
for(const d of m.documents){
 assert.match(d.source_sha256,/^[a-f0-9]{64}$/);
 if(d.status==='pending_privacy_review'){assert.ok(!d.public_path);continue;}
 assert.equal(d.status,'reviewed');
 assert.match(d.public_path,/^documents\/[a-zA-Z0-9/_-]+\.pdf$/);
 assert.ok(!d.public_path.includes('..'));
 const b=await readFile('web/'+d.public_path);
 assert.equal(b.subarray(0,5).toString(),'%PDF-');
 assert.equal(createHash('sha256').update(b).digest('hex'),d.public_sha256);
 ready++;
}
console.log(`Church manifest: ${ready}/36 reviewed public PDFs; selection valid`);
if(process.argv.includes('--release')){assert.equal(m.privacy_review_complete,true);assert.equal(ready,36);}
