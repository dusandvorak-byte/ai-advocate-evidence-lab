import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const [manifestPath, originArg] = process.argv.slice(2);
assert(manifestPath && originArg, 'Usage: node test/cannainsider-3-http-manifest-gate.mjs approved.json https://staging.workers.dev');
const origin = new URL(originArg);
assert.equal(origin.protocol,'https:');
assert(origin.hostname.endsWith('.workers.dev') && origin.hostname.includes('staging'), 'Staging only');
const {documents} = JSON.parse(readFileSync(manifestPath,'utf8'));
assert(Array.isArray(documents) && documents.length);
const seen = new Set();
let verified=0;
for (const d of documents) {
 assert(typeof d.url==='string' && d.url.startsWith('/') && !d.url.startsWith('//'));
 assert.match(d.sha256,/^[a-f0-9]{64}$/);
 const url=new URL(d.url,origin);
 assert.equal(url.origin,origin.origin);
 assert(!seen.has(url.href),'Duplicate URL'); seen.add(url.href);
 const start=performance.now();
 const response=await fetch(url,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(120000)});
 assert.equal(response.status,200,'HTTP '+response.status+' '+d.url);
 assert.match(response.headers.get('content-type')||'',/^application\/pdf(?:;|$)/i);
 const bytes=Buffer.from(await response.arrayBuffer());
 assert.equal(bytes.subarray(0,5).toString(),'%PDF-');
 assert.equal(createHash('sha256').update(bytes).digest('hex'),d.sha256,'SHA mismatch '+d.url);
 console.log(JSON.stringify({id:d.id,url:d.url,http:200,sha256:d.sha256,downloadVerifyMs:Math.round(performance.now()-start)}));
 verified++;
}
console.log(JSON.stringify({verified,scope:'download verification only; not publication latency'}));
