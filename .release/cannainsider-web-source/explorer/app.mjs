import {acquire} from './registry.mjs';
import {acquireThematic,renderThematic,renderCanonicalArchive,renderCanonicalCases,renderCaseChronology,projectCaseChronology,searchOverview,normalizeSearch,acquireArticleIndex,searchArticles} from './thematic.mjs';
import {cards, articles, projectCard} from './case-cards.mjs';
import {evidenceType, evidenceDirection, evidenceRelations, publicationEvidence, graphProjection, renderGraphEdge} from './document-evidence.mjs';
const SEARCH_LANG=new URL(location.href).searchParams.get('lang')==='en'?'en':'cs';
const searchText=(cs,en)=>SEARCH_LANG==='en'?en:cs;
// Localize the two existing header routes and the guide source before any
// network read. Their literal Czech HTML hrefs remain the no-JS fallback.
const backLink=document.querySelector('a[href="/"][aria-label="Zpět na hlavní stránku CannaInsider.eu"]');
if(backLink&&SEARCH_LANG==='en'){backLink.href='/en.html';backLink.textContent='← Back to CannaInsider.eu';backLink.setAttribute('aria-label','Back to the CannaInsider.eu homepage');}
for(const link of document.querySelectorAll('a[href="https://cannainsider.eu/chronology/?lang=cs"]')){
 link.href='/chronology/?lang='+SEARCH_LANG;
 if(SEARCH_LANG==='en')link.textContent=link.closest('#guide')?'CannaInsider public chronology':'Public chronology';
}
let DOCS=[],SNAPSHOT_AT=null;
try{
  DOCS=await acquire();
  SNAPSHOT_AT=new Date().toISOString();
  document.getElementById('liveStatus').textContent=DOCS.length+searchText(' veřejných listin',' public records');
}catch{
  document.getElementById('registryStatusRow').classList.add('banner');
  document.getElementById('registryStatusRow').setAttribute('role','alert');
  document.getElementById('liveStatus').textContent=searchText('Registr se nepodařilo ověřit. Nezobrazujeme stará data. Zkus načíst znovu nebo otevři veřejnou chronologii.','The public register could not be verified. No cached data is shown. Reload or open the public chronology.');
}
const CASES=[{"id": "LEG", "name": "Legislativní podklady", "desc": "Tematická skupina materiálů k návrhům předpisů a souvisejících odpovědí.", "question": "Které záznamy mají doložené datum již v chronologii?"}, {"id": "MET", "name": "Metodiky a institucionální odpovědi", "desc": "Tematická skupina metodických příloh a institucionální korespondence.", "question": "Které záznamy jsou přílohy a které jsou odpovědi?"}, {"id": "INF", "name": "Informace a postupy institucí", "desc": "Průřez informačními sděleními. Nejde o jeden společný spis.", "question": "Jaké instituce zdroj uvádí?"}];
const kinds={state_record:"Záznam instituce",user_submission:"Podání",state_record_attachment:"Příloha instituce",appeal:"Opravný prostředek",official_response:"Úřední odpověď",user_submission_attachment:"Příloha k podání",court_order:"Soudní rozhodnutí",alliance_submission:"Podání organizace",private_institution_reply:"Odpověď soukromé instituce",author_analysis:SEARCH_LANG==='en'?'Author analysis':'Autorská analýza',other:"Další typ"};
function normalize(s){return normalizeSearch(s)}
function filterDocs({query='',caseId='',agency='',kind='',delivery='',availability='',sort='desc'}={}){const tokens=normalize(query).split(/\s+/).filter(Boolean);return DOCS.filter(d=>(!caseId||(caseId.startsWith('canonical:')?d.caseIds.includes(caseId.slice(10)):d.caseId===caseId))&&(!agency||d.agency===agency)&&(!kind||d.kind===kind)&&(!delivery||Boolean(d.receivedDate)===(delivery==='present'))&&(!availability||Boolean(d.url)===(availability==='pdf'))&&tokens.every(t=>normalize([d.id,d.pilotId,d.reference,d.searchAlias,d.title,d.titleCs,d.titleEn,d.agency,d.institutionId,...(d.institutionNames??[]),...(d.topics??[]),d.summary,d.caseId,...d.caseIds,kinds[d.kind],CASES.find(c=>c.id===d.caseId)?.name].join(' ')).includes(t))).sort((a,b)=>sort==='asc'?(a.date??'9999').localeCompare(b.date??'9999')||a.id.localeCompare(b.id):(b.date??'0000').localeCompare(a.date??'0000')||b.id.localeCompare(a.id))}

