import {test} from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,writeFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
const script=fileURLToPath(new URL('./cannainsider-3-publication-latency.mjs',import.meta.url));
for(const [name,body,type,pattern] of [
 ['wrong digest','%PDF-1.4 altered','application/pdf',/strictEqual/],
 ['wrong MIME','%PDF-1.4 approved','text/html',/application\/pdf/],
 ['not PDF','not a PDF','application/pdf',/%PDF-/]
]){
 test(name,()=>{
 const dir=mkdtempSync(join(tmpdir(),'ci3-integrity-'));
 try {
 const pdf=join(dir,'source.pdf'),hook=join(dir,'mock.mjs');
 const source=name==='not PDF'?'not a PDF':'%PDF-1.4 approved';
 writeFileSync(pdf,source);
 writeFileSync(hook,`let calls=0;globalThis.fetch=async()=>++calls===1?new Response(null,{status:404}):new Response(${JSON.stringify(body)},{status:200,headers:{'content-type':${JSON.stringify(type)}}});`);
 const result=spawnSync(process.execPath,['--import',hook,script,pdf,createHash('sha256').update(source).digest('hex'),'https://cannainsider-3-staging.openroyalacademy.workers.dev/synthetic.pdf',process.execPath,'-e',''],{encoding:'utf8',timeout:15000});
 assert.equal(result.error,undefined);
 assert.notEqual(result.status,0);
 assert.match(result.stderr,pattern);
 assert.equal(result.stdout.trim(),'');
 }finally{rmSync(dir,{recursive:true,force:true});}
 });
}
