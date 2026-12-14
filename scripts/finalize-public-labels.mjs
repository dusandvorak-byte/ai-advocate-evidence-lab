import { readFile, readdir, writeFile } from 'node:fs/promises';
import path from 'node:path';

await import('./finalize-public-labels-base.mjs');
await import('./finalize-public-layout.mjs');
await import('./finalize-latest-kpr-osz-process.mjs');

const oldText = 'Každá zpráva má mít dohledatelný zdroj';
const newText = 'Každá zpráva má dohledatelný zdroj';

async function walk(dir) {
  const files = [];
  for (const entry of await readdir(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) files.push(...await walk(full));
    else if (entry.isFile() && /\.html$/i.test(entry.name)) files.push(full);
  }
  return files;
}

const htmlFiles = await walk('web');
let replacements = 0;
for (const file of htmlFiles) {
  let html = await readFile(file, 'utf8');
  const count = html.split(oldText).length - 1;
  if (!count) continue;
  html = html.replaceAll(oldText, newText);
  await writeFile(file, html, 'utf8');
  replacements += count;
}
for (const file of htmlFiles) {
  const html = await readFile(file, 'utf8');
  if (html.includes(oldText)) throw new Error(`${file}: zůstala stará formulace`);
}

await import('./finalize-chronology-order.mjs');

const manifest = JSON.parse(await readFile('web/data/build-manifest.json', 'utf8'));
const pdfReport = JSON.parse(await readFile('web/data/pdf-reconciliation-report.json', 'utf8'));
const pdfAudit = JSON.parse(await readFile('web/data/godot-pdf-audit.json', 'utf8'));
// Use the same merged, release-filtered canonical sources as sync-public-surfaces.mjs.
// The base documents-2026.json is only one source; later records live in supplements.
const sourceManifest = JSON.parse(await readFile('project-memory/document-sources.json', 'utf8'));
if (!Array.isArray(sourceManifest.sources)) throw new Error('PRODUCTION-GATE: missing canonical sources');
const mergedDocuments = new Map();
for (const source of sourceManifest.sources) {
  const payload = JSON.parse(await readFile(source.path, 'utf8'));
  if (!Array.isArray(payload.documents)) throw new Error(`PRODUCTION-GATE: ${source.path} missing documents array`);
  for (const item of payload.documents) {
    const previous = mergedDocuments.get(item.id) || {};
    mergedDocuments.set(item.id, {
      ...previous,
      ...item,
      public: { ...(previous.public || {}), ...(item.public || {}) }
    });
  }
}
const canonicalById = new Map([...mergedDocuments].filter(([, item]) => item.release_excluded !== true));
const stateCount = manifest?.counts?.state_public_submissions;
const verifiedPdfCount = pdfReport?.linked_pdf_count;
if (!Number.isInteger(stateCount) || stateCount < 1) throw new Error(`PRODUCTION-GATE state-count: neplatná hodnota ${stateCount}`);
if (!Number.isInteger(verifiedPdfCount) || verifiedPdfCount < 1) throw new Error(`PRODUCTION-GATE pdf-count: neplatná hodnota ${verifiedPdfCount}`);

const stateRecords = [...canonicalById.values()]
  .filter(item => item.issue_date >= '2026-05-01' && item.document_type === 'state_record');
