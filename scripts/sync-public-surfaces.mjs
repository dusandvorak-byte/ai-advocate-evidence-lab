import { readFile, readdir, writeFile } from 'node:fs/promises';

const sourceManifest = JSON.parse(await readFile('project-memory/document-sources.json', 'utf8'));
const institutions = JSON.parse(await readFile('project-memory/institutions.json', 'utf8'));
const processTimers = JSON.parse(await readFile('project-memory/process-timers.json', 'utf8'));
if (!Array.isArray(sourceManifest.sources)) throw new Error('document-sources.json neobsahuje kanonické zdroje');
if (!Array.isArray(institutions.institutions)) throw new Error('institutions.json neobsahuje kanonické instituce');

const documentMap = new Map();
for (const source of sourceManifest.sources) {
  const payload = JSON.parse(await readFile(source.path, 'utf8'));
  if (!Array.isArray(payload.documents)) throw new Error(`${source.path} neobsahuje documents`);
  for (const item of payload.documents) {
    const previous = documentMap.get(item.id) || {};
    documentMap.set(item.id, { ...previous, ...item, public: { ...(previous.public || {}), ...(item.public || {}) } });
  }
}
const documents = [...documentMap.values()].filter(item => item.release_excluded !== true);
const institutionMap = new Map(institutions.institutions.map(item => [item.id, item]));
const stateRecords = documents.filter(item => item.issue_date >= '2026-05-01' && item.document_type === 'state_record');
const stateCount = stateRecords.length;
const pdfReconciliation = JSON.parse(await readFile('web/data/pdf-reconciliation-report.json', 'utf8'));
const activePdfCount = pdfReconciliation.linked_pdf_count;
if (!Number.isInteger(activePdfCount) || activePdfCount < 1) throw new Error('pdf-reconciliation-report.json neobsahuje platný linked_pdf_count');
const latestIssueDate = stateRecords.map(item => item.issue_date).sort().at(-1);
if (!latestIssueDate) throw new Error('Registr neobsahuje žádnou státní listinu od 1. května 2026');
const latestStateRecord = [...stateRecords]
  .sort((a, b) => String(a.issue_date).localeCompare(String(b.issue_date)) || String(a.id).localeCompare(String(b.id)))
  .at(-1);
const latestStateDecisionHref = `zpravy/04082026-010.html#${latestStateRecord.id}`;

const reportFiles = (await readdir('web/zpravy')).filter(name => /^\d{8}-\d+\.html$/.test(name));
const reportDate = name => {
  const match = name.match(/^(\d{2})(\d{2})(\d{4})-(\d+)\.html$/);
  return match ? `${match[3]}-${match[2]}-${match[1]}` : '';
};
const latestStandaloneReportFile = reportFiles
  .filter(name => name !== '04082026-010.html')
  .sort((a,b) => reportDate(a).localeCompare(reportDate(b)) || a.localeCompare(b))
  .at(-1);
if (!latestStandaloneReportFile) throw new Error('Nelze určit nejnovější samostatný publikovaný článek');
try {
  await readFile(`web/news/${latestStandaloneReportFile}`, 'utf8');
} catch {
  throw new Error(`Nejnovější český článek nemá anglickou protistranu: ${latestStandaloneReportFile}`);
}
const currentArticleHrefCs = `zpravy/${latestStandaloneReportFile}`;
const currentArticleHrefEn = `news/${latestStandaloneReportFile}`;

const escapeHtml = value => String(value ?? '')
  .replaceAll('&', '&amp;')
  .replaceAll('<', '&lt;')
  .replaceAll('>', '&gt;')
  .replaceAll('"', '&quot;')
  .replaceAll("'", '&#39;');
const publicPath = value => String(value || '').replace(/^\.\//, '').replace(/^\/+/, '').replace(/^web\//, '');
const formatCzDate = value => {
  const [year, month, day] = String(value).split('-');
  return `${Number(day)}. ${Number(month)}. ${year}`;
};
const formatEnDate = value => {
  const [year, month, day] = String(value).split('-');
  const monthName = new Intl.DateTimeFormat('en-GB', { month: 'long', timeZone: 'UTC' })
    .format(new Date(`${year}-${month}-01T00:00:00Z`));
  return `${Number(day)} ${monthName} ${year}`;
};

const now = new Date();
const czDisplayDate = new Intl.DateTimeFormat('cs-CZ', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Prague'
}).format(now).toLocaleUpperCase('cs-CZ');
const enDisplayDate = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric', month: 'long', year: 'numeric', timeZone: 'Europe/Prague'
}).format(now).toLocaleUpperCase('en-GB');
const latest = new Date(`${latestIssueDate}T00:00:00Z`);
const czMonths = ['ledna','února','března','dubna','května','června','července','srpna','září','října','listopadu','prosince'];
const latestCz = `${latest.getUTCDate()}. ${czMonths[latest.getUTCMonth()]} ${latest.getUTCFullYear()}`;
const latestEn = formatEnDate(latestIssueDate);

