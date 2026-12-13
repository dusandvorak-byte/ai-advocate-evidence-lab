// Baseline evidence v1: binds all staged bytes to a successful sliced audit.
// NOT an authorization, signature or permission to reuse privacy decisions.
// Consume only with authenticated GitHub run/artifact metadata; local JSON
// alone cannot establish trust. Existing final audit remains mandatory.
import { createHash } from 'node:crypto';
import { open, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { inventory, treeDigest, verifyMirroredPdfs } from './plan-incremental-release.mjs';

const sha = /^[a-f0-9]{40}$/;
const hash = /^[a-f0-9]{64}$/;
const positive = /^[1-9][0-9]*$/;
const repo = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
const workflow = '.github/workflows/trusted-pdf-shard-diagnostic.yml';
const digest = b => createHash('sha256').update(b).digest('hex');
function insist(ok, message) { if (!ok) throw Error(message); }

async function pdfCandidates(root, files) {
  const pdfs = new Map();
  for (const [rel,value] of files) {
    if (/\.pdf$/i.test(rel)) { pdfs.set(rel,value); continue; }
    const fd = await open(path.join(root,rel),'r');
    try {
      const buf=Buffer.alloc(1024);
      const {bytesRead}=await fd.read(buf,0,buf.length,0);
      if (buf.subarray(0,bytesRead).includes(Buffer.from('%PDF-'))) pdfs.set(rel,value);
    } finally { await fd.close(); }
  }
  return pdfs;
}

// An index is a compact comparison aid, never a clearance or release token.
function canonical(value) {
  if (Array.isArray(value)) return value.map(canonical);
  if (value !== null && typeof value === 'object')
    return Object.fromEntries(Object.keys(value).sort().map(k => [k, canonical(value[k])]));
  return value;
}
const rowDigest = value => digest(JSON.stringify(canonical(value)));

export function createRegistryIndex({registry, report, baseline}) {
  insist(Array.isArray(registry?.documents), 'Missing registry documents');
  const auditRows = new Map();
  for (const row of report.all_final_web_pdfs) {
    insist(!auditRows.has(row.published_path), 'Duplicate audit path');
    auditRows.set(row.published_path,row);
  }
  const ids = new Set(), rows = [];
  for (const record of registry.documents) {
    const id = record?.id;
    insist(typeof id === 'string' && id.length > 0 && !ids.has(id), 'Missing or duplicate registry ID');
    ids.add(id);
    const pdf = record.public?.pdf ?? null;
    insist(pdf === null || (typeof pdf === 'string' && pdf.length > 0 &&
      pdf.startsWith('documents/') && !/[\x00-\x20\\?#%]/.test(pdf) &&
      pdf.split('/').every(part => part && part !== '.' && part !== '..')),
      'Unsafe registry PDF path');
    const declared = hash.test(record.public?.sha256 || '') ? record.public.sha256 : null;
    const audited = pdf === null ? null : auditRows.get(pdf);
    const mirror = pdf === null ? null : auditRows.get('web/'+pdf);
    const bound = Boolean(audited && mirror && hash.test(audited.sha256 || '') &&
      mirror.sha256 === audited.sha256 &&
      audited.registry_ids?.includes(id) && mirror.registry_ids?.includes(id) &&
      [audited,mirror].every(a => a.checks && Object.keys(a.checks).length &&
        Object.values(a.checks).every(v=>v===true)));
    const status = pdf === null ? 'NO_PDF' : !bound ? 'AUDIT_BINDING_MISSING' :
      !declared ? 'REGISTRY_HASH_MISSING' : declared !== audited.sha256 ?
      'REGISTRY_HASH_DIFFERS' : 'AUDITED_DIGEST_MATCH';
    rows.push({id,pdf_path:pdf,metadata_sha256:rowDigest(record),
      registry_pdf_sha256:declared,audited_pdf_sha256:bound ? audited.sha256 : null,
      technical_status:status,privacy_reuse_granted:false});
  }
  rows.sort((a,b)=>a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  return {schema:1,scope:'registry-comparison-only',source_commit:baseline.source_commit,
    report_sha256:baseline.report_sha256,tree_sha256:baseline.tree_sha256,
    run_id:baseline.run_id,run_attempt:baseline.run_attempt,
    count:rows.length,rows_sha256:rowDigest(rows),rows,
    authorization_granted:false,privacy_reuse_granted:false};
}

async function registryIndexFromStage(root,files,report,baseline) {
  const paths=['data/documents-2026.json','web/data/documents-2026.json'];
  const bytes=await Promise.all(paths.map(rel=>readFile(path.join(root,rel))));
  insist(bytes.every((b,i)=>digest(b)===files.get(paths[i])) &&
    bytes[0].equals(bytes[1]),'Registry stage bytes/mirror mismatch');
  return createRegistryIndex({registry:JSON.parse(bytes[0]),report,baseline});
}

export async function createBaselineEvidence({root, reportPath, source, repository, runId, attempt, includeRegistryIndex=false}) {
  insist(sha.test(source||'') && repo.test(repository||'') &&
    positive.test(String(runId)) && positive.test(String(attempt)), 'Invalid expected run identity');
  const raw = await readFile(reportPath);
  const report = JSON.parse(raw);
  insist(report.schema_version === '1.1-sliced' && report.checkout_commit === source &&
    report.github_event_sha === source && report.expected_pr_head_commit === source &&
    report.base_is_ancestor === true, 'Audit source/lineage mismatch');
  insist(report.summary?.hard_failure_count === 0 && Array.isArray(report.summary.hard_failures) &&
    report.summary.hard_failures.length === 0 &&
    report.registry_web_stage_reconciliation?.staged_set_exact_match === true &&
    report.registry_web_stage_reconciliation?.id69_absent_from_final_release_state === true &&
    report.privacy_hardening?.hard_failure_count === 0 &&
    Array.isArray(report.privacy_hardening.hard_failures) && !report.privacy_hardening.hard_failures.length,
    'Audit not clean');
  const files=await inventory(root);
  verifyMirroredPdfs(files);
  for(const rel of ['.source-commit','web/.source-commit']) {
    insist(files.has(rel) && (await readFile(path.join(root,rel),'utf8')).trim() === source,'Stage source mismatch');
  }
  for(const rel of ['.nojekyll','web/.nojekyll']) insist(files.has(rel),'Missing stage marker');
  const pdfs=await pdfCandidates(root,files);
  insist(pdfs.size > 0 && Array.isArray(report.all_final_web_pdfs) &&
    report.summary.all_final_staged_pdf_count === pdfs.size &&
    report.all_final_web_pdfs.length === pdfs.size,'Audit PDF count mismatch');
  const seen=new Set();
  for(const row of report.all_final_web_pdfs) {
    insist(typeof row.published_path === 'string' && !seen.has(row.published_path) &&
      hash.test(row.sha256||'') && pdfs.get(row.published_path) === row.sha256 &&
      row.checks && Object.keys(row.checks).length > 0 && Object.values(row.checks).every(v=>v===true),
      'Audit PDF row mismatch or failed check');
    seen.add(row.published_path);
  }
  insist(treeDigest(await inventory(root)) === treeDigest(files),'Stage changed during evidence generation');
  const baseline = {schema:1,scope:'baseline-bytes-only',repository,workflow,run_id:String(runId),
    run_attempt:String(attempt),source_commit:source,report_sha256:digest(raw),
    tree_sha256:treeDigest(files),file_count:files.size,pdf_count:pdfs.size,
    authorization_granted:false,privacy_reuse_granted:false};
  if (!includeRegistryIndex) return baseline;
  const registryIndex=await registryIndexFromStage(root,files,report,baseline);
  return {baseline,registryIndex};
}

export async function verifyBaselineEvidence({manifest, run, expected, root, reportPath}) {
  insist(expected && sha.test(expected.source||'') && repo.test(expected.repository||'') &&
    positive.test(String(expected.runId)) && positive.test(String(expected.attempt)), 'Missing independently selected baseline identity');
  insist(String(run?.id)===String(expected.runId) && String(run?.run_attempt)===String(expected.attempt) &&
    run?.repository?.full_name===expected.repository && run?.head_repository?.full_name===expected.repository &&
    run?.head_sha===expected.source && run?.path===workflow && run?.head_branch==='main' &&
    run?.event==='push' && run?.status==='completed' && run?.conclusion==='success',
    'GitHub baseline run identity/status mismatch');
  const actual=await createBaselineEvidence({root,reportPath,source:expected.source,
    repository:expected.repository,runId:expected.runId,attempt:expected.attempt});
  insist(manifest && Object.keys(manifest).length===Object.keys(actual).length &&
    Object.entries(actual).every(([k,v])=>manifest[k]===v),'Baseline evidence mismatch');
  return actual;
}

if (process.argv[1] && import.meta.url===pathToFileURL(path.resolve(process.argv[1])).href) {
  const [mode,root,reportPath,out,indexOut]=process.argv.slice(2);
  insist(mode==='--create' && root && reportPath && out && [6,7].includes(process.argv.length),'Usage: --create STAGE REPORT OUTPUT [REGISTRY_INDEX]');
  insist(process.env.GITHUB_ACTIONS==='true' && process.env.GITHUB_EVENT_NAME==='push' &&
    process.env.GITHUB_REF==='refs/heads/main','Baseline generation requires trusted push context');
  const result=await createBaselineEvidence({root,reportPath,includeRegistryIndex:Boolean(indexOut),source:process.env.GITHUB_SHA,
    repository:process.env.GITHUB_REPOSITORY,runId:process.env.GITHUB_RUN_ID,attempt:process.env.GITHUB_RUN_ATTEMPT});
  const manifest=indexOut ? result.baseline : result;
  if (indexOut) await writeFile(indexOut,JSON.stringify(result.registryIndex,null,2)+'\n',{flag:'wx'});
  await writeFile(out,JSON.stringify(manifest,null,2)+'\n',{flag:'wx'});
  console.log('Baseline bytes bound to audit and exact run; no authorization granted.');
}