const stateDates = stateRecords.map(item => item.issue_date).filter(Boolean).sort();
const latestIssueDate = stateDates.at(-1);
if (!latestIssueDate) throw new Error('PRODUCTION-GATE latest-date: chybí datum poslední státní listiny');
const latestDate = new Date(`${latestIssueDate}T12:00:00Z`);
const latestCz = new Intl.DateTimeFormat('cs-CZ', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(latestDate);
const latestEn = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' }).format(latestDate);

const surfacePaths = ['web/index.html', 'web/en.html', 'web/kc/index.html', 'web/kc/en.html'];
for (const file of surfacePaths) {
  let html = await readFile(file, 'utf8');
  html = html
    .replace(/data-state-document-count>\d+</g, `data-state-document-count>${stateCount}<`)
    .replace(/<h2>Kanonická důkazní paměť do [^<]+<\/h2>/g, `<h2>Kanonická důkazní paměť do ${latestCz}</h2>`)
    .replace(/<h2>Canonical evidence memory through [^<]+<\/h2>/g, `<h2>Canonical evidence memory through ${latestEn}</h2>`)
    .replace(/The canonical chronology now links \d+ public records/g, `The canonical chronology now links ${stateCount} public records`)
    .replace(/\d+ verified public PDFs/g, `${verifiedPdfCount} verified public PDFs`)
    .replaceAll('Anonymizovaná veřejná kopie PDF', 'Ověřená anonymizovaná veřejná kopie PDF')
    .replaceAll('Anonymised public PDF copy', 'Verified anonymised public PDF copy');
  await writeFile(file, html, 'utf8');
}

const home = await readFile('web/index.html', 'utf8');
const enHome = await readFile('web/en.html', 'utf8');
const churchHome = await readFile('web/kc/index.html', 'utf8');
const churchEn = await readFile('web/kc/en.html', 'utf8');
const liveDockets = await readFile('web/live-dockets.js', 'utf8');
const newsFeed = await readFile('web/news-feed.js', 'utf8');
for (const label of ['Godot online – rozhodnutí státních a veřejných institucí od 1. května 2026. Přijde Státu lásky čas?', 'Aktivní soudní řízení od 1. května 2026', 'justicni-slalom']) {
  if (!liveDockets.includes(label)) throw new Error(`Finální generátor postrádá lištu: ${label}`);
}
if (!home.includes('<script src="live-dockets.js" defer></script>')) throw new Error('Finální titulní strana nenačítá generátor tří lišt');
if (liveDockets.includes('Předžalobní řízení on-line od 1. května 2026') || liveDockets.includes('Státní láska online od 1. května 2026')) throw new Error('Finální generátor obsahuje zrušené lišty');
if (liveDockets.includes("document.getElementById('latest-records')?.remove()")) throw new Error('RUNTIME-GATE: live-dockets.js odstraňuje synchronizovaný blok nejnovějších listin');
if (/Chronologický seznam \d+ listin sbírky Godot/i.test(newsFeed) || /chronological list of \d+ public records in the Godot/i.test(newsFeed)) throw new Error('NEWS-FEED-GATE: sdílený feed obsahuje ručně zapsaný počet Godota');
const article = await readFile('web/zpravy/04082026-010.html', 'utf8');
if (!/<table\b[^>]*\bid="chronologie-seznam"[^>]*class="state-love-table"/.test(article)) throw new Error('Finální Státu lásky čas není tabulka');
if (!/<tr\b[^>]*\bid="doc-[^"]+"[^>]*data-row-number="\d+"[^>]*data-issue-date="[^"]+"/.test(article)) throw new Error('Finální tabulka Státu lásky čas nemá číslované dokumenty');

const requireText = (name, text, needle) => {
  if (!text.includes(needle)) throw new Error(`PRODUCTION-GATE ${name}: chybí ${JSON.stringify(needle)}`);
  console.log(`PRODUCTION-GATE OK: ${name}`);
};
const latestIds = html => [...html.matchAll(/<article\s+class="latest-record-card"\s+data-document-id="([^"]+)"/g)].map(m => m[1]);

requireText('cz-state-count', article, `Stát: ${stateCount} evidovaných listin`);
requireText('cz-home-static-count', home, `data-state-document-count>${stateCount}<`);
requireText('en-state-count', enHome, `${stateCount} state and public-institution records`);
requireText('church-cz-state-count', churchHome, `${stateCount} listin státu a veřejných institucí`);
requireText('church-en-state-count', churchEn, `${stateCount} state and public-institution records`);
requireText('en-pdf-count', enHome, `${verifiedPdfCount} verified public PDFs`);
requireText('church-en-pdf-count', churchEn, `${verifiedPdfCount} verified public PDFs`);
requireText('cz-latest-date', home, `Kanonická důkazní paměť do ${latestCz}`);
requireText('en-latest-date', enHome, `Canonical evidence memory through ${latestEn}`);
requireText('church-cz-latest-date', churchHome, `Kanonická důkazní paměť do ${latestCz}`);
requireText('church-en-latest-date', churchEn, `Canonical evidence memory through ${latestEn}`);

const surfaces = [['cz-home',home],['en-home',enHome],['church-cz',churchHome],['church-en',churchEn]];
const czLatest = latestIds(home);
if (czLatest.length !== 3) throw new Error(`PRODUCTION-GATE latest-record-count: očekávány 3 karty, nalezeno ${czLatest.length}`);
for (const id of czLatest) {
  if (!canonicalById.has(id)) throw new Error(`PRODUCTION-GATE latest-record-canonical: ${id} není v kanonickém registru`);
}
if (!czLatest.some(id => canonicalById.get(id)?.issue_date === latestIssueDate)) throw new Error('PRODUCTION-GATE latest-record-date: mezi nejnovějšími kartami není listina s nejnovějším kanonickým datem');
for (const [name,surface] of surfaces) {
  requireText(`${name}-latest-records`, surface, 'id="latest-records"');
  const ids = latestIds(surface);
  if (JSON.stringify(ids) !== JSON.stringify(czLatest)) throw new Error(`PRODUCTION-GATE ${name}-latest-parity: ${JSON.stringify(ids)} != ${JSON.stringify(czLatest)}`);
}

for (const key of ['required_without_active_pdf_count','reaction_without_active_pdf_count','broken_article_pdf_link_count','invalid_registry_pdf_link_count','missing_rendered_reaction_count','missing_reaction_pdf_link_count']) {
  if (pdfAudit?.[key] !== 0) throw new Error(`PRODUCTION-GATE ${key}: očekáváno 0, nalezeno ${pdfAudit?.[key]}`);
  console.log(`PRODUCTION-GATE OK: ${key}`);
}

const kpr5772 = await readFile('web/listiny/doc-cz-kpr-2026-07-30-kpr-5772-2026-1.html', 'utf8');
const kpr5080 = await readFile('web/listiny/doc-cz-kpr-2026-08-03-kpr-5080-2026.html', 'utf8');
const nsz = await readFile('web/listiny/nsz-6-nzn-1737-2026-15.html', 'utf8');
requireText('nsz-document-label', nsz, 'Dokument v PDF');
requireText('article-document-label', article, 'Dokument v PDF');
requireText('kpr-5772-document-label', kpr5772, 'Dokument v PDF');
requireText('kpr-5080-document-label', kpr5080, 'Dokument v PDF');
requireText('uoou-record', article, 'UOOU-05841/26-3');
requireText('latest-kpr', article, 'KPR 5080/2026');
requireText('latest-osz-fm', article, '1 ZN 7061/2026-79');

console.log(`Veřejná formulace sjednocena (${replacements} náhrad); 4/4 plochy, aktuální počty, dynamická parita nejnovějších karet a produkční brána byly finálně ověřeny.`);

// Publish verified state attachments separately from the standalone Godot count.
// Terminal projection derives dates and links only from the hardened canonical registry.
const {finalizeAttachmentSurfaces}=await import('./finalize-state-attachment-surfaces.mjs');
await finalizeAttachmentSurfaces();

// Verify and truthfully label the already-pinned late evidence public derivatives.
const {finalizeLateEvidencePublicLabels}=await import('./late-original-public-provenance.mjs');
await finalizeLateEvidencePublicLabels();

// Homepages share one read-only projection of the final public canonical registry.
const {renderLatestRecords}=await import('./render-latest-records.mjs');
const latestRegistry=JSON.parse(await readFile('project-memory/documents-2026.json','utf8'));
const latestTranslations=JSON.parse(await readFile('project-memory/english-godot-translations.json','utf8'));
const latestInstitutions=JSON.parse(await readFile('project-memory/institutions.json','utf8')).institutions;
for(const [file,lang] of [['index.html','cs'],['en.html','en'],['kc/index.html','cs'],['kc/en.html','en']]){
  const target='web/'+file;
  await writeFile(target,renderLatestRecords(await readFile(target,'utf8'),latestRegistry.documents,lang,{
    translations:latestTranslations,institutions:latestInstitutions,
    chronologyHref:'https://cannainsider.eu/chronology/?lang='+lang
  }),'utf8');
}
console.log('LATEST_RECORDS_DISCLOSURE_OK: four homepages; canonical dates and counts; three visible date groups.');
