// Node 22; read-only acceptance check against the isolated Worker.
import { createHash } from 'node:crypto';
import { performance } from 'node:perf_hooks';
const [url, expected, started] = process.argv.slice(2);
if (!url || !/^[a-f0-9]{64}$/i.test(expected ?? '') || !/^\d+$/.test(started ?? '')) throw new Error('Usage: node tools/cannainsider-live-pdf-check.mjs URL SHA256 PUBLICATION_START_EPOCH_MS');
const target = new URL(url);
if (target.origin !== 'https://cannainsider-3-staging.openroyalacademy.workers.dev' || target.username || target.password) throw new Error('Only isolated staging origin allowed');
const start = Number(started);
if (!Number.isSafeInteger(start) || start > Date.now() || start <= 0) throw new Error('Invalid publication start');
const t = performance.now();
const response = await fetch(target, {redirect:'error', cache:'no-store', signal:AbortSignal.timeout(120000)});
if (response.status !== 200 || !/^application\/pdf(?:;|$)/i.test(response.headers.get('content-type') ?? '')) throw new Error('Expected HTTP 200 application/pdf');
const bytes = Buffer.from(await response.arrayBuffer());
if (bytes.subarray(0,5).toString() !== '%PDF-') throw new Error('Invalid PDF signature');
const actual = createHash('sha256').update(bytes).digest('hex');
if (actual !== expected.toLowerCase()) throw new Error('SHA-256 mismatch');
const elapsedMs = Date.now()-start;
console.log(JSON.stringify({url:target.origin+target.pathname,sha256:actual,bytes:bytes.length,elapsedMs,httpCheckMs:Math.round(performance.now()-t),within120Seconds:elapsedMs<=120000}));
if (elapsedMs>120000) process.exitCode=1;
