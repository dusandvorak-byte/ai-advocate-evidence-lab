import {relationEvidenceLabel} from './document-evidence.mjs';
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
 });for(const orders of recipientOrders.values())if(orders.toSorted((a,b)=>a-b).some((n,i)=>n!==i))fail('Neúplné nebo duplicitní pořadí adresátů');const eligible=projected.filter(r=>!r.doc.identityReview);Object.defineProperty(eligible,'pendingCount',{value:pending});Object.defineProperty(eligible,'identityHeldCount',{value:projected.length-eligible.length});return eligible;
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
// Source text is preserved; only our explicit derived semantic marker is
// localized. Both the backend and exact canonical group must substantiate the
// witness. Unknown on either side cannot be promoted in this thematic view.
export function thematicGodotMeaning(state,other,field,marker,language=uiLang()){
 const unknown=language==='en'?'Meaning not established':'Význam vazby nedoložen';
 if(!state||!other||state.identityReview||other.identityReview||!['reaction','remedy'].includes(field)||!marker||!['response','procedure','remedy','context'].includes(marker.group))return unknown;
 const proofs=(state.godotRelationEvidence??[]).filter(x=>x?.field===field&&x.related_id===other.id);
 if(proofs.length!==1||proofs[0].witness?.document_id!==marker.witness||String(proofs[0].witness?.page)!==marker.page)return unknown;
 const label=field==='reaction'?relationEvidenceLabel(state,'reakce_na',other,language):relationEvidenceLabel(other,'reakce_na',state,language);
 return label.startsWith(language==='en'?'Recorded link;':'Evidovaná vazba;')||!label.includes(language==='en'?'Evidence, p. ':'Důkaz, str. ')?unknown:label;
}
function localizedGodotCell(td,state,byId,field){
 if(!td.querySelectorAll('.state-love-related .state-love-semantic').length)return td.textContent.trim();
 const cell=td.cloneNode(true);
 for(const span of cell.querySelectorAll('.state-love-related')){
  const markers=span.querySelectorAll('.state-love-semantic');if(!markers.length)continue;
  const id=span.getAttribute('data-related-document-id'),marker=markers[0];
  const proof=markers.length===1?{group:span.getAttribute('data-relation-group'),witness:marker.getAttribute('data-witness-document-id'),page:marker.getAttribute('data-witness-page')}:null;
  for(const node of markers)node.textContent=thematicGodotMeaning(state,byId.get(id),field,proof);
 }
 return cell.textContent.trim();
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
  for(const [index,remedy] of [[5,false],[6,true]]){
    if(view[index].links.some(l=>!relatedGodot(doc,l,targets,remedy)))fail('Související odkaz Godot neodpovídá doložené vazbě');
    view[index].text=localizedGodotCell(cells[index],doc,byId,remedy?'remedy':'reaction');
  }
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
 const authorityEligible=eligible.filter(d=>!d.identityReview);
 return Object.assign(results,{registryIncoming:eligible.length,registryCounts:counts,registryAuthorityEligible:authorityEligible.length,identityHeldCount:eligible.length-authorityEligible.length,complete});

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
const a=(href,label)=>`<a href="${esc(typeof href==='string'&&href.startsWith('/')&&!href.startsWith('//')?new URL(href,ORIGIN).href:href)}" target="_blank" rel="noopener noreferrer">${esc(label||href)}</a>`;
const card=(d,label)=>`<button type="button" class="doc-title" data-doc="${esc(d.id)}">${esc(label||d.title)}</button>`;
const table=(heads,rows)=>`<div class="table-scroll"><table class="table projection-table" role="table"><thead><tr>${heads.map(x=>`<th scope="col">${esc(x)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const archiveKinds=Object.freeze({state_record:'Úřední listina',official_response:'Úřední odpověď',court_order:'Soudní listina',state_record_attachment:'Příloha úřední listiny',user_submission:'Podání',appeal:'Opravný prostředek',alliance_submission:'Podání aliance',user_submission_attachment:'Příloha podání',author_analysis:'Autorská analýza'});
const archiveKindsEn=Object.freeze({state_record:'Official record',official_response:'Official response',court_order:'Court document',state_record_attachment:'Official record attachment',user_submission:'Submission',appeal:'Remedy / appeal',alliance_submission:'Alliance submission',user_submission_attachment:'Submission attachment',author_analysis:'Author analysis'});
const uiLang=()=>globalThis.location?.search&&new URLSearchParams(globalThis.location.search).get('lang')==='en'?'en':'cs';
export function renderCanonicalArchive(mode,docs,secondary=null,language=uiLang()){
 const en=language==='en',t=(cs,enText)=>en?enText:cs;
 const archive=archiveDocs(mode,docs),qualified=secondary===null?null:new Set(secondary.filter(r=>!r.doc?.identityReview).map(r=>mode==='slalom'?r.document_id:r.id));
 const label=mode==='slalom'?t('Listiny Dušana a aliance','Dušan and alliance records'):t('Listiny veřejných orgánů','Public authority records');
 function status(d){
  if(d.identityReview)return t('Sporná identita – pouze archiv; mimo způsobilé úkony a podání','Disputed identity – archive only; not eligible as authority act or filing');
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
 const rows=archive.map(d=>`<tr data-archive-id="${esc(d.id)}"><td>${date(d)}</td><td>${esc(d.identityReview?t('Sporný typ','Disputed type'):(en?archiveKindsEn:archiveKinds)[d.kind]||d.kind)}</td><td>${esc(d.identityReview?t('Sporná evidovaná instituce','Disputed recorded institution'):d.institutionNames?.[0]||d.agency||d.institutionId||t('Neuvedeno','Not recorded'))}</td><td>${card(d,en?(d.titleEn||d.title):d.title)}<br><small>${esc(d.reference||t('Značka nedoložena','Reference unrecorded'))}</small>${d.url?'<br>'+a(d.url,t('Veřejné PDF','Public PDF')):d.html?'<br>'+a(d.html,t('Veřejný záznam HTML','Public HTML record')):'<br>'+esc(t('Bez ověřeného veřejného odkazu','No verified public link'))}</td><td>${esc(status(d))}</td></tr>`);
 return `<section class="sourcebox"><h2>${label} – ${archive.length} ${t('různých listin','unique records')}</h2><p>${t('Celý dosud evidovaný veřejný registr pro tento směr, bez časového omezení a bez opakování listin podle adresátů. Počet není počet podání, rozhodnutí ani dokladů doručení. Evidovaná instituce sama nedokládá roli adresáta.','Complete recorded public registry for this direction, without a date cutoff or duplicate addressee rows. Counts are not filings, decisions or proofs of delivery. The recorded institution alone does not establish an addressee role.')}</p>${qualified===null?'<p role="status">'+t('Specializovaný přehled nyní nelze ověřit. Úplný zdrojový archiv zůstává dostupný.','The specialized view cannot be verified now. The complete source archive remains available.')+'</p>':`<p>${qualified.size} ${t('listin ve specializovaném přehledu','records in the specialized view')} · ${archive.length-qualified.size} ${t('mimo něj.','outside it.')}</p>`}<details><summary>${t('Otevřít úplný archiv','Open complete archive')} (${archive.length} ${t('listin','records')})</summary>${table([t('Data','Dates'),t('Druh','Type'),t('Evidovaná instituce','Recorded institution'),t('Listina / značka','Record / reference'),t('Stav tematického přehledu','Specialized view status')],rows)}</details></section>`;
}
// Source-reviewed pilot event declarations, 2026-12-23. No registry or membership mutation.
// Receipt identity (not erroneous duplicate source alias C23SEP) binds exact PDF.
// Compact immutable source table. Reconstruct the same typed proof objects;
// exact document ID, URL and SHA remain in each proof after decoding.
// Lossless literal/back-reference coding for the reviewed static pilot data.
// Bounds and offsets are checked as it decodes; no external source or dependency.
function decodePilotData(encoded,size){
 const input=atob(encoded),output=new Uint8Array(size);let pos=0,used=0;
 while(pos<input.length){
  const tag=input.charCodeAt(pos++),count=tag<128?tag+1:tag-125;
  if(used+count>size)fail('Invalid pilot data length');
  if(tag<128){if(pos+count>input.length)fail('Invalid pilot literal');for(let i=0;i<count;i++)output[used++]=input.charCodeAt(pos++);}
  else{if(pos+2>input.length)fail('Invalid pilot back-reference');const offset=input.charCodeAt(pos++)+256*input.charCodeAt(pos++);if(!offset||offset>used)fail('Invalid pilot offset');for(let i=0;i<count;i++){output[used]=output[used-offset];used++;}}
 }
 if(used!==size)fail('Incomplete pilot data');return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(output));
}
const [pilotIdSuffixes,pilotSources,[pilotDateKinds,pilotTypes,pilotDirections,pilotRoles,pilotSourceTypes,pilotStatuses],pilotRows,pilotEdgeRows]=decodePilotData("HltbImN6LW1zLXBoYS0yMDI2LTEwLTEyLTE4LWEtMTeDEwAEMjE1IiyBKAADbmNveoMTAAQwNS0yMIMQAAg0MzQ2LTItY2qDGgAFNDEwMDEygzAAAWRkhC4AADeBVAAIc2xhbG9tLTI4jx0AADSGHQAAMY8dAAA1hh0AADOPHQAAOYYdAIKkAABzhx0AAjgtMIZ0AAlhdWdzZXAtMDM2jiUAADKGXwCGJQCNSgAAOZFKAAA3jyUAADiNJQABNDSOJQABMjGOSgCELQGJhQGBKQAAM4uFAQExOJMoAAEzMI0oAILkAIcmAQQxMC0wMYU2AIUrABFwcm9jZXNuaS12eWphZHJlbmmPNQAANIPgAYw6AAVyZWFrY2WPLgAANoIpAAFyYYIrAAJhMTeBBgAPMjMtZHVrYXpuaS1kb3BsboZnAIM2AAAxjDYAhMYAADODHwAPc2RlbGVuaS1wb3BsYXRreY5zAAkzMC1rYXNhY25pg6kAAXBwg3oAjycBgWoAADSM1AIANYRPAYUhAAoyOS1zZWxlY3RlZIE8AIPEAAEyN4T6ApQiA4WsAAIyMDmQnQEANobFAYYoAIRPAJMZA4REAJMZAwAwmRkDkHADhxkDgoUCiB0AADiBwgCDxwGKngCQwgCCKwCKwgABMTOEiQCeKACNygMAOIGUAIUHApJ5AABwh5UDADeCDwABMTmDEgAFb2RrYS1ygXwEjcADknYDgg4BiiUAADGPJQCQ2QGIdgOGxwCDdgOLwwMANo7DA4ydAYpzA4LJAIRUAAN1b2NygxMDmc4CgzIAAGGF7wSXogIYMjMtMzA0Il0sW1swLCJyZXBvcnQtMDQwOIOrAAUxMC8xMjmQYgOE1QWJzwJOb3JpZ2luYWwucGRmIiwiOGJjMTVlMTkzY2E2ODMwMDgzZWMwZWZiYzY3NzY4Y2ZhNmVkYjA3NzUxNzYxNzQwODBmYTVjNDQ2ZDhmMWYxZYGUAAExMZOUAAA5lZMAAjE4MomJAQx2ZXJlam5hLWtvcGllhJgAPzIwODUxMTllNTc3N2Q3NmU1MmMwY2QxNWZmMjU3NWE1ZDNkMTU3NDJlY2Y2MWVjZjMwYjJlMzE0MTY2OTNjY2KCmAAAMpQsAQAwgXYCk5kAgeMDhXAFhIsAP2Q1OTE5MDM2NjFiYTc0NTEzOTI1Njc5ODc5OGE3ZTBiYTUxODY0N2ZjY2EyZWY3MGFiY2E5Yjk1YjFkOThiY2SCiwAANoHTAIUMBQAvsRcFhI4AMDZhNWJmOGMzM2ZkOTg4MTI0MzMxZTZjZTBjODcyN2NhZTg4ZjNiMzFiOGQ1YjRiMziBngAKYmY5YzFkNmE4NjOCjgACNywihQgCAHmHOgUAMoSYAIqkAgdzdGl6bm9zdIN7BYIuBYSKAD9lNjA1MGVlMDVhNmU3NzgzMTZiNjUwZTk5YzkyMmI5YmQzYmY5M2M0NDU4NDQ2MjRjMDVmNWJhYjQyYTQ4ODlhgooAADiIGAEBNC+fzAWSLQI/Y2RiMzQwYTA2NDY5ZjBjZWExMGFiNTgyNzExMzhjZjcwM2VjYzcxN2VlNDI5OWU2Mjc5YWI5MmYwY2MyYjIzN4KKAAA5iIoAADWBigCGGgaNNAM+MDhkZTEyNGU1ZWQ4NGMwMjExZmVlOTQ4MjViYjk1N2Y0ZTY3MzNkN2U5NmMwMzMzNzIyNjYxOGU5MmI4OTcygjQDADKVyAMBMzCMEwKIewaYyAM/NjU2YTM4NGU5YWI4YjNlODM3ODRiOTUxNDk0OWMzYTNiYzljZGViYTQ3YmM1ZTA4NzFhMDk4ZmRhNDUzZmFkMYKUAAA2k5QACDIxLWR2b3Jha4VNBpWhAIUiBoSUADhhMWM1N2ZiYmYzYTAxOTAyNWFlOWVmN2EzZjNmYzY2MzRkYTc2NjEyNTYwMzdlMjBkMjM2NmNmZmaBsgECYTJmgpQAADeUKAGNXASIuAaPigAlMTQzNzhhY2IzOTEyNTQxOWNjNjA0YWNkNmQ5ZjBlNGExYmUxYTmBQgMVYzg4ZGU5MDljNjI3Njk5YzYxZTE1OYKKAAA4lB4BlbEBAjEzMZCKAD41YzJlYzljYmMwODVhMzkwMDhhMDdiZjU1ZjhjNzE0ZjIwNjgxYmQ4NjM3ZDg1ZmM5OWMwMmZjN2YzYWYyNDaBigABMzOUcAUAOJWKAKBwBQllYjQwYzVmNDkyge8FL2UzMjE1OTg3NjExMmZlMjY0MTFiNzViMTYwNDgwNWZkMjBiNTAzZmM4ZjExYzZkZYLNAwEzNrBXBIYEB4XJAitkZDhhM2Q0OTAyZWVkNDliMWIyMGRhMTQyODJmYmM5OTRlMTQ2ODVkY2RhZYLYBAw0MGNkNmE2ZGU2OTU4gyEBADeQzAODRAeNOAMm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",12251);
const pilotDocIds=pilotIdSuffixes.map(x=>'doc-'+x);
function pilotProof(index,page){const [id,url,sha256]=pilotSources[index];return {document_id:pilotDocIds[id],url:'/documents/'+url,sha256,page};}
const PILOT_CASES=Object.fromEntries(pilotRows.map(([caseId,reference,records])=>[caseId,{reference,events:records.map(([date,kind,type,direction,role,statement,document,source,page,locator,sourceType,status,candidate],i)=>({
 event_id:caseId+'-event-'+String(i+1).padStart(2,'0'),date:'2026-'+date,date_kind:pilotDateKinds[kind],event_type:pilotTypes[type],direction:pilotDirections[direction],case_role:pilotRoles[role],statement,document_id:document<0?null:pilotDocIds[document],evidence:[{...pilotProof(source,page),locator,source_type:pilotSourceTypes[sourceType]}],verification_state:pilotStatuses[status],...(candidate<0?{}:{candidate_document_id:pilotDocIds[candidate]})
}))}]));
// R81-04: independently pinned public transcription; preserve existing pilot event IDs.
{
 const caseId='case-cz-ms-praha-18a17-2026',events=PILOT_CASES[caseId].events,reply=events.find(e=>e.event_id===caseId+'-event-22');
 const recount={...reply.evidence[0],locator:'odst. 22'};
 reply.evidence=[recount,{...recount,page:5,locator:'odst. 22–23'}];
 const document_id='doc-cz-ms-pha-2026-10-02-18-a-17-2026-191';
 events.splice(events.indexOf(reply),0,{
  event_id:caseId+'-event-30',date:'2026-10-02',date_kind:'document_date',event_type:'procedural_notice',direction:'incoming',case_role:'procedural_step',
  statement:'Veřejný textový přepis přípisu 18 A 17/2026-191 (nikoli originál) je datován 2. 10. Soud sděluje, že zachová lhůtu 10 dnů od doručení vyjádření žalované; po uplynutí je připraven rozhodnout. Usnesení z 12. 10. (odst. 22) uvádí přípis z 1. 10.; reakce žalobce z 4. 10. výslovně odkazuje na přípis -191 z 2. 10. Rozdíl není vysvětlen; nelze bez dalšího ztotožnit obě datace ani určit konec lhůty.',
  document_id,evidence:[
   {document_id,url:'/documents/report-04082026-010/111-ms-praha-18-a-17-2026-191-2026-10-02-verejna-textova-kopie.pdf',sha256:'c9986fc36514feb5f603c23a02b74632ff901ff37659658827e27285fe4b9b30',page:1,locator:'veřejný textový přepis, nikoli originál',source_type:'original_public_copy'},
   recount,
   {document_id:'doc-cz-dd-2026-10-04-ncoz-ms-pha-18-a-17-reakce',url:'/documents/justice-slalom/2026-10/093-podani-2026-10-04.pdf',sha256:'4df53f5453adb6fb31c91ee1e4dfe9ee714b36f08a629dd090440adf1d50ee18',page:1,locator:'nadpis a oddíl I',source_type:'party_statement'}
  ],verification_state:'verified_primary_source'
 });
}
const PILOT_EDGES=pilotEdgeRows.map(([ci,source,target,type,basis,proofs],i)=>({case_id:pilotRows[ci][0],id:'PILOT-REL-'+String(i+1).padStart(2,'0'),source:pilotDocIds[source],target:pilotDocIds[target],type,basis,evidence:proofs.map(([index,page])=>({...pilotProof(index,page),locator:null})),status:'SOURCE_CONFIRMED_CANDIDATE_OWNER_REVIEW'}));

// MV/GFAA R498: source-reviewed excerpt; not a new registry entry or publication grant.
// Lossless existing pilot codec. Plaintext source and every proof are in the review ledger.
const MV_CASE="case-cz-mv-infz-ganja-for-all-animals";
const [mvStory,mvEdges]=decodePilotData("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",10996);
PILOT_CASES[MV_CASE]=mvStory;PILOT_EDGES.push(...mvEdges);

export function canonicalCaseCatalog(docs){
 const groups=new Map();for(const d of docs)for(const id of new Set(d.caseIds??[])){if(!groups.has(id))groups.set(id,[]);groups.get(id).push(d);}
 return [...groups].sort(([a],[b])=>a.localeCompare(b,'cs')).map(([id,docs])=>({id,docs}));
}
const policyDate=d=>typeof d==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(d)?d:null;
const memberDate=d=>policyDate(d.dateContext?d.verifiedIssueDate:d.date);
const proofMatches=(e,by)=>{const d=by.get(e.document_id);return !!d&&!d.identityReview&&d.url===e.url&&d.publicSha===e.sha256;};
export function projectCaseChronology(caseId,docs){
 const by=new Map(docs.map(d=>[d.id,d])),members=docs.filter(d=>(d.caseIds??[]).includes(caseId));
 const pilot=PILOT_CASES[caseId],events=[],held=[];
 const matches=e=>proofMatches(e,by)&&(caseId!==MV_CASE||members.some(d=>d.id===e.document_id));
 for(const raw of pilot?.events??[]){
  const event={...raw};if(event.evidence.every(matches)&&(caseId!==MV_CASE||!event.document_id||members.some(d=>d.id===event.document_id)))events.push(event);else held.push(event.event_id);
 }
 const edges=PILOT_EDGES.filter(e=>e.case_id===caseId&&e.evidence.every(matches)&&(caseId!==MV_CASE||[e.source,e.target].every(id=>members.some(d=>d.id===id))));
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
 const event=e=>'<li data-event-id="'+esc(e.event_id)+'"><span class="pill">'+esc(labels(eventLabels,e.event_type))+' · '+esc(e.direction==='incoming'?t('Příchozí','Incoming'):t('Odchozí','Outgoing'))+'</span> <small>'+esc((caseId===MV_CASE&&e.date_kind==='authority_reported_date'?t('Datum kroku podle orgánu','Date of step reported by authority'):labels(dateLabels,e.date_kind)))+'</small><p lang="cs">'+esc(e.statement)+'</p><p>'+e.evidence.map(x=>esc(labels(sourceLabels,x.source_type))+' · '+evidence(x)).join('<br>')+'</p>'+(e.document_id?card(by.get(e.document_id),t('Detail zdrojové listiny','Source record details')):'')+(e.candidate_document_id?'<small>'+esc(t('Možný kandidát v registru; totožnost kroku zatím nedoložena.','Possible registry candidate; event identity unverified.'))+'</small>':'')+'</li>';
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
 return `<section class="sourcebox"><h2>${t('Živá přiřazení ke kauzám a agendám','Live case and matter assignments')}</h2><p>${groups.length} ${t('identifikátorů','identifiers')} · ${count} ${t('výslovných přiřazení','explicit assignments')} · ${uniqueCount} ${t('různých listin','unique records')} · ${docs.length-uniqueCount} ${t('bez identifikátoru kauzy','without case identifier')}. ${t('Jde o identifikátory přímo z registru, nikoli soupis aktivních soudních řízení. Historické větve níže zůstávají samostatným archivem.','These are explicit registry identifiers, not a census of active litigation. The historical branches below remain a separate archive.')}</p><p><a href="/explorer/?view=casefiles&lang=${en?'en':'cs'}">${t('Karty kauz a přehledy','Case cards and overviews')}</a></p><details><summary>${t('Otevřít živé identifikátory a jejich listiny','Open live identifiers and their records')}</summary>${groups.map(g=>`<details data-canonical-case-id="${esc(g.id)}"><summary>${esc(g.id)} (${g.docs.length})</summary><button class="btn" type="button" data-story-case="${esc(g.id)}">${t('Otevřít příběh / mapu','Open story / map')}</button>${renderCaseChronology(g.id,docs,language)}</details>`).join('')}</details></section>`;
}
// V5 editorial chapter selection: explicit stable existing P1 event IDs, not inferred dates.
const storyPlan=Object.freeze({
 [MV_CASE]:{chapters:[[1,2,3,4],[5],[6,7,8],[9]],milestones:[1,2,3,4,5,6,7,8,9]},
 'case-cz-ms-praha-18a17-2026':{chapters:[[1,2,3,4,5],[6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,30,22,23],[24,25],[26,27,28,29]],milestones:[1,3,5,6,9,18,30,23,24,25,26,27,28,29]},
 'case-cz-ms-praha-18a23-2026':{chapters:[[1,2,3],[4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19],[20,21],[22,23,24]],milestones:[1,2,3,8,9,10,13,16,19,20,21,22,23,24]}
});
const storyId=(id,n)=>id+'-event-'+String(n).padStart(2,'0');
// Independently reviewed audit proposal only; never infer membership from either endpoint.
const storyAuditProofs=[["REL-01","doc-cz-2026-12-16-uoou-05032-26-8","doc-cz-batch-2026-11-25-41-uoou-doplneni-stiznosti-ct-rrtv","reakce_na",[["doc-cz-2026-12-16-uoou-05032-26-8","/documents/2026-12-16/2026-12-16-uoou-05032-26-8.pdf","dbfc5779423e42a1434012f2b50daeb0df28edf69fef4c4f25f8159c7c370581",1],["doc-cz-batch-2026-11-25-41-uoou-doplneni-stiznosti-ct-rrtv","/documents/2026-11-16/41-uoou-doplneni-stiznosti-ct-rrtv-verejna-kopie.pdf","fcf04f5f985bc5f8535b69738f85672f47db3a7beb8788059dbfafe4c5176096",1]]],["REL-02","doc-cz-2026-11-18-kon-26457-2026","doc-cz-2026-11-12-konice-dop-4440-2026-zpristupneni-spisu","reakce_na",[["doc-cz-2026-11-18-kon-26457-2026","/documents/2026-11-18/2026-11-18-kon-26457-2026.pdf","0beee75f9687416c203ef30b6be4c04bcad92c8cd8a62b8f53aa0279a4c58e05",1],["doc-cz-2026-11-12-konice-dop-4440-2026-zpristupneni-spisu","/documents/2026-11-12/konice-dop-4440-2026-zpristupneni-spisu.pdf","324e904680b1f4294c734537ed357219ea3ff166fb61b42807b1a496cc26b0dc",1]]],["REL-03","doc-cz-batch-2026-11-25-22-os-prostejov-st-11-2026","doc-cz-batch-2026-11-24-21-os-prostejov-stiznost-na-prutahy","reakce_na",[["doc-cz-batch-2026-11-25-22-os-prostejov-st-11-2026","/documents/2026-11-10/22-os-prostejov-st-11-2026-verejna-kopie.pdf","643634e877909fa7c6261a57b9ce46bcb1ed8d7c81b95659efef632ef3c2da12",1],["doc-cz-batch-2026-11-24-21-os-prostejov-stiznost-na-prutahy","/documents/2026-11-07/21-os-prostejov-stiznost-na-prutahy-verejna-kopie.pdf","4b8852193f5f2608192bd6e2a48ccadba58b4294e00938d970100ad21254edca",1]]],["REL-04","doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428","doc-cz-mk-2026-11-27-mk-66428-2026-olp","reakce_na",[["doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428","/documents/2026-12-03/ucc-zaloba-2026-12-03-verejna-kopie.pdf","73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548",1],["doc-cz-mk-2026-11-27-mk-66428-2026-olp","/documents/2026-11-27/mk-66428-2026-olp-verejna-kopie.pdf","30dcd3dc1f7dfde8c8d28757ca6e77297795637a769e09e095918fb42f67a42a",1]]]];
export function storyProjection(caseId,docs){
 const p=projectCaseChronology(caseId,docs),by=new Map(docs.map(d=>[d.id,d])),plan=storyPlan[caseId],direct=new Map(p.events.filter(e=>e.document_id).map(e=>[e.document_id,e.event_id]));
 const chapters=plan?.chapters.map(ns=>ns.map(n=>storyId(caseId,n)).filter(id=>p.events.some(e=>e.event_id===id)))??[];
 const planned=new Set(chapters.flat()),unplanned=p.events.filter(e=>!planned.has(e.event_id)).map(x=>x.event_id);
 const milestones=new Set((plan?.milestones??[]).map(n=>storyId(caseId,n)));
 for(const e of p.edges)for(const d of [e.source,e.target])if(direct.has(d))milestones.add(direct.get(d));
 const memberIds=new Set(p.members.map(d=>d.id)),here=new Set([...memberIds,...direct.keys()]);
 const edges=[],externalLinks=[];
 for(const d of docs)for(const q of d.registerLinks??[])if(by.has(q.target)&&(here.has(d.id)||here.has(q.target)))edges.push({source:d.id,target:q.target,type:q.type,layer:'registry'});else if(here.has(d.id))externalLinks.push({source:d.id,target:q.target,type:q.type});
 for(const q of p.edges){
  const recorded=caseId===MV_CASE&&edges.find(e=>e.source===q.source&&e.target===q.target&&e.type===q.type&&e.layer==='registry');
  if(recorded){recorded.evidence=q.evidence;recorded.basis=q.basis;recorded.semantic=q.semantic;recorded.reviewedProposalId=q.id;}
  else edges.push({...q,layer:'proposal'});
 }
 const otherGroups=new Map();
 for(const d of p.members)for(const c of d.caseIds??[])if(c!==caseId){if(!otherGroups.has(c))otherGroups.set(c,[]);otherGroups.get(c).push(d.id);}
 for(const e of edges){for(const id of [e.source,e.target])for(const c of by.get(id)?.caseIds??[])if(c!==caseId&&!otherGroups.has(c))otherGroups.set(c,[]);}
 // Joint pilot source references are not canonical memberships.
 const joint=p.events.find(e=>e.document_id==='doc-cz-2026-11-06-ms-praha-18-a-17-23-2026-sdeleni-poplatky');
 const auditCandidates=storyAuditProofs.map(([id,source,target,type,items])=>({id,source,target,type,layer:'proposal',evidence:items.map(([document_id,url,sha256,page])=>({document_id,url,sha256,page}))}));
 const auditEdges=auditCandidates.filter(e=>e.evidence.every(x=>proofMatches(x,by)));
 return {...p,chapters,unplanned,milestones,direct,by,edges,otherGroups,joint,externalLinks,auditEdges,auditHold:auditCandidates.length-auditEdges.length};
}
const storyChapterLabels=[['Začátek','Beginning'],['Výměna podání a výzev','Filings and notices'],['Rozhodnutí soudu','Court decision'],['Opravný prostředek a další vývoj','Remedy and subsequent steps']];
export function renderV5Story(caseId,docs,state={},language=uiLang()){
 const en=language==='en',t=(cs,enText)=>en?enText:cs,p=storyProjection(caseId,docs),pilot=Boolean(storyPlan[caseId]),mode=['map','axis','story'].includes(state.mode)?state.mode:'story';
 const label=(m,k)=>m[k]?.[en?1:0]??k;
 const mv=caseId===MV_CASE,caseDecision=mv?p.days.at(-1)?.events.at(-1):p.events.filter(e=>e.event_type==='decision'&&typeof e.date==='string').sort((a,b)=>b.date.localeCompare(a.date))[0];
 const mvChapterLabels=[['Žádost a rozklad','Request and administrative appeal'],['Podnět proti nečinnosti','Inaction review request'],['Zrušení a nové projednání; větev ÚOOÚ','Remand and reconsideration; ÚOOÚ branch'],['Nové odmítnutí','New refusal']];
 const title=d=>en?(d.titleEn||d.title):d.title;
 const btn=(name,key,val,selected=false)=>'<button type="button" class="btn" data-story-'+key+'="'+esc(val)+'" aria-pressed="'+selected+'">'+esc(name)+'</button>';
 const ids=new Map(p.events.map(e=>[e.event_id,e])),all=p.events.map(e=>({id:e.event_id,date:e.date,type:e.event_type,side:e.evidence[0].source_type==='party_statement'?'outgoing':e.direction,quality:e.evidence[0].source_type,statement:e.statement,primary:e.document_id,event:e}));
 const metadata=p.context.map(x=>({id:x.doc.id,date:x.date,type:x.doc.kind,side:x.doc.submissionSide,quality:'registry_metadata',statement:title(x.doc),primary:x.doc.id,doc:x.doc}));
 const sourceRows=pilot?all:metadata;
 const strength=state.strength==='proposal'?'proposal':'all',type=state.type??'*',chapter=Number.isInteger(state.chapter)?state.chapter:-1;
 const visible=sourceRows.filter(e=>(type==='*'||e.type===type)&&(!state.quality||state.quality==='*'||e.quality===state.quality)&&(!state.direction||state.direction==='*'||e.side===state.direction)&&(strength!=='proposal'||e.quality!=='registry_metadata')&&(!pilot||mode==='axis'||chapter<0||p.chapters[chapter]?.includes(e.id))&&(!pilot||mode==='axis'||chapter>=0||state.all||p.milestones.has(e.id)||p.unplanned.includes(e.id)));
 const selected=visible.find(e=>e.id===state.selected)??visible[0],shown=new Set(visible.map(e=>e.primary).filter(Boolean));
 const edges=p.edges.filter(e=>strength==='all'||e.layer==='proposal'),internal=edges.filter(e=>shown.has(e.source)&&shown.has(e.target)),count=internal.length;
 const relationLabel=e=>mv&&e.semantic?t('Procesně navazuje','Procedural follow-up'):({challenges:t('Napadá rozhodnutí','Challenges decision'),responds_to:t('Reakce na','Responds to'),procedural_follows:t('Procesně navazuje','Procedural follow-up'),refers_to:t('Odkazuje na','Refers to')})[e.type]??e.type;
 const documentButton=id=>p.by.has(id)?card(p.by.get(id),title(p.by.get(id))):esc(id);
 const proof=e=>a(e.url+'#page='+e.page,t('PDF str. ','PDF p. ')+e.page)+' <small>'+esc(e.document_id)+' · SHA-256 '+esc(e.sha256)+(e.locator?' · '+esc(e.locator):'')+'</small>';
 const relation=e=>'<li class="story-edge '+e.layer+'" data-story-semantic="'+esc(e.type)+'"><strong>'+esc(relationLabel(e))+'</strong> · '+esc(e.layer==='proposal'?t('Zdrojově doložený návrh; nikoli schválený registr','Source-backed proposal; not approved registry edge'):t('Deklarace registru; procesní význam neověřen','Registry declaration; procedural meaning unverified'))+'<div>'+documentButton(e.source)+' → '+documentButton(e.target)+'</div>'+[e.source,e.target].map(id=>{const target=p.direct.get(id)??(!pilot&&p.members.some(d=>d.id===id)?id:null);return target?btn(t('Přejít na událost','Go to event'), 'event',target):'';}).join('')+(mv&&e.basis?'<p lang="cs">'+esc(e.basis)+'</p>':'')+(e.evidence?'<p>'+e.evidence.map(proof).join('<br>')+'</p>':'')+'</li>';
 const docType=k=>(en?archiveKindsEn:archiveKinds)[k]??k;
 const eventType=e=>pilot?label(eventLabels,e.type):docType(e.type);
 const quality=e=>e.quality==='registry_metadata'?t('Metadata; procesní role nedoložena','Metadata; procedural role unverified'):label(sourceLabels,e.quality);
 const side=e=>['outgoing','outgoing_from_user_or_alliance'].includes(e.side)?(mv?t('GFAA / žadatel','GFAA / applicant'):t('Dušan / autor','Author')):['incoming','incoming_from_state_or_public_institution'].includes(e.side)?t('Orgán / instituce','Authority / institution'):t('Jiný / neurčený směr','Other / unknown direction');
 const ties=new Map();for(const e of sourceRows)ties.set(e.date,(ties.get(e.date)??0)+1);
 const mvStatus=e=>!mv||!e.event?'':(e.event.document_id?t('Listina v registru','Record in registry'):t('Událost rekapitulovaná; originál nedohledán','Reported event; original not located'))+(e.event.branch==='inaction_review'?' · '+t('Větev ÚOOÚ – nečinnost','ÚOOÚ branch – inaction'):'');
 const lane=e=>['outgoing','outgoing_from_user_or_alliance'].includes(e.side)?'outgoing':['incoming','incoming_from_state_or_public_institution'].includes(e.side)?'incoming':'neutral';
 const event=e=>'<li class="story-row '+lane(e)+'" data-story-row="'+esc(e.id)+'"><time>'+esc(e.date??t('Datum nedoloženo','Date unknown'))+(ties.get(e.date)>1&&e.date?'<small>'+esc(t('Pořadí dne nedoloženo','Same-day order unknown'))+'</small>':'')+'</time><button type="button" class="btn story-node '+lane(e)+'" data-story-select="'+esc(e.id)+'" aria-pressed="'+(selected?.id===e.id)+'"><small>'+esc(side(e)+' · '+eventType(e))+'</small><strong lang="'+(pilot?'cs':language)+'">'+esc(e.statement)+'</strong><small>'+esc(quality(e))+(mvStatus(e)?' · '+esc(mvStatus(e)):'')+'</small></button></li>';
 const inspector=selected?'<aside class="read-card story-inspector"><h3>'+esc(t('Důkazní detail','Evidence detail'))+'</h3><p><strong>'+esc(eventType(selected))+'</strong> · '+esc(quality(selected))+(mvStatus(selected)?' · '+esc(mvStatus(selected)):'')+'</p><p lang="'+(pilot?'cs':language)+'">'+esc(selected.statement)+'</p>'+(selected.event?'<p>'+esc((mv&&selected.event.date_kind==='authority_reported_date'?t('Datum kroku podle orgánu','Date of step reported by authority'):label(dateLabels,selected.event.date_kind)))+'</p>'+selected.event.evidence.map(e=>(mv?esc(label(sourceLabels,e.source_type))+' · ':'')+proof(e)).join('<br>'):'')+(selected.primary?'<p>'+documentButton(selected.primary)+'</p>':'')+'<ul>'+edges.filter(e=>selected.primary&&(e.source===selected.primary||e.target===selected.primary)).map(relation).join('')+'</ul></aside>':'';
 const tabs=[['story',t('Příběh','Story')],['axis',t('Časová osa','Timeline')],['map',t('Mapa vazeb','Relationship map')]].map(([k,n])=>btn(n,'mode',k,mode===k)).join(' ');
 const chapters=pilot&&mode==='story'?'<div class="story-chapters">'+p.chapters.map((ids,i)=>'<button type="button" class="btn" data-story-chapter="'+i+'" aria-pressed="'+(chapter===i)+'"><strong>'+esc((mv?mvChapterLabels:storyChapterLabels)[i][en?1:0])+'</strong><small>'+esc(ids.length+' '+t('událostí','events')+' · '+(p.events.find(e=>e.event_id===ids[0])?.date??'—')+' — '+(p.events.find(e=>e.event_id===ids.at(-1))?.date??'—'))+'</small></button>').join('')+'</div><p>'+btn(t('Hlavní milníky','Key milestones'),'reading','milestones',!state.all&&chapter<0)+' '+btn(t('Všechny události','All events'),'reading','all',Boolean(state.all)&&chapter<0)+'</p>':'';
 const mapQuery=String(state.mapQuery??'').slice(0,200),neighbors=[...p.otherGroups].filter(([id,shared])=>normalizeSearch([id,...shared.map(x=>p.by.get(x)?.title??'')].join(' ')).includes(normalizeSearch(mapQuery))).sort(([a],[b])=>a.localeCompare(b,'cs')),mapPages=Math.max(1,Math.ceil(neighbors.length/6)),mapPage=Math.min(mapPages-1,Math.max(0,Number(state.mapPage)||0));
 const selectedNeighbor=p.otherGroups.has(state.neighbor)?state.neighbor:null,mapEdges=selectedNeighbor?edges.filter(e=>[e.source,e.target].some(id=>p.by.get(id)?.caseIds?.includes(selectedNeighbor))):edges;
 const map='<div class="read-card"><h3>'+esc(t('Síť zdrojů a skupin','Sources and groups'))+'</h3><p>'+esc(t('Šipka vede od zdroje k cíli; skupinové spojení není procesní kauzalita.','Arrow points from source to target; grouping does not establish procedural causation.'))+'</p><div class="story-map-center"><strong>'+esc(p.reference)+'</strong><small>'+esc(t('Zvolená skupina','Selected group'))+'</small></div><p><label>'+esc(t('Hledat související skupinu','Find related group'))+' <input type="search" data-story-map-query value="'+esc(mapQuery)+'" maxlength="200"></label> <button class="btn" data-story-map-search>'+esc(t('Hledat','Search'))+'</button> · '+neighbors.length+' '+esc(t('skupin','groups'))+'</p><div class="story-neighbors">'+neighbors.slice(mapPage*6,mapPage*6+6).map(([c,shared])=>'<div class="read-card">'+btn(c,'neighbor',c,selectedNeighbor===c)+' <button class="btn" type="button" data-story-case="'+esc(c)+'">'+esc(t('Otevřít příběh','Open story'))+'</button><small>'+esc(shared.length?t('Sdílené evidované listiny: ','Shared registry records: ')+shared.length:t('Kontext evidované vazby','Registered relation context'))+'</small>'+shared.map(documentButton).join(' ')+'</div>').join('')+'</div>'+(!neighbors.length?'<p>'+esc(t('Žádná odpovídající skupina; přímé vazby jsou níže.','No matching group; direct links remain below.'))+'</p>':'')+(mapPages>1?'<p>'+btn(t('Předchozí','Previous'),'map-page',Math.max(0,mapPage-1))+' '+(mapPage+1)+'/'+mapPages+' '+btn(t('Další','Next'),'map-page',Math.min(mapPages-1,mapPage+1))+'</p>':'')+(p.joint?'<p>'+esc(t('Společný zdroj v pilotních rekonstrukcích, bez nového kanonického členství.','Shared pilot source, no new canonical membership.'))+' '+documentButton(p.joint.document_id)+'</p>':'')+'<details open><summary>'+esc(t('Přímé vztahy listin','Direct record links'))+' ('+mapEdges.length+')</summary><ul>'+mapEdges.map(relation).join('')+'</ul></details><details><summary>'+esc(t('Samostatné auditní návrhy Godot/Slalom, bez automatického členství','Separate Godot/Slalom audit proposals, no inferred membership'))+' ('+p.auditEdges.length+')</summary>'+(p.auditHold?'<p role="alert">'+esc(t('Některé auditní důkazy zadrženy pro neshodu','Some audit proof withheld due to mismatch'))+'</p>':'')+'<ul>'+p.auditEdges.map(relation).join('')+'</ul></details>'+(p.externalLinks.length?'<details><summary>'+esc(t('Metadata odkazů mimo registr','Metadata links outside registry'))+'</summary><ul>'+p.externalLinks.map(e=>'<li>'+documentButton(e.source)+' → '+esc(e.target)+' · '+esc(e.type)+' · '+esc(t('cílová listina v registru nezjištěna','target record not in registry'))+'</li>').join('')+'</ul></details>':'')+'</div>';
 return '<section class="story-v5" data-story-view="'+esc(mode)+'"><header class="read-card"><h2 id="caseReviewTitle" tabindex="-1">'+esc(p.reference)+'</h2><p>'+esc(pilot?t('Zdrojově ověřený vybraný úsek, nikoli celý spis.','Source-reviewed excerpt, not the complete file.'):t('Evidovaný přehled listin podle data listiny. Nejde o ověřený procesní příběh; historické přílohy nejsou důkazem počátku řízení; počátek a výsledek nedoloženy.','Registry records ordered by document date. Not a source-reviewed procedural story; historical attachments do not establish the start of proceedings; origin and outcome unverified.'))+'</p>'+(p.origin?'<p lang="cs"><strong>'+esc(p.origin.date)+'</strong> · '+esc(p.origin.statement)+'</p>':'')+(caseDecision?'<p><strong>'+esc(mv?t('Poslední doložený krok','Latest evidenced step'):t('Doložené procesní rozhodnutí v tomto výřezu','Established procedural decision in this excerpt'))+'</strong><br><span lang="cs">'+esc(caseDecision.date)+' · '+esc(caseDecision.statement)+'</span></p>':'<p>'+esc(t('Procesní výsledek: nedoložen.','Procedural outcome: unverified.'))+'</p>')+'<p>'+esc(t('Rozhodnutí ve věci samé: nedoloženo.','Merits decision: unverified.'))+'</p><p>'+esc(t('Právní moc a konečný stav: nedoloženy.','Finality and ultimate status unverified.'))+'</p>'+(p.held.length||p.heldEdges.length?'<p role="alert">'+esc(t('Některé důkazy se neshodují; dotčené kroky/vazby nezobrazeny.','Some evidence does not match; affected steps/edges withheld.'))+'</p>':'')+'<div class="case-actions"><button class="btn" data-review-back>'+esc(t('Všechny přehledy','All overviews'))+'</button> '+tabs+'</div></header>'+chapters+'<p class="story-legend">'+esc(t('Směr šipky: zdroj → cíl. Plná: zdrojově ověřený návrh. Přerušovaná: deklarace registru.','Arrow: source → target. Solid: source-backed proposal. Dashed: registry declaration.'))+'</p><details><summary>'+esc(t('Filtry a legenda','Filters and legend'))+'</summary><label>'+esc(t('Typ události','Event type'))+' <select data-story-type><option value="*">'+esc(t('Všechny typy','All types'))+'</option>'+[...new Set(sourceRows.map(e=>e.type))].map(k=>'<option value="'+esc(k)+'"'+(type===k?' selected':'')+'>'+esc(pilot?label(eventLabels,k):docType(k))+'</option>').join('')+'</select></label> <label>'+esc(t('Druh důkazu','Evidence type'))+' <select data-story-filter="quality"><option value="*">'+esc(t('Všechny','All'))+'</option>'+[...new Set(sourceRows.map(e=>e.quality))].map(k=>'<option value="'+esc(k)+'"'+(state.quality===k?' selected':'')+'>'+esc(quality({quality:k}))+'</option>').join('')+'</select></label> <label>'+esc(t('Směr','Direction'))+' <select data-story-filter="direction"><option value="*">'+esc(t('Všechny','All'))+'</option>'+[...new Set(sourceRows.map(e=>e.side))].map(k=>'<option value="'+esc(k)+'"'+(state.direction===k?' selected':'')+'>'+esc(side({side:k}))+'</option>').join('')+'</select></label> '+btn(t('Všechny vazby','All links'),'strength','all',strength==='all')+' '+btn(t('Doložené návrhy','Source-backed proposals'),'strength','proposal',strength==='proposal')+'<p>'+esc(t('Vazby registru ≠ prokázaný právní účinek. Stejná data ≠ procesní pořadí.','Registry links ≠ proven legal effect. Same dates ≠ procedural order.'))+'</p></details>'+(mode==='map'?map:'<p role="status">'+visible.length+'/'+sourceRows.length+' '+esc(t(pilot?'událostí':'listin',pilot?'events':'records'))+' · '+count+' '+esc(t('viditelných položek vazeb','visible link items'))+' ('+internal.filter(e=>e.layer==='registry').length+' '+esc(t('registr','registry'))+' / '+internal.filter(e=>e.layer==='proposal').length+' '+esc(t('návrhy','proposals'))+')'+'</p><div class="story-board"><div class="story-timeline"><div class="story-lanes"><span>'+esc(t('Autor','Author'))+'</span><span>'+esc(t('Datum','Date'))+'</span><span>'+esc(t('Orgán','Authority'))+'</span></div><ul class="story-list">'+visible.map(event).join('')+(visible.length?'':'<li>'+esc(t('Žádný záznam pro tento filtr.','No records for this filter.'))+'</li>')+'</ul></div>'+inspector+'</div>')+(pilot?'<details><summary>'+esc(t('Další evidované listiny, procesní role nedoložena','Other assigned records, procedural role unverified'))+' ('+metadata.length+')</summary><ul>'+metadata.map(e=>'<li>'+esc(e.date??'—')+' · '+documentButton(e.primary)+'</li>').join('')+'</ul></details>':'')+'</section>';
}
export function renderThematic(mode,data){
 const en=uiLang()==='en', t=(cs,eng)=>en?eng:cs;
 if(mode==='slalom')return (data.archive?renderCanonicalArchive(mode,data.archive,data):'')+'<details><summary>Justiční slalom – adresáti a role (od 1. 7. 2026)</summary>'+ `<p>${data.length}${t(" řádků podle adresátů; "," addressee rows; ")}${new Set(data.map(r=>r.document_id)).size}${t(" různých listin. Jedna listina může mít více adresátů. Datum je datum listiny, nikoli datum zveřejnění ani doklad o odeslání."," distinct records. A record may have multiple addressees. This is the record date, not the publication date or proof of sending.")}</p><p>${Number.isSafeInteger(data.pendingCount)?`${t("Čekající záznamy mimo přehled podle zdroje: ","Pending records excluded according to the source: ")}${data.pendingCount}. ${t("Důvody tato projekce nerozlišuje.","This overview does not distinguish reasons.")}`:t("Zdroj neuvádí počet nezařazených záznamů; úplnost všech podání nelze potvrdit.","The source does not state how many records were excluded; completeness cannot be confirmed.")}${t(" Role přebíráme ze zdroje: Hlavní adresát · Na vědomí · Současně · Prostřednictvím."," Roles come from the source: Primary addressee · For information · Simultaneous addressee · Through.")}</p>`+table([t("Č.","No."),t("Datum listiny","Record date"),t("Adresát / role","Addressee / role"),t("Značka","Reference"),t("Podání / zdroj","Filing / source")],data.map(r=>{const context=reviewedPartyContext(r.document_id,r.pdf_sha256,r.recipient_id,r.reference,en?'en':'cs',r.recipient_basis);return `<tr data-projection-id="${esc(r.id)}"><td>${esc(r.number)}</td><td>${esc(r.date||t("Neuvedeno","Not recorded"))}</td><td>${esc((en?r.recipient_en:null)||r.recipient_cs||r.recipient_id)}<br><small>${esc((en?enRoles:roleLabels)[r.role])}</small>${context?'<br><small class="ci-party-purpose">'+esc(context.purpose+' ('+context.source+')')+'</small>':''}${r.recipient_unit_cs?'<br><small lang="cs">'+esc(r.recipient_unit_cs)+'</small>':''}${r.recipient_basis==='owner_attestation'?'<br><small>'+esc(t('Adresát dle potvrzení autora; doručení nedoloženo','Addressee confirmed by author; delivery not established'))+'</small>':''}${r.recipient_basis==='source_page_review'&&r.recipient_source_sha256===r.pdf_sha256&&Number.isInteger(r.recipient_source_page)&&r.recipient_source_page>0?'<br><small>'+esc(t('Adresát doložen v listině, str. ','Addressee evidenced in document, p. ')+r.recipient_source_page+' · '+t('Odeslání a doručení nezávisle neověřeno','Dispatch and delivery not independently verified'))+'</small>':''}</td><td>${esc(context?.reference||r.reference||(r.related_reference?t('Bez ověřeného č. j.','No verified reference'):''))}${r.recipient_basis==='source_page_review'&&r.recipient_source_sha256===r.pdf_sha256&&Number.isInteger(r.recipient_source_page)&&r.recipient_source_page>0&&r.related_reference?'<br><small>'+esc(t('Související správní č. j.: ','Related administrative references: ')+r.related_reference)+'</small>':''}</td><td>${card(r.doc,(en?r.subject_en:null)||r.subject_cs)}<br>${a(r.url,t("Veřejné PDF","Public PDF"))}</td></tr>`;}))+'</details>';
 if(mode==='godot')return (data.archive?renderCanonicalArchive(mode,data.archive,data):'')+'<details><summary>'+t('Godot – úkony orgánů klasifikované registrem (od 1. 5. 2026)','Godot – registry-classified authority acts (since 1 May 2026)')+'</summary>'+ `<p>${data.length}${t(" řádků načtené Godot chronologie; "," Godot chronology rows loaded; ")}${data.complete?t("odpovídají ověřenému veřejnému registru.","match the verified public register."):t("úplnost vůči živému registru není potvrzena.","completeness against the live register is not confirmed.")}${t(" Přímé zdrojové odkazy zachovány. Kontext a odkazy nepředstavují novou procesní relaci."," Direct source links are preserved. Context and links do not establish a new procedural relationship.")}</p>${data.identityHeldCount?`<p role="status">${t("Historické řádky: ","Raw archive rows: ")}${data.length} · ${t("Podle registru způsobilé: ","Registry-classified eligible: ")}${data.registryAuthorityEligible} · ${t("Sporné identity: ","Disputed identities: ")}${data.identityHeldCount}. ${t("Ostatní záznamy nejsou nezávisle sémanticky ověřeny; sporné záznamy zůstávají v úplném archivu.","Other records are not independently semantically verified; disputed records remain in the full archive.")}</p>`:''}${data.registryCounts?`<p>${t("Živý registr: ","Live register: ")}${data.registryIncoming}${t(" příchozích listin od 1. 5. 2026 ("," incoming records since 1 May 2026 (")}${data.registryCounts.state_record}${t(" státních záznamů, "," state records, ")}${data.registryCounts.official_response}${t(" úředních odpovědí, "," official responses, ")}${data.registryCounts.court_order}${t(" soudních listin); jde o evidované listiny, ne počet rozhodnutí."," court records); these are recorded documents, not a count of decisions.")}</p>`:''}`+table([t("Č.","No."),t("Dne","Date"),t("Orgán","Authority"),t("č. j./sp. zn.","Reference / file number"),t("Co se stalo","What happened"),t("Vazby na podání (orgán → podání)","Related filings (authority → filing)"),t("Navazující podání (podání → orgán)","Related filings (filing → authority)")],data.filter(r=>!r.doc.identityReview).map(r=>`<tr data-projection-id="${esc(r.id)}">${r.cells.map((c,i)=>`<td>${en?'<span lang="cs">'+esc(c.text)+'</span>':esc(c.text)}${i===1&&r.doc.dateContext?'<br><small>'+esc(r.doc.dateContext.label+': '+r.doc.dateContext.date+(r.doc.verifiedIssueDate?' · Datum předlohy: '+r.doc.verifiedIssueDate:'')+' · '+r.doc.dateContext.note)+'</small>':''}${i===4?'<br>'+card(r.doc,t("Detail listiny","Record details")):''}${c.links.map(l=>'<br>'+a(l.href,l.label)).join('')}</td>`).join('')}</tr>`))+'</details>';
 const rows=g=>g.items.map(i=>`<li data-membership="${esc(i.document_id||i.archive_reference_id||'context')}">${esc(i.date||t("Neuvedeno","Not recorded"))} · ${esc(i.reference||t("Bez značky","No reference"))} ${i.doc?card(i.doc,i.title_cs||i.doc.title):'<strong>Historický kontext bez ID:</strong> '+esc(i.title_cs)} · ${a(i.href,i.link_kind==='pdf'?t("Veřejné PDF","Public PDF"):t("Původní veřejný odkaz","Original public link"))}</li>`).join('');
 return (data.canonicalDocs?renderCanonicalCases(data.canonicalDocs):'')+(data.archivalEdition?`<p><strong>${t("Ověřené archivní vydání: 13 soudních větví, 647 členství (215 různých listin), 39 položek NSZ.","Verified archive edition: 13 court branches, 647 memberships (215 distinct records), 39 NSZ entries.")}</strong> ${t("Živý registr při posledním načtení obsahoval ","The live register contained ")}${data.registryCount}${t(" záznamů. Archivní členství zahrnují i institucionální souvislosti; nejde o počet aktivních řízení ani o úplnost dnešních spisů. Novější listiny hledej ve Všech listinách a kartách kauz."," records at the last load. Archive memberships include institutional context; they do not count active proceedings or establish completeness. Find newer records in Records and case cards.")}</p>`:`<p>${data.branches.length}${t(" soudních větví z nezávisle ověřeného přehledu. Členství neprokazuje procesní roli."," independently verified court branches. Membership does not prove a procedural role.")}</p>`)+data.branches.map(r=>`<article class="read-card" data-docket-id="${esc(r.id)}"><h2>${esc(r.reference)}</h2><p>${esc(((en?r.court_en:null)||r.court_cs))}</p><h3>${t("Meritum","Subject matter")}</h3><p>${esc(((en?r.merit_en:null)||r.merit_cs))}</p><h3>${t("Opravné prostředky","Remedies")}</h3><p>${esc(((en?r.remedy_en:null)||r.remedy_cs))}</p><h3>${t("Vyšší instance","Higher courts")}</h3><p>${esc(((en?r.supreme_en:null)||r.supreme_cs))}</p><h3>${t("Média a další kontext","Media and other context")}</h3><p>${esc(((en?r.media_en:null)||r.media_cs))}</p><ul>${r.links.map(l=>`<li>${a(l.href,((en?l.label_en:null)||l.label_cs))}</li>`).join('')}${r.archive?`<li>${a(r.archive,t("Původní archiv kauzy","Original case archive"))}</li>`:''}</ul>${r.groups.map(g=>`<details data-group="${esc(g.id)}"><summary>${esc(((en?g.label_en:null)||g.label_cs))} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`).join('')+`<article class="read-card"><h2>${t("Předžalobní chronologie NSZ – archiv","NSZ pre-litigation chronology · archive")}</h2>${data.archivalEdition?'<p>'+ t("39 položek, z toho 35 veřejných listin a 4 historické kontextové odkazy bez ID listiny.","39 entries: 35 public records and four historical context links without a record ID.") +'</p>':''}${data.nszGroups.map(g=>`<details data-nsz-group="${esc(g.id)}"><summary>${esc(((en?g.title_en:null)||g.title_cs))} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`;
}
// R8: presentation of existing evidence only. No relation or delivery inference.
const directTypes=new Set(['reacts_to','reaction_to','reakce_na','odpoved_na']);
const sides={godot:'incoming_from_state_or_public_institution',slalom:'outgoing_from_user_or_alliance'};
const enRoles={primary:'Primary addressee',copy:'For information',simultaneous:'Simultaneous addressee',through:'Through'};
export function thematicDirectResponses(mode,r,docs){
 const d=r.doc, seen=new Set(),out=[];
 if(d.identityReview)return out;
 for(const x of docs){
  if(x.identityReview||x.id===d.id||seen.has(x.id)||!(x.html||x.url&&x.publicSha))continue;
  const organ=mode==='godot'?d:x,filing=mode==='godot'?x:d;
  if(organ.submissionSide!==sides.godot||filing.submissionSide!==sides.slalom)continue;
  if(!(organ.registerLinks??[]).some(e=>directTypes.has(e.type)&&e.target===filing.id)
    &&!(filing.registerLinks??[]).some(e=>e.type==='podani_na_ktere_organ_reaguje'&&e.target===organ.id))continue;
  seen.add(x.id);out.push(x);
 }
 return out;
}
export function thematicFilterModel(mode,r,responses=[]){
 const d=r.doc,sl=mode==='slalom';
 return {id:r.id,documentId:d.id,institution:sl?r.recipient_id:d.institutionId,role:sl?r.role:'',kind:d.kind,
  date:sl?r.date:memberDate(d)||'',reaction:responses.length?'confirmed':'unrecorded',
  terms:normalizeSearch([d.id,d.title,d.titleEn,d.reference,...(d.caseIds??[]),d.agency,...(d.institutionNames??[]),
   r.recipient_cs,r.recipient_en,r.subject_cs,r.reference].filter(Boolean).join(' '))};
}
export function thematicFilterMatch(m,f){
 return (!f.q||normalizeSearch(f.q).split(' ').filter(Boolean).every(s=>m.terms.includes(s)||m.date.includes(s)))
 &&(!f.institution||m.institution===f.institution)&&(!f.role||m.role===f.role)&&(!f.kind||m.kind===f.kind)
 &&(!f.reaction||m.reaction===f.reaction)&&(!f.from||Boolean(m.date)&&m.date>=f.from)&&(!f.to||Boolean(m.date)&&m.date<=f.to);
}
export function mountThematicFilters(root,mode,data,docs,language=uiLang(),onUrlChange=()=>{}){
 if(!['godot','slalom'].includes(mode))return;
 const sl=mode==='slalom',en=language==='en',t=(cs,enText)=>en?enText:cs;
 const eligible=data.filter(r=>!r.doc.identityReview),byId=new Map(eligible.map(r=>[r.id,r])),tr=[...root.querySelectorAll('tr[data-projection-id]')],panel=tr[0]?.closest('details');
 if(!panel||tr.some(row=>!byId.has(row.dataset.projectionId))||tr.length!==eligible.length||panel.querySelector('[data-projection-filters]'))return;
 const form=panel.ownerDocument.createElement('form');form.className='filters projection-filters';form.dataset.projectionFilters='';
 const opt=(value,label)=>'<option value="'+esc(value)+'">'+esc(label)+'</option>';
 const select=(name,label,opts)=>'<label>'+esc(label)+'<select name="'+name+'">'+opt('',t('Vše','All'))+opts.map(([k,v])=>opt(k,v)).join('')+'</select></label>';
 const pool=tr.map(node=>{const r=byId.get(node.dataset.projectionId),direct=thematicDirectResponses(mode,r,docs);return {node,r,direct,model:thematicFilterModel(mode,r,direct)};});
 const institutions=[...new Map(pool.filter(x=>x.model.institution).map(({r,model})=>[model.institution,sl?(en?(r.recipient_en||r.recipient_cs):r.recipient_cs)||model.institution:(r.doc.institutionNames?.[0]||r.doc.agency||model.institution)]))].sort((a,b)=>a[1].localeCompare(b[1],language));
 const types=Object.entries(en?archiveKindsEn:archiveKinds).filter(([key])=>pool.some(x=>x.model.kind===key));
 const field=(n,label,ty)=>'<label>'+esc(label)+'<input type="'+ty+'" name="'+n+'"'+(ty==='search'?' maxlength="200"':'')+'></label>';
 form.innerHTML=field('q',t('Hledat listinu, značku nebo instituci','Find record, reference or institution'),'search')+select('institution',sl?t('Evidovaný adresát','Recorded addressee'):t('Evidovaný orgán','Recorded authority'),institutions)+select('kind',t('Typ listiny','Record type'),types)+field('from',t('Datum listiny od','Document date from'),'date')+field('to',t('Datum listiny do','Document date to'),'date')+(sl?select('role',t('Role adresáta','Addressee role'),Object.entries(en?enRoles:roleLabels)):select('reaction',t('Přímá vazba evidovaná v registru','Direct response recorded in the register'),[['confirmed',t('S evidovanou přímou vazbou','Direct relationship recorded')],['unrecorded',t('Bez evidované přímé vazby','No direct relationship recorded')]]))+'<button type="reset" class="btn">'+t('Vymazat filtry','Clear filters')+'</button><output role="status" aria-live="polite"></output>';
 panel.querySelector('.table-scroll').before(form);
 const intro=panel.ownerDocument.createElement('p');intro.textContent=sl?t('Evidovaný adresát a jeho role nejsou dokladem odeslání ani doručení. Neověřené role jsou mimo tuto tabulku.','A recorded addressee and role do not prove dispatch or delivery. Unverified roles are outside this table.'):t('Chybějící přímá vazba neznamená neexistující reakci ani čekající krok. Kontextové odkazy nejsou přímou reakcí. U evidovaných vazeb není strana zdroje automaticky doložena.','Missing direct evidence does not mean a response does not exist or is pending. Context links are not direct responses. A source page is not automatically established by a registry link.');form.before(intro);
 const knownCases=new Set(canonicalCaseCatalog(docs).map(c=>c.id)),other=sl?'godot':'slalom';
 const cross=id=>'?'+new URLSearchParams({view:other,record:id,lang:language});
 for(const {node,r,direct} of pool){
  const cell=node.cells[sl?4:5],d=r.doc;
  if(direct.length){const bl=panel.ownerDocument.createElement('div');bl.className='meta';
   bl.innerHTML='<strong>'+t('Přímá vazba evidovaná v registru (strana nedoložena)','Direct relationship recorded in register (page unverified)')+'</strong><ul>'+direct.map(x=>'<li>'+card(x,en?(x.titleEn||x.title):x.title)+' · '+a(x.url&&x.publicSha?x.url:x.html,t('Veřejný zdroj','Public source'))+' · <a href="'+esc(cross(x.id))+'">'+t('V protějším archivu','In counterpart archive')+'</a></li>').join('')+'</ul>';cell.append(bl);}
  for(const id of d.caseIds??[]){if(!knownCases.has(id))continue;const link=panel.ownerDocument.createElement('a');link.href='?'+new URLSearchParams({view:'story',case:id,lang:language});link.textContent=t('Případ: ','Case: ')+id;cell.append(panel.ownerDocument.createElement('br'),link);}
 }
 const keys=['q','institution','kind','role','reaction','from','to'];
 const params=new URL(location.href).searchParams;
 for(const k of keys){const el=form.elements.namedItem(k),v=params.get('theme-'+k);if(el&&v&&v.length<=200)el.value=v;}
 const record=params.get('record');
 if(record){const elem=[...root.querySelectorAll('[data-archive-id]')].find(x=>x.dataset.archiveId===record);if(elem){elem.closest('details').open=true;elem.querySelector('[data-doc]')?.focus();}}
 if(keys.some(k=>params.has('theme-'+k)))panel.open=true;
 const show=(save=false)=>{const f=Object.fromEntries(new FormData(form)),found=new Set();let n=0;
  for(const {node,model} of pool){node.hidden=!thematicFilterMatch(model,f);if(!node.hidden){n++;found.add(model.documentId);}}
  form.querySelector('output').value=t('Zobrazeno ','Showing ')+n+'/'+pool.length+t(' řádků; ',' rows; ')+found.size+t(' různých listin.',' unique records.');
  if(save){const u=new URL(location.href);for(const k of keys){if(f[k])u.searchParams.set('theme-'+k,f[k]);else u.searchParams.delete('theme-'+k);}history.replaceState(history.state,'',u);onUrlChange();}
 };
 form.addEventListener('input',()=>show(true));form.addEventListener('change',()=>show(true));form.addEventListener('submit',e=>e.preventDefault());form.addEventListener('reset',()=>setTimeout(()=>show(true),0));show();
}

// Reviewed public copy, 14 Dec 2026, p.1 and p.25 (purpose of the filing, not delivery).
// Exact identity plus exact reference; no aliases of a different document or guesses.
export function reviewedPartyContext(docId,sha,id,reference,lang,basis){
 if(docId!=='doc-cz-dd-2026-12-14-adventni-podani-os-osz-gibs-pcr'||sha!=='293c7514c1fcb1dd4fd7ed4d2285b51320c5dba4aed3ac32127cfc9390c3b43d')return null;
 const en=lang==='en',t=(cs,e)=>en?e:cs;
 if(id==='CZ-MSP')return basis==='owner_attestation'&&!reference?{purpose:t('Procesní účel adresování nedoložen','Purpose of addressing not established'),reference:'',source:t('kontext: str. 1; adresát potvrzen autorem','context: p. 1; addressee confirmed by author')}:null;
 const rows={
 'CZ-PCR-KRPO':['KRPM-155553-3/ČJ-2026-141271; KRPM-100092/ČJ-2026-1412UO',t('Stížnost a žádost podle zákona č. 106/1999 Sb.','Complaint and request under Act No. 106/1999')],
 'CZ-GIBS':['GI-3794/ČJ-2026-840502-P',t('Přímý adresát trestního oznámení','Direct addressee of criminal complaint')],
 'CZ-OS-PRO':['15 Nt 3103/2026; 15 Nt 3104/2026; 15 Nt 3105/2026; 15 Nt 3106/2026',t('Hlavní adresát soudní stížnosti; čtyři spisy','Main addressee of court complaint; four files')],
 'CZ-OSZ-PV':['1 ZT 11/2010; ZN 4/2026',t('Hlavní adresát stížnosti státnímu zastupitelství','Main addressee of complaint to public prosecutor')]
 };
 if(!Object.hasOwn(rows,id)||rows[id][0]!==reference)return null;
 return {purpose:rows[id][1],reference,source:t('zdroj: str. 1, 25','source: pp. 1, 25')};
}
