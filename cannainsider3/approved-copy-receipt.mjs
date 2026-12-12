// Trust boundary between private intake and a publisher. Pure, no cloud writes.
import assert from 'node:assert/strict';
import { createHash, createPublicKey, verify } from 'node:crypto';
import { validateReceipt, checkBytes } from './publish-approved-staging.mjs';
const hash = /^[a-f0-9]{64}$/;
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const keys = Object.freeze(['schema_version','scope','intake_id','intake_version','source_sha256','scan_receipt_sha256','policy_sha256','id','url_path','sha256','byte_length','timeline_date','title_cs','title_en','text_review_complete','visual_review_complete','provenance_review_complete','privacy_review_complete','issued_at','expires_at']);
function exactKeys(obj, fields) {
  assert.ok(obj && typeof obj==='object' && !Array.isArray(obj),'Object required');
  assert.deepEqual(Object.keys(obj).sort(),[...fields].sort(),'Unexpected receipt fields');
}
function iso(value) {
  assert.match(value,/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{3})?Z$/);
  const t=Date.parse(value);assert.ok(Number.isFinite(t),'Invalid time');return t;
}
export function receiptSigningBytes(p) {
  exactKeys(p,keys);
  return Buffer.from('EvidenceLab/FastPublish/approved-copy/v1\n'+JSON.stringify(Object.fromEntries(keys.map(k=>[k,p[k]]))),'utf8');
}
export function verifyApprovedCopy({receipt, publicBytes, trustedKeys, intake, expectedPolicySha, now=Date.now()}) {
  exactKeys(receipt,['payload','signatures']);
  const p=receipt.payload, message=receiptSigningBytes(p);
  assert.equal(p.schema_version,1);
  assert.equal(p.scope,'staging-approved-copy');
  assert.match(p.intake_id,uuid);
  assert.ok(Number.isSafeInteger(p.intake_version)&&p.intake_version>=0);
  for(const k of ['source_sha256','scan_receipt_sha256','policy_sha256','sha256'])assert.match(p[k],hash);
  assert.match(expectedPolicySha,hash);assert.equal(p.policy_sha256,expectedPolicySha,'Wrong privacy policy');
  for(const k of ['text_review_complete','visual_review_complete','provenance_review_complete','privacy_review_complete'])assert.equal(p[k],true,k);
  const issued=iso(p.issued_at), expiry=iso(p.expires_at);
  assert.ok(Number.isFinite(now)&&issued<=now&&now<expiry&&expiry-issued<=86400000,'Receipt expired or invalid lifetime');
  // intake must be loaded from authenticated private persistence, never from request JSON.
  assert.equal(intake.state,'approved');assert.equal(intake.version,p.intake_version);
  assert.equal(intake.id,p.intake_id);assert.equal(intake.sha256,p.source_sha256);
  assert.equal(intake.scan_receipt_sha256,p.scan_receipt_sha256);
  for(const k of ['metadata_complete','public_copy_reviewed','content_approved'])assert.equal(intake[k],true,k);
  const actors=[intake.created_by,intake.metadata_reviewer,intake.privacy_reviewer,intake.approved_by];
  assert.ok(actors.every(a=>typeof a==='string'&&a.trim())&&new Set(actors).size===4,'Independent actors required');
  assert.ok(trustedKeys instanceof Map,'Server-managed trust registry required');
  assert.ok(Array.isArray(receipt.signatures)&&receipt.signatures.length===2,'Two signatures required');
  const seen=new Set(), fingerprints=new Set();
  for(const sig of receipt.signatures) {
    exactKeys(sig,['key_id','signature']);
    assert.match(sig.key_id,/^[a-zA-Z0-9_-]{1,80}$/);
    const key=trustedKeys.get(sig.key_id);
    assert.ok(key&&key.enabled===true,'Unknown or disabled signing key');
    assert.ok(['privacy_reviewer','publisher'].includes(key.role)&&!seen.has(key.role),'Invalid signing role');
    assert.equal(key.actor,key.role==='privacy_reviewer'?intake.privacy_reviewer:intake.approved_by,'Signer not bound to approved record');
    const pub=createPublicKey(key.publicKey);
    assert.equal(pub.asymmetricKeyType,'ed25519');
    const fingerprint=createHash('sha256').update(pub.export({type:'spki',format:'der'})).digest('hex');
    assert.ok(!fingerprints.has(fingerprint),'Independent signing keys required');
    assert.match(sig.signature,/^[A-Za-z0-9_-]{86}$/);
    const bytes=Buffer.from(sig.signature,'base64url');
    assert.equal(bytes.length,64);assert.equal(bytes.toString('base64url'),sig.signature);
    assert.ok(verify(null,message,pub,bytes),'Invalid receipt signature');
    seen.add(key.role);fingerprints.add(fingerprint);
  }
  assert.equal(seen.size,2);
  const approval_ref='signed-intake:'+p.intake_id+':v'+p.intake_version+':'+createHash('sha256').update(message).digest('hex');
  const result={id:p.id,url_path:p.url_path,sha256:p.sha256,byte_length:p.byte_length,timeline_date:p.timeline_date,title_cs:p.title_cs,title_en:p.title_en,approval_ref};
  validateReceipt(result);
  assert.ok(Buffer.isBuffer(publicBytes),'Binary public copy required');
  checkBytes(publicBytes,result);
  return Object.freeze(result);
}
