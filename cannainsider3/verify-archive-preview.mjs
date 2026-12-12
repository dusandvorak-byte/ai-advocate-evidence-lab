import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
const origin='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const pin='69a15a580ad403ad425ac23cf13986e3224a87b5';
const manifestPin='3af7b373b60b2c00c473afbe0cb51cf3b7c8024beac63f4cbaf60f65eb7a2223';
const sha=b=>createHash('sha256').update(b).digest('hex');
const args=process.argv.slice(2);
assert.ok(args.length===1||args.length===2&&args[1]==='--sample','Usage: node verify-archive-preview.mjs manifest.json [--sample]');
const bytes=await readFile(args[0]);assert.equal(sha(bytes),manifestPin,'Manifest identity mismatch');
const m=JSON.parse(bytes);assert.equal(m.legacy_public_commit,pin);assert.equal(m.files.length,1867);
const paths=new Set(m.files.map(x=>x.path));assert.equal(paths.size,m.files.length);
const wanted=args[1]==='--sample'?m.files.filter(x=>['index.html','en.html','kc/index.html','kc/en.html','data/documents-2026.json','web/index.html','web/web/listiny/krpt-203594-3-cj-2026-0700kr.html','documents/2026-11-04/rr-ku-54-2021-priloha-3.pdf','.source-commit'].includes(x.path)):m.files;
assert.ok(wanted.length>0);
const started=Date.now();let next=0,passed=0,failed=[];
const get=(p,method='GET')=>fetch(origin+p,{method,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(30000)});
async function check(p,e){
 const r=await get(p);assert.equal(r.status,200,'HTTP '+r.status);assert.match(r.headers.get('x-robots-tag')||'',/noindex/i);
 const b=Buffer.from(await r.arrayBuffer());assert.equal(b.length,e.size,'byte length');assert.equal(sha(b),e.sha256,'SHA-256 mismatch');
}
async function runner(){
 while(next<wanted.length){const e=wanted[next++];const p='/'+e.path.split('/').map(encodeURIComponent).join('/');
   try{await check(p,e);passed++;}catch(err){failed.push({path:e.path,error:String(err.message).slice(0,200)});}
 }
}
await Promise.all(Array.from({length:8},runner));
for(const [p,key] of [['/','index.html'],['/ai-advocate-evidence-lab/','index.html'],['/ai-advocate-evidence-lab/web/','web/index.html']]){
 try{await check(p,m.files.find(x=>x.path===key));passed++;}catch(err){failed.push({path:p,error:String(err.message).slice(0,200)});}
}
for(const [p,method,status] of [['/private/x.pdf','GET',404],['/web/private/x.pdf','GET',404],['/api/other','GET',404],['/documents/absent-fixture.pdf','GET',404],['/index.html','POST',405]]){
 try{assert.equal((await get(p,method)).status,status);passed++;}catch(err){failed.push({path:p,error:String(err.message).slice(0,200)});}
}
for(const lang of ['cs','en']){
 try{const r=await get('/api/chronology?lang='+lang);assert.equal(r.status,200);const rows=await r.json();assert.ok(Array.isArray(rows)&&rows.length>=3);assert.ok(rows.every(x=>typeof x.title==='string'&&x.title.trim()));const page=await get('/fastpublish/?lang='+lang);assert.equal(page.status,200);assert.match(await page.text(),/CannaInsider 3\.0/);passed++;}catch(err){failed.push({path:'native-'+lang,error:String(err.message).slice(0,200)});}
}
console.log(JSON.stringify({scope:args[1]==='--sample'?'sample':'full-snapshot',snapshot_files:wanted.length,passed,failed:failed.length,elapsed_ms:Date.now()-started,errors:failed.slice(0,30)}));
if(failed.length)process.exitCode=1;
