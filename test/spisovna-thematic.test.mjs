import test from 'node:test';import assert from 'node:assert/strict';import {readFile as readBytes} from 'node:fs/promises';
import {project,verifiedPublicationDate,classifyRecord,classificationSummary} from '../web/explorer/registry.mjs';import {slalomRows,courtRows,renderThematic,safeHref,acquireThematic,assertMembershipParity,auditedEditionJSON,PATHS,searchOverview,parseArticleArchive,searchArticles,acquireArticleIndex,godotRows,reviewedPartyContext} from '../web/explorer/thematic.mjs';

import {createHash} from 'node:crypto';
import {spawnSync} from 'node:child_process';
const reviewedFiles=Object.freeze({"explorer/app.mjs":["50216985fddb97c469f2d992208ce3a013ce29fa35deddbe9df23acdb3f3b589","ac09e1f29b453d4da38bb08175561dde176b68f8db25f4596fd3c1f662cb70a2"],"explorer/thematic.mjs":["361e80b1fe1c32c9dad3929627baf97debca66ac57704ef4a1178b09294e2954","eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b"],"explorer/registry.mjs":["b077565536a5866a920cfdcdd3a5cfbd9873c42c58189298194faa375e05a667","97e413a65bbc35f9c3e3b2d184c89c371fc5c3583551160036918c631bcac299"],"live-dockets.js":["800044e26963c57e5860b4b5b70969b5620ec632d5aac30142a87d89cf48048d","7cadcb88d297c626af90c75b4e0930bb5347bb05f25dce5030a774638a71fd4f"],"explorer/document-evidence.mjs":["97dc78d2fc7200d1f5f20cca908d8ed5734ba9b299c478f16dd6571a150516c7","add87a014bb68d51593310cb405b2dd2ed1fb16e9ba71dae805328a75a3ebc0b"],"explorer/case-cards.mjs":["f42c1c2f946b54ee6129bf30229c32981a7b91a915070e7bbad1fbbb89ee7ca8","74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f"],"explorer/curated-labels.mjs":["7ee8e8b2bbdd90f989704e8730b9782e86070cbcf63468dc35eb9ca9748c46b9","5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b"],"explorer/spisovna.css":["b16918f2569305a732a2188e2f4eeab631aa198400e5a155a126c9c9016d7390","0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029"],"site-search.js":["9f9af08ff5b8ff3bd1ee9344b7f7cd3ade57e0f1b360f6ed708e44a04683fbfc","57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9"]});
const digest=b=>createHash('sha256').update(b).digest('hex');
const expectedOptions=['--charset=utf8','--target=esnext','--legal-comments=inline','--minify'];
const lexicalSources=new Map();
let review;
function verifyCompact(){
 return review??=(async()=>{
  const deployed=await Promise.all(Object.keys(reviewedFiles).map(async p=>[p,await readBytes(new URL('../web/'+p,import.meta.url))]));
  if(!deployed.some(([p,b])=>digest(b)===reviewedFiles[p][1]))return false;
  const esbuild=process.env.CANNAINSIDER_REVIEW_ESBUILD;
  assert(esbuild,'Exact compact-generation validation requires the protected esbuild 0.28.2 path');
  const version=spawnSync(esbuild,['--version'],{encoding:'utf8'});
  assert.equal(version.status,0);assert.equal(version.stdout.trim(),'0.28.2');
  for(const [p,live] of deployed){
   const [authoredHash,compiledHash]=reviewedFiles[p];
   const input=await readBytes(new URL('../ops/release-pipeline/r8.1-authored/'+(p==='explorer/thematic.mjs'?'thematic.r81-04.mjs':p==='explorer/app.mjs'?'app.classification-v1.mjs':p==='explorer/registry.mjs'?'registry.classification-v1.mjs':p.split('/').pop()),import.meta.url));
   assert.equal(digest(input),authoredHash,'exact readable source differs: '+p);
   assert.equal(digest(live),compiledHash,'exact runtime candidate differs: '+p);
   const pin=await readBytes(new URL('../.release/cannainsider-web-source/'+p,import.meta.url));
   assert.deepEqual(pin,live,'runtime/pin differs: '+p);
   const result=spawnSync(esbuild,[p.endsWith('.css')?'--loader=css':'--loader=js',...expectedOptions],{input,maxBuffer:2*1024*1024});
   assert.equal(result.status,0,String(result.stderr));assert.deepEqual(result.stdout,live,'recompiled bytes differ: '+p);
   lexicalSources.set(new URL('../web/'+p,import.meta.url).href,input);
  }
  return true;
 })();
}
async function readFile(url,options){
 await verifyCompact();
 const known=lexicalSources.get(url.href);
 if(!known)return readBytes(url,options);
 return typeof options==='string'?known.toString(options):known;
}
test('exact compact bytes deterministically rebuild from reviewed readable source and match immutable pins',async()=>{
 await verifyCompact();
});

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
test('author-attested addressee and exact police subunit stay visible without claiming delivery',()=>{
 const rows=[{id:'one--X',document_id:id,recipient_id:'X',recipient_order:0,role:'simultaneous',date:'2026-01-01',pdf:p,pdf_sha256:sha,recipient_cs:'Instituce',recipient_unit_cs:'Územní odbor Prostějov',recipient_basis:'owner_attestation',subject_cs:'Podání',number:1}];
 const html=renderThematic('slalom',slalomRows({schema_version,filings:1,rows,projection_pending_count:0},docs,rows));
 assert.match(html,/Územní odbor Prostějov/);
 assert.match(html,/Adresát dle potvrzení autora; doručení nedoloženo/);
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
 assert.match(app,/Poslední skutečně doložený krok na kartě/);assert.match(app,/esc\(stepKindLabel\(x\)\)/);assert.match(app,/esc\(x.note\)/);assert.match(app,/Godot online – co udělal stát/);assert.match(app,/Justiční slalom – co jsme podali my/);assert.match(app, /Datum zveřejnění<\/dt><dd>Ve veřejném registru není uvedeno|<dt>'\+searchText\("Datum zveřejnění","Publication date"\)\+'<\/dt><dd>'\+searchText\("Ve veřejném registru není uvedeno","Not recorded in the public register"\)/);assert.match(app,/Kontrola veřejné dostupnosti \(nikoli datum zveřejnění\)/);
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
 const repairCall=source.indexOf('repairKnownGodotFallbackLinks(document, location.origin)');
 // The first browser I/O is stylesheet insertion; canonical data I/O has
 // moved to lazy module imports. A missing marker is not a valid ordering.
 const boundaries=[
  'ensureStylesheet(`/ai-advocate-evidence-lab/${cssHref}`);',
  "import('/explorer/registry.mjs')",
  "import('/explorer/thematic.mjs')"
 ];
 assert.ok(repairCall>=0,'synchronous fallback repair invocation must be present');
 for(const boundary of boundaries){
  const at=source.indexOf(boundary);
  assert.ok(at>=0,`missing source I/O boundary: ${boundary}`);
  assert.ok(repairCall<at,`fallback repair must precede ${boundary}`);
 }
 assert.match(source,/Historický záložní přehled \(197 řádků\)/);
});

test('all-time canonical archives keep unique records, explicit cases and unavailable secondary projections separate',async()=>{
 const {archiveDocs,renderCanonicalArchive,canonicalCaseCatalog,renderCanonicalCases}=await import('../web/explorer/thematic.mjs');
 const state='incoming_from_state_or_public_institution',out='outgoing_from_user_or_alliance';
 const d=[{id:'state-attachment',kind:'state_record_attachment',submissionSide:state,date:null,timelineDate:'2026-12-01',caseIds:['A','B'],title:'State attachment'},
 {id:'old-state',kind:'court_order',submissionSide:state,date:'2021-01-01',caseIds:['A'],title:'Old court document'},
 {id:'filing-one',kind:'user_submission',submissionSide:out,date:'2026-07-01',caseIds:['B'],title:'Filing one',url:'/documents/filing.pdf'},
 {id:'filing-two',kind:'appeal',submissionSide:out,date:'2026-12-01',caseIds:[],title:'Other filing'},
 {id:'unknown',kind:'state_record_attachment',submissionSide:'',caseIds:[],title:'Unclassified'}];
 assert.deepEqual(archiveDocs('godot',d).map(x=>x.id),['state-attachment','old-state']);
 assert.equal(archiveDocs('slalom',d).length,2);
 const s=renderCanonicalArchive('slalom',d,[{document_id:'filing-one'},{document_id:'filing-one'}],'cs');
 assert.equal([...s.matchAll(/data-archive-id=/g)].length,2);assert.match(s,/1 listin ve specializovaném přehledu · 1 mimo něj/);
 const unavailable=renderCanonicalArchive('godot',d,null,'cs');
 assert.match(unavailable,/Specializovaný přehled nyní nelze ověřit/);assert.match(unavailable,/Soudní listina/);assert.match(unavailable,/Datum listiny nedoloženo/);assert.doesNotMatch(unavailable,/data-archive-id="unknown"/);
 assert.equal(canonicalCaseCatalog(d).length,2);assert.match(renderCanonicalCases(d,'en'),/2 identifiers · 4 explicit assignments · 3 unique records/);
});

test('undated state attachment uses only explicit matching canonical parent issue date as context',()=>{
 const parent='parent-record',child='attachment-record',date='2026-11-27';
 const api={documents:[{id:parent,issue_date:date,institution_id:'X'},{id:child,issue_date:null,institution_id:'X',document_type:'state_record_attachment'}]};
 const canonical={documents:[{id:parent,issue_date:date,institution_id:'X',public:{}},{id:child,issue_date:null,institution_id:'X',document_type:'state_record_attachment',timeline_date:date,timeline_date_basis:'parent_document_issue_date',parent_document_id:parent,public:{}}]};
 const good=project(api,canonical)[1];assert.equal(good.date,null);assert.equal(good.receivedDate,null);assert.equal(good.verifiedIssueDate,null);assert.deepEqual(good.dateContext,{date,label:'Datum průvodní (rodičovské) listiny',note:'Nejde o datum vydání ani doručení přílohy.'});
 for(const mutation of [{parent_document_id:'unrecorded'},{timeline_date:'2026-11-28'},{timeline_date_basis:'parent_document_issue_date '},{document_type:'state_record'},{parent_document_id:child}]){const bad=structuredClone(canonical);Object.assign(bad.documents[1],mutation);if(mutation.document_type)assert.throws(()=>project(api,bad),/Document type mismatch/);else assert.equal(project(api,bad)[1].dateContext,null);}
 const otherDate=structuredClone(canonical);otherDate.documents[0].issue_date='2026-11-28';const otherAPI=structuredClone(api);otherAPI.documents[0].issue_date='2026-11-28';assert.equal(project(otherAPI,otherDate)[1].dateContext,null);
});
test('viewer rejects registry type, supplied direction and mixed Worker versions',async()=>{
 const matchedA=structuredClone(a),matchedB=structuredClone(b);
 Object.assign(matchedA.documents[0],{document_type:'state_record'});
 Object.assign(matchedB.documents[0],{submission_side:'incoming_from_state_or_public_institution',document_type:'state_record'});
 assert.equal(project(matchedA,matchedB)[0].submissionSide,'incoming_from_state_or_public_institution');
 assert.throws(()=>project({documents:[{...matchedA.documents[0],side:'unclassified'}]},matchedB),/Submission side/);
 assert.throws(()=>project({documents:[{...matchedA.documents[0],side:'incoming_from_state_or_public_institution',submission_side:'unclassified'}]},matchedB),/Submission side/);
 assert.throws(()=>project({documents:[{...matchedA.documents[0],side:'unclassified',submission_side:'incoming_from_state_or_public_institution'}]},matchedB),/Submission side/);
 assert.equal(project({documents:[{...matchedA.documents[0],side:'incoming_from_state_or_public_institution',submission_side:'incoming_from_state_or_public_institution'}]},matchedB)[0].submissionSide,'incoming_from_state_or_public_institution');
 assert.throws(()=>project({documents:[{...matchedA.documents[0],document_type:'user_submission'}]},matchedB),/Document type/);
 const {acquire}=await import('../web/explorer/registry.mjs');
 const v='11111111-2222-3333-4444-555555555555',other='00000000-2222-3333-4444-555555555555';
 const transport=(x,y)=>(path)=>new Response(JSON.stringify(path==='/api/registry'?matchedA:path==='/data/documents-2026.json'?matchedB:{}),
  {headers:{'content-type':'application/json',...((path==='/api/registry'?x:y)?{'x-cannainsider-version':path==='/api/registry'?x:y}:{})}});
 assert.equal((await acquire(transport(v,v))).sourceVersion,v);
 await assert.rejects(acquire(transport(v,other)),/Worker versions disagree/);
 await assert.rejects(acquire(transport(v,null)),/Worker versions disagree/);
 await assert.rejects(acquire(transport(null,v)),/Worker versions disagree/);
 await assert.rejects(acquire(transport(null,null)),/Missing registry Worker version/);
 await assert.rejects(acquire(transport(v,'bogus')),/Invalid registry Worker version/);
});
test('optional institution labels only from same Worker edition; preserve registry and stable IDs on fallback',async()=>{
 const {acquire,institutionDisplay}=await import('../web/explorer/registry.mjs');
 const v='11111111-2222-3333-4444-555555555555',other='00000000-2222-3333-4444-555555555555';
 const catalog={institutions:[{id:'X',name:'Přesný název',short_name:'PN',name_en:'Exact name'}]};
 for(const [labelVersion,status,expectKnown] of [[v,200,true],[other,200,false],[null,200,false],['bogus',200,false],[v,503,false]]){
  const fetched=[];
  const rows=await acquire(async path=>{
   fetched.push(path);const isLabels=path==='/data/institutions.json';const version=isLabels?labelVersion:v;
   const body=path==='/api/registry'?a:path==='/data/documents-2026.json'?b:isLabels?catalog:null;
   assert(body,'unexpected source');
   return new Response(JSON.stringify(body),{status:isLabels?status:200,headers:{'content-type':'application/json',...(version?{'x-cannainsider-version':version}:{})}});
  });
  assert.equal(rows.length,1);assert.equal(rows.sourceVersion,v);assert.equal(rows[0].institutionId,'X');assert.equal(rows[0].publicSha,sha);
  assert.equal(rows[0].institutionDisplay?.cs??null,expectKnown?'Přesný název':null);
  assert.deepEqual(rows[0].institutionNames,expectKnown?['Přesný název','PN','Exact name']:[]);
  assert.equal(institutionDisplay(rows[0],'cs'),expectKnown?'Přesný název (PN)':'Název instituce nedoložen');
  assert.equal(institutionDisplay(rows[0],'en'),expectKnown?'Exact name (PN)':'Institution name not recorded');
  assert.equal(fetched.length,3);assert.equal(new Set(fetched).size,3);
 }
});
test('Godot binds own publication and historical relation targets; adds only already-recorded reacts_to',()=>{
 const response={id:'written-response',url:'/documents/response.pdf',registerLinks:[{type:'reacts_to',target:'original-request'}]};
 const request={id:'original-request',url:'/documents/request.pdf',registerLinks:[]};
 const innocent={id:'another-paper',url:'/documents/other.pdf',registerLinks:[]};
 const all=[response,request,innocent];
 function parser(first,related){const links=(href)=>href?[{getAttribute:()=>href,textContent:'link'}]:[];
  const cells=Array.from({length:7},(_,i)=>({textContent:'text',querySelectorAll:selector=>selector==='a[href]'?(i===4?links(first):i===5?links(related):[]):[]}));
  return class { parseFromString(){return {querySelector:()=>null,querySelectorAll:()=>[{querySelectorAll:()=>[{getAttribute:()=>response.id,querySelectorAll:()=>cells}]}]};} };
 }
 assert.throws(()=>godotRows('',all,parser(innocent.url)),/Primární odkaz/);
 assert.throws(()=>godotRows('',all,parser(response.url,innocent.url)),/doložené vazbě/);
 assert.throws(()=>godotRows('',all,parser(response.url+'?other=1')),/přesná veřejná cesta/);
 assert.equal(godotRows('',all,parser(response.url))[0].cells[5].links[0].href,'https://cannainsider.eu'+request.url);
 assert.equal(godotRows('',all,parser(response.url,request.url))[0].cells[5].links.length,1);
 assert.deepEqual(response.registerLinks,[{type:'reacts_to',target:'original-request'}]);
});
test('Slalom rejects a role disagreement even if both roles are otherwise allowed',()=>{
 const row={id:'strict-role',document_id:id,recipient_id:'X',recipient_order:0,role:'copy',date:'2026-01-01',pdf:p,pdf_sha256:sha};
 assert.equal(slalomRows({schema_version,filings:1,rows:[row]},docs,[row])[0].role,'copy');
 assert.throws(()=>slalomRows({schema_version,filings:1,rows:[row]},docs,[{...row,role:'simultaneous'}]),/Neshoda s původním Slalomem/);
});

// Source-backed case chronology regressions
import {projectCaseChronology,canonicalCaseCatalog,renderCanonicalCases,renderCaseChronology} from '../web/explorer/thematic.mjs';
{
const a='case-cz-ms-praha-18a17-2026',b='case-cz-ms-praha-18a23-2026';
const j17={id:'doc-cz-ms-pha-2026-10-12-18-a-17-2026-215',url:'/documents/report-04082026-010/129-ms-praha-18-a-17-2026-215-2026-10-12-original.pdf',publicSha:'8bc15e193ca6830083ec0efbc67768cfa6edb0775176174080fa5c446d8f1f1e',caseIds:[a],date:'2026-10-12',title:'Usnesení'};
const j23={id:'doc-cz-ms-pha-2026-10-12-18-a-23-2026-209',url:'/documents/report-04082026-010/130-ms-praha-18-a-23-2026-209-2026-10-12-original.pdf',publicSha:'656a384e9ab8b3e83784b9514949c3a3bc9cdeba47bc5e0871a098fda453fad1',caseIds:[b],date:'2026-10-12',title:'Usnesení'};
test('exact source binding and independent origin semantics',()=>{
 const first=projectCaseChronology(a,[j17,j23]),second=projectCaseChronology(b,[j17,j23]);
 assert.equal(first.origin.date,'2026-05-01');assert.equal(first.origin.date_kind,'document_date');assert.equal(first.origin.document_id,null);assert.equal(first.origin.evidence[0].page,1);assert.equal(first.origin.evidence[0].locator,'2');
 assert.equal(second.origin.date,'2026-06-15');assert.equal(second.origin.date_kind,'received_date');assert.equal(second.origin.document_id,null);assert.equal(second.origin.evidence[0].locator,'1');
 assert.equal(first.outcome,'outcome_unknown');assert.equal(second.outcome,'outcome_unknown');
 assert.ok(first.held.length);assert.ok(renderCaseChronology(a,[j17,j23]).includes('role="alert"'));
});
test('wrong hash fails closed; no fabricated origin, no candidate promoted',()=>{
 const p=projectCaseChronology(a,[{...j17,publicSha:'f'.repeat(64)}]);
 assert.equal(p.events.length,0);assert.equal(p.origin,null);assert.equal(p.origin_status,'UNKNOWN');assert.equal(p.context.length,1);assert.equal(p.latest,null);
});
test('unknown group preserves memberships but not procedural inference',()=>{
 const docs=[{id:'one',caseIds:['x','y'],title:'one',date:'2026-01-01',registerLinks:[{type:'context_related',target:'two'}]},{id:'two',caseIds:['x'],title:'two',date:'2026-01-01'},{id:'three',caseIds:['x'],title:'three',date:'2026-02-01',dateContext:{date:'2026-02-01',label:'Datum dávky'}},{id:'none',caseIds:[],title:'none'}];
 const p=projectCaseChronology('x',docs);assert.equal(canonicalCaseCatalog(docs).length,2);assert.equal(p.context.length,3);assert.equal(p.context[2].date,null);assert.equal(p.events.length,0);assert.equal(p.latest,null);assert.equal(p.origin_status,'UNKNOWN');assert.equal(p.context[0].registerLinks[0].target,'two');
 const html=renderCanonicalCases(docs);assert.match(html,/Pořadí v rámci dne nedoloženo/);assert.match(html,/1 bez identifikátoru kauzy/);assert.doesNotMatch(html,/data-doc="none"/);
});
}

test('OUT-37 A22 author analysis remains explicit canonical type, unclassified and unassigned',async()=>{
 const id='doc-cz-ucc-mk-6893-2026-pravidla-registrace-1918-2026',path='/documents/2026-11-11/mk-6893-2026-pravidla-registrace-1918-2026-analyticka-priloha.pdf',hash='eed525c9eb8718d03337db7586eee7aa8de7cd8b4f4d7d07a274cd1eb2de643f';
 const type='author_analysis',date='2026-11-11',base={id,issue_date:date,institution_id:'CZ-DD',document_type:type};
 const records=project({documents:[{...base,pdf:path,sha256:hash,side:'unclassified'}]},{documents:[{...base,submission_side:'unclassified',public:{pdf:path.slice(1),sha256:hash}}]});
 assert.equal(records.length,1);const record=records[0];assert.equal(record.kind,type);assert.equal(record.submissionSide,'unclassified');assert.deepEqual(record.caseIds,[]);assert.equal(record.url,path);assert.equal(record.publicSha,hash);assert.equal(canonicalCaseCatalog(records).length,0);
 const {archiveDocs}=await import('../web/explorer/thematic.mjs');assert.equal(archiveDocs('godot',records).length,0);assert.equal(archiveDocs('slalom',records).length,0);
 const app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8');assert.match(app,/Autorská analýza/);assert.match(app,/Author analysis/);
});
test('A30 localized Explorer destinations preserve Czech static fallback and document history filters',async()=>{
 const app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8'),html=await readFile(new URL('../web/explorer/index.html',import.meta.url),'utf8');
 // Static HTML remains usable without the module; runtime adapts only exact
 // existing header/guide links before any source read or registry await.
 assert.match(html,/href="\/" aria-label="Zpět na hlavní stránku CannaInsider.eu"/);
 assert.equal((html.match(/href="https:\/\/cannainsider\.eu\/chronology\/\?lang=cs"/g)||[]).length,2);
 assert.match(app,/backLink\.href='\/en\.html'/);
 assert.match(app,/link\.href='\/chronology\/\?lang='\+SEARCH_LANG/);
 assert.ok(app.indexOf("backLink.href='/en.html'")<app.indexOf('DOCS=await acquire()'));
 assert.match(app,/ciExplorerDocumentFilters:documentFilterState\(\)/);
 assert.match(app,/if\(v==='all'\)restoreDocumentFilters\(params\)/);
 assert.match(app,/input\.options\]\.some\(o=>o\.value===value\)/);
});
import {storyProjection,renderV5Story} from '../web/explorer/thematic.mjs';
test('V5 metadata group does not invent a process or milestones and keeps exact relation direction',()=>{
 const rows=[{id:'one',caseIds:['x','y'],title:'one',date:'2026-01-01',kind:'author_analysis',submissionSide:'unclassified',registerLinks:[{type:'context_related',target:'two'},{type:'refers_to',target:'missing'}]},{id:'two',caseIds:['x'],title:'two',date:'2026-01-01',kind:'state_record'}];
 const model=storyProjection('x',rows);assert.equal(model.events.length,0);assert.equal(model.chapters.length,0);assert.equal(model.context.length,2);assert.equal(model.otherGroups.get('y')[0],'one');assert.deepEqual(model.edges,[{source:'one',target:'two',type:'context_related',layer:'registry'}]);assert.equal(model.externalLinks[0].target,'missing');
 const html=renderV5Story('x',rows,{mode:'map'},'en');assert.match(html,/Metadata links outside registry/);assert.match(html,/target record not in registry/);assert.doesNotMatch(html,/data-story-chapter/);assert.match(html,/origin and outcome unverified/);
});
test('V5 exact proof mismatch does not generate source event or unverified candidate',()=>{
 const id='case-cz-ms-praha-18a17-2026',doc={id:'doc-cz-ms-pha-2026-10-12-18-a-17-2026-215',url:'/documents/report-04082026-010/129-ms-praha-18-a-17-2026-215-2026-10-12-original.pdf',publicSha:'f'.repeat(64),caseIds:[id],date:'2026-10-12',title:'Usnesení',kind:'court_order'};
 const p=storyProjection(id,[doc]);assert.equal(p.events.length,0);assert.equal(p.origin,null);assert.ok(p.held.length);assert.equal(p.chapters.flat().length,0);assert.equal(p.context.length,1);assert.match(renderV5Story(id,[doc]),/role="alert"/);
});
test('V5 runtime controls preserve exact existing router, no frozen source and no new service',async()=>{
 const app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8'),thematic=await readFile(new URL('../web/explorer/thematic.mjs',import.meta.url),'utf8');
 assert.match(app,/if\(v==='story'&&storyAllowed/);assert.match(app,/storyAllowed=id=>DOCS\.some/);assert.match(thematic,/const p=projectCaseChronology\(caseId,docs\)/);assert.doesNotMatch(app,/story-data\.json/);
});
test('V5 fresh member is visible as metadata without inventing timeline event or assigning unrelated record',()=>{
 const rows=[{id:'one',caseIds:['x'],title:'one',date:'2026-01-01',kind:'author_analysis'}],fresh={id:'two',caseIds:['x'],title:'two',date:'2026-01-02',kind:'user_submission'},unassigned={id:'three',caseIds:[],title:'three',date:'2026-01-03',kind:'state_record'};
 const p=storyProjection('x',[...rows,fresh,unassigned]);assert.equal(p.events.length,0);assert.deepEqual(p.members.map(x=>x.id),['one','two']);assert.equal(p.context.length,2);
});
test('SP-01 exact active URL state and scope cleanup; SP-09 separate working set guarded',async()=>{
 const app=await readFile(new URL('../web/explorer/app.mjs',import.meta.url),'utf8');
 assert.match(app,/url\.searchParams\.set\('doc',doc\)/);assert.match(app,/url\.searchParams\.set\('graphDate'/);assert.match(app,/url\.searchParams\.set\('context'/);
 assert.match(app,/else\{if\(view!=='courts'\|\|before!=='courts'\)url\.searchParams\.delete\('case'\)/);
 assert.match(app,/function restoreGraph\(params\)/);assert.match(app,/function documentURL\(url\)/);
 assert.match(app,/const workingKey='evidence-explorer\.working-set\.v1'/);assert.match(app,/const savedKey='evidence-explorer\.saved-sets\.v1'/);
 assert.match(app,/if\(!DOCS\.length\|\|workingStatus==='unavailable'\)return/);
 assert.match(app,/\/explorer\/\?view=all&lang=/);assert.match(app,/if\(!BATCH_OUTPUT_APPROVED\)return/);
});

import {thematicDirectResponses,thematicFilterModel,thematicFilterMatch} from '../web/explorer/thematic.mjs';
test('SP-03/04 direct links are exact canonical targets and never context, date/reference, or missing bytes',()=>{
 const s='b'.repeat(64),incoming='incoming_from_state_or_public_institution',outgoing='outgoing_from_user_or_alliance';
 const d=(id,side,edges=[],source=true)=>({id,submissionSide:side,title:'Česká značka',institutionId:'CZ-X',date:'2026-10-11',reference:'ABC 2/2026',kind:side===incoming?'official_response':'user_submission',url:source?'/documents/'+id+'.pdf':null,publicSha:source?s:null,registerLinks:edges,caseIds:[],institutionNames:['Úřad X']});
 const valid=d('valid',outgoing),context=d('context',outgoing),undocumented=d('same-date-and-ref',outgoing),broken=d('no-public-source',outgoing,[],false);
 const organ=d('organ',incoming,[{type:'reacts_to',target:valid.id},{type:'related_to',target:context.id},{type:'reacts_to',target:broken.id}]);
 const ds=[valid,context,undocumented,broken,organ];
 assert.deepEqual(thematicDirectResponses('godot',{doc:organ},ds).map(x=>x.id),['valid']);
 assert.deepEqual(thematicDirectResponses('slalom',{doc:valid},ds).map(x=>x.id),['organ']);
 assert.deepEqual(thematicDirectResponses('slalom',{doc:context},ds),[]);
 const model=thematicFilterModel('godot',{id:'r-1',doc:organ,cells:[]},[valid]);
 assert.equal(model.reaction,'confirmed');assert(thematicFilterMatch(model,{q:'Ceska ABC',institution:'CZ-X',from:'2026-10-10',to:'2026-10-11'}));
 assert(!thematicFilterMatch(model,{reaction:'unrecorded'}));
 assert(!thematicFilterMatch(thematicFilterModel('godot',{id:'uncertain',doc:{...organ,date:'',dateContext:{date:'2026-09-10'}},cells:[]},[]),{from:'2026-09-01'}));
 const sl=thematicFilterModel('slalom',{id:'sl-1',doc:valid,date:valid.date,recipient_id:'CZ-Y',recipient_cs:'Soud B',role:'copy'});
 assert(thematicFilterMatch(sl,{role:'copy',institution:'CZ-Y',q:'soud'}));assert(!thematicFilterMatch(sl,{role:'primary'}));assert(!thematicFilterMatch(sl,{institution:'CZ-X'}));
});

test('R81-04 distinct pinned -191 public transcription preserves event identity and fails closed on any proof mismatch',()=>{
 const id='case-cz-ms-praha-18a17-2026',eid=id+'-event-30';
 const specs=[['doc-cz-ms-pha-2026-10-02-18-a-17-2026-191','/documents/report-04082026-010/111-ms-praha-18-a-17-2026-191-2026-10-02-verejna-textova-kopie.pdf','c9986fc36514feb5f603c23a02b74632ff901ff37659658827e27285fe4b9b30','2026-10-02'],['doc-cz-ms-pha-2026-10-12-18-a-17-2026-215','/documents/report-04082026-010/129-ms-praha-18-a-17-2026-215-2026-10-12-original.pdf','8bc15e193ca6830083ec0efbc67768cfa6edb0775176174080fa5c446d8f1f1e','2026-10-12'],['doc-cz-dd-2026-10-04-ncoz-ms-pha-18-a-17-reakce','/documents/justice-slalom/2026-10/093-podani-2026-10-04.pdf','4df53f5453adb6fb31c91ee1e4dfe9ee714b36f08a629dd090440adf1d50ee18','2026-10-04']];
 const docs=specs.map(([id_,url,publicSha,date])=>({id:id_,url,publicSha,date,title:id_,kind:'state_record',caseIds:[id],registerLinks:[]}));
 const p=storyProjection(id,docs),e=p.events.find(x=>x.event_id===eid);
 assert.equal(e.document_id,docs[0].id);assert.equal(e.date,'2026-10-02');assert.equal(e.date_kind,'document_date');assert.match(e.statement,/nikoli originál/);assert.match(e.statement,/1\. 10\./);assert.match(e.statement,/2\. 10\./);assert.match(e.statement,/nelze.*určit konec lhůty/);assert.deepEqual(e.evidence.map(x=>x.page),[1,4,1]);assert(p.milestones.has(eid));assert.deepEqual(p.chapters[1].slice(-4),[21,30,22,23].map(n=>id+'-event-'+n));assert.deepEqual(p.events.find(x=>x.event_id===id+'-event-22').evidence.map(x=>x.page),[4,5]);assert(!p.context.some(x=>x.doc.id===docs[0].id));
 for(const source of docs){const wrong=docs.map(d=>d.id===source.id?{...d,publicSha:'f'.repeat(64)}:d),held=storyProjection(id,wrong);assert(held.held.includes(eid));assert(!held.events.some(x=>x.event_id===eid));assert(held.context.some(x=>x.doc.id===docs[0].id));}
 for(const lang of ['cs','en']){const html=renderV5Story(id,docs,{mode:'axis',selected:eid},lang);assert(html.includes('data-story-row="'+eid+'"'));for(const x of e.evidence)assert(html.includes(x.url+'#page='+x.page));}
});

// Legal Evidence Classification Standard negative tests.
const make=(document_type,other={})=>({id:'doc-x',document_type,...other});
test('exact canonical enum only; titles and same reference do not infer subtype, relation or membership',()=>{
 const x=classifyRecord(make('user_submission',{user_title:'Námitka, usnesení 18 A 17/2026',reference:'18 A 17/2026',institution_id:'CZ-X'}));
 assert.equal(x.family,'submission');assert.equal(x.subtype,null);assert.deepEqual(x.caseMembership,[]);assert.deepEqual(x.events,[]);assert.deepEqual(x.relations,[]);
 const y=classifyRecord(make('court_order',{reference:'18 A 17/2026',institution_id:'CZ-Y'}));
 assert.equal(y.family,'other');assert.equal(y.subtype,null);assert.deepEqual(y.events,[]);
 assert.equal(classifyRecord(make('appeal')).family,'remedy');assert.equal(classifyRecord(make('author_analysis')).subtype,'analysis');
 assert.equal(classifyRecord(make('state_record_attachment')).subtype,'attachment');
 assert.equal(classifyRecord(make('toString')).subtype,null);
 assert.match(classificationSummary(x,'cs'),/Podání.*Podtyp nedoložen/);
});
test('recipient is not dispatch or delivery; source context date is not issue, title never creates events',()=>{
 const x=classifyRecord(make('user_submission',{issue_date:'2026-12-13',timeline_date:'2026-12-13',received_date:'2026-12-14',recipients:[{institution_id:'CZ-OS',role:'primary'}],case_ids:['verified-registry-id']}),{dateContext:{date:'2026-12-13',note:'creation only'}});
 assert.equal(x.roles[0].role,'main_recipient');assert.equal(x.dates.issued,null);assert.equal(x.dates.received,'2026-12-14');
 for(const k of ['filing','sent','delivery','legalForce'])assert.equal(x.dates[k],null);
 assert.deepEqual(x.caseMembership,[{id:'verified-registry-id',support:'canonical_registry_membership'}]);
 assert.deepEqual(x.events,[]);
});
test('citation, conflicting/unknown evidence, missing PDF and inverse edges not promoted to confirmed events',()=>{
 const x=classifyRecord(make('state_record',{relations:[{type:'souvisi',target:'doc-y'},{type:'reakce_na',target_id:'doc-z'}],public:{pdf:'a.pdf',sha256:'bad'},received_date:'2026-02-31'}));
 assert.equal(x.source.pdfIdentity,'missing_pdf_or_hash');assert.equal(x.dates.received,null);
 assert.ok(x.relations.every(r=>r.support==='registry_relation_not_independent_proof'));
 assert.equal(x.relations.length,2);assert.deepEqual(x.events,[]);
});
test('exact reviewed author metadata is not confirmed filing',()=>{
 const x=classifyRecord(make('user_submission',{id:'doc-cz-dd-charta-77-50-let-pote',submission_side_basis:'Autorský dopis Mgr. Dušana Dvořáka signatářům Charty 77; odeslání není doloženo.',public:{sha256:'bd1a622798618711393634165dae5a08d60cc9c5abe026639c2242bb1242b3e0'}}));
 assert.equal(x.originalType,'user_submission');assert.equal(x.family,'author_content');assert.equal(x.dates.sent,null);
});
test('entry projection refuses changed PDF identity and duplicate canonical IDs; preserves known date context',()=>{
 const api={documents:[{id:'doc-x',document_type:'state_record',institution_id:'CZ-X',issue_date:'2026-12-13',pdf:'/documents/a.pdf',sha256:'a'.repeat(64),title_cs:'T'}]};
 const c={documents:[{id:'doc-x',document_type:'state_record',institution_id:'CZ-X',issue_date:'2026-12-13',public:{pdf:'documents/a.pdf',sha256:'a'.repeat(64)},case_ids:[]}]};
 assert.equal(project(api,c)[0].classification.originalType,'state_record');
 assert.equal(classificationSummary(project(api,c)[0].classification,'en'),'Authority act / decision – exact type not established');
 assert.throws(()=>project(api,{documents:[{...c.documents[0],public:{...c.documents[0].public,sha256:'b'.repeat(64)}}]}),/PDF hash/);
 assert.throws(()=>project(api,{documents:[...c.documents,...c.documents]}),/duplicate ID/);
});

// CH-02/03: the reviewed source context is tied to exact public PDF and recipient/reference.
test('specific archived communication is contextual, not a new reference; mismatches fail closed',()=>{
 const id='doc-cz-dd-2026-12-14-adventni-podani-os-osz-gibs-pcr',sha='293c7514c1fcb1dd4fd7ed4d2285b51320c5dba4aed3ac32127cfc9390c3b43d',reference='MSP-898/2026-OP-OSV/16';
 for(const lang of ['cs','en']){
  const context=reviewedPartyContext(id,sha,'CZ-MSP','',lang,'owner_attestation');assert.ok(context);assert.equal(context.reference,'');assert.equal(reviewedPartyContext(id,sha,'CZ-MSP',reference,lang,'owner_attestation'),null);assert.equal(reviewedPartyContext(id,sha,'CZ-MSP','',lang),null);assert.equal(reviewedPartyContext(id,'0'.repeat(64),'CZ-MSP','',lang,'owner_attestation'),null);
  assert.equal(reviewedPartyContext(id,sha,'CZ-MSP',reference,lang),null);assert.equal(reviewedPartyContext(id,'0'.repeat(64),'CZ-MSP',reference,lang,'owner_attestation'),null);assert.equal(reviewedPartyContext(id,sha,'CZ-MSP',reference+'-x',lang,'owner_attestation'),null);
  assert.match(reviewedPartyContext(id,sha,'CZ-GIBS','GI-3794/ČJ-2026-840502-P',lang).purpose,lang==='cs'?/trestního oznámení/:/criminal complaint/);
 }
});

// A04+A08+A09 final reader candidate: display-only exact source provenance.
import {recordActorEvidence,godotEvidenceProjection} from '../web/explorer/registry.mjs';
import {attachmentContext,evidenceType,evidenceDirection,relationEvidenceLabel,evidenceRelations,graphProjection} from '../web/explorer/document-evidence.mjs';
import {thematicGodotMeaning} from '../web/explorer/thematic.mjs';
test('exact reviewed type and author context do not infer filing, delivery or legal force',()=>{
 const sha='39f0d44822491eb1df818ee419934e6e0ce27c3db0343ba8f1f125b29b5e6d2c',id='doc-cz-dd-2026-11-03-okte-srovnavaci-analyza';
 const d={id,document_type:'user_submission',public:{sha256:sha}};const classification=classifyRecord(d);
 assert.equal(classification.family,'author_content');assert.equal(classification.subtype,'analysis');assert.equal(classification.typingBasis,'reviewed_public_copy_exact_hash');
 assert.equal(classification.dates.sent,null);assert.equal(classification.dates.delivery,null);assert.equal(classification.dates.legalForce,null);
 assert.equal(evidenceType({classification},'Submission','en'),'Author’s analysis');assert.match(evidenceDirection({classification},'cs'),/odeslání nedoloženo/);
 for(const row of [{...d,id:'unknown'},{...d,public:{sha256:'f'.repeat(64)}},{...d,document_type:'appeal'}])assert.notEqual(classifyRecord(row).typingBasis,'reviewed_public_copy_exact_hash');
});
test('actor drawer derives only exact recorded roles; duplicate conflicting references and stale proof fail closed',()=>{
 const sha='a'.repeat(64),recipient={institution_id:'CZ-X',role:'primary',reference:'',recipient_evidence_v1:{basis:'source_page_review',pdf_sha256:sha,page:2,reconcile_prior_reference:'administrative reference'}};
 const row={author_cs:'Autor',public:{sha256:sha,source_public_page_count:3},recipients:[recipient]};const names=new Map([['CZ-X',{cs:'Úřad',en:'Authority'}]]),classify=r=>recordActorEvidence(r,classifyRecord(r).roles,names);
 const a=classify(row);assert.equal(a.recipients.length,1);assert.equal(a.recipients[0].sourcePage,2);assert.equal(a.recipients[0].reference,'');assert.equal(a.recipients[0].relatedReference,'administrative reference');
 for(const bad of [{...recipient,recipient_evidence_v1:{...recipient.recipient_evidence_v1,pdf_sha256:'f'.repeat(64)}},{...recipient,recipient_evidence_v1:{...recipient.recipient_evidence_v1,page:4}}]){const r=classify({...row,recipients:[bad]}).recipients[0];assert.equal(r.sourcePage,null);assert.equal(r.relatedReference,'');assert.equal(r.invalidEvidence,true);}
 const conflict=classify({...row,recipients:[recipient,{...recipient,reference:'other'}]}).recipients[0];assert.equal(conflict.ambiguous,true);assert.equal(conflict.reference,'');assert.equal(conflict.sourcePage,null);
 const unknown=classify({...row,recipients:[{institution_id:'CZ-X',role:'unknown'}]});assert.equal(unknown.recipients.length,0);assert.equal(unknown.unknownRoles,1);
});
test('attachment context is bidirectional only for explicitly recorded, visible attachment members',()=>{
 const p={id:'parent',kind:'state_record',reference:'same'},a={id:'annex',kind:'state_record_attachment',registerLinks:[{type:'priloha_k',target:'parent'}],attachmentParent:'parent'},b={id:'part',kind:'user_submission_attachment',attachmentParent:'parent'},c={id:'context',kind:'state_record_attachment',reference:'same',registerLinks:[{type:'souvisi',target:'parent'}]},d={id:'released-out',kind:'user_submission_attachment',attachmentParent:'parent',releaseExcluded:true},e={id:'ordinary',kind:'state_record',registerLinks:[{type:'priloha_k',target:'parent'}]};const docs=[p,a,b,c,d,e];
 assert.deepEqual(attachmentContext(p,docs).children.map(x=>x.id),['annex','part']);assert.deepEqual(attachmentContext(a,docs).parents.map(x=>x.id),['parent']);assert.deepEqual(attachmentContext(c,docs),{parents:[],children:[]});assert.deepEqual(attachmentContext(e,docs),{parents:[],children:[]});assert.deepEqual(attachmentContext(a,[a]),{parents:[],children:[]});
});
test('judicial challenge is not an administrative remedy; witness must be exact pleading',()=>{
 const p={id:'out',kind:'user_submission',submissionSide:'outgoing_from_user_or_alliance',url:'/documents/out.pdf',publicSha:'a'.repeat(64),date:'2026-12-01'};
 const d={id:'decision',kind:'state_record',submissionSide:'incoming_from_state_or_public_institution',url:'/documents/in.pdf',publicSha:'b'.repeat(64),date:'2026-11-01',godotRelationEvidence:[{basis:'source_page_review',related_id:'out',field:'remedy',semantic:'JUDICIAL_CHALLENGE',witness:{document_id:'out',pdf_sha256:p.publicSha,page:1},other:{document_id:'decision',pdf_sha256:'b'.repeat(64)}}]};
 assert.match(relationEvidenceLabel(p,'reakce_na',d,'en'),/^Action challenging a decision/);const mismatch=structuredClone(d);mismatch.godotRelationEvidence[0].witness={document_id:d.id,pdf_sha256:d.publicSha,page:1};mismatch.godotRelationEvidence[0].other={document_id:p.id,pdf_sha256:p.publicSha};assert.equal(relationEvidenceLabel(p,'reakce_na',mismatch,'en'),'Recorded link; meaning not established');
});

test('A11 HIGH1: raw pair groups are counted before validation across drawer, graph and thematic, CS/EN',()=>{
 const shaIn='a'.repeat(64),shaOut='b'.repeat(64),inId='doc-in',outId='doc-out';
 const inRow={id:inId,document_type:'state_record',submission_side:'incoming_from_state_or_public_institution',institution_id:'CZ-X',issue_date:'2026-08-14',public:{pdf:'documents/in.pdf',sha256:shaIn,source_public_page_count:1},relations:[{type:'reakce_na',target_id:outId}]};
 const outRow={id:outId,document_type:'user_submission',submission_side:'outgoing_from_user_or_alliance',institution_id:'CZ-X',issue_date:'2026-08-14',public:{pdf:'documents/out.pdf',sha256:shaOut,source_public_page_count:1}};
 const api={documents:[inRow,outRow].map(d=>({id:d.id,document_type:d.document_type,institution_id:d.institution_id,side:d.submission_side,issue_date:d.issue_date,pdf:'/'+d.public.pdf,sha256:d.public.sha256,title_cs:d.id}))};
 const good={basis:'source_page_review',field:'reaction',related_id:outId,semantic:'ROUTING',witness:{document_id:inId,pdf_sha256:shaIn,page:1},other:{document_id:outId,pdf_sha256:shaOut}};
 const make=(annotations)=>project(api,{documents:[{...inRow,godot_relation_evidence_v1:annotations},outRow]});
 const marker={group:'procedure',witness:inId,page:'1'};
 const cases=[['valid',[good],true],['invalid basis duplicate',[good,{...good,basis:'invalid'}],false],['valid conflict duplicate',[good,{...good,semantic:'DIRECT_DECISION'}],false],['duplicate invalid SHA',[good,{...good,witness:{...good.witness,pdf_sha256:'x'.repeat(64)}}],false],['duplicate invalid page',[good,{...good,witness:{...good.witness,page:0}}],false],['duplicate malformed endpoint',[good,{...good,other:null}],false],['singleton wrong SHA',[{...good,witness:{...good.witness,pdf_sha256:'f'.repeat(64)}}],false],['singleton wrong endpoint SHA',[{...good,other:{...good.other,pdf_sha256:'f'.repeat(64)}}],false],['singleton page zero',[{...good,witness:{...good.witness,page:0}}],false],['singleton page beyond count',[{...good,witness:{...good.witness,page:2}}],false],['oversized',[good,...Array.from({length:200},()=>({field:'unknown'}))],false]];
 const previous=globalThis.location;
 try{for(const lang of ['cs','en']){globalThis.location={search:'?lang='+lang};for(const [name,annotations,known] of cases){
  const docs=make(annotations),a=docs[0],b=docs[1],label=relationEvidenceLabel(a,'reakce_na',b,lang),unknown=lang==='en'?'Recorded link; meaning not established':'Evidovaná vazba; význam nedoložen';
  const expected=known?(lang==='cs'?'Postoupení pro nepříslušnost · Důkaz, str. 1':'Referral for lack of competence · Evidence, p. 1'):unknown;
  assert.equal(label,expected,name+' '+lang);assert.deepEqual(a.registerLinks,[{type:'reakce_na',target:outId}]);assert.equal(evidenceRelations(a,docs).outgoing[0].kind,expected);assert.equal(graphProjection(a,docs).items[0].edges[0].label,expected);
  const thematic=thematicGodotMeaning(a,b,'reaction',known?marker:{group:'unknown',witness:null,page:null},lang);
  assert.equal(thematic,known?expected:lang==='en'?'Meaning not established':'Význam vazby nedoložen',name+' thematic '+lang);
  if(!known){const bad=thematicGodotMeaning(a,b,'reaction',marker,lang);assert.equal(bad,lang==='en'?'Meaning not established':'Význam vazby nedoložen',name+' conflicting backend marker '+lang)}
 }}}finally{if(previous===undefined)delete globalThis.location;else globalThis.location=previous;}
 assert.equal(godotEvidenceProjection([good,{...good,basis:'invalid'}]).length,0);
 const docs=make([good]);for(const lang of ['cs','en'])for(const m of [{group:'unknown',witness:inId,page:'1'},{...marker,witness:outId},{...marker,page:'2'},null])assert.equal(thematicGodotMeaning(docs[0],docs[1],'reaction',m,lang),lang==='en'?'Meaning not established':'Význam vazby nedoložen');
});

test('A11 HIGH2: invalid supplied role proof is explicit unverified, never generic downgrade; legitimate metadata unaffected',()=>{
 const sha='a'.repeat(64),valid={basis:'source_page_review',pdf_sha256:sha,page:1},ordinary={institution_id:'CZ-Y',role:'copy',reference:'Y'},good={institution_id:'CZ-X',role:'primary',reference:'',recipient_evidence_v1:valid};
 const names=new Map([['CZ-X',{cs:'Úřad X',en:'Authority X'}],['CZ-Y',{cs:'Úřad Y',en:'Authority Y'}]]);
 const projectRole=(recipients)=>{const row={public:{sha256:sha,source_public_page_count:1},recipients};return recordActorEvidence(row,classifyRecord(row).roles,names).recipients;};
 const a=projectRole([good,ordinary]);assert.equal(a[0].sourcePage,1);assert.equal(a[0].invalidEvidence,false);assert.equal(a[1].sourcePage,null);assert.equal(a[1].invalidEvidence,false);assert.equal(a[1].reference,'Y');
 for(const invalid of [{...valid,pdf_sha256:'f'.repeat(64)},{...valid,page:0},{...valid,page:2},{...valid,basis:'invalid'},null]){
  const roles=projectRole([{...good,basis:'owner_attestation',recipient_evidence_v1:invalid},ordinary]);assert.equal(roles.length,2);assert.equal(roles[0].invalidEvidence,true);assert.equal(roles[0].sourcePage,null);assert.equal(roles[0].relatedReference,'');assert.equal(roles[1].invalidEvidence,false);assert.equal(roles[1].reference,'Y');
 }
 const ownerOnly=projectRole([{...ordinary,basis:'owner_attestation'}])[0];assert.equal(ownerOnly.invalidEvidence,false);assert.equal(ownerOnly.basis,'owner_attestation');
});

// MV/GFAA R498: sealed public six-record projection, no original PDF payloads.
const mvId='case-cz-mv-infz-ganja-for-all-animals';
const mvFixture=[{"id":"doc-cz-mv-2026-11-03-mv-127234-8-obp-2026","kind":"state_record","date":"2026-11-03","caseIds":["case-cz-mv-infz-ganja-for-all-animals"],"submissionSide":"incoming_from_state_or_public_institution","registerLinks":[],"publicSha":"1655282a2ca573879ab3007bb5d2e8a823e435cbcb8d286b487cb84c93027ab4","url":"/documents/2026-11-04/mv-2026-11-03-mv-127234-8-obp-2026-verejna-kopie.pdf","title":"doc-cz-mv-2026-11-03-mv-127234-8-obp-2026","titleEn":"doc-cz-mv-2026-11-03-mv-127234-8-obp-2026"},{"id":"doc-cz-uoou-2026-10-20-uoou-06760-26-4","kind":"state_record","date":"2026-10-20","caseIds":["case-cz-mv-infz-ganja-for-all-animals"],"submissionSide":"incoming_from_state_or_public_institution","registerLinks":[{"type":"navazuje_na","target":"doc-cz-mv-2026-10-07-mv-134798-4-so-2026"}],"publicSha":"788bf588db941e1daba5731e311dd8a1199e2d14eb10272f13e9d9b84dfe9519","url":"/documents/report-04082026-010/131-uoou-06760-26-4-2026-10-20-original.pdf","title":"doc-cz-uoou-2026-10-20-uoou-06760-26-4","titleEn":"doc-cz-uoou-2026-10-20-uoou-06760-26-4"},{"id":"doc-cz-mv-2026-10-12-mv-127234-6-obp-2026","kind":"state_record","date":"2026-10-12","caseIds":["case-cz-mv-infz-ganja-for-all-animals"],"submissionSide":"incoming_from_state_or_public_institution","registerLinks":[{"type":"navazuje_na","target":"doc-cz-mv-2026-10-07-mv-134798-4-so-2026"}],"publicSha":"913bcdf7ae3cc5f6c822ac083688bda3030cbe738d915172f5b7afaebd1a44a1","url":"/documents/report-04082026-010/120-mv-127234-6-obp-2026-2026-10-12.pdf","title":"doc-cz-mv-2026-10-12-mv-127234-6-obp-2026","titleEn":"doc-cz-mv-2026-10-12-mv-127234-6-obp-2026"},{"id":"doc-cz-mv-2026-10-07-mv-134798-4-so-2026","kind":"state_record","date":"2026-10-07","caseIds":["case-cz-mv-infz-ganja-for-all-animals"],"submissionSide":"incoming_from_state_or_public_institution","registerLinks":[{"type":"reakce_na","target":"doc-cz-gfaa-2026-08-12-rozklad-mv-127234-2-obp-2026"},{"type":"navazuje_na","target":"doc-cz-mv-2026-08-11-mv-127234-2-obp-2026"},{"type":"resolves","target":"doc-cz-gfaa-2026-08-12-rozklad-mv-127234-2-obp-2026"}],"publicSha":"d21135cac529860b288e6c5e7812aca464193f21153d6accb3ef105302e327ce","url":"/documents/report-04082026-010/115-mv-134798-4-so-2026-2026-10-07.pdf","title":"doc-cz-mv-2026-10-07-mv-134798-4-so-2026","titleEn":"doc-cz-mv-2026-10-07-mv-134798-4-so-2026"},{"id":"doc-cz-gfaa-2026-08-12-rozklad-mv-127234-2-obp-2026","kind":"user_submission","date":"2026-08-12","caseIds":["case-cz-mv-infz-ganja-for-all-animals"],"submissionSide":"outgoing_from_user_or_alliance","registerLinks":[{"type":"reakce_na","target":"doc-cz-mv-2026-08-11-mv-127234-2-obp-2026"}],"publicSha":"78a88b903cbebea56c29b55fafc224db03becd0826b79fb4a67c805711015ff5","url":"/documents/report-04082026-010/26-gfaa-rozklad-mv-127234-2-obp-2026-2026-08-12.pdf","title":"doc-cz-gfaa-2026-08-12-rozklad-mv-127234-2-obp-2026","titleEn":"doc-cz-gfaa-2026-08-12-rozklad-mv-127234-2-obp-2026"},{"id":"doc-cz-mv-2026-08-11-mv-127234-2-obp-2026","kind":"state_record","date":"2026-08-11","caseIds":["case-cz-mv-infz-ganja-for-all-animals"],"submissionSide":"incoming_from_state_or_public_institution","registerLinks":[],"publicSha":"c65c9cc5f12eab03f69c4ea1bf642c3078f4858153b385e80f141da6ea334a55","url":"/documents/report-04082026-010/25-mv-127234-2-obp-2026-2026-08-11.pdf","title":"doc-cz-mv-2026-08-11-mv-127234-2-obp-2026","titleEn":"doc-cz-mv-2026-08-11-mv-127234-2-obp-2026"}];
const mvEvent=n=>mvId+'-event-'+String(n).padStart(2,'0');
const mvDocs=()=>structuredClone(mvFixture);
test('MV/GFAA: nine ordered events are six actual listins and three reported events, unchanged membership and unknown outcome',()=>{
 const docs=mvDocs(),before=structuredClone(docs),p=storyProjection(mvId,docs);
 assert.deepEqual(p.events.map(e=>e.event_id),[1,2,3,4,5,6,7,8,9].map(mvEvent));
 assert.deepEqual(p.days.map(d=>d.date),['2026-08-04','2026-08-06','2026-08-11','2026-08-12','2026-09-17','2026-10-07','2026-10-12','2026-10-20','2026-11-03']);
 assert.equal(p.members.length,6);assert.equal(p.context.length,0);assert.equal(p.direct.size,6);
 assert.deepEqual(p.events.filter(e=>e.document_id===null).map(e=>e.event_id),[1,2,5].map(mvEvent));
 assert.equal(p.events[1].date_kind,'received_date');assert.equal(p.events[4].date_kind,'received_date');
 assert.equal(p.origin_status,'RECOUNTED_BY_AUTHORITY');assert.equal(p.outcome,'outcome_unknown');
 assert.equal(p.held.length+p.heldEdges.length,0);assert.deepEqual(p.chapters.map(c=>c.length),[4,1,3,1]);
 assert.deepEqual(p.events.filter(e=>e.branch==='inaction_review').map(e=>e.event_id),[5,8].map(mvEvent));
 assert.deepEqual(docs,before);
});
test('MV/GFAA: 2 new proposals only; 6 existing raw edge items retained; no inferred Godot response or reverse edge',()=>{
 const p=storyProjection(mvId,mvDocs());assert.equal(p.edges.filter(e=>e.layer==='registry').length,6);
 const proposals=p.edges.filter(e=>e.layer==='proposal');assert.equal(proposals.length,2);
 assert.deepEqual(proposals.map(e=>e.id),['R498-REL-01','R498-REL-02']);
 for(const e of proposals){assert.equal(e.type,'navazuje_na');assert.equal(e.evidence.length,2);assert.equal(e.status,'SOURCE_CONFIRMED_CANDIDATE_OWNER_REVIEW');assert.ok(e.basis);assert.match(e.source,/2026-11-03/);assert.match(e.target,/2026-10-(07|12)/)}
 assert.equal(p.edges.filter(e=>e.source.includes('uoou-2026-10-20')&&e.target.includes('2026-10-07')).length,1);
});
test('MV/GFAA: hash/URL/missing document/membership mismatches withhold all dependent events and proposals; restore exact inputs',()=>{
 for(const item of mvDocs()){
  const original=storyProjection(mvId,mvDocs()),affected=original.events.filter(e=>e.evidence.some(x=>x.document_id===item.id)).map(e=>e.event_id);
  const links=original.edges.filter(e=>e.layer==='proposal'&&e.evidence.some(x=>x.document_id===item.id)).map(e=>e.id);
  for(const mode of ['hash','url','missing','membership']){
   let docs=mvDocs();if(mode==='missing')docs=docs.filter(d=>d.id!==item.id);else {const x=docs.find(d=>d.id===item.id);if(mode==='hash')x.publicSha='f'.repeat(64);if(mode==='url')x.url='/documents/other.pdf';if(mode==='membership')x.caseIds=[]}
   const p=storyProjection(mvId,docs);for(const id of affected){assert(p.held.includes(id));assert(!p.events.some(e=>e.event_id===id))}
   for(const id of links){assert(p.heldEdges.includes(id));assert(!p.edges.some(e=>e.id===id))}
   assert.match(renderV5Story(mvId,docs,{mode:'axis'},'cs'),/role="alert"/);
  }
  assert.equal(storyProjection(mvId,mvDocs()).events.length,9);
 }
});
test('MV/GFAA: future exact canonical admission does not duplicate proposal; no promotion of different type',()=>{
 const docs=mvDocs(),p=storyProjection(mvId,docs),item=p.edges.find(e=>e.id==='R498-REL-01'),src=docs.find(d=>d.id===item.source);
 src.registerLinks.push({type:item.type,target:item.target});
 let v=storyProjection(mvId,docs);const exact=v.edges.filter(e=>e.source===item.source&&e.target===item.target);
 assert.equal(exact.length,1);assert.equal(exact[0].layer,'registry');assert.equal(exact[0].reviewedProposalId,item.id);assert.equal(exact[0].evidence.length,2);
 src.registerLinks[0].type='reakce_na';v=storyProjection(mvId,docs);assert.equal(v.edges.filter(e=>e.source===item.source&&e.target===item.target).length,2);
 assert(v.edges.some(e=>e.id===item.id&&e.layer==='proposal'));
});
test('MV/GFAA: CS/EN story, axis, branch chapters, evidence inspector, map and filter output',()=>{
 const docs=mvDocs(),p=storyProjection(mvId,docs);
 for(const lang of ['cs','en']){
  const axis=renderV5Story(mvId,docs,{mode:'axis',selected:mvEvent(5)},lang);
  assert.equal((axis.match(/data-story-row=/g)||[]).length,9);assert.match(axis,/data-story-select="[^"]+-event-05"/);
  assert(axis.includes(p.events[4].evidence[0].url+'#page=1'));
  assert.match(axis,lang==='cs'?/Událost rekapitulovaná; originál nedohledán/:/Reported event; original not located/);
  assert.match(axis,lang==='cs'?/Větev ÚOOÚ – nečinnost/:/ÚOOÚ branch – inaction/);
  assert.match(axis,lang==='cs'?/Rozhodnutí ve věci samé: nedoloženo/:/Merits decision: unverified/);
  assert.match(axis,lang==='cs'?/GFAA \/ žadatel/:/GFAA \/ applicant/);
  assert.doesNotMatch(axis,/Dušan \/ autor/);
  const chapter=renderV5Story(mvId,docs,{mode:'story',chapter:1},lang);assert.equal((chapter.match(/data-story-row=/g)||[]).length,1);assert.match(chapter,/event-05/);
  const map=renderV5Story(mvId,docs,{mode:'map'},lang);assert.match(map,/data-story-semantic="navazuje_na"/);
  assert.match(map,lang==='cs'?/Zdrojově doložený návrh; nikoli schválený registr/:/Source-backed proposal; not approved registry edge/);
  assert(map.includes(p.edges.find(e=>e.id==='R498-REL-01').basis));
  const filtered=renderV5Story(mvId,docs,{mode:'axis',direction:'outgoing'},lang);assert.equal((filtered.match(/data-story-row=/g)||[]).length,4);
  const selected=renderV5Story(mvId,docs,{mode:'axis',selected:mvEvent(9)},lang);for(const e of p.events[8].evidence)assert(selected.includes(e.url+'#page='+e.page));
 }
});
test('MV/GFAA: unrelated case never receives the new events or proposals',()=>{
 const docs=mvDocs();docs.push({id:'doc-unrelated',caseIds:['other'],title:'Other',date:'2026-10-02',registerLinks:[]});
 const p=storyProjection('other',docs);assert.equal(p.events.length,0);assert.equal(p.edges.length,0);assert.equal(p.origin,null);assert.equal(p.context.length,1);
});

// Exact P1 optional source-purpose metadata. No inference from title, no
// new procedural act or dispatch; invalid source evidence stays fail-closed.
import {purposeSummary,purposeEvidence,reviewedPurposeEvidence} from '../web/explorer/registry.mjs';
test('P1 preserves all purpose components and exact source page in CS/EN, without promoting title or delivery',()=>{
 const d={id:'synthetic-purpose',document_type:'user_submission',user_title:'Stížnost na průtahy',public:{pdf:'documents/test-purpose.pdf',sha256:sha,source_public_page_count:3},purpose_evidence_v1:{basis:'source_page_review',pdf_sha256:sha,components:[
  {type:'delay',subtype:'complaint_unanswered_preventive_questions',label_cs:'Stížnost na tvrzené nevyřízení preventivních otázek',page:2},
  {type:'infoRequest',subtype:'information_access_request',label_cs:'Samostatná informační žádost',page:2},
  {type:'reviewRequest',subtype:'criminal_procedure_supervision_request',label_cs:'Žádost o procesní dohled',page:2},
  {type:'criminalReport',subtype:'criminal_report_to_gibs',label_cs:'Trestní oznámení GIBS',page:2}
 ]}};
 const p=purposeEvidence(d);const cs=purposeSummary(p,'cs'),en=purposeSummary(p,'en');assert.equal(cs.verified.length,4);assert.equal(cs.candidates.length,0);assert.match(cs.verifiedBasis,/Doloženo/);assert.match(en.verifiedBasis,/Verified against/);assert.ok(en.verified.some(v=>/suspected offence/.test(v.label)&&v.sourceLabel==='Trestní oznámení GIBS'&&v.page===2));assert.equal(classifyRecord(d).dates.delivery,null);
 for(const mutate of [r=>r.purpose_evidence_v1.pdf_sha256='0'.repeat(64),r=>r.purpose_evidence_v1.components.push({...r.purpose_evidence_v1.components[0]}),r=>r.purpose_evidence_v1.components[0].page=4,r=>r.purpose_evidence_v1.components[0].type='conviction',r=>r.purpose_evidence_v1.components[0].witness='unexpected field',r=>r.public.pdf=null]){
  const broken=structuredClone(d);mutate(broken);assert.deepEqual(reviewedPurposeEvidence(broken),[]);const v=purposeSummary(purposeEvidence(broken),'en');assert.equal(v.verified.length,0);assert.equal(v.candidates.length,0);assert.match(v.verifiedBasis,/not established/);
 }
 const old=structuredClone(d);delete old.purpose_evidence_v1;assert.equal(reviewedPurposeEvidence(old),null);assert.equal(purposeSummary(purposeEvidence(old),'cs').verifiedBasis,null);
});
test('P1 continuation label is directional and bilingual, not a Godot response or formal remedy',()=>{
 const a={id:'newer',submissionSide:'outgoing_from_user_or_alliance'},b={id:'older',submissionSide:'outgoing_from_user_or_alliance'};
 assert.equal(relationEvidenceLabel(a,'navazuje_na',b,'cs'),'navazuje na');assert.equal(relationEvidenceLabel(a,'navazuje_na',b,'en'),'follows up on');
});
import {citationProof} from '../web/explorer/document-evidence.mjs';
test('P2 citation requires both exact source page and target page, without procedural inference',()=>{
 const s={id:'s',url:'/documents/s.pdf',publicSha:'a'.repeat(64),publicPageCount:2,registerLinks:[{type:'odkazuje_na',target:'t'}],documentRelationEvidence:[{target_id:'t',type:'odkazuje_na',basis:'source_page_review',source_sha256:'a'.repeat(64),target_sha256:'b'.repeat(64),source_page:1,target_page:2}]};
 const t={id:'t',url:'/documents/t.pdf',publicSha:'b'.repeat(64),publicPageCount:2,registerLinks:[]};
 assert.match(relationEvidenceLabel(s,'odkazuje_na',t,'cs'),/Důkazní odkaz · zdroj str. 1, cíl str. 2/);
 assert.match(relationEvidenceLabel(s,'odkazuje_na',t,'en'),/Documentary reference · source p. 1, target p. 2/);
 assert.deepEqual(evidenceRelations(s,[s,t]).outgoing[0].targetEvidence,{url:t.url,page:2});
 assert.deepEqual(evidenceRelations(t,[s,t]).incoming[0].sourceEvidence,{url:s.url,page:1});
 assert.equal(graphProjection(s,[s,t],false,'citation').items[0].edges[0].type,'odkazuje_na');
 assert.equal(graphProjection(s,[s,t],false,'other').items.length,0);
 for(const mutate of [(a,b)=>a.documentRelationEvidence[0].source_sha256='0'.repeat(64),(a,b)=>b.releaseExcluded=true,(a,b)=>a.documentRelationEvidence.push({target_id:'t'}),(a,b)=>a.documentRelationEvidence[0].source_page=3,(a,b)=>a.registerLinks=[],(a,b)=>a.registerLinks.push({...a.registerLinks[0]}),(a,b)=>a.documentRelationEvidence[0].basis='inferred',(a,b)=>a.documentRelationEvidence[0].type='reakce_na',(a,b)=>a.documentRelationEvidence[0].target_sha256='c'.repeat(64),(a,b)=>a.documentRelationEvidence[0].target_page=0]){
 const a=structuredClone(s),b=structuredClone(t);mutate(a,b);assert.equal(citationProof(a,b),null);assert.match(relationEvidenceLabel(a,'odkazuje_na',b,'en'),/proof unavailable/);
 }
});
test('P2 graph filter is restored, shared and removed outside graph, without implicit context',async()=>{
 const app=await readBytes(new URL('../ops/release-pipeline/r8.1-authored/app.classification-v1.mjs',import.meta.url),'utf8');
 assert.match(app,/graphContext'\)\.disabled=kind!=='all'/);
 assert.match(app,/searchParams\.set\('graphKind'/);
 assert.match(app,/params\.get\('graphKind'\)/);
 assert.match(app,/\['doc','graphDate','context','graphKind'\]\)clean\.searchParams\.delete/);
});
