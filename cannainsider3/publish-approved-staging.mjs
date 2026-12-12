// Private operator CLI. Only imports pinned, already-public approved copies into staging.
// No public write endpoint, production routes, private R2 binding, or unpublished input.
import assert from 'node:assert/strict';
import {readFile,writeFile,mkdtemp,rm} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
const STAGE='https://cannainsider-3-staging.openroyalacademy.workers.dev';
const LEGACY='https://dusandvorak-byte.github.io/ai-advocate-evidence-lab';
const DB='cannainsider-staging-db', BUCKET='cannainsider-staging-public';
const sha=b=>createHash('sha256').update(b).digest('hex');
const sql=s=>"'"+String(s).replaceAll("'","''")+"'";
export function validateReceipt(d) {
  assert.match(d.id,/^doc-[a-z0-9-]+$/);
  assert.match(d.url_path,/^\/documents\/[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\.pdf$/);
  assert.equal(new URL(d.url_path,STAGE).pathname,d.url_path);
  assert.match(d.sha256,/^[a-f0-9]{64}$/);
  assert.ok(Number.isSafeInteger(d.byte_length)&&d.byte_length>5&&d.byte_length<=20*1024*1024);
  assert.match(d.timeline_date,/^\d{4}-\d{2}-\d{2}$/);
  for(const k of ['title_cs','title_en','approval_ref']) assert.ok(typeof d[k]==='string'&&d[k].trim());
  return d;
}
export function checkBytes(bytes,d) {
  assert.equal(bytes.length,d.byte_length,'size mismatch');
  assert.equal(bytes.subarray(0,5).toString(),'%PDF-','not PDF');
  assert.equal(sha(bytes),d.sha256,'SHA mismatch');
}
export function insertSql(d,publishedAt) {
  validateReceipt(d);
  return 'INSERT INTO publications (id,url_path,sha256,object_key,byte_length,timeline_date,title_cs,title_en,approval_ref,published_at) VALUES ('+
    [d.id,d.url_path,d.sha256,d.sha256+'.pdf'].map(sql).concat(d.byte_length,[d.timeline_date,d.title_cs,d.title_en,d.approval_ref,publishedAt].map(sql)).join(',')+');';
}
export async function publishPinned(d, {wranglerEntry, apply=false}={}) {
  validateReceipt(d);
  assert.equal(apply,true,'explicit --apply required');
  assert.ok(wranglerEntry,'Wrangler JS entrypoint required');
  const start=performance.now(), deadline=start+120000;
  const remaining=()=>{const n=Math.floor(deadline-performance.now());assert.ok(n>0,'deadline exceeded');return n;};
  const get=(url,method='GET')=>fetch(url,{method,redirect:'error',cache:'no-store',signal:AbortSignal.timeout(remaining())});
  const run=(args,missingAllowed=false)=>{
    const p=spawnSync(process.execPath,[wranglerEntry,...args],{encoding:'utf8',timeout:remaining(),maxBuffer:2*1024*1024,windowsHide:true,env:{...process.env,WRANGLER_SEND_METRICS:'false'}});
    if(p.error) throw p.error;
    if(p.status!==0) {
      if(missingAllowed && /The specified key does not exist\./.test(p.stdout+'\n'+p.stderr)) return null;
      throw new Error('Wrangler command failed: '+args.slice(0,2).join(' ')+' (exit '+p.status+')');
    }
    return p.stdout;
  };
  const query=command=>{
    const result=JSON.parse(run(['d1','execute',DB,'--remote','--command',command,'--json']));
    assert.equal(result.length,1);assert.equal(result[0].success,true);
    return result[0];
  };
  const path=d.url_path, key=d.sha256+'.pdf', object=BUCKET+'/'+key;
  const baseline=await get(STAGE+path);
  assert.equal(baseline.status,404,'Fresh publication requires initially absent URL');await baseline.body?.cancel();
  const live=await get(LEGACY+path);
  assert.equal(live.status,200,'Legacy public copy unavailable');
  assert.match(live.headers.get('content-type')||'',/^application\/pdf\b/i);
  const bytes=Buffer.from(await live.arrayBuffer());checkBytes(bytes,d);
  const collision=query('SELECT COUNT(*) AS collisions FROM publications WHERE id='+sql(d.id)+' OR url_path='+sql(path)+' OR object_key='+sql(key));
  assert.equal(collision.results[0].collisions,0,'Existing D1 identity; refusing overwrite');
  const temp=await mkdtemp(join(tmpdir(),'canna3-publish-'));
  let inserted=false;
  try {
    const source=join(temp,'approved.pdf'), downloaded=join(temp,'r2.pdf');
    await writeFile(source,bytes,{flag:'wx'});
    const prior=run(['r2','object','get',object,'--remote','--file',downloaded],true);
    if(prior!==null) checkBytes(await readFile(downloaded),d);
    else {
      run(['r2','object','put',object,'--remote','--file',source,'--content-type','application/pdf','--cache-control','no-store']);
      run(['r2','object','get',object,'--remote','--file',downloaded]);
      checkBytes(await readFile(downloaded),d);
    }
    const publishedAt=new Date().toISOString();
    const result=query(insertSql(d,publishedAt));
    assert.equal(result.meta.changes,1,'Expected one inserted D1 row');
    inserted=true;
    let verified=false;
    while(remaining()>0) {
      const r=await get(STAGE+path);
      if(r.status===200) {
        assert.match(r.headers.get('content-type')||'',/^application\/pdf\b/i);
        checkBytes(Buffer.from(await r.arrayBuffer()),d);
        const h=await get(STAGE+path,'HEAD');
        assert.equal(h.status,200);assert.equal(Number(h.headers.get('content-length')),d.byte_length);
        for(const lang of ['cs','en']){
          const cr=await get(STAGE+'/api/chronology?lang='+lang);assert.equal(cr.status,200);
          const matches=(await cr.json()).filter(x=>x.id===d.id);
          assert.equal(matches.length,1);assert.equal(matches[0].url_path,path);assert.equal(matches[0].sha256,d.sha256);
          assert.equal(matches[0].title,d['title_'+lang]);
        }
        verified=true;break;
      }
      assert.ok([404,503].includes(r.status),'Unexpected HTTP '+r.status);await r.body?.cancel();
      await new Promise(r=>setTimeout(r,250));
    }
    assert.equal(verified,true);
    const elapsed_ms=Math.ceil(performance.now()-start);assert.ok(elapsed_ms<=120000);
    return {id:d.id,url:STAGE+path,sha256:d.sha256,bytes:d.byte_length,baseline_http:404,http:200,elapsed_ms,r2_reused:prior!==null,scope:'staging mirror of already public approved copy'};
  } catch(e) {
    // Never delete/overwrite shared data automatically. An exact insert may have succeeded
    // even if the network response failed. Fail closed and require reconciliation.
    console.error('Publication not verified; reconcile D1/R2 state before retrying. Insert acknowledged:',inserted);
    throw e;
  } finally {await rm(temp,{recursive:true,force:true});}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const [id,flag,...rest]=process.argv.slice(2);
  assert.equal(flag,'--apply');assert.equal(rest.length,0);
  const m=JSON.parse(await readFile(new URL('staging-approved-mirror.json',import.meta.url),'utf8'));
  assert.equal(m.schema_version,1);assert.equal(m.scope,'staging-reuse-of-already-public-approved-copy');
  const docs=m.documents.filter(x=>x.id===id);assert.equal(docs.length,1,'ID not pinned for staging mirror');
  console.log(JSON.stringify(await publishPinned(docs[0],{wranglerEntry:process.env.STAGING_WRANGLER_ENTRY,apply:true})));
}
