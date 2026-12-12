// Read-only acceptance gate for the independent public production candidate.
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const origin='https://cannainsider-3-production.openroyalacademy.workers.dev';
const staging='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const [manifestPath,seedPath,version]=process.argv.slice(2);
assert.match(version,/^[0-9a-f-]{36}$/);
const sha=b=>createHash('sha256').update(b).digest('hex');
const mb=await readFile(manifestPath);
assert.equal(sha(mb),'3af7b373b60b2c00c473afbe0cb51cf3b7c8024beac63f4cbaf60f65eb7a2223');
const manifest=JSON.parse(mb),seed=JSON.parse(await readFile(seedPath,'utf8'));
assert.equal(manifest.files.length,1867);assert.equal(seed.records.length,4);
const get=async(path,method='GET',expected=200)=>{
 const r=await fetch(origin+path,{method,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(30000)});
 assert.equal(r.status,expected,path);assert.equal(r.headers.get('x-cannainsider-version'),version,path+' version');return r;
};
const started=Date.now();
let verified=false;
for(let i=0;i<20;i++){try{assert.equal((await(await get('/api/release')).json()).version,version);verified=true;break;}catch(e){if(i===19)throw e;await new Promise(r=>setTimeout(r,1500));}}
assert.ok(verified);
for(const p of ['/api/registry','/api/chronology?lang=cs','/api/chronology?lang=en','/data/documents-2026.json','/data/justice-slalom.json']){
 const a=await(await get(p)).json(),b=await(await fetch(staging+p,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(20000)})).json();assert.deepEqual(a,b,p+' data parity');
}
const reg=await(await get('/api/registry')).json();assert.equal(reg.counts.total,393);
const j=await(await get('/data/justice-slalom.json')).json();assert.equal(j.filings,165);assert.equal(j.rows.length,282);
for(const r of seed.records){
 const p=await get(r.url_path);assert.match(p.headers.get('content-type'),/^application\/pdf\b/i);const bytes=Buffer.from(await p.arrayBuffer());assert.equal(bytes.length,r.byte_length);assert.equal(sha(bytes),r.sha256);
 const h=await get(r.url_path,'HEAD');assert.equal(Number(h.headers.get('content-length')),r.byte_length);
}
for(const [p,needle] of [['/','Společná chronologie: 393'],['/en.html','Unified chronology: 393'],['/ai-advocate-evidence-lab/web/','Společná chronologie: 393'],['/chronology/?lang=cs','393 položek'],['/chronology/?lang=en','393 records']]){
 const r=await get(p);assert.match(r.headers.get('x-robots-tag')||'',/noindex/i);const html=await r.text();assert.ok(html.includes(needle),p);assert.doesNotMatch(html,/\b(?:href|src|action|poster)="https?:\/\/dusandvorak-byte\.github\.io\/ai-advocate-evidence-lab(?:\/|")/i,p);
}
for(const [p,m,status] of [['/private/x.pdf','GET',404],['/web/private/x.pdf','GET',404],['/intake/x','GET',404],['/api/admin','GET',404],['/documents/unregistered-test.pdf','GET',404],['/index.html','POST',405]])await get(p,m,status);
console.log(JSON.stringify({phase:'native-and-boundaries',version,registry:393,filings:165,rows:282,native_pdf:4,api_parity:5,private_boundary_checks:6,elapsed_ms:Date.now()-started}));
const dynamic=/^(?:web\/)?data\/(?:justice-slalom|documents-2026)\.json$/;
let next=0,passed=0,errors=[];
await Promise.all(Array.from({length:8},async()=>{
 while(next<manifest.files.length){
  const f=manifest.files[next++],path='/'+f.path.split('/').map(encodeURIComponent).join('/'),raw=dynamic.test(f.path)||f.path.endsWith('.html');
  try{const b=Buffer.from(await(await get((raw?'/snapshot':'')+path)).arrayBuffer());assert.equal(b.length,f.size);assert.equal(sha(b),f.sha256);passed++;}
  catch(e){errors.push({path:f.path,error:e.message.slice(0,200)});}
 }
}));
console.log(JSON.stringify({phase:'complete-archive',passed,failed:errors.length,elapsed_ms:Date.now()-started,errors:errors.slice(0,15)}));
if(errors.length)process.exitCode=1;
