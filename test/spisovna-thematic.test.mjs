import test from 'node:test';import assert from 'node:assert/strict';import {readFile} from 'node:fs/promises';
import {project} from '../web/explorer/registry.mjs';import {slalomRows,courtRows,renderThematic,safeHref,acquireThematic,assertMembershipParity,auditedEditionJSON,PATHS,searchOverview} from '../web/explorer/thematic.mjs';
const sha='a'.repeat(64),id='synthetic-one',p='/documents/test.pdf',schema_version='1.0';
const a={documents:[{id,pdf:p,sha256:sha,issue_date:'2026-01-01',institution_id:'X'}]}, b={documents:[{id,issue_date:'2026-01-01',institution_id:'X',case_ids:['case-one','15 Nt 3104/2026'],public:{pdf:p.slice(1),html:'listiny/test.html',sha256:sha}}]};
const docs=project(a,b);
test('registry case identities are N:M, including canonical docket strings, with distinct public HTML and PDF',()=>{
 assert.deepEqual(docs[0].caseIds,['case-one','15 Nt 3104/2026']);assert.equal(docs[0].url,p);assert.equal(docs[0].html,'/listiny/test.html');
 const wrong=structuredClone(b);wrong.documents[0].public.sha256='b'.repeat(64);assert.throws(()=>project(a,wrong),/hash/);wrong.documents[0].public.pdf=null;assert.throws(()=>project(a,wrong),/availability/);
});
test('Slalom matches independent original table; rejects missing, duplicate, wrong recipient, version, role, hash and order',()=>{
 const row={id:'r1',document_id:id,recipient_id:'X',recipient_order:0,role:'primary',date:'2026-01-01',pdf:p,pdf_sha256:sha};const second={...row,id:'r2',recipient_id:'Y',role:'copy',recipient_order:1};const original=[row,second];const source={schema_version,filings:1,rows:[row,second]};
 const v=slalomRows(source,docs,original);assert.equal(v.length,2);assert.match(renderThematic('slalom',v),/data-projection-id="r2"/);
 for(const rows of [[row],[row,row],[row,{...second,recipient_id:'X'}],[row,{...second,pdf_sha256:'b'.repeat(64)}],[row,{...second,role:'made-up'}],[row,{...second,recipient_order:2}],[row,{...second,recipient_order:0}]])assert.throws(()=>slalomRows({...source,rows},docs,original));
 assert.throws(()=>slalomRows({...source,schema_version:'unexpected'},docs,original));assert.throws(()=>slalomRows(source,docs,[row]),/Neshoda/);
 assert.equal(slalomRows(source,docs,original).length,2,'recovery does not duplicate or use stale rows');
});
test('Slalom Czech role labels, document date, source pending count and no inferred role or ordinal',()=>{
 const row={id:'r1',document_id:id,recipient_id:'X',recipient_cs:'Instituce X',recipient_order:0,role:'primary',date:'2026-01-01',pdf:p,pdf_sha256:sha};
 const roles=['primary','copy','simultaneous','through'];const rows=roles.map((role,i)=>({...row,id:'r'+i,recipient_id:'I'+i,recipient_order:i,role}));
 const source={schema_version,filings:1,rows,projection_pending_count:1};const v=slalomRows(source,docs,rows);const html=renderThematic('slalom',v);
 for(const label of ['Hlavní adresát','Na vědomí','Současně','Prostřednictvím','Datum listiny'])assert.match(html,new RegExp(label));
 assert.match(html,/Čekající záznamy mimo přehled podle zdroje: 1/);assert.doesNotMatch(html,/<small>(?:primary|copy|simultaneous|through|I0)/);assert.doesNotMatch(html,/ · 0<\/small>/);
 assert.match(renderThematic('slalom',slalomRows({schema_version,filings:1,rows},docs,rows)),/Zdroj neuvádí počet nezařazených/);
 for(const value of [-1,1.5,'1',2])assert.throws(()=>slalomRows({...source,projection_pending_count:value},docs,rows),/čekajících/);
 const wrong=rows.map(r=>({...r,date:'2026-01-02'}));assert.throws(()=>slalomRows({...source,rows:wrong},docs,wrong),/Neshoda listiny/);
});
test('Slalom JSON and original table must come from the same Worker version before projecting',async()=>{
 const original=globalThis.fetch;try{globalThis.fetch=async p=>new Response(p===PATHS.slalom?'{}':'<html/>',{headers:{'content-type':p===PATHS.slalom?'application/json':'text/html','x-cannainsider-version':p===PATHS.slalom?'12345678-1234-1234-1234-123456789abc':'ffffffff-ffff-ffff-ffff-ffffffffffff'}});await assert.rejects(acquireThematic('slalom',docs),/rozdílné verze/);}finally{globalThis.fetch=original;}
});
function sources(){return [{schema_version,rows:[{id:'one',case_ids:['case-one'],godot_document_ids:[id],slalom_document_ids:[]}]},{schema_version,rows:[{docket_id:'one',case_ids:['case-one'],counts:{incoming:1,outgoing:0,total:1},groups:[{id:'incoming',items:[{document_id:id,href:p,link_kind:'pdf'}]},{id:'outgoing',items:[]}]}]},{schema_version,counts:{incoming:0,outgoing:0,archival:1,total:1},groups:[{id:'incoming_nsz',items:[]},{id:'outgoing_to_nsz',items:[]},{id:'historical_archive',items:[{archive_reference_id:'context-only',title_cs:'Historický záznam',href:'https://example.org/archive',link_kind:'archive'}]}]}];}
test('court preserves contextual no-ID records without fabricating a joining record',()=>{
 const [active,court,nsz]=sources();const c=courtRows(active,court,nsz,docs,{court:structuredClone(court),nsz:structuredClone(nsz)});assert.equal(c.branches[0].groups[0].items[0].doc.id,id);assert.equal(c.nszGroups[2].items[0].doc,null);assert.match(renderThematic('courts',c),/Historický kontext bez ID/);assert.throws(()=>safeHref('javascript:alert(1)'));
});
test('courts and NSZ fail closed on missing member, group, version, mismatch or duplicate',()=>{
 for(const mutate of [s=>s[1].rows[0].groups[0].items.pop(),s=>s[1].rows[0].groups.pop(),s=>s[1].rows[0].case_ids=['different'],s=>s[1].rows[0].docket_id='other',s=>s[1].schema_version='x',s=>s[1].rows[0].groups[0].items.push(s[1].rows[0].groups[0].items[0]),s=>s[2].groups[2].items.pop()]){const v=sources();const independent=sources();mutate(v);assert.throws(()=>courtRows(...v,docs,{court:independent[1],nsz:independent[2]}));}
 const v=sources(),independent=sources();assert.equal(courtRows(...v,docs,{court:independent[1],nsz:independent[2]}).branches.length,1);
});

