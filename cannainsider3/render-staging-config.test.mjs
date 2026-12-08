import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,copyFileSync,readFileSync,existsSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
const valid={STAGING_D1_NAME:'cannainsider-3-staging',STAGING_D1_ID:'12345678-1234-1234-1234-123456789abc',STAGING_PUBLIC_R2_BUCKET:'cannainsider-3-staging-public'};
function run(overrides,check){
 const dir=mkdtempSync(join(tmpdir(),'ci3-config-'));
 try{
 for(const f of ['render-staging-config.mjs','wrangler.staging.template.jsonc'])copyFileSync(new URL(f,import.meta.url),join(dir,f));
 const result=spawnSync(process.execPath,[join(dir,'render-staging-config.mjs')],{env:{...process.env,...valid,...overrides},encoding:'utf8'});
 check(result,join(dir,'wrangler.staging.generated.json'));
 }finally{rmSync(dir,{recursive:true,force:true});}
}
test('isolated config has no production routes or private bindings',()=>run({},(r,p)=>{
 assert.equal(r.status,0,r.stderr);
 const c=JSON.parse(readFileSync(p,'utf8'));
 assert.equal(c.name,'cannainsider-3-staging');
 assert.deepEqual(c.routes,[]);
 assert.equal(c.d1_databases[0].database_id,valid.STAGING_D1_ID);
 assert.deepEqual(c.r2_buckets,[{binding:'PUBLIC_PDF',bucket_name:valid.STAGING_PUBLIC_R2_BUCKET}]);
}));
for(const [key,value] of [['STAGING_D1_NAME','production'],['STAGING_D1_ID',''],['STAGING_PUBLIC_R2_BUCKET','cannainsider-3-staging-private'],['STAGING_PUBLIC_R2_BUCKET','production']]){
 test('reject '+key+'='+value,()=>run({[key]:value},(r,p)=>{assert.notEqual(r.status,0);assert.equal(existsSync(p),false);}));
}
