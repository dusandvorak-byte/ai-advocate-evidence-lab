// Narrow transitional staging operator. Exact owner-reviewed item only.
// Real authenticated legacy policy audit, NOT a signed identity-service receipt.
// No production target, no unknown document, no private source, no overwrite of a row.
import assert from 'node:assert/strict';
import {readFile,mkdtemp,writeFile,rm} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {performance} from 'node:perf_hooks';
import {validateReceipt,checkBytes,insertSql} from './publish-approved-staging.mjs';
const repo='dusandvorak-byte/ai-advocate-evidence-lab';
const runId='48983008978', auditCommit='e9cac6a98288cd1efe8956738718749cc596d69a';
const auditFileHash='591b134066cf99114b00070debc5cc7069dec5e1b3c4ec8e5ae37e2e91202473';
const sourceCommit='0b0eaa30c89dedcc62a76fb32b7333b682c0653e';
const d=validateReceipt({id:'doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428',url_path:'/documents/2026-12-03/ucc-zaloba-2026-12-03-verejna-kopie.pdf',sha256:'73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548',byte_length:302364,timeline_date:'2026-12-03',title_cs:'Správní žaloba přípravného výboru Universal Church of Cannabis proti rozhodnutí ministra kultury MK 66428/2026 OLP',title_en:'Judicial review application by the Universal Church of Cannabis preparatory committee challenging Minister of Culture decision MK 66428/2026 OLP',approval_ref:'owner-reviewed-selection-1:PR375:PR377:trusted-audit-'+runId+':'+auditFileHash});
const [file,audit,flag,...rest]=process.argv.slice(2);
assert.equal(flag,'--apply');assert.equal(rest.length,0);
const w=process.env.STAGING_WRANGLER_ENTRY;assert.ok(w);
const sha=b=>createHash('sha256').update(b).digest('hex');
const invoke=(command,args,{timeout=30000,missing=false}={})=>{
 const r=spawnSync(command,args,{encoding:'utf8',timeout,maxBuffer:2*1024*1024,windowsHide:true,env:{...process.env,WRANGLER_SEND_METRICS:'false'}});
 if(r.error)throw r.error;
 if(r.status!==0){if(missing&&/The specified key does not exist\./.test(r.stdout+'\n'+r.stderr))return null;throw Error('Command failed: '+args.slice(0,2).join(' ')+' exit '+r.status);}
 return r.stdout;
};
const api=path=>JSON.parse(invoke('gh',['api','repos/'+repo+'/'+path]));
const run=api('actions/runs/'+runId);
assert.equal(run.status,'completed');assert.equal(run.conclusion,'success');assert.equal(run.head_sha,auditCommit);assert.equal(run.head_branch,'cannainsider-3-staging');assert.equal(run.event,'push');assert.equal(run.path,'.github/workflows/cannainsider3-exact-reviewed-copy-audit.yml');
const artifacts=api('actions/runs/'+runId+'/artifacts').artifacts.filter(x=>x.name==='exact-reviewed-copy-audit'&&!x.expired);
assert.equal(artifacts.length,1);assert.equal(artifacts[0].id,16619927729);assert.equal(artifacts[0].digest,'sha256:1dc51bea9b1c4dc9c82c14fa79b12370ef0abe46d3a73d9cad8f3164b5aa86c1');
const ab=await readFile(audit);assert.equal(sha(ab),auditFileHash);const a=JSON.parse(ab);
assert.equal(a.scope,'single-reviewed-copy-policy-audit');assert.equal(a.source_commit,sourceCommit);assert.equal(a.document_id,d.id);assert.equal('/'+a.path,d.url_path);assert.equal(a.sha256,d.sha256);assert.equal(a.byte_length,d.byte_length);assert.equal(a.pages,10);assert.equal(a.private_hit_count,0);
for(const k of ['clean','policy_authenticated','unchanged'])assert.equal(a[k],true);
for(const k of ['decoded_scan_ok','pdf_revision_markers_bound','pdf_single_revision_only','qpdf_structurally_valid','text_scan_ok'])assert.equal(a.checks[k],true);
const bytes=await readFile(file);checkBytes(bytes,d);
const start=performance.now(),deadline=start+120000;
const remain=()=>{const t=Math.floor(deadline-performance.now());assert.ok(t>0,'Publication deadline exceeded');return t;};
const wr=(args,missing=false)=>invoke(process.execPath,[w,...args],{timeout:remain(),missing});
const db='cannainsider-staging-db',bucket='cannainsider-staging-public';
const sql=s=>"'"+s.replaceAll("'","''")+"'";
function query(q){const r=JSON.parse(wr(['d1','execute',db,'--remote','--command',q,'--json']));assert.equal(r.length,1);assert.equal(r[0].success,true);return r[0];}
const old='https://cannainsider-3-staging.openroyalacademy.workers.dev',unified='https://cannainsider-3-archive-staging.openroyalacademy.workers.dev';
const get=(u,method='GET')=>fetch(u,{method,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(remain())});
for(const base of [old,unified]){const r=await get(base+d.url_path);assert.equal(r.status,404,'Fresh publication requires absent path');await r.body?.cancel();}
const before=await(await get(unified+'/api/registry')).json();assert.equal(before.counts.total,392);assert.ok(!before.documents.some(x=>x.id===d.id||x.pdf===d.url_path));
const key=d.sha256+'.pdf',object=bucket+'/'+key;
assert.equal(query('SELECT COUNT(*) AS n FROM publications WHERE id='+sql(d.id)+' OR url_path='+sql(d.url_path)+' OR object_key='+sql(key)).results[0].n,0);
const tmp=await mkdtemp(join(tmpdir(),'canna3-audited-advent-'));let inserted=false;
try{
 const local=join(tmp,'approved.pdf'),readback=join(tmp,'readback.pdf');await writeFile(local,bytes,{flag:'wx'});
 const previous=wr(['r2','object','get',object,'--remote','--file',readback],true);
 if(previous===null){
  wr(['r2','object','put',object,'--remote','--file',local,'--content-type','application/pdf','--cache-control','no-store']);
  wr(['r2','object','get',object,'--remote','--file',readback]);
 }
 checkBytes(await readFile(readback),d);
 const result=query(insertSql(d,new Date().toISOString()));assert.equal(result.meta.changes,1);inserted=true;
 for(const base of [old,unified]){
  const r=await get(base+d.url_path);assert.equal(r.status,200);assert.match(r.headers.get('content-type'),/^application\/pdf\b/i);checkBytes(Buffer.from(await r.arrayBuffer()),d);
  const h=await get(base+d.url_path,'HEAD');assert.equal(h.status,200);assert.equal(Number(h.headers.get('content-length')),d.byte_length);
  for(const lang of ['cs','en']){
   const q=await get(base+'/api/chronology?lang='+lang);assert.equal(q.status,200);const row=(await q.json()).filter(x=>x.id===d.id);assert.equal(row.length,1);assert.equal(row[0].sha256,d.sha256);assert.equal(row[0].title,d['title_'+lang]);
  }
 }
 const combined=await get(unified+'/api/registry');assert.equal(combined.status,200);const reg=await combined.json();assert.equal(reg.counts.total,393);assert.equal(reg.counts.native_new,1);assert.equal(reg.documents[0].id,d.id);assert.equal(reg.documents[0].sha256,d.sha256);
 for(const [path,title] of [['/',d.title_cs],['/en.html',d.title_en],['/chronology/?lang=cs',d.title_cs],['/chronology/?lang=en',d.title_en]]){
  const res=await get(unified+path);assert.equal(res.status,200);const html=await res.text();assert.ok(html.includes(title)&&html.includes(d.url_path),'Missing live publication '+path);
 }
 console.log(JSON.stringify({status:'published_verified',id:d.id,sha256:d.sha256,bytes:d.byte_length,baseline_http:404,live_http:200,combined_records:393,elapsed_ms:Math.ceil(performance.now()-start),approval_scope:'exact owner-reviewed copy plus trusted authenticated policy audit; transitional staging operator',url:unified+d.url_path}));
}catch(e){console.error('Reconciliation required; insert acknowledged:',inserted);throw e;}
finally{await rm(tmp,{recursive:true,force:true});}