test('consistent truncation, same-count substitution and wrong group reject against independent fixture; restored source succeeds',()=>{
 const original=sources(), reference={court:original[1],nsz:original[2]};
 const second={...docs[0],id:'different-existing-doc',url:'/documents/second.pdf'};const both=[...docs,second];
 const runs=[
  v=>{v[1].rows[0].groups[0].items.pop();v[1].rows[0].counts={incoming:0,outgoing:0,total:0};},
  v=>{v[2].groups[2].items.pop();v[2].counts={incoming:0,outgoing:0,archival:0,total:0};},
  v=>{const item=v[1].rows[0].groups[0].items[0];item.document_id=second.id;item.href=second.url;},
  v=>{const row=v[1].rows[0];row.groups[1].items.push(row.groups[0].items.pop());row.counts={incoming:0,outgoing:1,total:1};},
  v=>{v[2].groups[2].items[0].archive_reference_id='different-context';},
  v=>{v[2].groups[2].items[0].href='https://example.org/other-archive';}
 ];
 for(const mutate of runs){const v=sources();mutate(v);assert.throws(()=>courtRows(...v,both,reference),/Neshoda přesných členství/);}
 const restored=sources();assert.equal(courtRows(...restored,docs,reference).branches.length,1);
});
test('without exact independently verified same-edition bytes, withhold court/NSZ view including browser entry point',async()=>{
 assert.throws(()=>courtRows(...sources(),docs),{code:'PROJECTION_COMPLETENESS_UNVERIFIED'});
 await assert.rejects(auditedEditionJSON(PATHS.index,new TextEncoder().encode(JSON.stringify(sources()[1]))),{code:'PROJECTION_COMPLETENESS_UNVERIFIED'});
 const original=globalThis.fetch;try{globalThis.fetch=async()=>new Response('{}',{headers:{'content-type':'application/json','x-cannainsider-version':'12345678-1234-1234-1234-123456789abc'}});await assert.rejects(acquireThematic('courts',docs),{code:'PROJECTION_COMPLETENESS_UNVERIFIED'});}finally{globalThis.fetch=original;}
});
test('public landing exposes only compact truthful registry status, with no technical statistics cards or export enablement',async()=>{
 const html=await readFile(new URL('../web/explorer/index.html',import.meta.url),'utf8'), app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8');
 assert.match(html,/<div class="topline"><a class="btn" href="\/" aria-label="Zpět na hlavní stránku CannaInsider.eu">← Zpět na CannaInsider.eu<\/a>/);
 assert.match(html,/id="registryStatusRow" class="muted"/);assert.match(html,/id="liveStatusTime" hidden/);assert.match(html,/id="refreshView"/);assert.match(html,/Soudní přehled – ověřený archiv/);
 assert.doesNotMatch(html,/class="stats"|id="stat(?:Docs|Cases|Sources|Unknown)"|Souhrn pilotu|Aktivní řízení \(nový přehled nedostupný\)/);
 assert.doesNotMatch(app,/Neveřejný náhled|statDocs|statCases|statSources|statUnknown/);assert.match(app,/DOCS.length\+' veřejných listin'/);assert.match(app,/classList.add\('banner'\)/);assert.match(app,/role','alert'/);assert.match(app,/BATCH_OUTPUT_APPROVED = false/);
 assert.match(html,/id="exportTop"[^>]*disabled/);assert.match(html,/id="printSelected" disabled/);
});

test('case-home search distinguishes curated cards, canonical IDs, themes and matching documents',()=>{
 const alpha={id:'a',caseIds:['case-a'],caseId:'MET',title:'Výzva',agency:'Městský soud v Praze'};const beta={id:'b',caseIds:['case-b'],caseId:'',title:'Příloha'};
 const cards=[{key:'alpha',reference:'18 A 23/2026',title:'Žaloba',about:'Řízení',authority:'Ministerstvo spravedlnosti',exactCaseId:'case-a',groups:[{steps:[['a','Výzva soudu','Poznámka']]}]}];const themes=[{id:'MET',name:'Metodiky',desc:'Odpovědi'}];
 const result=searchOverview('ministerstvo',[alpha,beta],cards,themes,[alpha]);assert.deepEqual(result.cards.map(c=>c.key),['alpha']);assert.deepEqual(result.themes.map(c=>c.id),['MET']);assert.deepEqual(result.caseIds,[]);assert.deepEqual(result.documents,[alpha]);
 const exact=searchOverview('case-b',[alpha,beta],cards,themes,[beta]);assert.deepEqual(exact.cards,[]);assert.deepEqual(exact.caseIds,[{id:'case-b',count:1}]);assert.deepEqual(exact.documents,[beta]);assert.deepEqual(searchOverview(' ',[alpha,beta],cards,themes,[alpha]).documents,[]);
});
test('home search is native keyboard-accessible and case summary, Godot/Slalom and publication date remain truthful',async()=>{
 const html=await readFile(new URL('../web/explorer/index.html',import.meta.url),'utf8'),app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8');
 assert.match(html,/<form id="homeSearchForm"[^>]*role="search"/);assert.match(html,/<label for="homeQuery">Vyhledat kauzu nebo listinu<\/label>/);assert.match(html,/<button id="homeSearchSubmit"[^>]*type="submit"/);
 assert.match(app,/searchOverview\(query,DOCS,cards,CASES,filterDocs\(\{query\}\)\)/);assert.match(app,/homeResultsHeading.*tabindex="-1"/);assert.match(app,/homeSearchForm.*addEventListener\('submit'/);assert.match(app,/data-home-all/);
 assert.match(app,/Poslední skutečně doložený krok na kartě/);assert.match(app,/esc\(stepKindLabel\(x\)\)/);assert.match(app,/esc\(x.note\)/);assert.match(app,/Godot online – co udělal stát/);assert.match(app,/Justiční slalom – co jsme podali my/);assert.match(app,/Datum zveřejnění<\/dt><dd>Ve veřejném registru není uvedeno/);assert.match(app,/Kontrola veřejné dostupnosti \(nikoli datum zveřejnění\)/);
});
