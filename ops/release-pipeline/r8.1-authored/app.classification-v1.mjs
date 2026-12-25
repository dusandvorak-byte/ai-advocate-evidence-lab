import {acquire,institutionDisplay,classificationSummary,purposeSummary} from './registry.mjs';
import {acquireThematic,renderThematic,mountThematicFilters,renderCanonicalArchive,renderCanonicalCases,renderCaseChronology,projectCaseChronology,renderV5Story,storyProjection,canonicalCaseCatalog,searchOverview,normalizeSearch,acquireArticleIndex,searchArticles,reviewedPartyContext} from './thematic.mjs';
import {cards, articles, projectCard} from './case-cards.mjs';
import {evidenceType, evidenceDirection, evidenceRelations, publicationEvidence, graphProjection, renderGraphEdge, attachmentContext} from './document-evidence.mjs';
const SEARCH_LANG=new URL(location.href).searchParams.get('lang')==='en'?'en':'cs';
const searchText=(cs,en)=>SEARCH_LANG==='en'?en:cs;
const namedInstitution=d=>institutionDisplay(d,SEARCH_LANG);
const institutionKey=d=>d.institutionId||':unrecorded';
const authorLetter=d=>d.classification?.typingBasis==='explicit_authorship_basis'&&d.classification?.subtype==='author_letter';
if(SEARCH_LANG==='en')document.documentElement.lang='en';
const navEnglish={casefiles:'Cases and verified stories',documents:'Records',courts:'Courts · verified archive',godot:'Godot online',slalom:'Justice Slalom',cases:'Topics',graph:'Recorded links',selected:'Selection',articles:'Articles and context',guide:'Reading guide'};
if(SEARCH_LANG==='en')for(const el of document.querySelectorAll('.side nav [data-page]')){
 const english=navEnglish[el.dataset.page];if(!english)continue;
 const chunks=[...el.childNodes].filter(n=>n.nodeType===3&&n.textContent.trim());
 if(chunks.length===1)chunks[0].textContent=english;
 else if(!chunks.length){const named=el.querySelector('span:not([aria-hidden])');if(named)named.textContent=english;else el.append(english);}
}
const archivePilot=document.getElementById('r8-court-pilot');
if(archivePilot){
 archivePilot.href='/explorer/?view=casefiles&lang='+SEARCH_LANG+'#kauza-18-a-23-2026';
 archivePilot.textContent=searchText('18 A 23/2026: otevřít zdrojově ověřený procesní výřez','18 A 23/2026: open the source-reviewed procedural excerpt');
}
const articleArchive=document.getElementById('r8-article-archive');
if(articleArchive){articleArchive.href='https://cannainsider.eu'+searchText('/zpravy/','/news/');articleArchive.textContent=searchText('Celý archiv článků','Full news archive');}
function syncLanguageLinks(){
 for(const link of document.querySelectorAll('[data-r8-language]')){
  const url=new URL(location.href);url.searchParams.set('lang',link.dataset.r8Language);link.href=url.pathname+url.search+url.hash;
 }
 for(const link of document.querySelectorAll('[data-machine-language-menu] a[href]')){
  const url=new URL(link.href,location.href);if(url.protocol==='https:'&&url.hostname==='translate.google.com'&&url.searchParams.has('u')){url.searchParams.set('u',location.href);link.href=url.href;}
 }
}
function writeRouteHistory(method,state,url){history[method](state,'',url);syncLanguageLinks();}
syncLanguageLinks();
for(const link of document.querySelectorAll('[data-r8-language]')){
 link.addEventListener('focus',syncLanguageLinks);link.addEventListener('pointerenter',syncLanguageLinks);link.addEventListener('click',syncLanguageLinks);
}

