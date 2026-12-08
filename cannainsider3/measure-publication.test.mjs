import { test } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
const script = fileURLToPath(new URL('./measure-publication.mjs', import.meta.url));
const pdf = '%PDF-1.4 synthetic test only';
const digest = createHash('sha256').update(pdf).digest('hex');
function run(mode, path='/documents/synthetic-test.pdf') {
  const mock = `let calls=0; globalThis.fetch=async()=>{calls++; if(calls===1) return new Response(null,{status:${mode==='existing'?200:404}}); return new Response(${JSON.stringify(mode==='wrong-hash'?'wrong':pdf)},{headers:{'content-type':${JSON.stringify(mode==='wrong-mime'?'text/html':'Application/PDF; charset=binary')}}});};`;
  return spawnSync(process.execPath,['--import','data:text/javascript,'+encodeURIComponent(mock),script,path,digest,'--',process.execPath,'-e','process.exit(0)'],{encoding:'utf8',timeout:10000});
}
test('fresh synthetic publication verifies bytes and timing',()=>{
 const r=run('ok'); assert.equal(r.status,0,r.stderr); const out=JSON.parse(r.stdout); assert.equal(out.sha256,digest); assert.ok(out.elapsed_ms<=120000);
});
for(const mode of ['existing','wrong-hash','wrong-mime']) test('reject '+mode,()=>{const r=run(mode); assert.equal(r.status,1,r.stderr);});
test('reject query string',()=>assert.equal(run('ok','/documents/test.pdf?x=1').status,1));
