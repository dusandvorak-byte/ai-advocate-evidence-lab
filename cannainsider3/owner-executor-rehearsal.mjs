// Local rehearsal only. No Cloudflare, HTTP, secrets, identity provider or real publication.
// Reuses the existing handoff and signed owner assertion verifier without upgrading
// reported review evidence to independently authenticated evidence.
import {createHash,randomBytes} from 'node:crypto';
import {DatabaseSync} from 'node:sqlite';
import {readFileSync} from 'node:fs';
import {inspectOwnerAssertion} from './owner-release-assertion.mjs';
import {inspectReviewHandoff,CHECK_IDS} from './review-handoff.mjs';

const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,code)=>{if(!v)throw new Error(code);};
const decode=b=>JSON.parse(b.toString('utf8'));
const schema=readFileSync(new URL('./owner-ledger-rehearsal.sql',import.meta.url),'utf8');

export function createOwnerExecutorRehearsal({trust,clock=Date.now}){
 // Explicit isolation: only ephemeral SQLite and synthetic issuer/document IDs.
 check(trust?.issuer==='urn:synthetic:issuer'&&trust?.audience==='synthetic-private-executor','SYNTHETIC_TRUST_ONLY');
 const pinned=Object.freeze({...trust});
 const db=new DatabaseSync(':memory:');
 db.exec(schema);
 db.exec(`CREATE TABLE rehearsal_release_metadata (
 request_id TEXT PRIMARY KEY REFERENCES rehearsal_commit_markers(request_id),
 document_id TEXT NOT NULL, revision INTEGER NOT NULL, public_sha256 TEXT NOT NULL,
 metadata_sha256 TEXT NOT NULL, issue_date TEXT,
 UNIQUE(document_id,revision)
 ) STRICT;
 CREATE TRIGGER rehearsal_metadata_no_update BEFORE UPDATE ON rehearsal_release_metadata
 BEGIN SELECT RAISE(ABORT,'immutable metadata'); END;
 CREATE TRIGGER rehearsal_metadata_no_delete BEFORE DELETE ON rehearsal_release_metadata
 BEGIN SELECT RAISE(ABORT,'immutable metadata'); END;`);
 const tx=fn=>{db.exec('BEGIN IMMEDIATE');try{const result=fn();db.exec('COMMIT');return result;}catch(e){db.exec('ROLLBACK');throw e;}};
 const get=id=>db.prepare('SELECT * FROM rehearsal_owner_requests WHERE request_id=?').get(id);
 const verifyBundle=(b,nowMs)=>{
   const a=inspectOwnerAssertion({requestBytes:b.requestBytes,assertionBytes:b.assertionBytes,signature:b.signature,trust:pinned,nowMs});
   check(a.ownerAssertionValid&&!a.publicationAuthorized,'OWNER_ASSERTION_REQUIRED');
   const r=decode(b.requestBytes), assertion=decode(b.assertionBytes);
   check(r.document_id.startsWith('doc-test-only-'),'SYNTHETIC_DOCUMENT_ONLY');
   // The existing rehearsal remains synthetic and cannot grant publication.
   // For v2 bind both actual evidence inputs instead of a fictitious scan receipt.
   const version=pinned.contractVersion??1;
   const versionArtifacts=version===2?
     [['structure_evidence_sha256',b.structureEvidenceBytes],['privacy_evidence_sha256',b.privacyEvidenceBytes]]:
     [['scanner_receipt_sha256',b.scannerReceiptBytes]];
   for(const [field,bytes] of [['source_sha256',b.sourceBytes],['public_sha256',b.publicBytes],['metadata_sha256',b.metadataBytes],['review_sha256',b.reportBytes],...versionArtifacts])
     check(Buffer.isBuffer(bytes)&&sha(bytes)===r[field],'ARTIFACT_MISMATCH:'+field);
   check(b.sourceBytes.length===r.source_byte_length&&b.publicBytes.length===r.public_byte_length,'LENGTH_MISMATCH');
   // Do not change AA-01..14 semantics in the existing rehearsal or claim
   // independent evidence. These are synthetic inputs, not production checks.
   const handoff=inspectReviewHandoff({reportBytes:b.reportBytes,metadataBytes:b.metadataBytes,sourceBytes:b.sourceBytes,publicBytes:b.publicBytes,expectedPolicySha:pinned.policySha256});
   check(handoff.document_id===r.document_id&&handoff.reported_verdict==='APPROVED','REVIEW_NOT_READY');
   const report=decode(b.reportBytes), m=decode(b.metadataBytes);
   check(b.evidence instanceof Map&&b.evidence.size===CHECK_IDS.length,'EVIDENCE_MISSING');
   for(const c of report.checks){
     const bytes=b.evidence.get(c.id);
     check(Buffer.isBuffer(bytes)&&bytes.length>0&&bytes.length<=2*1024*1024&&sha(bytes)===c.evidence_sha256,'EVIDENCE_MISMATCH:'+c.id);
   }
   check(m.revision===r.revision&&m.source_sha256===r.source_sha256,'METADATA_REVISION_MISMATCH');
   check(m.issue_date===null||(typeof m.issue_date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(m.issue_date)&&Number.isFinite(Date.parse(m.issue_date+'T00:00:00Z'))&&new Date(m.issue_date+'T00:00:00Z').toISOString().slice(0,10)===m.issue_date),'INVALID_ISSUE_DATE');
   return {r,m,hash:a.requestSha256,expires:Math.min(Date.parse(r.expires_at),Date.parse(assertion.expires_at))};
 };
 const fenceFor=(token,b)=>sha(Buffer.concat([Buffer.from('owner-rehearsal-fence/v1\0'),Buffer.from(token,'hex'),b.assertionBytes,b.signature]));
 const reserve=b=>tx(()=>{
   const now=clock(),v=verifyBundle(b,now),r=v.r;
   const token=randomBytes(32).toString('hex'),fence=fenceFor(token,b);
   db.prepare('INSERT INTO rehearsal_owner_requests(request_id,request_sha256,document_id,revision,expires_ms,created_ms,updated_ms) VALUES(?,?,?,?,?,?,?)').run(r.request_id,v.hash,r.document_id,r.revision,v.expires,now,now);
   const n=db.prepare("UPDATE rehearsal_owner_requests SET state='reserved',fence=?,updated_ms=? WHERE request_id=? AND state='pending' AND expires_ms>?").run(fence,now,r.request_id,now).changes;
   check(n===1,'RESERVATION_FAILED');
   return Object.freeze({requestId:r.request_id,token,scope:'local-rehearsal-only',publicationAuthorized:false});
 });
 const revoke=id=>tx(()=>db.prepare("UPDATE rehearsal_owner_requests SET state='revoked',updated_ms=? WHERE request_id=? AND state IN ('pending','reserved')").run(clock(),id).changes===1);
 const commit=(b,reservation)=>tx(()=>{
   // Recheck exact signature, time, all artifact/evidence hashes and fence at the
   // local transaction boundary, not just during reservation.
   const now=clock(),v=verifyBundle(b,now),r=v.r;
   check(reservation?.requestId===r.request_id&&typeof reservation.token==='string'&&/^[a-f0-9]{64}$/.test(reservation.token),'RESERVATION_MISMATCH');
   const fence=fenceFor(reservation.token,b),row=get(r.request_id);
   check(row&&row.state==='reserved'&&row.request_sha256===v.hash&&row.fence===fence,'NOT_RESERVED');
   const previous=db.prepare('SELECT revision,public_sha256 FROM rehearsal_release_metadata WHERE document_id=? ORDER BY revision DESC LIMIT 1').get(r.document_id);
   check(r.operation==='create'?!previous:previous&&previous.revision===r.expected_previous_revision&&previous.public_sha256===r.expected_previous_public_sha256,'PREVIOUS_REVISION_MISMATCH');
   const n=db.prepare("UPDATE rehearsal_owner_requests SET state='consumed',updated_ms=? WHERE request_id=? AND request_sha256=? AND fence=? AND state='reserved' AND expires_ms>?").run(now,r.request_id,v.hash,fence,now).changes;
   check(n===1,'CONSUMPTION_FAILED');
   db.prepare('INSERT INTO rehearsal_commit_markers VALUES(?,?,?)').run(r.request_id,fence,now);
   db.prepare('INSERT INTO rehearsal_release_metadata VALUES(?,?,?,?,?,?)').run(r.request_id,r.document_id,r.revision,r.public_sha256,r.metadata_sha256,v.m.issue_date);
   return Object.freeze({scope:'local-rehearsal-only',requestId:r.request_id,localCommit:true,independentEvidenceVerified:false,scannerVerified:false,publicationAuthorized:false});
 });
 const status=id=>{
   const row=get(id);
   return row?Object.freeze({state:row.state,localCommit:!!db.prepare('SELECT 1 FROM rehearsal_commit_markers WHERE request_id=?').get(id),publicationAuthorized:false}):null;
 };
 return Object.freeze({reserve,revoke,commit,status,close:()=>db.close()});
}
