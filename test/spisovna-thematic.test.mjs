import test from 'node:test';import assert from 'node:assert/strict';import {readFile} from 'node:fs/promises';
import {project,verifiedPublicationDate} from '../web/explorer/registry.mjs';import {slalomRows,courtRows,renderThematic,safeHref,acquireThematic,assertMembershipParity,auditedEditionJSON,PATHS,searchOverview,parseArticleArchive,searchArticles,acquireArticleIndex,godotRows} from '../web/explorer/thematic.mjs';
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
 assert.doesNotMatch(app,/Neveřejný náhled|statDocs|statCases|statSources|statUnknown/);assert.match(app,/DOCS.length\+searchText\(' veřejných listin',' public records'\)/);assert.match(app,/classList.add\('banner'\)/);assert.match(app,/role','alert'/);assert.match(app,/BATCH_OUTPUT_APPROVED = false/);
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
 assert.match(html,/<form id="homeSearchForm"[^>]*role="search"/);assert.match(html,/<label id="homeSearchLabel" for="homeQuery">Vyhledat kauzu, listinu nebo článek<\/label>/);assert.match(html,/<button id="homeSearchSubmit"[^>]*type="submit"/);
 assert.match(app,/searchOverview\(query,DOCS,cards,CASES,filterDocs\(\{query\}\)\)/);assert.match(app,/homeResultsHeading.*tabindex="-1"/);assert.match(app,/homeSearchForm.*addEventListener\('submit'/);assert.match(app,/data-home-all/);
 assert.match(app,/Poslední skutečně doložený krok na kartě/);assert.match(app,/esc\(stepKindLabel\(x\)\)/);assert.match(app,/esc\(x.note\)/);assert.match(app,/Godot online – co udělal stát/);assert.match(app,/Justiční slalom – co jsme podali my/);assert.match(app,/Datum zveřejnění<\/dt><dd>Ve veřejném registru není uvedeno/);assert.match(app,/Kontrola veřejné dostupnosti \(nikoli datum zveřejnění\)/);
});

test('public search gateways share same-origin q/lang route on both homepages, archives and current articles',async()=>{
 for(const prefix of ['../web/','../.release/cannainsider-web-source/'])for(const [path,lang] of [['index.html','cs'],['en.html','en'],['zpravy/index.html','cs'],['news/index.html','en'],['zpravy/15122026-014.html','cs'],['news/15122026-014.html','en']]){
  const html=await readFile(new URL(prefix+path,import.meta.url),'utf8');const anchor=lang==='cs'?'vyhledat':'search';assert.match(html,new RegExp('<form id="'+anchor+'" class="ci-global-search" action="/explorer/" method="get" role="search"'));
  assert.match(html,new RegExp('name="lang" value="'+lang+'"'));assert.match(html,/type="search" name="q" maxlength="200"/);assert.match(html,/flex-wrap:wrap/);assert.match(html,/focus-visible/);
 }
 const app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8');assert.match(app,/params.get\('q'\)/);assert.match(app,/searchParams.set\('lang',SEARCH_LANG\)/);assert.match(app,/searchParams.get\('lang'\)==='en'/);assert.match(app,/Articles and context \(not records\)/);assert.match(app,/title and summary search, not full text/);
});
test('registry search keeps exact English/Czech source titles, topics and institution labels, without inventing unknown names',()=>{
 const raw={documents:[{...a.documents[0],title_cs:'Český název',title_en:'English title'}]};const canon={documents:[{...b.documents[0],topics:['THCA']}]};
 const d=project(raw,canon,{institutions:[{id:'X',name:'Ministerstvo spravedlnosti',short_name:'MSp'}]})[0];assert.equal(d.titleCs,'Český název');assert.equal(d.titleEn,'English title');assert.deepEqual(d.topics,['THCA']);assert.deepEqual(d.institutionNames,['Ministerstvo spravedlnosti','MSp']);assert.equal(d.institutionId,'X');assert.deepEqual(project(raw,canon,{institutions:[{id:'X',name:'a'},{id:'X',name:'b'}]})[0].institutionNames,[]);
});
function fakeArchive(rows){return class {parseFromString(){const make=x=>({querySelector:q=>q==='h2 a[href]'?{textContent:x.title,getAttribute:()=>x.href}:q==='time[datetime]'?{getAttribute:()=>x.date}:null,querySelectorAll:()=>[{textContent:x.summary}]});return {querySelectorAll:()=>[{querySelectorAll:()=>rows.map(make)}]};}}}
test('article search merges only explicit archive IDs and preserves Czech fallback without inferred translation',()=>{
 const cs=parseArticleArchive('fixture','cs',fakeArchive([{href:'zpravy/15122026-014.html',date:'2026-12-15',title:'Charta 77',summary:'Dopis'},{href:'zpravy/07082026-011.html',date:'2026-08-07',title:'Lorraine Nolan',summary:'EUDA'}]));
 const en=parseArticleArchive('fixture','en',fakeArchive([{href:'news/15122026-014.html',date:'2026-12-15',title:'Charter 77',summary:'Letter'}]));assert.equal(searchArticles('Charter 77',cs,en,'en')[0].selected.path,'/news/15122026-014.html');assert.equal(searchArticles('Charta 77',cs,en,'cs')[0].selected.path,'/zpravy/15122026-014.html');
 const only=searchArticles('Lorraine Nolan',cs,en,'en')[0];assert.equal(only.selected.path,'/zpravy/07082026-011.html');assert.equal(only.selected.lang,'cs');assert.equal(only.en,undefined);
 for(const href of ['https://evil.example/zpravy/15122026-014.html','zpravy/../index.html','zpravy/15122026-014.html?other=1'])assert.throws(()=>parseArticleArchive('fixture','cs',fakeArchive([{href,date:'2026-12-15',title:'Bad',summary:'x'}])));
 assert.throws(()=>searchArticles('77',cs,[{...en[0],date:'2026-12-16'}],'en'),/Neshoda/);
});
test('article archive sources must agree on current Worker version before rendering',async()=>{
 const old=globalThis.fetch;try{globalThis.fetch=async p=>new Response('<html/>',{headers:{'content-type':'text/html','x-cannainsider-version':p==='/zpravy/index.html'?'12345678-1234-1234-1234-123456789abc':'ffffffff-ffff-ffff-ffff-ffffffffffff'}});await assert.rejects(acquireArticleIndex(),/rozdílné verze/);}finally{globalThis.fetch=old;}
});

