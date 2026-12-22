// Read-only views of the existing register projections. No duplicate data store.
export const PATHS={godot:'/zpravy/04082026-010.html',slalom:'/ai-advocate-evidence-lab/data/justice-slalom.json',courts:'/data/active-court-dockets.json',index:'/data/court-publication-index.json',nsz:'/data/nsz-prelitigation-timeline.json'};
const ORIGIN='https://cannainsider.eu';
const PREFIX='/ai-advocate-evidence-lab/';
export const originalLinks={godot:ORIGIN+PATHS.godot,slalom:ORIGIN+PATHS.godot,courts:ORIGIN+'/'};
const fail=message=>{throw new Error(message)};
function array(v){if(!Array.isArray(v)||!v.length||v.length>10000)fail('Neúplná projekce');return v;}
export function safeHref(value,base=ORIGIN+PREFIX){
 if(typeof value!=='string'||!value.trim()||/[\x00-\x1f\x7f]/.test(value))fail('Neplatný veřejný odkaz');
 const u=new URL(value,base);if(u.protocol!=='https:'||u.username||u.password)fail('Nepovolený odkaz');return u.href;
}
function path(value){const u=new URL(safeHref(value));if(u.hostname!=='cannainsider.eu'&&u.hostname!=='www.cannainsider.eu')return null;return u.pathname.replace(/^\/ai-advocate-evidence-lab\//,'/');}
function unique(rows,key){if(new Set(rows.map(key)).size!==rows.length)fail('Duplicitní řádek projekce');return rows;}
function docsById(docs){return new Map(docs.map(x=>[x.id,x]));}
function requireDoc(byId,id){const d=byId.get(id);if(!d)fail('Listina z projekce chybí v živém registru');return d;}
// Case-home search projects the already loaded registry and reviewed card
// metadata. It adds no registry, no synthetic case records and no inference.
export function normalizeSearch(value){
 // A small deterministic institution-word normalization, not guessed legal
 // relationships or approximate identifiers: Czech grammatical cases only.
 return String(value??'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase().trim().replace(/\bministerstv(?:o|a|u|em)\b/g,'ministerstv').replace(/\bsoud(?:u|em)\b/g,'soud').replace(/\bpolici(?:e|i)\b/g,'polici');
}
export function searchOverview(query,docs,cards,themes,matchingDocs){
 const tokens=normalizeSearch(query).split(/\s+/).filter(Boolean);if(!tokens.length)return {cards:[],themes:[],caseIds:[],documents:[]};
 const matches=value=>tokens.every(t=>normalizeSearch(value).includes(t));
 const hitIds=new Set(matchingDocs.map(d=>d.id));const hitCases=new Set(matchingDocs.flatMap(d=>d.caseIds??[]));
 const matchedCards=cards.flatMap(c=>{const own=matches([c.title,c.reference,c.about,c.type,c.authority].join(' '));const linked=(c.exactCaseId&&hitCases.has(c.exactCaseId))||c.groups.some(g=>g.steps.some(([id])=>hitIds.has(id)));return own||linked?[{...c,matchReason:own?'název, značka nebo popis přehledu':'souvisí s nalezenou listinou',directMatch:own}]:[];}).sort((a,b)=>Number(b.directMatch)-Number(a.directMatch));
 const mapped=new Set(matchedCards.map(c=>c.exactCaseId).filter(Boolean));
 const matchedThemes=themes.filter(t=>matches([t.name,t.desc,t.question].join(' '))||matchingDocs.some(d=>d.caseId===t.id)).map(t=>({id:t.id,name:t.name,count:docs.filter(d=>d.caseId===t.id).length}));
 const cases=new Set(docs.flatMap(d=>d.caseIds??[]));
 const caseIds=[...cases].filter(id=>!mapped.has(id)&&(hitCases.has(id)||matches(id))).sort((a,b)=>a.localeCompare(b,'cs')).map(id=>({id,count:docs.filter(d=>d.caseIds?.includes(id)).length}));
 return {cards:matchedCards,themes:matchedThemes,caseIds,documents:matchingDocs};
}
const roleLabels=Object.freeze({primary:'Hlavní adresát',copy:'Na vědomí',simultaneous:'Současně',through:'Prostřednictvím'});
// The live editorial archives are the article search source. Parse only their
// displayed headings and summaries; never build a second article database or
// claim full-text search. Keep editions distinct when one archive omits an ID.
export function parseArticleArchive(markup,lang,Parser=globalThis.DOMParser){
 if(!['cs','en'].includes(lang)||typeof markup!=='string')fail('Neplatný archiv zpráv');
 const parsed=new Parser().parseFromString(markup,'text/html'),prefix=lang==='cs'?'zpravy':'news';
 const archive=parsed.querySelectorAll('.archive-list');if(archive.length!==1)fail('Chybí archiv zpráv');
 const rows=array([...archive[0].querySelectorAll('article.archive-item')]);
 return unique(rows.map(row=>{
  const link=row.querySelector('h2 a[href]'),time=row.querySelector('time[datetime]');
  if(!link||!time)fail('Neplatný článek archivu');
  const href=new URL(link.getAttribute('href'),ORIGIN+'/');
  if(href.protocol!=='https:'||!['cannainsider.eu','www.cannainsider.eu'].includes(href.hostname)||href.username||href.password||href.search||href.hash)fail('Nepovolený odkaz článku');
  const id=href.pathname.match(new RegExp('^/'+prefix+'/([0-9]{8}-[0-9]{3})\\.html$'))?.[1];const date=time.getAttribute('datetime');
  if(!id||!/^\d{4}-\d{2}-\d{2}$/.test(date||''))fail('Neplatný identifikátor či datum článku');
  const title=link.textContent.trim();if(!title||title.length>1000)fail('Neplatný název článku');
  const paragraphs=[...row.querySelectorAll('p')].map(p=>p.textContent.trim()).filter(Boolean);
  return {id,lang,date,path:href.pathname,title,summary:paragraphs.join(' ').slice(0,2000)};
 }),r=>r.id);
}
export function searchArticles(query,cs,en,language='cs'){
 const tokens=normalizeSearch(query).split(/\s+/).filter(Boolean);if(!tokens.length)return [];
 const merged=new Map();for(const row of [...cs,...en]){
  const group=merged.get(row.id)??{id:row.id,date:row.date};
  if(group[row.lang]||group.date!==row.date)fail('Neshoda vydání článku');group[row.lang]=row;merged.set(row.id,group);
 }
 return [...merged.values()].filter(g=>tokens.every(t=>normalizeSearch([g.id,g.date,g.cs?.title,g.cs?.summary,g.en?.title,g.en?.summary].join(' ')).includes(t))).sort((a,b)=>b.date.localeCompare(a.date)||a.id.localeCompare(b.id)).map(g=>({...g,selected:g[language]??g.cs??g.en}));
}
export async function acquireArticleIndex(){
 const [cs,en]=await Promise.all([read('/zpravy/index.html','text',true),read('/news/index.html','text',true)]);
 if(cs.version!==en.version)fail('Archivy článků mají rozdílné verze');
 return {cs:parseArticleArchive(cs.data,'cs'),en:parseArticleArchive(en.data,'en'),version:cs.version};
}
const roles=new Set(Object.keys(roleLabels));
const exactSet=(a,b)=>a.length===b.length&&new Set(a).size===a.length&&new Set(b).size===b.length&&a.every(x=>b.includes(x));
function versionCheck(source){if(source?.schema_version!=='1.0'&&source?.schema_version!=='1')fail('Neznámá verze projekce');}
function nonnegative(n){return Number.isSafeInteger(n)&&n>=0;}
function checkGroups(groups,counts,map){
 if(!counts||!nonnegative(counts.total))fail('Chybí očekávaný počet členství');
 const gs=unique(array(groups),g=>g.id);
 if(!exactSet(gs.map(g=>g.id),Object.keys(map)))fail('Chybějící nebo neočekávaná skupina');
 let total=0;
 for(const g of gs){const expected=counts[map[g.id]];if(!Array.isArray(g.items)||!nonnegative(expected)||g.items.length!==expected)fail('Neshoda počtu členství skupiny');unique(g.items,i=>JSON.stringify([i.document_id??i.archive_reference_id,i.href,i.link_kind]));total+=g.items.length;}
 if(total!==counts.total)fail('Neshoda souhrnného počtu členství');return gs;
}
const slalomKey=r=>JSON.stringify([r.id,r.document_id,r.recipient_id,r.date,path(r.pdf)]);
// Compare the authorized JSON projection with the separately served original
// public table. A role is taken only from the JSON, never inferred from HTML.
export function parseSlalomIndex(markup,Parser=globalThis.DOMParser){
 const parsed=new Parser().parseFromString(markup,'text/html'), tables=[...parsed.querySelectorAll('table')].filter(t=>t.querySelector('tr[data-slalom-id]'));
 if(tables.length!==1)fail('Chybí původní Slalom');const base=safeHref(parsed.querySelector('base[href]')?.getAttribute('href')||PREFIX,ORIGIN+PATHS.godot);if(new URL(base).origin!==ORIGIN)fail('Nepovolená báze');
 return unique(array([...tables[0].querySelectorAll('tr[data-slalom-id]')]),tr=>tr.getAttribute('data-slalom-id')).map(tr=>{
  const links=[...tr.querySelectorAll('a[href]')];if(links.length!==1)fail('Neočekávaný původní řádek Slalomu');
  return {id:tr.getAttribute('data-slalom-id'),document_id:tr.getAttribute('data-document-id'),recipient_id:tr.getAttribute('data-recipient-id'),date:tr.getAttribute('data-filing-date'),pdf:safeHref(links[0].getAttribute('href'),base)};
 });
}
export function slalomRows(source,docs,originalRows){versionCheck(source);const byId=docsById(docs),rows=unique(array(source.rows),r=>r.id);
 if(!nonnegative(source.filings)||new Set(rows.map(r=>r.document_id)).size!==source.filings)fail('Neshoda počtu podání');
 const pending=Object.hasOwn(source,'projection_pending_count')?source.projection_pending_count:null;
 if(pending!==null&&(!nonnegative(pending)||pending>docs.length))fail('Neshoda počtu čekajících záznamů Slalomu');
 if(!exactSet(rows.map(slalomKey),array(originalRows).map(slalomKey)))fail('Neshoda s původním Slalomem');
 const recipientOrders=new Map();unique(rows,r=>JSON.stringify([r.document_id,r.recipient_id,r.role,r.recipient_order]));
 const projected=rows.map(r=>{const doc=requireDoc(byId,r.document_id),url=safeHref(r.pdf);
  if(!doc.url||path(url)!==doc.url||doc.publicSha!==r.pdf_sha256||r.date!==doc.date||!r.recipient_id||!roles.has(r.role)||!nonnegative(r.recipient_order))fail('Neshoda listiny/role Slalomu');
  if(!recipientOrders.has(r.document_id))recipientOrders.set(r.document_id,[]);recipientOrders.get(r.document_id).push(r.recipient_order);
  return {...r,doc,url};
 });for(const orders of recipientOrders.values())if(orders.toSorted((a,b)=>a-b).some((n,i)=>n!==i))fail('Neúplné nebo duplicitní pořadí adresátů');Object.defineProperty(projected,'pendingCount',{value:pending});return projected;
}
// Counters declared by the very feed being checked are not independent evidence.
// Compare exact identities against a separately acquired authoritative projection
// of the same edition. Never use a copy or hash computed from the candidate itself.
export class ProjectionCompletenessUnverified extends Error{
 constructor(){super('Úplnost neověřena: chybí nezávislý soupis téhož vydání.');this.code='PROJECTION_COMPLETENESS_UNVERIFIED';}
}
const membershipHref=href=>path(href)??safeHref(href);
function membershipKey(branch,group,item){
 const identity=item.document_id??item.archive_reference_id;
 if(!identity||typeof identity!=='string'||(item.document_id&&item.archive_reference_id)||!['pdf','evidence','archive'].includes(item.link_kind))fail('Neplatná identita členství');
 if(!item.document_id&&(group!=='historical_archive'||item.link_kind!=='archive'))fail('Historický kontext vydávaný za listinu');
 return JSON.stringify([branch,group,item.document_id?'document':'context',identity,membershipHref(item.href),item.link_kind]);
}
export function courtMembershipKeys(source){
 versionCheck(source);
 return unique(array(source.rows),r=>r.docket_id).flatMap(r=>unique(array(r.groups),g=>g.id).flatMap(g=>{
  if(!Array.isArray(g.items))fail('Chybí členství skupiny');return g.items.map(i=>membershipKey(r.docket_id,g.id,i));
 }));
}
export function nszMembershipKeys(source){
 versionCheck(source);
 return unique(array(source.groups),g=>g.id).flatMap(g=>{
  if(!Array.isArray(g.items))fail('Chybí členství NSZ');return g.items.map(i=>membershipKey('nsz',g.id,i));
 });
}
export function assertMembershipParity(candidate,reference,kind){
 const keys=kind==='courts'?courtMembershipKeys:kind==='nsz'?nszMembershipKeys:null;
 if(!keys||!reference)throw new ProjectionCompletenessUnverified();
 if(!exactSet(keys(candidate),keys(reference)))fail('Neshoda přesných členství s nezávislým soupisem.');
}
// Exact independent R3 reconstruction: Git 64243beeffac6e29ce42d2bd9798c7aa118ae2c8,
// 91 source blobs, 410 source documents. These are provenance pins for a
// historical edition, not hashes copied from the candidate feed or a new registry.
const AUDITED_EDITION=Object.freeze({
 [PATHS.courts]:Object.freeze({size:44614,sha256:'dabc894cdab83babde5e4b499abc651688338f3d562ed6727c93e35b412d74ab'}),
 [PATHS.index]:Object.freeze({size:269101,sha256:'2862b16aca3054bdd654877352ede4c92c123d65345f2cb1db6b0813913ff093'}),
 [PATHS.nsz]:Object.freeze({size:27365,sha256:'6f863bc834e8a5f4c2821dafb562a792887af7593c4ef940ff0979c9ba9e5af1'})
});
const VERSION=/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
export async function auditedEditionJSON(path,bytes){
 const expected=AUDITED_EDITION[path];if(!expected||!(bytes instanceof Uint8Array)||bytes.byteLength!==expected.size)throw new ProjectionCompletenessUnverified();
 const actual=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
 if(actual!==expected.sha256)throw new ProjectionCompletenessUnverified();
 return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes));
}
export function courtRows(active,publications,nsz,docs,reference){
 if(!reference?.court||!reference?.nsz)throw new ProjectionCompletenessUnverified();
 assertMembershipParity(publications,reference.court,'courts');
 assertMembershipParity(nsz,reference.nsz,'nsz');
 return checkedCourtRows(active,publications,nsz,docs);
}
function checkedCourtRows(active,publications,nsz,docs){
 versionCheck(active);versionCheck(publications);versionCheck(nsz);
 const byId=docsById(docs), dockets=unique(array(active.rows),r=>r.id), groups=unique(array(publications.rows),r=>r.docket_id);
 if(dockets.length!==groups.length||dockets.some(r=>!groups.some(x=>x.docket_id===r.id)))fail('Neshoda soudních větví');
 const checkItem=(item,contextAllowed=false)=>{const doc=item.document_id?requireDoc(byId,item.document_id):null;if(!doc&&!contextAllowed)fail('Chybí ID listiny');const href=safeHref(item.href);if(doc&&item.link_kind==='pdf'&&path(href)!==doc.url)fail('Neshodný odkaz listiny');return {...item,doc,href};};
 const branches=dockets.map(r=>{const x=groups.find(g=>g.docket_id===r.id);if(!exactSet(r.case_ids??[],x.case_ids??[]))fail('Neshoda kanonického členství větve');for(const id of [...(r.godot_document_ids??[]),...(r.slalom_document_ids??[])])requireDoc(byId,id);return {...r,archive:x.external_archive_url?safeHref(x.external_archive_url):null,groups:checkGroups(x.groups,x.counts,{incoming:'incoming',outgoing:'outgoing'}).map(g=>({...g,items:g.items.map(i=>checkItem(i))})),links:[...(r.links??[]),...(r.media_links??[])].map(l=>({...l,href:safeHref(l.href)}))};});
 return {branches,nszGroups:checkGroups(nsz.groups,nsz.counts,{incoming_nsz:'incoming',outgoing_to_nsz:'outgoing',historical_archive:'archival'}).map(g=>({...g,items:g.items.map(i=>checkItem(i,true))}))};
}
export function godotRows(markup,docs,Parser=globalThis.DOMParser){
 const byId=docsById(docs), parsed=new Parser().parseFromString(markup,'text/html');
 const tables=parsed.querySelectorAll('table.state-love-table');if(tables.length!==1)fail('Godot: nepodařilo se určit původní tabulku');
 const table=tables[0]; const base=safeHref(parsed.querySelector('base[href]')?.getAttribute('href')||PREFIX,ORIGIN+PATHS.godot);
 if(new URL(base).origin!==ORIGIN)fail('Nepovolená báze Godotu');
 const registryPdfs=new Set(docs.filter(x=>x.url).map(x=>x.url));
 const rows=[...table.querySelectorAll('tr[data-state-love-id]')];if(!rows.length||rows.length>10000)fail('Neúplný Godot');
 const results=unique(rows.map(tr=>{const id=tr.getAttribute('data-state-love-id'),doc=requireDoc(byId,id),cells=[...tr.querySelectorAll('td')];if(cells.length!==7)fail('Změněná tabulka Godot');return {id,doc,cells:cells.map(td=>({text:td.textContent.trim(),links:[...td.querySelectorAll('a[href]')].map(a=>{const href=safeHref(a.getAttribute('href'),base);if(/\.pdf$/i.test(new URL(href).pathname)&&!registryPdfs.has(path(href)))fail('PDF Godot mimo registr');return {href,label:a.textContent.trim()};})}))};}),r=>r.id);
 const eligible=docs.filter(d=>d.submissionSide==='incoming_from_state_or_public_institution'&&(d.verifiedIssueDate&&d.dateContext?.date?d.dateContext.date:d.date)>='2026-05-01'&&['state_record','official_response','court_order'].includes(d.kind));
 const counts=Object.fromEntries(['state_record','official_response','court_order'].map(k=>[k,eligible.filter(d=>d.kind===k).length]));
 const complete=exactSet(results.map(r=>r.id),eligible.map(d=>d.id));
 return Object.assign(results,{registryIncoming:eligible.length,registryCounts:counts,complete});

}
async function read(path,format='json',versioned=false){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),10000);
 try{const r=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:ctrl.signal});if(!r.ok||!(format==='json'?/^application\/json\b/i:/^text\/(?:plain|html)\b/i).test(r.headers.get('content-type')||''))fail('Zdroj není dostupný');const v=await r.text();if(v.length>8_000_000)fail('Příliš velká projekce');const data=format==='json'?JSON.parse(v):v;if(!versioned)return data;const version=r.headers.get('x-cannainsider-version');if(!VERSION.test(version||''))fail('Chybí ověřená verze zdroje');return {data,version};}finally{clearTimeout(timer);}
}
async function readAudited(path){
 const expected=AUDITED_EDITION[path];if(!expected)throw new ProjectionCompletenessUnverified();
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),10000);
 try{
  const r=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:ctrl.signal});const version=r.headers.get('x-cannainsider-version');
  if(!r.ok||!/^application\/json\b/i.test(r.headers.get('content-type')||'')||!VERSION.test(version||''))throw new ProjectionCompletenessUnverified();
  const contentLength=r.headers.get('content-length');if(contentLength!==null&&Number(contentLength)>expected.size)throw new ProjectionCompletenessUnverified();
  const reader=r.body.getReader(),bytes=new Uint8Array(expected.size);let size=0;
  try{for(;;){const {done,value}=await reader.read();if(done)break;if(size+value.byteLength>expected.size)throw new ProjectionCompletenessUnverified();bytes.set(value,size);size+=value.byteLength;}}finally{await reader.cancel().catch(()=>{});}
  if(size!==expected.size)throw new ProjectionCompletenessUnverified();
  return {version,data:await auditedEditionJSON(path,bytes)};
 }finally{clearTimeout(timer);}
}
export async function acquireThematic(mode,docs){
 if(!docs.length)fail('Registr není ověřen');
 if(mode==='slalom'){const [source,original]=await Promise.all([read(PATHS.slalom,'json',true),read(PATHS.godot,'text',true)]);if(source.version!==original.version)fail('Slalom a původní přehled mají rozdílné verze');return slalomRows(source.data,docs,parseSlalomIndex(original.data));}
 if(mode==='godot')return godotRows(await read(PATHS.godot,'text'),docs);
 if(mode==='courts'){
  const [active,court,nsz]=await Promise.all([PATHS.courts,PATHS.index,PATHS.nsz].map(readAudited));
  if(active.version!==court.version||active.version!==nsz.version)throw new ProjectionCompletenessUnverified();
  const result=checkedCourtRows(active.data,court.data,nsz.data,docs);
  const courtItems=result.branches.flatMap(b=>b.groups.flatMap(g=>g.items)),nszItems=result.nszGroups.flatMap(g=>g.items);
  if(result.branches.length!==13||courtItems.length!==647||new Set(courtItems.map(i=>i.document_id)).size!==215||nszItems.length!==39||nszItems.filter(i=>i.doc).length!==35||nszItems.filter(i=>!i.doc).length!==4)throw new ProjectionCompletenessUnverified();
  return {...result,archivalEdition:true,registryCount:docs.length};
 }
 fail('Neznámý pohled');
}
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const a=(href,label)=>`<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(label||href)}</a>`;
const card=(d,label)=>`<button type="button" class="doc-title" data-doc="${esc(d.id)}">${esc(label||d.title)}</button>`;
const table=(heads,rows)=>`<div class="table-scroll"><table class="table projection-table"><thead><tr>${heads.map(x=>`<th scope="col">${esc(x)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
export function renderThematic(mode,data){
 if(mode==='slalom')return `<p>${data.length} řádků podle adresátů; ${new Set(data.map(r=>r.document_id)).size} různých listin. Jedna listina může mít více adresátů. Datum je datum listiny, nikoli datum zveřejnění ani doklad o odeslání.</p><p>${Number.isSafeInteger(data.pendingCount)?`Čekající záznamy mimo přehled podle zdroje: ${data.pendingCount}. Důvody tato projekce nerozlišuje.`:'Zdroj neuvádí počet nezařazených záznamů; úplnost všech podání nelze potvrdit.'} Role přebíráme ze zdroje: Hlavní adresát · Na vědomí · Současně · Prostřednictvím.</p>`+table(['Č.','Datum listiny','Adresát / role','Značka','Podání / zdroj'],data.map(r=>`<tr data-projection-id="${esc(r.id)}"><td>${esc(r.number)}</td><td>${esc(r.date||'Neuvedeno')}</td><td>${esc(r.recipient_cs||r.recipient_id)}<br><small>${esc(roleLabels[r.role])}</small></td><td>${esc(r.reference)}</td><td>${card(r.doc,r.subject_cs)}<br>${a(r.url,'Veřejné PDF')}</td></tr>`));
 if(mode==='godot')return `<p>${data.length} řádků načtené Godot chronologie; ${data.complete?'odpovídají ověřenému veřejnému registru.':'úplnost vůči živému registru není potvrzena.'} Přímé zdrojové odkazy zachovány. Kontext a odkazy nepředstavují novou procesní relaci.</p>${data.registryCounts?`<p>Živý registr: ${data.registryIncoming} příchozích listin od 1. 5. 2026 (${data.registryCounts.state_record} státních záznamů, ${data.registryCounts.official_response} úředních odpovědí, ${data.registryCounts.court_order} soudních rozhodnutí); jde o evidované listiny, ne počet rozhodnutí.</p>`:''}`+table(['Č.','Dne','Orgán','č. j./sp. zn.','Co se stalo','Na co orgán reaguje','Námitka / opravný prostředek'],data.map(r=>`<tr data-projection-id="${esc(r.id)}">${r.cells.map((c,i)=>`<td>${esc(c.text)}${i===1&&r.doc.dateContext?'<br><small>'+esc(r.doc.dateContext.label+': '+r.doc.dateContext.date+(r.doc.verifiedIssueDate?' · Datum předlohy: '+r.doc.verifiedIssueDate:'')+' · '+r.doc.dateContext.note)+'</small>':''}${i===4?'<br>'+card(r.doc,'Detail listiny'):''}${c.links.map(l=>'<br>'+a(l.href,l.label)).join('')}</td>`).join('')}</tr>`));
 const rows=g=>g.items.map(i=>`<li data-membership="${esc(i.document_id||i.archive_reference_id||'context')}">${esc(i.date||'Neuvedeno')} · ${esc(i.reference||'Bez značky')} ${i.doc?card(i.doc,i.title_cs||i.doc.title):'<strong>Historický kontext bez ID:</strong> '+esc(i.title_cs)} · ${a(i.href,i.link_kind==='pdf'?'Veřejné PDF':'Původní veřejný odkaz')}</li>`).join('');
 return (data.archivalEdition?`<p><strong>Ověřené archivní vydání: 13 soudních větví, 647 členství (215 různých listin), 39 položek NSZ.</strong> Živý registr při posledním načtení obsahoval ${data.registryCount} záznamů. Archivní členství zahrnují i institucionální souvislosti; nejde o počet aktivních řízení ani o úplnost dnešních spisů. Novější listiny hledej ve Všech listinách a kartách kauz.</p>`:`<p>${data.branches.length} soudních větví z nezávisle ověřeného přehledu. Členství neprokazuje procesní roli.</p>`)+data.branches.map(r=>`<article class="read-card" data-docket-id="${esc(r.id)}"><h2>${esc(r.reference)}</h2><p>${esc(r.court_cs)}</p><h3>Meritum</h3><p>${esc(r.merit_cs)}</p><h3>Opravné prostředky</h3><p>${esc(r.remedy_cs)}</p><h3>Vyšší instance</h3><p>${esc(r.supreme_cs)}</p><h3>Média a další kontext</h3><p>${esc(r.media_cs)}</p><ul>${r.links.map(l=>`<li>${a(l.href,l.label_cs)}</li>`).join('')}${r.archive?`<li>${a(r.archive,'Původní archiv kauzy')}</li>`:''}</ul>${r.groups.map(g=>`<details data-group="${esc(g.id)}"><summary>${esc(g.label_cs)} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`).join('')+`<article class="read-card"><h2>Předžalobní chronologie NSZ – archiv</h2>${data.archivalEdition?'<p>39 položek, z toho 35 veřejných listin a 4 historické kontextové odkazy bez ID listiny.</p>':''}${data.nszGroups.map(g=>`<details data-nsz-group="${esc(g.id)}"><summary>${esc(g.title_cs)} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`;
}
