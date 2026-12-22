// Read-only views of the existing register projections. No duplicate data store.
export const PATHS={godot:'/zpravy/04082026-010.html',slalom:'/ai-advocate-evidence-lab/data/justice-slalom.json',courts:'/ai-advocate-evidence-lab/data/active-court-dockets.json',index:'/ai-advocate-evidence-lab/data/court-publication-index.json',nsz:'/ai-advocate-evidence-lab/data/nsz-prelitigation-timeline.json'};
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
const roles=new Set(['primary','copy','simultaneous','through']);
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
 if(!exactSet(rows.map(slalomKey),array(originalRows).map(slalomKey)))fail('Neshoda s původním Slalomem');
 const recipientOrders=new Map();unique(rows,r=>JSON.stringify([r.document_id,r.recipient_id,r.role,r.recipient_order]));
 const projected=rows.map(r=>{const doc=requireDoc(byId,r.document_id),url=safeHref(r.pdf);
  if(!doc.url||path(url)!==doc.url||doc.publicSha!==r.pdf_sha256||!r.recipient_id||!roles.has(r.role)||!nonnegative(r.recipient_order))fail('Neshoda listiny/role Slalomu');
  if(!recipientOrders.has(r.document_id))recipientOrders.set(r.document_id,[]);recipientOrders.get(r.document_id).push(r.recipient_order);
  return {...r,doc,url};
 });for(const orders of recipientOrders.values())if(orders.toSorted((a,b)=>a-b).some((n,i)=>n!==i))fail('Neúplné nebo duplicitní pořadí adresátů');return projected;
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
export function courtRows(active,publications,nsz,docs,reference){
 // A trusted caller may supply independently sourced same-edition evidence.
 // No such source is currently served to the browser. The ordinary entry point
 // must not render unchecked membership counts as a complete view.
 if(!reference?.court||!reference?.nsz)throw new ProjectionCompletenessUnverified();
 assertMembershipParity(publications,reference.court,'courts');
 assertMembershipParity(nsz,reference.nsz,'nsz');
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
 return unique(rows.map(tr=>{const id=tr.getAttribute('data-state-love-id'),doc=requireDoc(byId,id),cells=[...tr.querySelectorAll('td')];if(cells.length!==7)fail('Změněná tabulka Godot');return {id,doc,cells:cells.map(td=>({text:td.textContent.trim(),links:[...td.querySelectorAll('a[href]')].map(a=>{const href=safeHref(a.getAttribute('href'),base);if(/\.pdf$/i.test(new URL(href).pathname)&&!registryPdfs.has(path(href)))fail('PDF Godot mimo registr');return {href,label:a.textContent.trim()};})}))};}),r=>r.id);
}
async function read(path,format='json'){
 const ctrl=new AbortController(),timer=setTimeout(()=>ctrl.abort(),10000);
 try{const r=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:ctrl.signal});if(!r.ok||!(format==='json'?/^application\/json\b/i:/^text\/(?:plain|html)\b/i).test(r.headers.get('content-type')||''))fail('Zdroj není dostupný');const v=await r.text();if(v.length>8_000_000)fail('Příliš velká projekce');return format==='json'?JSON.parse(v):v;}finally{clearTimeout(timer);}
}
export async function acquireThematic(mode,docs){if(!docs.length)fail('Registr není ověřen');if(mode==='slalom'){const [source,original]=await Promise.all([read(PATHS.slalom),read(PATHS.godot,'text')]);return slalomRows(source,docs,parseSlalomIndex(original));}if(mode==='godot')return godotRows(await read(PATHS.godot,'text'),docs);if(mode==='courts')throw new ProjectionCompletenessUnverified();fail('Neznámý pohled');}
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const a=(href,label)=>`<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(label||href)}</a>`;
const card=(d,label)=>`<button type="button" class="doc-title" data-doc="${esc(d.id)}">${esc(label||d.title)}</button>`;
const table=(heads,rows)=>`<div class="table-scroll"><table class="table projection-table"><thead><tr>${heads.map(x=>`<th scope="col">${esc(x)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
export function renderThematic(mode,data){
 if(mode==='slalom')return `<p>${data.length} řádků podle adresátů; ${new Set(data.map(r=>r.document_id)).size} listin. Jedna listina může mít více rolí.</p>`+table(['Č.','Datum','Adresát / role','Značka','Podání / zdroj'],data.map(r=>`<tr data-projection-id="${esc(r.id)}"><td>${esc(r.number)}</td><td>${esc(r.date||'Neuvedeno')}</td><td>${esc(r.recipient_cs)}<br><small>${esc(r.recipient_id)} · ${esc(r.role)} · ${esc(r.recipient_order)}</small></td><td>${esc(r.reference)}</td><td>${card(r.doc,r.subject_cs)}<br>${a(r.url,'Veřejné PDF')}</td></tr>`));
 if(mode==='godot')return `<p>${data.length} původních řádků z Godotu; přímé zdrojové odkazy zachovány. Kontext a odkazy nepředstavují novou procesní relaci.</p>`+table(['Č.','Dne','Orgán','č. j./sp. zn.','Co se stalo','Na co orgán reaguje','Námitka / opravný prostředek'],data.map(r=>`<tr data-projection-id="${esc(r.id)}">${r.cells.map((c,i)=>`<td>${esc(c.text)}${i===4?'<br>'+card(r.doc,'Detail listiny'):''}${c.links.map(l=>'<br>'+a(l.href,l.label)).join('')}</td>`).join('')}</tr>`));
 const rows=g=>g.items.map(i=>`<li data-membership="${esc(i.document_id||i.archive_reference_id||'context')}">${esc(i.date||'Neuvedeno')} · ${esc(i.reference||'Bez značky')} ${i.doc?card(i.doc,i.title_cs||i.doc.title):'<strong>Historický kontext bez ID:</strong> '+esc(i.title_cs)} · ${a(i.href,i.link_kind==='pdf'?'Veřejné PDF':'Původní veřejný odkaz')}</li>`).join('');
 return `<p>${data.branches.length} soudních větví z existujícího veřejného přehledu. Členství zachováváme, nejde o nové právní hodnocení.</p>`+data.branches.map(r=>`<article class="read-card" data-docket-id="${esc(r.id)}"><h2>${esc(r.reference)}</h2><p>${esc(r.court_cs)}</p><h3>Meritum</h3><p>${esc(r.merit_cs)}</p><h3>Opravné prostředky</h3><p>${esc(r.remedy_cs)}</p><h3>Vyšší instance</h3><p>${esc(r.supreme_cs)}</p><h3>Média a další kontext</h3><p>${esc(r.media_cs)}</p><ul>${r.links.map(l=>`<li>${a(l.href,l.label_cs)}</li>`).join('')}${r.archive?`<li>${a(r.archive,'Původní archiv kauzy')}</li>`:''}</ul>${r.groups.map(g=>`<details data-group="${esc(g.id)}"><summary>${esc(g.label_cs)} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`).join('')+`<article class="read-card"><h2>Předžalobní chronologie NSZ</h2>${data.nszGroups.map(g=>`<details data-nsz-group="${esc(g.id)}"><summary>${esc(g.title_cs)} (${g.items.length})</summary><ul>${rows(g)}</ul></details>`).join('')}</article>`;
}