const latestPriority = new Map([
  ['doc-cz-mk-2026-08-12-mk-49467-2026-socns', 0],
  ['doc-cz-kpr-2026-08-12-4873-2026', 1],
  ['doc-cz-mv-2026-08-11-mv-127234-2-obp-2026', 2]
]);
const latestRecords = [...stateRecords]
  .sort((a, b) => String(b.issue_date).localeCompare(String(a.issue_date))
    || (latestPriority.get(a.id) ?? 999) - (latestPriority.get(b.id) ?? 999)
    || String(a.id).localeCompare(String(b.id)))
  .slice(0, 3);

const localizedCopy = {
  cs: {
    'doc-cz-mk-2026-08-12-mk-49467-2026-socns': 'Ministerstvo kultury potvrdilo, že nové řízení o registraci Konopné církve bylo zahájeno 26. června 2026.',
    'doc-cz-kpr-2026-08-12-4873-2026': 'KPR odmítla poskytnout součinnost při záměru vyvěsit konopnou standartu nad Pražským hradem.',
    'doc-cz-mv-2026-08-11-mv-127234-2-obp-2026': 'Ministerstvo vnitra odmítlo žádost Ganja For All Animals, z.s., podle § 11b informačního zákona.'
  },
  en: {
    'doc-cz-ns-2026-11-03-zin-208-2026-postoupeni': 'The Supreme Court forwarded the complaint against its information response to the Office for Personal Data Protection on 3 November 2026.',
    'doc-cz-pcr-pp-2026-08-14-ppr-43826-2-cj-2026-990210-pd': 'The Police Presidium’s Internal Control Office declared that it lacked subject-matter jurisdiction over the complaint concerning inactivity by the Institute of Criminalistics and transferred it to the office of the Institute’s director.',
    'doc-cz-mk-2026-08-12-mk-49467-2026-socns': 'The Ministry of Culture confirmed that the new registration proceeding for the Church of Cannabis began on 26 June 2026.',
    'doc-cz-kpr-2026-08-12-4873-2026': 'The Office of the President declined to assist with the plan to fly a cannabis standard above Prague Castle.',
    'doc-cz-mv-2026-08-11-mv-127234-2-obp-2026': 'The Ministry of the Interior refused the information request filed by Ganja For All Animals under Section 11b of the Czech Freedom of Information Act.'
  }
};
const englishInstitutionNames = new Map([
  ['CZ-PCR-PP', 'Police Presidium of the Czech Republic'],
  ['CZ-MK', 'Ministry of Culture'],
  ['CZ-KPR', 'Office of the President of the Republic']
]);

function detailHref(item) {
  return publicPath(item.public?.html || `listiny/${item.id}.html`);
}

function institutionName(item, lang) {
  const institution = institutionMap.get(item.institution_id) || {};
  if (lang === 'en') return englishInstitutionNames.get(item.institution_id) || institution.name_en || institution.name || institution.name_cs || item.institution_id;
  return institution.name_cs || institution.name || item.institution_id;
}

