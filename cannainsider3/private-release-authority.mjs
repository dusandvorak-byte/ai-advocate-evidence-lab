// Private runtime only. No public route, secret, database migration or default trust.
// Deployment approval is NOT document approval. Use existing authenticated OIDC
// identity, private immutable request store, and independently provisioned signer.
import assert from 'node:assert/strict';
import {createHash,randomBytes} from 'node:crypto';
import {authenticateOidc,requireRole} from '../prototype/evidence-admin/phase3/identity.mjs';
import {verifyOidcJwt} from '../prototype/evidence-admin/phase3/oidc-jwks.mjs';
import {inspectOwnerAssertion} from './owner-release-assertion.mjs';
import {createProductionAtomicPublisher} from './private-publication-bridge.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const digest=/^[a-f0-9]{64}$/;
const reqId=/^[a-f0-9]{32}$/;
const canonical=o=>JSON.stringify(Object.fromEntries(Object.keys(o).sort().map(k=>[k,o[k]])));
const iso=n=>new Date(Math.floor(n/1000)*1000).toISOString().replace('.000Z','Z');
const exact=(o,keys)=>{assert.ok(o&&typeof o==='object'&&!Array.isArray(o));assert.deepEqual(Object.keys(o).sort(),[...keys].sort());};
const copyBytes=(b,max)=>{assert.ok(Buffer.isBuffer(b)&&b.length>0&&b.length<=max);return Buffer.from(b);};
// This is the actual reservation-to-writer integration, not a deployment gate.
// The trusted private host MUST provision all dependencies and effective v2 policy.
// In particular verifyEvidence must authenticate real current privacy/structure
// receipts and exact bytes; a local preliminary report or boolean is insufficient.
export function createPrivateReleaseAuthority({DB,PUBLIC_PDF,loadTrust,loadJwks,lookupRoles,loadRequest,verifyEvidence,signOwnerAssertion,expectedVersion,clock=Date.now,fetchImpl=fetch}){
 for(const fn of [loadTrust,loadJwks,lookupRoles,loadRequest,verifyEvidence,signOwnerAssertion])assert.equal(typeof fn,'function');
 assert.equal(typeof DB?.prepare,'function');assert.equal(typeof DB?.batch,'function');
 const bind=(q,...v)=>DB.prepare(q).bind(...v);
 const currentTrust=async()=>{
  const t=await loadTrust();
  assert.equal(t?.environment,'production');assert.equal(t?.effectiveProduction,true);assert.equal(t?.contractVersion,2);
  assert.match(t.policySha256,digest);assert.equal(t.requiredAssurance,'mfa');
  assert.ok(Number.isSafeInteger(t.maxPdfBytes)&&t.maxPdfBytes>0&&t.maxPdfBytes<=20*1024*1024);
  assert.match(t.authorityEpoch,digest);assert.ok(typeof t.publicKeyPem==='string');
  const snapshot=Object.freeze({...t});
  const epoch=await bind("SELECT policy_sha256,signer_sha256,state FROM native_release_authority_epochs WHERE epoch_sha256=?",snapshot.authorityEpoch).first();
  assert.equal(epoch?.state,'active','Effective authority epoch inactive');
  assert.equal(epoch.policy_sha256,snapshot.policySha256);assert.equal(epoch.signer_sha256,sha(snapshot.publicKeyPem));
  return snapshot;
 };
 const authenticate=async(authorization,t)=>{
  const nowSeconds=Math.floor(clock()/1000);
  const identity=await authenticateOidc({authorization,issuer:t.issuer,audience:t.audience,nowSeconds,lookupRoles,
   verifyJwt:async(token,opts)=>{
    const claims=await verifyOidcJwt(token,{...opts,jwks:await loadJwks(),nowSeconds});
    assert.ok(nowSeconds-claims.iat<=300&&claims.exp-claims.iat<=600,'Fresh owner identity required');
    assert.ok(Number.isSafeInteger(claims.auth_time)&&claims.auth_time<=claims.iat&&claims.auth_time<=nowSeconds&&nowSeconds-claims.auth_time<=300,'Fresh authenticated MFA session required');
    return claims;
   }});
  assert.equal(requireRole(identity,'publisher'),t.issuer+'|'+t.subject,'Only configured owner may approve');
 };
 async function loadExact(id,h,t){
  const raw=await loadRequest(id);
  const requestBytes=copyBytes(raw.requestBytes,16384);
  assert.equal(sha(requestBytes),h,'Approval must bind exact stored request');
  const r=JSON.parse(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(requestBytes));
  assert.equal(r.request_id,id);assert.equal(r.operation,'create');assert.equal(r.policy_sha256,t.policySha256);
  const sourceBytes=copyBytes(raw.sourceBytes,t.maxPdfBytes),publicBytes=copyBytes(raw.publicBytes,t.maxPdfBytes),metadataBytes=copyBytes(raw.metadataBytes,128*1024);
  assert.equal(sha(sourceBytes),r.source_sha256);assert.equal(sourceBytes.length,r.source_byte_length);
  assert.equal(sha(publicBytes),r.public_sha256);assert.equal(publicBytes.length,r.public_byte_length);
  assert.equal(sha(metadataBytes),r.metadata_sha256);
  const metadata=JSON.parse(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(metadataBytes));
  assert.equal(metadata.document_id,r.document_id);assert.equal(metadata.revision,r.revision);
  assert.equal(metadata.source_sha256,r.source_sha256);assert.equal(metadata.public_sha256,r.public_sha256);assert.equal(metadata.byte_length,r.public_byte_length);
  const snapshot={requestBytes,sourceBytes,publicBytes,metadataBytes};
  const e=await verifyEvidence({requestId:id,requestSha256:h,authorityEpoch:t.authorityEpoch,policySha256:t.policySha256,requestBytes:Buffer.from(requestBytes),sourceBytes:Buffer.from(sourceBytes),publicBytes:Buffer.from(publicBytes),metadataBytes:Buffer.from(metadataBytes)});
  // A trusted verifier returns scope and receipt identity, never request JSON flags.
  assert.equal(e?.status,'verified-effective-v2');assert.equal(e.authorityEpoch,t.authorityEpoch);assert.equal(e.requestSha256,h);
  assert.equal(e.policySha256,t.policySha256);assert.equal(e.sourceSha256,r.source_sha256);assert.equal(e.publicSha256,r.public_sha256);assert.equal(e.metadataSha256,r.metadata_sha256);
  assert.equal(e.reviewSha256,r.review_sha256);assert.equal(e.privacyEvidenceSha256,r.privacy_evidence_sha256);assert.equal(e.structureEvidenceSha256,r.structure_evidence_sha256);
  assert.equal(e.malwareScanStatus,'not-performed');assert.equal(e.unresolvedFindings,0);
  return {r,...snapshot};
 }
 return Object.freeze({
  async approveAndPublish({authorization,request}){
   exact(request,['requestId','requestSha256']);assert.match(request.requestId,reqId);assert.match(request.requestSha256,digest);
   const id=request.requestId,h=request.requestSha256,t=await currentTrust();
   await authenticate(authorization,t);
   const s=await loadExact(id,h,t);
   const now=clock(),expiry=Math.min(Date.parse(s.r.expires_at),now+t.maxAssertionLifetimeMs);
   assert.ok(Number.isFinite(expiry)&&expiry>now+1000,'Approval window too short');
   const assertionBytes=Buffer.from(canonical({schema_version:2,environment:'production',request_sha256:h,request_id:id,subject:t.subject,issuer:t.issuer,audience:t.audience,key_id:t.keyId,assurance:t.requiredAssurance,decision:'approve',approved_at:iso(now),expires_at:iso(expiry)}));
   const signature=copyBytes(await signOwnerAssertion(Buffer.concat([Buffer.from('CannaInsider/FastPublish/owner-assertion/v2\0'),assertionBytes])),64);
   const inspect=(snapshot,trust)=>inspectOwnerAssertion({requestBytes:snapshot.requestBytes,assertionBytes,signature,trust,nowMs:clock()});
   assert.equal(inspect(s,t).ownerAssertionValid,true);
   const fence=sha(randomBytes(32)),expires=Math.floor(Date.parse(JSON.parse(assertionBytes).expires_at)/1000);
   // Exact one-time insert; no OR REPLACE, no upsert, no fallback after ambiguity.
   const result=await DB.batch([
    bind("INSERT INTO native_release_authorizations (request_id,request_sha256,document_id,public_sha256,metadata_sha256,fence_sha256,expires_at_s,state) VALUES (?,?,?,?,?,?,?,'reserved')",id,h,s.r.document_id,s.r.public_sha256,s.r.metadata_sha256,fence,expires),
    bind("INSERT INTO native_release_authority_fences (request_id,request_sha256,epoch_sha256) VALUES (?,?,?)",id,h,t.authorityEpoch)
   ]);
   assert.equal(result.length,2);assert.ok(result.every(x=>x.success===true&&x.meta.changes===1));
   const checkedSnapshot=async()=>{
    const latest=await currentTrust();
    assert.equal(latest.authorityEpoch,t.authorityEpoch,'Authority epoch changed');
    await authenticate(authorization,latest);
    const snapshot=await loadExact(id,h,latest);
    assert.equal(inspect(snapshot,latest).ownerAssertionValid,true);
    return snapshot;
   };
   const publisher=createProductionAtomicPublisher({DB,PUBLIC_PDF,expectedVersion,clock,fetchImpl,assertCurrentAuthorization:checkedSnapshot,resolveAuthorizedRelease:async requestId=>{
    assert.equal(requestId,id);
    const snapshot=await checkedSnapshot();
    return {request_id:id,environment:'production',contract_version:2,operation:'create',request_sha256:h,document_id:snapshot.r.document_id,public_sha256:snapshot.r.public_sha256,metadata_sha256:snapshot.r.metadata_sha256,fence_sha256:fence,expires_at_s:expires,metadataBytes:snapshot.metadataBytes,publicBytes:snapshot.publicBytes};
   }});
   // Any ambiguous outcome requires reconciliation using the retained ledger.
   return publisher(id);
  },
  async revoke({authorization,request}){
   exact(request,['requestId','requestSha256']);assert.match(request.requestId,reqId);assert.match(request.requestSha256,digest);
   const id=request.requestId,h=request.requestSha256;
   await authenticate(authorization,await currentTrust());
   // Revocation and commit contend on the same ledger transaction point.
   // Unreserved or already consumed requests cannot be called revoked.
   const r=await bind("UPDATE native_release_authorizations SET state='revoked' WHERE request_id=? AND request_sha256=? AND state='reserved'",id,h).run();
   assert.equal(r.success,true);assert.equal(r.meta.changes,1,'No current reservation to revoke; reconcile');
   return {status:'revoked',requestId:id};
  }
 });
}

// Trusted private control-plane operation, never exposed as a caller-supplied
// callback or public route. The authority epoch is the authoritative validity
// boundary: retire it BEFORE invalidating any covered trust or evidence. The
// DB commit guard linearizes retirement against publication in the same D1.
// A provider unable to enforce this ordering must leave production disabled.
export async function retireReleaseAuthorityEpoch({DB,epochSha256}){
 assert.match(epochSha256,digest);
 const result=await DB.prepare("UPDATE native_release_authority_epochs SET state='retired' WHERE epoch_sha256=? AND state='active'").bind(epochSha256).run();
 assert.equal(result.success,true);assert.equal(result.meta.changes,1,'Authority epoch not active; reconcile');
 return Object.freeze({status:'retired',epochSha256});
}
