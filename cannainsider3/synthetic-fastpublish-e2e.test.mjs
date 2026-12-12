// Integration rehearsal: deliberately fixed synthetic inputs, ephemeral keys,
// local runtime resources only. Not a publisher or production authorization.
import {Miniflare} from 'miniflare';
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile,mkdtemp,writeFile,rm,realpath} from 'node:fs/promises';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {performance} from 'node:perf_hooks';
import {createHash,generateKeyPairSync,sign,verify} from 'node:crypto';
import {CHECK_IDS} from './review-handoff.mjs';
import {inspectLocalReviewDirectory} from './review-handoff-local.mjs';
import {receiptSigningBytes,verifyApprovedCopy} from './approved-copy-receipt.mjs';
import {createSyntheticReleaseCommitment} from './synthetic-release-commitment.mjs';
const schema=JSON.parse(await readFile(new URL('./atomic-schema-statements.json',import.meta.url),'utf8'));
const sha=b=>createHash('sha256').update(b).digest('hex');
const json=x=>Buffer.from(JSON.stringify(x));
const source=Buffer.from('%PDF-1.4\n% synthetic original only\n%%EOF\n');
const pdf=Buffer.from('%PDF-1.4\n% synthetic derivative only\n%%EOF\n');
const id='doc-test-only-integrated',path='/documents/test-only-integrated.pdf',key=sha(pdf)+'.pdf';
const policy=sha('synthetic-only policy'),scan=sha('synthetic-only original scan'),derivative=sha('synthetic-only derivative scan');
const metadata={submission_side:'outgoing_from_user_or_alliance',document_type:'user_submission',institution_id:'CZ-TEST',reference:'Synthetic only',issue_date:'2026-12-12',archive_number:166,recipients:[{recipient_id:'CZ-TEST',recipient_order:0,recipient_cs:'Test CS',recipient_en:'Test EN',role:'primary',reference:'Synthetic only'}]};
const worker="export default {async fetch(req,e){const row=await e.DB.prepare('SELECT p.object_key,p.byte_length FROM publications p JOIN native_document_metadata m ON m.document_id=p.id AND m.public_sha256=p.sha256 WHERE p.url_path=?').bind(new URL(req.url).pathname).first();if(!row)return new Response('Not found',{status:404});const o=await e.PDF.get(row.object_key);if(!o||o.size!==row.byte_length)return new Response('Unavailable',{status:503});return new Response(o.body,{headers:{'content-type':'application/pdf'}});}}";
async function fixture(t,blocked=false){
 const mf=new Miniflare({host:'127.0.0.1',telemetry:{enabled:false},workers:[{config:{name:'synthetic',compatibilityDate:'2026-12-08',manifest:{mainModule:'worker.mjs',modulesRoot:process.cwd(),modules:{'worker.mjs':{type:'esm',contents:worker}}},env:{DB:{type:'d1',id:'local-integrated-db',dev:{remote:false}},PDF:{type:'r2',name:'local-integrated-pdf',dev:{remote:false}}}}}]});
 t.after(()=>mf.dispose());
 const db=await mf.getD1Database('DB'),r2=await mf.getR2Bucket('PDF');
 await db.batch(schema.map(sql=>db.prepare(sql)));
 const dir=await mkdtemp(join(await realpath(tmpdir()),'synthetic-e2e-'));t.after(()=>rm(dir,{recursive:true,force:true}));
 const meta=json({document_id:id,public_sha256:sha(pdf),...metadata});
 const checks=[];
 for(const cid of CHECK_IDS){
  if(blocked&&cid==='AA-11'){checks.push({id:cid,status:'BLOCKED',evidence_sha256:null});continue;}
  const bytes=Buffer.from('synthetic evidence only '+cid);
  checks.push({id:cid,status:'PASS',evidence_sha256:sha(bytes)});
  await writeFile(join(dir,cid+'.evidence'),bytes);
 }
 const review=json({schema_version:1,review_id:'EL-AA-SYNTHETIC-E2E',document_id:id,source_sha256:sha(source),source_byte_length:source.length,public_sha256:sha(pdf),public_byte_length:pdf.length,metadata_sha256:sha(meta),policy_sha256:policy,checks,verdict:blocked?'BLOCKED':'APPROVED'});
 for(const [name,b] of Object.entries({'source.pdf':source,'public-copy.pdf':pdf,'metadata.json':meta,'review.json':review}))await writeFile(join(dir,name),b);
 const count=async()=>Promise.all(['publications','native_document_metadata','native_filing_recipients'].map(async name=>(await db.prepare('SELECT COUNT(*) AS n FROM '+name).first()).n));
 const get=()=>mf.dispatchFetch('http://localhost'+path);
 const kp=[generateKeyPairSync('ed25519'),generateKeyPairSync('ed25519')];
 const now=Date.parse('2026-12-12T12:00:00Z');
 const intake={id:'12345678-1234-1234-1234-123456789012',state:'approved',version:0,sha256:sha(source),scan_receipt_sha256:scan,created_by:'synthetic-editor',metadata_reviewer:'synthetic-metadata',privacy_reviewer:'synthetic-privacy',approved_by:'synthetic-publisher',metadata_complete:true,public_copy_reviewed:true,content_approved:true};
 const p={schema_version:1,scope:'staging-approved-copy',intake_id:intake.id,intake_version:0,source_sha256:sha(source),scan_receipt_sha256:scan,policy_sha256:policy,id,url_path:path,sha256:sha(pdf),byte_length:pdf.length,timeline_date:'2026-12-12',title_cs:'Synthetic CS',title_en:'Synthetic EN',text_review_complete:true,visual_review_complete:true,provenance_review_complete:true,privacy_review_complete:true,issued_at:'2026-12-12T11:55:00Z',expires_at:'2026-12-12T13:00:00Z'};
 const keys=new Map([['privacy',{enabled:true,actor:intake.privacy_reviewer,role:'privacy_reviewer',publicKey:kp[0].publicKey.export({type:'spki',format:'pem'})}],['publisher',{enabled:true,actor:intake.approved_by,role:'publisher',publicKey:kp[1].publicKey.export({type:'spki',format:'pem'})}]]);
 const receipt={payload:p,signatures:kp.map((k,i)=>({key_id:i?'publisher':'privacy',signature:sign(null,receiptSigningBytes(p),k.privateKey).toString('base64url')}))};
 const check=()=>verifyApprovedCopy({receipt,publicBytes:pdf,trustedKeys:keys,intake,expectedPolicySha:policy,now});
 const commitInput={verifiedPublication:check(),receiptPayload:p,metadata,reviewReportSha:sha(review),derivativeScanReceiptSha:derivative};
 const expected=createSyntheticReleaseCommitment(commitInput);
 const signatures=kp.map(k=>sign(null,expected.bytes,k.privateKey));
 async function rehearse(fault){
  const start=performance.now(),timings={};
  const handoff=await inspectLocalReviewDirectory(dir,policy);
  assert.equal(handoff.publication_authorized,false);
  assert.equal(handoff.reported_verdict,'APPROVED','Synthetic review blocked');
  assert.equal(handoff.report_sha256,sha(review));
  assert.equal(handoff.metadata_sha256,sha(meta));
  assert.equal(handoff.public_sha256,sha(pdf));
  timings.handoff_ms=performance.now()-start;
  const d=check();
  const actual=createSyntheticReleaseCommitment({...commitInput,verifiedPublication:d,metadata:fault==='metadata'?{...metadata,reference:'changed'}:metadata});
  assert.equal(actual.publication_authorized,false);
  assert.ok(kp.every((k,i)=>verify(null,actual.bytes,k.publicKey,signatures[i])),'Synthetic commitment mismatch');
  timings.signature_ms=performance.now()-start-timings.handoff_ms;
  // Only test-local resources and fixed synthetic values are used below.
  assert.equal((await get()).status,404);
  await r2.put(key,pdf);
  assert.equal(sha(Buffer.from(await (await r2.get(key)).arrayBuffer())),d.sha256);
  assert.equal((await get()).status,404);
  const a=db.prepare('INSERT INTO publications(id,url_path,object_key,sha256,byte_length,timeline_date,title_cs,title_en,approval_ref,published_at) VALUES (?,?,?,?,?,?,?,?,?,?)').bind(id,path,key,d.sha256,d.byte_length,d.timeline_date,d.title_cs,d.title_en,'test-only-no-authorization','2026-12-12T12:00:00Z');
  const b=db.prepare('INSERT INTO native_document_metadata(document_id,public_sha256,document_type,submission_side,institution_id,reference,archive_number) VALUES (?,?,?,?,?,?,?)').bind(id,d.sha256,metadata.document_type,metadata.submission_side,metadata.institution_id,metadata.reference,metadata.archive_number);
  const c=db.prepare('INSERT INTO native_filing_recipients(document_id,recipient_id,recipient_order,recipient_cs,recipient_en,role,reference) VALUES (?,?,?,?,?,?,?)').bind(id,'CZ-TEST',0,'Test CS','Test EN',fault==='recipient'?'invalid':'primary','Synthetic only');
  await db.batch([a,b,c]);
  const response=await get();assert.equal(response.status,200);assert.equal(sha(Buffer.from(await response.arrayBuffer())),d.sha256);
  assert.deepEqual(await count(),[1,1,1]);
  return {...timings,total_ms:performance.now()-start,scope:'synthetic-local-only',publication_authorized:false};
 }
 return {dir,count,get,r2,rehearse};
}
test('fixed synthetic review, signature commitment, atomic batch and readback end-to-end',async t=>{
 const f=await fixture(t);const result=await f.rehearse();assert.equal(result.publication_authorized,false);console.log('LOCAL_E2E '+JSON.stringify(result));
});
test('blocked review leaves no local object or DB rows',async t=>{
 const f=await fixture(t,true);await assert.rejects(()=>f.rehearse());assert.deepEqual(await f.count(),[0,0,0]);assert.equal(await f.r2.head(key),null);
});
test('changed commitment leaves no local object or DB rows',async t=>{
 const f=await fixture(t);await assert.rejects(()=>f.rehearse('metadata'));assert.deepEqual(await f.count(),[0,0,0]);assert.equal(await f.r2.head(key),null);
});
test('recipient error rolls back local rows and leaves object undiscoverable',async t=>{
 const f=await fixture(t);await assert.rejects(()=>f.rehearse('recipient'));assert.deepEqual(await f.count(),[0,0,0]);assert.equal((await f.get()).status,404);assert.ok(await f.r2.head(key));
});
