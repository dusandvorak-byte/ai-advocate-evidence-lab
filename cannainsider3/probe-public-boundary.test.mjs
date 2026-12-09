import {test} from 'node:test';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const probe=fileURLToPath(new URL('./probe-public-boundary.mjs',import.meta.url));
for(const status of [404,200,403,500]){
 test('boundary HTTP '+status,()=>{
  const code='globalThis.fetch=async (url,opts)=>{if(url.origin!=="https://cannainsider-3-staging.openroyalacademy.workers.dev" || !url.pathname.startsWith("/documents/nonexistent-probe-") || opts.redirect!=="error") throw Error("unsafe probe"); return new Response(null,{status:'+status+'});}; await import('+JSON.stringify(new URL('./probe-public-boundary.mjs',import.meta.url).href)+');';
  const result=spawnSync(process.execPath,['--input-type=module','-e',code],{encoding:'utf8',timeout:20000});
  assert.equal(result.status===0,status===404,result.stderr);
  if(status===404) assert.equal(JSON.parse(result.stdout).status,404);
 });
}
