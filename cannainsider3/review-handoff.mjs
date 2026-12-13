// Read-only handoff contract. Reports are untrusted claims, never publication authority.
// No credentials, scanner bypass, filesystem paths, network or production writes.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const hash=/^[a-f0-9]{64}$/;
export const CHECK_IDS=Object.freeze(Array.from({length:14},(_,i)=>'AA-'+String(i+1).padStart(2,'0')));
const digest=b=>createHash('sha256').update(b).digest('hex');
function exact(o,fields){assert.ok(o&&typeof o==='object'&&!Array.isArray(o),'Object required');assert.deepEqual(Object.keys(o).sort(),[...fields].sort(),'Unexpected fields');}
function sha(s){assert.equal(typeof s,'string');assert.match(s,hash);}
function pdf(b){assert.ok(Buffer.isBuffer(b)&&b.length>5&&b.length<=20*1024*1024,'Invalid PDF buffer size');assert.equal(b.subarray(0,5).toString(),'%PDF-');}
function json(b){assert.ok(Buffer.isBuffer(b)&&b.length>0&&b.length<=128*1024,'Invalid JSON buffer size');return JSON.parse(b.toString('utf8'));}
export function inspectReviewHandoff({reportBytes,metadataBytes,sourceBytes,publicBytes,expectedPolicySha}){
  sha(expectedPolicySha);pdf(sourceBytes);pdf(publicBytes);
  const r=json(reportBytes),m=json(metadataBytes);
  exact(r,['schema_version','review_id','document_id','source_sha256','source_byte_length','public_sha256','public_byte_length','metadata_sha256','policy_sha256','checks','verdict']);
  assert.equal(r.schema_version,1);
  assert.match(r.review_id,/^EL-AA-[A-Z0-9-]{1,100}$/);
  assert.match(r.document_id,/^doc-[a-z0-9-]{1,160}$/);
  for(const k of ['source_sha256','public_sha256','metadata_sha256','policy_sha256'])sha(r[k]);
  assert.equal(r.source_sha256,digest(sourceBytes),'Source changed');
  assert.equal(r.public_sha256,digest(publicBytes),'Public copy changed');
  assert.equal(r.source_byte_length,sourceBytes.length);
  assert.equal(r.public_byte_length,publicBytes.length);
  assert.equal(r.metadata_sha256,digest(metadataBytes),'Metadata changed');
  assert.equal(r.policy_sha256,expectedPolicySha,'Policy changed');
  assert.equal(m.document_id,r.document_id,'Metadata identity mismatch');
  assert.equal(m.public_sha256,r.public_sha256,'Metadata PDF mismatch');
  assert.ok(Array.isArray(r.checks)&&r.checks.length===CHECK_IDS.length,'Incomplete review');
  const seen=new Set(),pending=[],failed=[];
  for(const c of r.checks){
    exact(c,['id','status','evidence_sha256']);
    assert.ok(CHECK_IDS.includes(c.id)&&!seen.has(c.id),'Unknown or duplicate check');
    seen.add(c.id);
    assert.ok(['PASS','BLOCKED','FAIL'].includes(c.status),'Unknown check status');
    if(c.status==='PASS')sha(c.evidence_sha256);
    else {assert.equal(c.evidence_sha256,null);(c.status==='FAIL'?failed:pending).push(c.id);}
  }
  const verdict=failed.length?'REJECTED':pending.length?'BLOCKED':'APPROVED';
  assert.equal(r.verdict,verdict,'Inconsistent report verdict');
  return Object.freeze({scope:'review-handoff-only',review_id:r.review_id,document_id:r.document_id,public_sha256:r.public_sha256,metadata_sha256:r.metadata_sha256,report_sha256:digest(reportBytes),reported_verdict:verdict,blocked_checks:Object.freeze(pending.sort()),failed_checks:Object.freeze(failed.sort()),next_step:verdict==='APPROVED'?'independent_authenticated_authorization_required':'return_to_review',publication_authorized:false});
}
