import test from 'node:test';
import assert from 'node:assert/strict';
import {archivePath} from './archive-preview-worker.mjs';
import {validateRepairs,findRepair,readRepair,assertArchiveTarget,availableRepairs,mergeRepairs,applyCanonicalRepairs,applySlalomRepairs,serveRepair} from './archive-repairs.mjs';
const bytes=new TextEncoder().encode('%PDF-1.4 synthetic reviewed copy');
const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
const old='a'.repeat(64),id='doc-synthetic-repair',path='/documents/2026-01-01/test.pdf',size=bytes.length;
const receipt={id,path:path.slice(1),old_sha256:old,new_sha256:digest,source_original_sha256:digest,size,pages:1,fidelity:'byte_identical',owner_approval:'owner receipt',independent_review:'independent receipt'};
const m={id,path,archive_sha256:old,source_gh_pages_commit:'b'.repeat(40),size,object_key:'legacy-public-mirror/'+digest+'.pdf',public:{pdf:path.slice(1),sha256:digest,source_original_sha256:digest,source_public_size_bytes:size,source_public_page_count:1,verification_status:'verified_byte_identical_original',public_copy_note:'Verified original',approval_receipt:receipt.owner_approval,repair_history:[receipt]}};
const manifest={schema_version:1,repairs:[m]};
const before={documents:[{id,pdf:path,sha256:old,registry_sha256:old,integrity:'registry_hash_match',origin:'archive',date:'2026-01-01',title_cs:'Original title',title_en:'English title'},{id:'doc-other',pdf:null}],counts:{total:2}};
const canonical={documents:[{id,issue_date:'2026-01-01',user_title:'Original title',title_en:'English title',public:{pdf:path.slice(1),sha256:old,source_original_sha256:digest},justice_slalom:{public_sha256:old,archive_number:10}},{id:'doc-other'}]};
const env=o=>({PUBLIC_PDF:{get:async k=>{assert.equal(k,m.object_key);return o;}}});
const good={size,arrayBuffer:async()=>bytes.buffer};
test('exact manifest and same-path alias, no snapshot shadowing',()=>{
 const entries=validateRepairs(manifest);
 assert.equal(findRepair(path,entries).id,id);assert.equal(findRepair('/web'+path,entries).id,id);
 assert.equal(findRepair('/snapshot'+path,entries),undefined);
 assert.throws(()=>validateRepairs({...manifest,repairs:[m,m]}));
 for(const patch of [{path:'/documents/../private.pdf'},{object_key:'private/object'},{archive_sha256:digest},{source_gh_pages_commit:'x'}])
  assert.throws(()=>validateRepairs({...manifest,repairs:[{...m,...patch}]}));
});
test('reject stale, foreign or native target and preserve unchanged records',()=>{
 const entries=validateRepairs(manifest);
 assertArchiveTarget(before,m);
 for(const patch of [{sha256:'c'.repeat(64)},{origin:'fastpublish'},{pdf:'/documents/foreign.pdf'}])
  assert.throws(()=>mergeRepairs({...before,documents:[{...before.documents[0],...patch},before.documents[1]]},entries));
 const reg=mergeRepairs(before,entries);
 assert.equal(reg.documents.length,2);assert.equal(reg.documents[0].sha256,digest);assert.equal(reg.documents[0].date,before.documents[0].date);
 assert.deepEqual(reg.documents[1],before.documents[1]);assert.equal(before.documents[0].sha256,old);
 const c=applyCanonicalRepairs(canonical,reg,entries);
 assert.equal(c.documents[0].public.sha256,digest);assert.equal(c.documents[0].public.pdf,path.slice(1));assert.equal(c.documents[0].justice_slalom.public_sha256,digest);assert.equal(c.documents[0].user_title,'Original title');
 assert.deepEqual(c.documents[1],canonical.documents[1]);assert.equal(canonical.documents[0].public.sha256,old);
 assert.throws(()=>applyCanonicalRepairs({...canonical,documents:[{...canonical.documents[0],public:{...canonical.documents[0].public,source_original_sha256:old}},canonical.documents[1]]},reg,entries));
});
test('missing or altered replacement never enters live registry or fallback PDF',async()=>{
 const entries=validateRepairs(manifest);
 assert.deepEqual(await availableRepairs(env(good),before,entries),entries);
 for(const o of [null,{...good,size:1},{...good,arrayBuffer:async()=>new Uint8Array(size).buffer},{...good,customMetadata:{sha256:old}}]){
  await assert.rejects(()=>availableRepairs(env(o),before,entries));
  assert.equal((await serveRepair(new Request('https://x.test'+path),env(o),m)).status,503);
 }
 const req=new Request('https://x.test'+path);
 const r=await serveRepair(req,env(good),m);assert.equal(r.status,200);assert.deepEqual(new Uint8Array(await r.arrayBuffer()),bytes);
 const head=await serveRepair(new Request(req,{method:'HEAD'}),env(good),m);assert.equal(head.status,200);assert.equal(head.headers.get('content-length'),String(size));assert.equal(head.body,null);
});


test('filing recipient records retain numbers and links, replacing only PDF identity',()=>{
 const entries=validateRepairs(manifest);
 const row={document_id:id,pdf:path.slice(1),pdf_sha256:old,number:18,recipient_id:'CZ-TEST',pdf_kind:'reviewed_public_copy'};
 const data={rows:[row,{document_id:'doc-other',number:19}],filings:2};
 const out=applySlalomRepairs(data,entries);
 assert.equal(out.rows[0].pdf_sha256,digest);assert.equal(out.rows[0].number,18);
 assert.equal(out.rows[0].pdf_kind,'verified_byte_identical_original');
 assert.equal(row.pdf_sha256,old);assert.deepEqual(out.rows[1],data.rows[1]);
 assert.throws(()=>applySlalomRepairs({rows:[{...row,pdf_sha256:'c'.repeat(64)}]},entries));
});

test('encoded root and web aliases cannot bypass a repaired PDF to frozen assets',async()=>{
 const entries=validateRepairs(manifest);
 for(const alias of [path.replace('/documents','/%64ocuments'),'/w%65b'+path,
  '/web'+path.replace('/documents','/%64ocuments'),path.replace('test.pdf','t%65st.pdf'),
  '/%61i-advocate-evidence-lab'+path]){
  const validated=archivePath(alias);
  assert.notEqual(validated,null);
  const target=findRepair(validated,entries);
  assert.equal(target?.id,id);
  const response=await serveRepair(new Request('https://x.test'+alias),env(null),target);
  assert.equal(response.status,503);
 }
 assert.equal(findRepair('/snapshot'+path,entries),undefined);
 assert.equal(findRepair(path.replace('/documents/','/documents%2f'),entries),undefined);
});