function latestSection(lang) {
  const isEn = lang === 'en';
  const cards = latestRecords.map(item => {
    const title = localizedCopy[lang][item.id] || item.user_title;
    const detail = isEn ? `news/04082026-010.html#en-${item.id}` : detailHref(item);
    const pdf = item.public?.pdf ? publicPath(item.public.pdf) : null;
    const pdfLabel = /(?:verejna-kopie|public-copy)\.pdf$/i.test(pdf || '') || /redacted|redigovan/i.test(`${item.public?.verification_status || ''} ${pdf || ''}`)
      ? (isEn ? 'Anonymised public PDF copy' : 'Anonymizovaná veřejná kopie PDF')
      : (isEn ? 'Original PDF' : 'Originální PDF');
    const pdfControl = pdf
      ? `<a class="latest-record-pdf" href="${escapeHtml(pdf)}" target="_blank" rel="noopener">${pdfLabel}</a>`
      : `<span class="latest-record-pending">${isEn ? 'Evidence page; PDF not yet public' : 'Evidenční stránka; PDF dosud není veřejné'}</span>`;
    return `<article class="latest-record-card" data-document-id="${escapeHtml(item.id)}"><p class="kicker">${escapeHtml(isEn ? formatEnDate(item.issue_date) : formatCzDate(item.issue_date))} · ${escapeHtml(institutionName(item, lang))}</p><h3><a href="${escapeHtml(detail)}"${isEn ? ' hreflang="en"' : ''}>${escapeHtml(title)}</a></h3><p class="latest-record-reference">${escapeHtml(item.reference || (isEn ? 'No separate reference number' : 'Bez samostatného č. j.'))}</p>${pdfControl}</article>`;
  }).join('');
  return `<section id="latest-records" class="latest-records" aria-label="${isEn ? 'Latest verified records' : 'Nejnovější ověřené listiny'}"><header><p class="section-label">${isEn ? 'LATEST VERIFIED RECORDS' : 'NEJNOVĚJŠÍ OVĚŘENÉ LISTINY'}</p><h2>${isEn ? `Canonical evidence memory through ${latestEn}` : `Kanonická důkazní paměť do ${latestCz}`}</h2><p>${isEn ? `${stateCount} state and public-institution records and ${activePdfCount} verified public PDFs are synchronized across all public surfaces.` : `${stateCount} listin státu a veřejných institucí je synchronizováno na všech veřejných plochách.`}</p></header><div class="latest-record-grid">${cards}</div></section>`;
}

function removeSectionById(html, id) {
  const marker = `id="${id}"`;
  const markerPos = html.indexOf(marker);
  if (markerPos === -1) return html;
  const start = html.lastIndexOf('<section', markerPos);
  if (start === -1) throw new Error(`Blok ${id} nemá počáteční <section>`);
  const token = /<section\b|<\/section>/g;
  token.lastIndex = start;
  let depth = 0;
  let match;
  while ((match = token.exec(html))) {
    if (match[0].startsWith('<section')) depth += 1;
    else depth -= 1;
    if (depth === 0) return html.slice(0, start) + html.slice(token.lastIndex);
  }
  throw new Error(`Blok ${id} nemá uzavírací </section>`);
}

function insertLatestAtMainStart(html, lang) {
  html = removeSectionById(html, 'latest-records');
  const main = /<main(?:\s[^>]*)?>/;
  if (!main.test(html)) throw new Error('Veřejná plocha nemá element <main>');
  return html.replace(main, match => `${match}${latestSection(lang)}`);
}

const update = async (path, transforms, lang, insertLatest = true) => {
  let html = await readFile(path, 'utf8');
  if (path.startsWith('web/kc/')) {
    html = html.replace(/<base\b[^>]*>/g, '');
    html = html.replace('<head>', '<head><base href="../">');
  }
  for (const [pattern, replacement, label, optional = false] of transforms) {
    if (!pattern.test(html)) {
      if (optional) continue;
      throw new Error(`${path}: nenalezen synchronizační bod ${label}`);
    }
    html = html.replace(pattern, replacement);
  }
  if (insertLatest) {
    if (!/href="(?:\/ai-advocate-evidence-lab\/)?latest-records\.css"/.test(html)) {
      html = html.replace('</head>', '<link rel="stylesheet" href="latest-records.css"></head>');
    }
    html = insertLatestAtMainStart(html, lang);
  }
  if (!/src="(?:\/ai-advocate-evidence-lab\/)?auto-translate\.js(?:\?v=[^"]*)?"/.test(html)) html = html.replace('</body>', '<script src="auto-translate.js" defer></script></body>');
  if (path.startsWith('web/kc/')) {
    html = html.replace('<base href="../">', '<base data-church-root="../">');
    html = html.replace(/\b(href|src)="(?!https?:|\/|#|mailto:)([^"]+)"/g, '$1="/ai-advocate-evidence-lab/$2"');
    html = html.replace('<base data-church-root="../">', '<base href="../">');
  }
  await writeFile(path, html, 'utf8');
};

