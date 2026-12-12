import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const base='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const bytes=await readFile(process.argv[2]);
const sha=b=>createHash('sha256').update(b).digest('hex');
assert.equal(sha(bytes),'3af7b373b60b2c00c473afbe0cb51cf3b7c8024beac63f4cbaf60f65eb7a2223');
const manifest=JSON.parse(bytes);assert.equal(manifest.files.length,1867);
const changed=/^(?:web\/)?(?:kc\/)?(?:index|en)\.html$|^(?:web\/)?data\/(?:justice-slalom|documents-2026)\.json$|^(?:web\/)?(?:news|zpravy)\/04082026-010\.html$/;
let next=0,passed=0,errors=[],dynamic=0;const start=Date.now();
await Promise.all(Array.from({length:8},async()=>{
 while(next<manifest.files.length){
  const f=manifest.files[next++],p='/'+f.path.split('/').map(encodeURIComponent).join('/'),altered=changed.test(f.path)||f.path.endsWith('.html');
  if(altered)dynamic++;
  try{const r=await fetch(base+(altered?'/snapshot':'')+p,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(30000)});assert.equal(r.status,200);const b=Buffer.from(await r.arrayBuffer());assert.equal(b.length,f.size);assert.equal(sha(b),f.sha256);passed++;}
  catch(e){errors.push({path:f.path,error:e.message});}
 }
}));
console.log(JSON.stringify({passed,failed:errors.length,dynamic_snapshot_paths:dynamic,elapsed_ms:Date.now()-start,errors:errors.slice(0,20)}));if(errors.length)process.exitCode=1;
