import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import worker from './public-worker.mjs';
const pdf = new TextEncoder().encode('%PDF');
const sha = createHash('sha256').update(pdf).digest('hex');
const row = {object_key:'approved/a.pdf',sha256:sha,byte_length:pdf.byteLength};
const stored = (content=pdf, meta={}) => ({
  size:content.byteLength,customMetadata:meta,
  async arrayBuffer(){return content.slice().buffer;}
});
function env({record=row,object=stored(),expectedPath='/documents/a.pdf'}={}) {
 let reads=0;
 return {
  get reads(){return reads;},
  DB:{prepare(sql){return {
   bind(path){assert.equal(path,expectedPath);return this;},
   async first(){return record;},
   async all(){return {results:[{title:sql.includes('title_en')?'English':'Česky'}]};}
  };}},
  PUBLIC_PDF:{async get(key){reads++;assert.equal(key,'approved/a.pdf');return object;}}
 };
}
const req=(path,method='GET')=>new Request('https://staging.invalid'+path,{method});
test('approved PDF and HEAD are SHA-256 verified even without custom metadata',async()=>{
 const e=env(), r=await worker.fetch(req('/documents/a.pdf'),e);
 assert.equal(r.status,200);assert.equal(await r.text(),'%PDF');
 assert.equal(r.headers.get('etag'),'"'+sha+'"');
 const h=await worker.fetch(req('/documents/a.pdf','HEAD'),e);
 assert.equal(h.status,200);assert.equal(await h.text(),'');
 assert.equal(h.headers.get('content-length'),String(pdf.byteLength));
});
test('unregistered path never accesses R2',async()=>{
 const e=env({record:null});assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,404);assert.equal(e.reads,0);
});
test('tampered object is rejected after hashing',async()=>{
 const bad=new TextEncoder().encode('FAKE');
 const e=env({object:stored(bad)});
 assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,503);
});
test('conflicting R2 custom metadata is rejected',async()=>{
 const e=env({object:stored(pdf,{sha256:'bad'})});
 assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,503);
});
test('private paths and public writes blocked',async()=>{
 const e=env();assert.equal((await worker.fetch(req('/private/a.pdf'),e)).status,404);
 assert.equal((await worker.fetch(req('/documents/a.pdf','POST'),e)).status,405);assert.equal(e.reads,0);
});
test('CZ and EN chronology',async()=>{
 for(const [lang,title] of [['cs','Česky'],['en','English']]){
  const r=await worker.fetch(req('/api/chronology?lang='+lang),env());
  assert.equal((await r.json())[0].title,title);
 }
});

test('missing approved R2 object fails closed',async()=>{
 const e=env({object:null});
 const r=await worker.fetch(req('/documents/a.pdf'),e);
 assert.equal(r.status,503);assert.equal(await r.text(),'');
});
test('invalid manifest digest never accesses R2',async()=>{
 const e=env({record:{...row,sha256:'invalid'}});
 assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,503);
 assert.equal(e.reads,0);
});
test('R2 length mismatch fails closed before reading body',async()=>{
 const e=env({object:{size:pdf.byteLength+1,async arrayBuffer(){assert.fail('must not read mismatched object');}}});
 assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,503);
});
test('HEAD also rejects corrupted bytes',async()=>{
 const e=env({object:stored(new TextEncoder().encode('FAKE'))});
 const r=await worker.fetch(req('/documents/a.pdf','HEAD'),e);
 assert.equal(r.status,503);assert.equal(await r.text(),'');
});

test('registered historical PDF path preserves exact URL and bytes',async()=>{
 const path='/archiv/2020/listina%20A.PDF';
 const e=env({expectedPath:path});
 const r=await worker.fetch(req(path),e);
 assert.equal(r.status,200);assert.equal(await r.text(),'%PDF');
 assert.equal(r.headers.get('etag'),'"'+sha+'"');
});
test('unregistered historical PDF cannot read public bucket',async()=>{
 const path='/archiv/unknown.pdf';
 const e=env({expectedPath:path,record:null});
 assert.equal((await worker.fetch(req(path),e)).status,404);
 assert.equal(e.reads,0);
});
test('reserved historical paths remain blocked even with manifest record',async()=>{
 for(const path of ['/private/a.pdf','/intake/a.pdf','/admin/a.pdf','/api/a.pdf','/PRIVATE/a.PDF']){
  const e=env({expectedPath:path});
  assert.equal((await worker.fetch(req(path),e)).status,404);
  assert.equal(e.reads,0);
 }
});
