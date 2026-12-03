import test from 'node:test';
import assert from 'node:assert/strict';
import worker from './public-worker.mjs';
const sha='a'.repeat(64);
const row={object_key:'approved/a.pdf',sha256:sha,byte_length:4};
function env({record=row,object={size:4,customMetadata:{sha256:sha},body:'%PDF'}}={}) {
 let reads=0;
 return {get reads(){return reads},DB:{prepare(sql){return {bind(path){assert.equal(path,'/documents/a.pdf');return this},async first(){return record},async all(){return {results:[{title:sql.includes('title_en')?'English':'Česky'}]}}}}},PUBLIC_PDF:{async get(key){reads++;assert.equal(key,'approved/a.pdf');return object}}};
}
const req=(path,method='GET')=>new Request('https://staging.invalid'+path,{method});
test('approved PDF and HEAD preserve metadata',async()=>{const e=env();const r=await worker.fetch(req('/documents/a.pdf'),e);assert.equal(r.status,200);assert.equal(await r.text(),'%PDF');assert.equal(r.headers.get('etag'),'"'+sha+'"');const h=await worker.fetch(req('/documents/a.pdf','HEAD'),e);assert.equal(await h.text(),'');assert.equal(h.headers.get('content-length'),'4')});
test('unregistered path never accesses R2',async()=>{const e=env({record:null});assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,404);assert.equal(e.reads,0)});
test('metadata mismatch fails closed',async()=>{const e=env({object:{size:4,customMetadata:{sha256:'bad'},body:'%PDF'}});assert.equal((await worker.fetch(req('/documents/a.pdf'),e)).status,503)});
test('private paths and public writes blocked',async()=>{const e=env();assert.equal((await worker.fetch(req('/private/a.pdf'),e)).status,404);assert.equal((await worker.fetch(req('/documents/a.pdf','POST'),e)).status,405);assert.equal(e.reads,0)});
test('CZ and EN chronology',async()=>{for(const [lang,title] of [['cs','Česky'],['en','English']]){const r=await worker.fetch(req('/api/chronology?lang='+lang),env());assert.equal((await r.json())[0].title,title)}});