// Localize the two existing header routes and the guide source before any
// network read. Their literal Czech HTML hrefs remain the no-JS fallback.
const backLink=document.querySelector('a[href="/"][aria-label="Zpět na hlavní stránku CannaInsider.eu"]');
if(backLink&&SEARCH_LANG==='en'){backLink.href='/en.html';backLink.textContent='← Back to CannaInsider.eu';backLink.setAttribute('aria-label','Back to the CannaInsider.eu homepage');}
for(const link of document.querySelectorAll('a[href="https://cannainsider.eu/chronology/?lang=cs"]')){
 link.href='/chronology/?lang='+SEARCH_LANG;
 if(SEARCH_LANG==='en')link.textContent=link.closest('#guide')?'CannaInsider public chronology':'Public chronology';
}
// Private preview serves only the Explorer; public navigation must reach live pages.
if(!['cannainsider.eu','www.cannainsider.eu'].includes(location.hostname)){
 if(backLink)backLink.href=new URL(backLink.getAttribute('href'),'https://cannainsider.eu').href;
 for(const a of document.querySelectorAll('a[href^="/chronology/"],a[href="/#podpora"]'))a.href=new URL(a.getAttribute('href'),'https://cannainsider.eu').href;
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
const typeNamesEnglish={state_record:'Institution record',user_submission:'Submission',state_record_attachment:'Institution attachment',appeal:'Remedy',official_response:'Official response',user_submission_attachment:'Submission attachment',court_order:'Court record',alliance_submission:'Organisation submission',private_institution_reply:'Private institution reply',author_analysis:'Author analysis',other:'Other record'};
const kinds={state_record:"Záznam instituce",user_submission:"Podání",state_record_attachment:"Příloha instituce",appeal:"Opravný prostředek",official_response:"Úřední odpověď",user_submission_attachment:"Příloha k podání",court_order:"Soudní rozhodnutí",alliance_submission:"Podání organizace",private_institution_reply:"Odpověď soukromé instituce",author_analysis:SEARCH_LANG==='en'?'Author analysis':'Autorská analýza',other:"Další typ"};
function normalize(s){return normalizeSearch(s)}
function filterDocs({query='',caseId='',agency='',kind='',delivery='',availability='',sort='desc'}={}){const tokens=normalize(query).split(/\s+/).filter(Boolean);return DOCS.filter(d=>(!caseId||(caseId.startsWith('canonical:')?d.caseIds.includes(caseId.slice(10)):d.caseId===caseId))&&(!agency||institutionKey(d)===agency)&&(!kind||d.kind===kind)&&(!delivery||Boolean(d.receivedDate)===(delivery==='present'))&&(!availability||Boolean(d.url)===(availability==='pdf'))&&tokens.every(t=>normalize([d.id,d.pilotId,d.reference,d.searchAlias,d.title,d.titleCs,d.titleEn,d.agency,d.institutionId,...(d.institutionNames??[]),...(d.topics??[]),d.summary,d.caseId,...d.caseIds,kinds[d.kind],purposeSummary(d.classification?.purpose,'cs').broad,purposeSummary(d.classification?.purpose,'en').broad,...purposeSummary(d.classification?.purpose,'cs').verified.flatMap(v=>[v.label,v.sourceLabel]),...purposeSummary(d.classification?.purpose,'en').verified.map(v=>v.label),CASES.find(c=>c.id===d.caseId)?.name].join(' ')).includes(t))).sort((a,b)=>sort==='asc'?(a.date??'9999').localeCompare(b.date??'9999')||a.id.localeCompare(b.id):(b.date??'0000').localeCompare(a.date??'0000')||b.id.localeCompare(a.id))}

const $=id=>document.getElementById(id); $('refreshView').addEventListener('click',()=>location.reload()); const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));const sel=new Set();let page='casefiles',lastFocus=null,toastTimer,caseOpen=null;
const fmt=d=>!d?searchText('Neuvedeno','Not recorded'):new Intl.DateTimeFormat(searchText('cs-CZ','en-GB'),{dateStyle:'medium',timeZone:'UTC'}).format(new Date(d+'T00:00:00Z'));const displayDate=d=>d.dateContext?(d.verifiedIssueDate?fmt(d.verifiedIssueDate):'Neuvedeno')+' · '+d.dateContext.label+': '+fmt(d.dateContext.date):fmt(d.date);const badge=d=>'<span class="badge '+esc(d.kind)+'">'+esc(evidenceType(d,SEARCH_LANG==='en'?(typeNamesEnglish[d.kind]||typeNamesEnglish.other):(kinds[d.kind]||kinds.other),SEARCH_LANG))+'</span>';
function toast(t){$('toast').textContent=t;$('toast').classList.remove('hidden');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.add('hidden'),2500)}
// Translate our UI nodes only. Never rewrite a source title, quotation, URL or datum.
if(SEARCH_LANG==='en')for(const el of document.querySelectorAll('[data-ui-en]')){
 if(el.hasAttribute('data-ui-en-attr'))el.setAttribute(el.dataset.uiEnAttr,el.dataset.uiEn);
 else el.textContent=el.dataset.uiEn;
}
function fillOptions(id,items){for(const [v,t] of items){const o=document.createElement('option');o.value=v;o.textContent=t;$(id).append(o);}}
if(SNAPSHOT_AT){$('snapshot').dateTime=SNAPSHOT_AT;$('snapshot').textContent=new Intl.DateTimeFormat(searchText('cs-CZ','en-GB'),{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Prague'}).format(new Date(SNAPSHOT_AT));$('liveStatusTime').hidden=false;}
function optionGroup(container,label,rows){
 const group=document.createElement('optgroup');group.label=label;
 for(const [id,title] of rows){const o=document.createElement('option');o.value=id;o.textContent=title;group.append(o);}
 container.append(group);
}
optionGroup($('caseFilter'),searchText('Pracovní témata (nejsou spisy)','Topics (not case files)'),CASES.map(c=>[c.id,c.name]));
optionGroup($('caseFilter'),searchText('Identifikátory kauz z registru','Case identifiers from the registry'),[...new Set(DOCS.flatMap(d=>d.caseIds))].sort((a,b)=>a.localeCompare(b,SEARCH_LANG)).map(id=>['canonical:'+id,id]));
const institutions=new Map(DOCS.map(d=>[institutionKey(d),namedInstitution(d)]));
fillOptions('agencyFilter',[...institutions].sort((a,b)=>a[1].localeCompare(b[1],SEARCH_LANG)||a[0].localeCompare(b[0])));
fillOptions('typeFilter',Object.entries(kinds).map(([id,label])=>[id,SEARCH_LANG==='en'?(typeNamesEnglish[id]||'Other record'):label]));
// These controls require a separate product/privacy decision before release.
const BATCH_OUTPUT_APPROVED = false;
if(!BATCH_OUTPUT_APPROVED){
 for(const id of ['exportTop','exportSelected','printSelected']) $(id).hidden=true;
}

function graphNode(doc){return '<button type="button" class="graph-node" data-doc="'+esc(doc.id)+'"><small>'+esc(doc.pilotId)+' · '+esc(namedInstitution(doc))+'</small><strong>'+esc(doc.title)+'</strong></button>';}
function renderGraph(){
 const graphBack=$('graphReviewReturn');
 const card=cards.find(x=>x.key===activeReview),back=graphOrigin?.case&&storyAllowed(graphOrigin.case);
 graphBack.hidden=!card&&!back;
 graphBack.innerHTML=back?'<button type="button" class="btn" data-graph-story-back>'+searchText('Zpět na příběh','Back to story')+'</button>':card?'<button type="button" class="btn" data-review="'+esc(card.key)+'">Zpět na přehled '+esc(card.reference)+'</button>':'';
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
let graphOrigin=null;
function graphURL(url){
 const doc=$('graphDoc').value;if(DOCS.some(d=>d.id===doc))url.searchParams.set('doc',doc);else url.searchParams.delete('doc');
 url.searchParams.set('graphDate',$('graphDate').value==='receivedDate'?'receivedDate':'date');
 url.searchParams.set('context',$('graphContext').checked?'1':'0');
}
function restoreGraph(params){
 const id=params.get('doc'),date=params.get('graphDate');
 $('graphDoc').value=DOCS.some(d=>d.id===id)?id:(defaultGraph?.id??DOCS[0]?.id??'');
 $('graphDate').value=date==='receivedDate'?'receivedDate':'date';
 $('graphContext').checked=params.get('context')!=='0';
 const origin=history.state?.ciGraphOrigin;graphOrigin=origin?.case&&storyAllowed(origin.case)?origin:null;
 const prior=history.state?.ciGraphReview;activeReview=cards.some(c=>c.key===prior)?prior:null;
}
for(const id of ['graphDoc','graphDate','graphContext'])$(id).addEventListener('change',()=>{renderGraph();if(page==='graph')putLocation(location.hash,true);});
$('printSelected').addEventListener('click',()=>{
 if(!BATCH_OUTPUT_APPROVED)return;
 const docs=DOCS.filter(d=>sel.has(d.id));
 if(!docs.length)return;
 $('printSheet').innerHTML='<h1>Podklady k revizi</h1><p>Evidence Explorer · '+docs.length+' listin · výřez '+esc($('snapshot').textContent)+'</p><ol>'+docs.map(d=>'<li><strong>'+esc(d.title)+'</strong><br>'+esc(namedInstitution(d))+' · '+esc(d.reference||d.id)+'<br>Vydání: '+fmt(d.date)+' · Doručení: '+fmt(d.receivedDate)+'<br><a href="'+esc(d.url?new URL(d.url,'https://cannainsider.eu').href:'')+'">'+esc(d.url?new URL(d.url,'https://cannainsider.eu').href:'')+'</a></li>').join('')+'</ol>';
 document.body.classList.add('printing');window.print();
});
window.addEventListener('afterprint',()=>document.body.classList.remove('printing'));

const savedKey='evidence-explorer.saved-sets.v1';
const maxSaved=50,maxName=80,maxIds=1000;
const canonicalId=/^[A-Za-z0-9_-]{1,200}$/;
const workingKey='evidence-explorer.working-set.v1';
let workingStatus='available';
function restoreWorking(){
 if(!DOCS.length){workingStatus='registry-unavailable';return;}
 try{const raw=localStorage.getItem(workingKey);if(raw===null)return;
  const data=JSON.parse(raw);if(data?.version!==1||!Array.isArray(data.ids)||data.ids.length>maxIds||data.ids.some(id=>typeof id!=='string'||!canonicalId.test(id)))throw Error('invalid working set');
  const current=new Set(DOCS.map(d=>d.id));new Set(data.ids).forEach(id=>{if(current.has(id))sel.add(id)});
 }catch{workingStatus='unavailable';}
}
function persistWorking(){
 if(!DOCS.length||workingStatus==='unavailable')return;
 try{const data=JSON.stringify({version:1,ids:[...sel]});localStorage.setItem(workingKey,data);if(localStorage.getItem(workingKey)!==data)throw Error('not verified');}
 catch{workingStatus='unavailable';}
}
restoreWorking();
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
  available.forEach(id=>sel.add(id));persistWorking();renderSelected();render();
  notifySaved((savedAdd?'Přidáno k výběru: ':'Načten výběr: ')+item.name+'. '+available.length+' dostupných'+(unavailable?', chybí '+unavailable+' ve stávajícím výřezu.':' listin.'),unavailable>0);
 }catch{notifySaved('Změnu uložených výběrů se nepodařilo ověřit.',true)}
});
window.addEventListener('storage',e=>{if(e.key===savedKey||e.key===null){deleteId=null;if(page==='selected')renderSaved()}});

function current(){return filterDocs({query:$('query').value,caseId:$('caseFilter').value,agency:$('agencyFilter').value,kind:$('typeFilter').value,delivery:$('dateFilter').value,availability:$('pdfFilter').value,sort:$('sortFilter').value})}
function row(d){return '<tr><td><input type="checkbox" data-select="'+esc(d.id)+'" aria-label="Vybrat '+esc(d.id)+'" '+(sel.has(d.id)?'checked':'')+'></td><td class="mono">'+esc(displayDate(d))+'</td><td><button class="doc-title" data-doc="'+esc(d.id)+'">'+esc(SEARCH_LANG==='en'?(d.titleEn||d.title):d.title)+'</button><span class="meta">'+esc(d.pilotId)+' · '+esc(d.reference||d.caseId)+'</span></td><td>'+esc(namedInstitution(d))+'</td><td>'+badge(d)+'</td></tr>'}
function updateSelection(){const n=sel.size;$('side-count').textContent=n;$('exportTop').textContent='Export výběru ('+n+')';$('exportTop').disabled=!BATCH_OUTPUT_APPROVED||!n;$('exportSelected').disabled=!BATCH_OUTPUT_APPROVED||!n;$('printSelected').disabled=!BATCH_OUTPUT_APPROVED||!n;$('saveSelection').disabled=!n;$('clearSelected').disabled=!n;document.querySelectorAll('input[data-select]').forEach(x=>x.checked=sel.has(x.dataset.select));const docs=current();$('selectAll').textContent=docs.length&&docs.every(d=>sel.has(d.id))?searchText("Zrušit výběr výsledků","Clear result selection"):searchText("Vybrat všechny výsledky","Select all results");$('selectAll').disabled=!docs.length;const d=DOCS.find(x=>x.id===$('drawer').dataset.doc);if(d&&$('detailSelect'))$('detailSelect').textContent=sel.has(d.id)?searchText("Odebrat z výběru","Remove from selection"):searchText("Přidat do výběru","Add to selection")}
const PAGE_SIZE=30;let resultPage=0;
function render(){const docs=current(), pages=Math.max(1,Math.ceil(docs.length/PAGE_SIZE));
 resultPage=Math.max(0,Math.min(resultPage,pages-1));
 $('count').textContent=docs.length+' z '+DOCS.length+' listin';
 $('results').innerHTML=docs.slice(resultPage*PAGE_SIZE,(resultPage+1)*PAGE_SIZE).map(row).join('');
 $('empty').hidden=docs.length!==0;$('pager').hidden=pages===1;
 $('pageLabel').textContent='Strana '+(resultPage+1)+' z '+pages;
 $('previousPage').disabled=resultPage===0;$('nextPage').disabled=resultPage>=pages-1;updateSelection();
}
$('previousPage').addEventListener('click',()=>{resultPage--;render();persistDocumentFilters()});
$('nextPage').addEventListener('click',()=>{resultPage++;render();persistDocumentFilters()});
const documentFilterIds=['query','caseFilter','agencyFilter','typeFilter','dateFilter','pdfFilter','sortFilter'];
const filterParams={caseFilter:'caseFilter',agencyFilter:'agency',typeFilter:'kind',dateFilter:'delivery',pdfFilter:'availability',sortFilter:'sort'};
function documentFilterState(){return Object.fromEntries(documentFilterIds.map(id=>[id,$(id).value]));}
function documentHistoryState(){return {ciExplorerDocumentFilters:documentFilterState()};}
function documentURL(url){
 const query=$('query').value.trim().slice(0,200);if(query)url.searchParams.set('q',query);else url.searchParams.delete('q');
 for(const [id,key] of Object.entries(filterParams)){const v=$(id).value;if(v&&(id!=='sortFilter'||v!=='desc'))url.searchParams.set(key,v);else url.searchParams.delete(key);}
 if(resultPage>0)url.searchParams.set('p',String(resultPage+1));else url.searchParams.delete('p');
}
function persistDocumentFilters(){
 if(page!=='documents')return;const url=new URL(location.href);documentURL(url);writeRouteHistory('replaceState',documentHistoryState(),url);
}
function restoreDocumentFilters(params){
 const state=history.state?.ciExplorerDocumentFilters,hasUrlFilters=Object.values(filterParams).some(k=>params.has(k));
 // Shared links use allow-listed option IDs; legacy history-state only for old entries.
 $('query').value=(params.get('q')??'').slice(0,200);
 for(const id of documentFilterIds.slice(1)){
  const input=$(id),value=params.get(filterParams[id])??(!hasUrlFilters?state?.[id]:null);
  input.value=typeof value==='string'&&[...input.options].some(o=>o.value===value)?value:id==='sortFilter'?'desc':'';
 }
 const requested=Number(params.get('p')??1);resultPage=Number.isSafeInteger(requested)&&requested>0?requested-1:0;render();
}
function resetPage(){resultPage=0;render();persistDocumentFilters()}
function documentLink(d){const links=[d.url&&[searchText("Otevřít veřejné PDF u zdroje","Open the public PDF at source"),d.url],d.html&&[searchText("Otevřít veřejnou HTML listinu","Open the public HTML record"),d.html]].filter(Boolean);return links.length?links.map(([label,href])=>'<a class="btn" href="'+esc(new URL(href,'https://cannainsider.eu').href)+'" target="_blank" rel="noopener noreferrer">'+label+'</a>').join(' '):'<p class="muted" role="note">'+searchText("Veřejný registr u tohoto záznamu neuvádí PDF ani HTML.","The public register lists neither a PDF nor an HTML version for this record.")+'</p>'}

function renderCases(){if(caseOpen){const c=CASES.find(c=>c.id===caseOpen),d=filterDocs({caseId:c.id,sort:'asc'});$('caseList').hidden=true;$('caseDetail').hidden=false;$('caseDetail').innerHTML='<div class="read-card"><button class="btn" data-backcases>'+searchText("Všechna témata","All topics")+'</button><h2>'+esc(c.name)+'</h2><p>'+esc(c.desc)+'</p><p><strong>Otevřená otázka:</strong> '+esc(c.question)+'</p><button class="btn" data-filtercase="'+esc(c.id)+'">Zobrazit všech '+d.length+' souvisejících listin</button></div><div class="read-card"><h3>Přehled podle data — '+d.length+' událostí</h3><div class="timeline">'+d.map(x=>'<div class="event"><time>'+esc(displayDate(x))+'</time><button class="doc-title" data-doc="'+esc(x.id)+'">'+esc(x.title)+'</button> '+badge(x)+'<p>'+esc(x.summary)+'</p></div>').join('')+'</div></div>';}else{$('caseList').hidden=false;$('caseDetail').hidden=true;$('caseList').innerHTML=CASES.map(c=>'<div class="case-card"><span class="pill">'+esc(c.id)+' · Model</span><h3>'+esc(c.name)+'</h3><p>'+esc(c.desc)+'</p><p><b>'+filterDocs({caseId:c.id}).length+' listin</b> v časové ose.</p><button class="btn primary" data-case="'+esc(c.id)+'">'+searchText('Otevřít téma','Open topic')+'</button></div>').join('')}}
function renderSelected(){const docs=DOCS.filter(d=>sel.has(d.id)),note='<p role="status">'+esc(workingStatus==='available'?searchText('Pracovní výběr se obnovuje v tomto prohlížeči. Uložené pojmenované výběry jsou oddělené.','Working selection is restored in this browser. Named saved sets are separate.'):searchText('Pracovní výběr se nemusí po obnovení zachovat; úložiště nebo registr nejsou dostupné.','Working selection may be lost on reload; storage or registry is unavailable.'))+'</p>';$('selectedList').innerHTML=note+(docs.length?'<div class="table-scroll"><table class="table"><thead><tr><th>Výběr</th><th>Datum vydání</th><th>Listina</th><th>'+searchText("Instituce","Institution")+'</th><th>Stav</th></tr></thead><tbody>'+docs.map(row).join('')+'</tbody></table></div>':'<div class="empty"><strong>Zatím žádné listiny</strong><p>Zaškrtněte záznamy v registru a vraťte se sem.</p><button class="btn" data-golist>'+searchText("Otevřít registr","Open register")+'</button></div>');updateSelection()}
let activeReview=null;
const cardLink=(id,label,style='btn')=>'<button type="button" class="'+style+'" data-doc="'+esc(id)+'">'+esc(label)+'</button>';
const caseDate=doc=>doc.dateContext?'<span>'+esc(displayDate(doc))+'</span>':doc.date?'<time datetime="'+esc(doc.date)+'">'+fmt(doc.date)+'</time>':'<span>Datum v registru chybí</span>';
const searchKindsEn={state_record:'Institution record',user_submission:'Submission',state_record_attachment:'Institution attachment',appeal:'Appeal',official_response:'Official response',user_submission_attachment:'Submission attachment',court_order:'Court record',alliance_submission:'Organisation submission',private_institution_reply:'Private institution reply',author_analysis:'Author analysis',other:'Other record'};
const searchDocTitle=d=>SEARCH_LANG==='en'?(d.titleEn||d.title):d.title;
const searchDocKind=d=>SEARCH_LANG==='en'?(searchKindsEn[d.kind]||searchKindsEn.other):kinds[d.kind];
let articleIndexPromise=null,articleSearchTicket=0;
function searchURL(query){const url=new URL(location.href);if(query)url.searchParams.set('q',query);else url.searchParams.delete('q');url.searchParams.set('lang',SEARCH_LANG);url.searchParams.set('view','casefiles');if(url.href!==location.href)writeRouteHistory('replaceState',null,url);}
if(SEARCH_LANG==='en'){
 $('homeSearchPanel').lang='en';$('homeSearchLabel').textContent='Search cases, records and articles';$('homeSearchForm').setAttribute('aria-label','Search cases, records and articles');$('homeQuery').placeholder='Case number, topic, institution or title';$('homeSearchSubmit').textContent='Search';$('clearHomeQuery').textContent='Clear';$('refreshView').querySelector('small').textContent='Reload';$('liveStatusTime').firstChild.textContent=' · loaded ';const back=document.querySelector('.topline a[href="/"]');if(back){back.textContent='← Back to CannaInsider.eu';back.setAttribute('aria-label','Back to CannaInsider.eu homepage');}
}
async function renderArticleMatches(query){
 const ticket=++articleSearchTicket,status=$('homeArticleStatus'),results=$('homeArticleResults');status.hidden=!query;results.hidden=!query;results.replaceChildren();if(!query)return;
 status.textContent=searchText('Načítám titulky a anotace článků…','Loading article titles and summaries…');
 try{
  if(!articleIndexPromise)articleIndexPromise=acquireArticleIndex().catch(error=>{articleIndexPromise=null;throw error});
  const data=await articleIndexPromise;if(ticket!==articleSearchTicket||page!=='casefiles'||activeReview)return;
  const hits=searchArticles(query,data.cs,data.en,SEARCH_LANG);
  status.textContent=searchText(hits.length+' článků v publikovaných archivech; hledáme v titulcích a anotacích, nikoli v plném textu.',hits.length+' articles in the published archives; title and summary search, not full text.');
  const articleRows=hits.map(g=>{const a=g.selected;const fallback=a.lang!==SEARCH_LANG?searchText(' · odkaz v jiném jazyce',' · other-language archive link'):'';return '<li><span class="meta">'+esc(searchText('Článek','Article')+' · '+a.date+fallback)+'</span><a class="doc-title" lang="'+esc(a.lang)+'" href="'+esc(new URL(a.path,'https://cannainsider.eu').href)+'">'+esc(a.title)+'</a></li>'});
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
 const docHits=found.documents.slice(0,8).map(d=>'<li><span class="meta">'+esc(searchDocKind(d))+' · '+esc(d.reference||d.id)+' · '+esc(namedInstitution(d))+(SEARCH_LANG==='en'&&!d.titleEn?' · Czech title':'')+'</span><button type="button" class="doc-title" data-doc="'+esc(d.id)+'" lang="'+(SEARCH_LANG==='en'&&d.titleEn?'en':'cs')+'">'+esc(searchDocTitle(d))+'</button></li>');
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
let storyCase=null,storyState={};
const storyAllowed=id=>DOCS.some(d=>d.caseIds?.includes(id));
function storyHeading(){ $('crumb').textContent=searchText('Příběh kauzy','Case story');$('page-title').textContent=searchText('Příběh a důkazy','Story and evidence');$('page-desc').hidden=true;}
function updateStory(focus=null){
 const detail=$('casefileDetail');detail.innerHTML=renderV5Story(storyCase,DOCS,storyState,SEARCH_LANG);
 const url=new URL(location.href);url.searchParams.set('view','story');url.searchParams.set('case',storyCase);
 for(const [k,v] of Object.entries(storyState))if(v!==null&&v!==undefined)url.searchParams.set('story-'+k,String(v));else url.searchParams.delete('story-'+k);
 writeRouteHistory('replaceState',history.state,url);
 if(focus){const node=[...detail.querySelectorAll('button[data-story-select]')].find(x=>x.dataset.storySelect===focus);node?.focus();node?.scrollIntoView({block:'nearest',behavior:'auto'});}
}
function openStory(id,mode='story'){
 if(!storyAllowed(id))return;storyCase=id;storyState={mode,all:false,chapter:-1,type:'*',strength:'all',selected:null};activeReview=null;
 nav('casefiles');updateStory();$('caseReviewTitle')?.focus({preventScroll:true});
}
function renderCasefiles(){
 const list=$('casefilesList'), detail=$('casefileDetail');
 if(storyCase&&storyAllowed(storyCase)){storyHeading();list.hidden=true;detail.hidden=false;$('homeSearchPanel').hidden=true;detail.innerHTML=renderV5Story(storyCase,DOCS,storyState,SEARCH_LANG);return;}
 const card=cards.find(x=>x.key===activeReview);
 list.hidden=Boolean(card);detail.hidden=!card;$('homeSearchPanel').hidden=Boolean(card);
 if(!card){
  renderHomeSearch();
  list.innerHTML=cards.map(x=>'<article class="read-card overview-card"><span class="pill">'+esc(x.type+' · '+x.reference)+'</span><h2>'+esc(x.title)+'</h2><p>'+esc(x.about)+'</p><button class="btn primary" type="button" data-review="'+esc(x.key)+'">Otevřít '+esc(x.reference)+'</button></article>').join('')+'<details><summary>'+searchText('Všechny identifikátory kauz','All case identifiers')+'</summary><div class="story-neighbors">'+canonicalCaseCatalog(DOCS).map(g=>'<button type="button" class="btn" data-story-case="'+esc(g.id)+'">'+esc(g.id)+' ('+g.docs.length+')</button>').join('')+'</div></details>';
  return;
 }
 const cv=projectCard(card,DOCS);
 if(['case-cz-ms-praha-18a17-2026','case-cz-ms-praha-18a23-2026'].includes(card.exactCaseId)){
  storyCase=card.exactCaseId;storyState={mode:'story',all:false,chapter:-1,type:'*',strength:'all',selected:null};storyHeading();detail.innerHTML=renderV5Story(storyCase,DOCS,storyState,SEARCH_LANG);return;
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
function caseHash(){return page==='casefiles'&&storyCase?'':page==='casefiles'&&activeReview?'#kauza-'+activeReview:page==='articles'?'#souvislosti':page==='casefiles'?'#kauzy':'';}
const viewByPage={documents:'all',casefiles:'casefiles',cases:'cases',articles:'articles',graph:'graph',selected:'selected',guide:'guide',courts:'courts',godot:'godot',slalom:'slalom'};
const pageByView=Object.fromEntries(Object.entries(viewByPage).map(([k,v])=>[v,k]));
function putLocation(hash,replace=false){
 const url=new URL(location.href),before=url.searchParams.get('view'),view=page==='casefiles'&&storyCase?'story':viewByPage[page];url.searchParams.set('view',view);url.hash=hash;
 let state=null;
 if(view==='story'){url.searchParams.set('case',storyCase);for(const [k,v] of Object.entries(storyState))if(v!==null&&v!==undefined)url.searchParams.set('story-'+k,String(v));else url.searchParams.delete('story-'+k);}
 else{if(view!=='courts'||before!=='courts')url.searchParams.delete('case');for(const k of [...url.searchParams.keys()])if(k.startsWith('story-'))url.searchParams.delete(k);}
 if(view==='graph'){graphURL(url);state={ciGraphOrigin:graphOrigin,ciGraphReview:activeReview};}
 else for(const k of ['doc','graphDate','context'])url.searchParams.delete(k);
 if(view==='all'){documentURL(url);state=documentHistoryState();}
 else for(const k of [...Object.values(filterParams),'p'])url.searchParams.delete(k);
 if(!['all','casefiles','story'].includes(view))url.searchParams.delete('q');
 if(!['godot','slalom'].includes(view)||before!==view)for(const k of [...url.searchParams.keys()])if(k.startsWith('theme-')||k==='record')url.searchParams.delete(k);
 if(view!=='courts')for(const k of ['courtQ','courtType','courtTab'])url.searchParams.delete(k);
 if(view==='cases'&&caseOpen)url.searchParams.set('topic',caseOpen);else url.searchParams.delete('topic');
 if(url.href!==location.href)writeRouteHistory(replace?'replaceState':'pushState',state,url);
 else if(state)writeRouteHistory('replaceState',state,url);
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
 const requestedParams=new URL(location.href).searchParams;
 search.value=(requestedParams.get('courtQ')??'').slice(0,200);
 if(['all','courts','nsz'].includes(requestedParams.get('courtType')))type.value=requestedParams.get('courtType');
 let shown=null, tab=0;
 function writeCourt(push=false){
  if(page!=='courts'||!shown)return;
  const u=new URL(location.href);u.searchParams.set('case',shown.id);
  if(search.value.trim())u.searchParams.set('courtQ',search.value.trim().slice(0,200));else u.searchParams.delete('courtQ');
  if(type.value!=='all')u.searchParams.set('courtType',type.value);else u.searchParams.delete('courtType');
  if(tab)u.searchParams.set('courtTab',String(tab));else u.searchParams.delete('courtTab');
  if(u.href!==location.href)writeRouteHistory(push?'pushState':'replaceState',null,u);
 }
 function setTab(i,focus=false){
  tab=i;buttons.forEach((b,j)=>{b.setAttribute('aria-selected',String(j===i));b.tabIndex=j===i?0:-1;panels[j].hidden=j!==i;});
  if(focus){buttons[i].focus();writeCourt(false);}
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
   writeCourt(true);
   cap.tabIndex=-1;cap.focus({preventScroll:true});if(matchMedia('(max-width:760px)').matches)cap.scrollIntoView({block:'nearest'});
  }
 }
 function filter(persist=true){
  const qs=normalizeSearch(search.value).split(/\s+/).filter(Boolean);
  let count=0;choices.forEach((b,i)=>{
   const m=prepared[i], ok=(type.value==='all'||(type.value==='nsz')===(m.id==='nsz'))&&qs.every(q=>m.hay.includes(q));
   b.hidden=!ok;if(ok)count++;
  });
  status.textContent=label('Zobrazené větve: ','Matching branches: ')+count;if(persist)writeCourt(false);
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
 const requested=requestedParams.get('case');
 // Replace only the article presentation, retaining archive verification/status and counts.
 archive.forEach(x=>x.remove());rows.append(wrap);
 select(prepared.find(m=>m.id===requested)||prepared[0],false);const requestedTab=Number(requestedParams.get('courtTab')??0);if(Number.isInteger(requestedTab)&&requestedTab>=0&&requestedTab<4){setTab(requestedTab);if(requestedTab===2)fillTimeline();}filter(false);writeCourt(false);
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
async function openProjection(p){const ticket=++projectionTicket,status=$(p+'Status'),rows=$(p+'Rows');rows.replaceChildren();status.textContent=searchText("Načítám a ověřuji živý zdroj…","Loading and verifying the live source…");try{const data=await acquireThematic(p,DOCS);if(ticket!==projectionTicket||page!==p)return;rows.innerHTML=renderThematic(p,data);if(p==='godot'||p==='slalom')mountThematicFilters(rows,p,data,DOCS,SEARCH_LANG,syncLanguageLinks);if(p==='courts')courtWorkbench(rows);status.textContent=p==='slalom'?searchText("Úplný zdrojový archiv a samostatný ověřený přehled adresátů. Evidence listiny není doklad doručení.","Complete source archive and separately verified addressee overview. A record is not proof of delivery."):p==='courts'?searchText("Ověřené archivní vydání načteno. Všechny identifikátory listin a evidované PDF cesty odpovídají načtenému živému registru; úplnost současných soudních spisů netvrdíme.","Verified archive loaded. Record IDs and recorded PDF paths match the live register; current court files may not be complete."):searchText("Úplný zdrojový archiv a specializovaný přehled Godot jsou zobrazeny odděleně.","The complete source archive and the specialised Godot overview are shown separately.");}catch(error){if(ticket!==projectionTicket||page!==p)return;if(DOCS.length&&(p==='godot'||p==='slalom')){rows.innerHTML=renderCanonicalArchive(p,DOCS);status.textContent=searchText("Úplný zdrojový archiv zobrazen; specializovaný přehled se nepodařilo ověřit.","Complete source archive shown; the specialised overview could not be verified.");return;}if(p==='courts'&&DOCS.length){rows.innerHTML=renderCanonicalCases(DOCS);status.textContent=searchText("Aktuální přiřazení jsou z registru; ověřené historické vydání nyní nelze zobrazit.","Current assignments are from the register; the verified historical edition is unavailable.");return;}rows.replaceChildren();status.textContent=error?.code==='PROJECTION_COMPLETENESS_UNVERIFIED'?searchText("Archivní zdroj se neshoduje s nezávisle ověřeným vydáním nebo není dostupný. Neověřenou verzi nezobrazujeme. Otevři původní přehled výše.","The archive does not match the independently verified edition or is unavailable. Unverified data are not displayed. See the original overview above."):searchText("Zdroj se nepodařilo načíst nebo nesouhlasí s registrem. Úplný pohled tu nyní není dostupný. Otevři původní přehled výše.","The source could not be loaded or does not match the register. The complete view is unavailable. See the original overview above.");}}

function openReview(key){
 if(!cards.some(x=>x.key===key))return;
 storyCase=null;activeReview=key;nav('casefiles');$('caseReviewTitle')?.focus({preventScroll:true});
}

const englishHeadings={"courts":["Courts","Courts · verified archive","An earlier verified inventory of court branches and NSZ records, not a census of current proceedings."],"godot":["Godot online","Godot online · what public authorities did","Recorded steps, responses and remedies from the source overview."],"slalom":["Justice Slalom","Justice Slalom · what we filed","Outgoing filings and addressee roles. A record is not proof of delivery."],"casefiles":["Cases and overviews","Start with a story, not a list.","See what the public records establish and what remains unknown."],"articles":["Articles and context","Articles and context","Editorial texts for orientation, not procedural steps or substitutes for source records."],"documents":["Records","Find the right record.","Explore documents, recorded connections and what remains unverified."],"cases":["Topics","Find records by topic.","Topics help locate records; they do not prove a procedural link."],"graph":["Recorded links","How records are connected","Registry links and related references, ordered by date."],"selected":["Selection","Prepare a selection for review.","Public records are selected locally in this browser. Export and bulk printing are disabled."],"guide":["Reading guide","Distinguish sources from conclusions.","Read evidence records without mistaking a claim for a verified fact."]};
const headings={courts:['Soudní přehled','Soudní přehled – ověřený archiv','Dřívější doložený soupis soudních větví a listin NSZ. Nejde o přehled všech aktuálně aktivních řízení.'],godot:['Godot online','Godot online – co udělal stát','Doložené kroky státních a veřejných orgánů, reakce a opravné prostředky z původního přehledu.'],slalom:['Justiční slalom','Justiční slalom – co jsme podali my','Odchozí podání Dušana a organizací a role jednotlivých adresátů; evidence podání není dokladem doručení.'],casefiles:['Kauzy a přehledy','Začněte příběhem, ne seznamem.','Ověřovací přehledy ukazují, co se stalo a která veřejná listina to dokládá.'],articles:['Články a souvislosti','Články a souvislosti','Autorské texty pro orientaci. Nejsou to kroky řízení ani náhrada za zdrojové listiny.'],documents:['Listiny','Najděte správnou listinu.','Jedno místo pro dokumenty, jejich souvislosti a srozumitelné rozlišení toho, co je doloženo a co zatím nevíme.'],cases:['Témata','Najděte tematicky související podklady.','Skupiny pomáhají najít dokumenty; neprokazují procesní návaznost.'],graph:['Vazby','Jak spolu listiny souvisejí.','Vazby z veřejného registru a související značky, seřazené podle data.'],selected:['Výběr','Připravte podklady k revizi.','Uložte vybrané veřejné listiny lokálně v tomto prohlížeči. Export a hromadný tisk jsou vypnuté.'],guide:['Metodika','Rozlišujte zdroj a závěr.','Jak číst důkazní záznamy bez záměny tvrzení za ověřený fakt.']};
function nav(p,updateUrl=true){page=p;projectionTicket++;document.querySelectorAll('.page').forEach(x=>x.classList.toggle('hidden',x.id!==p));document.querySelectorAll('[data-page]').forEach(x=>{x.classList.toggle('active',x.dataset.page===p);x.setAttribute('aria-current',x.dataset.page===p?'page':'false')});const t=SEARCH_LANG==='en'&&p==='casefiles'&&!activeReview?['Search','Search cases, records and articles','Search the public register and the separate published article archives.']:(SEARCH_LANG==='en'?englishHeadings[p]:headings[p]);$('crumb').textContent=t[0];$('page-title').textContent=t[1];$('page-desc').textContent=t[2];$('page-desc').hidden=false;if(p==='casefiles')renderCasefiles();if(p==='articles')renderArticles();if(p==='cases')renderCases();if(p==='graph')renderGraph();if(p==='selected'){renderSelected();renderSaved();}if(['courts','godot','slalom'].includes(p))openProjection(p);if(updateUrl&&!$('drawer').classList.contains('open'))putLocation(caseHash());window.scrollTo(0,0)}
function related(d){if(!d.group)return '';const items=DOCS.filter(x=>x.group===d.group&&x.id!==d.id);return '<div class="sourcebox"><strong>Další listiny se značkou '+esc(d.group)+'</strong><p>Společná značka podle registru, nikoli nové právní nebo procesní přiřazení.</p><ul>'+items.map(x=>'<li><button class="doc-title" data-doc="'+esc(x.id)+'">'+esc(x.title)+'</button></li>').join('')+'</ul></div>'}
function renderPurposeEvidence(doc){
 const p=purposeSummary(doc.classification?.purpose,SEARCH_LANG);
 const verified=p.verified.length?'<p>'+esc(p.verifiedBasis)+'</p><ul>'+p.verified.map(v=>'<li>'+(SEARCH_LANG==='en'?esc(v.label)+' · ':'')+'<strong lang="cs">'+esc(v.sourceLabel)+'</strong> · '+(doc.url?'<a href="'+esc(doc.url+'#page='+v.page)+'" target="_blank" rel="noopener noreferrer">'+esc(searchText("Strana ","Page ")+v.page)+'</a>':esc(searchText("Strana ","Page ")+v.page))+'</li>').join('')+'</ul>':p.verifiedBasis?'<p>'+esc(p.verifiedBasis)+'</p>':'';
 return '<dt>'+searchText("Účel a procesní funkce","Purpose and procedural function")+'</dt><dd><strong>'+esc(p.broad)+'</strong><br><small>'+esc(p.basis)+'</small>'+verified+(p.candidates.length?'<p>'+esc(p.candidateBasis)+'</p><ul>'+p.candidates.map(c=>'<li>'+esc(c)+'</li>').join('')+'</ul>':'')+'<p>'+esc(p.outcome)+'</p></dd>';
}
function renderActorEvidence(doc){
 const a=doc.actorEvidence??{},rs=a.recipients??[],names={main_recipient:searchText('Hlavní adresát','Primary addressee'),cc_recipient:searchText('Na vědomí','For information'),parallel_recipient:searchText('Současně','Simultaneous addressee'),intermediary:searchText('Prostřednictvím','Intermediary')};
 const author=SEARCH_LANG==='en'?(a.authorEn||a.authorCs):a.authorCs;
 const roles=rs.map(r=>{
  const name=(SEARCH_LANG==='en'?r.nameEn||r.nameCs:r.nameCs)||r.actorId;
  const unverified=r.invalidEvidence||r.ambiguous,context=unverified?null:reviewedPartyContext(doc.id,doc.publicSha,r.actorId,r.reference,SEARCH_LANG,r.basis);
  const note=r.invalidEvidence?searchText('Důkaz role se neshoduje; odeslání a doručení nedoloženo','Role evidence does not match; dispatch and delivery not established'):r.basis==='owner_attestation'?searchText('Adresát dle potvrzení autora; doručení nedoloženo','Addressee confirmed by author; delivery not established'):r.ambiguous?searchText('Nejednoznačné metadata; konkrétní značka ani původ zde nejsou doloženy','Ambiguous metadata; specific reference and provenance not established'):r.sourcePage?searchText('Adresát doložen v listině, str. ','Addressee evidenced in document, p. ')+r.sourcePage+' · '+searchText('Odeslání a doručení nezávisle neověřeno','Dispatch and delivery not independently verified'):searchText('Role podle veřejného registru; doručení nedoloženo','Role from the public register; delivery not established');
  return '<li><strong>'+esc(name)+'</strong> · '+esc((unverified?searchText('Nedoložená role: ','Unverified role: '):'')+(names[r.role]||searchText('Role nedoložena','Role not established')))+(r.unitCs?'<br><small lang="cs">'+esc(r.unitCs)+'</small>':'')+'<br>'+esc(searchText('Značka: ','Reference: ')+(r.reference||searchText('Neuvedena','Not recorded')))+(r.relatedReference?'<br><small>'+esc(searchText('Související správní č. j.: ','Related administrative references: ')+r.relatedReference)+'</small>':'')+(context?'<br><small>'+esc(context.purpose+' ('+context.source+')')+'</small>':'')+'<br><small>'+esc(note)+'</small></li>';
 });
 return '<dt>'+searchText('Odesílatel / autor','Sender / author')+'</dt><dd>'+esc(author||searchText('Neuveden','Not recorded'))+'</dd><dt>'+searchText('Adresáti a evidované role','Addressees and recorded roles')+'</dt><dd>'+(roles.length?'<ul>'+roles.join('')+'</ul>':'<p class="muted">'+searchText('Role adresátů nejsou doloženy v registru.','Addressee roles are not recorded in the register.')+'</p>')+(a.unknownRoles?'<p class="muted">'+esc(searchText('Nezařazené či neověřené role v metadatech: ','Unclassified or unverified roles in metadata: ')+a.unknownRoles)+'</p>':'')+'</dd>';
}
function renderAttachmentContext(doc){
 const {parents,children}=attachmentContext(doc,DOCS);
 if(!parents.length&&!children.length)return '';
 const links=list=>'<ul>'+list.map(d=>'<li>'+cardLink(d.id,searchDocTitle(d),'doc-title case-source')+'</li>').join('')+'</ul>';
 return '<section class="sourcebox detail-evidence" data-attachment-context><h3>'+searchText('Přílohy a průvodní listiny','Attachments and covering records')+'</h3>'+(parents.length?'<h4>'+searchText('Průvodní listina evidovaná v registru','Covering record documented in the register')+'</h4>'+links(parents):'')+(children.length?'<h4>'+searchText('Evidované přílohy','Recorded attachments')+'</h4>'+links(children):'')+'<p class="muted">'+searchText('Jsou zobrazeny pouze výslovně evidované vztahy; úplnost příloh zde není potvrzena.','Only explicitly recorded relationships are shown; completeness of attachments is not established here.')+'</p></section>';
}
function renderEvidence(doc){
 const check=publicationEvidence(doc);
 const rel=evidenceRelations(doc,DOCS);
 const caseTags=cards.filter(c=>c.exactCaseId&&doc.caseIds.includes(c.exactCaseId));
 const extraCaseCount=doc.caseIds.length-caseTags.length;
 const caseLine=caseTags.length?caseTags.map(c=>'<button type="button" class="btn" data-review="'+esc(c.key)+'">'+esc(c.reference)+'</button>').join(' ')+(extraCaseCount>0?' <span class="muted">Další přiřazení bez karty: '+extraCaseCount+'</span>':''):(doc.caseIds.length?searchText("Přiřazení je v registru; ve Spisovně zatím nemá samostatnou kartu.","The register lists the assignment; Explorer has no separate card for it."):searchText("Registr u listiny neuvádí přiřazenou kauzu.","The register lists no case assignment for this record."));
 const relative=doc.reference?esc(doc.reference):searchText("Neuvedena","Not recorded");
 const timelineContext=doc.dateContext?'<dt>'+esc(doc.dateContext.label)+'</dt><dd>'+fmt(doc.dateContext.date)+'<br><small>'+esc(doc.dateContext.note)+'</small></dd>':doc.timelineDate?'<dt>Kontextové datum v registru</dt><dd>'+fmt(doc.timelineDate)+'<br><small>'+esc(doc.timelineDateBasis||'Důvod kontextového data v registru není uveden.')+'</small></dd>':'';
 const outgoingDateNote=doc.submissionSide==='outgoing_from_user_or_alliance'?'<br><small>Údaj o doručení není datum odeslání.</small>':'';
 const verifiedPublication=doc.publicationVerification?'<dt>Zveřejnění ověřeno</dt><dd><time datetime="'+esc(doc.publicationVerification.date)+'">'+fmt(doc.publicationVerification.date)+'</time> (Praha)<br><small>Ověření UTC: <time datetime="'+esc(doc.publicationVerification.at)+'">'+esc(doc.publicationVerification.at)+'</time>. Nejde o datum prvního zveřejnění.</small></dd>':'';
 const pub=check.proof?('<p><strong>Kontrola veřejné dostupnosti (nikoli datum zveřejnění):</strong> '+esc(new Intl.DateTimeFormat('cs-CZ',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Prague'}).format(new Date(check.proof.checkedAt)))+' (Praha). Obě adresy vrátily PDF se shodným otiskem z registru.</p><details><summary>Adresy a kontrolní součet</summary><ul>'+check.proof.hosts.map(h=>'<li><a href="'+esc('https://'+h+check.proof.pdf)+'" rel="noopener noreferrer" target="_blank">'+esc(h)+'</a></li>').join('')+'</ul><p>SHA‑256: <code>'+esc(check.proof.sha256)+'</code></p></details>'):'';
 const list=x=>x.length?'<ul>'+x.map(r=>'<li><span class="pill">'+esc(r.kind)+'</span> '+(r.target?cardLink(r.target.id,r.target.title,'doc-title case-source'):'Cílový záznam není v načteném veřejném registru.')+'</li>').join('')+'</ul>':'<p class="muted">V načteném registru nejsou uvedeny.</p>';
 return '<section class="sourcebox detail-evidence"><h3>'+searchText("Evidence listiny","Record evidence")+'</h3><dl><dt>'+searchText("Druh","Type")+'</dt><dd>'+esc(evidenceType(doc,SEARCH_LANG==='en'?(typeNamesEnglish[doc.kind]||typeNamesEnglish.other):(kinds[doc.kind]||kinds.other),SEARCH_LANG))+'</dd><dt>'+searchText("Normalizovaná klasifikace","Normalized classification")+'</dt><dd>'+esc(classificationSummary(doc.classification,SEARCH_LANG))+'<br><small>'+searchText("Typ v registru: ","Registry type: ")+esc(doc.classification?.originalType||searchText("Neuveden","Not recorded"))+'</small></dd>'+renderPurposeEvidence(doc)+renderActorEvidence(doc)+'<dt>'+searchText("Role a procesní data","Roles and procedural dates")+'</dt><dd>'+esc(searchText("Adresáti evidovaní v registru nejsou důkazem odeslání ani doručení. Podání, odeslání a právní moc zde nejsou doloženy.","Recipients recorded in the register do not prove dispatch or delivery. Filing, dispatch and legal force are not established here."))+'</dd><dt>'+searchText("Směr","Direction")+'</dt><dd>'+esc(evidenceDirection(doc,SEARCH_LANG))+'</dd><dt>'+searchText("Přiřazené kauzy podle registru","Cases assigned in the register")+'</dt><dd>'+caseLine+(doc.caseIds.length?'<ul>'+doc.caseIds.map(id=>'<li>'+esc(id)+'</li>').join('')+'</ul>':'')+'</dd><dt>'+searchText("Značky a čísla jednací v registru","Registry references")+'</dt><dd>'+relative+'</dd><dt>'+(doc.verifiedIssueDate?searchText("Datum předlohy rozkazu","Date of the underlying order"):searchText("Datum listiny v registru","Record date in the register"))+'</dt><dd>'+fmt(doc.verifiedIssueDate||(doc.dateContext?null:doc.date))+'</dd><dt>'+(doc.verifiedIssueDate?searchText("Datum evidence / doručení podle registru","Registration / receipt date in the register"):searchText("Datum doručení v registru","Receipt date in the register"))+'</dt><dd>'+fmt(doc.receivedDate)+outgoingDateNote+'</dd>'+timelineContext+'<dt>'+searchText("Datum zveřejnění","Publication date")+'</dt><dd>'+searchText("Ve veřejném registru není uvedeno","Not recorded in the public register")+'</dd>'+verifiedPublication+'<dt>'+searchText("Stav na webu","Public availability")+'</dt><dd><strong>'+esc(SEARCH_LANG==='en'?({'registered-html':'Public HTML link listed; availability not verified here','no-public-url':'No public link listed in the register','matching-readback':'Verified at both public addresses','registered-url':'Public link listed; availability not verified here'}[check.state]||check.label):check.label)+'</strong></dd></dl>'+(doc.differentFromSource?'<p>Jde o veřejnou kopii. Její kontrolní součet se liší od otisku originálu uvedeného v registru.</p>':'')+pub+'</section><section class="sourcebox detail-evidence"><h3>'+esc(searchText('Vazby evidované v registru','Links recorded in the registry'))+'</h3><h4>'+searchText("Z této listiny","From this record")+'</h4>'+list(rel.outgoing)+'<h4>'+searchText("Na tuto listinu z jiných záznamů","From other records to this one")+'</h4>'+list(rel.incoming)+'</section>';
}

// Preserve the raw entry and public PDF, explain why it is not an authority
// decision or one filing. Page links use the same PDF, not synthetic records.
function identityWarning(d){
 const q=d.identityReview;if(!q)return '';
 const label=searchText('Sporná identita listiny','Disputed record identity');
 const descriptions={request_to_initiate_review:['Podnět k přezkumu','Request to initiate review'],complaint_supplement:['Dodatek stížnosti','Complaint supplement'],complaint:['Stížnost','Complaint']};
 const parts=q.components.map(c=>'<li>'+esc(c.date)+' · '+esc(descriptions[c.subtype][SEARCH_LANG==='en'?1:0])+' · '+esc(c.recipient==='CZ-UOOU'?'ÚOOÚ':searchText('Ministerstvo vnitra','Ministry of the Interior'))+' · <a href="'+esc(d.url+'#page='+c.pages[0])+'" target="_blank" rel="noopener noreferrer">'+esc(searchText('str. ','pp. ')+c.pages.join('–'))+'</a></li>').join('');
 return '<section class="sourcebox" role="note" data-source-identity-hold><h3>'+label+'</h3><p>'+searchText('Tento záznam zůstává v archivu; jeho historická klasifikace není potvrzením úředního rozhodnutí, ani dokladem jediného odchozího podání.','This record remains in the archive; its historical classification does not establish an authority decision or a single outgoing filing.')+'</p><p>'+searchText('Historický název: ','Historical title: ')+esc(SEARCH_LANG==='en'?(d.rawTitleEn||d.rawTitleCs):d.rawTitleCs)+'</p>'+(parts?'<ul>'+parts+'</ul><p>'+searchText('Citované rozhodnutí nebylo identifikováno jako samostatná listina: ','The cited decision has not been identified as a separate document: ')+esc(q.citation)+'. '+searchText('Odeslání, doručení a právní účinky nejsou doloženy.','Dispatch, delivery and legal effect are not established.')+'</p>':'<p>'+searchText('Podrobnosti nesouladu nelze ověřit.','Mismatch details could not be verified.')+'</p>')+'</section>';
}
function openDoc(id,updateUrl=true){const d=DOCS.find(x=>x.id===id);if(!d)return;if(!$('drawer').classList.contains('open'))lastFocus=document.activeElement;if(updateUrl)putLocation('#'+encodeURIComponent(d.id));$('drawer').dataset.doc=id;$('drawerContent').innerHTML=badge(d)+'<h2 id="detailTitle">'+esc(searchDocTitle(d))+'</h2><p class="muted">'+esc(d.id)+'</p><dl><dt>'+searchText("Téma","Topic")+'</dt><dd>'+esc(CASES.find(c=>c.id===d.caseId)?.name||'Bez pracovní tematické skupiny')+'</dd><dt>'+searchText("Instituce","Institution")+'</dt><dd>'+esc(namedInstitution(d))+(d.institutionId?'<br><small>'+esc(searchText('ID instituce: ','Institution ID: ')+d.institutionId)+'</small>':'')+'</dd><dt>'+searchText("Zdroj","Source")+'</dt><dd>'+esc(d.source)+'</dd></dl><div class="case-actions">'+documentLink(d)+'</div>'+identityWarning(d)+(authorLetter(d)?'<p>'+esc(searchText('Autorský dopis pro kontext. Odeslání není doloženo.','Author’s letter for context. Sending is not documented.'))+'</p>':'')+renderEvidence(d)+renderAttachmentContext(d)+'<div class="sourcebox"><strong>'+searchText("Rozsah ověření","Scope of verification")+'</strong><p>'+esc(d.summary)+'</p></div><p><b>'+searchText("Hranice důkazu:","Limits of the evidence:")+'</b> '+(d.kind==='unknown'?'Chybějící podklad není důkazem neexistence.':'Existence záznamu nepotvrzuje všechna tvrzení ani právní účinky.')+'</p>'+related(d)+'<div class="detail-actions"><button type="button" id="detailSelect" class="btn primary">'+(sel.has(id)?searchText("Odebrat z výběru","Remove from selection"):searchText("Přidat do výběru","Add to selection"))+'</button><button type="button" class="btn" data-open-graph="'+esc(d.id)+'">'+searchText("Zobrazit chronologický pavouk","Open the chronology graph")+'</button>'+(d.caseId?'<button type="button" class="btn" data-openrelated="'+esc(d.caseId)+'">'+searchText("Zobrazit tematickou skupinu","Open the topic")+'</button>':'')+'<button type="button" class="btn" data-copyref="'+esc(d.id)+'">'+searchText("Kopírovat odkaz na listinu","Copy record link")+'</button></div>';$('drawer').classList.add('open');$('overlay').classList.add('open');$('drawer').setAttribute('aria-hidden','false');document.body.style.overflow='hidden';$('closeDrawer').focus()}
function closeDoc(updateUrl=true){if(updateUrl&&location.hash)replaceHash(caseHash());$('drawer').classList.remove('open');$('overlay').classList.remove('open');$('drawer').setAttribute('aria-hidden','true');document.body.style.overflow='';if(lastFocus?.isConnected)lastFocus.focus()}
function toggle(id){if(!DOCS.some(d=>d.id===id))return;sel.has(id)?sel.delete(id):sel.add(id);persistWorking();if(page==='selected')renderSelected();else updateSelection()}
function exportDocs(){if(!BATCH_OUTPUT_APPROVED||!sel.size)return;const data={prototype:true,dataset:'cannainsider-full-public-registry',snapshotAt:SNAPSHOT_AT,sourceIndex:'https://cannainsider.eu/api/registry',dateSource:'https://cannainsider.eu/data/documents-2026.json',notice:'Veřejná metadata a odkazy, nikoli kopie listin nebo ověření obsahu.',records:DOCS.filter(d=>sel.has(d.id)).map(d=>({...d,url:d.url?new URL(d.url,'https://cannainsider.eu').href:null}))};const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download='Evidence-Explorer-PILOT-vyber.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);toast('Připraven export '+sel.size+' listin.')}
function clearFilters(){['query','caseFilter','agencyFilter','typeFilter','dateFilter','pdfFilter'].forEach(id=>$(id).value='');$('sortFilter').value='desc';resetPage()}
$('query').addEventListener('input',resetPage);['caseFilter','agencyFilter','typeFilter','dateFilter','pdfFilter','sortFilter'].forEach(id=>$(id).addEventListener('change',resetPage));$('clear').addEventListener('click',clearFilters);$('selectAll').addEventListener('click',()=>{const docs=current(),all=docs.every(d=>sel.has(d.id));docs.forEach(d=>all?sel.delete(d.id):sel.add(d.id));persistWorking();updateSelection()});$('exportTop').addEventListener('click',exportDocs);$('exportSelected').addEventListener('click',exportDocs);$('clearSelected').addEventListener('click',()=>{sel.clear();persistWorking();renderSelected()});$('closeDrawer').addEventListener('click',()=>closeDoc());$('overlay').addEventListener('click',()=>closeDoc());
document.addEventListener('change',e=>{if(e.target.matches('input[data-select]'))toggle(e.target.dataset.select);else if(e.target.matches('select[data-story-type]')){storyState.type=e.target.value;storyState.all=true;storyState.selected=null;updateStory()}else if(e.target.matches('select[data-story-filter]')&&['quality','direction'].includes(e.target.dataset.storyFilter)){storyState[e.target.dataset.storyFilter]=e.target.value;storyState.all=true;storyState.selected=null;updateStory()}});
document.addEventListener('click',async e=>{const b=e.target.closest('button');if(!b)return; if(b.dataset.page){graphOrigin=null;storyCase=null;activeReview=null;if(b.dataset.page==='cases')caseOpen=null;if(b.dataset.page==='casefiles')activeReview=null;nav(b.dataset.page)}else if(b.dataset.review){closeDoc();openReview(b.dataset.review)}else if(b.hasAttribute('data-review-back')){storyCase=null;activeReview=null;nav('casefiles')}else if(b.hasAttribute('data-home-all')){const q=$('homeQuery').value;searchURL(q);clearFilters();$('query').value=q;nav('documents');resetPage();$('query').focus()}else if(b.dataset.storyCase){closeDoc();openStory(b.dataset.storyCase)}else if(b.dataset.storyMode){storyState.mode=b.dataset.storyMode;updateStory()}else if(b.dataset.storyNeighbor){storyState.neighbor=storyState.neighbor===b.dataset.storyNeighbor?null:b.dataset.storyNeighbor;updateStory()}else if(b.hasAttribute('data-story-map-search')){storyState.mapQuery=(document.querySelector('[data-story-map-query]')?.value??'').slice(0,200);storyState.mapPage=0;updateStory()}else if(b.dataset.storyMapPage!==undefined){storyState.mapPage=Number(b.dataset.storyMapPage);updateStory()}else if(b.dataset.storyChapter!==undefined){storyState.chapter=Number(b.dataset.storyChapter)===storyState.chapter?-1:Number(b.dataset.storyChapter);storyState.type='*';storyState.quality='*';storyState.direction='*';storyState.selected=null;updateStory()}else if(b.dataset.storyReading){storyState.all=b.dataset.storyReading==='all';storyState.chapter=-1;storyState.type='*';storyState.quality='*';storyState.direction='*';storyState.selected=null;updateStory()}else if(b.dataset.storyStrength){storyState.strength=b.dataset.storyStrength;updateStory()}else if(b.dataset.storySelect){storyState.selected=b.dataset.storySelect;updateStory(b.dataset.storySelect)}else if(b.dataset.storyEvent){storyState.selected=b.dataset.storyEvent;storyState.mode='axis';storyState.all=true;storyState.chapter=-1;storyState.type='*';storyState.quality='*';storyState.direction='*';storyState.strength='all';updateStory(b.dataset.storyEvent)}else if(b.dataset.doc)openDoc(b.dataset.doc);else if(b.dataset.case){caseOpen=b.dataset.case;renderCases();putLocation('')}else if(b.hasAttribute('data-backcases')){caseOpen=null;renderCases();putLocation('')}else if(b.dataset.filtercase){clearFilters();$('caseFilter').value=b.dataset.filtercase;nav('documents');render()}else if(b.hasAttribute('data-golist'))nav('documents');else if(b.dataset.openGraph){const id=b.dataset.openGraph;if(!DOCS.some(d=>d.id===id))return;graphOrigin=storyCase?{case:storyCase,state:{...storyState}}:graphOrigin;closeDoc();storyCase=null;$('graphDoc').value=id;nav('graph');}else if(b.hasAttribute('data-graph-story-back')&&graphOrigin?.case){storyCase=graphOrigin.case;storyState={...graphOrigin.state};graphOrigin=null;activeReview=null;nav('casefiles');}else if(b.dataset.openrelated){closeDoc();caseOpen=b.dataset.openrelated;nav('cases')}else if(b.id==='detailSelect')toggle($('drawer').dataset.doc);else if(b.dataset.copyref){try{await navigator.clipboard.writeText(new URL('/explorer/?view=all&lang='+SEARCH_LANG+'#'+encodeURIComponent(b.dataset.copyref),location.origin).href);toast(searchText("Odkaz zkopírován","Link copied"))}catch{toast('Reference: '+b.dataset.copyref)}}});
document.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target.matches?.('input[data-story-map-query]')){e.preventDefault();document.querySelector('[data-story-map-search]')?.click();return;}if(e.key==='Escape'&&$('drawer').classList.contains('open'))closeDoc();if(e.key==='Tab'&&$('drawer').classList.contains('open')){const b=[...$('drawer').querySelectorAll('a[href],button:not(:disabled)')];if(e.shiftKey&&document.activeElement===b[0]){e.preventDefault();b.at(-1).focus()}else if(!e.shiftKey&&document.activeElement===b.at(-1)){e.preventDefault();b[0].focus()}}});
function applyLocation(){
 const f=location.hash.slice(1),params=new URL(location.href).searchParams,v=params.get('view');
 $('homeQuery').value=(params.get('q')??'').slice(0,200);if(v==='all')restoreDocumentFilters(params);
 closeDoc(false);activeReview=null;storyCase=null;graphOrigin=null;caseOpen=null;
 if(v==='graph')restoreGraph(params);
 if(v==='cases'&&CASES.some(c=>c.id===params.get('topic')))caseOpen=params.get('topic');
 if(v){const clean=new URL(location.href),validStory=v==='story'&&storyAllowed(params.get('case'));
  if(!validStory&&v!=='courts')clean.searchParams.delete('case');
  if(!validStory)for(const k of [...clean.searchParams.keys()])if(k.startsWith('story-'))clean.searchParams.delete(k);
  if(v!=='graph')for(const k of ['doc','graphDate','context'])clean.searchParams.delete(k);
  if(v!=='all')for(const k of [...Object.values(filterParams),'p'])clean.searchParams.delete(k);
  if(!['godot','slalom'].includes(v))for(const k of [...clean.searchParams.keys()])if(k.startsWith('theme-')||k==='record')clean.searchParams.delete(k);
  if(v!=='courts')for(const k of ['courtQ','courtType','courtTab'])clean.searchParams.delete(k);
  if(v!=='cases')clean.searchParams.delete('topic');
  if(!['all','casefiles','story'].includes(v))clean.searchParams.delete('q');
  if(v==='story'&&!validStory)clean.searchParams.set('view','casefiles');
  if(clean.href!==location.href)writeRouteHistory('replaceState',history.state,clean);
 }

 if(v==='story'&&storyAllowed(params.get('case'))){storyCase=params.get('case');storyState={mode:params.get('story-mode')??'story',all:params.get('story-all')==='true',chapter:Number(params.get('story-chapter')??-1),type:params.get('story-type')??'*',strength:params.get('story-strength')??'all',selected:params.get('story-selected'),neighbor:params.get('story-neighbor'),quality:params.get('story-quality'),direction:params.get('story-direction'),mapQuery:params.get('story-mapQuery'),mapPage:Number(params.get('story-mapPage')??0)};nav('casefiles',false);if(f)try{openDoc(decodeURIComponent(f),false)}catch{}return;}
 if(f.startsWith('kauza-')&&cards.some(x=>x.key===f.slice(6))){activeReview=f.slice(6);nav('casefiles',false);return;}
 if(f==='souvislosti'){nav('articles',false);return;}
 const target=pageByView[v]??(f&&f!=='kauzy'?'documents':'casefiles');nav(target,false);if(target==='graph')putLocation(location.hash,true);
 if(f&&f!=='kauzy'){try{openDoc(decodeURIComponent(f),false);}catch{}}
}
render();renderCases();renderSelected();applyLocation();syncLanguageLinks();window.addEventListener('popstate',()=>{try{applyLocation()}finally{syncLanguageLinks()}});window.addEventListener('hashchange',syncLanguageLinks);
