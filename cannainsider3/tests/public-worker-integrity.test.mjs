import { test } from 'node:test';
import assert from 'node:assert/strict';
import { webcrypto } from 'node:crypto';
import worker from '../src/public-worker.mjs';
globalThis.crypto ??= webcrypto;
const bytes = new TextEncoder().encode('%PDF-1.4\nsynthetic test only');
const sha = Buffer.from(await crypto.subtle.digest('SHA-256', bytes)).toString('hex');
const path = '/documents/test.pdf';
const row = {sha256:sha,object_key:'approved/'+sha+'.pdf',byte_length:bytes.length};
function env(record=row, data=bytes) {
  return {
    PUBLIC_DB:{prepare(sql){return {bind(value){assert.equal(value,path);return {first:async()=>record}}}}},
    PUBLIC_PDFS:{async get(key){assert.equal(key,row.object_key);return {size:data.length,arrayBuffer:async()=>data.buffer}}}
  };
}
const request = (method='GET') => new Request('https://preview.invalid'+path,{method});
test('approved PDF bytes and ETag match manifest',async()=>{
  const response=await worker.fetch(request(),env());
  assert.equal(response.status,200);
  assert.equal(response.headers.get('etag'),'"'+sha+'"');
  assert.deepEqual(new Uint8Array(await response.arrayBuffer()),bytes);
});
test('same-length corruption fails closed',async()=>{
  const corrupt=bytes.slice();corrupt[0]^=1;
  assert.equal((await worker.fetch(request(),env(row,corrupt))).status,503);
});
test('unregistered path and non-approved object key fail closed',async()=>{
  assert.equal((await worker.fetch(request(),env(null))).status,404);
  assert.equal((await worker.fetch(request(),env({...row,object_key:'private/test.pdf'}))).status,404);
});
test('public worker rejects writes',async()=>{
  assert.equal((await worker.fetch(request('POST'),{})).status,405);
});
test('HEAD has no body but preserves integrity headers',async()=>{
  const response=await worker.fetch(request('HEAD'),env());
  assert.equal(response.status,200);
  assert.equal(response.headers.get('etag'),'"'+sha+'"');
  assert.equal((await response.arrayBuffer()).byteLength,0);
});