await update('web/index.html', [
  [/data-current-date>[^<]+</, `data-current-date>${czDisplayDate}<`, 'jediné veřejné datum'],
  [/<span>Aktualizováno [^<]+<\/span>/i, '', 'duplicitní datum aktualizace', true],
  [/<a href="(?:#prave-ted|zpravy\/04082026-010\.html#[^"]+)">Právě teď<\/a>/, `<a href="${latestStateDecisionHref}">Právě teď</a>`, 'odkaz Právě teď na poslední rozhodnutí státu']
], 'cs');

await update('web/en.html', [
  [/data-current-date>[^<]+</, `data-current-date>${enDisplayDate}<`, 'datum'],
  [/<span>Updated [^<]+<\/span>/i, '', 'duplicitní datum aktualizace', true]
], 'en');

// Kanonická první lišta CannaInsider: nejnovější článek, archiv, soudy, podpora.
// Lhůty a ověřování listin se dočasně z veřejné navigace odstraňují.
{
  const navs = [
    ['web/index.html', `<nav class="nav"><a data-nav-current-article href="${currentArticleHrefCs}">Právě teď</a><a href="zpravy/index.html">Archiv zpráv</a><a href="#podpora">Podpořit</a></nav>`],
    ['web/en.html', `<nav class="nav" aria-label="Main sections"><a data-nav-current-article href="${currentArticleHrefEn}">Latest report</a><a href="news/index.html">News archive</a><a href="#support">Support</a></nav>`]
  ];
  for (const [file, nav] of navs) {
    let html = await readFile(file, 'utf8');
    if (!/<nav class="nav"[^>]*>[\s\S]*?<\/nav>/.test(html)) throw new Error(`${file}: chybí hlavní navigace`);
    html = html.replace(/<nav class="nav"[^>]*>[\s\S]*?<\/nav>/, nav);
    await writeFile(file, html, 'utf8');
  }
}

// Anglická titulní stránka musí mít stejnou redakční skladbu jako česká:
// článek → vyhledávač → další zprávy → termíny.
{
  const englishPath = 'web/en.html';
  let html = await readFile(englishPath, 'utf8');
  html = html
    .replace('<a href="#memory">Case memory</a>', '')
    .replace(/<aside class="quick-memory" id="memory">[\s\S]*?<\/aside>/, '')
    .replace('Lorraine Nolan with love. A call for a kiss from the governorate of the Protectorate of Böhmen und Groß Cannabis Mähren', 'Lorraine Nolan with love')
    .replaceAll('href="zpravy/07082026-011.html"', 'href="news/07082026-011.html"')
    .replaceAll('href="zpravy/25072026-007.html"', 'href="news/25072026-007.html"')
    .replaceAll('href="zpravy/24072026-006.html"', 'href="news/24072026-006.html"')
    .replaceAll('href="zpravy/04082026-010.html"', 'href="news/04082026-010.html"')
    .replace(/<a\b[^>]*>/g, tag => tag.includes('hreflang="cs"') ? tag.replace('href="news/04082026-010.html"', 'href="zpravy/04082026-010.html"') : tag)
    .replaceAll('Czech report and sources →', 'Report and controlling sources →')
    .replace('<p class="capability-status">International rollout</p><h3>Language selector</h3><ul><li>English is the international entry.</li><li>Additional languages will be generated from the same canonical content.</li><li>The selector should preserve article/document context.</li></ul>', '<p class="capability-status">Available now</p><h3>Language selector</h3><ul><li>English is the international editorial edition.</li><li>Portuguese and other languages are available through clearly labelled machine translation.</li><li>Czech official records and PDFs remain controlling.</li></ul>');
  if (!html.includes('data-shared-news-feed')) {
    const sharedNews = '<section class="shared-news-feed" aria-labelledby="shared-news-heading-en"><div class="news-section-head"><h2 id="shared-news-heading-en">Further current reports</h2><a href="news/index.html">Chronological archive →</a></div><div class="news-grid" data-shared-news-feed data-exclude-ids="04082026-010 24072026-006"></div></section>';
    if (!html.includes('<section class="deadline-watch"')) throw new Error('web/en.html: chybí bod pro vložení dalších aktuálních zpráv');
    html = html.replace('<section class="deadline-watch"', `${sharedNews}<section class="deadline-watch"`);
  }
  await writeFile(englishPath, html, 'utf8');
}

