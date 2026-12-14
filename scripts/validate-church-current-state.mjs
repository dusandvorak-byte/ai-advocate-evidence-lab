import { readFile } from 'node:fs/promises';

const fail = message => { throw new Error(`CHURCH-CURRENT-STATE-GATE: ${message}`); };
const manifest = JSON.parse(await readFile('project-memory/document-sources.json','utf8'));
const documents = new Map();
for (const source of manifest.sources || []) {
  const payload = JSON.parse(await readFile(source.path,'utf8'));
  for (const item of payload.documents || []) {
    const previous = documents.get(item.id) || {};
    documents.set(item.id,{...previous,...item,public:{...(previous.public||{}),...(item.public||{})}});
  }
}

const decisionId = 'doc-cz-mk-2026-08-31-mk-53547-2026-socns';
const statementId = 'doc-cz-mk-2026-08-31-mk-53559-2026-socns';
const remonstranceId = 'doc-cs-dd-2026-09-01-slalom-augsep-022';
const remonstrancePdf = 'documents/justice-slalom/2026-09/022-podani-2026-09-01.pdf';

const decision = documents.get(decisionId);
const statement = documents.get(statementId);
const remonstrance = documents.get(remonstranceId);
if (!decision || !statement || !remonstrance) fail('chybí usnesení, sdělení nebo rozklad v kanonickém registru');
if (decision.issue_date !== '2026-08-31' || statement.issue_date !== '2026-08-31') fail('nesprávné datum aktuálních listin Ministerstva kultury');
if (remonstrance.issue_date !== '2026-09-01' || remonstrance.received_date !== '2026-09-01') fail('rozklad nemá datum podání/doručení 1. 9. 2026');
if (remonstrance.document_type !== 'appeal') fail('rozklad není kanonicky veden jako opravný prostředek');
if (!remonstrance.relations?.some(rel => rel.type === 'reakce_na' && rel.target_id === decisionId)) fail('rozklad není kanonicky propojen jako reakce na MK 53547/2026 SOCNS');
if (remonstrance.public?.pdf !== remonstrancePdf) fail('rozklad nemá přímý veřejný PDF důkaz');

const timers = JSON.parse(await readFile('project-memory/process-timers.json','utf8'));
const timer = timers.timers?.find(item => item.id === 'timer-admin-mk-2026-07-22');
if (!timer) fail('chybí interní procesní větev Ministerstva kultury');
if (timer.status !== 'active_remonstrance_stage' || timer.start_date !== '2026-09-01') fail('interní procesní větev není v aktivní rozkladové fázi od 1. 9. 2026');
if (timer.href !== `zpravy/04082026-010.html#${decisionId}`) fail('interní procesní větev nevede na přesnou listinu MK 53547/2026');

const churchCz = await readFile('web/kc/index.html','utf8');
const churchEn = await readFile('web/kc/en.html','utf8');
const godotCz = await readFile('web/zpravy/04082026-010.html','utf8');
const godotEn = await readFile('web/news/04082026-010.html','utf8');

const czDecisionHref = `/ai-advocate-evidence-lab/zpravy/04082026-010.html#${decisionId}`;
const enDecisionHref = `/ai-advocate-evidence-lab/news/04082026-010.html#en-${decisionId}`;
const publicPdfHref = `/ai-advocate-evidence-lab/${remonstrancePdf}`;

// Historical CannaInsider relationships stay validated below.
// The current church surface has its own selected-document contract.
await import('./validate-church-rendered.mjs');

const czDecisionStart = godotCz.indexOf(`<tr id="${decisionId}"`);
const enDecisionStart = godotEn.indexOf(`<tr id="en-${decisionId}"`);
if ([czDecisionStart,enDecisionStart].some(x=>x<0)) fail('MK 53547/2026 chybí jako hlavní řádek v CZ/EN tabulce');
const czDecisionEnd = godotCz.indexOf('</tr>',czDecisionStart);
const enDecisionEnd = godotEn.indexOf('</tr>',enDecisionStart);
const czDecisionRow = godotCz.slice(czDecisionStart,czDecisionEnd+5);
const enDecisionRow = godotEn.slice(enDecisionStart,enDecisionEnd+5);
if (godotCz.includes(`<tr id="${remonstranceId}"`) || godotEn.includes(`<tr id="en-${remonstranceId}"`)) fail('rozklad se nesmí zobrazovat jako samostatný hlavní řádek Státu lásky čas');
if (!czDecisionRow.includes(`data-related-document-id="${remonstranceId}"`) || !czDecisionRow.includes(remonstrancePdf)) fail('CZ Godot neuvádí rozklad jako opravný prostředek u rozhodnutí MK');
if (!enDecisionRow.includes(`data-related-document-id="${remonstranceId}"`) || !enDecisionRow.includes(remonstrancePdf)) fail('EN Godot neuvádí rozklad jako opravný prostředek u rozhodnutí MK');

console.log('Konopná církev: rozhodnutí MK je hlavní řádek; rozklad je vztahově uveden jako opravný prostředek; CZ/EN parita OK.');