const $=id=>document.getElementById(id); $('refreshView').addEventListener('click',()=>location.reload()); const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const sel=new Set();let page='casefiles',lastFocus=null,toastTimer,caseOpen=null;
const fmt=d=>!d?'Neuvedeno':new Intl.DateTimeFormat('cs-CZ',{dateStyle:'medium',timeZone:'UTC'}).format(new Date(d+'T00:00:00Z'));const displayDate=d=>d.dateContext?(d.verifiedIssueDate?fmt(d.verifiedIssueDate):'Neuvedeno')+' · '+d.dateContext.label+': '+fmt(d.dateContext.date):fmt(d.date);const badge=d=>'<span class="badge '+esc(d.kind)+'">'+esc(kinds[d.kind])+'</span>';
function toast(t){$('toast').textContent=t;$('toast').classList.remove('hidden');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.add('hidden'),2500)}
function fillOptions(id,items){for(const [v,t] of items){const o=document.createElement('option');o.value=v;o.textContent=t;$(id).append(o);}}
if(SNAPSHOT_AT){$('snapshot').dateTime=SNAPSHOT_AT;$('snapshot').textContent=new Intl.DateTimeFormat(searchText('cs-CZ','en-GB'),{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Prague'}).format(new Date(SNAPSHOT_AT));$('liveStatusTime').hidden=false;}
fillOptions('caseFilter',CASES.map(c=>[c.id,'Pracovní téma: '+c.name]));
fillOptions('caseFilter',[...new Set(DOCS.flatMap(d=>d.caseIds))].sort((a,b)=>a.localeCompare(b,'cs')).map(id=>['canonical:'+id,'Identifikátor kauzy: '+id]));fillOptions('agencyFilter',[...new Set(DOCS.map(d=>d.agency))].map(x=>[x,x]));fillOptions('typeFilter',Object.entries(kinds));
// These controls require a separate product/privacy decision before release.
const BATCH_OUTPUT_APPROVED = false;
if(!BATCH_OUTPUT_APPROVED){
 for(const id of ['exportTop','exportSelected','printSelected']) $(id).hidden=true;
}

function graphNode(doc){return '<button type="button" class="graph-node" data-doc="'+esc(doc.id)+'"><small>'+esc(doc.pilotId)+' · '+esc(doc.agency)+'</small><strong>'+esc(doc.title)+'</strong></button>';}
function renderGraph(){
 const graphBack=$('graphReviewReturn');
 const card=cards.find(x=>x.key===activeReview);
 graphBack.hidden=!card;
 graphBack.innerHTML=card?'<button type="button" class="btn" data-review="'+esc(card.key)+'">Zpět na přehled '+esc(card.reference)+'</button>':'';
 const center=DOCS.find(d=>d.id===$('graphDoc').value);
 const field=$('graphDate').value==='receivedDate'?'receivedDate':'date';
 if(!center){$('graphNetwork').textContent='Žádná listina v aktuálním výřezu.';$('graphTimeline').replaceChildren();return;}
 const projection=graphProjection(center,DOCS,$('graphContext').checked);
 const items=projection.items.sort((a,b)=>(a.doc[field]??'9999').localeCompare(b.doc[field]??'9999')||a.doc.id.localeCompare(b.doc.id));

 const out=items.map(x=>'<li class="spoke '+x.mode+'"><span class="stem" aria-hidden="true"></span><div class="spoke-content"><div class="spoke-meta"><time>'+esc(field==='date'?displayDate(x.doc):fmt(x.doc[field]))+'</time><span>'+esc(x.label)+'</span></div>'+graphNode(x.doc)+(x.edges.length?'<ul class="relation-edges">'+x.edges.map(renderGraphEdge).join('')+'</ul>':'')+'</div></li>').join('');
 $('graphNetwork').innerHTML='<div class="center-node"><p>STŘEDOVÁ LISTINA · '+esc(field==='date'?displayDate(center):fmt(center[field]))+'</p>'+graphNode(center)+'</div>'+(out?'<ul class="spokes">'+out+'</ul>':'<p class="graph-empty">Pro tuto listinu se v registru nezobrazila žádná další zaznamenaná vazba. To neznamená, že vazba neexistuje.</p>')+(projection.missing.length?'<div class="sourcebox"><strong>Evidované vazby s nedostupným cílem</strong><ul class="relation-edges">'+projection.missing.map(renderGraphEdge).join('')+'</ul><p>Cílový záznam není v načteném veřejném registru.</p></div>':'');
 $('graphTimeline').innerHTML=[...items,{doc:center,label:'středová listina'}].sort((a,b)=>(a.doc[field]??'9999').localeCompare(b.doc[field]??'9999')||a.doc.id.localeCompare(b.doc.id)).map(x=>'<li>'+esc(field==='date'?displayDate(x.doc):fmt(x.doc[field]))+' · '+esc(x.doc.title)+' <small>('+esc(x.label)+')</small></li>').join('');
}
fillOptions('graphDoc', DOCS.map(d=>[d.id,d.pilotId+' · '+d.title]));
const defaultGraph=DOCS.find(d=>d.pilotId==='CI-P10');
if(defaultGraph)$('graphDoc').value=defaultGraph.id;
for(const id of ['graphDoc','graphDate','graphContext'])$(id).addEventListener('change',renderGraph);
$('printSelected').addEventListener('click',()=>{
 if(!BATCH_OUTPUT_APPROVED)return;
 const docs=DOCS.filter(d=>sel.has(d.id));
 if(!docs.length)return;
 $('printSheet').innerHTML='<h1>Podklady k revizi</h1><p>Evidence Explorer · '+docs.length+' listin · výřez '+esc($('snapshot').textContent)+'</p><ol>'+docs.map(d=>'<li><strong>'+esc(d.title)+'</strong><br>'+esc(d.agency)+' · '+esc(d.reference||d.id)+'<br>Vydání: '+fmt(d.date)+' · Doručení: '+fmt(d.receivedDate)+'<br><a href="'+esc(d.url?new URL(d.url,'https://cannainsider.eu').href:'')+'">'+esc(d.url?new URL(d.url,'https://cannainsider.eu').href:'')+'</a></li>').join('')+'</ol>';
 document.body.classList.add('printing');window.print();
});
window.addEventListener('afterprint',()=>document.body.classList.remove('printing'));

const savedKey='evidence-explorer.saved-sets.v1';
const maxSaved=50,maxName=80,maxIds=1000;
const canonicalId=/^[A-Za-z0-9_-]{1,200}$/;
let deleteId=null;
const notifySaved=(message,err=false)=>{
 $('savedStatus').textContent=message;
 $('savedStatus').classList.toggle('saved-error',err);
};
const sameName=(a,b)=>a.localeCompare(b,'cs',{sensitivity:'accent'})===0;
function readSaved(){
 const raw=localStorage.getItem(savedKey);
 if(!raw)return [];
 const parsed=JSON.parse(raw);
 if(parsed?.version!==1||!Array.isArray(parsed.sets)||parsed.sets.length>maxSaved)throw Error('invalid storage');
 const seen=new Set();
 for(const x of parsed.sets){
  if(typeof x?.id!=='string'||!canonicalId.test(x.id)||seen.has(x.id)||typeof x.name!=='string'||!x.name.trim()||x.name.length>maxName||!Array.isArray(x.ids)||x.ids.length>maxIds||x.ids.some(id=>typeof id!=='string'||!canonicalId.test(id))||typeof x.updated!=='string'||!Number.isFinite(Date.parse(x.updated)))throw Error('invalid saved set');
  seen.add(x.id);
 }
 return parsed.sets;
}
function writeSaved(sets){
 const raw=JSON.stringify({version:1,sets});
 localStorage.setItem(savedKey,raw);
 if(localStorage.getItem(savedKey)!==raw)throw Error('save not verified');
}
function renderSaved(){
 let sets;
 try{sets=readSaved()}catch{
  $('savedList').replaceChildren();notifySaved('Uložené výběry nelze přečíst. Prohlížeč je může blokovat. Nic jsem nepřepsal.',true);return;
 }
 $('savedList').innerHTML=sets.length?sets.toSorted((a,b)=>b.updated.localeCompare(a.updated)).map(d=>{
  const time=new Intl.DateTimeFormat('cs-CZ',{dateStyle:'medium',timeStyle:'short'}).format(new Date(d.updated));
  return '<li class="saved-card"><div><strong>'+esc(d.name)+'</strong><span class="meta">'+new Set(d.ids).size+' listin · '+esc(time)+'</span></div><div class="saved-actions">'+(deleteId===d.id?'<span>Opravdu smazat?</span><button type="button" class="btn" data-saved-cancel="'+esc(d.id)+'">Ponechat</button><button type="button" class="btn danger" data-saved-remove="'+esc(d.id)+'">Smazat výběr</button>':'<button type="button" class="btn" data-saved-open="'+esc(d.id)+'">Načíst výběr</button><button type="button" class="btn" data-saved-add="'+esc(d.id)+'">Přidat k aktuálnímu</button><button type="button" class="btn" data-saved-delete="'+esc(d.id)+'" aria-label="Smazat '+esc(d.name)+'">Smazat</button>')+'</div></li>';
 }).join(''):'<li class="saved-empty">Zatím žádné uložené výběry.</li>';
}
$('saveSetForm').addEventListener('submit',e=>{
 e.preventDefault();
 const name=$('savedName').value.trim();
 if(!name||name.length>maxName||!sel.size)return;
 try{
  const sets=readSaved();
  if(sets.find(s=>sameName(s.name,name))){notifySaved('Tento název už používáš. Zvol jiný, aby se původní výběr nepřepsal.',true);return}
  if(sets.length>=maxSaved){notifySaved('Máš uložených 50 výběrů. Než přidáš další, jeden smaž.',true);return}
  if(sel.size>maxIds){notifySaved('Výběr je příliš velký. Rozděl ho na menší části.',true);return}
  writeSaved([...sets,{id:crypto.randomUUID(),name,ids:[...sel],updated:new Date().toISOString()}]);
  $('savedName').value='';deleteId=null;renderSaved();notifySaved('Výběr uložen: '+name);
 }catch{notifySaved('Uložení se nepodařilo ověřit. Zkontroluj, zda prohlížeč povoluje data webu.',true)}
});
$('savedList').addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(!b)return;
 const {savedOpen,savedAdd,savedDelete,savedCancel,savedRemove}=b.dataset;
 try{
  const sets=readSaved(), item=sets.find(x=>x.id===(savedOpen||savedAdd||savedDelete||savedCancel||savedRemove));
  if(!item){renderSaved();return}
  if(savedDelete){deleteId=item.id;renderSaved();$('savedList').querySelector('[data-saved-cancel]')?.focus();return}
  if(savedCancel){deleteId=null;renderSaved();$('savedList').querySelector('[data-saved-delete="'+item.id+'"]')?.focus();return}
  if(savedRemove){
   writeSaved(sets.filter(x=>x.id!==item.id));deleteId=null;renderSaved();$('savedName').focus();notifySaved('Uložený výběr smazán. Listiny ani aktuální výběr se nezměnily.');return;
  }
  const visible=new Set(DOCS.map(d=>d.id));const ids=[...new Set(item.ids)];
  const available=ids.filter(id=>visible.has(id)), unavailable=ids.length-available.length;
  if(!available.length){notifySaved('Žádná listina z tohoto výběru teď není ve výřezu. Uložený výběr zůstává beze změny.',true);return}
  if(savedOpen&&sel.size&&[...sel].some(id=>!available.includes(id))&&!window.confirm('Načtení nahradí aktuální výběr na stránce. Uložené výběry se nezmění. Pokračovat?'))return;
  if(savedOpen)sel.clear();
  available.forEach(id=>sel.add(id));renderSelected();render();
  notifySaved((savedAdd?'Přidáno k výběru: ':'Načten výběr: ')+item.name+'. '+available.length+' dostupných'+(unavailable?', chybí '+unavailable+' ve stávajícím výřezu.':' listin.'),unavailable>0);
 }catch{notifySaved('Změnu uložených výběrů se nepodařilo ověřit.',true)}
});
window.addEventListener('storage',e=>{if(e.key===savedKey||e.key===null){deleteId=null;if(page==='selected')renderSaved()}});

function current(){return filterDocs({query:$('query').value,caseId:$('caseFilter').value,agency:$('agencyFilter').value,kind:$('typeFilter').value,delivery:$('dateFilter').value,availability:$('pdfFilter').value,sort:$('sortFilter').value})}
function row(d){return '<tr><td><input type="checkbox" data-select="'+esc(d.id)+'" aria-label="Vybrat '+esc(d.id)+'" '+(sel.has(d.id)?'checked':'')+'></td><td class="mono">'+esc(displayDate(d))+'</td><td><button class="doc-title" data-doc="'+esc(d.id)+'">'+esc(SEARCH_LANG==='en'?(d.titleEn||d.title):d.title)+'</button><span class="meta">'+esc(d.pilotId)+' · '+esc(d.reference||d.caseId)+'</span></td><td>'+esc(d.agency)+'</td><td>'+badge(d)+'</td></tr>'}
function updateSelection(){const n=sel.size;$('side-count').textContent=n;$('exportTop').textContent='Export výběru ('+n+')';$('exportTop').disabled=!BATCH_OUTPUT_APPROVED||!n;$('exportSelected').disabled=!BATCH_OUTPUT_APPROVED||!n;$('printSelected').disabled=!BATCH_OUTPUT_APPROVED||!n;$('saveSelection').disabled=!n;$('clearSelected').disabled=!n;document.querySelectorAll('input[data-select]').forEach(x=>x.checked=sel.has(x.dataset.select));const docs=current();$('selectAll').textContent=docs.length&&docs.every(d=>sel.has(d.id))?'Zrušit výběr výsledků':'Vybrat všechny výsledky';$('selectAll').disabled=!docs.length;const d=DOCS.find(x=>x.id===$('drawer').dataset.doc);if(d&&$('detailSelect'))$('detailSelect').textContent=sel.has(d.id)?'Odebrat z výběru':'Přidat do výběru'}
const PAGE_SIZE=30;let resultPage=0;
function render(){const docs=current(), pages=Math.max(1,Math.ceil(docs.length/PAGE_SIZE));
 resultPage=Math.max(0,Math.min(resultPage,pages-1));
 $('count').textContent=docs.length+' z '+DOCS.length+' listin';
 $('results').innerHTML=docs.slice(resultPage*PAGE_SIZE,(resultPage+1)*PAGE_SIZE).map(row).join('');
 $('empty').hidden=docs.length!==0;$('pager').hidden=pages===1;
 $('pageLabel').textContent='Strana '+(resultPage+1)+' z '+pages;
 $('previousPage').disabled=resultPage===0;$('nextPage').disabled=resultPage>=pages-1;updateSelection();
}
$('previousPage').addEventListener('click',()=>{resultPage--;render()});
$('nextPage').addEventListener('click',()=>{resultPage++;render()});
const documentFilterIds=['query','caseFilter','agencyFilter','typeFilter','dateFilter','pdfFilter','sortFilter'];
function documentFilterState(){return Object.fromEntries(documentFilterIds.map(id=>[id,$(id).value]));}
function documentHistoryState(){return {...(history.state??{}),ciExplorerDocumentFilters:documentFilterState()};}
function persistDocumentFilters(){
 if(page!=='documents')return;
 const url=new URL(location.href),query=$('query').value.trim().slice(0,200);
 if(query)url.searchParams.set('q',query);else url.searchParams.delete('q');
 history.replaceState(documentHistoryState(),'',url);
}
function restoreDocumentFilters(params){
 const state=history.state?.ciExplorerDocumentFilters;
 // The current URL query remains authoritative. Select filters are scoped
 // to this Explorer history entry and accepted only if the option exists.
 $('query').value=(params.get('q')??'').slice(0,200);
 for(const id of documentFilterIds.slice(1)){
  const input=$(id),value=state?.[id];
  input.value=typeof value==='string'&&[...input.options].some(o=>o.value===value)?value:id==='sortFilter'?'desc':'';
 }
 resultPage=0;render();
}
function resetPage(){resultPage=0;render();persistDocumentFilters()}
function documentLink(d){const links=[d.url&&['Otevřít veřejné PDF u zdroje',d.url],d.html&&['Otevřít veřejnou HTML listinu',d.html]].filter(Boolean);return links.length?links.map(([label,href])=>'<a class="btn" href="'+esc(new URL(href,'https://cannainsider.eu').href)+'" target="_blank" rel="noopener noreferrer">'+label+'</a>').join(' '):'<p class="muted" role="note">Veřejný registr u tohoto záznamu neuvádí PDF ani HTML.</p>'}

function renderCases(){if(caseOpen){const c=CASES.find(c=>c.id===caseOpen),d=filterDocs({caseId:c.id,sort:'asc'});$('caseList').hidden=true;$('caseDetail').hidden=false;$('caseDetail').innerHTML='<div class="read-card"><button class="btn" data-backcases>Všechna témata</button><h2>'+esc(c.name)+'</h2><p>'+esc(c.desc)+'</p><p><strong>Otevřená otázka:</strong> '+esc(c.question)+'</p><button class="btn" data-filtercase="'+esc(c.id)+'">Zobrazit všech '+d.length+' souvisejících listin</button></div><div class="read-card"><h3>Přehled podle data — '+d.length+' událostí</h3><div class="timeline">'+d.map(x=>'<div class="event"><time>'+esc(displayDate(x))+'</time><button class="doc-title" data-doc="'+esc(x.id)+'">'+esc(x.title)+'</button> '+badge(x)+'<p>'+esc(x.summary)+'</p></div>').join('')+'</div></div>';}else{$('caseList').hidden=false;$('caseDetail').hidden=true;$('caseList').innerHTML=CASES.map(c=>'<div class="case-card"><span class="pill">'+esc(c.id)+' · Model</span><h3>'+esc(c.name)+'</h3><p>'+esc(c.desc)+'</p><p><b>'+filterDocs({caseId:c.id}).length+' listin</b> v časové ose.</p><button class="btn primary" data-case="'+esc(c.id)+'">Otevřít kauzu</button></div>').join('')}}
function renderSelected(){const docs=DOCS.filter(d=>sel.has(d.id));$('selectedList').innerHTML=docs.length?'<div class="table-scroll"><table class="table"><thead><tr><th>Výběr</th><th>Datum vydání</th><th>Listina</th><th>Instituce</th><th>Stav</th></tr></thead><tbody>'+docs.map(row).join('')+'</tbody></table></div>':'<div class="empty"><strong>Zatím žádné listiny</strong><p>Zaškrtněte záznamy v registru a vraťte se sem.</p><button class="btn" data-golist>Otevřít registr</button></div>';updateSelection()}
let activeReview=null;
const cardLink=(id,label,style='btn')=>'<button type="button" class="'+style+'" data-doc="'+esc(id)+'">'+esc(label)+'</button>';
const caseDate=doc=>doc.dateContext?'<span>'+esc(displayDate(doc))+'</span>':doc.date?'<time datetime="'+esc(doc.date)+'">'+fmt(doc.date)+'</time>':'<span>Datum v registru chybí</span>';
const searchKindsEn={state_record:'Institution record',user_submission:'Submission',state_record_attachment:'Institution attachment',appeal:'Appeal',official_response:'Official response',user_submission_attachment:'Submission attachment',court_order:'Court record',alliance_submission:'Organisation submission',private_institution_reply:'Private institution reply',author_analysis:'Author analysis',other:'Other record'};
const searchDocTitle=d=>SEARCH_LANG==='en'?(d.titleEn||d.title):d.title;
const searchDocKind=d=>SEARCH_LANG==='en'?(searchKindsEn[d.kind]||searchKindsEn.other):kinds[d.kind];
let articleIndexPromise=null,articleSearchTicket=0;
function searchURL(query){const url=new URL(location.href);if(query)url.searchParams.set('q',query);else url.searchParams.delete('q');url.searchParams.set('lang',SEARCH_LANG);url.searchParams.set('view','casefiles');if(url.href!==location.href)history.replaceState(null,'',url);}
if(SEARCH_LANG==='en'){
 $('homeSearchPanel').lang='en';$('homeSearchLabel').textContent='Search cases, records and articles';$('homeSearchForm').setAttribute('aria-label','Search cases, records and articles');$('homeQuery').placeholder='Case number, topic, institution or title';$('homeSearchSubmit').textContent='Search';$('clearHomeQuery').textContent='Clear';$('refreshView').querySelector('small').textContent='Reload';$('liveStatusTime').firstChild.textContent=' · updated ';const back=document.querySelector('.topline a[href="/"]');if(back){back.textContent='← Back to CannaInsider.eu';back.setAttribute('aria-label','Back to CannaInsider.eu homepage');}
}
async function renderArticleMatches(query){
 const ticket=++articleSearchTicket,status=$('homeArticleStatus'),results=$('homeArticleResults');status.hidden=!query;results.hidden=!query;results.replaceChildren();if(!query)return;
 status.textContent=searchText('Načítám titulky a anotace článků…','Loading article titles and summaries…');
 try{
  if(!articleIndexPromise)articleIndexPromise=acquireArticleIndex().catch(error=>{articleIndexPromise=null;throw error});
  const data=await articleIndexPromise;if(ticket!==articleSearchTicket||page!=='casefiles'||activeReview)return;
  const hits=searchArticles(query,data.cs,data.en,SEARCH_LANG);
  status.textContent=searchText(hits.length+' článků v publikovaných archivech; hledáme v titulcích a anotacích, nikoli v plném textu.',hits.length+' articles in the published archives; title and summary search, not full text.');
  const articleRows=hits.map(g=>{const a=g.selected;const fallback=a.lang!==SEARCH_LANG?searchText(' · odkaz v jiném jazyce',' · other-language archive link'):'';return '<li><span class="meta">'+esc(searchText('Článek','Article')+' · '+a.date+fallback)+'</span><a class="doc-title" lang="'+esc(a.lang)+'" href="'+esc(a.path)+'">'+esc(a.title)+'</a></li>'});
  results.innerHTML='<h4>'+searchText('Články a souvislosti (nikoli listiny)','Articles and context (not records)')+'</h4>'+(articleRows.length?'<ul>'+articleRows.join('')+'</ul>':'<p class="muted">'+searchText('V titulcích a anotacích není shoda.','No matching article titles or summaries.')+'</p>');
 }catch{if(ticket!==articleSearchTicket||page!=='casefiles'||activeReview)return;status.textContent=searchText('Archiv článků se nepodařilo ověřit. Výsledky listin tím nejsou dotčeny.','The article archives could not be verified. Record results are unaffected.');results.replaceChildren();}
}
function renderHomeSearch(focus=false){
 const query=$('homeQuery').value.trim().slice(0,200),status=$('homeResultStatus'),results=$('homeResults');
 status.hidden=!query;results.hidden=!query;results.replaceChildren();renderArticleMatches(query);if(!query)return;
 if(!DOCS.length){status.textContent=searchText('Veřejný registr není ověřen; výsledky kauz a listin nezobrazujeme.','The public register is not verified; case and record results are not shown.');return;}
 const found=searchOverview(query,DOCS,cards,CASES,filterDocs({query}));
 const totalCases=found.cards.length+found.themes.length+found.caseIds.length;
 status.textContent=searchText(totalCases+' přehledů, témat a identifikátorů kauz · '+found.documents.length+' odpovídajících listin',totalCases+' case overviews, topics and case identifiers · '+found.documents.length+' matching records');
 const caseHits=[...found.cards.map(c=>'<li><span class="meta">'+esc(searchText('Přehled kauzy','Case overview (Czech)')+' · '+c.reference+' · '+searchText(c.matchReason,c.directMatch?'title / reference / overview':'related matching record'))+'</span><button type="button" class="doc-title" data-review="'+esc(c.key)+'" lang="cs">'+esc(c.title)+'</button></li>'),...found.themes.map(t=>'<li><span class="meta">'+esc(searchText('Pracovní téma','Working topic')+' · '+t.count+' '+searchText('listin','records'))+'</span><button type="button" class="doc-title" data-filtercase="'+esc(t.id)+'" lang="cs">'+esc(t.name)+'</button></li>'),...found.caseIds.map(c=>'<li><span class="meta">'+esc(searchText('Identifikátor kauzy v registru','Case identifier in the register')+' · '+c.count+' '+searchText('listin','records'))+'</span><button type="button" class="doc-title" data-filtercase="canonical:'+esc(c.id)+'">'+esc(c.id)+'</button></li>')];
 const docHits=found.documents.slice(0,8).map(d=>'<li><span class="meta">'+esc(searchDocKind(d))+' · '+esc(d.reference||d.id)+' · '+esc(d.agency)+(SEARCH_LANG==='en'&&!d.titleEn?' · Czech title':'')+'</span><button type="button" class="doc-title" data-doc="'+esc(d.id)+'" lang="'+(SEARCH_LANG==='en'&&d.titleEn?'en':'cs')+'">'+esc(searchDocTitle(d))+'</button></li>');
 results.innerHTML='<h3 id="homeResultsHeading" tabindex="-1">'+searchText('Výsledky hledání','Search results')+'</h3><h4>'+searchText('Kauzy a témata','Cases and topics')+'</h4>'+(caseHits.length?'<ul>'+caseHits.slice(0,8).join('')+'</ul>'+(caseHits.length>8?'<details><summary>'+searchText('Další výsledky kauz a témat','More case and topic results')+' ('+(caseHits.length-8)+')</summary><ul>'+caseHits.slice(8).join('')+'</ul></details>':''):'<p class="muted">'+searchText('Žádný odpovídající přehled, téma ani identifikátor kauzy.','No matching overview, topic or case identifier.')+'</p>')+'<h4>'+searchText('Listiny','Public records')+'</h4>'+(docHits.length?'<ul>'+docHits.join('')+'</ul><button type="button" class="btn" data-home-all>'+searchText('Zobrazit všech '+found.documents.length+' listin v registru','View all '+found.documents.length+' matching records in the register (Czech interface)')+'</button>':'<p class="muted">'+searchText('Žádná odpovídající listina v načteném registru.','No matching record in the loaded register.')+'</p>');
 if(focus)$('homeResultsHeading')?.focus();
}
$('homeQuery').addEventListener('input',()=>renderHomeSearch());
$('homeSearchForm').addEventListener('submit',e=>{e.preventDefault();searchURL($('homeQuery').value.trim().slice(0,200));renderHomeSearch(true)});
$('clearHomeQuery').addEventListener('click',()=>{$('homeQuery').value='';searchURL('');renderHomeSearch();$('homeQuery').focus()});
// Reviewed step label has priority over the broad kind in the registry.
// A fee-refund summons is a summons, not a decision on the cassation.
function stepKindLabel(step){
 if(step.kind==='Výzva soudu'||step.kind==='Rozhodnutí')return step.kind;
 if(['user_submission','alliance_submission','appeal'].includes(step.doc.kind))return 'Podání · '+step.kind;
 return step.kind;
}
function renderCasefiles(){
 const list=$('casefilesList'), detail=$('casefileDetail');
 const card=cards.find(x=>x.key===activeReview);
 list.hidden=Boolean(card);detail.hidden=!card;$('homeSearchPanel').hidden=Boolean(card);
 if(!card){
  renderHomeSearch();
  list.innerHTML=cards.map(x=>'<article class="read-card overview-card"><span class="pill">'+esc(x.type+' · '+x.reference)+'</span><h2>'+esc(x.title)+'</h2><p>'+esc(x.about)+'</p><button class="btn primary" type="button" data-review="'+esc(x.key)+'">Otevřít '+esc(x.reference)+'</button></article>').join('');
  return;
 }
 const cv=projectCard(card,DOCS);
 if(['case-cz-ms-praha-18a17-2026','case-cz-ms-praha-18a23-2026'].includes(card.exactCaseId)){
  detail.innerHTML='<header class="read-card overview-header"><span class="pill">'+esc(card.type+' · '+card.reference)+'</span><h2 id="caseReviewTitle" tabindex="-1">'+esc(card.title)+'</h2><p>'+esc(card.about)+'</p><p>'+esc(card.authority)+'</p><div class="case-actions"><button type="button" class="btn" data-review-back>Všechny přehledy</button>'+(cv.graphId?'<button type="button" class="btn" data-open-graph="'+esc(cv.graphId)+'">Zobrazit vazby v pavouku</button>':'')+'</div></header>'+renderCaseChronology(card.exactCaseId,DOCS,SEARCH_LANG);
  return;
 }
 if(card.key==='54-2021'){
  const source=projectCaseChronology('case-cz-pcr-ku-interni-prezkum',DOCS).documentary;
  detail.innerHTML='<header class="read-card overview-header"><span class="pill">Dokumentové téma · 54/2021</span><h2 id="caseReviewTitle" tabindex="-1">'+esc(card.title)+'</h2><p>'+esc(card.about)+'</p><p>'+esc(card.authority)+'</p><p><strong>Předloha rozkazu:</strong> '+(source?'11. listopadu 2021 · ověřený veřejný textový přepis, nikoli originál. '+cardLink(source.id,'Detail rozkazu','doc-title case-source'):'Datum a totožnost předlohy se nepodařilo ověřit.')+'</p><p>Evidence policejní odpovědi a dávky příloh není následným procesním krokem rozkazu. Datum vydání metodických příloh zatím nedoloženo; toto není chronologie soudního řízení.</p><div class="case-actions"><button type="button" class="btn" data-review-back>Všechny přehledy</button>'+(cv.graphId?'<button type="button" class="btn" data-open-graph="'+esc(cv.graphId)+'">Zobrazit vazby v pavouku</button>':'')+'</div></header>'+cv.groups.map(g=>'<section class="read-card"><h3>'+esc(g.title)+'</h3><ul class="evidence-steps">'+g.steps.map(x=>'<li>'+caseDate(x.doc)+' · '+esc(x.kind)+'<p>'+esc(x.note)+'</p>'+cardLink(x.doc.id,'Listina: '+x.doc.title,'doc-title case-source')+'</li>').join('')+'</ul></section>').join('');
  return;
 }
 const undated=cv.groups.some(g=>g.steps.some(x=>!x.doc.date));
 const latest=cv.latest.length?cv.latest.map(x=>caseDate(x.doc)+' · <strong>'+esc(stepKindLabel(x))+'</strong><br>'+esc(x.note)+'<br>'+cardLink(x.doc.id,'Doloženo listinou: '+x.doc.title,'doc-title case-source')).join('<br><br>')+(undated?'<br><small>Některé podklady nemají datum; z nich nelze určit, zda jsou novější.</small>':''):'Poslední krok nelze z dostupných datovaných podkladů určit.';
 const sections=cv.groups.map(g=>'<section class="read-card"><h3>'+esc(g.title)+'</h3><ol class="evidence-steps">'+g.steps.map(x=>'<li><div class="evidence-step-meta">'+caseDate(x.doc)+' <span class="pill">'+esc(stepKindLabel(x))+'</span></div><p>'+esc(x.note)+'</p>'+cardLink(x.doc.id,'Listina: '+x.doc.title,'doc-title case-source')+'</li>').join('')+'</ol></section>').join('');
 const more=cv.more.length?'<details class="read-card"><summary>Další listiny přiřazené v registru ('+cv.more.length+')</summary><ul>'+cv.more.map(d=>'<li>'+caseDate(d)+' · '+cardLink(d.id,d.title,'doc-title case-source')+'</li>').join('')+'</ul></details>':'';
 detail.innerHTML='<header class="read-card overview-header"><span class="pill">'+esc(card.type+' · '+card.reference)+'</span><h2 id="caseReviewTitle" tabindex="-1">'+esc(card.title)+'</h2><div class="case-summary-grid"><div class="case-brief"><h3>O co jde</h3><p>'+esc(card.about)+'</p></div><div class="case-brief"><h3>Kdo věc řeší</h3><p>'+esc(card.authority)+'</p></div><div class="case-brief"><h3>Poslední skutečně doložený krok na kartě</h3><p>'+latest+'</p></div><div class="case-brief"><h3>Co zatím nevíme</h3><p>'+esc(card.unknown)+'</p></div></div><p class="case-scope">Vybrané podklady, ne úplný spis. Data v ose jsou data z veřejného registru; nejsou automaticky daty doručení.</p>'+(cv.missing?'<p role="status">V načteném registru chybí '+cv.missing+' podkladů pro tento přehled. Nezobrazený podklad neznamená, že listina neexistuje.</p>':'')+'<div class="case-actions"><button type="button" class="btn" data-review-back>Všechny přehledy</button>'+(cv.graphId?'<button type="button" class="btn" data-open-graph="'+esc(cv.graphId)+'">Zobrazit vazby v pavouku</button>':'')+'</div></header>'+sections+more;
}
function renderArticles(){
 $('articlesList').innerHTML=articles.map(entry=>{
  const sources=entry.sources.map(id=>DOCS.find(x=>x.id===id)).filter(Boolean);
  return '<article class="read-card overview-card"><span class="pill">Článek · autorský text</span><h2>'+esc(entry.title)+'</h2><p>'+esc(entry.text)+'</p><p><a class="btn primary" href="'+esc(entry.href)+'" target="_blank" rel="noopener noreferrer">Číst článek na CannaInsideru</a></p>'+(sources.length?'<p><strong>Samostatný podklad:</strong> '+sources.map(x=>cardLink(x.id,'Zobrazit záznam v registru','doc-title case-source')).join(' ')+'</p>':'<p>Podklad se v načteném registru nepodařilo dohledat.</p>')+'</article>';
 }).join('');
}
function caseHash(){return page==='casefiles'&&activeReview?'#kauza-'+activeReview:page==='articles'?'#souvislosti':page==='casefiles'?'#kauzy':'';}
const viewByPage={documents:'all',casefiles:'casefiles',cases:'cases',articles:'articles',graph:'graph',selected:'selected',guide:'guide',courts:'courts',godot:'godot',slalom:'slalom'};
const pageByView=Object.fromEntries(Object.entries(viewByPage).map(([k,v])=>[v,k]));
function putLocation(hash,replace=false){
 const url=new URL(location.href);url.searchParams.set('view',viewByPage[page]);url.hash=hash;
 let state=null;
 if(page==='documents'){
  const query=$('query').value.trim().slice(0,200);
  if(query)url.searchParams.set('q',query);else url.searchParams.delete('q');
  state={ciExplorerDocumentFilters:documentFilterState()};
 }
 if(url.href!==location.href)history[replace?'replaceState':'pushState'](state,'',url);
 else if(state)history.replaceState(state,'',url);
}
function replaceHash(hash){putLocation(hash,true);}
/* V4 workbench: reorganize the exact already-rendered, audited archive DOM.
   No new data source, endpoints, trust checks, or inferred relationships. */
function courtWorkbench(rows){
 const branches=[...rows.querySelectorAll(':scope > [data-docket-id]')];
 const nsz=rows.querySelector(':scope > article:not([data-docket-id])');
 if(!branches.length||!nsz||!nsz.querySelector('[data-nsz-group]'))return;
 const label=(cs,en)=>searchText(cs,en), el=(tag,cls,name)=>{
  const n=document.createElement(tag);if(cls)n.className=cls;if(name)n.textContent=name;return n;
 };
 const ids=[...branches.map(x=>x.dataset.docketId),'nsz'];
 const archive=[...branches,nsz];
 // Verify the exact existing presentation boundaries before changing anything.
 if(archive.some((node,i)=>!node.querySelector(':scope > h2')||!node.querySelector(':scope > details')
     ||(i<branches.length&&!node.querySelector(':scope > ul'))))return;
 const wrap=el('div','court-workbench'), rail=el('div','court-controls'), picker=el('div','court-picker');
 const search=el('input'); search.type='search';search.placeholder=label('Spisová značka, soud nebo téma','Case reference, court or topic');
 search.setAttribute('aria-label',search.placeholder);
 const type=el('select');type.setAttribute('aria-label',label('Druh archivní větve','Archive branch type'));
 for(const [key,name] of [['all',label('Všechny větve','All branches')],['courts',label('Soudní větve','Court branches')],['nsz',label('Předžalobní NSZ','Pre-litigation archive')]]){
  const option=el('option','',name);option.value=key;type.append(option);
 }
 rail.append(search,type);
 picker.setAttribute('role','group');picker.setAttribute('aria-label',label('Archivní větve','Archive branches'));
 const status=el('p','court-choice-status');status.setAttribute('role','status');
 const grid=el('div','court-grid'), detail=el('div','court-detail'), cap=el('h2','court-detail-title');
 const tabs=el('div','court-tabs');tabs.setAttribute('role','tablist');tabs.setAttribute('aria-label',label('Části archivní větve','Archive branch sections'));
 const names=[label('O čem je případ','Overview'),label('Listiny','Records'),label('Časová osa','Timeline'),label('Další zdroje','Other sources')];
 const buttons=names.map((name,i)=>{
  const b=el('button','',name);b.type='button';b.id='court-tab-'+i;b.setAttribute('role','tab');b.setAttribute('aria-controls','court-panel-'+i);tabs.append(b);return b;
 });
 const panels=names.map((_,i)=>{
  const p=el('section','court-panel');p.id='court-panel-'+i;p.setAttribute('role','tabpanel');p.setAttribute('aria-labelledby',buttons[i].id);p.tabIndex=0;return p;
 });
 detail.append(cap,tabs,...panels);grid.append(picker,detail);wrap.append(rail,status,grid);
 const prepared=archive.map((node,i)=>{
  const heading=node.querySelector(':scope > h2'), original=node.querySelector(':scope > ul');
  const docs=[...node.querySelectorAll(':scope > details')];
  const overview=[...node.children].filter(x=>x!==heading&&x!==original&&!docs.includes(x));
  const hay=normalizeSearch([heading.textContent,...overview.map(x=>x.textContent)].join(' '));
  const list=docs.flatMap(group=>[...group.querySelectorAll('li[data-membership]')]);
  const date=x=>/^\d{4}-\d{2}-\d{2}(?=\s)/.exec(x.firstChild?.textContent?.trim()||'')?.[0]||'';
  const timeline=[...list].sort((a,b)=>{const x=date(a),y=date(b);return x===y?0:!x?1:!y?-1:x.localeCompare(y)});
  return {id:ids[i],title:heading.textContent,overview,docs,timeline,original,hay};
 });
 let shown=null, tab=0;
 function setTab(i,focus=false){
  tab=i;buttons.forEach((b,j)=>{b.setAttribute('aria-selected',String(j===i));b.tabIndex=j===i?0:-1;panels[j].hidden=j!==i;});
  if(focus)buttons[i].focus();
 }
 buttons.forEach((b,i)=>{
  b.addEventListener('click',()=>setTab(i,true));
  b.addEventListener('keydown',e=>{
   const keys={ArrowLeft:(i+3)%4,ArrowRight:(i+1)%4,Home:0,End:3};
   if(Object.hasOwn(keys,e.key)){e.preventDefault();setTab(keys[e.key],true);}
  });
 });
 const choices=prepared.map(model=>{
  const b=el('button','court-choice',model.title);b.type='button';b.setAttribute('aria-controls','court-panel-0');
  b.addEventListener('click',()=>select(model,true));picker.append(b);return b;
 });
 function select(model,push){
  if(!model||shown===model)return;
  shown=model;cap.textContent=model.title;
  choices.forEach((b,i)=>{if(prepared[i]===model)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');});
  panels[0].replaceChildren(...model.overview);panels[1].replaceChildren(...model.docs);
  panels[2].replaceChildren();panels[2].dataset.timelineReady='0';
  if(model.original)panels[3].replaceChildren(model.original);
  else panels[3].replaceChildren(el('p','',label('Další archivní odkazy jsou v části Listiny.','Additional archive links are in Records.')));
  setTab(0);
  if(push){
   const u=new URL(location.href);u.searchParams.set('case',model.id);
   if(u.href!==location.href)history.pushState(null,'',u);
   cap.tabIndex=-1;cap.focus({preventScroll:true});if(matchMedia('(max-width:760px)').matches)cap.scrollIntoView({block:'nearest'});
  }
 }
 function filter(){
  const qs=normalizeSearch(search.value).split(/\s+/).filter(Boolean);
  let count=0;choices.forEach((b,i)=>{
   const m=prepared[i], ok=(type.value==='all'||(type.value==='nsz')===(m.id==='nsz'))&&qs.every(q=>m.hay.includes(q));
   b.hidden=!ok;if(ok)count++;
  });
  status.textContent=label('Zobrazené větve: ','Matching branches: ')+count;
 }
 search.addEventListener('input',filter);type.addEventListener('change',filter);
 function fillTimeline(){
  if(!shown||panels[2].dataset.timelineReady==='1')return;
  const note=el('p','court-timeline-note',label('Pořadí podle data v archivním soupisu; nejde o procesní vazby, datum doručení ani aktuální stav.','Ordered by the archive date, not procedural links, service dates or current status.'));
  const list=el('ol');
  for(const item of shown.timeline)list.append(item.cloneNode(true));
  panels[2].replaceChildren(note,list);panels[2].dataset.timelineReady='1';
 }
 buttons[2].addEventListener('focus',fillTimeline);buttons[2].addEventListener('click',fillTimeline);
 const requested=new URL(location.href).searchParams.get('case');
 // Replace only the article presentation, retaining archive verification/status and counts.
 archive.forEach(x=>x.remove());rows.append(wrap);
 select(prepared.find(m=>m.id===requested)||prepared[0],false);filter();
}
const explorerMotion=(()=>{
 const pref=window.matchMedia('(prefers-reduced-motion: reduce)'), key='ci-explorer-motion';
 let enabled=true;try{enabled=localStorage.getItem(key)!=='off'}catch{}
 const host=document.querySelector('.main .topline');
 if(!host)return;
 const button=document.createElement('button');button.type='button';button.className='btn explorer-motion';host.append(button);
 const apply=()=>{
  const active=enabled&&!pref.matches;document.body.classList.toggle('explorer-motion-on',active);
  button.setAttribute('aria-pressed',String(active));button.disabled=pref.matches;
  button.textContent=pref.matches?searchText('Pohyb: omezen nastavením zařízení','Motion: reduced by device setting'):active?searchText('Pohyb: zapnutý','Motion: on'):searchText('Pohyb: vypnutý','Motion: off');
 };
 button.addEventListener('click',()=>{enabled=!enabled;try{localStorage.setItem(key,enabled?'on':'off')}catch{}apply()});
 pref.addEventListener?.('change',apply);apply();
})();
let projectionTicket=0;
async function openProjection(p){const ticket=++projectionTicket,status=$(p+'Status'),rows=$(p+'Rows');rows.replaceChildren();status.textContent='Načítám a ověřuji živý zdroj…';try{const data=await acquireThematic(p,DOCS);if(ticket!==projectionTicket||page!==p)return;rows.innerHTML=renderThematic(p,data);if(p==='courts')courtWorkbench(rows);status.textContent=p==='slalom'?'Úplný zdrojový archiv a samostatný ověřený přehled adresátů. Evidence listiny není doklad doručení.':p==='courts'?'Ověřené archivní vydání načteno. Všechny identifikátory listin a evidované PDF cesty odpovídají načtenému živému registru; úplnost současných soudních spisů netvrdíme.':'Úplný zdrojový archiv a specializovaný přehled Godot jsou zobrazeny odděleně.';}catch(error){if(ticket!==projectionTicket||page!==p)return;if(DOCS.length&&(p==='godot'||p==='slalom')){rows.innerHTML=renderCanonicalArchive(p,DOCS);status.textContent='Úplný zdrojový archiv zobrazen; specializovaný přehled se nepodařilo ověřit.';return;}if(p==='courts'&&DOCS.length){rows.innerHTML=renderCanonicalCases(DOCS);status.textContent='Aktuální přiřazení jsou z registru; ověřené historické vydání nyní nelze zobrazit.';return;}rows.replaceChildren();status.textContent=error?.code==='PROJECTION_COMPLETENESS_UNVERIFIED'?'Archivní zdroj se neshoduje s nezávisle ověřeným vydáním nebo není dostupný. Neověřenou verzi nezobrazujeme. Otevři původní přehled výše.':'Zdroj se nepodařilo načíst nebo nesouhlasí s registrem. Úplný pohled tu nyní není dostupný. Otevři původní přehled výše.';}}

function openReview(key){
 if(!cards.some(x=>x.key===key))return;
 activeReview=key;nav('casefiles');$('caseReviewTitle')?.focus({preventScroll:true});
}

const headings={courts:['Soudní přehled','Soudní přehled – ověřený archiv','Dřívější doložený soupis soudních větví a listin NSZ. Nejde o přehled všech aktuálně aktivních řízení.'],godot:['Godot online','Godot online – co udělal stát','Doložené kroky státních a veřejných orgánů, reakce a opravné prostředky z původního přehledu.'],slalom:['Justiční slalom','Justiční slalom – co jsme podali my','Odchozí podání Dušana a organizací a role jednotlivých adresátů; evidence podání není dokladem doručení.'],casefiles:['Kauzy a přehledy','Začněte příběhem, ne seznamem.','Ověřovací přehledy ukazují, co se stalo a která veřejná listina to dokládá.'],articles:['Články a souvislosti','Články a souvislosti','Autorské texty pro orientaci. Nejsou to kroky řízení ani náhrada za zdrojové listiny.'],documents:['Listiny','Najděte správnou listinu.','Jedno místo pro dokumenty, jejich souvislosti a srozumitelné rozlišení toho, co je doloženo a co zatím nevíme.'],cases:['Témata','Najděte tematicky související podklady.','Skupiny pomáhají najít dokumenty; neprokazují procesní návaznost.'],graph:['Vazby','Jak spolu listiny souvisejí.','Vazby z veřejného registru a související značky, seřazené podle data.'],selected:['Výběr','Připravte podklady k revizi.','Uložte vybrané veřejné listiny lokálně v tomto prohlížeči. Export a hromadný tisk jsou vypnuté.'],guide:['Metodika','Rozlišujte zdroj a závěr.','Jak číst důkazní záznamy bez záměny tvrzení za ověřený fakt.']};
function nav(p,updateUrl=true){page=p;projectionTicket++;document.querySelectorAll('.page').forEach(x=>x.classList.toggle('hidden',x.id!==p));document.querySelectorAll('[data-page]').forEach(x=>{x.classList.toggle('active',x.dataset.page===p);x.setAttribute('aria-current',x.dataset.page===p?'page':'false')});const t=SEARCH_LANG==='en'&&p==='casefiles'&&!activeReview?['Search','Search cases, records and articles','Search the public register and the separate published article archives.']:headings[p];$('crumb').textContent=t[0];$('page-title').textContent=t[1];$('page-desc').textContent=t[2];if(p==='casefiles')renderCasefiles();if(p==='articles')renderArticles();if(p==='cases')renderCases();if(p==='graph')renderGraph();if(p==='selected'){renderSelected();renderSaved();}if(['courts','godot','slalom'].includes(p))openProjection(p);if(updateUrl&&!$('drawer').classList.contains('open'))putLocation(caseHash());window.scrollTo(0,0)}
function related(d){if(!d.group)return '';const items=DOCS.filter(x=>x.group===d.group&&x.id!==d.id);return '<div class="sourcebox"><strong>Další listiny se značkou '+esc(d.group)+'</strong><p>Společná značka podle registru, nikoli nové právní nebo procesní přiřazení.</p><ul>'+items.map(x=>'<li><button class="doc-title" data-doc="'+esc(x.id)+'">'+esc(x.title)+'</button></li>').join('')+'</ul></div>'}
function renderEvidence(doc){
 const check=publicationEvidence(doc);
 const rel=evidenceRelations(doc,DOCS);
 const caseTags=cards.filter(c=>c.exactCaseId&&doc.caseIds.includes(c.exactCaseId));
 const extraCaseCount=doc.caseIds.length-caseTags.length;
 const caseLine=caseTags.length?caseTags.map(c=>'<button type="button" class="btn" data-review="'+esc(c.key)+'">'+esc(c.reference)+'</button>').join(' ')+(extraCaseCount>0?' <span class="muted">Další přiřazení bez karty: '+extraCaseCount+'</span>':''):(doc.caseIds.length?'Přiřazení je v registru; ve Spisovně zatím nemá samostatnou kartu.':'Registr u listiny neuvádí přiřazenou kauzu.');
 const relative=doc.reference?esc(doc.reference):'Neuvedena';
 const timelineContext=doc.dateContext?'<dt>'+esc(doc.dateContext.label)+'</dt><dd>'+fmt(doc.dateContext.date)+'<br><small>'+esc(doc.dateContext.note)+'</small></dd>':doc.timelineDate?'<dt>Kontextové datum v registru</dt><dd>'+fmt(doc.timelineDate)+'<br><small>'+esc(doc.timelineDateBasis||'Důvod kontextového data v registru není uveden.')+'</small></dd>':'';
 const outgoingDateNote=doc.submissionSide==='outgoing_from_user_or_alliance'?'<br><small>Údaj o doručení není datum odeslání.</small>':'';
 const verifiedPublication=doc.publicationVerification?'<dt>Zveřejnění ověřeno</dt><dd><time datetime="'+esc(doc.publicationVerification.date)+'">'+fmt(doc.publicationVerification.date)+'</time> (Praha)<br><small>Ověření UTC: <time datetime="'+esc(doc.publicationVerification.at)+'">'+esc(doc.publicationVerification.at)+'</time>. Nejde o datum prvního zveřejnění.</small></dd>':'';
 const pub=check.proof?('<p><strong>Kontrola veřejné dostupnosti (nikoli datum zveřejnění):</strong> '+esc(new Intl.DateTimeFormat('cs-CZ',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Prague'}).format(new Date(check.proof.checkedAt)))+' (Praha). Obě adresy vrátily PDF se shodným otiskem z registru.</p><details><summary>Adresy a kontrolní součet</summary><ul>'+check.proof.hosts.map(h=>'<li><a href="'+esc('https://'+h+check.proof.pdf)+'" rel="noopener noreferrer" target="_blank">'+esc(h)+'</a></li>').join('')+'</ul><p>SHA‑256: <code>'+esc(check.proof.sha256)+'</code></p></details>'):'';
 const list=x=>x.length?'<ul>'+x.map(r=>'<li><span class="pill">'+esc(r.kind)+'</span> '+(r.target?cardLink(r.target.id,r.target.title,'doc-title case-source'):'Cílový záznam není v načteném veřejném registru.')+'</li>').join('')+'</ul>':'<p class="muted">V načteném registru nejsou uvedeny.</p>';
 return '<section class="sourcebox detail-evidence"><h3>Evidence listiny</h3><dl><dt>Druh</dt><dd>'+esc(evidenceType(doc,kinds[doc.kind]))+'</dd><dt>Směr</dt><dd>'+esc(evidenceDirection(doc))+'</dd><dt>Přiřazené kauzy podle registru</dt><dd>'+caseLine+(doc.caseIds.length?'<ul>'+doc.caseIds.map(id=>'<li>'+esc(id)+'</li>').join('')+'</ul>':'')+'</dd><dt>Značky a čísla jednací v registru</dt><dd>'+relative+'</dd><dt>'+(doc.verifiedIssueDate?'Datum předlohy rozkazu':'Datum listiny v registru')+'</dt><dd>'+fmt(doc.verifiedIssueDate||(doc.dateContext?null:doc.date))+'</dd><dt>'+(doc.verifiedIssueDate?'Datum evidence / doručení podle registru':'Datum doručení v registru')+'</dt><dd>'+fmt(doc.receivedDate)+outgoingDateNote+'</dd>'+timelineContext+'<dt>Datum zveřejnění</dt><dd>Ve veřejném registru není uvedeno</dd>'+verifiedPublication+'<dt>Stav na webu</dt><dd><strong>'+esc(check.label)+'</strong></dd></dl>'+(doc.differentFromSource?'<p>Jde o veřejnou kopii. Její kontrolní součet se liší od otisku originálu uvedeného v registru.</p>':'')+pub+'</section><section class="sourcebox detail-evidence"><h3>Doložené vazby v registru</h3><h4>Z této listiny</h4>'+list(rel.outgoing)+'<h4>Na tuto listinu z jiných záznamů</h4>'+list(rel.incoming)+'</section>';
}

function openDoc(id,updateUrl=true){const d=DOCS.find(x=>x.id===id);if(!d)return;if(!$('drawer').classList.contains('open'))lastFocus=document.activeElement;if(updateUrl)putLocation('#'+encodeURIComponent(d.id));$('drawer').dataset.doc=id;$('drawerContent').innerHTML=badge(d)+'<h2 id="detailTitle">'+esc(d.title)+'</h2><p class="muted">'+esc(d.id)+'</p><dl><dt>Téma</dt><dd>'+esc(CASES.find(c=>c.id===d.caseId)?.name||'Bez pracovní tematické skupiny')+'</dd><dt>Instituce</dt><dd>'+esc(d.agency)+'</dd><dt>Zdroj</dt><dd>'+esc(d.source)+'</dd></dl><div class="case-actions">'+documentLink(d)+'</div>'+renderEvidence(d)+'<div class="sourcebox"><strong>Rozsah ověření</strong><p>'+esc(d.summary)+'</p></div><p><b>Hranice důkazu:</b> '+(d.kind==='unknown'?'Chybějící podklad není důkazem neexistence.':'Existence záznamu nepotvrzuje všechna tvrzení ani právní účinky.')+'</p>'+related(d)+'<div class="detail-actions"><button type="button" id="detailSelect" class="btn primary">'+(sel.has(id)?'Odebrat z výběru':'Přidat do výběru')+'</button><button type="button" class="btn" data-open-graph="'+esc(d.id)+'">Zobrazit chronologický pavouk</button>'+(d.caseId?'<button type="button" class="btn" data-openrelated="'+esc(d.caseId)+'">Zobrazit tematickou skupinu</button>':'')+'<button type="button" class="btn" data-copyref="'+esc(d.id)+'">Kopírovat odkaz na listinu</button></div>';$('drawer').classList.add('open');$('overlay').classList.add('open');$('drawer').setAttribute('aria-hidden','false');document.body.style.overflow='hidden';$('closeDrawer').focus()}
function closeDoc(updateUrl=true){if(updateUrl&&location.hash)replaceHash(caseHash());$('drawer').classList.remove('open');$('overlay').classList.remove('open');$('drawer').setAttribute('aria-hidden','true');document.body.style.overflow='';if(lastFocus?.isConnected)lastFocus.focus()}
function toggle(id){sel.has(id)?sel.delete(id):sel.add(id);if(page==='selected')renderSelected();else updateSelection()}
function exportDocs(){if(!BATCH_OUTPUT_APPROVED||!sel.size)return;const data={prototype:true,dataset:'cannainsider-full-public-registry',snapshotAt:SNAPSHOT_AT,sourceIndex:'https://cannainsider.eu/api/registry',dateSource:'https://cannainsider.eu/data/documents-2026.json',notice:'Veřejná metadata a odkazy, nikoli kopie listin nebo ověření obsahu.',records:DOCS.filter(d=>sel.has(d.id)).map(d=>({...d,url:d.url?new URL(d.url,'https://cannainsider.eu').href:null}))};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='Evidence-Explorer-PILOT-vyber.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);toast('Připraven export '+sel.size+' listin.')}
function clearFilters(){['query','caseFilter','agencyFilter','typeFilter','dateFilter','pdfFilter'].forEach(id=>$(id).value='');$('sortFilter').value='desc';resetPage()}
$('query').addEventListener('input',resetPage);['caseFilter','agencyFilter','typeFilter','dateFilter','pdfFilter','sortFilter'].forEach(id=>$(id).addEventListener('change',resetPage));$('clear').addEventListener('click',clearFilters);$('selectAll').addEventListener('click',()=>{const docs=current(),all=docs.every(d=>sel.has(d.id));docs.forEach(d=>all?sel.delete(d.id):sel.add(d.id));updateSelection()});$('exportTop').addEventListener('click',exportDocs);$('exportSelected').addEventListener('click',exportDocs);$('clearSelected').addEventListener('click',()=>{sel.clear();renderSelected()});$('closeDrawer').addEventListener('click',()=>closeDoc());$('overlay').addEventListener('click',()=>closeDoc());
document.addEventListener('change',e=>{if(e.target.matches('input[data-select]'))toggle(e.target.dataset.select)});
document.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b)return; if(b.dataset.page){if(b.dataset.page==='cases')caseOpen=null;if(b.dataset.page==='casefiles')activeReview=null;nav(b.dataset.page)}else if(b.dataset.review){closeDoc();openReview(b.dataset.review)}else if(b.hasAttribute('data-review-back')){activeReview=null;nav('casefiles')}else if(b.hasAttribute('data-home-all')){const q=$('homeQuery').value;searchURL(q);clearFilters();$('query').value=q;nav('documents');resetPage();$('query').focus()}else if(b.dataset.doc)openDoc(b.dataset.doc);else if(b.dataset.case){caseOpen=b.dataset.case;renderCases()}else if(b.hasAttribute('data-backcases')){caseOpen=null;renderCases()}else if(b.dataset.filtercase){clearFilters();$('caseFilter').value=b.dataset.filtercase;nav('documents');render()}else if(b.hasAttribute('data-golist'))nav('documents');else if(b.dataset.openGraph){const id=b.dataset.openGraph;closeDoc();$('graphDoc').value=id;nav('graph');}else if(b.dataset.openrelated){closeDoc();caseOpen=b.dataset.openrelated;nav('cases')}else if(b.id==='detailSelect')toggle($('drawer').dataset.doc);else if(b.dataset.copyref){try{await navigator.clipboard.writeText(new URL('#'+encodeURIComponent(b.dataset.copyref),location.href).href);toast('Odkaz zkopírován')}catch{toast('Reference: '+b.dataset.copyref)}}});
document.addEventListener('keydown',e=>{if(e.key==='Escape'&&$('drawer').classList.contains('open'))closeDoc();if(e.key==='Tab'&&$('drawer').classList.contains('open')){const b=[...$('drawer').querySelectorAll('a[href],button:not(:disabled)')];if(e.shiftKey&&document.activeElement===b[0]){e.preventDefault();b.at(-1).focus()}else if(!e.shiftKey&&document.activeElement===b.at(-1)){e.preventDefault();b[0].focus()}}});
function applyLocation(){
 const f=location.hash.slice(1),params=new URL(location.href).searchParams,v=params.get('view');
 $('homeQuery').value=(params.get('q')??'').slice(0,200);if(v==='all')restoreDocumentFilters(params);
 closeDoc(false);activeReview=null;
 if(f.startsWith('kauza-')&&cards.some(x=>x.key===f.slice(6))){activeReview=f.slice(6);nav('casefiles',false);return;}
 if(f==='souvislosti'){nav('articles',false);return;}
 const target=pageByView[v]??(f&&f!=='kauzy'?'documents':'casefiles');nav(target,false);
 if(f&&f!=='kauzy'){try{openDoc(decodeURIComponent(f),false);}catch{}}
}
render();renderCases();renderSelected();applyLocation();window.addEventListener('popstate',applyLocation);
