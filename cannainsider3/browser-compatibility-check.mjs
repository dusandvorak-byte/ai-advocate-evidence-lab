import assert from 'node:assert/strict';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {mkdtemp} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
const run=promisify(execFile),chrome=process.argv[2];
const origin='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const cases=[['/','Společná chronologie: 393','165 podání'],['/en.html','Unified chronology: 393','165 filings'],['/ai-advocate-evidence-lab/web/','Společná chronologie: 393','165 podání']];
const id='doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428';
for(const [path,registry,slalom] of cases){
 const profile=await mkdtemp(join(tmpdir(),'canna-browser-check-'));
 const start=Date.now();
 const {stdout}=await run(chrome,['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check','--disable-background-networking','--user-data-dir='+profile,'--virtual-time-budget=4000','--dump-dom',origin+path],{timeout:45000,maxBuffer:16000000,windowsHide:true,encoding:'utf8'});
 assert.ok(stdout.includes(registry),path+' live registry');
 assert.ok(stdout.includes(slalom),path+' filing count');
 assert.ok(stdout.includes('data-row-number="282"')&&stdout.includes('data-document-id="'+id+'"'),path+' filing row');
 assert.ok(stdout.includes('/documents/2026-12-03/ucc-zaloba-2026-12-03-verejna-kopie.pdf'),path+' PDF link');
 console.log(JSON.stringify({path,rendered:true,registry:393,filings:165,newRow:282,elapsed_ms:Date.now()-start}));
}
