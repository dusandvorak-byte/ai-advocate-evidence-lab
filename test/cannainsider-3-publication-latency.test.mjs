import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
const script=fileURLToPath(new URL('./cannainsider-3-publication-latency.mjs',import.meta.url));
for(const [baseline,expected] of [[404,true],[410,true],[200,false],[403,false],[500,false]]) {
 test('baseline '+baseline,()=>{
  const dir=mkdtempSync(join(tmpdir(),'ci3-'));
  try {
   const pdf=join(dir,'synthetic.pdf'), hook=join(dir,'mock.mjs');
   const bytes=Buffer.from('%PDF-1.4\nsynthetic test only\n');
   writeFileSync(pdf,bytes);
   writeFileSync(hook,`let calls=0; globalThis.fetch=async()=> ++calls===1 ? new Response(null,{status:${baseline}}) : new Response('%PDF-1.4\\nsynthetic test only\\n',{status:200,headers:{'content-type':'application/pdf'}});`);
   const result=spawnSync(process.execPath,['--import',hook,script,pdf,createHash('sha256').update(bytes).digest('hex'),'https://cannainsider-3-staging.openroyalacademy.workers.dev/synthetic.pdf',process.execPath,'-e',''],{encoding:'utf8',timeout:15000});
   assert.equal(result.error,undefined);
   if(expected){assert.equal(result.status,0,result.stderr);assert.equal(JSON.parse(result.stdout).baselineHttp,baseline);}
   else {assert.notEqual(result.status,0);assert.match(result.stderr,/Fresh publication requires/);}
  } finally {rmSync(dir,{recursive:true,force:true});}
 });
}
