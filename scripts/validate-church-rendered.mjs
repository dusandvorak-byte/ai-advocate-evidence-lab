import {readFile} from 'node:fs/promises';
import assert from 'node:assert/strict';
const m=JSON.parse(await readFile('project-memory/church-selection-2026-12-03.json','utf8'));
const docs=m.documents.filter(d=>d.status==='reviewed').sort((a,b)=>String(b.issue_date).localeCompare(String(a.issue_date))||a.id-b.id);
for(const [lang,file] of [['cs','index.html'],['en','en.html']]){
 const h=await readFile('web/kc/'+file,'utf8');
 assert.ok(h.includes('<html lang="'+lang+'">'));
 assert.ok(h.includes('<title>Universal Church of Cannabis</title>'));
 assert.deepEqual([...h.matchAll(/data-church-document-id="(\d+)"/g)].map(x=>Number(x[1])),docs.map(d=>d.id));
 assert.ok(!/state-love-shell|latest-record-card|JUSTICE-SLALOM:BEGIN|data-timer-id=/.test(h));
 assert.ok(h.includes('data-shared-news-feed'));
 assert.ok(h.includes('site-search.js'));
 assert.ok(h.includes('qr-dar-educational-cannabis-clinic.png'));
 for(const fragment of ['church-documents','articles']) assert.ok(h.includes('href="/ai-advocate-evidence-lab/kc/'+file+'#'+fragment+'"'));
 assert.ok(!/active stage is now the remonstrance|No ministerial decision on the remonstrance is evidenced|aktivní je nyní rozkladová fáze/.test(h));
 if(docs.some(d=>d.id===3)) assert.ok(h.includes('MK 66428/2026 OLP'));
 if(docs.some(d=>d.id===1)) assert.ok(h.includes(lang==='cs'?'nedokládá jeho doručení soudu':'does not establish service on the court'));
 for(const d of docs) assert.ok(h.includes('/ai-advocate-evidence-lab/'+d.public_path));
 const links=[...h.matchAll(/href="([^"]+\.pdf)"/g)].map(x=>x[1]);
 assert.deepEqual(links,docs.map(d=>'/ai-advocate-evidence-lab/'+d.public_path));
}
console.log('Church rendered CZ/EN parity and document scope: OK');
