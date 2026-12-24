import {readFile, readdir} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {join, basename, relative} from 'node:path';
import {pathToFileURL} from 'node:url';

const id = 'doc-cz-dd-2026-11-23-os-praha4-10-c-69-2026-ct-doplneni';
const approved = '13762205a406156e15e488c3936523facd10ee55f24c5c7fa908f924440a7aa8';
const sourceOriginal = 'fed3669ffdef7f3fdd6be4a79dd330eb6b1ac34851342e630685e7cd4df860ad';
const pdf = 'documents/2026-11-23/2026-11-23-os-praha4-10-c-69-2026-ct-doplneni.pdf';
const size = 1306798;
const candidate = 'c5939f8db8e6acdc91a91e1c707414420ca063b1c39b466588844accc09d2f84';
const candidateSize = 1508981;
const decision = 'https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-7683876983';
const reviewEvidence = 'https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293#issuecomment-7684099900';
const reviewDigest = '63429f4d9da8ed98e946d0686fb271cacc6729e1f25ed15315c5312394451f76';
const reviewPath = '.release/pending/ct-pilot-context-review-attestation.json';
const policyDigest = 'fda64aabb78e1d1b29cda70bd7fc9e9cd15c98b8b78f1b5d796c900cb0232f18';
const archive = '3384f9ea02b4f061629af22329368e40ddf58689';
const reason = 'technical_privacy_hold_2026-11-24_pending_reapproval';
const status = 'APPROVED_BINARY_HELD_PRIVACY_REPROCESSING_REQUIRED';
const receiptPath = '.release/pending/ct-pilot-2026-11-23.json';
const supplementPath = 'project-memory/documents-2026-supplement-2026-11-23-ct-pilot.json';
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const fail = message => { throw new Error('CT PILOT HOLD: ' + message); };
const readJson = async path => JSON.parse(await readFile(path,'utf8'));

// Separate, explicitly fail-closed safety hold. The exact prior approval is
// NOT transferred to newly hardened bytes. No held document or copy may appear
// in either final tree, including under a renamed path.
export async function verifyHeldCtPublicRoot(root, pins = {id, pdf, approved, sourceOriginal, size, candidate, candidateSize}) {
  const markers = [pins.id, basename(pins.pdf), pins.approved, pins.sourceOriginal].map(s => Buffer.from(s));
  async function scan(dir) {
    for (const entry of await readdir(dir, {withFileTypes:true})) {
      const path = join(dir,entry.name);
      if (entry.name.includes(pins.id) || entry.name.includes(basename(pins.pdf))) fail('held path leaked');
      if (entry.isDirectory()) { await scan(path); continue; }
      if (!entry.isFile()) fail('non-regular entry in publication tree');
      const bytes = await readFile(path);
      if (bytes.length === pins.size && digest(bytes) === pins.approved) fail('held approved binary leaked');
      if (pins.candidate && bytes.length === pins.candidateSize && digest(bytes) === pins.candidate) fail('held new candidate binary leaked');
      if (markers.some(marker => bytes.includes(marker))) fail('held identifier, path or digest leaked');
      if (bytes.subarray(0,5).toString() === '%PDF-' && digest(bytes) === pins.sourceOriginal) fail('held source binary leaked');
    }
  }
  await scan(root);
}

// An authorized transition does not remove the old-source/old-copy guard.
export async function verifyReleasedCtPublicRoot(root, pins, staged = false) {
  const paths = new Set(staged ? [pins.pdf, 'web/'+pins.pdf] : [pins.pdf]);
  const seen = new Set();
  async function scan(dir) {
    for (const entry of await readdir(dir,{withFileTypes:true})) {
      const file = join(dir,entry.name);
      const rel = relative(root,file).replaceAll('\\\\','/');
      if (entry.isDirectory()) { await scan(file); continue; }
      if (!entry.isFile()) fail('non-regular entry in exact release tree');
      const bytes = await readFile(file);
      if (paths.has(rel)) {
        if (bytes.length !== pins.candidateSize || digest(bytes) !== pins.candidate)
          fail('approved exact v2 bytes differ');
        seen.add(rel);
      } else if (bytes.length === pins.candidateSize && digest(bytes) === pins.candidate) {
        fail('approved v2 binary at unapproved path');
      }
      if (entry.name === basename(pins.pdf) && !paths.has(rel)) fail('unapproved CT path');
      if (bytes.subarray(0,5).toString() === '%PDF-') {
        const sha = digest(bytes);
        if (sha === pins.approved || sha === pins.sourceOriginal) fail('old held binary leaked');
      }
    }
  }
  await scan(root);
  if (seen.size !== paths.size) fail('missing exact v2 PDF or compatibility mirror');
}

