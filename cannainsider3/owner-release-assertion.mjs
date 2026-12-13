// Standalone candidate verifier for draft #380. NO I/O, no keys issued,
// no review/scan verification, no publication authorization or runtime wiring.
import { createHash, createPublicKey, verify } from 'node:crypto';
import { TextDecoder } from 'node:util';

const requestFields = [
 'schema_version','environment','action','request_id','document_id','revision',
 'source_sha256','source_byte_length','public_sha256','public_byte_length',
 'metadata_sha256','policy_sha256','review_sha256','scanner_receipt_sha256',
 'operation','expected_previous_revision','expected_previous_public_sha256',
 'issued_at','expires_at'
];
// Proposed v2 explicitly records unperformed checks; never treats them as verified.
// The version must be selected by pinned service policy, not by the request.
const requestFieldsV2 = requestFields.filter(k=>k!=='scanner_receipt_sha256').concat([
 'structure_evidence_sha256','privacy_evidence_sha256','review_mode','malware_scan_status'
]);
const assertionFields = [
 'schema_version','environment','request_sha256','request_id','subject',
 'issuer','audience','key_id','assurance','decision','approved_at','expires_at'
];
const sha = x => createHash('sha256').update(x).digest('hex');
const digest = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x);
const positive = x => Number.isSafeInteger(x) && x > 0;
const require = (condition, code) => { if (!condition) throw new Error(code); };
const time = x => {
 require(typeof x === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(x),'INVALID_TIME');
 const n = Date.parse(x);
 require(Number.isFinite(n) && new Date(n).toISOString().replace('.000Z','Z') === x,'INVALID_TIME');
 return n;
};
// Flat objects only. Require sorted-key canonical encoding; exact comparison
// rejects duplicate keys, alternate escapes, extra whitespace, invalid UTF-8,
// unknown fields and noncanonical number representations before hashing.
function parse(bytes, fields) {
 require(Buffer.isBuffer(bytes) && bytes.length > 0 && bytes.length <= 16384,'INVALID_BYTES');
 const raw = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);
 const v = JSON.parse(raw);
 require(v && Object.getPrototypeOf(v) === Object.prototype,'INVALID_OBJECT');
 const keys = Object.keys(v).sort();
 require(JSON.stringify(keys) === JSON.stringify([...fields].sort()),'INVALID_FIELDS');
 require(keys.every(k => v[k] === null || ['string','number'].includes(typeof v[k])),'INVALID_VALUE');
 require(raw === JSON.stringify(Object.fromEntries(keys.map(k => [k,v[k]]))),'NONCANONICAL_JSON');
 return v;
}
const domain = version => Buffer.from('CannaInsider/FastPublish/owner-assertion/v'+version+'\0','utf8');

/**
 * Verify only request shape, exact digest binding and one signed owner assertion.
 * Trusted config must be supplied by a future private service, never from request.
 * nowMs is a trusted service clock input. Replay/revocation and independently
 * authenticated review/scanner evidence are deliberately NOT provided here.
 */
export function inspectOwnerAssertion({requestBytes, assertionBytes, signature, trust, nowMs}) {
 require(Number.isSafeInteger(nowMs) && nowMs > 0,'INVALID_CLOCK');
 require(trust && digest(trust.policySha256) && positive(trust.maxRequestLifetimeMs) &&
   positive(trust.maxPdfBytes) && positive(trust.maxAssertionLifetimeMs),'INVALID_TRUST');
 for (const k of ['issuer','audience','subject','keyId','requiredAssurance'])
   require(typeof trust[k] === 'string' && trust[k].length > 0,'INVALID_TRUST');
 const version = trust.contractVersion ?? 1;
 require(version===1 || version===2,'INVALID_CONTRACT_VERSION');
 const r = parse(requestBytes,version===2?requestFieldsV2:requestFields);
 require(r.schema_version === version && r.environment === 'production' && r.action === 'publish','INVALID_SCOPE');
 require(typeof r.request_id === 'string' && /^[a-f0-9]{32}$/.test(r.request_id),'INVALID_REQUEST_ID');
 require(typeof r.document_id === 'string' && /^doc-[a-z0-9][a-z0-9-]{0,127}$/.test(r.document_id) && positive(r.revision),'INVALID_DOCUMENT');
 for (const k of ['source_sha256','public_sha256','metadata_sha256','policy_sha256','review_sha256',...(version===1?['scanner_receipt_sha256']:['structure_evidence_sha256','privacy_evidence_sha256'])])
   require(digest(r[k]),'INVALID_DIGEST');
 if(version===2){
   require(r.review_mode==='owner-with-documented-privacy-checks','INVALID_REVIEW_MODE');
   require(r.malware_scan_status==='not-performed','INVALID_SCAN_STATUS');
 }
 require(r.policy_sha256 === trust.policySha256,'WRONG_POLICY');
 for (const k of ['source_byte_length','public_byte_length'])
   require(positive(r[k]) && r[k] <= trust.maxPdfBytes,'INVALID_LENGTH');
 if (r.operation === 'create')
   require(r.revision === 1 && r.expected_previous_revision === null && r.expected_previous_public_sha256 === null,'INVALID_CREATE');
 else if (r.operation === 'replace')
   require(positive(r.expected_previous_revision) && r.revision === r.expected_previous_revision+1 && digest(r.expected_previous_public_sha256),'INVALID_REPLACE');
 else throw new Error('INVALID_OPERATION');
 const issued = time(r.issued_at), expiry = time(r.expires_at);
 require(issued <= nowMs && nowMs < expiry && expiry-issued <= trust.maxRequestLifetimeMs,'REQUEST_TIME_WINDOW');
 const a = parse(assertionBytes,assertionFields);
 require(a.schema_version === version && a.environment === r.environment && a.decision === 'approve','INVALID_ASSERTION_SCOPE');
 require(a.request_sha256 === sha(requestBytes) && a.request_id === r.request_id,'REQUEST_BINDING');
 require(a.issuer === trust.issuer && a.audience === trust.audience && a.subject === trust.subject &&
   a.key_id === trust.keyId && a.assurance === trust.requiredAssurance,'IDENTITY_BINDING');
 const approved = time(a.approved_at), assertionExpiry = time(a.expires_at);
 require(issued <= approved && approved <= nowMs && nowMs < assertionExpiry &&
   assertionExpiry <= expiry && assertionExpiry-approved <= trust.maxAssertionLifetimeMs,'ASSERTION_TIME_WINDOW');
 const key = createPublicKey(trust.publicKeyPem);
 require(key.asymmetricKeyType === 'ed25519' && Buffer.isBuffer(signature) && signature.length === 64,'INVALID_SIGNATURE_FORMAT');
 require(verify(null,Buffer.concat([domain(version),assertionBytes]),key,signature),'BAD_SIGNATURE');
 return Object.freeze({scope:'draft-owner-assertion-only',contractVersion:version,requestSha256:sha(requestBytes),ownerAssertionValid:true,
   ...(version===2?{reviewMode:r.review_mode,malwareScanStatus:r.malware_scan_status,privacyEvidenceVerified:false,structureEvidenceVerified:false}:{}),
   independentEvidenceVerified:false,scannerVerified:false,revocationVerified:false,replayProtectionVerified:false,
   publicationAuthorized:false});
}
