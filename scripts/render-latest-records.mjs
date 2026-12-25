import {hasAttachmentContext} from './attachment-record-date.mjs';
import {godotEligible,godotEventDate} from '../cannainsider3/runtime-godot.mjs';
// A read-only view of the existing canonical registry. No publication or PDF mutation.
const esc=v=>String(v??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const validDate=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
const safePath=(p,type)=>typeof p==='string'&&new RegExp('^/?'+(type==='pdf'?'documents':'listiny')+'/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\\.'+type+'$').test(p)?p.replace(/^\//,''):null;
const dateText=(d,lang)=>new Intl.DateTimeFormat(lang==='en'?'en-GB':'cs-CZ',{day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(d+'T12:00:00Z'));
const batchAnnex=d=>d.document_type==='state_record_attachment'&&/^doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-/.test(d.id);
export const recordIssueDate=d=>!batchAnnex(d)&&validDate(d.issue_date)?d.issue_date:null;
const issued=recordIssueDate;
// An attachment's covering-letter date is a documented chronology date, never an issue date.
export const recordDisplayDate=d=>hasAttachmentContext(d)?d.timeline_date:
 (godotEventDate(d)!==d.issue_date?godotEventDate(d):issued(d));
function publicationReadbackDate(d){
 const proof=d.publication_verification,at=d.publication_verified_at,day=d.publication_verified_date;
 if(proof?.basis!=='successful_protected_production_append_readback_both_hosts'
   ||!Number.isSafeInteger(proof.workflow_run)||proof.workflow_run<=0
   ||!Number.isSafeInteger(proof.receipt_artifact_id)||proof.receipt_artifact_id<=0
   ||!/^[a-f0-9]{64}$/.test(proof.receipt_json_sha256||'')||!/^[a-f0-9]{64}$/.test(proof.receipt_zip_sha256||'')
   ||!/^[a-f0-9]{40}$/.test(proof.target_revision||'')||!Array.isArray(proof.verified_hosts)
   ||proof.verified_hosts.length!==2||proof.verified_hosts[0]!=='https://cannainsider.eu'||proof.verified_hosts[1]!=='https://www.cannainsider.eu'
   ||!/^[a-f0-9]{64}$/.test(proof.pdf_sha256||'')||proof.pdf_sha256!==d.public?.sha256
   ||!validDate(day)||typeof at!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?Z$/.test(at))return null;
 const stamp=new Date(at);if(!Number.isFinite(stamp.getTime())||stamp.toISOString().slice(0,19)!==at.slice(0,19))return null;
 const parts=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Prague',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(stamp).map(p=>[p.type,p.value]));
 return parts.year+'-'+parts.month+'-'+parts.day===day?day:null;
}
const css='<style id="latest-records-disclosure-css">.latest-records .dated-release{margin:1rem 0}.latest-records .dated-release>h3{margin:0 0 .75rem}.latest-records .latest-record-older{margin:1rem 0}.latest-records .latest-record-older>summary{cursor:pointer;list-style:none;padding:.75rem 1rem;border:1px solid currentColor;font-weight:700;width:fit-content;max-width:100%;box-sizing:border-box}.latest-records .latest-record-older>summary::-webkit-details-marker{display:none}.latest-records .latest-record-older>summary:focus-visible{outline:2px solid currentColor;outline-offset:3px}.latest-records .latest-record-older:not([open]) .latest-close-label,.latest-records .latest-record-older[open] .latest-open-label{display:none}.latest-records .latest-record-dates{font-size:.8rem;margin:0 0 .5rem;line-height:1.4}.latest-records .latest-record-older[open]>.latest-record-older-content{animation:latest-record-reveal .2s ease-out}@keyframes latest-record-reveal{from{opacity:0;transform:translateY(-.3rem)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.latest-records .latest-record-older[open]>.latest-record-older-content{animation:none}}.latest-records .latest-chronology-link{margin:1rem 0 0}</style>';
function bounds(html){
 const re=/<section\b[^>]*\bid="latest-records"[^>]*>/g;const matches=[...html.matchAll(re)];
 if(matches.length!==1)throw Error('Latest records anchor mismatch');
 const start=matches[0].index;const tokens=/<section\b[^>]*>|<\/section\s*>/g;tokens.lastIndex=start;
 let depth=0,m;while((m=tokens.exec(html))){depth+=m[0].startsWith('</')?-1:1;if(!depth)return [start,tokens.lastIndex];}
 throw Error('Latest records section unclosed');
}
// A verified UI bundle, not a new filing or registry item. Fail open: keep all six cards if any exact identity or metadata is absent.
const technicalRoot="doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni", technicalSource="33e5db7f0c5e21b74d8220343abe50b74293513f0ddd5ee281ebd4fb05abead4";
const technicalParts=[["d0dc0e3352bc59959e43feb750965e2c9a430ce97b2d34a5a69c08cd99dd836b",21],["7a56277f04c027867fc6e7fb0b45ca62068f8d946d62f9cc46fa868ceaf4dd0a",27],["b05fbba2cd61452077dc0967fe7addbee4127d47f3ad8a3aade6a206967dfcd9",15],["a4ac9b8563bb8f51ff36e1852926cfe253b5cf51dfd004691efce8a89447e463",15],["4e358291e796bbc686100ffe96a84174fc50ab95761ad43bec6b95cbcfd66349",15],["0b1c9d9c440c36353bdb6fa8e927c2b24639a96b58399295037af4e3fcc3365d",14]];
export function verifiedTechnicalBundle(all,byId=null){
 const docs=new Map(all.map(d=>[d.id,d])),ids=technicalParts.map((_,j)=>j?technicalRoot+"-part-"+String(j+1).padStart(2,"0"):technicalRoot);
 for(let j=0;j<ids.length;j++){
  const d=docs.get(ids[j]),[sha,pages]=technicalParts[j],path="documents/2026-12-15/2026-12-15-ks-brno-29a93-spolecne-doplneni-part-"+String(j+1).padStart(2,"0")+".pdf";
  if(!d||d.release_excluded===true||d.issue_date!=="2026-12-15"||d.reference!=="29 A 93/2026"||d.institution_id!=="CZ-KS-BRN"||d.submission_side!=="outgoing_from_user_or_alliance"||d.document_type!==(j?"user_submission_attachment":"alliance_submission")||(j?(d.parent_document_id!==technicalRoot||d.annex_index!==j):!!d.parent_document_id)||d.public?.source_original_sha256!==technicalSource||d.public?.sha256!==sha||d.public?.source_public_page_count!==pages||safePath(d.public?.pdf,"pdf")!==path)return null;
  if(byId&&(safePath(byId.get(d.id)?.pdf,"pdf")!==path||byId.get(d.id)?.sha256!==sha))return null;
 }
 return ids;
}
function renderLogicalCards(cards,bundle,t){
 if(!bundle||!bundle.every(id=>cards.some(c=>c.id===id)))return cards.map(c=>c.card).join("");
 const map=new Map(cards.map(c=>[c.id,c.card]));return cards.map(c=>c.id===bundle[0]?'<div class="latest-technical-bundle">'+c.card+'<details class="latest-record-older"><summary>'+esc(t("Dalších pět částí jednoho podání · strany 22–107","Five further parts of the same submission · pages 22–107"))+'</summary><div class="latest-record-grid">'+bundle.slice(1).map(id=>map.get(id)).join("")+'</div></details></div>':bundle.includes(c.id)?"":c.card).join("");
}
export function renderLatestRecords(html,documents,lang,{translations={},institutions=[],prefix='/ai-advocate-evidence-lab/',chronologyHref,publicRows}={}){
 const en=lang==='en',t=(cs,e)=>en?e:cs;
 if(!Array.isArray(documents))throw Error('Canonical records required');
 const seen=new Set(),names=new Map(institutions.map(i=>[i.id,i])),all=[];
 for(const d of documents){
  if(d.release_excluded===true)continue;
  if(!/^doc-[a-z0-9-]+$/.test(d.id)||seen.has(d.id))throw Error('Canonical ID invalid or duplicated: '+d.id);
  seen.add(d.id);all.push(d);
 }
 const byId=publicRows?new Map(publicRows.map(d=>[d.id,d])):null;
 if(byId&&(byId.size!==all.length||all.some(d=>!byId.has(d.id))))throw Error('Public canonical membership mismatch');
 const bundle=verifiedTechnicalBundle(all,byId);
 const stateCount=all.filter(godotEligible).length;
 const newest=all.map(recordDisplayDate).filter(Boolean).sort().at(-1);
 const groups=new Map();
 const rows=all.map(d=>({d,date:recordDisplayDate(d)})).sort((a,b)=>(b.date??'').localeCompare(a.date??'')||a.d.id.localeCompare(b.d.id));
 for(const {d,date} of rows){
  const r=byId?.get(d.id);
  const pdf=safePath(r?r.pdf:d.public?.pdf,'pdf'),detail=safePath(r?r.html:d.public?.html,'html');
  // Rows without public PDFs retain an evidence card or an explicit unavailable status; no new publication is implied.
  const titleEn=d.title_en||translations.documents?.[d.id]||r?.title_en;
  const title=String(en?(titleEn||d.user_title||r?.title_cs):(d.user_title||r?.title_cs)||d.id);
  const name=names.get(d.institution_id)||{};
  const authority=en?(translations.institutions?.[d.institution_id]||name.name_en||name.name||name.name_cs):(name.name_cs||name.name);
  const kind=authority||(d.submission_side==='outgoing_from_user_or_alliance'?t('Veřejné podání','Public submission'):t('Evidovaná listina','Recorded document'));
  const otherDates=[];
  const attachment=hasAttachmentContext(d),issue=issued(d);
  if(attachment)otherDates.push(t('Datum průvodní listiny: ','Covering record dated: ')+dateText(d.timeline_date,lang),issue?t('Datum vydání: ','Issue date: ')+dateText(issue,lang):t('Datum vydání nedoloženo','Issue date unknown'));
  if(validDate(d.received_date))otherDates.push(t('Doručeno: ','Received: ')+dateText(d.received_date,lang));
  if(validDate(d.publication_date))otherDates.push(t('Publikováno: ','Published: ')+dateText(d.publication_date,lang));
  const readback=publicationReadbackDate(d);
  if(readback)otherDates.push(t('Zveřejnění ověřeno: ','Publication verified: ')+dateText(readback,lang)+t(' (Praha; nejde o datum prvního zveřejnění)',' (Prague; not the first publication date)'));
  const orderContext=!!issue&&godotEventDate(d)!==issue;
  if(orderContext)otherDates.push(t('Datum vydání rozkazu: ','Order issued: ')+dateText(issue,lang),t('Datum evidence policejní odpovědi: ','Police-response record date: ')+dateText(date,lang));
  const evidenceDate=batchAnnex(d)?d.issue_date:d.timeline_date;
  if(validDate(evidenceDate)&&evidenceDate!==date&&evidenceDate!==d.received_date&&evidenceDate!==d.publication_date)otherDates.push(t('Datum evidence: ','Record date: ')+dateText(evidenceDate,lang));
  if(!attachment&&!date)otherDates.unshift(t('Datum listiny není doloženo','Issue date not documented'));
  const href=pdf||detail;
  const text=esc(title)+(en&&!titleEn?' <small lang="en">(original Czech title)</small>':'');
  const redacted=/generated_public_copy_from_verified_text/.test(d.public?.verification_status||'')||/(?:verejna-kopie|public-copy)\.pdf$/i.test(pdf||'')||/redacted|redigovan/i.test(d.public?.verification_status||'');
  const label=d.public?.source_original_format==='doc'?t('Textový přepis (PDF)','Text reproduction (PDF)'):redacted?t('Veřejná kopie PDF','Public PDF copy'):t('Dokument v PDF','PDF document');
  const card='<article class="latest-record-card" data-document-id="'+esc(d.id)+'"'+(issue?' data-issue-date="'+issue+'"':'')+(attachment?' data-covering-date="'+esc(d.timeline_date)+'"':'')+'><p class="kicker">'+esc((date?dateText(date,lang):t('Datum listiny neznámé','Issue date unknown'))+' · '+kind)+'</p><h3>'+(href?'<a href="'+esc(prefix+href)+'">'+text+'</a>':text)+'</h3>'+(otherDates.length?'<p class="latest-record-dates">'+esc(otherDates.join(' · '))+'</p>':'')+'<p class="latest-record-reference">'+esc(d.reference||t('Bez samostatného č. j.','No separate reference number'))+'</p>'+(pdf?'<a class="latest-record-pdf" href="'+esc(prefix+pdf)+'" target="_blank" rel="noopener">'+label+'</a>':'<span class="latest-record-pending">'+t('PDF není veřejně dostupné','PDF is not publicly available')+'</span>')+'</article>';
  const key=date||'';if(!groups.has(key))groups.set(key,[]);groups.get(key).push({id:d.id,card});
 }
 const blocks=[...groups].map(([date,cards])=>'<section class="state-attachments dated-release recent-release"'+(date?' data-timeline-date="'+date+'"':' data-undated="true"')+'><h3>'+esc(date?dateText(date,lang):t('Listiny bez doloženého data','Records without a documented issue date'))+'</h3><div class="latest-record-grid">'+renderLogicalCards(cards,bundle,t)+'</div></section>');
 const known=[...groups.keys()].filter(Boolean).length,visible=Math.min(3,known);
 const archive=chronologyHref||prefix+(en?'news/04082026-010.html#chronologie':'zpravy/04082026-010.html#chronologie');
 const older=blocks.slice(visible);
 const disclosure=older.length?'<details class="latest-record-older"><summary><span class="latest-open-label">'+t('Zobrazit další ověřené listiny ⌄','Show more verified records ⌄')+'</span><span class="latest-close-label">'+t('Sbalit starší listiny ⌃','Collapse older records ⌃')+'</span></summary><div class="latest-record-older-content">'+older.join('')+'</div></details>':'';
 const total=all.length,pdfs=rows.filter(({d})=>safePath(byId?byId.get(d.id)?.pdf:d.public?.pdf,'pdf')).length;
 const panel='<section id="latest-records" class="latest-records" aria-label="'+t('Nejnovější ověřené listiny','Latest verified records')+'"><header><p class="section-label">'+t('NEJNOVĚJŠÍ OVĚŘENÉ LISTINY','LATEST VERIFIED RECORDS')+'</p><h2>'+t('Kanonická důkazní paměť','Canonical evidence memory')+(newest?' '+t('do ','through ')+esc(dateText(newest,lang)):'')+'</h2><p data-canonical-document-count="'+total+'">'+total+t(' evidovaných listin · ',' recorded documents · ')+stateCount+t(' listin státu a veřejných institucí v Godotu · ',' state and public-institution records in Godot · ')+pdfs+t(' veřejných PDF.',' public PDFs.')+'</p></header>'+blocks.slice(0,visible).join('')+disclosure+'<p class="latest-chronology-link"><a href="'+esc(archive)+'">'+t('Otevřít úplnou chronologii','Open full chronology')+'</a></p></section>';
 const [start,end]=bounds(html);
 let out=html.slice(0,start)+panel+html.slice(end);
 if(!out.includes('id="latest-records-disclosure-css"'))out=out.includes('</head>')?out.replace('</head>',css+'</head>'):css+out;
 return out;
}
