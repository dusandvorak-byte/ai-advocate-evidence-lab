import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generateKeyPairSync,createHash,sign} from 'node:crypto';
import {createOwnerExecutorRehearsal} from './owner-executor-rehearsal.mjs';
import {CHECK_IDS} from './review-handoff.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const enc=o=>Buffer.from(JSON.stringify(Object.fromEntries(Object.keys(o).sort().map(k=>[k,o[k]]))));
const kp=generateKeyPairSync('ed25519'),policy=sha('synthetic only');
const trust={issuer:'urn:synthetic:issuer',audience:'synthetic-private-executor',subject:'synthetic-owner',keyId:'fixture',requiredAssurance:'synthetic-mfa',policySha256:policy,maxPdfBytes:20000,maxRequestLifetimeMs:600000,maxAssertionLifetimeMs:300000,publicKeyPem:kp.publicKey.export({type:'spki',format:'pem'})};
function fixture({revision=1,id='a'.repeat(32),previous=null,blocked=false,issueDate='2026-12-12',documentId='doc-test-only-fixture'}={}){
 const sourceBytes=Buffer.from('%PDF-1.4\n% synthetic original '+revision+'\n%%EOF\n');
 const publicBytes=Buffer.from('%PDF-1.4\n% synthetic derivative '+revision+'\n%%EOF\n');
 const metadataBytes=enc({document_id:documentId,revision,source_sha256:sha(sourceBytes),public_sha256:sha(publicBytes),issue_date:issueDate});
 const evidence=new Map(CHECK_IDS.map(c=>[c,Buffer.from('synthetic only '+c)]));
 const checks=CHECK_IDS.map(c=>({id:c,status:blocked&&c==='AA-11'?'BLOCKED':'PASS',evidence_sha256:blocked&&c==='AA-11'?null:sha(evidence.get(c))}));
 const reportBytes=enc({schema_version:1,review_id:'EL-AA-SYNTHETIC',document_id:documentId,source_sha256:sha(sourceBytes),source_byte_length:sourceBytes.length,public_sha256:sha(publicBytes),public_byte_length:publicBytes.length,metadata_sha256:sha(metadataBytes),policy_sha256:policy,checks,verdict:blocked?'BLOCKED':'APPROVED'});
 const scannerReceiptBytes=Buffer.from('synthetic scanner receipt; not a scan');
 const requestBytes=enc({schema_version:1,environment:'production',action:'publish',request_id:id,document_id:documentId,revision,source_sha256:sha(sourceBytes),source_byte_length:sourceBytes.length,public_sha256:sha(publicBytes),public_byte_length:publicBytes.length,metadata_sha256:sha(metadataBytes),policy_sha256:policy,review_sha256:sha(reportBytes),scanner_receipt_sha256:sha(scannerReceiptBytes),operation:revision===1?'create':'replace',expected_previous_revision:revision===1?null:revision-1,expected_previous_public_sha256:previous,issued_at:'2026-12-12T20:00:00Z',expires_at:'2026-12-12T20:05:00Z'});
 const assertionBytes=enc({schema_version:1,environment:'production',request_sha256:sha(requestBytes),request_id:id,subject:trust.subject,issuer:trust.issuer,audience:trust.audience,key_id:trust.keyId,assurance:trust.requiredAssurance,decision:'approve',approved_at:'2026-12-12T20:01:00Z',expires_at:'2026-12-12T20:04:00Z'});
 const signature=sign(null,Buffer.concat([Buffer.from('CannaInsider/FastPublish/owner-assertion/v1\0'),assertionBytes]),kp.privateKey);
 return {sourceBytes,publicBytes,metadataBytes,evidence,reportBytes,scannerReceiptBytes,requestBytes,assertionBytes,signature};
}
function env(t,contractVersion=1){
 let now=Date.parse('2026-12-12T20:02:00Z');
 const e=createOwnerExecutorRehearsal({trust:{...trust,contractVersion},clock:()=>now});t.after(()=>e.close());
 return {e,setTime:x=>now=Date.parse(x)};
}
test('exact signed bundle reaches atomic local commit, never publication',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);
 assert.equal(e.status(r.requestId).state,'reserved');
 const v=e.commit(b,r);assert.equal(v.localCommit,true);
 for(const k of ['independentEvidenceVerified','scannerVerified','publicationAuthorized'])assert.equal(v[k],false);
 assert.equal(e.status(r.requestId).state,'consumed');
 assert.throws(()=>e.commit(b,r),/NOT_RESERVED/);
});
test('revocation before commit prevents consumption',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);
 assert.equal(e.revoke(r.requestId),true);assert.throws(()=>e.commit(b,r),/NOT_RESERVED/);
 assert.equal(e.status(r.requestId).localCommit,false);
});
test('revocation after local commit does not undo history',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);e.commit(b,r);
 assert.equal(e.revoke(r.requestId),false);
});
test('expiry rechecked at transaction boundary',t=>{
 const {e,setTime}=env(t),b=fixture(),r=e.reserve(b);
 setTime('2026-12-12T20:04:00Z');assert.throws(()=>e.commit(b,r),/ASSERTION_TIME_WINDOW/);
 assert.equal(e.status(r.requestId).localCommit,false);
});
for(const k of ['sourceBytes','publicBytes','metadataBytes','reportBytes','scannerReceiptBytes']){
 test('changed '+k+' rejected after reservation',t=>{
  const {e}=env(t),b=fixture(),r=e.reserve(b);
  assert.throws(()=>e.commit({...b,[k]:Buffer.concat([b[k],Buffer.from('changed')])},r),/ARTIFACT_MISMATCH/);
  assert.equal(e.status(r.requestId).localCommit,false);
 });
}
test('blocked review cannot reserve even with valid signature',t=>{
 const {e}=env(t);assert.throws(()=>e.reserve(fixture({blocked:true})),/REVIEW_NOT_READY/);
});
test('missing evidence cannot reserve',t=>{
 const {e}=env(t),b=fixture();b.evidence.delete('AA-11');assert.throws(()=>e.reserve(b),/EVIDENCE_MISSING/);
});
test('changed evidence rejected after reservation',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);b.evidence.set('AA-11',Buffer.from('changed'));
 assert.throws(()=>e.commit(b,r),/EVIDENCE_MISMATCH/);
});
test('wrong fence rejected',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);
 assert.throws(()=>e.commit(b,{...r,token:'0'.repeat(64)}),/NOT_RESERVED/);
});
test('replacement compares exact prior revision hash',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);e.commit(b,r);
 const b2=fixture({revision:2,id:'b'.repeat(32),previous:sha(b.publicBytes)}),r2=e.reserve(b2);
 assert.equal(e.commit(b2,r2).localCommit,true);
});
test('wrong prior revision hash leaves reservation unchanged',t=>{
 const {e}=env(t),b=fixture(),r=e.reserve(b);e.commit(b,r);
 const b2=fixture({revision:2,id:'b'.repeat(32),previous:'f'.repeat(64)}),r2=e.reserve(b2);
 assert.throws(()=>e.commit(b2,r2),/PREVIOUS_REVISION_MISMATCH/);assert.equal(e.status(r2.requestId).state,'reserved');
});
test('issue date may be unknown but not fabricated invalid date',t=>{
 const {e}=env(t);assert.throws(()=>e.reserve(fixture({issueDate:'2026-02-31'})),/INVALID_ISSUE_DATE/);
 const b=fixture({issueDate:null}),r=e.reserve(b);assert.equal(e.commit(b,r).localCommit,true);
});
test('reject nonfixture trust and document',t=>{
 assert.throws(()=>createOwnerExecutorRehearsal({trust:{...trust,issuer:'real-issuer'}}),/SYNTHETIC_TRUST_ONLY/);
 const {e}=env(t);assert.throws(()=>e.reserve(fixture({documentId:'doc-real'})),/SYNTHETIC_DOCUMENT_ONLY/);
});

