// Cloudflare read-only adapter for the exact shared GitHub projection.
// Existing live public identities, not mutable HTML or the frozen build manifest,
// are authoritative. No writes, new PDF audit, or origin network fetch.
import {projectSlalom} from './runtime-justice-slalom-projection.mjs';
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
const require=(ok,msg)=>{if(!ok)throw Error('Live slalom: '+msg);};
export function projectLiveSlalom(base,canonical,unified,institutions){
 const docs=canonical.documents, rows=unified.documents;
 require(Array.isArray(docs)&&Array.isArray(rows),'registry shape');
 const byId=new Map(rows.map(d=>[d.id,d]));
 require(byId.size===rows.length&&docs.length===rows.length&&new Set(docs.map(d=>d.id)).size===docs.length,'registry identity');
 const paths=[];
 const verifiedDocs=docs.map(d=>{
  const u=byId.get(d.id);require(u,'missing live identity');
  if(!d.public?.pdf)return d;
  if(u.pdf!=='/'+d.public.pdf||u.sha256!==d.public.sha256||!/^[a-f0-9]{64}$/.test(u.sha256||''))return {...d,public:{...d.public,verification_status:'unverified_live_identity'}};
  paths.push(d.public.pdf);
  // A native row is admitted only by the existing live publication identity.
  // Its reviewed recipients remain required by the shared projection.
  if(u.origin==='fastpublish'&&d.public.verification_status==='native_publication_registry')
   return {...d,public:{...d.public,verification_status:'published'}};
  return d;
 });
 const p=projectSlalom({documents:verifiedDocs},base,{public_pdf_links:paths},{institutions});
 const native_row_ids=base.rows.filter(r=>byId.get(r.document_id)?.origin==='fastpublish').map(r=>r.id);
 const state={...base,filings:p.filings,rows:p.rows,native_row_ids,projection_new_rows:p.rows.length-base.rows.length,projection_pending_count:p.pending.length};
 // A view-only diagnostic, intentionally not serialized into the exact D1
 // public receipt schema. Existing projection_pending_count remains unchanged.
 const summary=Object.create(null);for(const item of p.pending)summary[item.reason]=(summary[item.reason]||0)+1;
 Object.defineProperty(state,'projection_pending_summary',{value:Object.freeze(summary),enumerable:false});
 return state;
}
const roleNames={copy:['Na vědomí','Copy'],simultaneous:['Současně','Also addressed'],through:['Prostřednictvím','Via']};
function renderRow(r,lang,anchor){
 const en=lang==='en',t=(cs,enText)=>en?enText:cs;
 const date=new Intl.DateTimeFormat(en?'en-GB':'cs-CZ',{day:'numeric',month:en?'long':'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(r.date+'T12:00:00Z'));
 const kind=r.pdf_kind==='original'||r.pdf_kind==='verified_byte_identical_original';
 const role=roleNames[r.role];
 const detail=(r.recipient_unit_cs?'<br><small lang="cs">'+esc(r.recipient_unit_cs)+'</small>':'')+(r.recipient_basis==='owner_attestation'?'<br><small>'+esc(t('Adresát dle potvrzení autora; doručení nedoloženo','Addressee confirmed by author; delivery not established'))+'</small>':'');
 const sourceDetail=r.recipient_basis==='source_page_review'&&r.recipient_source_sha256===r.pdf_sha256&&Number.isInteger(r.recipient_source_page)&&r.recipient_source_page>0?'<br><small>'+esc(t('Adresát doložen v listině, str. ','Addressee evidenced in document, p. '))+r.recipient_source_page+' · '+esc(t('Odeslání a doručení nezávisle neověřeno','Dispatch and delivery not independently verified'))+'</small>':'';
 const relatedRef=sourceDetail&&r.related_reference?'<br><small>'+esc(t('Související správní č. j.: ','Related administrative references: '))+esc(r.related_reference)+'</small>':'';
 const subject=en&&!r.subject_en?'<span lang="cs">'+esc(r.subject_cs)+' <small lang="en">(Czech original title)</small></span>':esc(en?r.subject_en:r.subject_cs);
 return '<tr'+(anchor?' id="'+esc(r.document_id)+'"':'')+' data-slalom-id="'+esc(r.id)+'" data-row-number="'+r.number+'" data-document-id="'+esc(r.document_id)+'" data-recipient-id="'+esc(r.recipient_id)+'" data-filing-date="'+esc(r.date)+'"><td class="slalom-number">'+r.number+'</td><td><time datetime="'+esc(r.date)+'">'+esc(date)+'</time></td><td>'+esc(en?r.recipient_en:r.recipient_cs)+(role?'<small class="slalom-role">'+esc(role[en?1:0])+'</small>':'')+detail+sourceDetail+'</td><td>'+esc(r.reference||t('Bez ověřeného č. j.','No verified reference'))+relatedRef+'</td><td>'+subject+' <a href="/ai-advocate-evidence-lab/'+esc(r.pdf)+'" target="_blank" rel="noopener">'+(kind?t('Původní PDF','Original PDF'):t('Veřejná kopie PDF','Public PDF copy'))+'</a></td></tr>';
}
export function attachProjectedSlalom(html,reg,lang){
 const begin='<!-- JUSTICE-SLALOM:BEGIN -->',end='<!-- JUSTICE-SLALOM:END -->';
 const a=html.indexOf(begin),b=html.indexOf(end);
 if(a<0&&b<0)return html;
 require(a>=0&&b>a&&html.indexOf(begin,a+begin.length)<0,'section boundary');
 let section=html.slice(a,b);
 const body=/<tbody>([\s\S]*?)<\/tbody>/.exec(section);
 const intro=/<p class="justice-slalom-intro">[\s\S]*?<\/p>/.exec(section);
 require(body&&intro,'missing table');
 const old=new Map(),byId=new Map(reg.rows.map(r=>[r.id,r]));
 require(byId.size===reg.rows.length,'duplicate projected row');
 const matches=[...body[1].matchAll(/<tr\b[^>]*>[\s\S]*?<\/tr>/g)];
 require(matches.map(m=>m[0]).join('').replace(/\s/g,'')===body[1].replace(/\s/g,''),'unexpected historical table markup');
 for(const [markup] of matches){
  const key=/\bdata-slalom-id="([^"]+)"/.exec(markup)?.[1],r=byId.get(key);
  require(r&&!old.has(key),'unknown or duplicate historical row');
  require(markup.includes('data-document-id="'+r.document_id+'"')&&markup.includes('data-filing-date="'+r.date+'"')&&markup.includes('data-recipient-id="'+r.recipient_id+'"'),'historical identity mismatch');
  require(markup.includes('/'+r.pdf+'"'),'historical PDF path mismatch');
  old.set(key,markup);
 }
 // Every historic non-native, non-projected row must be retained. Articles
 // have the frozen 281 rows; the native row is generated here as needed.
 const nativeIds=new Set(reg.native_row_ids||[]);
 require(reg.rows.every(r=>old.has(r.id)||r.projection_only||nativeIds.has(r.id)),'missing historical row');
 const anchored=new Set([...html.matchAll(/(?:^|\s)id="([^"]+)"/g)].map(m=>m[1]));
 const output=reg.rows.map(r=>{
  if(old.has(r.id)){
   const h=old.get(r.id);
   require(/\bdata-row-number="\d+"/.test(h)&&/<td class="slalom-number">\d+<\/td>/.test(h),'historical numbering');
   // One source-bound existing row may reconcile a misplaced administrative
   // reference. Preserve its identity/anchor, never append a replacement row.
   if(r.recipient_basis==='source_page_review'&&r.recipient_source_sha256===r.pdf_sha256&&Number.isInteger(r.recipient_source_page)&&r.recipient_source_page>0&&r.reference===''&&typeof r.related_reference==='string'&&r.related_reference){
    require(h.includes(esc(r.related_reference)),'historical reconciled reference differs');
    return renderRow(r,lang,h.includes(' id="'+r.document_id+'"'));
   }
   return h.replace(/\bdata-row-number="\d+"/,'data-row-number="'+r.number+'"').replace(/<td class="slalom-number">\d+<\/td>/,'<td class="slalom-number">'+r.number+'</td>');
  }
  const anchor=!anchored.has(r.document_id);if(anchor)anchored.add(r.document_id);
  return renderRow(r,lang,anchor);
 }).join('');
 const en=lang==='en';
 let label=en?reg.filings+' filings · '+reg.rows.length+' numbered addressee entries · since 1 July 2026. Each row has one PDF link; public copies are labeled. The document date alone does not establish dispatch or delivery.':reg.filings+' podání · '+reg.rows.length+' číslovaných řádků podle adresáta · od 1. července 2026. V každém řádku je jeden odkaz na PDF; veřejné kopie jsou označeny. Datum listiny není samo o sobě dokladem odeslání nebo doručení.';
 const pending=reg.projection_pending_summary;
 if(pending){
  const invalidEvidence=pending.recipient_evidence_invalid||0;
  const recipient=(pending.recipient_metadata_missing||0)+(pending.recipient_metadata_incomplete||0)+invalidEvidence,attachment=pending.not_independent_submission||0,pdf=pending.no_verified_public_pdf||0,other=reg.projection_pending_count-recipient-attachment-pdf;
  const evidenceNote=invalidEvidence?(en?` (${invalidEvidence} with invalid source-page addressee evidence)`:` (${invalidEvidence} s vadným důkazem adresáta)`):'';
  if(reg.projection_pending_count>0)label+=en?` Not included: ${recipient} awaiting verified recipient metadata${evidenceNote}; ${attachment} attachment/other non-independent records; ${pdf} without a verified public PDF; ${other} other checks. No recipients inferred.`:` Nezařazeno: ${recipient} čeká na ověřené adresáty${evidenceNote}; ${attachment} příloh/jiných nesamostatných listin; ${pdf} bez ověřeného veřejného PDF; ${other} ostatní kontroly. Adresáty nedoplňujeme odhadem.`;
 }else if(!Object.hasOwn(reg,'projection_pending_count'))label+=en?' Live projection temporarily unavailable; archived filings remain accessible.':' Živá projekce je dočasně nedostupná; archiv podání zůstává dostupný.';
 section=section.replace(body[0],()=>'<tbody>'+output+'</tbody>').replace(intro[0],()=>'<p class="justice-slalom-intro">'+esc(label)+'</p>');
 return html.slice(0,a)+section+html.slice(b);
}
