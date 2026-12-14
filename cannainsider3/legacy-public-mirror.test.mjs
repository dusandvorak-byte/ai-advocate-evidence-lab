import test from 'node:test';
import assert from 'node:assert/strict';
import {mirrors,availableMirrors,mergeLegacyMirrors,legacyCanonical,findMirror,serveLegacyMirror,readVerifiedMirror,checkedMirror,mirrorTimelineDate} from './legacy-public-mirror.mjs';
import {mergeRegistry} from './unified-preview-worker.mjs';
import baseline from './archive-registry-baseline.json' with {type:'json'};
import {projectCanonical} from './canonical-live.mjs';
const m=mirrors[0],d=m.canonical;
const paths=new Set(baseline.archive_pdf_paths);
const reg=mergeRegistry(baseline,[],paths);
const object={size:m.size,customMetadata:{sha256:d.public.sha256,source_commit:'796eb32a7390ac2da2085f922a258a9b9d44488b'}};
test('registry rejects missing objects, metadata-only proof and wrong bytes',async()=>{
 assert.deepEqual(await availableMirrors({}),[]);
 assert.deepEqual(await availableMirrors({PUBLIC_PDF:{head:async()=>object}}),[]);
 assert.deepEqual(await availableMirrors({PUBLIC_PDF:{get:async()=>({...object,size:1})}}),[]);
 assert.deepEqual(await availableMirrors({PUBLIC_PDF:{get:async()=>({...object,arrayBuffer:async()=>new Uint8Array(m.size).buffer})}}),[]);
});
test('exact manifest-bound bytes work without optional metadata; false bytes and contradictory metadata fail',async()=>{
 const bytes=new TextEncoder().encode('%PDF-1.4 synthetic public fixture');
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 const item={...m,size:bytes.length,object_key:'legacy-public-mirror/'+digest+'.pdf',canonical:{...d,public:{...d.public,sha256:digest}}};
 const object={size:bytes.length,arrayBuffer:async()=>bytes.buffer};
 const env=o=>({PUBLIC_PDF:{get:async key=>{assert.equal(key,item.object_key);return o;}}});
 assert.deepEqual(new Uint8Array(await readVerifiedMirror(env(object),item)),bytes);
 assert.equal(await readVerifiedMirror(env({...object,customMetadata:{sha256:'f'.repeat(64)}}),item),null);
 assert.equal(await readVerifiedMirror(env({...object,customMetadata:{source_commit:'foreign'}}),item),null);
 assert.equal(await readVerifiedMirror(env({...object,arrayBuffer:async()=>new Uint8Array(bytes.length).buffer}),item),null);
 assert.equal(await readVerifiedMirror(env(object),{...item,object_key:'wrong'}),null);
 const req=new Request('https://example.test'+m.path);
 const response=await serveLegacyMirror(req,env(object),item);
 assert.equal(response.status,200);assert.deepEqual(new Uint8Array(await response.arrayBuffer()),bytes);
 const head=await serveLegacyMirror(new Request(req,{method:'HEAD'}),env(object),item);
 assert.equal(head.status,200);assert.equal(head.headers.get('content-length'),String(bytes.length));assert.equal(head.body,null);
});
test('verified mirror descriptor preserves exact public metadata in both registries',()=>{
 const merged=mergeLegacyMirrors(reg,[m],paths);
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

test('published descriptors are append-only, unique and retain per-release provenance',()=>{
 assert.ok(mirrors.length>=16);
 assert.equal(new Set(mirrors.map(m=>m.canonical.id)).size,mirrors.length);
 assert.equal(new Set(mirrors.map(m=>m.path)).size,mirrors.length);
 assert.equal(new Set(mirrors.map(m=>m.object_key)).size,mirrors.length);
 assert.ok(mirrors.filter(m=>m.canonical.submission_side==='incoming_from_state_or_public_institution').length>=14);
 const merged=mergeLegacyMirrors(reg,mirrors,paths);
 assert.equal(merged.counts.total,reg.counts.total+mirrors.length);
 for(const item of mirrors){const row=merged.documents.find(n=>n.id===item.canonical.id);assert.equal(legacyCanonical(row).public.sha256,item.canonical.public.sha256);}
});

test('documented covering date admits only valid incoming attachments; original date remains independent',()=>{
 const incoming='incoming_from_state_or_public_institution';
 const d1={...d,id:'doc-synthetic-undated-attachment',document_type:'state_record_attachment',submission_side:incoming,issue_date:null,timeline_date:'2026-12-09',timeline_date_basis:'dated covering letter'};
 const x=checkedMirror({...m,canonical:d1});
 const merged=mergeLegacyMirrors(reg,[x],paths),row=merged.documents.find(n=>n.id===d1.id);
 assert.equal(row.date,'2026-12-09');assert.equal(row.issue_date,null);
 assert.equal(mirrorTimelineDate({...d1,issue_date:'2011-09-20'}),'2026-12-09');
 for(const bad of [{timeline_date_basis:''},{timeline_date:'2026-02-30'},{document_type:'state_record'},{submission_side:'outgoing_from_user_or_alliance'},{issue_date:'2026-02-30'}]){
  assert.throws(()=>checkedMirror({...m,canonical:{...d1,...bad}}));
 }
 assert.throws(()=>mergeLegacyMirrors(mergeRegistry(baseline,[{id:d1.id,url_path:x.path,sha256:d1.public.sha256,timeline_date:'2011-09-20',title_cs:d1.user_title,title_en:d1.title_en}],paths),[x],paths));
});

 test('three exact published structural PDF copies retain release and document dates',()=>{
 const expected=[
  {
    "id": "doc-cz-msp-2025-07-09-674-2024-35",
    "sha": "15fc658ada04b91d64d154064ebc912532b223e6892d91134fdb7989bd9dbaba",
    "size": 183630,
    "issue": "2025-07-09",
    "date": "2026-12-04"
  },
  {
    "id": "doc-cz-msp-2026-04-28-162-2026-4",
    "sha": "33c14b9a0623fd44db18b6e2276d15b562ab42d23ff6910133645a0f9206b5f3",
    "size": 194193,
    "issue": "2026-04-28",
    "date": "2026-12-04"
  },
  {
    "id": "doc-cz-msp-2026-12-09-898-16-mmr-31415-2011-31",
    "sha": "eb7a1b21398abc3b860423a4e30c04b3acdf7feb2d0513b4d1cb944139f4d3b3",
    "size": 395388,
    "issue": null,
    "date": "2026-12-09"
  }
];
 for(const x of expected){const m=mirrors.find(m=>m.canonical.id===x.id);assert.ok(m);assert.equal(m.canonical.public.sha256,x.sha);assert.equal(m.size,x.size);assert.equal(m.source_gh_pages_commit,'7b91b53719e07c1b46ae2bbd2d99e31514019e60');assert.equal(m.publication_workflow_run,49277356506);assert.equal(m.canonical.issue_date,x.issue);assert.equal(mirrorTimelineDate(m.canonical),x.date);}
});

test('two further MSP exact verified copies preserve the December covering date and original issue dates',()=>{
 const expected=[
  {id:'doc-cz-msp-2016-03-09-418-2015-12',sha:'84866826846e4f3181d227e227ae4487926c6652d2ebcddbcfad3107cdc1a712',size:144228,issue:'2016-03-09'},
  {id:'doc-cz-msp-2018-05-25-30-2016-17',sha:'8037bd065c2af86b3f2c1eb25b0cbaa2b4a65e60fcd53aad23dca6c9d053463e',size:142297,issue:'2018-05-25'}
 ];
 for(const x of expected){
  const m=mirrors.find(m=>m.canonical.id===x.id);
  assert.ok(m);assert.equal(m.canonical.public.sha256,x.sha);
  assert.equal(m.size,x.size);assert.equal(m.canonical.issue_date,x.issue);
  assert.equal(mirrorTimelineDate(m.canonical),'2026-12-09');
  assert.equal(m.source_gh_pages_commit,'b0063618a8d6501308ea4c5f33f48663d5988b98');
  assert.equal(m.source_main_commit,'fb885e281c61c2d6942232f62e06691c356ac8de');
  assert.equal(m.publication_workflow_run,49290121179);
 }
});