async function verifyReleasedReceipt(receipt,args) {
  const contract = await readJson('project-memory/private-redaction-policy-v2-contract.json');
  const scope = contract.scope || {};
  if (contract.status !== 'binding_private_intake_and_exact_public_audit' ||
      contract.production_audit_scope_enabled !== true ||
      contract.production_release_authorized !== false ||
      scope.document_id !== id || scope.public_candidate_sha256 !== candidate ||
      scope.size_bytes !== candidateSize || scope.page_count !== 10 ||
      scope.public_path !== pdf || scope.source_original_sha256 !== sourceOriginal ||
      scope.final_owner_decision_reference !== decision || scope.review_evidence_reference !== reviewEvidence ||
      scope.private_review_receipt_sha256 !== reviewDigest || scope.context_review_attestation_path !== reviewPath ||
      contract.approved_file_sha256 !== policyDigest ||
      receipt.status !== 'APPROVED_EXACT_SCOPED_V2_RELEASE' ||
      receipt.document_id !== id || receipt.source_original_sha256 !== sourceOriginal ||
      receipt.public_sha256 !== candidate || receipt.public_size_bytes !== candidateSize ||
      receipt.page_count !== 10 || receipt.policy_revision !== 2 ||
      receipt.approval_receipt !== decision || receipt.review_evidence_reference !== reviewEvidence ||
      receipt.private_review_receipt_sha256 !== reviewDigest ||
      receipt.proposed_public_path !== pdf || receipt.staged_pdf_path !== 'web/'+pdf ||
      receipt.archived_approved_commit !== archive || receipt.archived_approved_path !== 'web/'+pdf)
    fail('exact release receipt or scoped policy mismatch');
  const review = await readJson(reviewPath);
  const expectedReview = {
    schema:'evidence-lab-exact-context-review-attestation-v1',
    document_id:id,candidate_sha256:candidate,candidate_size_bytes:candidateSize,page_count:10,
    policy_revision:2,policy_file_sha256:policyDigest,private_review_receipt_sha256:reviewDigest,
    review_evidence_reference:reviewEvidence,owner_decision_reference:decision,
    context_review_completed:true,reviewer_type:'assistant_document_specific_contextual_review',
    prior_third_party_redactions_retained:true,additional_redaction_required_not_observed:true,
    local_hmac_authentication_performed:false,independent_human_review_claimed:false,
    production_audit_required:true,publication_authorized:false,published:false
  };
  if (Object.entries(expectedReview).some(([key,value])=>review[key]!==value) ||
      JSON.stringify(review.native_text_pages_reviewed)!==JSON.stringify([1,2,3,4,5,6,7,8,9]) ||
      JSON.stringify(review.image_pages_reviewed)!==JSON.stringify([7,8,9,10]))
    fail('separate completed private contextual review missing or changed');
  const registries = args.length ? ['release-site/data/documents-2026.json','release-site/web/data/documents-2026.json']
    : ['project-memory/documents-2026.json','web/data/documents-2026.json'];
  for (const path of [supplementPath,...registries]) {
    const registry = await readJson(path);
    const matches = registry.documents.filter(d=>d.id===id);
    const item = matches[0];
    if (matches.length!==1 || item.release_excluded===true ||
        item.issue_date!=='2026-11-23' || item.reference!=='10 C 69/2026' ||
        item.author_cs!=='Mgr. Dušan Dvořák' || item.author_en!=='Mgr. Dušan Dvořák' ||
        item.public?.pdf!==pdf || item.public?.sha256!==candidate ||
        item.public?.source_original_sha256!==sourceOriginal ||
        item.public?.source_public_size_bytes!==candidateSize ||
        item.public?.approval_receipt!==decision)
      fail('exact v2 registry record differs');
  }
  await verifyReleasedCtPublicRoot(args.length?'release-site':'web',
    {id,pdf,approved,sourceOriginal,candidate,candidateSize},Boolean(args.length));
  console.log('CT_EXACT_V2_APPROVED_BYTES_PRESERVED_IN_FINAL_TREE');
}

async function main() {
  const args = process.argv.slice(2);
  if (args.length > 1 || (args.length && args[0] !== '--staged')) fail('unknown verification mode');
  const receipt = await readJson(receiptPath);
  const archived = execFileSync('git',['show',archive+':web/'+pdf],{maxBuffer:16*1024*1024});
  if (archived.length !== size || digest(archived) !== approved) fail('archived exact approval differs');
  if (receipt.publish === true) {
    await verifyReleasedReceipt(receipt,args);
    return;
  }
  if (receipt.document_id !== id || receipt.public_sha256 !== approved ||
      receipt.source_original_sha256 !== sourceOriginal || receipt.public_size_bytes !== size ||
      receipt.page_count !== 10 || receipt.publish !== false || receipt.status !== status ||
      receipt.proposed_public_path !== pdf || receipt.staged_pdf_path !== null ||
      receipt.archived_approved_commit !== archive || receipt.archived_approved_path !== 'web/'+pdf ||
      receipt.hold_reason !== reason) fail('exact approval or hold receipt differs');
  const batch = await readJson(supplementPath);
  const held = batch.documents.filter(d => d.id === id);
  if (held.length !== 1 || held[0].release_excluded !== true ||
      held[0].release_exclusion_reason !== reason || held[0].public?.pdf !== null ||
      held[0].public?.sha256 !== null || held[0].public?.approved_prior_public_sha256 !== approved)
    fail('source record is not explicitly held');
  const registries = args.length ? ['release-site/data/documents-2026.json','release-site/web/data/documents-2026.json']
    : ['project-memory/documents-2026.json','web/data/documents-2026.json'];
  for (const path of registries) {
    const registry = await readJson(path);
    if (!Array.isArray(registry.documents) || registry.documents.some(d => d.id === id)) fail('held record leaked into registry');
  }
  await verifyHeldCtPublicRoot(args.length ? 'release-site' : 'web');
  console.log('CT_PILOT_HELD_EXACT_APPROVAL_PRESERVED_AND_ABSENT '+(args.length?'staged tree':'terminal build'));
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) await main();
