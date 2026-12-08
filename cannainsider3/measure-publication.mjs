// Runs an existing authorized publisher, then verifies live bytes within one deadline.
// Usage: node measure-publication.mjs /documents/path SHA256 -- publisher args...
import { spawn } from 'node:child_process';
import { createHash } from 'node:crypto';
import { performance } from 'node:perf_hooks';
import assert from 'node:assert/strict';
const [path, digest, separator, command, ...args] = process.argv.slice(2);
const base = 'https://cannainsider-3-staging.openroyalacademy.workers.dev';
assert.ok(path?.startsWith('/documents/'));
const url = new URL(path, base);
assert.equal(url.origin, base);
assert.equal(url.pathname, path);
assert.equal(url.search, '');
assert.equal(url.hash, '');
assert.match(digest ?? '', /^[a-f0-9]{64}$/);
assert.equal(separator, '--');
assert.ok(command);
const start = performance.now();
const signal = AbortSignal.timeout(120000);
const get = () => fetch(url, {signal, redirect:'error', cache:'no-store'});
// Refuse already published URLs: they cannot establish fresh publication latency.
const preflight = await get();
assert.equal(preflight.status, 404, 'target must be unpublished before timing');
await preflight.body?.cancel();
await new Promise((resolve,reject) => {
  const child = spawn(command,args,{shell:false,stdio:'inherit',signal});
  child.once('error',reject);
  child.once('exit',code => code === 0 ? resolve() : reject(new Error('publisher exit '+code)));
});
while (!signal.aborted) {
  const r = await get();
  if (r.status === 200) {
    assert.equal((r.headers.get('content-type') ?? '').split(';')[0].trim().toLowerCase(), 'application/pdf');
    assert.equal(createHash('sha256').update(Buffer.from(await r.arrayBuffer())).digest('hex'),digest);
    const elapsed = performance.now()-start;
    assert.ok(elapsed <= 120000);
    const elapsed_ms = Math.ceil(elapsed);
    console.log(JSON.stringify({url:url.href,sha256:digest,elapsed_ms}));
    process.exit(0);
  }
  assert.ok([404,503].includes(r.status),'unexpected HTTP '+r.status);
  await r.body?.cancel();
  await new Promise(resolve=>setTimeout(resolve,250));
}
throw new Error('publication deadline exceeded');
