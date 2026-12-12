// Private server-side bridge. Never import into the public Worker or expose as an HTTP handler.
import assert from 'node:assert/strict';
import {verifyApprovedCopy} from './approved-copy-receipt.mjs';
import {checkBytes,validateReceipt} from './publish-approved-staging.mjs';

const UUID=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const fields=['id','url_path','sha256','object_key','byte_length','timeline_date','title_cs','title_en','approval_ref'];
function matchRow(row, expected) {
  assert.ok(row,'Missing publication row');
  for(const key of fields) assert.equal(row[key],expected[key],'Publication identity conflict: '+key);
}
function rowFor(d) {
  return {...d,object_key:d.sha256+'.pdf'};
}
export function createPrivatePublisher({privateStore,publicStore,verifyLive,clock=Date.now}) {
  assert.equal(typeof privateStore?.withApprovedLease,'function');
  assert.equal(typeof publicStore?.findConflicts,'function');
  assert.equal(typeof publicStore?.putIfAbsent,'function');
  assert.equal(typeof publicStore?.read,'function');
  assert.equal(typeof publicStore?.insertIfAbsent,'function');
  assert.equal(typeof verifyLive,'function');
  // The trusted private store MUST hold a durable exclusive lease/fencing lock on
  // the approved version, preventing revocation/replacement during the callback.
  // It loads receipt, current policy hash, trusted keys and scanner evidence itself.
  // Actor comes only from the authenticated server boundary, never request JSON.
  return async function publish({intakeId,expectedVersion,actor}) {
    assert.ok(typeof actor==='string'&&actor.trim(),'Authenticated publisher required');
    assert.match(intakeId,UUID);
    assert.ok(Number.isSafeInteger(expectedVersion)&&expectedVersion>=0);
    return privateStore.withApprovedLease(intakeId,expectedVersion,actor,async release=>{
      assert.equal(release.intake.approved_by,actor,'Publisher identity mismatch');
      assert.equal(release.intake.id,intakeId);
      assert.equal(release.intake.version,expectedVersion);
      const verify=()=>verifyApprovedCopy({
        receipt:release.receipt,publicBytes:release.publicBytes,
        trustedKeys:release.trustedKeys,intake:release.intake,
        expectedPolicySha:release.policySha,now:clock()
      });
      const d=verify(), row=rowFor(d);
      // The public derivative must itself have a clean, independently verified
      // scan/structure attestation bound to its digest, not only the original.
      const scan=release.derivativeScan;
      assert.equal(scan?.verified,true,'Independent derivative scan required');
      assert.equal(scan.verdict,'clean');
      assert.equal(scan.sha256,d.sha256);
      assert.equal(scan.intakeId,intakeId);
      assert.equal(scan.version,expectedVersion);
      assert.match(scan.receiptSha256,/^[a-f0-9]{64}$/);
      assert.equal(scan.structureSafe,true);
      assert.equal(typeof release.assertCurrent,'function');
      const current=await publicStore.findConflicts(row);
      assert.ok(Array.isArray(current)&&current.length<=1,'Multiple conflicting public identities');
      if(current.length) {
        matchRow(current[0],row);
        checkBytes(await publicStore.read(row.object_key),d);
        await release.assertCurrent();
        verify();
        await verifyLive(row);
        return Object.freeze({id:d.id,sha256:d.sha256,status:'already_verified'});
      }
      // Only after every approval check. Content-addressed conditional PUT;
      // an orphan is harmless only when the bucket has no direct public URL.
      const copy=Buffer.from(release.publicBytes);
      checkBytes(copy,d);
      await release.assertCurrent();
      verify();
      await publicStore.putIfAbsent(row.object_key,copy);
      checkBytes(await publicStore.read(row.object_key),d);
      // Recheck before visibility; D1 is the only public discovery mechanism.
      await release.assertCurrent();
      verify();
      await publicStore.insertIfAbsent({...row,published_at:new Date(clock()).toISOString()});
      const committed=await publicStore.findConflicts(row);
      assert.equal(committed.length,1);
      matchRow(committed[0],row);
      // If this fails, reconcile exact row + object on retry; never blindly delete.
      await verifyLive(row);
      return Object.freeze({id:d.id,sha256:d.sha256,status:'published_verified'});
    });
  };
}