function v2fixture(opts={}){
 const b=fixture(opts);
 const r=JSON.parse(b.requestBytes.toString('utf8')),a=JSON.parse(b.assertionBytes.toString('utf8'));
 delete r.scanner_receipt_sha256;
 delete b.scannerReceiptBytes;
 b.privacyEvidenceBytes=Buffer.from('synthetic privacy evidence only');
 b.structureEvidenceBytes=Buffer.from('synthetic structure evidence only');
 b.requestBytes=enc({...r,schema_version:2,review_mode:'owner-with-documented-privacy-checks',malware_scan_status:'not-performed',privacy_evidence_sha256:sha(b.privacyEvidenceBytes),structure_evidence_sha256:sha(b.structureEvidenceBytes)});
 b.assertionBytes=enc({...a,schema_version:2,request_sha256:sha(b.requestBytes)});
 b.signature=sign(null,Buffer.concat([Buffer.from('CannaInsider/FastPublish/owner-assertion/v2\0'),b.assertionBytes]),kp.privateKey);
 return b;
}
test('v2 synthetic owner transaction commits without scanner receipt, never authorizes release',t=>{
 const {e}=env(t,2),b=v2fixture(),r=e.reserve(b),v=e.commit(b,r);
 assert.equal(v.localCommit,true);assert.equal(v.publicationAuthorized,false);
 assert.equal(v.independentEvidenceVerified,false);assert.equal(v.scannerVerified,false);
 assert.throws(()=>e.commit(b,r),/NOT_RESERVED/);
});
for(const k of ['privacyEvidenceBytes','structureEvidenceBytes']){
 test('v2 missing '+k+' fails before reservation',t=>{
  const {e}=env(t,2),b=v2fixture();delete b[k];assert.throws(()=>e.reserve(b),/ARTIFACT_MISMATCH/);
 });
 test('v2 altered '+k+' fails at commit boundary',t=>{
  const {e}=env(t,2),b=v2fixture(),r=e.reserve(b);b[k]=Buffer.from('changed');
  assert.throws(()=>e.commit(b,r),/ARTIFACT_MISMATCH/);assert.equal(e.status(r.requestId).localCommit,false);
 });
}
test('v2 expiry and revocation remain effective',t=>{
 const {e,setTime}=env(t,2),b=v2fixture(),r=e.reserve(b);assert.equal(e.revoke(r.requestId),true);assert.throws(()=>e.commit(b,r),/NOT_RESERVED/);
 const b2=v2fixture({id:'b'.repeat(32)}),r2=e.reserve(b2);setTime('2026-12-12T20:04:00Z');assert.throws(()=>e.commit(b2,r2),/ASSERTION_TIME_WINDOW/);
});
test('v2 cannot consume legacy assertion and vice versa',t=>{
 const a=env(t,1),b=env(t,2);assert.throws(()=>a.e.reserve(v2fixture()));assert.throws(()=>b.e.reserve(fixture()));
});
