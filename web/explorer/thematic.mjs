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
const slalomKey=r=>JSON.stringify([r.id,r.document_id,r.recipient_id,r.date,path(r.pdf),r.role]);
const htmlSlalomRoles=new Map(Object.entries(roleLabels).map(([role,label])=>[label,role]));
// Compare the authorized JSON projection with the separately served original
// public table, including the publisher's role markup. Primary addresses
// have no role label in the original Czech table; every other role is explicit.
export function parseSlalomIndex(markup,Parser=globalThis.DOMParser){
 const parsed=new Parser().parseFromString(markup,'text/html'), tables=[...parsed.querySelectorAll('table')].filter(t=>t.querySelector('tr[data-slalom-id]'));
 if(tables.length!==1)fail('Chybí původní Slalom');const base=safeHref(parsed.querySelector('base[href]')?.getAttribute('href')||PREFIX,ORIGIN+PATHS.godot);if(new URL(base).origin!==ORIGIN)fail('Nepovolená báze');
 return unique(array([...tables[0].querySelectorAll('tr[data-slalom-id]')]),tr=>tr.getAttribute('data-slalom-id')).map(tr=>{
  const links=[...tr.querySelectorAll('a[href]')];if(links.length!==1)fail('Neočekávaný původní řádek Slalomu');
  const cells=[...tr.querySelectorAll('td')], tags=[...tr.querySelectorAll('.slalom-role')];
  if(cells.length!==5||tags.length>1||(tags.length===1&&cells[2].querySelector('small.slalom-role')!==tags[0]))fail('Neplatné označení role v původním Slalomu');
  const role=tags.length?htmlSlalomRoles.get(tags[0].textContent.trim()):'primary';
  const declared=tr.getAttribute('data-recipient-role');
  if(!role||(declared!==null&&declared!==role))fail('Neznámá či rozporná role v původním Slalomu');
  return {id:tr.getAttribute('data-slalom-id'),document_id:tr.getAttribute('data-document-id'),recipient_id:tr.getAttribute('data-recipient-id'),date:tr.getAttribute('data-filing-date'),pdf:safeHref(links[0].getAttribute('href'),base),role};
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
// Reviewed historical sources not present as canonical public.html. Scope is
// the exact record and same-site /listiny/<that record ID>.html destination.
const legacyGodotPrimary=new Set([
  "doc-cz-cssz-2026-06-05-30000-03006091-26",
  "doc-cz-cssz-2026-06-16-cj-00002-2026",
  "doc-cz-exe-lib-2026-05-06-131-ex-8674-15-127",
  "doc-cz-exe-lib-2026-06-22-131-ex-8674-15-143",
  "doc-cz-exe-plz-2026-06-10-134-ex-07180-19-509",
  "doc-cz-kpr-2026-05-19-kpr-4093-2026",
  "doc-cz-ks-brn-2026-05-20-fj-61061-2026-ksbr",
  "doc-cz-ks-brn-2026-05-21-fj-61072-2026-ksbr",
  "doc-cz-ks-brn-2026-05-22-fj-61060-2026-ksbr",
  "doc-cz-ks-ost-2026-07-13-fj-68842-2026-ksos",
  "doc-cz-ms-pha-2026-05-07-18-a-17-2026-15",
  "doc-cz-ms-pha-2026-06-23-18-a-23-2026-25",
  "doc-cz-ms-pha-2026-07-09-8-ad-9-2026-22",
  "doc-cz-nss-2026-09-04-6-as-207-2026-13",
  "doc-cz-nss-2026-09-22-6-as-207-2026-26",
  "doc-cz-os-pha4-2026-07-07-10-c-69-2026-14",
  "doc-cz-os-pha4-2026-07-14-10-c-69-2026-49",
  "doc-cz-osz-olo-2026-05-12-sin-22-2025-95",
  "doc-eu-omb-2026-09-28-complaint-form-required",
]);
const legacyGodotRemedy=new Set([
 'doc-cz-dd-2026-10-21-os-prostejov-doplneni-bezplatne-obhajoby',
 'doc-cz-dd-2026-10-24-cak-doplneni-zadosti-urceni-advokata'
]);
const beforeTypes=new Set(['reakce_na','odpoved_na','reaction_to','reacts_to','resolves']);
const remedyTypes=new Set(['reakce_na','reaction_to','reacts_to','odpoved_na']);
const hasRelation=(doc,types,target)=>doc.registerLinks?.some(r=>types.has(r.type)&&r.target===target);
function godotLocation(href){
 const u=new URL(href);
 if(![ORIGIN,'https://www.cannainsider.eu'].includes(u.origin)||u.search)fail('Odkaz Godot není přesná veřejná cesta');
 return {pathname:path(href),fragment:u.hash};
}
function primaryGodot(doc,link){
 const {pathname,fragment}=godotLocation(link.href);
 if(fragment)return doc.id==='doc-cz-pcr-krpo-2026-10-30-krpm-145410-2'
   && pathname===doc.html&&pathname==='/listiny/2026-11-02-evidence-krpm.html'&&fragment==='#okte-originaly'?'context':null;
 const expected=doc.url||doc.html||(legacyGodotPrimary.has(doc.id)?'/listiny/'+doc.id+'.html':null);
 return pathname===expected?'source':null;
}
function relatedGodot(doc,link,targets,remedy){
 const {pathname,fragment}=godotLocation(link.href);
 if(fragment)return false;
 return (targets.get(pathname)??[]).some(target=>target.id!==doc.id&&(
  remedy?hasRelation(target,remedyTypes,doc.id):
  hasRelation(doc,beforeTypes,target.id)||hasRelation(target,new Set(['podani_na_ktere_organ_reaguje']),doc.id)));
}
export function godotRows(markup,docs,Parser=globalThis.DOMParser){
 const byId=docsById(docs), parsed=new Parser().parseFromString(markup,'text/html');
 const tables=parsed.querySelectorAll('table.state-love-table');if(tables.length!==1)fail('Godot: nepodařilo se určit původní tabulku');
 const table=tables[0]; const base=safeHref(parsed.querySelector('base[href]')?.getAttribute('href')||PREFIX,ORIGIN+PATHS.godot);
 if(new URL(base).origin!==ORIGIN)fail('Nepovolená báze Godotu');
 const targets=new Map();
 for(const d of docs)for(const route of new Set([d.url,d.html,!d.url&&!d.html&&legacyGodotRemedy.has(d.id)?'/listiny/'+d.id+'.html':null])){
  if(route){if(!targets.has(route))targets.set(route,[]);targets.get(route).push(d);}
 }
 const rows=[...table.querySelectorAll('tr[data-state-love-id]')];if(!rows.length||rows.length>10000)fail('Neúplný Godot');
 const results=unique(rows.map(tr=>{
  const id=tr.getAttribute('data-state-love-id'),doc=requireDoc(byId,id),cells=[...tr.querySelectorAll('td')];
  if(cells.length!==7)fail('Změněná tabulka Godot');
  const view=cells.map(td=>({text:td.textContent.trim(),links:[...td.querySelectorAll('a[href]')].map(a=>({href:safeHref(a.getAttribute('href'),base),label:a.textContent.trim()}))}));
  if(view.slice(0,4).some(cell=>cell.links.length))fail('Odkaz v neočekávaném sloupci Godot');
  const primary=view[4].links.map(l=>primaryGodot(doc,l));
  const hasSource=Boolean(doc.url||doc.html||legacyGodotPrimary.has(id));
  if(primary.includes(null)||primary.filter(x=>x==='source').length!==Number(hasSource)||primary.filter(x=>x==='context').length>1)
    fail('Primární odkaz Godot neodpovídá listině');
  for(const [index,remedy] of [[5,false],[6,true]])
    if(view[index].links.some(l=>!relatedGodot(doc,l,targets,remedy)))fail('Související odkaz Godot neodpovídá doložené vazbě');
  // The archival HTML predates this already recorded canonical relation.
  // Show the exact cited target only here, never mint a registry edge.
  for(const rel of doc.registerLinks??[])if(rel.type==='reacts_to'){
   const target=byId.get(rel.target),route=target?.url||target?.html;
   if(route&&!view[5].links.some(l=>[target.url,target.html].includes(path(l.href))))
     view[5].links.push({href:ORIGIN+route,label:'Zdroj evidované vazby'});
  }
  return {id,doc,cells:view};
 }),r=>r.id);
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
// The complete archive is a direction-filtered view of the same validated
// canonical registry. It has no date cutoff, recipient inference or new store.
export function archiveDocs(mode,docs){
 const side=mode==='godot'?'incoming_from_state_or_public_institution':mode==='slalom'?'outgoing_from_user_or_alliance':null;
 if(!side)fail('Neznámý archiv');
 return docs.filter(d=>d.submissionSide===side).sort((a,b)=>(b.timelineDate||b.date||'').localeCompare(a.timelineDate||a.date||'')||a.id.localeCompare(b.id));
}
function withArchive(mode,docs,secondary){
 const archive=archiveDocs(mode,docs),ids=new Set(archive.map(d=>d.id));
 if(secondary.some(r=>!ids.has(mode==='slalom'?r.document_id:r.id)))fail('Směr listiny v tematickém přehledu nesouhlasí s registrem');
 Object.defineProperty(secondary,'archive',{value:archive});return secondary;
}
export async function acquireThematic(mode,docs){
 if(!docs.length)fail('Registr není ověřen');
 if(mode==='slalom'){const [source,original]=await Promise.all([read(PATHS.slalom,'json',true),read(PATHS.godot,'text',true)]);if(source.version!==original.version||(docs.sourceVersion&&source.version!==docs.sourceVersion))fail('Slalom, původní přehled či registr mají rozdílné verze');return withArchive(mode,docs,slalomRows(source.data,docs,parseSlalomIndex(original.data)));}
 if(mode==='godot'){
  const source=await read(PATHS.godot,'text',true);
  if(docs.sourceVersion&&source.version!==docs.sourceVersion)fail('Godot a registr mají rozdílné verze');
  return withArchive(mode,docs,godotRows(source.data,docs));
 }
 if(mode==='courts'){
  const [active,court,nsz]=await Promise.all([PATHS.courts,PATHS.index,PATHS.nsz].map(readAudited));
  if(active.version!==court.version||active.version!==nsz.version||(docs.sourceVersion&&active.version!==docs.sourceVersion))throw new ProjectionCompletenessUnverified();
  const result=checkedCourtRows(active.data,court.data,nsz.data,docs);
  const courtItems=result.branches.flatMap(b=>b.groups.flatMap(g=>g.items)),nszItems=result.nszGroups.flatMap(g=>g.items);
  if(result.branches.length!==13||courtItems.length!==647||new Set(courtItems.map(i=>i.document_id)).size!==215||nszItems.length!==39||nszItems.filter(i=>i.doc).length!==35||nszItems.filter(i=>!i.doc).length!==4)throw new ProjectionCompletenessUnverified();
  return {...result,archivalEdition:true,registryCount:docs.length,courtTableContract:active.data.table_contract,nszProvenance:{cs:nsz.data.provenance_note_cs,en:nsz.data.provenance_note_en},canonicalDocs:docs};
 }
 fail('Neznámý pohled');
}
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const a=(href,label)=>`<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(label||href)}</a>`;
const card=(d,label)=>`<button type="button" class="doc-title" data-doc="${esc(d.id)}">${esc(label||d.title)}</button>`;
const table=(heads,rows)=>`<div class="table-scroll"><table class="table projection-table"><thead><tr>${heads.map(x=>`<th scope="col">${esc(x)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const archiveKinds=Object.freeze({state_record:'Úřední listina',official_response:'Úřední odpověď',court_order:'Soudní listina',state_record_attachment:'Příloha úřední listiny',user_submission:'Podání',appeal:'Opravný prostředek',alliance_submission:'Podání aliance',user_submission_attachment:'Příloha podání',author_analysis:'Autorská analýza'});
const archiveKindsEn=Object.freeze({state_record:'Official record',official_response:'Official response',court_order:'Court document',state_record_attachment:'Official record attachment',user_submission:'Submission',appeal:'Remedy / appeal',alliance_submission:'Alliance submission',user_submission_attachment:'Submission attachment',author_analysis:'Author analysis'});
const uiLang=()=>globalThis.location?.search&&new URLSearchParams(globalThis.location.search).get('lang')==='en'?'en':'cs';
export function renderCanonicalArchive(mode,docs,secondary=null,language=uiLang()){
 const en=language==='en',t=(cs,enText)=>en?enText:cs;
 const archive=archiveDocs(mode,docs),qualified=secondary===null?null:new Set(secondary.map(r=>mode==='slalom'?r.document_id:r.id));
 const label=mode==='slalom'?t('Listiny Dušana a aliance','Dušan and alliance records'):t('Listiny veřejných orgánů','Public authority records');
 function status(d){
  if(qualified===null)return t('Tematický přehled nedostupný – příslušnost neověřena','Specialized view unavailable – membership unverified');
  if(qualified.has(d.id))return mode==='slalom'?t('Adresát v ověřeném Slalomu','Addressee in verified Slalom'):t('V Godotu','In Godot');
  if(d.kind.endsWith('_attachment'))return t('Příloha mimo tematický přehled','Attachment outside specialized view');
  if(!d.url)return t('Bez ověřeného veřejného PDF','No verified public PDF');
  return mode==='slalom'?t('Mimo ověřený Slalom – role adresáta v této projekci nedoložena','Outside verified Slalom – addressee role not evidenced in this view'):t('Mimo tematický přehled Godot','Outside Godot specialized view');
 }
 function date(d){
  const bits=[];
  if(d.dateContext){if(d.verifiedIssueDate)bits.push(esc(t('Datum předlohy: ','Source document date: ')+d.verifiedIssueDate));bits.push('<span lang="cs">'+esc(d.dateContext.label+': '+d.dateContext.date+' · '+d.dateContext.note)+'</span>');}
  else {bits.push(esc(d.date?t('Datum listiny: ','Document date: ')+d.date:t('Datum listiny nedoloženo','Document date unverified')));if(d.timelineDate&&d.timelineDate!==d.date)bits.push(esc(t('Kontextové datum: ','Context date: ')+d.timelineDate));}
  if(d.receivedDate)bits.push(esc(t('Doručení: ','Receipt date: ')+d.receivedDate));
  if(d.publicationVerification)bits.push('<time datetime="'+esc(d.publicationVerification.at)+'">'+esc(t('Zveřejnění ověřeno: ','Publication verified: ')+d.publicationVerification.date)+'</time>');
  else bits.push(esc(t('Datum ověření zveřejnění nedoloženo','Publication verification date unrecorded')));
  return bits.join('<br>');
 }
 const rows=archive.map(d=>`<tr data-archive-id="${esc(d.id)}"><td>${date(d)}</td><td>${esc((en?archiveKindsEn:archiveKinds)[d.kind]||d.kind)}</td><td>${esc(d.institutionNames?.[0]||d.agency||d.institutionId||t('Neuvedeno','Not recorded'))}</td><td>${card(d,en?(d.titleEn||d.title):d.title)}<br><small>${esc(d.reference||t('Značka nedoložena','Reference unrecorded'))}</small>${d.url?'<br>'+a(d.url,t('Veřejné PDF','Public PDF')):d.html?'<br>'+a(d.html,t('Veřejný záznam HTML','Public HTML record')):'<br>'+esc(t('Bez ověřeného veřejného odkazu','No verified public link'))}</td><td>${esc(status(d))}</td></tr>`);
 return `<section class="sourcebox"><h2>${label} – ${archive.length} ${t('různých listin','unique records')}</h2><p>${t('Celý dosud evidovaný veřejný registr pro tento směr, bez časového omezení a bez opakování listin podle adresátů. Počet není počet podání, rozhodnutí ani dokladů doručení. Evidovaná instituce sama nedokládá roli adresáta.','Complete recorded public registry for this direction, without a date cutoff or duplicate addressee rows. Counts are not filings, decisions or proofs of delivery. The recorded institution alone does not establish an addressee role.')}</p>${qualified===null?'<p role="status">'+t('Specializovaný přehled nyní nelze ověřit. Úplný zdrojový archiv zůstává dostupný.','The specialized view cannot be verified now. The complete source archive remains available.')+'</p>':`<p>${qualified.size} ${t('listin ve specializovaném přehledu','records in the specialized view')} · ${archive.length-qualified.size} ${t('mimo něj.','outside it.')}</p>`}<details><summary>${t('Otevřít úplný archiv','Open complete archive')} (${archive.length} ${t('listin','records')})</summary>${table([t('Data','Dates'),t('Druh','Type'),t('Evidovaná instituce','Recorded institution'),t('Listina / značka','Record / reference'),t('Stav tematického přehledu','Specialized view status')],rows)}</details></section>`;
}
// Source-reviewed pilot event declarations, 2026-12-23. No registry or membership mutation.
// Receipt identity (not erroneous duplicate source alias C23SEP) binds exact PDF.
// Compact immutable source table. Reconstruct the same typed proof objects;
// exact document ID, URL and SHA remain in each proof after decoding.
const pilotDocIds=["cz-ms-pha-2026-10-12-18-a-17-2026-215","cz-ncoz-2026-05-20-ncoz-4346-2-cj-2026-410012","cz-dd-2026-07-12-slalom-28","cz-dd-2026-07-14-slalom-21","cz-dd-2026-07-15-slalom-23","cz-dd-2026-07-19-slalom-25","cs-dd-2026-08-02-slalom-augsep-036","cs-dd-2026-08-25-slalom-augsep-035","cs-dd-2026-09-02-slalom-augsep-037","cs-dd-2026-09-08-slalom-augsep-044","cs-dd-2026-09-21-slalom-augsep-032","cz-ms-pha-2026-09-23-18-a-17-2026-182","cz-ms-pha-2026-09-30-18-a-17-2026-186","cz-dd-2026-10-01-ms-pha-18-a-17-procesni-vyjadreni","cz-dd-2026-10-04-ncoz-ms-pha-18-a-17-reakce","cz-dd-2026-10-06-ms-praha-18a17-18a23-dukazni-doplneni","cz-2026-11-06-ms-praha-18-a-17-23-2026-sdeleni-poplatky","cz-dd-2026-10-30-kasacni-ncoz-pp-18a17","cz-ms-pha-2026-11-04-18-a-17-2026-252","cz-2026-11-29-selected-ms-18a17-275","cz-ms-pha-2026-10-12-18-a-23-2026-209","cz-ms-pha-2026-06-23-18-a-23-2026-25","cz-dd-2026-07-12-slalom-29","cz-dd-2026-07-14-slalom-20","cz-dd-2026-07-15-slalom-22","cz-dd-2026-07-19-slalom-24","cz-dd-2026-08-10-reakce-18-a-23-2026","cz-ms-pha-2026-08-10-18-a-23-2026-130","cz-ms-pha-2026-08-10-18-a-23-2026-131","cz-dd-2026-08-19-doplneni-18-a-23-2026","cz-msp-2026-08-27-msp-19-2026-odka-roz-26","cs-dd-2026-09-08-slalom-augsep-042","cs-dd-2026-09-18-slalom-augsep-045","cz-ms-pha-2026-09-23-18-a-23-2026-182","cs-dd-2026-09-26-slalom-augsep-030","cz-dd-2026-10-01-ms-pha-msp-18-a-23-uocr-dukaz","cz-dd-2026-10-30-kasacni-msp-18a23","cz-2026-11-29-selected-ms-18a23-304"].map(x=>'doc-'+x);
const pilotSources=[[0,"report-04082026-010/129-ms-praha-18-a-17-2026-215-2026-10-12-original.pdf","8bc15e193ca6830083ec0efbc67768cfa6edb0775176174080fa5c446d8f1f1e"],[11,"report-04082026-010/99-ms-praha-18-a-17-2026-182-2026-09-23-verejna-kopie.pdf","2085119e5777d76e52c0cd15ff2575a5d3d15742ecf61ecf30b2e31416693ccb"],[12,"report-04082026-010/107-ms-praha-18-a-17-2026-186-2026-09-30.pdf","d591903661ba745139256798798a7e0ba518647fcca2ef70abca9b95b1d98bcd"],[16,"2026-11-06/2026-11-06-ms-praha-18-a-17-23-2026-sdeleni-poplatky.pdf","6a5bf8c33fd988124331e6ce0c8727cae88f3b31b8d5b4b385186bf9c1d6a863"],[17,"originaly-2026-11-02/2026-10-30-kasacni-stiznost-ncoz-18a17.pdf","e6050ee05a6e778316b650e99c922b9bd3bf93c445844624c05f5bab42a4889a"],[18,"2026-11-04/ms-pha-2026-11-04-18-a-17-2026-252-verejna-kopie.pdf","cdb340a06469f0cea10ab58271138cf703ecc717ee4299e6279ab92f0cc2b237"],[19,"2026-11-05/ms-18a17-275-original.pdf","08de124e5ed84c0211fee94825bb957f4e6733d7e96c03337226618e92b8972e"],[20,"report-04082026-010/130-ms-praha-18-a-23-2026-209-2026-10-12-original.pdf","656a384e9ab8b3e83784b9514949c3a3bc9cdeba47bc5e0871a098fda453fad1"],[26,"report-04082026-010/21-dvorak-reakce-ms-praha-18-a-23-2026-2026-08-10.pdf","a1c57fbbf3a019025ae9ef7a3f3fc6634da7661256037e20d2366cffff703a2f"],[27,"report-04082026-010/19-ms-praha-18-a-23-2026-130-2026-08-10.pdf","14378acb39125419cc604acd6d9f0e4a1be1a9c872c88de909c627699c61e159"],[28,"report-04082026-010/20-ms-praha-18-a-23-2026-131-2026-08-10.pdf","15c2ec9cbc085a39008a07bf55f8c714f20681bd8637d85fc99c02fc7f3af246"],[33,"report-04082026-010/98-ms-praha-18-a-23-2026-182-2026-09-23-verejna-kopie.pdf","2eb40c5f492b077e32159876112fe26411b75b1604805fd20b503fc8f11c6dea"],[36,"originaly-2026-11-02/2026-10-30-kasacni-stiznost-msp-18a23.pdf","6dd8a3d4902eed49b1b20da14282fbc994e14685dcdaebf9c140cd6a6de69586"],[37,"2026-11-05/ms-18a23-304-original.pdf","70d0e408ff94a37a1c2154b662fe42c041832213d1559f3e3a7468b5c99c541b"]];
const [pilotDateKinds,pilotTypes,pilotDirections,pilotRoles,pilotSourceTypes,pilotStatuses]=[["document_date","authority_reported_date","dispatch_date","received_date"],["initiating_filing","supplement","procedural_notice","response","submission","decision","context","remedy"],["outgoing","incoming"],["procedural_step","evidence_context"],["official_recounting","original_public_copy","party_statement"],["verified_reported_event","verified_primary_source"]];
const pilotRows=[["case-cz-ms-praha-18a17-2026","18 A 17/2026",[["05-01",0,0,0,0,"Zásahová žaloba ze dne 1. 5.; soud ji rekapituluje. Datum jejího doručení zatím nedoloženo; veřejný originál žaloby v tomto průchodu nenalezen.",-1,0,1,"2",0,0,-1],["05-02",1,1,0,0,"Doplnění důkazních návrhů.",-1,0,2,"3",0,0,-1],["05-07",1,2,1,0,"Výzva k vyjasnění předmětu žaloby. Registr má stejného dne výzvu s odlišným názvem (soudní poplatek); nezaměňovat.",-1,0,2,"4",0,0,-1],["05-08",1,1,0,0,"Upřesnění předmětu žaloby.",-1,0,2,"5",0,0,-1],["05-15",1,1,0,0,"Doplnění tvrzení a důkazních návrhů.",-1,0,2,"6",0,0,-1],["05-20",0,3,1,0,"Vyjádření NCOZ; později předáno soudem. Nejde o datum doručení žalobci.",-1,0,3,"7",0,0,1],["05-27",1,1,0,0,"Doplnění žaloby s odkazem na sdělení NCOZ z 22. 5.",-1,0,3,"8",0,0,-1],["06-02",1,1,0,0,"Doplnění s vyřízením stížnosti NCOZ z 1. 6.",-1,0,3,"9",0,0,-1],["06-04",1,1,0,0,"Zúžení rozsahu žaloby; důležité pro oddělení historických podkladů od procesního předmětu.",-1,0,3,"10",0,0,-1],["07-12",1,1,0,0,"Doplnění naléhavosti; kandidáta potvrdit z primárního PDF.",-1,0,4,"12",0,0,2],["07-14",1,1,0,0,"Doplnění s předžalobní výzvou NSZ; kandidát k ověření primárního dokumentu.",-1,0,4,"13",0,0,3],["07-15",1,1,0,0,"Doplnění s rozhodnutím MV a žádostí o urychlení; kandidát k ověření.",-1,0,4,"14",0,0,4],["07-20",2,1,0,0,"Další doplnění podle soudu. Kandidát v registru má datum listiny 19. 7.; nesloučit tato data ani ID bez důkazu.",-1,0,4,"15",0,0,5],["08-02",1,1,0,0,"Důkazní doplnění; kandidát k ověření.",-1,0,4,"16",0,0,6],["08-25",1,1,0,0,"Doplnění žaloby a důkazních návrhů.",-1,0,4,"17",0,0,7],["09-02",1,1,0,0,"Doplnění s argumentací k policejnímu přezkumu.",-1,0,4,"18",0,0,8],["09-08",1,1,0,0,"Doplnění s vyrozuměním GIBS.",-1,0,4,"19",0,0,9],["09-21",2,4,0,0,"Návrh na určení lhůty k vydání rozhodnutí.",-1,0,4,"20",0,0,10],["09-23",0,3,1,0,"Sdělení soudu navazující na návrh k určení lhůty.",11,1,1,"text přípisu",1,1,-1],["09-30",0,2,1,0,"Soud předává žalobci vyjádření žalované; samostatná veřejná kopie ověřena.",12,2,1,"text přípisu",1,1,-1],["10-01",1,3,0,0,"Procesní vyjádření k lhůtě a vyjádření NCOZ.",-1,0,4,"21",0,0,13],["10-04",1,3,0,0,"Reakce na přípis soudu; odlišit adresáta NCOZ a soudu na vědomí.",-1,0,4,"22–23",0,0,14],["10-06",1,1,0,0,"Společné důkazní doplnění ve dvou řízeních, sdílené jedno ID.",-1,0,5,"24",0,0,15],["10-12",0,5,1,0,"Usnesení soudu: odmítnutí žaloby; o věci nerozhodnuto meritorně, nikoli výsledek pozdější kasační stížnosti.",0,0,1,"výrok I",1,1,-1],["10-20",3,6,1,1,"Autor ve sdělení z 6. 11. uvádí doručení obou usnesení 20. 10.; bez samostatné doručenky nepotvrzovat včasnost.",-1,3,1,"II",2,0,-1],["10-30",0,7,0,0,"Kasační stížnost napadá usnesení 18 A 17/2026-215; originál veřejné kopie ověřen, doručení NSS neověřeno.",17,4,1,"rozsah přezkumu",1,1,-1],["11-04",0,3,1,0,"Soud uvedl, že přijaté podání nepovažoval za kasační stížnost; autor později rozporuje. Neprezentovat jako rozhodnutí NSS, výsledek sporu nebo důkaz nepodání samostatné stížnosti.",18,5,1,"text přípisu",1,1,-1],["11-05",0,2,1,0,"Opětovná výzva soudu k účtu pro vrácení poplatku; nenahrazuje výsledek kasační stížnosti.",19,6,1,"text výzvy",1,1,-1],["11-06",0,3,0,0,"Společné sdělení o poplatcích, kasačních stížnostech a důkazech; autor uvádí podání kasačních stížností. Nejde o nezávislé potvrzení doručení či včasnosti.",16,3,1,"I–II",1,1,-1]]],["case-cz-ms-praha-18a23-2026","18 A 23/2026",[["06-15",3,0,0,0,"Doručení zásahové žaloby soudu podle usnesení. Veřejný samostatný originál žaloby v tomto průchodu nenalezen.",-1,7,1,"1",0,0,-1],["06-23",1,2,1,0,"Výzva k doplnění žaloby; registr uvádí odpovídající záznam bez veřejného PDF, založit pouze jako metadata.",-1,7,2,"3–6",0,0,21],["06-26",1,1,0,0,"Upřesnění žaloby v reakci na výzvu soudu.",-1,7,2,"7",0,0,-1],["07-12",1,1,0,0,"Doplnění naléhavosti žaloby.",-1,7,3,"11",0,0,22],["07-14",1,1,0,0,"Doplnění s předžalobní výzvou NSZ.",-1,7,4,"12",0,0,23],["07-15",1,1,0,0,"Další důkaz k naléhavosti; přesný primární kandidát vyžaduje kontrolu.",-1,7,4,"13",0,0,24],["07-20",2,1,0,0,"Další doplnění; kandidát v registru datován 19. 7., odeslání versus datum listiny nezaměňovat.",-1,7,4,"14",0,0,25],["08-10",0,3,0,0,"Sdělení žalobce k výzvám soudu ze stejného dne; zahrnuje tvrzení o platbě a podklady. Ověřená veřejná kopie, nikoli nezávislý platební doklad.",26,8,1,"název a procesní vymezení",1,1,-1],["08-10",0,2,1,0,"Soudní výzva k úhradě soudního poplatku, přesná značka a dokument ověřeny; odpověď žalobce odkazuje na tuto výzvu.",27,9,1,"výrok",1,1,-1],["08-10",0,2,1,0,"Výzva k vyjádření k rozhodnutí bez jednání; odpověď žalobce odkazuje na obě výzvy. Hodinu či skutečný sled doručení nedovozovat.",28,10,1,"text výzvy",1,1,-1],["08-19",1,1,0,0,"Další naléhavé důkazní doplnění.",-1,7,4,"16",0,0,29],["08-25",1,1,0,0,"Doplnění o stížnost ministru a nové policejní listiny.",-1,7,4,"17",0,0,-1],["08-27",1,3,1,0,"Vyjádření Ministerstva spravedlnosti jako žalovaného.",-1,7,4,"18",0,0,30],["09-08",1,1,0,0,"Doplnění o nové sdělení ministra.",-1,7,4,"19",0,0,31],["09-18",1,1,0,0,"Doplnění s podnětem EKK a důkazními souvislostmi.",-1,7,4,"20",0,0,32],["09-23",0,2,1,0,"Soud předává vyjádření žalovaného z 27.8. k možné replice. Přesná veřejná kopie ověřena, v registru chybí case_id.",33,11,1,"text přípisu",1,1,-1],["09-26",2,3,0,0,"Replika k vyjádření ministerstva.",-1,7,4,"21",0,0,34],["10-01",1,1,0,0,"Předložení stanoviska Unie obhájců ČR jako důkazu.",-1,7,5,"22",0,0,35],["10-06",1,1,0,0,"Společné doplnění ve dvou řízeních; jedno ID, dvě vazby, nikoli dva dokumenty.",-1,7,5,"23",0,0,15],["10-12",0,5,1,0,"Usnesení o odmítnutí zásahové i nečinnostní žaloby; procesní výsledek, nikoli věcné potvrzení či vyvrácení námitek.",20,7,1,"výroky I a II",1,1,-1],["10-20",3,6,1,1,"Autor uvádí doručení obou usnesení; bez samostatné doručenky nejde o nezávislé potvrzení.",-1,3,1,"II",2,0,-1],["10-30",0,7,0,0,"Kasační stížnost proti usnesení 18 A 23/2026-209; samostatný cílový soud, neprokázané doručení NSS.",36,12,1,"rozsah přezkumu",1,1,-1],["11-05",0,2,1,0,"Opětovná výzva k účtu pro vrácení poplatku; nikoliv rozhodnutí NSS.",37,13,1,"text výzvy",1,1,-1],["11-06",0,3,0,0,"Společné sdělení k oběma spisům; výslovně odkazuje na dvě oddělené kasační stížnosti a výzvy; autorovo tvrzení není potvrzení včasnosti.",16,3,1,"I–II",1,1,-1]]]];
const pilotEdgeRows=[[0,17,0,"challenges","Kasační stížnost s přesnou značkou a napadeným výrokem I/II; výsledek NSS, podání a doručení nezávisle nepotvrzeny.",[[4,1],[0,1]]],[1,36,20,"challenges","Kasační stížnost explicitně napadá usnesení 209; neztotožňovat s druhou věcí.",[[12,1],[7,1]]],[1,26,27,"responds_to","Sdělení žalobce explicitně oznamuje úhradu podle výzvy 130; ověřen je text sdělení, nikoli platební doklad.",[[8,1],[9,1]]],[1,26,28,"responds_to","Sdělení žalobce explicitně reaguje na výzvu 131 k rozhodnutí bez jednání.",[[8,1],[10,1]]],[0,19,0,"procedural_follows","Výzva k účtu výslovně odkazuje na rozhodnutí 215 a jeho výrok k poplatku; nikoliv výsledek kasační stížnosti.",[[6,1],[0,1]]],[1,37,20,"procedural_follows","Výzva k účtu výslovně odkazuje na rozhodnutí 209 a výrok k poplatku; nikoliv výsledek kasační stížnosti.",[[13,1],[7,1]]],[0,16,18,"responds_to","Autor ve sdělení 6.11. výslovně rozporuje stanovisko soudu 4.11.; nejde o rozhodnutí NSS.",[[3,1],[5,1]]],[0,16,19,"responds_to","Autor ve sdělení 6.11. výslovně reaguje na výzvu 275; nevyvozovat, že zároveň odpověděl na výzvu 304.",[[3,1],[6,1]]],[0,16,17,"refers_to","Sdělení 6.11. výslovně uvádí kasační stížnost k 215 a její podání 30.10. Jde o odkaz, nikoliv nezávislé potvrzení soudu.",[[3,1],[4,1]]],[1,16,36,"refers_to","Sdělení 6.11. výslovně uvádí kasační stížnost k 209 a její podání 30.10. Jde o odkaz, nikoliv nezávislé potvrzení soudu.",[[3,1],[12,1]]]];
function pilotProof(index,page){const [id,url,sha256]=pilotSources[index];return {document_id:pilotDocIds[id],url:'/documents/'+url,sha256,page};}
const PILOT_CASES=Object.fromEntries(pilotRows.map(([caseId,reference,records])=>[caseId,{reference,events:records.map(([date,kind,type,direction,role,statement,document,source,page,locator,sourceType,status,candidate],i)=>({
 event_id:caseId+'-event-'+String(i+1).padStart(2,'0'),date:'2026-'+date,date_kind:pilotDateKinds[kind],event_type:pilotTypes[type],direction:pilotDirections[direction],case_role:pilotRoles[role],statement,document_id:document<0?null:pilotDocIds[document],evidence:[{...pilotProof(source,page),locator,source_type:pilotSourceTypes[sourceType]}],verification_state:pilotStatuses[status],...(candidate<0?{}:{candidate_document_id:pilotDocIds[candidate]})
}))}]));
const PILOT_EDGES=pilotEdgeRows.map(([ci,source,target,type,basis,proofs],i)=>({case_id:pilotRows[ci][0],id:'PILOT-REL-'+String(i+1).padStart(2,'0'),source:pilotDocIds[source],target:pilotDocIds[target],type,basis,evidence:proofs.map(([index,page])=>({...pilotProof(index,page),locator:null})),status:'SOURCE_CONFIRMED_CANDIDATE_OWNER_REVIEW'}));

export function canonicalCaseCatalog(docs){
 const groups=new Map();for(const d of docs)for(const id of new Set(d.caseIds??[])){if(!groups.has(id))groups.set(id,[]);groups.get(id).push(d);}
 return [...groups].sort(([a],[b])=>a.localeCompare(b,'cs')).map(([id,docs])=>({id,docs}));
}
const policyDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)?d:null;
const memberDate=d=>policyDate(d.dateContext?d.verifiedIssueDate:d.date);
const proofMatches=(e,by)=>{const d=by.get(e.document_id);return !!d&&d.url===e.url&&d.publicSha===e.sha256;};
export function projectCaseChronology(caseId,docs){
 const by=new Map(docs.map(d=>[d.id,d])),members=docs.filter(d=>(d.caseIds??[]).includes(caseId));
 const pilot=PILOT_CASES[caseId],events=[],held=[];
 for(const raw of pilot?.events??[]){
  const event={...raw};if(event.evidence.every(e=>proofMatches(e,by)))events.push(event);else held.push(event.event_id);
 }
 const edges=PILOT_EDGES.filter(e=>e.case_id===caseId&&e.evidence.every(p=>proofMatches(p,by)));
 const heldEdges=PILOT_EDGES.filter(e=>e.case_id===caseId&&!edges.includes(e)).map(e=>e.id);
 const confirmedDocs=new Set(events.map(e=>e.document_id).filter(Boolean));
 const context=members.filter(d=>!confirmedDocs.has(d.id)).map(doc=>({doc,date:memberDate(doc),date_kind:memberDate(doc)?'document_date':'unknown',case_role:'unknown',verification_state:'unknown',registerLinks:(doc.registerLinks??[]).filter(r=>by.has(r.target)).map(r=>({...r,doc:by.get(r.target)}))})).sort((a,b)=>(a.date??'9999').localeCompare(b.date??'9999')||a.doc.id.localeCompare(b.doc.id));
 const chronological=[...events].sort((a,b)=>a.date.localeCompare(b.date)||a.event_id.localeCompare(b.event_id));
 const days=[];for(const e of chronological){let day=days.at(-1);if(day?.date!==e.date){day={date:e.date,events:[]};days.push(day);}day.events.push(e);}
 for (const day of days)day.orderKnown=day.events.length===1;
 const origin=pilot&&events.find(e=>e.event_type==='initiating_filing');
 const documentary=caseId==='case-cz-pcr-ku-interni-prezkum'?members.find(d=>d.id==='doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021'&&d.verifiedIssueDate==='2021-11-11'&&d.publicSha==='e48f9ef213cc03f3151cf5cf863d6a79e4d510e2d039e3d8aa5b792df7ec2c14'):null;
 return {caseId,reference:pilot?.reference??caseId,members,events,days,context,edges,held,heldEdges,documentary,origin:origin??null,origin_status:origin?'RECOUNTED_BY_AUTHORITY':'UNKNOWN',outcome:'outcome_unknown',scope:pilot?'source_reviewed_excerpt':'registry_membership_only',latest:days.at(-1)??null};
}
const dateLabels={document_date:['Datum listiny','Document date'],received_date:['Doručení podle zdroje','Receipt reported by source'],dispatch_date:['Odeslání podle zdroje','Dispatch reported by source'],authority_reported_date:['Datum kroku podle soudu','Date of step reported by court'],unknown:['Datum nedoloženo','Date unknown']};
const sourceLabels={original_public_copy:['Veřejná kopie listiny','Public copy'],official_recounting:['Rekapitulace orgánu','Authority’s account'],party_statement:['Tvrzení účastníka','Party’s statement']};
const eventLabels={initiating_filing:['Počátek podle zdroje','Origin according to source'],supplement:['Doplnění','Supplement'],procedural_notice:['Procesní výzva / přípis','Procedural notice'],submission:['Podání','Submission'],response:['Vyjádření / reakce','Response'],decision:['Rozhodnutí procesní','Procedural decision'],remedy:['Opravný prostředek','Remedy'],context:['Kontext','Context']};
export function renderCaseChronology(caseId,docs,language=uiLang()){
 const en=language==='en',t=(cs,enText)=>en?enText:cs,labels=(labelMap,key)=>labelMap[key]?.[en?1:0]??key;
 const p=projectCaseChronology(caseId,docs),by=new Map(docs.map(d=>[d.id,d]));
 const evidence=e=>a(e.url+'#page='+e.page,t('Zdroj PDF, str. ','Source PDF, p. ')+e.page+(e.locator?' · '+e.locator:''))+' · '+esc(e.document_id);
 const origin=p.origin?'<span lang="cs">'+esc(p.origin.statement)+'</span>':t('Počátek řízení dosud nedoložen.','Origin of proceedings not yet established.');
 const event=e=>'<li data-event-id="'+esc(e.event_id)+'"><span class="pill">'+esc(labels(eventLabels,e.event_type))+' · '+esc(e.direction==='incoming'?t('Příchozí','Incoming'):t('Odchozí','Outgoing'))+'</span> <small>'+esc(labels(dateLabels,e.date_kind))+'</small><p lang="cs">'+esc(e.statement)+'</p><p>'+e.evidence.map(x=>esc(labels(sourceLabels,x.source_type))+' · '+evidence(x)).join('<br>')+'</p>'+(e.document_id?card(by.get(e.document_id),t('Detail zdrojové listiny','Source record details')):'')+(e.candidate_document_id?'<small>'+esc(t('Možný kandidát v registru; totožnost kroku zatím nedoložena.','Possible registry candidate; event identity unverified.'))+'</small>':'')+'</li>';
 const context=p.context.map((x,i)=>'<li>'+((x.date&&p.context[i-1]?.date===x.date||x.date&&p.context[i+1]?.date===x.date)?'<small>'+esc(t('Pořadí v rámci dne nedoloženo','Order within day unverified'))+'</small> · ':'')+esc(x.date??t('Datum vydání nedoloženo','Issue date unverified'))+' · '+card(x.doc,en?(x.doc.titleEn||x.doc.title):x.doc.title)+(x.doc.dateContext?' <small>'+esc(x.doc.dateContext.label+': '+x.doc.dateContext.date)+'</small>':'')+(x.doc.receivedDate&&!x.doc.dateContext?' <small>'+esc(t('Datum doručení v registru','Receipt date in registry')+': '+x.doc.receivedDate)+'</small>':'')+(x.doc.url?' · '+a(x.doc.url,t('PDF','PDF')):'')+'<br><small>'+esc((x.doc.kind??'').endsWith('_attachment')?t('Příloha; procesní role nedoložena','Attachment; procedural role unverified'):t('Procesní role nedoložena','Procedural role unverified'))+'</small>'+(x.registerLinks.length?'<ul>'+x.registerLinks.map(r=>'<li>'+esc(t('Vazba v registru','Registry relation')+': '+r.type)+' · '+card(r.doc)+'</li>').join('')+'</ul>':'')+'</li>').join('');
 const edge=e=>'<li data-pilot-edge="'+esc(e.id)+'"><strong>'+esc(e.type)+'</strong> · '+card(by.get(e.source))+' → '+card(by.get(e.target))+'<p lang="cs">'+esc(e.basis)+'</p><p>'+e.evidence.map(evidence).join('<br>')+'</p></li>';
 return '<section class="read-card" data-chronology-case="'+esc(caseId)+'"><h3>'+esc(t('Doložená chronologie','Source-backed timeline'))+'</h3><p><strong>'+esc(t('Rozsah','Scope'))+':</strong> '+esc(p.scope==='source_reviewed_excerpt'?t('Zdrojově ověřený vybraný úsek, nikoli celý spis.','Source-reviewed excerpt, not the complete file.'):t('Pouze členství v živém registru, nikoli úplný procesní spis.','Live registry assignments only, not the complete procedural file.'))+'</p><p><strong>'+esc(t('Počátek','Origin'))+':</strong> '+origin+'</p><p><strong>'+esc(t('Výsledek věci','Outcome'))+':</strong> '+esc(t('Nedoložen; nejnovější listina není rozhodnutí ve věci.','Unverified; the latest record is not an outcome.'))+'</p>'+(p.latest?'<p>'+esc(t('Nejnovější den ve zdrojově ověřeném úseku','Latest day in source-reviewed excerpt'))+': '+esc(p.latest.date)+'. '+esc(t('Neurčuje konečný stav řízení.','Does not establish the final status.'))+'</p>':'<p>'+esc(t('Poslední procesní krok nelze z pouhého členství určit.','Latest procedural step cannot be inferred from assignments alone.'))+'</p>')+(p.held.length||p.heldEdges.length?'<p role="alert">'+esc(t('Část pilotních důkazů se neshoduje s živým registrem; nezobrazujeme nedoložené kroky ani vazby.','Some pilot evidence does not match the live registry; unsupported steps and links are withheld.'))+'</p>':'')+
 (p.documentary?'<aside><h3>54/2021 · '+esc(t('Dokumentové téma, nikoli soudní řízení','Documentary topic, not litigation'))+'</h3><p>2021-11-11 · '+esc(t('Datum předlohy rozkazu; ověřený veřejný textový přepis, nikoli originál.','Order source date; verified public transcription, not the original.'))+'</p>'+card(p.documentary)+' · '+a(p.documentary.url,'PDF')+'</aside>':'')+
 p.days.map(day=>'<section><h4>'+esc(day.date)+(day.orderKnown?'':' · '+esc(t('Pořadí v rámci dne nedoloženo','Order within day unverified')))+'</h4><ul class="evidence-steps">'+day.events.map(event).join('')+'</ul></section>').join('')+
 (p.edges.length?'<details><summary>'+esc(t('Návrhy vazeb doložené oběma PDF; čekají na schválení registru','Links supported by both PDFs; pending registry approval'))+' ('+p.edges.length+')</summary><ul>'+p.edges.map(edge).join('')+'</ul></details>':'')+
 '<details><summary>'+esc(t('Další přiřazené listiny, přílohy a kontext','Other assigned records, attachments and context'))+' ('+p.context.length+')</summary><ul>'+context+'</ul></details></section>';
}
export function renderCanonicalCases(docs,language=uiLang()){
 const en=language==='en',t=(cs,enText)=>en?enText:cs,groups=canonicalCaseCatalog(docs),count=groups.reduce((n,g)=>n+g.docs.length,0),uniqueCount=new Set(groups.flatMap(g=>g.docs.map(d=>d.id))).size;
 return `<section class="sourcebox"><h2>${t('Živá přiřazení ke kauzám a agendám','Live case and matter assignments')}</h2><p>${groups.length} ${t('identifikátorů','identifiers')} · ${count} ${t('výslovných přiřazení','explicit assignments')} · ${uniqueCount} ${t('různých listin','unique records')} · ${docs.length-uniqueCount} ${t('bez identifikátoru kauzy','without case identifier')}. ${t('Jde o identifikátory přímo z registru, nikoli soupis aktivních soudních řízení. Historické větve níže zůstávají samostatným archivem.','These are explicit registry identifiers, not a census of active litigation. The historical branches below remain a separate archive.')}</p><p><a href="/explorer/?view=casefiles&lang=${en?'en':'cs'}">${t('Karty kauz a přehledy','Case cards and overviews')}</a></p><details><summary>${t('Otevřít živé identifikátory a jejich listiny','Open live identifiers and their records')}</summary>${groups.map(g=>`<details data-canonical-case-id="${esc(g.id)}"><summary>${esc(g.id)} (${g.docs.length})</summary>${renderCaseChronology(g.id,docs,language)}</details>`).join('')}</details></section>`;
}
export function renderThematic(mode,data){
 if(mode==='slalom')return (data.archive?renderCanonicalArchive(mode,data.archive,data):'')+'<details><summary>Justiční slalom – adresáti a role (od 1. 7. 2026)</summary>'+ `<p>${data.length} řádků podle adresátů; ${new Set(data.map(r=>r.document_id)).size} různých listin. Jedna listina může mít více adresátů. Datum je datum listiny, nikoli datum zveřejnění ani doklad o odeslání.</p><p>${Number.isSafeInteger(data.pendingCount)?`Čekající záznamy mimo přehled podle zdroje: ${data.pendingCount}. Důvody tato projekce nerozlišuje.`:'Zdroj neuvádí počet nezařazených záznamů; úplnost všech podání nelze potvrdit.'} Role přebíráme ze zdroje: Hlavní adresát · Na vědomí · Současně · Prostřednictvím.</p>`+table(['Č.','Datum listiny','Adresát / role','Značka','Podání / zdroj'],data.map(r=>`<tr data-projection-id="${esc(r.id)}"><td>${esc(r.number)}</td><td>${esc(r.date||'Neuvedeno')}</td><td>${esc(r.recipient_cs||r.recipient_id)}<br><small>${esc(roleLabels[r.role])}</small></td><td>${esc(r.reference)}</td><td>${card(r.doc,r.subject_cs)}<br>${a(r.url,'Veřejné PDF')}</td></tr>`))+'</details>';
 if(mode==='godot')return (data.archive?renderCanonicalArchive(mode,data.archive,data):'')+'<details><summary>Godot – doložené kroky orgánů (od 1. 5. 2026)</summary>'+ `<p>${data.length} řádků načtené Godot chronologie; ${data.complete?'odpovídají ověřenému veřejnému registru.':'úplnost vůči živému registru není potvrzena.'} Přímé zdrojové odkazy zachovány. Kontext a odkazy nepředstavují novou procesní relaci.</p>${data.registryCounts?`<p>Živý registr: ${data.registryIncoming} příchozích listin od 1. 5. 2026 (${data.registryCounts.state_record} státních záznamů, ${data.registryCounts.official_response} úředních odpovědí, ${data.registryCounts.court_order} soudních listin); jde o evidované listiny, ne počet rozhodnutí.</p>`:''}`+table(['Č.','Dne','Orgán','č. j./sp. zn.','Co se stalo','Na co orgán reaguje','Námitka / opravný prostředek'],data.map(r=>`<tr data-projection-id="${esc(r.id)}">${r.cells.map((c,i)=>`<td>${esc(c.text)}${i===1&&r.doc.dateContext?'<br><small>'+esc(r.doc.dateContext.label+': '+r.doc.dateContext.date+(r.doc.verifiedIssueDate?' · Datum předlohy: '+r.doc.verifiedIssueDate:'')+' · '+r.doc.dateContext.note)+'</small>':''}${i===4?'<br>'+card(r.doc,'Detail listiny'):''}${c.links.map(l=>'<br>'+a(l.href,l.label)).join('')}</td>`).join('')}</tr>`))+'</details>';
 const rows=g=>g.items.map(i=>`<li data-membership="${esc(i.document_id||i.archive_reference_id||'context')}">${esc(i.date||'Neuvedeno')} · ${esc(i.reference||'Bez značky')} ${i.doc?card(i.doc,i.title_cs||i.doc.title):'<strong>Historický kontext bez ID:</strong> '+esc(i.title_cs)} · ${a(i.href,i.link_kind==='pdf'?'Veřejné PDF':'Původní veřejný odkaz')}</li>`).join('');
 return (data.canonicalDocs?renderCanonicalCases(data.canonicalDocs):'')+(data.archivalEdition?`<p><strong>Ověřené archivní vydání: 13 soudních větví, 647 členství (215 různých listin), 39 položek NSZ.</strong> Živý registr při posledním načtení obsahoval ${data.registryCount} záznamů. Archivní členství zahrnují i institucionální souvislosti; nejde o počet aktivních řízení ani o úplnost dnešních spisů. Novější listiny hledej ve Všech listinách a kartách kauz.</p>`:`<p>${data.branches.length} soudních větví z nezávisle ověřeného přehledu. Členství neprokazuje procesní roli.</p>`)+data.branches.map(r=>`<article class="read-card" data-docket-id="${esc(r.id)}"><h2>${esc(r.reference)}</h2><p>${esc(r.court_cs)}</p><h3>Meritum</h3><p>${esc(r.merit_cs)}</p><h3>Opravné prostředky</h3><p>${esc(r.remedy_cs)}</p><h3>Vyšší instance</h3><p>${esc(r.supreme_cs)}</p><h3>Média a další kontext</h3><p>${esc(r.media_cs)}</p><ul>${r.links.map(l=>`<li>${a(l.href,l.label_cs)}</li>`).join('')}${r.archive?`<li>${a(r.archive,'Původní archiv kauzy')}</li>`:''}</ul>${r.groups.map(g=>`<details data-group="${esc(g.id)}"><summary>${esc(g.label_cs)} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`).join('')+`<article class="read-card"><h2>Předžalobní chronologie NSZ – archiv</h2>${data.archivalEdition?'<p>39 položek, z toho 35 veřejných listin a 4 historické kontextové odkazy bez ID listiny.</p>':''}${data.nszGroups.map(g=>`<details data-nsz-group="${esc(g.id)}"><summary>${esc(g.title_cs)} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`;
}
