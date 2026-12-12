import { readFile, realpath, lstat } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { resolve, relative, isAbsolute, sep } from 'node:path';
import { pathToFileURL } from 'node:url';
import assert from 'node:assert/strict';

export const expectedIds = Object.freeze([1,2,3,4,5,6,7,8,10,11,12,13,14,15,16,17,19,20,21,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40]);
const excluded = [9,18,22,23,41,42,43];
const digest = /^[a-f0-9]{64}$/;
export async function validateSelection(m, {webRoot='web', requireIds=[], fullBatch=false}={}) {
  assert.equal(m.schema_version,1);
  assert.equal(m.selection_approved,true,'Owner selection approval required');
  assert.equal(m.surface_policy?.publish_pending_privacy_review,false);
  assert.deepEqual([...m.excluded].sort((a,b)=>a-b),excluded);
  assert.deepEqual(m.documents.map(d=>d.id).sort((a,b)=>a-b),expectedIds);
  assert.equal(new Set(m.documents.map(d=>d.source_sha256)).size,expectedIds.length);
  assert.equal(new Set(requireIds).size,requireIds.length,'Duplicate requested IDs');
  const ready=[], paths=new Set(), hashes=new Set();
  for(const d of m.documents) {
    assert.match(d.source_sha256,digest);
    if(d.status==='pending_privacy_review') {
      assert.equal(d.public_path,undefined,'Pending item has public path');
      assert.equal(d.public_sha256,undefined,'Pending item has public hash');
      assert.equal(d.review_receipt,undefined,'Pending item has review receipt');
      continue;
    }
    assert.equal(d.status,'reviewed');
    const receipt=d.review_receipt;
    assert.ok(receipt,'Reviewed item requires exact-copy review evidence');
    assert.equal(receipt.schema_version,1);
    assert.equal(receipt.source_sha256,d.source_sha256);
    assert.equal(receipt.public_sha256,d.public_sha256);
    assert.equal(receipt.public_path,d.public_path);
    for(const k of ['text_review_complete','visual_review_complete','provenance_review_complete','privacy_review_complete']) assert.equal(receipt[k],true,k);
    assert.match(receipt.review_date,/^\d{4}-\d{2}-\d{2}$/);
    assert.ok(typeof receipt.review_basis==='string' && receipt.review_basis.trim());
    assert.match(d.issue_date,/^\d{4}-\d{2}-\d{2}$/);
    assert.ok(d.title_cs?.trim() && d.title_en?.trim());
    assert.match(d.public_path,/^documents\/[a-zA-Z0-9/_-]+\.pdf$/);
    assert.ok(!d.public_path.includes('..'));
    assert.match(d.public_sha256,digest);
    assert.ok(!paths.has(d.public_path),'Duplicate public path');
    assert.ok(!hashes.has(d.public_sha256),'Duplicate public PDF');
    paths.add(d.public_path);hashes.add(d.public_sha256);
    const root=await realpath(webRoot);
    const file=resolve(root,d.public_path);
    assert.ok((await lstat(file)).isFile(),'Not a regular PDF file');
    const actual=await realpath(file);
    const rel=relative(root,actual);
    assert.ok(rel && !isAbsolute(rel) && rel!=='..' && !rel.startsWith('..'+sep),'PDF outside web root');
    assert.equal(actual,file,'Symlinked PDF path');
    const b=await readFile(actual);
    assert.equal(b.subarray(0,5).toString(),'%PDF-');
    assert.equal(createHash('sha256').update(b).digest('hex'),d.public_sha256,'Public PDF SHA mismatch');
    assert.equal(b.length,receipt.public_size_bytes,'Public PDF byte count mismatch');
    ready.push(d);
  }
  for(const id of requireIds) assert.ok(ready.some(d=>d.id===id),'Requested item is not release-ready: '+id);
  if(m.privacy_review_complete===true || fullBatch) {
    assert.equal(m.privacy_review_complete,true);
    assert.equal(ready.length,expectedIds.length);
  }
  return ready;
}
export async function loadSelection(options={}) {
  const m=JSON.parse(await readFile('project-memory/church-selection-2026-12-03.json','utf8'));
  return validateSelection(m,options);
}
if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const args=process.argv.slice(2);
  assert.ok(args.length<=1,'Only one release scope may be supplied');
  let fullBatch=false, requireIds=[];
  if(args[0]==='--release') fullBatch=true;
  else if(args[0]?.startsWith('--release-items=')) {
    const value=args[0].slice('--release-items='.length);
    assert.match(value,/^[1-9]\d*(,[1-9]\d*)*$/);
    requireIds=value.split(',').map(Number);
  } else assert.equal(args.length,0,'Unknown release scope');
  const ready=await loadSelection({fullBatch,requireIds});
  console.log('Church selection: '+ready.length+'/36 exact-copy reviewed; requested scope verified. Not a production authorization.');
}
