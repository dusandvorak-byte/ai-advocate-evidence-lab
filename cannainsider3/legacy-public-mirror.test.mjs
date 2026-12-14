import test from 'node:test';
import assert from 'node:assert/strict';
import {mirrors,availableMirrors,mergeLegacyMirrors,legacyCanonical,findMirror,serveLegacyMirror} from './legacy-public-mirror.mjs';
import {mergeRegistry} from './unified-preview-worker.mjs';
import baseline from './archive-registry-baseline.json' with {type:'json'};
import {projectCanonical} from './canonical-live.mjs';
const m=mirrors[0],d=m.canonical;
const paths=new Set(baseline.archive_pdf_paths);
const reg=mergeRegistry(baseline,[],paths);
const object={size:m.size,customMetadata:{sha256:d.public.sha256,source_commit:'796eb32a7390ac2da2085f922a258a9b9d44488b'}};
test('only available digest and release-bound public objects enter the registry',async()=>{
 assert.deepEqual(await availableMirrors({}),[]);
 assert.deepEqual(await availableMirrors({PUBLIC_PDF:{head:async()=>({...object,size:1})}}),[]);
 assert.deepEqual(await availableMirrors({PUBLIC_PDF:{head:async()=>({...object,customMetadata:{sha256:d.public.sha256}})}}),[]);
 const available=await availableMirrors({PUBLIC_PDF:{head:async key=>{assert.equal(key,m.object_key);return object;}}});
 const merged=mergeLegacyMirrors(reg,available,paths);
 assert.equal(merged.counts.total,reg.counts.total+1);
 assert.equal(merged.counts.legacy_public_mirrors,1);
 const row=merged.documents.find(n=>n.id===d.id);
 assert.equal(row.side,'outgoing_from_user_or_alliance');
 const projected=legacyCanonical(row);
 assert.equal(projected.received_date,null);assert.equal(projected.issue_date,'2026-11-23');
 assert.equal(projected.public.sha256,d.public.sha256);assert.deepEqual(projected.recipients,d.recipients);
 assert.throws(()=>legacyCanonical({...row,sha256:'f'.repeat(64)}));
 const base={documents:baseline.documents.map(n=>({id:n.id,submission_side:n.side,public:{pdf:n.pdf?.slice(1)??null,sha256:n.registry_sha256}}))};
 const c=projectCanonical(base,merged,[],[]);
 assert.equal(c.documents.length,merged.documents.length);
 assert.equal(c.documents.find(n=>n.id===d.id).public.sha256,d.public.sha256);
 assert.equal(c.live_projection.legacy_public_mirrors,1);
});
test('existing native exact row wins and foreign path/id collision fails',()=>{
 const exact={id:d.id,url_path:m.path,sha256:d.public.sha256,timeline_date:d.issue_date,title_cs:d.user_title,title_en:d.title_en};
 const same=mergeRegistry(baseline,[exact],paths);
 assert.equal(mergeLegacyMirrors(same,[m],paths),same);
 const conflicting=mergeRegistry(baseline,[{...exact,sha256:'f'.repeat(64)}],paths);
 assert.throws(()=>mergeLegacyMirrors(conflicting,[m],paths));
 const foreign=mergeRegistry(baseline,[{...exact,id:'doc-foreign'}],paths);
 assert.throws(()=>mergeLegacyMirrors(foreign,[m],paths));
 assert.throws(()=>mergeLegacyMirrors(reg,[m],new Set([...paths,m.path])));
});
test('only exact public path and compatibility alias; no raw snapshot or unrelated access',async()=>{
 assert.equal(findMirror(m.path),m);assert.equal(findMirror('/web'+m.path),m);
 assert.equal(findMirror('/snapshot'+m.path),undefined);
 assert.equal(findMirror('/private'+m.path),undefined);
 const req=new Request('https://example.test'+m.path);
 const response=await serveLegacyMirror(req,{PUBLIC_PDF:{get:async()=>({...object,arrayBuffer:async()=>new Uint8Array(m.size).buffer})}},m);
 assert.equal(response.status,503); // exact size and metadata alone cannot authorize bytes
 assert.equal((await serveLegacyMirror(new Request(req,{method:'HEAD'}),{PUBLIC_PDF:{get:async()=>null}},m)).status,503);
});
