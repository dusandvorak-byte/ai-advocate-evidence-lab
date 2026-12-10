// Read-only live staging gate. Never publishes or modifies production.
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import { performance } from 'node:perf_hooks';
const base = 'https://cannainsider-3-staging.openroyalacademy.workers.dev';
const started = performance.now();
const signal = AbortSignal.timeout(120000);
async function get(path, method='GET') {
  return fetch(new URL(path,base), {method,signal,redirect:'error',cache:'no-store'});
}
const lists = await Promise.all(['cs','en'].map(async lang=>{
  const r=await get('/api/chronology?lang='+lang);
  assert.equal(r.status,200,'chronology '+lang);
  return r.json();
}));
assert.ok(Array.isArray(lists[0]) && lists[0].length>0,'empty chronology');
const identity = rows => rows.map(({id,url_path,sha256,timeline_date})=>({id,url_path,sha256,timeline_date}));
assert.deepEqual(identity(lists[0]),identity(lists[1]));
assert.equal(new Set(lists[0].map(r=>r.id)).size,lists[0].length,'duplicate IDs');
assert.equal(new Set(lists[0].map(r=>r.url_path)).size,lists[0].length,'duplicate URLs');
let failed=0;
for(const row of lists[0]){
  try {
    assert.equal(typeof row.url_path,'string');
    const target = new URL(row.url_path,base);
    assert.equal(target.origin,base,'external document URL');
    assert.equal(target.pathname,row.url_path,'noncanonical document path');
    assert.ok(!target.search && !target.hash,'query or fragment');
    assert.ok(!/^\/(?:private|intake|api|admin)(?:\/|$)/i.test(target.pathname),'protected path');
    assert.ok(target.pathname.startsWith('/documents/') || /\.pdf$/i.test(target.pathname),'unsupported document path');
    assert.match(row.sha256,/^[a-f0-9]{64}$/);
    const r=await get(row.url_path);
    assert.equal(r.status,200,'PDF HTTP; integrity='+ (r.headers.get('x-cannainsider-integrity') || 'header absent') + '; cf-ray=' + (r.headers.get('cf-ray') || 'absent'));
    assert.match(r.headers.get('content-type')||'',/^application\/pdf\b/i);
    const bytes=Buffer.from(await r.arrayBuffer());
    assert.equal(createHash('sha256').update(bytes).digest('hex'),row.sha256,'PDF SHA-256');
    const h=await get(row.url_path,'HEAD');
    assert.equal(h.status,200,'HEAD HTTP');
    assert.equal(Number(h.headers.get('content-length')),bytes.length,'HEAD length');
    console.log(JSON.stringify({id:row.id,status:'verified',bytes:bytes.length}));
  } catch(e) {failed++;console.error(JSON.stringify({id:row.id,error:e.message}));}
}
assert.equal((await get('/private/__probe__')).status,404);
assert.equal((await get('/documents/__unregistered_probe__')).status,404);
assert.equal((await get('/documents/__unregistered_probe__','POST')).status,405);
console.log(JSON.stringify({documents:lists[0].length,failed,verification_ms:Math.round(performance.now()-started),note:'Read-only verification, not publication latency'}));
assert.equal(failed,0,'live PDF failures');
