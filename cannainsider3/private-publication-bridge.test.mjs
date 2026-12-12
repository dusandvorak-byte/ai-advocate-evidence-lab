import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import {receiptSigningBytes} from './approved-copy-receipt.mjs';
import {createPrivatePublisher,createCloudflarePublicStore,createStagingLiveVerifier} from './private-publication-bridge.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const now=Date.parse('2026-12-12T12:00:00Z');
function fixture(){
 const intake={id:'12345678-1234-1234-1234-123456789012',version:5,state:'approved',sha256:sha('original synthetic'),scan_receipt_sha256:sha('scan'),created_by:'editor',metadata_reviewer:'metadata',privacy_reviewer:'privacy',approved_by:'publisher',metadata_complete:true,public_copy_reviewed:true,content_approved:true};
 const publicBytes=Buffer.from('%PDF-1.4 synthetic reviewed copy\n%%EOF');
 const policySha=sha('policy fixture');
 const payload={schema_version:1,scope:'staging-approved-copy',intake_id:intake.id,intake_version:5,source_sha256:intake.sha256,scan_receipt_sha256:intake.scan_receipt_sha256,policy_sha256:policySha,id:'doc-fixture',url_path:'/documents/fixture.pdf',sha256:sha(publicBytes),byte_length:publicBytes.length,timeline_date:'2026-12-12',title_cs:'Synthetic CS',title_en:'Synthetic EN',text_review_complete:true,visual_review_complete:true,provenance_review_complete:true,privacy_review_complete:true,issued_at:'2026-12-12T11:55:00Z',expires_at:'2026-12-12T13:00:00Z'};
 const trustedKeys=new Map(),signatures=[];
 for(const [role,actor] of [['privacy_reviewer','privacy'],['publisher','publisher']]){
   const k=generateKeyPairSync('ed25519');
   trustedKeys.set(actor,{enabled:true,role,actor,publicKey:k.publicKey.export({type:'spki',format:'pem'})});
   signatures.push({key_id:actor,signature:sign(null,receiptSigningBytes(payload),k.privateKey).toString('base64url')});
 }
 const release={intake,publicBytes,policySha,trustedKeys,receipt:{payload,signatures},derivativeScan:{verified:true,verdict:'clean',sha256:payload.sha256,intakeId:intake.id,version:5,receiptSha256:sha('derivative scan'),structureSafe:true},assertCurrent:async()=>{}};
 const objects=new Map(),rows=[],events=[];
 const privateStore={async withApprovedLease(id,v,actor,fn){assert.equal(id,intake.id);assert.equal(v,intake.version);return fn(release);}};
 const publicStore={async findConflicts(r){return rows.filter(x=>x.id===r.id||x.url_path===r.url_path||x.object_key===r.object_key);},async putIfAbsent(k,b){events.push('put');if(!objects.has(k))objects.set(k,Buffer.from(b));},async read(k){events.push('read');return objects.get(k);},async insertIfAbsent(r){events.push('insert');if(!rows.length)rows.push({...r});}};
 const f={release,rows,objects,events,publicStore,privateStore,live:async()=>{events.push('live');}};
 f.run=(actor='publisher')=>createPrivatePublisher({privateStore,publicStore,clock:()=>now,verifyLive:f.live})({intakeId:intake.id,expectedVersion:5,actor});
 return f;
}
test('verified receipt to R2 to D1 to live verification',async()=>{const f=fixture();assert.equal((await f.run()).status,'published_verified');assert.deepEqual(f.events,['put','read','insert','live']);assert.equal(f.rows[0].source_sha256,undefined);});
test('retry does not rewrite exact already-published row',async()=>{const f=fixture();await f.run();f.events.length=0;assert.equal((await f.run()).status,'already_verified');assert.deepEqual(f.events,['read','live']);});
test('invalid signature makes no writes',async()=>{const f=fixture();f.release.receipt.payload.title_cs='changed';await assert.rejects(f.run);assert.deepEqual(f.events,[]);});
test('derivative scan must be verified and hash-bound',async()=>{const f=fixture();f.release.derivativeScan.sha256=sha('other');await assert.rejects(f.run);assert.deepEqual(f.events,[]);});
test('unsafe structure makes no writes',async()=>{const f=fixture();f.release.derivativeScan.structureSafe=false;await assert.rejects(f.run);assert.deepEqual(f.events,[]);});
test('revoked lease prevents visible D1 insert',async()=>{const f=fixture();let calls=0;f.release.assertCurrent=async()=>{if(++calls===2)throw Error('revoked');};await assert.rejects(f.run);assert.deepEqual(f.events,['put','read']);assert.equal(f.rows.length,0);});
test('R2 bytes corrupted before insert fail closed',async()=>{const f=fixture();f.publicStore.read=async()=>Buffer.from('%PDF-corrupt');await assert.rejects(f.run);assert.equal(f.rows.length,0);});
test('conflicting existing identity not overwritten',async()=>{const f=fixture();await f.run();f.rows[0].title_cs='conflict';f.events.length=0;await assert.rejects(f.run);assert.deepEqual(f.events,[]);});
test('live verification failure can safely reconcile on retry',async()=>{const f=fixture();f.live=async()=>{throw Error('network');};await assert.rejects(f.run);assert.equal(f.rows.length,1);f.live=async()=>{};assert.equal((await f.run()).status,'already_verified');});
test('conditional R2 writes and bound D1 parameters',async()=>{const calls=[];const a=createCloudflarePublicStore({PUBLIC_PDF:{async put(k,b,o){calls.push([k,o.onlyIf.get('If-None-Match')]);return null;},async get(){return null;}},DB:{prepare(q){return {bind(...v){calls.push([q,v]);return this;},async run(){return {success:true,meta:{changes:0}};}};}}});await a.putIfAbsent('a'.repeat(64)+'.pdf',Buffer.from('x'));await a.insertIfAbsent({id:"doc-o'brien"});assert.equal(calls[0][1],'*');assert.match(calls[1][0],/ON CONFLICT DO NOTHING/);assert.ok(calls[1][1].includes("doc-o'brien"));assert.ok(!calls[1][0].includes("doc-o'brien"));});

test('live verifier confirms both languages and exact HTTP bytes',async()=>{const f=fixture();await f.run();const row=f.rows[0];let calls=0;const verify=createStagingLiveVerifier({fetchImpl:async(url,opts)=>{calls++;assert.ok(url.startsWith('https://cannainsider-3-staging.openroyalacademy.workers.dev/'));assert.equal(opts.redirect,'error');if(url.includes('/api/chronology'))return Response.json([{id:row.id,url_path:row.url_path,sha256:row.sha256,timeline_date:row.timeline_date,title:url.endsWith('en')?row.title_en:row.title_cs}]);return new Response(opts.method==='HEAD'?null:f.release.publicBytes,{headers:{'content-type':'application/pdf','content-length':String(row.byte_length)}});}});await verify(row);assert.equal(calls,4);});
test('live verifier rejects a stale or corrupt PDF',async()=>{const f=fixture();await f.run();const row=f.rows[0];const verify=createStagingLiveVerifier({fetchImpl:async()=>new Response('wrong',{headers:{'content-type':'application/pdf','content-length':String(row.byte_length)}})});await assert.rejects(()=>verify(row));});

test('different authenticated publisher cannot write approved document',async()=>{const f=fixture();await assert.rejects(()=>f.run('different-publisher'),/Publisher identity mismatch/);assert.deepEqual(f.events,[]);});
