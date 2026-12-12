// One-time public-only production candidate seed. No domain routes or private data.
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
const [dir,wrangler,flag]=process.argv.slice(2);
assert.equal(flag,'--create-public-candidate');assert.ok(dir&&wrangler);
const source='cannainsider-staging-db',target='cannainsider-production-public-db',bucket='cannainsider-production-public';
const origin='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const pin='50099796-28ed-42b7-9641-a6174b21bb2f';
const expected=new Map([
 ['doc-cz-2026-11-29-selected-nsz-sin72-19','4c0d39c38b4afc5ebca6475731302557f73e3b5c93f8f0ff0d16aa9cbe381023'],
 ['doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-2','6a4fa57cd3a12ad6f74643b0815c60b0431682b35f194993d47567b9b0533213'],
 ['doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-3','9e1d37506d0d991a17cb91c7dae43ceccbb4c531c3f0d0f6d947323afd57eea6'],
 ['doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428','73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548']
]);
const sha=b=>createHash('sha256').update(b).digest('hex');
function wr(...args){const r=spawnSync(process.execPath,[wrangler,...args],{encoding:'utf8',timeout:90000,maxBuffer:4e6,windowsHide:true,env:{...process.env,WRANGLER_SEND_METRICS:'false'}});if(r.error)throw r.error;if(r.status!==0)throw Error('Wrangler failed: '+args.slice(0,3).join(' ')+' '+(r.stderr||r.stdout).slice(-600));return r.stdout;}
function q(db,sql){const r=JSON.parse(wr('d1','execute',db,'--remote','--command',sql,'--json'));assert.ok(r.every(x=>x.success));return r[0].results;}
const rows=q(source,'SELECT * FROM publications ORDER BY id');
assert.equal(rows.length,expected.size);
const md=q(source,'SELECT * FROM native_document_metadata ORDER BY document_id'),rec=q(source,'SELECT * FROM native_filing_recipients ORDER BY document_id,recipient_order');
assert.equal(md.length,1);assert.equal(rec.length,1);
assert.equal(md[0].document_id,'doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428');
assert.equal(md[0].public_sha256,expected.get(md[0].document_id));assert.equal(md[0].archive_number,166);assert.equal(rec[0].recipient_id,'CZ-MS-PHA');
const schema=q(source,"SELECT name,type,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND name NOT LIKE '_cf_%' ORDER BY type,name");
const names=['publications','native_document_metadata','native_filing_recipients','publications_object_key_unique','publications_timeline','native_metadata_identity','native_metadata_immutable','native_metadata_no_delete','native_recipient_identity','native_recipient_immutable','native_recipient_no_delete','publications_fastpublish_insert','publications_fastpublish_update'];
assert.deepEqual(schema.map(x=>x.name).sort(),names.sort());
const s=new Map(schema.map(x=>[x.name,x.sql]));
const quote=v=>v===null?'NULL':typeof v==='number'&&Number.isSafeInteger(v)?String(v):"'"+String(v).replaceAll("'","''")+"'";
const insert=(table,row)=>'INSERT INTO '+table+'('+Object.keys(row).join(',')+') VALUES('+Object.values(row).map(quote).join(',')+');';
const statements=['publications','native_document_metadata','native_filing_recipients','publications_object_key_unique','publications_timeline'].map(n=>s.get(n)+';');
// Preserve pre-existing legacy provenance exactly; this is a migration, not a new approval.
const legacy=rows.filter(r=>r.approval_ref==='legacy-unrecorded');assert.equal(legacy.length,1);assert.equal(legacy[0].published_at,'legacy-unknown');
statements.push(insert('publications',legacy[0]));
statements.push(...schema.filter(x=>x.type==='trigger').map(x=>x.sql+';'));
statements.push(...rows.filter(r=>r.approval_ref!=='legacy-unrecorded').map(r=>insert('publications',r)),...md.map(r=>insert('native_document_metadata',r)),...rec.map(r=>insert('native_filing_recipients',r)));
await mkdir(dir);
const sqlfile=join(dir,'seed-public.sql');await writeFile(sqlfile,statements.join('\n')+'\n',{flag:'wx'});
for(const r of rows){
 assert.equal(r.sha256,expected.get(r.id));assert.equal(r.object_key,r.sha256+'.pdf');assert.match(r.url_path,/^\/documents\/[A-Za-z0-9_./-]+\.pdf$/);
 const res=await fetch(origin+r.url_path,{redirect:'error',cache:'no-store',signal:AbortSignal.timeout(20000)});
 assert.equal(res.status,200);assert.equal(res.headers.get('x-cannainsider-version'),pin);const bytes=Buffer.from(await res.arrayBuffer());
 assert.equal(bytes.length,r.byte_length);assert.equal(sha(bytes),r.sha256);assert.equal(bytes.subarray(0,5).toString(),'%PDF-');
 await writeFile(join(dir,r.object_key),bytes,{flag:'wx'});
}
assert.ok(!JSON.parse(wr('d1','list','--json')).some(x=>x.name===target),'Production DB already exists');
assert.ok(!wr('r2','bucket','list').includes(bucket),'Production R2 already exists');
console.log('Verified four exact already-public files; creating separate production resources');
wr('d1','create',target,'--jurisdiction','eu','--update-config','false');
const db=JSON.parse(wr('d1','list','--json')).find(x=>x.name===target);assert.ok(db&&db.jurisdiction==='eu');
console.log('Production D1 '+db.uuid);
wr('r2','bucket','create',bucket,'--jurisdiction','eu','--update-config','false');
console.log('Production R2 created');
for(const r of rows){
 const dest=bucket+'/'+r.object_key,local=join(dir,r.object_key),back=join(dir,'verify-'+r.object_key);
 wr('r2','object','put',dest,'--remote','--file',local,'--content-type','application/pdf','--cache-control','no-store','--jurisdiction','eu');
 wr('r2','object','get',dest,'--remote','--file',back,'--jurisdiction','eu');
 assert.equal(sha(await readFile(back)),r.sha256);
 console.log('Verified R2 '+r.id);
}
wr('d1','execute',target,'--remote','--file',sqlfile,'--yes');
assert.deepEqual(q(target,'SELECT * FROM publications ORDER BY id'),rows);
assert.deepEqual(q(target,'SELECT * FROM native_document_metadata ORDER BY document_id'),md);
assert.deepEqual(q(target,'SELECT * FROM native_filing_recipients ORDER BY document_id,recipient_order'),rec);
const config=JSON.parse(await readFile('cannainsider3/wrangler.versioned-preview.local.json','utf8'));
assert.equal(config.name,'cannainsider-3-archive-staging');assert.deepEqual(config.routes,[]);
config.name='cannainsider-3-production';config.d1_databases=[{binding:'DB',database_name:target,database_id:db.uuid}];config.r2_buckets=[{binding:'PUBLIC_PDF',bucket_name:bucket,jurisdiction:'eu'}];
await writeFile('cannainsider3/wrangler.production-candidate.local.json',JSON.stringify(config,null,2)+'\n',{flag:'wx'});
await writeFile(join(dir,'public-candidate-seed.json'),JSON.stringify({db:db.uuid,bucket,records:rows.map(r=>({id:r.id,sha256:r.sha256,url_path:r.url_path,byte_length:r.byte_length})),schema:sha(Buffer.from(statements.join('\n')+'\n'))},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:'seed_verified',database:db.uuid,bucket,rows:rows.length,metadata:md.length,recipients:rec.length,domain_routes:0}));
