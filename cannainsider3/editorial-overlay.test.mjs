import test from 'node:test';
import assert from 'node:assert/strict';
import {withEditorial} from './editorial-overlay.mjs';
const body='<main>Autorský text Česky.</main>';
const entry={size:Buffer.byteLength(body),base64:Buffer.from(body).toString('base64')};
const overlay={'zpravy/test.html':entry,'index.html':{href:'zpravy/test.html'}};
let count=0;
const fallback={async fetch(req){count++;return new Response('<a data-nav-current-article href="old.html">Právě teď</a><main>420 listin</main>',{headers:{'content-type':'text/html'}})}};
const app=withEditorial(fallback,overlay);
test('article aliases byte exact; HEAD and write denied',async()=>{
 for(const route of ['/zpravy/test.html','/web/zpravy/test.html','/ai-advocate-evidence-lab/zpravy/test.html']){
  const r=await app.fetch(new Request('https://cannainsider.eu'+route));assert.equal(await r.text(),body);
  const h=await app.fetch(new Request('https://cannainsider.eu'+route,{method:'HEAD'}));assert.equal(await h.text(),'');assert.equal(h.headers.get('content-length'),String(entry.size));
 }
 assert.equal((await app.fetch(new Request('https://cannainsider.eu/zpravy/test.html',{method:'POST'}))).status,405);
});
test('retained homepage content and untouched archive/API routes',async()=>{
 const r=await app.fetch(new Request('https://cannainsider.eu/'));assert.equal(await r.text(),'<a data-nav-current-article href="/zpravy/test.html">Právě teď</a><main>420 listin</main>');
 const initial=count;
 for(const p of ['/snapshot/zpravy/test.html','/documents/a.pdf','/api/registry','/api/release','/data/documents-2026.json','/unapproved.html']){
  await app.fetch(new Request('https://cannainsider.eu'+p));
 }
 assert.equal(count-initial,6);
});
