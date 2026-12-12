import test from 'node:test';
import assert from 'node:assert/strict';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import {createPrivatePublisher} from './private-publication-bridge.mjs';
import {createScannerEvidenceVerifier,scannerSigningBytes} from './scanner-evidence.mjs';
import {receiptSigningBytes} from './approved-copy-receipt.mjs';
import {createStagingIdentity,createAuthenticatedPublishOperation,createStagingPrivateStore} from './authenticated-private-intake.mjs';
const hash=b=>createHash('sha256').update(b).digest('hex');
const now=Date.parse('2026-12-12T12:00:00Z');
const id='12345678-1234-1234-1234-123456789012';
function authFixture(){
 const k=generateKeyPairSync('rsa',{modulusLength:2048});
 const issuer='https://identity.example.test',audience='staging-test';
 const jwk={...k.publicKey.export({format:'jwk'}),kid:'k',alg:'RS256',use:'sig'};
 const claims={iss:issuer,aud:audience,sub:'reviewer',iat:now/1000-5,exp:now/1000+120,amr:['mfa']};
 const token=(c=claims)=>{const a=Buffer.from(JSON.stringify({alg:'RS256',typ:'JWT',kid:'k'})).toString('base64url'),b=Buffer.from(JSON.stringify(c)).toString('base64url');return 'Bearer '+a+'.'+b+'.'+sign('RSA-SHA256',Buffer.from(a+'.'+b),k.privateKey).toString('base64url');};
 const authenticate=createStagingIdentity({issuer,audience,loadJwks:async()=>({keys:[jwk]}),lookupRoles:async()=>['publisher'],clock:()=>now});
 return {claims,token,authenticate};
}
test('real RSA token signature, MFA and server role',async()=>{const f=authFixture();const auth=await f.authenticate(f.token());assert.equal(auth.actor,'https://identity.example.test|reviewer');assert.deepEqual(auth.roles,['publisher']);});
test('MFA, freshness, wrong audience and forged tokens fail',async()=>{const f=authFixture();for(const c of [{...f.claims,amr:[]},{...f.claims,iat:now/1000-301},{...f.claims,aud:'other'}])await assert.rejects(()=>f.authenticate(f.token(c)));await assert.rejects(()=>f.authenticate(f.token()+'x'));});
test('request cannot supply role or copy or signature',async()=>{let writes=0;const op=createAuthenticatedPublishOperation({authenticate:async()=>({actor:'a',roles:['publisher']}),publish:async()=>{writes++;}});await assert.rejects(()=>op({authorization:'x',request:{intakeId:id,expectedVersion:5,role:'publisher'}}));assert.equal(writes,0);});
test('unauthorized role rejected before private lookup',async()=>{let writes=0;const op=createAuthenticatedPublishOperation({authenticate:async()=>({actor:'a',roles:['viewer']}),publish:async()=>{writes++;}});await assert.rejects(()=>op({authorization:'x',request:{intakeId:id,expectedVersion:5}}));assert.equal(writes,0);});
function fixture(t,{signedScans=false}={}){
 const db=new DatabaseSync(':memory:');t.after(()=>db.close());
 db.exec(readFileSync(new URL('private-intake-staging.sql',import.meta.url),'utf8'));
 const INTAKE_DB={prepare(q){return {bind(...args){const stmt=db.prepare(q);return {first:async()=>stmt.get(...args),run:async()=>({success:true,meta:{changes:Number(stmt.run(...args).changes)}})};}};}};
 const publicBytes=Buffer.from('%PDF-1.4 synthetic reviewed copy\n%%EOF'),sourceSha=hash('synthetic original'),policySha=hash('policy');
 const intake={id,version:5,state:'approved',sha256:sourceSha,scan_receipt_sha256:hash('original scan'),created_by:'editor',metadata_reviewer:'metadata',privacy_reviewer:'privacy',approved_by:'https://identity.example.test|reviewer',metadata_complete:true,public_copy_reviewed:true,content_approved:true};
 const payload={schema_version:1,scope:'staging-approved-copy',intake_id:id,intake_version:5,source_sha256:sourceSha,scan_receipt_sha256:intake.scan_receipt_sha256,policy_sha256:policySha,id:'doc-fixture',url_path:'/documents/fixture.pdf',sha256:hash(publicBytes),byte_length:publicBytes.length,timeline_date:'2026-12-12',title_cs:'Synthetic CS',title_en:'Synthetic EN',text_review_complete:true,visual_review_complete:true,provenance_review_complete:true,privacy_review_complete:true,issued_at:'2026-12-12T11:55:00Z',expires_at:'2026-12-12T13:00:00Z'};
 const trustedKeys=new Map(),signatures=[];
 const scanKey=generateKeyPairSync('ed25519');
 const makeScan=(scope,objectKey,sha256)=>{const p={schema_version:1,scope,intake_id:id,version:5,object_key:objectKey,sha256,verdict:'clean',structure_safe:true,engine_version:'synthetic test engine',issued_at:now-1000,expires_at:now+60000};return {payload:p,key_id:'scanner',signature:sign(null,scannerSigningBytes(p),scanKey.privateKey).toString('base64url')};};
 const original=makeScan('original','test-only/quarantine/'+id+'.pdf',sourceSha),derivative=makeScan('public-copy','test-only/public-copy/'+id+'/'+payload.sha256+'.pdf',payload.sha256);
 if(signedScans){intake.scan_receipt_sha256=createHash('sha256').update(scannerSigningBytes(original.payload)).update(Buffer.from(original.signature,'base64url')).digest('hex');payload.scan_receipt_sha256=intake.scan_receipt_sha256;}
 const signedVerifier=createScannerEvidenceVerifier({clock:()=>now,loadScannerKeys:async()=>new Map([['scanner',{role:'scanner',enabled:true,publicKey:scanKey.publicKey.export({format:'pem',type:'spki'})}]])});
 for(const [role,actor] of [['privacy_reviewer','privacy'],['publisher',intake.approved_by]]){
   const k=generateKeyPairSync('ed25519');
   trustedKeys.set(role,{enabled:true,role,actor,publicKey:k.publicKey.export({type:'spki',format:'pem'})});
   signatures.push({key_id:role,signature:sign(null,receiptSigningBytes(payload),k.privateKey).toString('base64url')});
 }
 const snapshot={intake,receipt:{payload,signatures},originalScan:signedScans?original:{fixture:'original'},derivativeScan:signedScans?derivative:{fixture:'public-copy'},derivativeKey:'test-only/public-copy/'+id+'/'+payload.sha256+'.pdf'};
 db.prepare("INSERT INTO intake_versions VALUES (?,?,?,?,?,?)").run(id,5,sourceSha,'test-only/quarantine/'+id+'.pdf','approved',JSON.stringify(snapshot));
 const f={db,snapshot,trustedKeys,policySha,publicBytes,scanAllowed:true};
 f.store=createStagingPrivateStore({INTAKE_DB,PRIVATE_PDF:{get:async k=>{assert.equal(k,snapshot.derivativeKey);return {size:publicBytes.length,arrayBuffer:async()=>publicBytes};}},resolveTrust:async()=>({trustedKeys,policySha:f.policySha}),verifyScanEvidence:async(e,c)=>signedScans?signedVerifier(e,c):({verified:f.scanAllowed,verdict:'clean',receiptSha256:c.scope==='original'?intake.scan_receipt_sha256:hash('derivative scan'),structureSafe:true,intakeId:id,version:5,sha256:c.sha256}),clock:()=>now});
 f.job=()=>db.prepare('SELECT * FROM publication_jobs').get();
 f.run=(fn,actor=intake.approved_by)=>f.store.withApprovedLease(id,5,actor,fn);
 f.ok={id:payload.id,sha256:payload.sha256,status:'published_verified'};
 return f;
}
test('real SQLite schema atomically holds and completes approved version',async t=>{const f=fixture(t);assert.deepEqual(await f.run(async r=>{assert.equal(f.job().state,'held');await r.assertCurrent();assert.throws(()=>f.db.prepare("UPDATE intake_versions SET state='revoked'").run());return f.ok;}),f.ok);assert.equal(f.job().state,'verified');await assert.rejects(()=>f.run(async()=>f.ok));});
test('failed scan cannot acquire lease',async t=>{const f=fixture(t);f.scanAllowed=false;await assert.rejects(()=>f.run(async()=>f.ok));assert.equal(f.job(),undefined);});
test('revoked key during publication causes reconcile',async t=>{const f=fixture(t);await assert.rejects(()=>f.run(async r=>{f.trustedKeys.get('publisher').enabled=false;await r.assertCurrent();return f.ok;}));assert.equal(f.job().state,'reconcile');});
test('false success cannot mark job verified',async t=>{const f=fixture(t);await assert.rejects(()=>f.run(async()=>({status:'done'})));assert.equal(f.job().state,'reconcile');});
test('receipt tampering fails before lock',async t=>{const f=fixture(t);f.snapshot.receipt.payload.title_cs='tampered';f.db.prepare('UPDATE intake_versions SET receipt_json=?').run(JSON.stringify(f.snapshot));await assert.rejects(()=>f.run(async()=>f.ok));assert.equal(f.job(),undefined);});


