import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {spawn} from 'node:child_process';
const [pdf, expected, target, command, ...args] = process.argv.slice(2);
assert(pdf && command && target, 'Usage: node test/cannainsider-3-publication-latency.mjs approved.pdf approvedSHA256 stagingURL publisher [args...]');
assert.match(expected,/^[a-f0-9]{64}$/);
const hash = b => createHash('sha256').update(b).digest('hex');
assert.equal(hash(readFileSync(pdf)),expected,'Approved source mismatch');
const url = new URL(target);
assert.equal(url.origin,'https://cannainsider-3-staging.openroyalacademy.workers.dev');
assert.equal(url.username+url.password,'','Credentials in target URL forbidden');
// A previously published URL cannot establish new-publication latency.
const baseline = await fetch(url,{method:'GET',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(10000)});
const baselineStatus = baseline.status;
await baseline.body?.cancel();
assert([404,410].includes(baselineStatus),'Fresh publication requires an initially absent staging URL; HTTP '+baselineStatus);
const start = performance.now();
const deadline = start + 120000;
const child = spawn(command,args,{stdio:'inherit',shell:false});
let timer;
const timeout = new Promise((_,reject)=>{timer=setTimeout(()=>{child.kill();reject(new Error('Publisher deadline exceeded'));},120000);});
try {
 await Promise.race([timeout,new Promise((resolve,reject)=>{
  child.once('error',reject);
  child.once('exit',code=>code===0?resolve():reject(new Error('Publisher exit '+code)));
 })]);
 while(performance.now()<deadline){
  try {
   const r=await fetch(url,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(Math.max(1,Math.floor(deadline-performance.now())))});
   if(r.status===200){
    assert.equal((r.headers.get('content-type')||'').split(';')[0].trim().toLowerCase(),'application/pdf');
    const bytes=Buffer.from(await r.arrayBuffer());
    assert.equal(bytes.subarray(0,5).toString(),'%PDF-');
    assert.equal(hash(bytes),expected);
    const elapsedMs=Math.ceil(performance.now()-start);
    assert(elapsedMs<=120000,'Publication deadline exceeded');
    console.log(JSON.stringify({url:url.href,sha256:expected,elapsedMs,baselineHttp:baselineStatus,http:200}));
    process.exitCode=0;
    break;
   }
  } catch(e){if(e.name==='AssertionError')throw e;}
  await new Promise(r=>setTimeout(r,Math.min(500,Math.max(0,deadline-performance.now()))));
 }
 assert.equal(process.exitCode,0,'No verified publication within 120 seconds');
} finally {clearTimeout(timer);}