// Kanonická česká chronologie je živá veřejná plocha, proto její horní datum
// musí odpovídat témuž pražskému kalendářnímu dni jako titulní a církevní weby.
{
  const godotPath = 'web/zpravy/04082026-010.html';
  let html = await readFile(godotPath, 'utf8');
  html = html.replace(/(<header class="topline">\s*<span>)[^<]+/, `$1${czDisplayDate}`);
  await writeFile(godotPath, html, 'utf8');
}

const sisterFooters = [
  ['web/index.html', '<p class="sister-sites">Propojené weby: <a href="/ai-advocate-evidence-lab/kc/index.html">Konopná církev</a> · <a href="https://www.konopijelek.cz/" target="_blank" rel="noopener">Konopí je lék.cz</a></p>'],
  ['web/en.html', '<p class="sister-sites">Connected sites: <a href="/ai-advocate-evidence-lab/kc/en.html">Church of Cannabis</a> · <a href="https://www.konopijelek.cz/" target="_blank" rel="noopener">Konopí je lék.cz</a></p>'],
  ['web/kc/index.html', '<p class="sister-sites">Propojené weby: <a href="/ai-advocate-evidence-lab/index.html">CannaInsider.EU</a> · <a href="https://www.konopijelek.cz/" target="_blank" rel="noopener">Konopí je lék.cz</a></p>'],
  ['web/kc/en.html', '<p class="sister-sites">Connected sites: <a href="/ai-advocate-evidence-lab/en.html">CannaInsider.EU</a> · <a href="https://www.konopijelek.cz/" target="_blank" rel="noopener">Konopí je lék.cz</a></p>']
];
for (const [file, links] of sisterFooters) {
  let html = await readFile(file, 'utf8');
  html = html.replace(/<p class="sister-sites">[\s\S]*?<\/p>/g, '');
  if (!html.includes('</footer>')) throw new Error(`${file}: chybí footer pro propojení sesterských webů`);
  html = html.replace('</footer>', `${links}</footer>`);
  await writeFile(file, html, 'utf8');
}

const surfaces = [
  ['CannaInsider CZ', 'web/index.html'],
  ['CannaInsider international', 'web/en.html'],
];

for (const [label, path] of surfaces) {
  const html = await readFile(path, 'utf8');
  for (const stylesheet of ['styles.css', 'brand.css', 'latest-records.css']) {
    if (!new RegExp(`href="(?:/ai-advocate-evidence-lab/)?${stylesheet.replace('.', '\\.')}"`).test(html)) throw new Error(`${label}: chybí společný ${stylesheet}`);
  }
  if (!html.includes('class="topline"') || !html.includes('class="masthead"') || !html.includes('class="nav"')) {
    throw new Error(`${label}: chybí společná rámová komponenta`);
  }
  if (!html.includes('id="latest-records"')) throw new Error(`${label}: chybí synchronizovaný blok nejnovějších listin`);
  for (const item of latestRecords) {
    if (!html.includes(`data-document-id="${item.id}"`)) throw new Error(`${label}: chybí nejnovější listina ${item.id}`);
  }
}

for (const path of ['web/en.html']) {
  let html = await readFile(path, 'utf8');
  if (path === 'web/en.html' && !html.includes('src="live-dockets.js"')) {
    html = html.replace('</body>', '<script src="live-dockets.js" defer></script></body>');
    await writeFile(path, html, 'utf8');
  }
  if (!html.includes(`${stateCount} state and public-institution records`) || !html.includes(`${activePdfCount} verified public PDFs`)) {
    throw new Error(`${path}: anglická plocha není synchronizována s kanonickými počty`);
  }
}

const czHome = await readFile('web/index.html', 'utf8');
if (/Aktualizováno\s+\d/i.test(czHome)) throw new Error('Titulní stránka obsahuje zakázaný duplicitní údaj Aktualizováno');
if (!czHome.includes(`data-current-date>${czDisplayDate}<`)) throw new Error('Titulní stránka nemá dnešní kanonické datum');
const canonicalCz = await readFile('web/zpravy/04082026-010.html','utf8');
if (!canonicalCz.match(new RegExp(`<header class="topline">\\s*<span>${czDisplayDate.replaceAll('.', '\\.')}</span>`))) throw new Error('Česká kanonická chronologie nemá dnešní pražské datum');
// Independent church pages are generated from the approved selection.
await import('./build-church-pages.mjs');
await import('./validate-church-rendered.mjs');
console.log('CannaInsider synchronized; independent church CZ/EN projection validated.');