test('publication verification is exact UTC plus Prague calendar date, never inferred from document or check date',()=>{
 const at='2026-12-22T23:30:17Z',date='2026-12-23';const verified={publication_verified_at:at,publication_verified_date:date};
 assert.deepEqual(verifiedPublicationDate(verified,{}),{at,date});assert.deepEqual(verifiedPublicationDate({public:verified},{}),{at,date});
 for(const source of [{},{publication_verified_at:at},{...verified,publication_verified_date:'2026-12-22'},{...verified,publication_verified_at:'2026-12-22T23:30:17+01:00'},{...verified,publication_verified_at:'2026-11-31T23:30:17Z'},{...verified,public:{...verified,publication_verified_at:'2026-12-22T22:30:17Z'}}])assert.equal(verifiedPublicationDate(source,{}),null);
 assert.equal(verifiedPublicationDate(verified,{publication_verified_date:'2026-12-22'}),null);
 const candidate={documents:[{...b.documents[0],...verified}]};const row=project(a,candidate)[0];assert.equal(row.date,'2026-01-01');assert.deepEqual(row.publicationVerification,{at,date});
});
test('mobile search/navigation target rules are 44px and wrapping, with scoped result labels',async()=>{
 const css=await readFile(new URL('../web/explorer/spisovna.css',import.meta.url),'utf8'),app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8');
 assert.match(css,/@media\(max-width:760px\)\{\s*\.search-wrap\{flex-wrap:wrap\}/);assert.match(css,/\.navgroup button[^{}]*#homeResults \.doc-title[^{}]*#homeArticleResults \.doc-title[^{}]*\{min-height:44px/);assert.match(css,/overflow-wrap:anywhere/);
 assert.match(app,/Zveřejnění ověřeno/);assert.match(app,/Nejde o datum prvního zveřejnění/);assert.match(app,/Ověření UTC/);
});
test('document date provenance is not inferred from context, receipt or publication',async()=>{
 const context={...b.documents[0],timeline_date:'2026-03-03',timeline_date_basis:'dated covering letter'};
 const row=project(a,{documents:[context]})[0];assert.equal(row.date,'2026-01-01');assert.equal(row.timelineDate,'2026-03-03');assert.equal(row.timelineDateBasis,'dated covering letter');assert.equal(row.dateContext,null);assert.equal(project(a,{documents:[{...context,timeline_date:'2026-02-31'}]})[0].timelineDate,null);
 const app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8'),registry=await readFile(new URL('../web/explorer/registry.mjs',import.meta.url),'utf8');
 assert.match(app,/Kontextové datum v registru/);assert.match(app,/Údaj o doručení není datum odeslání/);assert.match(app,/fmt\(doc.verifiedIssueDate\|\|\(doc.dateContext\?null:doc.date\)\)/);
 for(const label of ['Datum vytvoření PDF','Datum podpisu nebo odeslání nedoloženo','Datum dávky policejní odpovědi','Samostatné datum vydání přílohy nedoloženo','Datum průvodní listiny MSp'])assert.ok(registry.includes(label));
});

test('Godot counts distinct exact incoming registry IDs, not decisions, and labels a partial chronology',()=>{
 const rows=[{id:'one',kind:'state_record'},{id:'two',kind:'official_response'},{id:'three',kind:'court_order'}].map(d=>({...d,submissionSide:'incoming_from_state_or_public_institution',date:'2026-05-01',caseIds:[],title:d.id}));
 function parser(ids){return class {parseFromString(){return {querySelector:()=>null,querySelectorAll:()=>[{querySelectorAll:()=>ids.map(id=>({getAttribute:()=>id,querySelectorAll:()=>Array.from({length:7},()=>({textContent:'text',querySelectorAll:()=>[]}))}))}]};}}}
 const all=godotRows('synthetic',rows,parser(rows.map(d=>d.id)));assert.equal(all.complete,true);assert.equal(all.registryIncoming,3);assert.deepEqual(all.registryCounts,{state_record:1,official_response:1,court_order:1});assert.match(renderThematic('godot',all),/nejde o počet rozhodnutí|ne počet rozhodnutí/);
 const partial=godotRows('synthetic',rows,parser(['one']));assert.equal(partial.complete,false);assert.equal(partial.registryIncoming,3);assert.match(renderThematic('godot',partial),/úplnost vůči živému registru není potvrzena/);
});
test('Charter original transcript bytes preserved in both reviewed authored and retained pages',async()=>{
 const {createHash}=await import('node:crypto');
 for(const prefix of ['../web/','../.release/cannainsider-web-source/'])for(const [path,hash,href] of [['zpravy/15122026-014.html','7f96bcc32f34ddba97f1f660a38a2575a739508ca534587d1173860a02e1d8e6','/#podpora'],['news/15122026-014.html','a97be7fa7c01df3cdc200e77e4e69231c9c62ea375be0e95a74bbf994f94a48b','/en.html#support']]){
  const body=await readFile(new URL(prefix+path,import.meta.url),'utf8'),pre=body.match(/<pre>.*?<\/pre>/gs);assert.equal(pre.length,1);assert.equal(createHash('sha256').update(pre[0]).digest('hex'),hash);assert.ok(body.includes('<a class="ci-charter-support" href="'+href+'">'));assert.match(body,/ci-charter-reading-enhancement/);assert.match(body,/normalized\(added.join/);
 }
});
test('Godot three known Czech legacy aliases correct before fetch and working English stays untouched',async()=>{
 const {runInNewContext}=await import('node:vm');const source=await readFile(new URL('../web/live-dockets.js',import.meta.url),'utf8');
 const prefix=source.slice(0,source.indexOf('(async () => {')),repair=runInNewContext(prefix+'\nrepairKnownGodotFallbackLinks',{URL});
 const ids=['doc-cz-dd-2026-08-15-zadost-soucinnost-osz-prostejov','doc-cz-dd-2026-08-15-seste-doplneni-predzalobni-vyzvy-nsz','doc-cz-dd-2026-08-15-doplneni-dohledu-vsz-praha-olomouc'];
 for(const origin of ['https://cannainsider.eu','https://www.cannainsider.eu']){
  const untouched=['/news/04082026-010.html#en-'+ids[1],'/zpravy/04082026-010.html#unknown','https://evil.example/zpravy/04082026-010.html#'+ids[0]];
  const rows=[...ids.map(id=>'zpravy/04082026-010.html#'+id),...untouched].map(href=>({href,getAttribute(){return this.href},setAttribute(_,v){this.href=v}}));repair({querySelectorAll:()=>rows},origin);assert.deepEqual(rows.map(x=>x.href),[...ids.map(id=>'/explorer/?view=all#'+id),...untouched]);
 }
 assert.ok(source.indexOf('repairKnownGodotFallbackLinks(document, location.origin)')<source.indexOf('await fetch'));assert.match(source,/Historický záložní přehled \(197 řádků\)/);
});
