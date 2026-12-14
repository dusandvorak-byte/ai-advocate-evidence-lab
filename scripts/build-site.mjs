import { copyFile, mkdir, readFile, writeFile } from 'node:fs/promises';
import { spawn } from 'node:child_process';
import { captureShadowInputs, requireShadowInputs, verifyShadowOutputs } from './shadow-surface-inputs.mjs';

const source = {
  documents: 'project-memory/documents-2026.json',
  supplement: 'project-memory/documents-2026-supplement-2026-08-10.json',
  institutions: 'project-memory/institutions.json',
  deadlines: 'project-memory/deadlines.json',
  timers: 'project-memory/process-timers.json',
  axioms: 'project-memory/publication-axioms.json',
  architecture: 'project-memory/architecture.json',
  goals: 'project-memory/project-goals.json',
  operations: 'project-memory/operations-ledger.json',
  generators: 'project-memory/generators.json',
  courtDockets: 'project-memory/active-court-dockets.json',
  privacy: 'project-memory/privacy-exempt-entities.json'
};
const output = { article: 'web/zpravy/04082026-010.html', home: 'web/index.html', data: 'web/data' };
const correctTitle = 'Godot online – rozhodnutí státních a veřejných institucí od 1. května 2026. Přijde Státu lásky čas?';
const wrongTitle = 'Pavouk český křižák z Branibor';
const readJson = async file => JSON.parse(await readFile(file, 'utf8'));
// Performance diagnostics only: fixed script name, elapsed time and result.
// Do not log arguments, environment variables, PDF contents or private policy.
const timedChild = (executable, script, args = []) => new Promise((resolve, reject) => {
  const started = performance.now();
  let finished = false;
  const finish = (status, error) => {
    if (finished) return;
    finished = true;
    console.log(JSON.stringify({ event: 'evidence-build-step', script, elapsed_ms: Math.round(performance.now() - started), status }));
    if (error) reject(error); else resolve();
  };
  try {
    const child = spawn(executable, [script, ...args], { stdio: 'inherit' });
    child.on('error', error => finish('error', error));
    child.on('exit', (code, signal) => code === 0
      ? finish('success')
      : finish('failure', new Error(`${script} skončil kódem ${code}${signal ? ' (' + signal + ')' : ''}`)));
  } catch (error) {
    finish('error', error);
  }
});
const run = (script, ...args) => timedChild(globalThis.process.execPath, script, args);
const runPython = script => timedChild('python3', script);
const publicPath = value => String(value || '').replace(/^\.\//, '').replace(/^\/+/, '').replace(/^web\//, '');

// Explicit isolated experiment only. Normal trusted workflow invokes this file
// without arguments and always takes the complete build path.
const cli = globalThis.process.argv.slice(2);
// Read-only metadata preflight through the same canonical entrypoint. Restore
// the exact source registry even if normalization or validation rejects it.
if (cli.length === 1 && cli[0] === '--check-recent-record-metadata') {
  await run('scripts/validate-architecture.mjs');
  const original = await readFile(source.documents);
  try {
    await run('scripts/normalize-canonical-data.mjs');
    await run('scripts/validate-recent-record-metadata.mjs');
  } finally {
    await writeFile(source.documents, original);
  }
  globalThis.process.exit(0);
}
if (cli.length === 1 && cli[0] === '--shadow-input-fingerprint') {
  console.log((await captureShadowInputs(globalThis.process.cwd())).inputSha);
  globalThis.process.exit(0);
}
const shadow = cli.length === 2 && cli[0] === '--shadow-surfaces-only';
const prepareProvenanceOnly = cli.length === 1 && cli[0] === '--prepare-provenance-only';
const incremental = cli.length === 1 && cli[0] === '--trusted-incremental-surfaces';
if (cli.length && !shadow && !prepareProvenanceOnly && !incremental) throw Error('Unknown build arguments');
if (incremental) {
  const env = globalThis.process.env;
  const repo = 'dusandvorak-byte/ai-advocate-evidence-lab';
  if (env.GITHUB_ACTIONS !== 'true' || env.GITHUB_REF !== 'refs/heads/main' ||
      !['push','workflow_dispatch'].includes(env.GITHUB_EVENT_NAME) ||
      env.GITHUB_REPOSITORY !== repo ||
      env.GITHUB_WORKFLOW_REF !== repo+'/.github/workflows/trusted-pdf-shard-diagnostic.yml@refs/heads/main' ||
      !env.RUNNER_TEMP || !/^[a-f0-9]{40}$/.test(env.GITHUB_SHA || ''))
    throw Error('Trusted incremental preparation required');
  const prepared = await readJson(env.RUNNER_TEMP+'/routine-publication-prepared.json');
  if (prepared.scope !== 'trusted-append-only-web-v1' || prepared.source_sha !== env.GITHUB_SHA)
    throw Error('Incremental prepared input identity mismatch');
}
// A full reconstruction cannot silently roll back an approved archive repair.
// Until the recovery builder can replay the immutable receipts, fail closed.
if (!incremental && !shadow) {
  const { readdir } = await import('node:fs/promises');
  const pending = await readdir('.release/pending');
  if (pending.some(name => /^archive-repair-[a-zA-Z0-9-]+[.]json$/.test(name)))
    throw Error('Archive repair receipts require trusted incremental preparation; recovery replay not implemented');
}
const shadowBefore = shadow ? await requireShadowInputs(globalThis.process.cwd(),cli[1]) : null;

// A checked-out page may contain yesterday's generated archive. Its PDF links
// must not enter the intermediate build before the terminal archive writer
// replaces them with links derived from the current canonical registry.
for (const file of ['web/index.html','web/en.html','web/kc/index.html','web/kc/en.html','web/zpravy/04082026-010.html','web/news/04082026-010.html']) {
  const previous = await readFile(file, 'utf8');
  const clean = previous.replace(/<!-- JUSTICE-SLALOM:BEGIN -->[\s\S]*?<!-- JUSTICE-SLALOM:END -->/g, '');
  if (clean !== previous) await writeFile(file, clean, 'utf8');
}

await run('scripts/validate-architecture.mjs');
if (!shadow && !incremental) {
await run('scripts/materialize-binary-sources.mjs');
await run('scripts/apply-justice-slalom-2026-10-12-case-links.mjs');
await runPython('scripts/materialize-pdf-release-2026-09-29.py');
await runPython('scripts/materialize-state-pdfs-2026-09-03.py');
await runPython('scripts/materialize-state-pdf-2026-10-01.py');
await runPython('scripts/materialize-october-court-pdfs.py');
await runPython('scripts/materialize-uoou-submission-2026-10-02.py');
await runPython('scripts/materialize-euda-access-documents-2026-10-01.py');
await runPython('scripts/materialize-ekk-evidence-2026-10-02.py');
await runPython('scripts/materialize-four-records-2026-10-03.py');
await runPython('scripts/materialize-state-responses-2026-10-07.py');
await runPython('scripts/materialize-mv-rozklad-2026-10-07.py');
await runPython('scripts/materialize-godot-filings-2026-10-08.py');
await runPython('scripts/materialize-justice-slalom-2026-10-12.py');
await runPython('scripts/materialize-2026-10-15-godot-slalom.py');
await runPython('scripts/materialize-redacted-originals-2026-10-16.py');

await runPython('scripts/validate-redacted-originals-2026-10-16.py');
await run('scripts/build-kasace-2026-10-30.mjs');
await run('scripts/build-late-evidence-2026-11-02.mjs');
// Standalone builds must reconstruct the current privacy-safe generated PDF derivatives.
await run('scripts/ensure-generated-state-pdfs.mjs');
await run('scripts/normalize-canonical-data.mjs');
await run('scripts/materialize-os-praha4-public-copy.mjs');
// Resolve PDF ownership before hardening records each document's public digest.
await run('scripts/reconcile-public-pdfs.mjs');
// Read-only checkpoint: verify historical source provenance around privacy hardening.
await run('scripts/diagnose-interpelace-380.mjs', 'before-hardening');
// Recreate generated source SHA bridges and case registries on a trusted
// checkout before restoring independently verified final public PDF bytes.
// Never use this mode as a complete build or publication authorization.
if (prepareProvenanceOnly) {
  console.log('Prepared source provenance only; no hardened or publishable output claimed.');
  globalThis.process.exit(0);
}
if (process.env.EVIDENCE_LAB_PDF_RUNTIME_MATERIALIZE === '1') {
  await timedChild('bash', 'ops/pdf-runtime/run-offline-transform.sh', ['harden']);
} else {
  await runPython('scripts/harden-public-pdf-privacy.py');
}
await run('scripts/diagnose-interpelace-380.mjs', 'after-hardening');
await run('scripts/reconcile-public-pdfs.mjs');
await runPython('scripts/sync-deterministic-public-sha.py');
await run('scripts/refresh-okte-public-annexes.mjs');
}
await run('scripts/audit-registries.mjs');

const documentsRegistry = await readJson(source.documents);
const institutionsRegistry = await readJson(source.institutions);
const deadlinesRegistry = await readJson(source.deadlines);
const timersRegistry = await readJson(source.timers);
const axiomsRegistry = await readJson(source.axioms);
const architectureRegistry = await readJson(source.architecture);
const goalsRegistry = await readJson(source.goals);
const operationsRegistry = await readJson(source.operations);
const generatorsRegistry = await readJson(source.generators);
const courtDocketsRegistry = await readJson(source.courtDockets);
const privacyRegistry = await readJson(source.privacy);
const registryAudit = await readJson(`${output.data}/registry-audit.json`);
if (!Array.isArray(documentsRegistry.documents)) throw new Error('documents-2026.json neobsahuje pole documents');
if (!Array.isArray(institutionsRegistry.institutions)) throw new Error('institutions.json neobsahuje pole institutions');
if (!Array.isArray(deadlinesRegistry.deadlines)) throw new Error('deadlines.json neobsahuje pole deadlines');
if (!Array.isArray(timersRegistry.timers)) throw new Error('process-timers.json neobsahuje pole timers');
if (axiomsRegistry.status !== 'binding' || !Array.isArray(axiomsRegistry.axioms)) throw new Error('publication-axioms.json není závazný registr');
if (architectureRegistry.single_build_entrypoint !== 'scripts/build-site.mjs') throw new Error('Není použit jediný build Evidence Lab 2.0');
if (goalsRegistry.status !== 'binding') throw new Error('Cíle projektu nejsou závazné');
if (!operationsRegistry.clock?.no_parallel_clock_registry) throw new Error('Časový systém není jednotný');
if (generatorsRegistry.single_public_build_entrypoint !== 'scripts/build-site.mjs') throw new Error('Registr generátorů nemá jediný veřejný build');
if (courtDocketsRegistry.status !== 'binding' || !Array.isArray(courtDocketsRegistry.rows) || courtDocketsRegistry.rows.length < 10) throw new Error('Registr aktivních soudních řízení není závazný nebo úplný');
if (privacyRegistry.status !== 'binding' || privacyRegistry.alliance_organizations?.length !== 5) throw new Error('Anonymizační výjimky nejsou úplné');
if (registryAudit.hard_error_count !== 0) throw new Error('Audit kanonických registrů obsahuje tvrdé chyby');

await run('scripts/build-dynamic-chronology.mjs');
await run('scripts/sync-public-surfaces.mjs');
await run('scripts/build-english-news.mjs');
await run('scripts/build-deadlines.mjs');
await run('scripts/build-process-timers.mjs');
await run('scripts/build-english-godot.mjs');
await run('scripts/apply-process-timer-genealogy.mjs');
await run('scripts/apply-current-process-followups.mjs');
await run('scripts/apply-process-chain-layout.mjs');
await run('scripts/apply-process-chain-deadlines.mjs');
await run('scripts/build-language-access.mjs');
await run('scripts/normalize-godot-link-labels.mjs');
await run('scripts/build-operational-state.mjs');
await run('scripts/audit-godot-pdf-links.mjs');

const operationalState = await readJson(`${output.data}/operations-state.json`);
const godotPdfAudit = await readJson(`${output.data}/godot-pdf-audit.json`);
for (const key of ['state_and_public_institutions', 'our_submissions', 'unclassified', 'total_documents']) {
  if (!Number.isInteger(operationalState.counters?.[key]) || operationalState.counters[key] < 0) throw new Error(`Neplatné odvozené počítadlo: ${key}`);
}
if (operationalState.counters.total_documents !== documentsRegistry.documents.length) throw new Error('Počítadla nepokrývají celý registr dokumentů');

const expectedStateCount = operationalState.counters.state_and_public_institutions;
const expectedOurCount = operationalState.counters.our_submissions;
const expectedTotalCount = operationalState.counters.total_documents;

let article = await readFile(output.article, 'utf8');
article = article
  .replaceAll('Pavouk český křižák z Branibor již více než 15 let splétá síť na trase Praha–Brno–Praha a zpět. Kdo tu síť rozmotá?', correctTitle)
  .replaceAll('href="web/documents/', 'href="documents/')
  .replaceAll("href='web/documents/", "href='documents/");
await writeFile(output.article, article, 'utf8');
const home = await readFile(output.home, 'utf8');
const liveDockets = await readFile('web/live-dockets.js', 'utf8');
for (const bar of ['Godot online – rozhodnutí státních a veřejných institucí od 1. května 2026. Přijde Státu lásky čas?','Aktivní soudní řízení od 1. května 2026','justicni-slalom']) if (!liveDockets.includes(bar)) throw new Error(`Generátor titulní stránky neobsahuje lištu: ${bar}`);
for (const obsolete of ['Předžalobní řízení on-line od 1. května 2026','Státní láska online od 1. května 2026']) if (liveDockets.includes(obsolete)) throw new Error(`Generátor obsahuje zrušenou lištu: ${obsolete}`);
if (!home.includes('<script src="live-dockets.js" defer></script>')) throw new Error('Titulní stránka nenačítá kanonický generátor tří lišt');
if (!home.includes('id="procesni-casovace"')) throw new Error('Mezikrok buildu neobsahuje procesní historii před finálním nahrazením');
if (!article.includes('id="procesni-casovace"')) throw new Error('Mezikrok Godota neobsahuje procesní historii před finálním nahrazením');
if (!article.includes(correctTitle)) throw new Error('Článek neobsahuje správný Godotův název');
if (article.includes(wrongTitle)) throw new Error('Článek obsahuje chybný název s křižákem z Branibor');
if (!article.includes('id="chronologie-seznam"') || !article.includes('state-love-table')) throw new Error('Článek neobsahuje tabulku Státu lásky čas');
if (/aktivní originály/i.test(article)) throw new Error('Článek obsahuje samostatný blok aktivních originálů');
if (/href=["']web\/documents\//i.test(article)) throw new Error('Ve veřejném HTML zůstal prefix web/documents/');
const expectedChronologyCount = documentsRegistry.documents.filter(item =>
  item.issue_date >= '2026-05-01'
  && item.document_type !== 'state_record_attachment'
  && (item.submission_side === 'incoming_from_state_or_public_institution' || item.document_type === 'state_record')
).length;
const chronologyCount = (article.match(/<tr id="doc-[^"]*" data-state-love-id=/g) || []).length;
if (chronologyCount !== expectedChronologyCount) throw new Error(`Rozpor tabulky Státu lásky čas: ${chronologyCount}/${expectedChronologyCount}`);
const stateLoveStart = article.indexOf('<table id="chronologie-seznam"');
const stateLoveEnd = stateLoveStart < 0 ? -1 : article.indexOf('</table>', stateLoveStart);
if (stateLoveStart < 0 || stateLoveEnd < 0) throw new Error('Státu lásky čas nemá uzavřenou tabulku');
const stateLoveTable = article.slice(stateLoveStart, stateLoveEnd + 8);
if (stateLoveTable.includes('data-submission-side="outgoing_from_user_or_alliance"')) throw new Error('Státu lásky čas obsahuje naše podání jako samostatný hlavní řádek');
for (const needle of ['Na co orgán reaguje','Námitka / opravný prostředek']) if (!stateLoveTable.includes(needle)) throw new Error('Státu lásky čas postrádá sloupec '+needle);
if (!article.includes('justice-slalom-shell state-love-shell') || !article.includes('home-rollup justice-slalom state-love-panel')) throw new Error('Státu lásky čas nepoužívá vizuální wrapper Justičního slalomu');
if (!article.includes(`Stát: ${expectedStateCount} evidovaných listin`)) throw new Error(`Godot neobsahuje odvozený státní počet ${expectedStateCount}`);
if (!home.includes('id="latest-records"')) throw new Error('Titulní stránka neobsahuje synchronizované nejnovější listiny');
if (!article.includes('process-chain-strip')) throw new Error('Godot neobsahuje nové široké procesní řetězce');
if (!article.includes('č. j. / sp. zn.')) throw new Error('Procesní řetězce neobsahují povinný popisek č. j. / sp. zn.');
if (!article.includes('Řetězec lhůt:')) throw new Error('Godot neobsahuje řetězce navazujících lhůt');

await mkdir(output.data, { recursive: true });
await copyFile(source.documents, `${output.data}/documents-2026.json`);
await copyFile(source.institutions, `${output.data}/institutions.json`);
await copyFile(source.deadlines, `${output.data}/deadlines-source.json`);
await copyFile(source.timers, `${output.data}/process-timers-source.json`);
await copyFile(source.axioms, `${output.data}/publication-axioms.json`);
await copyFile(source.courtDockets, `${output.data}/active-court-dockets.json`);
await run('scripts/build-nsz-prelitigation-timeline.mjs');
await run('scripts/build-court-publication-index.mjs');
await copyFile('project-memory/pdf-reconciliation-report.json', `${output.data}/pdf-reconciliation-report.json`);
const publicPdfLinks = [...new Set(documentsRegistry.documents.map(item => item.public?.pdf).filter(Boolean).map(publicPath))];
const finalTimerRegistry = await readJson(`${output.data}/process-timers.json`);
const manifest = {
  schema_version: '2.2', generated_at: new Date().toISOString(), build_entrypoint: 'scripts/build-site.mjs', canonical_sources: source,
  architecture_version: architectureRegistry.schema_version, project_goals_count: goalsRegistry.goals.length,
  registered_subgenerators_count: generatorsRegistry.subgenerators.length, privacy_full_name_person: privacyRegistry.persons[0].name,
  privacy_alliance_organizations_count: privacyRegistry.alliance_organizations.length, operational_state: 'data/operations-state.json',
  registry_audit: 'data/registry-audit.json', pdf_reconciliation_report: 'data/pdf-reconciliation-report.json', godot_pdf_audit: 'data/godot-pdf-audit.json', process_timers: 'data/process-timers.json',
  counts: {
    documents: documentsRegistry.documents.length, institutions: institutionsRegistry.institutions.length, cases: registryAudit.counts.cases,
    deadlines: deadlinesRegistry.deadlines.length, process_timers: finalTimerRegistry.timers.length, chronology_items: chronologyCount, public_pdf_links: publicPdfLinks.length,
    physical_pdf_files: documentsRegistry.reconciliation?.physical_pdf_count ?? null, unresolved_pdf_matches: documentsRegistry.reconciliation?.unresolved_count ?? null,
    eligible_institution_documents: godotPdfAudit.eligible_institution_document_count, eligible_with_active_pdf: godotPdfAudit.eligible_with_active_pdf_count,
    eligible_without_active_pdf: godotPdfAudit.eligible_without_active_pdf_count, broken_godot_pdf_links: godotPdfAudit.broken_article_pdf_link_count,
    registry_hard_errors: registryAudit.hard_error_count, registry_human_review_required: registryAudit.human_review_count,
    state_public_submissions: expectedStateCount, our_submissions: expectedOurCount,
    unclassified_submission_side: operationalState.counters.unclassified, submission_classification_human_review_required: operationalState.classification_quality.human_review_required
  },
  capabilities_preserved: {
    local_and_external_https_document_ingest: true, sha256_identity: true, relevance_with_explanation_and_human_review: true,
    deadline_and_inactivity_tracking: true, live_process_timers: true, single_clock_system: true, two_derived_submission_counters: true,
    counter_values_are_derived_not_manual: true, unclassified_documents_are_not_guessed: true, canonical_registry_audit: true,
    single_public_build_entrypoint: true, five_alliance_privacy_exemptions: true, lawful_third_person_anonymization: true,
    interactive_document_case_law_statute_memory: true, internal_knowledge_not_auto_published: true,
    godot_pdf_links_hard_validated: true, cross_surface_document_count_invariant: true,
    axioms_enforced: axiomsRegistry.axioms.map(item => item.id), goals_enforced: goalsRegistry.goals
  },
  public_pdf_links: publicPdfLinks
};
await writeFile(`${output.data}/build-manifest.json`, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');
await run('scripts/add-original-pdf-links-2026-11-02.mjs');
await run('scripts/add-interpelace-380-links.mjs');
await run('scripts/validate-interpelace-380.mjs');
await run('scripts/add-november-evidence-index.mjs');
// Fail closed if the published canonical JSON loses ten verified OKTE annex links.
await run('scripts/validate-okte-final-relations.mjs');
// Reconcile href fragments only after all public HTML writers have completed.
await run('scripts/repair-chronology-deep-links.mjs');
await run('scripts/validate-chronology-deep-links.mjs');
await run('scripts/validate-release-exclusions.mjs');
// An exact owner-approved PDF must survive every materialization and privacy pass unchanged.
// If hardening changes the bytes, fail closed instead of silently publishing a replacement.
await run('scripts/verify-approved-ct-pilot.mjs');
await run('scripts/verify-approved-december-batch.mjs');
console.log(`Evidence Lab 2.0 build: stát/veřejné instituce ${expectedStateCount}; naše podání ${expectedOurCount}; celkem ${expectedTotalCount}; titulní strana = Godot = manifest; ${publicPdfLinks.length} aktivních PDF; ${finalTimerRegistry.timers.length} živých procesních časovačů.`);

if (shadow || incremental) {
  // Match the terminal surface sequence in trusted-pdf-shard-diagnostic.yml.
  // This still is not a trusted release audit or a publish command.
  await run('scripts/cleanup-godot-duplicate-timers.mjs');
  await run('scripts/patch-godot-reverse-reactions.mjs');
  await run('scripts/finalize-public-labels.mjs');
  await run('scripts/finalize-md-english-surfaces.mjs');
  await run('scripts/build-justice-slalom.mjs');
  await run('scripts/repair-chronology-deep-links.mjs');
  await run('scripts/validate-chronology-deep-links.mjs');
  await run('scripts/audit-godot-pdf-links.mjs');
  await run('scripts/build-language-access.mjs');
  await run('scripts/validate-release-exclusions.mjs');
  await run('scripts/validate-public-navigation.mjs');
  if (shadow) {
    await timedChild('bash','scripts/validate-final-web-contracts.sh');
    console.log(JSON.stringify(await verifyShadowOutputs(globalThis.process.cwd(),shadowBefore)));
  }
}
