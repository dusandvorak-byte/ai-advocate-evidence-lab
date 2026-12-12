// Test-only commitment for the exact publication metadata. No signing key,
// authorization issuer, cloud binding or publication operation.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {validateReleaseMetadata} from './production-readback.mjs';
import {receiptSigningBytes} from './approved-copy-receipt.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const hash=/^[a-f0-9]{64}$/;
const fields=['submission_side','document_type','institution_id','reference','issue_date','archive_number','recipients'];
const recipientFields=['recipient_id','recipient_order','recipient_cs','recipient_en','role','reference'];
function exact(o,k){assert.ok(o&&typeof o==='object'&&!Array.isArray(o));assert.deepEqual(Object.keys(o).sort(),[...k].sort());}
function pick(o,k){return Object.fromEntries(k.map(x=>[x,o[x]]));}
function date(s){assert.match(s,/^\d{4}-\d{2}-\d{2}$/);const t=new Date(s+'T00:00:00Z');assert.ok(Number.isFinite(t.getTime()));assert.equal(t.toISOString().slice(0,10),s);}
export function createSyntheticReleaseCommitment({verifiedPublication,receiptPayload,metadata,reviewReportSha,derivativeScanReceiptSha}){
 assert.equal(receiptPayload.scope,'staging-approved-copy');
 // This is a commitment over an already verified publication, not verification of the receipt.
 const d=verifiedPublication;
 assert.match(d.id,/^doc-test-only(?:-[a-z0-9-]+)?$/);
 for(const k of ['id','url_path','sha256','byte_length','timeline_date','title_cs','title_en'])assert.equal(d[k],receiptPayload[k]);
 const originalScanReceiptSha=receiptPayload.scan_receipt_sha256;
 for(const x of [reviewReportSha,derivativeScanReceiptSha,originalScanReceiptSha])assert.match(x,hash);
 exact(metadata,fields);
 validateReleaseMetadata(d,metadata);
 date(d.timeline_date);
 if(metadata.issue_date!==null)date(metadata.issue_date);
 assert.ok(metadata.recipients.length<=100);
 for(const r of metadata.recipients)exact(r,recipientFields);
 const normalized={...pick(metadata,fields),recipients:metadata.recipients.map(r=>pick(r,recipientFields))};
 const envelope={schema_version:1,scope:'synthetic-release-commitment-only',receipt_payload_sha256:sha(receiptSigningBytes(receiptPayload)),review_report_sha256:reviewReportSha,original_scan_receipt_sha256:originalScanReceiptSha,derivative_scan_receipt_sha256:derivativeScanReceiptSha,metadata:normalized};
 const bytes=Buffer.from('EvidenceLab/test-only/release-commitment/v1\n'+JSON.stringify(envelope),'utf8');
 return Object.freeze({bytes,sha256:sha(bytes),publication_authorized:false});
}
