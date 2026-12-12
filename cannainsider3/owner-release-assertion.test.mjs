import {test} from 'node:test';
import assert from 'node:assert/strict';
import {generateKeyPairSync,createHash,sign} from 'node:crypto';
import {inspectOwnerAssertion} from './owner-release-assertion.mjs';
const {privateKey,publicKey}=generateKeyPairSync('ed25519');
const h=c=>c.repeat(64);
const encode=o=>Buffer.from(JSON.stringify(Object.fromEntries(Object.keys(o).sort().map(k=>[k,o[k]]))));
const hash=b=>createHash('sha256').update(b).digest('hex');
const trust={issuer:'urn:synthetic:issuer',audience:'synthetic-private-executor',subject:'synthetic-owner',keyId:'synthetic-only',requiredAssurance:'synthetic-mfa',
 policySha256:h('a'),maxPdfBytes:20000,maxRequestLifetimeMs:600000,maxAssertionLifetimeMs:300000,
 publicKeyPem:publicKey.export({type:'spki',format:'pem'})};
const r={schema_version:1,environment:'production',action:'publish',request_id:'b'.repeat(32),document_id:'doc-fixture',revision:1,
 source_sha256:h('c'),source_byte_length:123,public_sha256:h('d'),public_byte_length:100,metadata_sha256:h('e'),policy_sha256:h('a'),
 review_sha256:h('f'),scanner_receipt_sha256:h('1'),operation:'create',expected_previous_revision:null,expected_previous_public_sha256:null,
 issued_at:'2026-12-12T20:00:00Z',expires_at:'2026-12-12T20:05:00Z'};
const nowMs=Date.parse('2026-12-12T20:02:00Z');
function fixture(ro={},ao={}){
 const requestBytes=encode({...r,...ro});
 const assertionBytes=encode({schema_version:1,environment:'production',request_sha256:hash(requestBytes),request_id:r.request_id,
 subject:trust.subject,issuer:trust.issuer,audience:trust.audience,key_id:trust.keyId,assurance:trust.requiredAssurance,decision:'approve',
 approved_at:'2026-12-12T20:01:00Z',expires_at:'2026-12-12T20:04:00Z',...ao});
 const signature=sign(null,Buffer.concat([Buffer.from('CannaInsider/FastPublish/owner-assertion/v1\0'),assertionBytes]),privateKey);
 return {requestBytes,assertionBytes,signature,trust,nowMs};
}
const rejects=(input,code)=>assert.throws(()=>inspectOwnerAssertion(input),new RegExp(code));
test('exact assertion verifies but NEVER authorizes publication',()=>{const v=inspectOwnerAssertion(fixture());assert.equal(v.ownerAssertionValid,true);for(const k of ['independentEvidenceVerified','scannerVerified','revocationVerified','replayProtectionVerified','publicationAuthorized'])assert.equal(v[k],false);});
test('replacement revision consistency',()=>assert.equal(inspectOwnerAssertion(fixture({operation:'replace',revision:2,expected_previous_revision:1,expected_previous_public_sha256:h('9')})).ownerAssertionValid,true));
for(const [name,ro,ao,code] of [
 ['staging',{environment:'staging'}, {},'INVALID_SCOPE'],
 ['policy',{policy_sha256:h('b')},{},'WRONG_POLICY'],
 ['unknown field',{extra:'x'},{},'INVALID_FIELDS'],
 ['missing field',{review_sha256:undefined},{},'INVALID_FIELDS'],
 ['invalid length',{public_byte_length:0},{},'INVALID_LENGTH'],
 ['too large',{public_byte_length:20001},{},'INVALID_LENGTH'],
 ['incorrect create',{revision:2},{},'INVALID_CREATE'],
 ['incorrect replace',{operation:'replace',revision:3,expected_previous_revision:1,expected_previous_public_sha256:h('9')},{},'INVALID_REPLACE'],
 ['expired request',{expires_at:'2026-12-12T20:01:59Z'},{},'REQUEST_TIME_WINDOW'],
 ['future request',{issued_at:'2026-12-12T20:03:00Z'},{},'REQUEST_TIME_WINDOW'],
 ['invalid date',{issued_at:'2026-11-31T20:00:00Z'},{},'INVALID_TIME'],
 ['wrong request hash',{},{request_sha256:h('0')},'REQUEST_BINDING'],
 ['wrong owner',{},{subject:'other'},'IDENTITY_BINDING'],
 ['wrong issuer',{},{issuer:'other'},'IDENTITY_BINDING'],
 ['wrong audience',{},{audience:'other'},'IDENTITY_BINDING'],
 ['wrong key',{},{key_id:'staging'},'IDENTITY_BINDING'],
 ['wrong assurance',{},{assurance:'none'},'IDENTITY_BINDING'],
 ['denial',{},{decision:'deny'},'INVALID_ASSERTION_SCOPE'],
 ['expired assertion',{},{expires_at:'2026-12-12T20:02:00Z'},'ASSERTION_TIME_WINDOW'],
 ['future approval',{},{approved_at:'2026-12-12T20:03:00Z'},'ASSERTION_TIME_WINDOW'],
 ['assertion outlives request',{},{expires_at:'2026-12-12T20:06:00Z'},'ASSERTION_TIME_WINDOW'],
])test(name,()=>rejects(fixture(ro,ao),code));
test('changed exact metadata digest',()=>{const f=fixture();f.requestBytes=encode({...r,metadata_sha256:h('0')});rejects(f,'REQUEST_BINDING');});
test('duplicate JSON key',()=>{const f=fixture();f.requestBytes=Buffer.from(f.requestBytes.toString().replace('"action":','"action":"publish","action":'));rejects(f,'NONCANONICAL_JSON');});
test('noncanonical whitespace',()=>{const f=fixture();f.requestBytes=Buffer.concat([f.requestBytes,Buffer.from(' ')]);rejects(f,'NONCANONICAL_JSON');});
test('tampered signature',()=>{const f=fixture();f.signature[0]^=1;rejects(f,'BAD_SIGNATURE');});
test('foreign key',()=>{const f=fixture();f.trust={...trust,publicKeyPem:generateKeyPairSync('ed25519').publicKey.export({type:'spki',format:'pem'})};rejects(f,'BAD_SIGNATURE');});
test('replay is NOT asserted safe',()=>{const f=fixture();assert.equal(inspectOwnerAssertion(f).replayProtectionVerified,false);assert.equal(inspectOwnerAssertion(f).publicationAuthorized,false);});
