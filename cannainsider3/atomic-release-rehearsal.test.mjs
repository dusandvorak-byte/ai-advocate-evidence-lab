// Local Miniflare D1/R2 regression only. Fixed synthetic fixtures, no credentials,
// actual private documents, production bindings, or production authorization.
import {Miniflare} from 'miniflare';
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const schema=JSON.parse(await readFile(new URL('./atomic-schema-statements.json',import.meta.url),'utf8'));
const sha=b=>createHash('sha256').update(b).digest('hex');
const bytes=Buffer.from('%PDF-1.4\n% synthetic transaction test only\n%%EOF\n');
const fixture={id:'doc-test-only-atomic',path:'/documents/test-only-atomic.pdf',sha:sha(bytes)};
fixture.key=fixture.sha+'.pdf';
const script="export default {async fetch(req,env){const path=new URL(req.url).pathname; const row=await env.DB.prepare('SELECT p.object_key,p.byte_length FROM publications p JOIN native_document_metadata m ON m.document_id=p.id AND m.public_sha256=p.sha256 WHERE p.url_path=?').bind(path).first(); if(!row)return new Response('Not found',{status:404}); const o=await env.PDF.get(row.object_key); if(!o||o.size!==row.byte_length)return new Response('Unavailable',{status:503}); return new Response(o.body,{headers:{'content-type':'application/pdf'}});}}";
async function setup(t){
 const mf=new Miniflare({host:'127.0.0.1',telemetry:{enabled:false},workers:[{config:{name:'synthetic',compatibilityDate:'2026-12-08',manifest:{mainModule:'worker.mjs',modulesRoot:process.cwd(),modules:{'worker.mjs':{type:'esm',contents:script}}},env:{DB:{type:'d1',id:'local-synthetic-db',dev:{remote:false}},PDF:{type:'r2',name:'local-synthetic-pdf',dev:{remote:false}}}}}]});
 t.after(()=>mf.dispose());
 const db=await mf.getD1Database('DB'),r2=await mf.getR2Bucket('PDF');
 await db.batch(schema.map(sql=>db.prepare(sql)));
 const count=async()=>Promise.all(['publications','native_document_metadata','native_filing_recipients'].map(async table=>(await db.prepare('SELECT COUNT(*) AS n FROM '+table).first()).n));
 const get=()=>mf.dispatchFetch('http://localhost'+fixture.path);
 const pub=()=>db.prepare('INSERT INTO publications(id,url_path,object_key,sha256,byte_length,timeline_date,title_cs,title_en,approval_ref,published_at) VALUES (?,?,?,?,?,?,?,?,?,?)').bind(fixture.id,fixture.path,fixture.key,fixture.sha,bytes.length,'2026-12-12','Syntetický test','Synthetic test','test-only-not-authorization','2026-12-12T12:00:00Z');
 const meta=(digest=fixture.sha)=>db.prepare('INSERT INTO native_document_metadata(document_id,public_sha256,document_type,submission_side,institution_id,reference,archive_number) VALUES (?,?,?,?,?,?,?)').bind(fixture.id,digest,'user_submission','outgoing_from_user_or_alliance','CZ-TEST','test-only',166);
 const rec=(id='CZ-TEST',order=0,role='primary')=>db.prepare('INSERT INTO native_filing_recipients(document_id,recipient_id,recipient_order,recipient_cs,recipient_en,role,reference) VALUES (?,?,?,?,?,?,?)').bind(fixture.id,id,order,'Test','Test',role,'test-only');
 const upload=async()=>{await r2.put(fixture.key,bytes,{httpMetadata:{contentType:'application/pdf'}});const o=await r2.get(fixture.key);assert.equal(sha(Buffer.from(await o.arrayBuffer())),fixture.sha);};
 return {db,r2,count,get,pub,meta,rec,upload};
}
test('content-addressed object stays undiscoverable before D1 batch; all three rows appear together after commit',async t=>{
 const f=await setup(t);await f.upload();
 assert.deepEqual(await f.count(),[0,0,0]);assert.equal((await f.get()).status,404);
 const result=await f.db.batch([f.pub(),f.meta(),f.rec()]);
 assert.equal(result.length,3);assert.ok(result.every(x=>x.success));
 assert.deepEqual(await f.count(),[1,1,1]);
 const response=await f.get();assert.equal(response.status,200);assert.equal(sha(Buffer.from(await response.arrayBuffer())),fixture.sha);
});
test('wrong metadata digest rolls back publication',async t=>{
 const f=await setup(t);await f.upload();
 await assert.rejects(()=>f.db.batch([f.pub(),f.meta('0'.repeat(64)),f.rec()]));
 assert.deepEqual(await f.count(),[0,0,0]);assert.equal((await f.get()).status,404);
});
test('last recipient collision rolls back all preceding writes',async t=>{
 const f=await setup(t);await f.upload();
 await assert.rejects(()=>f.db.batch([f.pub(),f.meta(),f.rec(),f.rec('CZ-SECOND',0)]));
 assert.deepEqual(await f.count(),[0,0,0]);assert.equal((await f.get()).status,404);
});
test('invalid recipient role rolls back all rows; same exact batch can be retried after failure',async t=>{
 const f=await setup(t);await f.upload();
 await assert.rejects(()=>f.db.batch([f.pub(),f.meta(),f.rec('CZ-TEST',0,'invalid')]));
 assert.deepEqual(await f.count(),[0,0,0]);
 await f.db.batch([f.pub(),f.meta(),f.rec()]);
 assert.deepEqual(await f.count(),[1,1,1]);assert.equal((await f.get()).status,200);
});
test('duplicate successful batch does not replace existing identity',async t=>{
 const f=await setup(t);await f.upload();await f.db.batch([f.pub(),f.meta(),f.rec()]);
 await assert.rejects(()=>f.db.batch([f.pub(),f.meta(),f.rec()]));
 assert.deepEqual(await f.count(),[1,1,1]);
 assert.equal(sha(Buffer.from(await (await f.get()).arrayBuffer())),fixture.sha);
});
test('missing object cannot be served even with rows in test database',async t=>{
 const f=await setup(t);await f.db.batch([f.pub(),f.meta(),f.rec()]);
 assert.equal((await f.get()).status,503);
});
