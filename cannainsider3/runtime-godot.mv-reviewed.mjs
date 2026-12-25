// A read-only view over the active D1 release. No cache, mutation, extra store,
// PDF downloads or dates/relationships inferred from a title or a filename.
import {assertRegistryIdentity} from './runtime-registry-contract.mjs';
const IN='incoming_from_state_or_public_institution',OUT='outgoing_from_user_or_alliance';
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const demand=(v,m)=>{if(!v)throw Error('Godot: '+m);};
const ID=/^doc-[a-z0-9-]+$/;
const PDF=/^documents\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.pdf$/;
const evidence=/^listiny\/[A-Za-z0-9_-][A-Za-z0-9_.-]*\.html$/;
const prefix='/ai-advocate-evidence-lab/';
function norm(x){return typeof x==='string'?x.replace(/^\/ai-advocate-evidence-lab\//,'').replace(/^\/web\//,'').replace(/^\//,''):'';}
function validDate(v){return typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;}
const cmp=(a,b)=>String(b.issue_date||'').localeCompare(String(a.issue_date||''))||a.id.localeCompare(b.id);
// The order's issue date (2021) is evidenced separately from the 2026 receipt event.
// Never infer a general chronology date from a filename or arbitrary timeline field.
const orderId='doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021';
const orderHash='e48f9ef213cc03f3151cf5cf863d6a79e4d510e2d039e3d8aa5b792df7ec2c14';
export function godotEventDate(d){
 if(d.id===orderId&&d.issue_date==='2021-11-11'&&d.received_date==='2026-08-20'
   &&d.timeline_date===d.received_date&&d.timeline_date_basis==='recorded_received_date_and_covering_police_reply_not_issue_date'
   &&d.issue_date_evidence?.basis==='verified_public_text_transcription_not_original'
   &&d.issue_date_evidence?.page===1&&d.issue_date_evidence?.quote==='ze dne 11. listopadu 2021,'
   &&d.issue_date_evidence?.pdf_sha256===orderHash&&d.public?.sha256===orderHash
   &&d.public?.pdf==='documents/report-04082026-010/67-krpt-priloha-rr-ku-54-2021.pdf'
   &&d.public?.verification_status==='generated_public_copy_from_verified_text; not_byte_identical_original')
  return d.timeline_date;
 return d.issue_date;
}
export function godotEligible(d){const event=godotEventDate(d);return d.submission_side===IN&&d.document_type!=='state_record_attachment'&&validDate(event)&&event>='2026-05-01'&&d.release_excluded!==true;}
const eventCmp=(a,b)=>String(godotEventDate(b)||'').localeCompare(String(godotEventDate(a)||''))||a.id.localeCompare(b.id);

const relationTarget=r=>r.target_id||r.document_id||r.target;
const relationType=r=>r.type||r.relation_type;
// A11: raw direction and semantic meaning are different. Only an explicit
// canonical, exact PDF/page-bound relation annotation can establish the latter.
const semanticLabels=Object.freeze({
 DIRECT_DECISION:['response','Rozhodnutí o návrhu','Decision on request'],
 DIRECT_RESPONSE:['response','Přímá odpověď','Direct response'],
 DIRECT_RESPONSE_MULTI:['response','Společná reakce na více podání','Joint response to multiple filings'],
 PARTIAL_RESPONSE:['response','Dílčí odpověď','Partial response'],
 PROCEDURAL_STEP:['procedure','Procesní krok','Procedural step'],
 PARTIAL_ROUTING:['procedure','Dílčí postoupení','Partial referral'],
 ROUTING:['procedure','Postoupení pro nepříslušnost','Referral for lack of competence'],
 PROCEDURAL_ACK:['procedure','Potvrzení přijetí / evidence','Acknowledgement / registration'],
 PROCEDURAL_REPLY:['procedure','Procesní vyjádření','Procedural reply'],
 PROCEDURAL_SUPPLEMENT:['procedure','Procesní doplnění','Procedural supplement'],
 REMEDY_SUPPLEMENT:['procedure','Doplnění opravného prostředku','Supplement to an existing remedy'],
 SUPERVISORY_REQUEST:['procedure','Žádost o dohled / přezkum','Request for supervision / review'],
 FORMAL_REMEDY:['remedy','Formální opravný prostředek','Formal remedy'],
 JUDICIAL_CHALLENGE:['remedy','Žaloba proti rozhodnutí','Action challenging a decision'],
 PROCEDURAL_COMPLAINT:['remedy','Procesní stížnost','Procedural complaint'],
 OBJECTION_TO_HANDLING:['remedy','Námitka postupu','Objection to handling'],
 RECAPITULATION:['context','Rekapitulace / souvislost','Recapitulation / context'],
 EVIDENCE_CONTEXT:['context','Důkazní souvislost','Evidentiary context']
});
const stateSemantics=new Set(['DIRECT_DECISION','DIRECT_RESPONSE','DIRECT_RESPONSE_MULTI','PARTIAL_RESPONSE','PROCEDURAL_STEP','PARTIAL_ROUTING','ROUTING','PROCEDURAL_ACK','RECAPITULATION']);
const ownSemantics=new Set(['PROCEDURAL_REPLY','PROCEDURAL_SUPPLEMENT','REMEDY_SUPPLEMENT','SUPERVISORY_REQUEST','FORMAL_REMEDY','JUDICIAL_CHALLENGE','PROCEDURAL_COMPLAINT','OBJECTION_TO_HANDLING','EVIDENCE_CONTEXT']);
export function reviewedGodotSemantic(state,other,field){
 const unknown={group:'unknown',semantic:null,evidence:null};
 const all=state.godot_relation_evidence_v1;
 if(!Array.isArray(all)||all.length>200)return unknown;
 const matches=all.filter(x=>x?.related_id===other.id&&x?.field===field);
 if(matches.length!==1)return unknown;
 const a=matches[0],allowed=field==='reaction'?stateSemantics:field==='remedy'?ownSemantics:null;
 if(a.basis!=='source_page_review' || !allowed?.has(a.semantic) || !Object.hasOwn(semanticLabels,a.semantic))return unknown;
 const w=a.witness,rest=a.other;
 if(!w||!rest||w.document_id===rest.document_id)return unknown;
 // A judicial challenge must be witnessed by the actual challenging pleading.
 if(a.semantic==='JUDICIAL_CHALLENGE'&&w.document_id!==other.id)return unknown;
 // The actual witness can be either endpoint; never infer it from direction.
 const docs=new Map([[state.id,state],[other.id,other]]),wd=docs.get(w.document_id),rd=docs.get(rest.document_id);
 const valid=(e,d)=>d&&d.release_excluded!==true&&PDF.test(d.public?.pdf||'')&&/^[a-f0-9]{64}$/.test(e.pdf_sha256||'')&&d.public.sha256===e.pdf_sha256;
 if(!valid(w,wd)||!valid(rest,rd)||!Number.isInteger(w.page)||w.page<1||
    (Number.isInteger(wd.public.source_public_page_count)&&w.page>wd.public.source_public_page_count))return unknown;
 return {group:semanticLabels[a.semantic][0],semantic:a.semantic,evidence:{document_id:wd.id,pdf:wd.public.pdf,page:w.page}};
}
export function projectGodot(canonical,unified,institutions){
 assertRegistryIdentity(canonical,unified);
 demand(Array.isArray(institutions),'institution registry unavailable');
 const names=new Map(institutions.map(i=>[i.id,i]));
 demand(names.size===institutions.length,'duplicate institution');
 const byId=new Map(canonical.documents.map(d=>[d.id,d]));
 const rows=canonical.documents.filter(godotEligible).sort(eventCmp);
 const rowIds=new Set(rows.map(d=>d.id));
 const sources=new Map(rows.map(d=>[d.id,new Set()])),remedies=new Map(rows.map(d=>[d.id,new Set()]));
 const own=id=>byId.get(id)?.submission_side===OUT&&byId.get(id)?.release_excluded!==true;
 for(const row of rows){
  demand(ID.test(row.id)&&typeof row.institution_id==='string'&&/^[A-Za-z0-9_-]+$/.test(row.institution_id)&&typeof row.user_title==='string'&&row.user_title.trim(),'unresolved row identity');
  for(const r of row.relations||[]){const to=relationTarget(r);if(relationType(r)==='reakce_na'&&own(to))sources.get(row.id).add(to);}
 }
 for(const doc of canonical.documents){
  if(!own(doc.id))continue;
  for(const r of doc.relations||[]){const to=relationTarget(r);if(!rowIds.has(to))continue;const typ=relationType(r);if(typ==='podani_na_ktere_organ_reaguje')sources.get(to).add(doc.id);if(typ==='reakce_na')remedies.get(to).add(doc.id);}
 }
 const resolve=(map,id)=>[...map.get(id)].map(x=>byId.get(x)).sort(cmp);
 return {rows:rows.map(d=>({doc:d,institution:names.get(d.institution_id)||{id:d.institution_id,missing:true},sources:resolve(sources,d.id),remedies:resolve(remedies,d.id)})),byId};
}
const td=/<td\b[^>]*>([\s\S]*?)<\/td>/g;
const anchors=/<a\b[^>]*\bhref="([^"]+)"[^>]*>[\s\S]*?<\/a>/g;
const relSpan=/<span\b[^>]*\bdata-related-document-id="([^"]+)"[^>]*>([\s\S]*?)<\/span>/g;
function priorText(markup){markup=markup.replace(/<small class="state-love-semantic"[^>]*>[\s\S]*?<\/small>/g,'');const start=markup.search(/<a\b/i);return (start<0?markup:markup.slice(0,start)).trim().replace(/\s*·\s*$/,'');}
function historicalCell(markup){return {text:priorText(markup),links:[...markup.matchAll(anchors)].map(x=>x[1])};}
function parseHistoricRows(body,lang){
 // The previously audited English HTML has one malformed relation cell in
 // every row: repair that *exact* syntax, never a generic HTML rewrite.
 body=body.replaceAll('<td class="state-love-relation-cell"<span','<td class="state-love-relation-cell"><span');
 const rows=[...body.matchAll(/<tr\b[^>]*>[\s\S]*?<\/tr>/g)];
 demand(rows.length>0&&rows.map(x=>x[0]).join('').replace(/\s/g,'')===body.replace(/\s/g,''),'unexpected historical table markup');
 const map=new Map(), attr=lang==='en'?'data-document-id':'data-state-love-id';
 for(const [row] of rows){
  const id=new RegExp('\\b'+attr+'="([^"]+)"').exec(row)?.[1];
  demand(ID.test(id||'')&&!map.has(id),'invalid or duplicate historical ID');
  const anchor=/<tr\s+id="([^"]+)"/.exec(row)?.[1];
  demand(anchor===(lang==='en'?'en-':'')+id,'historical anchor mismatch');
  const cells=[...row.matchAll(td)].map(x=>x[1]);
  demand(cells.length===7,'historical row column count');
  const relations=(c)=>{const a=[...c.matchAll(relSpan)];demand(new Set(a.map(x=>x[1])).size===a.length,'duplicate historical relation');return new Map(a.map(x=>[x[1],historicalCell(x[2])]));};
  map.set(id,{rank:map.size,main:historicalCell(cells[4]),authority:cells[2],sources:relations(cells[5]),remedies:relations(cells[6])});
 }
 return map;
}
function formatDate(date,en){return validDate(date)?new Intl.DateTimeFormat(en?'en-GB':'cs-CZ',{day:'numeric',month:en?'long':'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(date+'T12:00:00Z')):(en?'Date not established':'Datum nedoloženo');}
function chooseLink(doc,prior,en){
 const pdf=norm(doc.public?.pdf);
 if(pdf){demand(PDF.test(pdf)&&!pdf.split('/').includes('..')&&/^[a-f0-9]{64}$/.test(doc.public?.sha256||''),'invalid canonical PDF');return '<a href="'+prefix+esc(pdf)+'" target="_blank" rel="noopener">'+(en?'PDF document':'Dokument v PDF')+'</a>';}
 const html=norm(doc.public?.html);
 if(html){demand(evidence.test(html),'invalid public evidence path');return '<a href="'+prefix+esc(html)+'">'+(en?'Evidence page (no public PDF)':'Evidenční stránka (PDF nezveřejněno)')+'</a>';}
 // Preserve only previously published, ID-exact historical evidence links;
 // never synthesize an evidence URL from a new record or imply PDF access.
 if(prior?.links.some(x=>norm(x)==='listiny/'+doc.id+'.html'))return '<a href="'+prefix+'listiny/'+esc(doc.id)+'.html">'+(en?'Historical evidence page (no public PDF)':'Historická evidenční stránka (PDF nezveřejněno)')+'</a>';
 return '<span class="state-love-empty">'+(en?'No public PDF':'PDF nezveřejněno')+'</span>';
}
function title(doc,en){
 if(en&&!doc.title_en)return '<span lang="cs">'+esc(doc.user_title||doc.id)+'</span> <small lang="en">(Czech original title)</small>';
 return esc(en?doc.title_en:doc.user_title);
}
function mainCell(doc,old,en){
 let label=old?.main.text||title(doc,en);
 let result=label+' · '+chooseLink(doc,old?.main,en);
 // The exact reviewed historical OKTE annex source remains a separate link;
 // every other link in this cell is the canonical primary document above.
 const annex='listiny/2026-11-02-evidence-krpm.html#okte-originaly';
 if(doc.id==='doc-cz-pcr-krpo-2026-10-30-krpm-145410-2'&&old?.main.links.some(p=>norm(p)===annex))result+=' · <a href="'+prefix+annex+'">'+(en?'10 OKTE annexes':'10 příloh OKTE')+'</a>';
 return result;
}
function related(state,field,items,prior,en){
 if(!items.length)return '<span class="state-love-empty">'+(en?'No evidenced link':'Vazba nedoložena')+'</span>';
 return items.map(d=>{
  const old=prior?.get(d.id),text=old?.text||'<b>'+esc(formatDate(d.issue_date,en))+'</b> · '+title(d,en);
  const a=reviewedGodotSemantic(state,d,field),label=a.semantic?semanticLabels[a.semantic][en?2:1]:(en?'Meaning not established':'Význam vazby nedoložen');
  // The main or related canonical PDF link is already present. Do not
  // introduce a second unverified relation link or a #page URL that the
  // Explorer source-link validation correctly rejects.
  const proof=a.evidence?' · '+esc(a.evidence.document_id===state.id?(en?'Evidence: authority document, p. ':'Důkaz: listina orgánu, str. '):(en?'Evidence: related filing, p. ':'Důkaz: související podání, str. '))+a.evidence.page:'';
  const proofAttrs=a.evidence?' data-witness-document-id="'+esc(a.evidence.document_id)+'" data-witness-page="'+a.evidence.page+'"':'';
  return '<span class="state-love-related" data-related-document-id="'+esc(d.id)+'" data-relation-group="'+esc(a.group)+'">'+text+' · '+chooseLink(d,old,en)+'<br><small class="state-love-semantic"'+proofAttrs+'>'+esc(label)+proof+'</small></span>';
 }).join('<br>');
}
function name(row,prior,en){
 if(prior?.authority)return prior.authority;
 const i=row.institution;if(i.missing)return esc(i.id)+' <small>'+(en?'Institution name not in the dictionary':'Název orgánu není ve slovníku')+'</small>';if(en&&!i.name_en)return '<span lang="cs">'+esc(i.name_cs||i.name||i.id)+'</span>';
 return esc(en?i.name_en:i.name_cs||i.name||i.id);
}
function renderRow(row,number,prior,en){const d=row.doc,event=godotEventDate(d),context=event!==d.issue_date;return '<tr id="'+(en?'en-':'')+esc(d.id)+'" '+(en?'data-document-id':'data-state-love-id')+'="'+esc(d.id)+'" data-row-number="'+number+'" data-issue-date="'+esc(d.issue_date)+'"'+(context?' data-event-date="'+esc(event)+'"':'')+' data-submission-side="'+IN+'"><td class="slalom-number">'+number+'</td><td><time datetime="'+esc(event)+'">'+esc(formatDate(event,en))+'</time>'+(context?'<small> '+(en?'Evidence/receipt date; order issued ':'Datum evidence/doručení; rozkaz vydán ')+esc(formatDate(d.issue_date,en))+'</small>':'')+'</td><td>'+name(row,prior,en)+'</td><td>'+esc(d.reference|| (en?'No verified reference':'Bez ověřené značky'))+'</td><td>'+mainCell(d,prior,en)+'</td><td class="state-love-relation-cell">'+related(d,'reaction',row.sources,prior?.sources,en)+'</td><td class="state-love-relation-cell">'+related(d,'remedy',row.remedies,prior?.remedies,en)+'</td></tr>';}
export function attachLiveGodot(html,canonical,unified,institutions,lang){
 const en=lang==='en', table=en?'en-chronology-list':'chronologie-seznam';
 const begin=html.indexOf('<table id="'+table+'"');if(begin<0)return html;
 demand(html.indexOf('<table id="'+table+'"',begin+1)<0,'duplicate Godot table');
 const end=html.indexOf('</table>',begin);demand(end>begin,'table boundary');
 const tableHtml=html.slice(begin,end), body=/<tbody>([\s\S]*?)<\/tbody>/.exec(tableHtml);demand(body,'missing tbody');
 // Keep the seven historic columns and exact membership, but do not label
 // every outgoing raw relation as a formal remedy, or a reference as a reply.
 const headings=en?[['What the authority responded to','Related filings (authority → filing)'],['Objection / remedy','Related filings (filing → authority)']]:[['Na co orgán reaguje','Vazby na podání (orgán → podání)'],['Námitka / opravný prostředek','Navazující podání (podání → orgán)']];
 const historic=parseHistoricRows(body[1],lang),projection=projectGodot(canonical,unified,institutions);const ids=new Set(projection.rows.map(r=>r.doc.id));
 // Exact documented reclassification of the historical MV misidentification.
 // The existing frozen historical row is retained in source; only its incorrect
 // current Godot membership can be retired, after the protected metadata delta.
 const correctedId='doc-cz-mv-2026-07-15-mv-108890-3-tp-2026';
 const correctedDigest='a37a255eafefdb32f59976422b1f75c88e020d0d44efb610f4e160c7b2066a14';
 const correctedPath='documents/report-04082026-010/podnet-uoou-prezkum-mv-ku-2026-07-15.pdf';
 const retired=id=>{
  if(id!==correctedId) return false;
  const d=projection.byId.get(id), h=historic.get(id), r=d?.recipients, e=r?.[0]?.recipient_evidence_v1;
  return d?.public?.sha256===correctedDigest&&d.public.pdf===correctedPath&&
   d.issue_date==='2026-07-15'&&d.received_date===null&&d.reference===null&&
   d.document_type==='user_submission'&&d.submission_side===OUT&&d.submission_side_basis==='explicit_document_authorship'&&d.institution_id==='CZ-EKK'&&
   d.title_en==='Request to initiate review proceedings before the Office for Personal Data Protection against decision MV-108890-3/TP-2026 (with earlier filings)'&&
   Array.isArray(r)&&r.length===1&&r[0].institution_id==='CZ-UOOU'&&r[0].role==='primary'&&r[0].reference===''&&
   e?.basis==='source_page_review'&&e.pdf_sha256===correctedDigest&&e.page===1&&
   Array.isArray(d.relations)&&!d.relations.length&&!h.sources.size&&!h.remedies.size&&
   h.main.links.some(x=>norm(x)===correctedPath);
 };
 demand([...historic.keys()].every(id=>ids.has(id)||retired(id)),'historical membership missing from active registry');
 // Fail closed on any loss of a previously published relation. A new
 // relationship must come exclusively from the active release's exact metadata.
 for(const r of projection.rows){const h=historic.get(r.doc.id);if(!h)continue;demand([...h.sources.keys()].every(id=>r.sources.some(d=>d.id===id))&&[...h.remedies.keys()].every(id=>r.remedies.some(d=>d.id===id)),'historical relation absent from active registry');}
 // Both languages use the same event-date/ID comparator; historical display rank
 // is not evidence of intra-day order and must not affect live numbering.
 const ordered=projection.rows;
 const n=ordered.length, replaced=tableHtml.replace(body[0],()=>'<tbody>'+ordered.map((r,i)=>renderRow(r,n-i,historic.get(r.doc.id),en)).join('')+'</tbody>').replace(/data-english-chronology-count="\d+"/,'data-english-chronology-count="'+n+'"');
 let rendered=replaced;
 for(const [oldHeading,newHeading] of headings)rendered=rendered.replace('<th scope="col">'+oldHeading+'</th>','<th scope="col">'+newHeading+'</th>');
 const reclassification=historic.has(correctedId)&&!ids.has(correctedId)&&retired(correctedId)
  ? '<p class="state-love-reclassification" data-reclassified-document-id="'+correctedId+'">'+(en?'Correction: the record referring to MV-108890-3/TP-2026 is a petition addressed to the Office for Personal Data Protection, not the Ministry decision itself. It is now classified as an outgoing filing. Dispatch and delivery are not independently established.':'Oprava: záznam odkazující na MV-108890-3/TP-2026 je podnět adresovaný ÚOOÚ, nikoli samotné rozhodnutí ministerstva. Nyní je zařazen jako odchozí podání. Odeslání ani doručení nejsou nezávisle doloženy.')+' <a href="'+prefix+correctedPath+'">'+(en?'Unchanged public PDF':'Nezměněné veřejné PDF')+'</a></p>':'';
 let result=html.slice(0,begin)+reclassification+rendered+html.slice(end);
 // Only Godot's named copy, never Slalom's count or an unrelated number.
 result=result.replace(/\b\d+ (responses of state love|reakcí státní lásky|source-linked Czech public records|source-linked records)\b/g,(_,label)=>n+' '+label);
 return result;
}

// Never show a stale frozen table as an up-to-date projection when the D1
// snapshot, identity or row validation fails. Keep historical links accessible.
export function godotUnavailable(html,lang){
 const en=lang==='en',id=en?'en-chronology-list':'chronologie-seznam';
 const text=en?'Live Godot temporarily unavailable; the following is the historical archive, not the current complete registry.':'Živý Godot je dočasně nedostupný; níže je historický archiv, nikoli aktuální úplný registr.';
 return html.replace('<table id="'+id+'"','<p role="status" class="godot-archive-warning">'+esc(text)+'</p><table id="'+id+'"');
}

// The immutable article may already contain the attachment as a reviewed
// archive card or list item. Compare its exact public identity before asking
// the existing attachment renderer to add *only* undisplayed items.
export function canonicalForUnrenderedAttachments(html,canonical){
 const begin='<!-- LIVE-PUBLISHED-ATTACHMENTS:BEGIN -->',end='<!-- LIVE-PUBLISHED-ATTACHMENTS:END -->';
 const a=html.indexOf(begin),b=html.indexOf(end);let historic=html;
 if(a>=0||b>=0){demand(a>=0&&b>a&&html.indexOf(begin,a+begin.length)<0,'attachment panel boundary');historic=html.slice(0,a)+html.slice(b+end.length);}
 const byId=new Map(canonical.documents.map(d=>[d.id,d])),rendered=new Set();
 const matches=[...historic.matchAll(/<(li|article)\b[^>]*\bdata-attachment-id="([^"]+)"[^>]*>[\s\S]*?<\/\1>/g)];
 demand(matches.length===(historic.match(/\bdata-attachment-id="/g)||[]).length,'unexpected attachment card markup');
 for(const [markup,tag,id] of matches){const d=byId.get(id),pdf=norm(d?.public?.pdf);demand(!rendered.has(id)&&ID.test(id)&&PDF.test(pdf)&&/^[a-f0-9]{64}$/.test(d.public.sha256||'')&&[...markup.matchAll(anchors)].some(m=>norm(m[1])===pdf),'historical attachment identity mismatch');rendered.add(id);}
 return {...canonical,documents:canonical.documents.filter(d=>!rendered.has(d.id))};
}
// A newly approved D1 annex does not need a legacy origin label or an
// inferred covering/receipt date. Keep the existing legacy panel intact.
export function attachExplicitLiveAnnexes(html,canonical,unified,lang){
 assertRegistryIdentity(canonical,unified);
 const en=lang==='en',begin='<!-- LIVE-EXPLICIT-ANNEXES:BEGIN -->',end='<!-- LIVE-EXPLICIT-ANNEXES:END -->';
 const a=html.indexOf(begin),b=html.indexOf(end);
 if(a>=0||b>=0){demand(a>=0&&b>a&&html.indexOf(begin,a+begin.length)<0,'explicit annex panel boundary');html=html.slice(0,a)+html.slice(b+end.length);}
 const byId=new Map(canonical.documents.map(d=>[d.id,d]));
 const rendered=new Set([...html.matchAll(/\bdata-attachment-id="([^"]+)"/g)].map(m=>m[1]));
 const rows=canonical.documents.filter(d=>d.document_type==='state_record_attachment'&&d.submission_side===IN&&d.release_excluded!==true&&!rendered.has(d.id)&&d.public?.verification_status==='published'&&typeof d.public.approval_receipt==='string'&&d.public.approval_receipt.trim()&&d.parent_document_id&&
    (d.relations||[]).some(r=>relationType(r)==='priloha_k'&&relationTarget(r)===d.parent_document_id));
 const exactPdf=d=>PDF.test(norm(d?.public?.pdf))&&/^[a-f0-9]{64}$/.test(d?.public?.sha256||'');
 const items=rows.sort(cmp).map(d=>{
  const parent=byId.get(d.parent_document_id);
  demand(ID.test(d.id)&&ID.test(d.parent_document_id)&&parent&&parent.id!==d.id&&parent.release_excluded!==true&&parent.submission_side===IN&&parent.document_type!=='state_record_attachment'&&exactPdf(d)&&validDate(d.issue_date)&&typeof d.user_title==='string'&&d.user_title.trim()&&typeof d.title_en==='string'&&d.title_en.trim()&&(d.annex_index==null||Number.isSafeInteger(d.annex_index)&&d.annex_index>0),'explicit annex identity');
  const label=(en?'Issue date: ':'Datum vydání: ')+d.issue_date;
  const parentLabel=en?'Parent document':'Rodičovská listina';
  const parentTitle=title(parent,en);
  const parentAnchor=(en?'en-':'')+parent.id;
  const parentLink=html.includes('id="'+parentAnchor+'"')?'<a href="#'+esc(parentAnchor)+'">'+parentTitle+'</a>':exactPdf(parent)?'<a href="'+prefix+esc(norm(parent.public.pdf))+'">'+parentTitle+'</a>':parentTitle;
  return '<li data-attachment-id="'+esc(d.id)+'">'+(d.annex_index==null?'':esc((en?'Annex ':'Příloha ')+d.annex_index)+': ')+'<a href="'+prefix+esc(norm(d.public.pdf))+'">'+title(d,en)+'</a> <span>('+esc(label)+')</span> · '+esc(parentLabel)+': '+parentLink+'</li>';
 }).join('');
 if(!items)return html;
 const anchor=/<main(?:\s[^>]*)?>/;
 demand(anchor.test(html),'explicit annex article boundary');
 const panel=begin+'<section class="state-attachments"><h3>'+(en?'Additional verified attachments':'Další ověřené přílohy')+'</h3><p>'+(en?'Separate from standalone state records. Date of issue alone is not evidence of delivery.':'Mimo počet samostatných státních listin. Datum vydání samo neprokazuje doručení.')+'</p><ul>'+items+'</ul></section>'+end;
 return html.replace(anchor,m=>m+panel);
}

export function attachmentsUnavailable(html,lang){const text=lang==='en'?'Additional live attachments could not be verified; existing archive attachments remain accessible.':'Další živé přílohy se nepodařilo ověřit; archivní přílohy zůstávají dostupné.';return html.replace(/<main(?:\s[^>]*)?>/,m=>m+'<p role="status">'+esc(text)+'</p>');}