// Concrete R2/D1 binding adapter, for a SEPARATE private publisher only.
// No credentials, direct-public bucket URLs, or production binding config here.
export function createCloudflarePublicStore({DB,PUBLIC_PDF}) {
  assert.equal(typeof DB?.prepare,'function');
  assert.equal(typeof PUBLIC_PDF?.put,'function');
  assert.equal(typeof PUBLIC_PDF?.get,'function');
  const columns=fields.join(',');
  return Object.freeze({
    async findConflicts(row) {
      const result=await DB.prepare('SELECT '+columns+' FROM publications WHERE id=? OR url_path=? OR object_key=?')
        .bind(row.id,row.url_path,row.object_key).all();
      assert.equal(result.success,true);return result.results;
    },
    async putIfAbsent(key,bytes) {
      assert.match(key,/^[a-f0-9]{64}\.pdf$/);
      await PUBLIC_PDF.put(key,bytes,{onlyIf:new Headers({'If-None-Match':'*'}),httpMetadata:{contentType:'application/pdf',cacheControl:'no-store'},customMetadata:{sha256:key.slice(0,-4)}});
      // null means conditional failure (exists); caller re-reads exact bytes.
    },
    async read(key) {
      assert.match(key,/^[a-f0-9]{64}\.pdf$/);
      const obj=await PUBLIC_PDF.get(key);assert.ok(obj,'Missing R2 object');
      assert.ok(obj.size>5&&obj.size<=20*1024*1024,'Invalid R2 size');
      if(obj.customMetadata?.sha256!==undefined)assert.equal(obj.customMetadata.sha256,key.slice(0,-4));
      return Buffer.from(await obj.arrayBuffer());
    },
    async insertIfAbsent(row) {
      const keys=[...fields,'published_at'];
      const result=await DB.prepare('INSERT INTO publications ('+keys.join(',')+') VALUES ('+keys.map(()=>'?').join(',')+') ON CONFLICT DO NOTHING')
        .bind(...keys.map(k=>row[k])).run();
      assert.equal(result.success,true);
      assert.ok([0,1].includes(result.meta.changes));
    }
  });
}

// Actual HTTP confirmation, independently bound to the staging origin.
// No redirects, no public data beyond the approved row, no arbitrary URLs.
export function createStagingLiveVerifier({fetchImpl=fetch, timeoutMs=15000}={}) {
  const base='https://cannainsider-3-staging.openroyalacademy.workers.dev';
  assert.ok(Number.isSafeInteger(timeoutMs)&&timeoutMs>0&&timeoutMs<=120000);
  return async row=>{
    validateReceipt(row);
    const signal=AbortSignal.timeout(timeoutMs);
    const get=(path,method='GET')=>fetchImpl(base+path,{method,signal,redirect:'error',cache:'no-store'});
    const r=await get(row.url_path);
    assert.equal(r.status,200);
    assert.match(r.headers.get('content-type')||'',/^application\/pdf\b/i);
    assert.equal(Number(r.headers.get('content-length')),row.byte_length);
    checkBytes(Buffer.from(await r.arrayBuffer()),row);
    const h=await get(row.url_path,'HEAD');
    assert.equal(h.status,200);assert.equal(Number(h.headers.get('content-length')),row.byte_length);
    for(const lang of ['cs','en']){
      const response=await get('/api/chronology?lang='+lang);
      assert.equal(response.status,200);
      const rows=await response.json();assert.ok(Array.isArray(rows));
      const matches=rows.filter(x=>x.id===row.id);
      assert.equal(matches.length,1);
      const m=matches[0];
      assert.equal(m.url_path,row.url_path);assert.equal(m.sha256,row.sha256);
      assert.equal(m.timeline_date,row.timeline_date);assert.equal(m.title,row['title_'+lang]);
    }
  };
}
