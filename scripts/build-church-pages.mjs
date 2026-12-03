import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
const manifest = JSON.parse(await readFile('project-memory/church-selection-2026-12-03.json','utf8'));
await import('./validate-church-selection.mjs');
const root='/ai-advocate-evidence-lab/';
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const docs=manifest.documents.filter(d=>d.status==='reviewed').sort((a,b)=>String(b.issue_date).localeCompare(String(a.issue_date))||a.id-b.id);
for(const d of docs){assert.match(d.issue_date,/^\d{4}-\d{2}-\d{2}$/); assert.ok(d.title_cs&&d.title_en);}
for(const lang of ['cs','en']){
 const en=lang==='en', t=(cs,enText)=>en?enText:cs;
 const page=en?'en.html':'index.html';
 const list=docs.map(d=>'<li data-church-document-id="'+d.id+'"><time>'+esc(d.issue_date)+'</time> — <a href="'+root+esc(d.public_path)+'">'+esc(en?d.title_en:d.title_cs)+' (PDF)</a></li>').join('');
 const html='<!doctype html><html lang="'+lang+'"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><base href="'+root+'"><title>Universal Church of Cannabis</title><link rel="stylesheet" href="'+root+'styles.css"><link rel="stylesheet" href="'+root+'brand.css"><link rel="stylesheet" href="'+root+'shell-axis.css"></head><body class="church-site"><header class="masthead"><a class="church-brand" href="'+root+'kc/'+page+'"><img class="church-logo" src="'+root+'assets/konopna-cirkev-logo.jpg" alt=""><span class="church-brand-copy"><b>Universal Church of Cannabis</b></span></a></header><nav class="nav"><a href="'+root+'kc/index.html" lang="cs">Čeština</a><a href="'+root+'kc/en.html" lang="en">English</a><a href="#church-documents">'+t('Listiny','Documents')+'</a><a href="#articles">'+t('Články','Articles')+'</a><a href="'+root+page+'">CannaInsider</a><a href="https://www.konopijelek.cz/">Konopí je lék</a></nav><main><section id="church-documents" class="memory"><h1>'+t('Dokumenty církve','Church documents')+'</h1><p>'+t('Ověřené veřejné kopie','Verified public copies')+': '+docs.length+' / 36</p><ol>'+list+'</ol></section><section id="articles"><h2>'+t('Pastýřské listy a zprávy','Pastoral letters and news')+'</h2><p><a href="'+root+(en?'news':'zpravy')+'/15082026-012.html">'+t('Pastýřské listy – 15. srpna 2026','Pastoral letters – 15 August 2026')+'</a></p><p><a href="'+root+(en?'news':'zpravy')+'/index.html">'+t('Úplný archiv článků CannaInsider','Full CannaInsider article archive')+'</a></p><div data-shared-news-feed></div></section></main><footer>Universal Church of Cannabis</footer><script src="'+root+'news-feed.js" defer></script></body></html>';
 await writeFile('web/kc/'+page,html,'utf8');
}
console.log('Church templates generated: CZ and EN; '+docs.length+' reviewed documents.');
