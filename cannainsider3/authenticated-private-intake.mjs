// Private staging boundary; never imported by the public Worker.
// Synthetic-only, with pinned issuer and server-controlled trust. No HTTP listener.
import assert from 'node:assert/strict';
import {createHash,randomUUID} from 'node:crypto';
import {authenticateOidc,requireRole} from '../prototype/evidence-admin/phase3/identity.mjs';
import {verifyOidcJwt} from '../prototype/evidence-admin/phase3/oidc-jwks.mjs';
import {receiptSigningBytes,verifyApprovedCopy} from './approved-copy-receipt.mjs';
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const sha=/^[a-f0-9]{64}$/;
const digest=b=>createHash('sha256').update(b).digest('hex');
function exact(o,keys){assert.ok(o&&typeof o==='object'&&!Array.isArray(o));assert.deepEqual(Object.keys(o).sort(),[...keys].sort());}
export function createStagingIdentity({issuer,audience,loadJwks,lookupRoles,clock=Date.now}){
 assert.ok(typeof issuer==='string'&&new URL(issuer).protocol==='https:');
 assert.ok(typeof audience==='string'&&audience);
 assert.equal(typeof loadJwks,'function');assert.equal(typeof lookupRoles,'function');
 return async authorization=>{
   const nowSeconds=Math.floor(clock()/1000);
   return authenticateOidc({authorization,issuer,audience,nowSeconds,lookupRoles,
     verifyJwt:async(token,opts)=>{
       const claims=await verifyOidcJwt(token,{...opts,jwks:await loadJwks(),nowSeconds});
       assert.ok(nowSeconds-claims.iat<=300&&claims.exp-claims.iat<=600,'Fresh short-lived identity required');
       // No implicit ACR fallback: explicit verified MFA evidence only.
       return claims;
     }});
 };
}
export function createAuthenticatedPublishOperation({authenticate,publish}){
 assert.equal(typeof authenticate,'function');assert.equal(typeof publish,'function');
 return async ({authorization,request})=>{
   const identity=await authenticate(authorization);
   requireRole(identity,'publisher');
   exact(request,['intakeId','expectedVersion']);
   assert.match(request.intakeId,uuid);
   assert.ok(Number.isSafeInteger(request.expectedVersion)&&request.expectedVersion>=0);
   // No request-provided receipt, role, keys, file, URL, or review flag.
   return publish({intakeId:request.intakeId,expectedVersion:request.expectedVersion,actor:identity.actor});
 };
}
export function createStagingPrivateStore({INTAKE_DB,PRIVATE_PDF,resolveTrust,verifyScanEvidence,clock=Date.now}){
 assert.equal(typeof INTAKE_DB?.prepare,'function');assert.equal(typeof PRIVATE_PDF?.get,'function');
 assert.equal(typeof resolveTrust,'function');assert.equal(typeof verifyScanEvidence,'function');
 const first=async(q,args)=>INTAKE_DB.prepare(q).bind(...args).first();
 const run=async(q,args)=>{
   const r=await INTAKE_DB.prepare(q).bind(...args).run();
   assert.equal(r.success,true);return r.meta.changes;
 };
 const getRow=(id,v)=>first('SELECT * FROM intake_versions WHERE intake_id=? AND version=?',[id,v]);
 const getJob=(id,v)=>first('SELECT * FROM publication_jobs WHERE intake_id=? AND version=?',[id,v]);
 return Object.freeze({async withApprovedLease(id,v,actor,work){
   assert.ok(typeof actor==='string'&&actor.trim(),'Authenticated publisher required');
   assert.match(id,uuid);assert.ok(Number.isSafeInteger(v)&&v>=0);assert.equal(typeof work,'function');
   const row=await getRow(id,v);
   assert.equal(row?.state,'approved','Approved private revision required');
   assert.equal(row.source_key,'test-only/quarantine/'+id+'.pdf');
   assert.match(row.source_sha256,sha);
   assert.ok(typeof row.receipt_json==='string'&&row.receipt_json.length<=65536);
   const snapshot=JSON.parse(row.receipt_json);
   exact(snapshot,['intake','receipt','originalScan','derivativeScan','derivativeKey']);
   const {intake,receipt}=snapshot;
   assert.equal(intake.approved_by,actor,'Publisher identity mismatch');
   assert.equal(intake.id,id);assert.equal(intake.version,v);assert.equal(intake.sha256,row.source_sha256);
   const p=receipt.payload;
   assert.equal(p.intake_id,id);assert.equal(p.intake_version,v);assert.equal(p.source_sha256,row.source_sha256);
   assert.match(p.sha256,sha);
   assert.equal(snapshot.derivativeKey,'test-only/public-copy/'+id+'/'+p.sha256+'.pdf');
   const receiptHash=digest(receiptSigningBytes(p));
   // Verify evidence and bytes before acquiring the persistent publication lock.
   const obj=await PRIVATE_PDF.get(snapshot.derivativeKey);
   assert.ok(obj&&obj.size===p.byte_length&&obj.size>5&&obj.size<=20*1024*1024,'Private derivative missing or invalid size');
   const publicBytes=Buffer.from(await obj.arrayBuffer());
   const trust=await resolveTrust();
   const checkReceipt=t=>verifyApprovedCopy({receipt,publicBytes,trustedKeys:t.trustedKeys,intake,expectedPolicySha:t.policySha,now:clock()});
   checkReceipt(trust);
   async function checkScans(){
     const original=await verifyScanEvidence(snapshot.originalScan,{scope:'original',intakeId:id,version:v,sha256:row.source_sha256,objectKey:row.source_key});
     assert.equal(original?.verified,true);assert.equal(original.verdict,'clean');assert.equal(original.receiptSha256,p.scan_receipt_sha256);
     const derivative=await verifyScanEvidence(snapshot.derivativeScan,{scope:'public-copy',intakeId:id,version:v,sha256:p.sha256,objectKey:snapshot.derivativeKey});
     assert.equal(derivative?.verified,true);assert.equal(derivative.verdict,'clean');assert.equal(derivative.structureSafe,true);
     assert.equal(derivative.intakeId,id);assert.equal(derivative.version,v);assert.equal(derivative.sha256,p.sha256);assert.match(derivative.receiptSha256,sha);
     return derivative;
   }
   const derivativeScan=await checkScans();
   const token=randomUUID();
   const acquired=new Date(clock()).toISOString();
   // Atomic compare-and-swap against the exact approved snapshot. No automatic takeover.
   const changes=await run("INSERT INTO publication_jobs(intake_id,version,receipt_sha256,owner_token,state,acquired_at,finished_at) SELECT intake_id,version,?,?,'held',?,NULL FROM intake_versions WHERE intake_id=? AND version=? AND state='approved' AND receipt_json=? AND source_sha256=? ON CONFLICT DO NOTHING",[receiptHash,token,acquired,id,v,row.receipt_json,row.source_sha256]);
   assert.equal(changes,1,'Publication lease unavailable; reconcile existing job');
   const assertCurrent=async()=>{
     const [current,job]=await Promise.all([getRow(id,v),getJob(id,v)]);
     assert.equal(current?.state,'approved');assert.equal(current.receipt_json,row.receipt_json);
     assert.equal(job?.state,'held');assert.equal(job.owner_token,token);assert.equal(job.receipt_sha256,receiptHash);
     checkReceipt(await resolveTrust());await checkScans();
   };
   const finish=async state=>{
     assert.equal(await run("UPDATE publication_jobs SET state=?,finished_at=? WHERE intake_id=? AND version=? AND owner_token=? AND state='held'",[state,new Date(clock()).toISOString(),id,v,token]),1,'Lost publication lease; manual reconciliation required');
   };
   try {
     await assertCurrent();
     const result=await work({intake,receipt,publicBytes,trustedKeys:trust.trustedKeys,policySha:trust.policySha,derivativeScan,assertCurrent});
     assert.ok(['published_verified','already_verified'].includes(result?.status),'Live verification required');
     assert.equal(result.id,p.id);assert.equal(result.sha256,p.sha256);
     await finish('verified');return result;
   } catch(e) {
     try {await finish('reconcile');} catch(f) {throw new AggregateError([e,f],'Publication outcome requires manual reconciliation');}
     throw e;
   }
 }});
}
