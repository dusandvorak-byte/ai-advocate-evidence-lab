// Private server-side bridge. Never import into the public Worker or expose as an HTTP handler.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {validateReleaseMetadata,createProductionReadback} from './production-readback.mjs';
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

// Production-targeted CREATE transaction, private runtime only. No issuer, public
// HTTP route, deployment config or reservation writer here. A separately
// provisioned authenticated authority must issue the reservation and resolve
// the exact approved request; this module cannot enable or replace that gate.
// Both reviewed migrations must be present. Never bind to the public Worker.
export function createProductionAtomicPublisher({DB,PUBLIC_PDF,resolveAuthorizedRelease,assertCurrentAuthorization,expectedVersion,clock=Date.now,fetchImpl=fetch}){
  assert.equal(typeof DB?.batch,'function');
  assert.equal(typeof resolveAuthorizedRelease,'function');
  assert.ok(assertCurrentAuthorization===undefined||typeof assertCurrentAuthorization==='function');
  assert.match(expectedVersion,UUID);
  const objects=createCloudflarePublicStore({DB,PUBLIC_PDF});
  const readback=createProductionReadback({fetchImpl});
  const digest=b=>createHash('sha256').update(b).digest('hex');
  const hash=/^[a-f0-9]{64}$/;
  const eqKeys=(v,ks)=>{assert.ok(v&&typeof v==='object'&&!Array.isArray(v));assert.deepEqual(Object.keys(v).sort(),[...ks].sort());};
  const metadataKeys=['document_id','revision','source_sha256','public_sha256','url_path','byte_length','timeline_date','title_cs','title_en','issue_date','received_date','institution_id','reference','document_type','submission_side','archive_number','recipients'];
  const day=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&!v.startsWith('0000-')&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
  const bind=(q,...v)=>DB.prepare(q).bind(...v);
  const reserved=async a=>{
    const row=await bind('SELECT request_sha256,document_id,public_sha256,metadata_sha256,fence_sha256,expires_at_s,state FROM native_release_authorizations WHERE request_id=?',a.request_id).first();
    assert.ok(row,'Production reservation missing');
    for(const k of ['request_sha256','document_id','public_sha256','metadata_sha256','fence_sha256','expires_at_s'])assert.equal(row[k],a[k],'Reservation binding mismatch: '+k);
    assert.equal(row.state,'reserved');
    assert.ok(a.expires_at_s>Math.floor(clock()/1000),'Production reservation expired');
  };
  return async requestId=>{
    assert.match(requestId,/^[a-f0-9]{32}$/);
    // resolveAuthorizedRelease is a trusted service boundary, NOT user input.
    // It must authenticate current owner consent, effective policy and evidence,
    // verify the signature, revocation and expiry, and return immutable bytes.
    // Failure/missing implementation stops publication, never falls back to staging.
    const grant=await resolveAuthorizedRelease(requestId);
    assert.ok(grant&&typeof grant==='object','Authenticated release unavailable');
    assert.ok(Buffer.isBuffer(grant.metadataBytes)&&Buffer.isBuffer(grant.publicBytes));
    const a=Object.freeze(Object.fromEntries(['request_id','environment','contract_version','operation','request_sha256','document_id','public_sha256','metadata_sha256','fence_sha256','expires_at_s'].map(k=>[k,grant[k]])));
    const metadataBytes=Buffer.from(grant.metadataBytes),bytes=Buffer.from(grant.publicBytes);
    assert.equal(a.request_id,requestId);
    assert.equal(a.environment,'production');
    assert.equal(a.contract_version,2);
    assert.equal(a.operation,'create');
    for(const k of ['request_sha256','public_sha256','metadata_sha256','fence_sha256'])assert.match(a[k],hash);
    assert.ok(Number.isSafeInteger(a.expires_at_s));
    assert.ok(metadataBytes.length>0&&metadataBytes.length<=128*1024);
    assert.equal(digest(metadataBytes),a.metadata_sha256);
    // Copy bytes before any await. The resolved metadata hash is the authorized one.
    const raw=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(metadataBytes);
    const m=JSON.parse(raw);
    const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;
    assert.equal(raw,JSON.stringify(canonical(m)),'Canonical approved metadata required');
    eqKeys(m,metadataKeys);
    assert.equal(m.document_id,a.document_id);assert.equal(m.revision,1);
    assert.match(m.source_sha256,hash);assert.equal(m.public_sha256,a.public_sha256);
    assert.ok(day(m.timeline_date));
    const d={id:m.document_id,url_path:m.url_path,sha256:m.public_sha256,byte_length:m.byte_length,timeline_date:m.timeline_date,title_cs:m.title_cs,title_en:m.title_en,approval_ref:'owner-v2:'+a.request_id+':'+a.request_sha256};
    validateReleaseMetadata(d,m);
    for(const r of m.recipients)eqKeys(r,['recipient_id','recipient_order','recipient_cs','recipient_en','role','reference']);
    checkBytes(bytes,d);
    await reserved(a);
    const row=rowFor(d);
    assert.equal((await objects.findConflicts(row)).length,0,'Existing identity: reconcile, never overwrite');
    // No original or evidence goes to R2. Only exact approved derivative.
    await objects.putIfAbsent(row.object_key,bytes);
    checkBytes(await objects.read(row.object_key),d);
    // Recheck live service inputs after R2; the D1 authority epoch fence is
    // additionally required at commit once the authority migration is applied.
    if(assertCurrentAuthorization)await assertCurrentAuthorization();
    await reserved(a);
    const publishedAt=new Date(clock()).toISOString();
    const statements=[
      bind('INSERT INTO publications (id,url_path,sha256,object_key,byte_length,timeline_date,title_cs,title_en,approval_ref,published_at) VALUES (?,?,?,?,?,?,?,?,?,?)',d.id,d.url_path,d.sha256,row.object_key,d.byte_length,d.timeline_date,d.title_cs,d.title_en,d.approval_ref,publishedAt),
      bind('INSERT INTO native_document_metadata (document_id,public_sha256,document_type,submission_side,institution_id,reference,archive_number,issue_date,received_date) VALUES (?,?,?,?,?,?,?,?,?)',d.id,d.sha256,m.document_type,m.submission_side,m.institution_id,m.reference,m.archive_number,m.issue_date,m.received_date),
      ...m.recipients.map(r=>bind('INSERT INTO native_filing_recipients (document_id,recipient_id,recipient_order,recipient_cs,recipient_en,role,reference) VALUES (?,?,?,?,?,?,?)',d.id,r.recipient_id,r.recipient_order,r.recipient_cs,r.recipient_en,r.role,r.reference)),
      // The final statement aborts the entire D1 batch if the reservation is
      // revoked/expired or mismatched at the actual database transaction point.
      bind("INSERT INTO native_release_commits (request_id,request_sha256,document_id,public_sha256,metadata_sha256,fence_sha256,committed_at_s) VALUES (?,?,?,?,?,?,unixepoch('now'))",a.request_id,a.request_sha256,d.id,d.sha256,a.metadata_sha256,a.fence_sha256)
    ];
    const result=await DB.batch(statements);
    assert.equal(result.length,statements.length);assert.ok(result.every(x=>x.success===true),'Atomic D1 commit not confirmed');
    // An ambiguous commit or failed HTTP readback must be reconciled by request
    // identity, not retried blindly. No automatic R2 delete or rollback.
    return readback(d,m,{expectedVersion});
  };
}
