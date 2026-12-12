// Private scanner evidence boundary. No scanner engine or private signing key bundled.
import assert from 'node:assert/strict';
import {createHash,createPublicKey,verify} from 'node:crypto';
const fields=['schema_version','scope','intake_id','version','object_key','sha256','verdict','structure_safe','engine_version','issued_at','expires_at'];
const sha=/^[a-f0-9]{64}$/;
function exact(o,k){assert.ok(o&&typeof o==='object'&&!Array.isArray(o));assert.deepEqual(Object.keys(o).sort(),[...k].sort());}
export function scannerSigningBytes(p){
 exact(p,fields);
 return Buffer.from('EvidenceLab/staging/scanner/v1\n'+JSON.stringify(Object.fromEntries(fields.map(k=>[k,p[k]]))));
}
export function createScannerEvidenceVerifier({loadScannerKeys,clock=Date.now}){
 assert.equal(typeof loadScannerKeys,'function');
 return async (e,expected)=>{
  exact(e,['payload','key_id','signature']);
  const p=e.payload,m=scannerSigningBytes(p);
  assert.equal(p.schema_version,1);
  assert.ok(['original','public-copy'].includes(p.scope));assert.equal(p.scope,expected.scope);
  assert.equal(p.intake_id,expected.intakeId);assert.match(p.intake_id,/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/);
  assert.equal(p.version,expected.version);assert.ok(Number.isSafeInteger(p.version)&&p.version>=0);
  assert.equal(p.sha256,expected.sha256);assert.match(p.sha256,sha);
  assert.equal(p.object_key,expected.objectKey);
  const expectedKey=p.scope==='original'?'test-only/quarantine/'+p.intake_id+'.pdf':'test-only/public-copy/'+p.intake_id+'/'+p.sha256+'.pdf';
  assert.equal(p.object_key,expectedKey);
  assert.equal(p.verdict,'clean');assert.equal(p.structure_safe,true);
  assert.ok(typeof p.engine_version==='string'&&p.engine_version.trim()&&p.engine_version.length<=120);
  assert.ok(Number.isSafeInteger(p.issued_at)&&Number.isSafeInteger(p.expires_at));
  const now=clock();assert.ok(p.issued_at<=now&&now<p.expires_at&&p.expires_at-p.issued_at<=86400000);
  assert.match(e.key_id,/^[A-Za-z0-9_-]{1,80}$/);
  const keys=await loadScannerKeys();assert.ok(keys instanceof Map);
  const key=keys.get(e.key_id);assert.ok(key?.enabled===true&&key.role==='scanner','Trusted scanner identity required');
  const publicKey=createPublicKey(key.publicKey);assert.equal(publicKey.asymmetricKeyType,'ed25519');
  assert.match(e.signature,/^[A-Za-z0-9_-]{86}$/);const sig=Buffer.from(e.signature,'base64url');
  assert.equal(sig.length,64);assert.equal(sig.toString('base64url'),e.signature);
  assert.ok(verify(null,m,publicKey,sig),'Invalid scanner signature');
  // Hash binds both canonical payload and exact signature.
  const receiptSha256=createHash('sha256').update(m).update(sig).digest('hex');
  return Object.freeze({verified:true,scope:p.scope,intakeId:p.intake_id,version:p.version,sha256:p.sha256,receiptSha256,verdict:p.verdict,structureSafe:p.structure_safe});
 };
}