test('integrated authenticated synthetic publication: signed scans, signed approval, SQLite lease, public readback',async t=>{
 const f=fixture(t,{signedScans:true}),auth=authFixture(),objects=new Map(),rows=[];
 const publicStore={findConflicts:async r=>rows.filter(x=>x.id===r.id||x.url_path===r.url_path||x.object_key===r.object_key),putIfAbsent:async(k,b)=>{if(!objects.has(k))objects.set(k,Buffer.from(b));},read:async k=>objects.get(k),insertIfAbsent:async r=>{rows.push(r);}};
 const publish=createPrivatePublisher({privateStore:f.store,publicStore,clock:()=>now,verifyLive:async row=>{assert.equal(hash(objects.get(row.object_key)),row.sha256);assert.equal(rows.length,1);}});
 const op=createAuthenticatedPublishOperation({authenticate:auth.authenticate,publish});
 const result=await op({authorization:auth.token(),request:{intakeId:id,expectedVersion:5}});
 assert.equal(result.status,'published_verified');assert.equal(f.job().state,'verified');assert.equal(rows[0].source_sha256,undefined);
});

test('different publisher denied before durable lease or public effects',async t=>{const f=fixture(t);let calls=0;await assert.rejects(()=>f.run(async()=>{calls++;return f.ok;},'different-publisher'),/Publisher identity mismatch/);assert.equal(calls,0);assert.equal(f.job(),undefined);});
