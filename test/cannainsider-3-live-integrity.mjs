// Standalone staging acceptance probe. No credentials or private inputs.
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import assert from 'node:assert/strict';
const [base, manifestPath, started] = process.argv.slice(2);
assert(base && manifestPath && started, 'Usage: node test/cannainsider-3-live-integrity.mjs BASE MANIFEST_PATH PUBLICATION_START_EPOCH_MS');
const origin = new URL(base);
assert.equal(origin.protocol,'https:');
assert(!['cannainsider.eu','www.cannainsider.eu'].includes(origin.hostname),'Staging only');
const start = Number(started);
assert(Number.isSafeInteger(start) && start <= Date.now() && start > 0);
const url = p => { const u = new URL(p,origin); assert.equal(u.origin,origin.origin); return u; };
const get = async p => { const r = await fetch(url(p),{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(15000)}); assert.equal(r.status,200); return r; };
const manifest = await (await get(manifestPath)).json();
assert(Array.isArray(manifest.documents) && manifest.documents.length > 0);
const ids = new Set(), paths = new Set();
for(const d of manifest.documents){
 assert(typeof d.id === 'string' && d.id && !ids.has(d.id)); ids.add(d.id);
 assert(typeof d.url === 'string' && !paths.has(d.url)); paths.add(d.url);
 assert.match(d.sha256,/^[a-f0-9]{64}$/);
 const t = performance.now();
 const r = await get(d.url);
 assert.match(r.headers.get('content-type')||'',/^application\/pdf(?:;|$)/i);
 const b = Buffer.from(await r.arrayBuffer());
 assert.equal(b.subarray(0,5).toString(),'%PDF-');
 assert.equal(createHash('sha256').update(b).digest('hex'),d.sha256);
 console.log(JSON.stringify({id:d.id,http:200,sha256:d.sha256,fetchMs:Math.round(performance.now()-t)}));
}
const elapsedMs=Date.now()-start;
console.log(JSON.stringify({verified:ids.size,elapsedMs}));
assert(elapsedMs<=120000,'Publication-to-verification deadline exceeded');
