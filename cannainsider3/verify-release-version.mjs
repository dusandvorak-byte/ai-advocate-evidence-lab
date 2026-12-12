import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
const base='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const expected=process.argv[2];assert.match(expected,/^[a-f0-9-]{36}$/);
const start=Date.now();
const get=async p=>{const u=new URL(p,base);u.searchParams.set('release_check',randomUUID());const r=await fetch(u,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});assert.equal(r.status,200,p);assert.equal(r.headers.get('x-cannainsider-version'),expected,p+' runtime version');return r;};
let ready=false;
for(let i=0;i<30;i++){
 try{const r=await get('/api/release');assert.equal((await r.json()).version,expected);ready=true;break;}catch(e){if(i===29)throw e;await new Promise(r=>setTimeout(r,1500));}
}
assert.ok(ready);
const [canonical,slalom,pdf,home]=await Promise.all(['/data/documents-2026.json','/data/justice-slalom.json','/documents/2026-12-03/ucc-zaloba-2026-12-03-verejna-kopie.pdf','/'].map(get));
assert.equal((await canonical.json()).documents.length,393);
const j=await slalom.json();assert.equal(j.filings,165);assert.equal(j.rows.length,282);
assert.equal(createHash('sha256').update(Buffer.from(await pdf.arrayBuffer())).digest('hex'),'73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548');
assert.match(await home.text(),/Společná chronologie: 393/);
console.log(JSON.stringify({version:expected,registry:393,filings:165,rows:282,pdfExact:true,home:true,elapsed_ms:Date.now()-start}));
