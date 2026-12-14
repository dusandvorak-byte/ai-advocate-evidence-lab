import {hasAttachmentContext,validDocumentIssueDate} from '../scripts/attachment-record-date.mjs';
// Public canonical overlay; never modifies frozen evidence or guesses direction/dates.
import {legacyCanonical} from './legacy-public-mirror.mjs';
const incoming='incoming_from_state_or_public_institution',outgoing='outgoing_from_user_or_alliance';
const sha=/^[a-f0-9]{64}$/,id=/^doc-[a-z0-9-]+$/,day=/^\d{4}-\d{2}-\d{2}$/;
const path=/^\/documents\/(?:[A-Za-z0-9_-]+\/)*[A-Za-z0-9_.-]+\.pdf$/;
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
const nonempty=s=>typeof s==='string'&&s.trim();
const validDay=v=>typeof v==='string'&&day.test(v)&&!v.startsWith('0000-')&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
// Exact metadata-only repair: reviewed legacy release eae8910, trusted audit
// 49115648727, issue #293 comment 7673954833. Frozen bytes stay immutable.
const kpr=Object.freeze({
 id:'doc-cz-kpr-2026-08-07-kpr-5772-2026-2',
 baseline:'69a15a580ad403ad425ac23cf13986e3224a87b5',
 pdf:'/documents/report-04082026-010/15-kpr-5772-2026-2-2026-08-07.pdf',
 sha:'1446e41acf36b0117f2b1c46a2e4ac63d0f80b196b94b6442230e5aa17f5b743'
});
export function correctArchiveRegistryRow(row,baselineCommit){
 if(row.id!==kpr.id)return row;
 if(baselineCommit!==kpr.baseline||row.pdf!==kpr.pdf||row.sha256!==kpr.sha)throw Error('KPR archive identity mismatch');
 if(row.registry_sha256===kpr.sha&&row.integrity==='registry_hash_match')return row;
 if(row.registry_sha256!==null||row.integrity!=='registry_hash_missing')throw Error('KPR existing registry identity mismatch');
 return {...row,registry_sha256:kpr.sha,integrity:'registry_hash_match'};
}
function correctCanonicalRow(row,unified){
 if(row.id!==kpr.id)return row;
 const n=unified.documents.find(d=>d.id===kpr.id);
 if(!n||n.origin!=='archive'||correctArchiveRegistryRow(n,unified.baseline_commit)!==n||
   row.public?.pdf!==kpr.pdf.slice(1)||![null,kpr.sha].includes(row.public?.sha256))throw Error('KPR canonical identity mismatch');
 return row.public.sha256===kpr.sha?row:{...row,public:{...row.public,sha256:kpr.sha}};
}
export function projectCanonical(base,unified,metadata,institutions){
 if(!Array.isArray(base?.documents)||!Array.isArray(unified?.documents)||!Array.isArray(metadata)||!Array.isArray(institutions))throw Error('Canonical shape');
 const original=new Map(base.documents.map(d=>[d.id,d])), meta=new Map(), people=new Map(institutions.map(i=>[i.id,i]));
 if(original.size!==base.documents.length)throw Error('Duplicate canonical ID');
 for(const m of metadata){
  if(meta.has(m.document_id)||!id.test(m.document_id)||!sha.test(m.public_sha256)||!people.has(m.institution_id)||!['user_submission','state_record','other'].includes(m.document_type)||![incoming,outgoing,'unclassified'].includes(m.submission_side))throw Error('Metadata identity');
  if((m.document_type==='user_submission'&&m.submission_side!==outgoing)||(m.document_type==='state_record'&&m.submission_side!==incoming))throw Error('Direction mismatch');
  for(const key of ['issue_date','received_date'])if(m[key]!=null&&!validDay(m[key]))throw Error('Invalid explicit metadata date');
  meta.set(m.document_id,m);
 }
 const docs=base.documents.map(d=>correctCanonicalRow(d,unified)),seen=new Set(),newDocs=[];
 for(const n of unified.documents){
  if(seen.has(n.id))throw Error('Duplicate unified ID');seen.add(n.id);
  if(original.has(n.id)){if(n.origin!=='archive')throw Error('Archive collision');continue;}
  if(n.origin==='legacy_verified_publication'){
   if(meta.has(n.id))throw Error('Native metadata collides with legacy public mirror');
   const d=legacyCanonical(n);newDocs.push(d);docs.push(d);continue;
  }
  if(n.origin!=='fastpublish'||!id.test(n.id)||!path.test(n.pdf)||!sha.test(n.sha256)||!day.test(n.date)||!nonempty(n.title_cs)||!nonempty(n.title_en))throw Error('New public identity');
  const m=meta.get(n.id);if(m&&m.public_sha256!==n.sha256)throw Error('Metadata digest mismatch');
  // Explicitly documented date for the audited first publication only.
  const legacyIssue=n.id==='doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428'&&n.sha256==='73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548'&&n.date==='2026-12-03'?n.date:null;
  if(legacyIssue&&m?.issue_date!=null&&m.issue_date!==legacyIssue)throw Error('Historical issue date mismatch');
  const issue=m?.issue_date??legacyIssue;
  const doc={id:n.id,user_title:n.title_cs,title_en:n.title_en,issue_date:issue,received_date:m?.received_date??null,timeline_date:n.date,institution_id:m?.institution_id??null,reference:m?.reference??null,case_ids:[],document_type:m?.document_type??'other',topics:[],public:{html:null,pdf:n.pdf.slice(1),sha256:n.sha256,verification_status:'native_publication_registry'},relations:[],submission_side:m?.submission_side??'unclassified',submission_side_basis:m?'explicit_reviewed_public_metadata':'metadata_not_available',publication_origin:'fastpublish'};
  newDocs.push(doc);docs.push(doc);
 }
 for(const k of original.keys())if(!seen.has(k))throw Error('Historical ID lost');
 for(const [k,m] of meta)if(!newDocs.some(d=>d.id===k&&d.public.sha256===m.public_sha256))throw Error('Unmatched native metadata');
 const counts={total:docs.length,incoming:docs.filter(d=>d.submission_side===incoming).length,outgoing:docs.filter(d=>d.submission_side===outgoing).length,unclassified:docs.filter(d=>![incoming,outgoing].includes(d.submission_side)).length};
 return {...base,documents:docs,live_projection:{baseline_commit:unified.baseline_commit,baseline_documents:base.documents.length,native_documents:newDocs.filter(d=>d.publication_origin==='fastpublish').length,legacy_public_mirrors:newDocs.filter(d=>d.publication_origin==='legacy_verified_publication').length,counts,note:'Historical reconciliation and normalization describe the frozen source, not a new whole-archive audit.'}};
}
// Read-only compatibility with the deployed seven-column schema. Do not
// migrate production or infer dates from timeline_date. Unexpected database
// failures and partially migrated schemas remain fail-closed.
export async function readNativeMetadata(db){
 const common='document_id,public_sha256,document_type,submission_side,institution_id,reference,archive_number';
 try{return await db.prepare('SELECT '+common+',issue_date,received_date FROM native_document_metadata').all();}
 catch(e){
  if(!/no such column:\s*(?:issue_date|received_date)\b/i.test(String(e?.message??e)))throw e;
  const schema=await db.prepare('PRAGMA table_info(native_document_metadata)').all();
  if(!Array.isArray(schema.results))throw Error('Native metadata schema unavailable');
  const cols=new Set(schema.results.map(r=>r.name));
  if(common.split(',').some(k=>!cols.has(k))||cols.has('issue_date')||cols.has('received_date'))throw e;
  const old=await db.prepare('SELECT '+common+' FROM native_document_metadata').all();
  if(!Array.isArray(old.results))throw Error('Legacy native metadata unavailable');
  return {...old,results:old.results.map(r=>({...r,issue_date:null,received_date:null}))};
 }
}
export async function loadCanonical(env,origin,unified){
 const read=async p=>{const r=await env.ASSETS.fetch(new Request(new URL(p,origin)));if(!r.ok)throw Error('Frozen data unavailable');return r.json();};
 const [base,inst,q]=await Promise.all([read('/data/documents-2026.json'),read('/data/institutions.json'),readNativeMetadata(env.DB)]);
 return {canonical:projectCanonical(base,unified,q.results,inst.institutions),institutions:inst.institutions};
}
// Godot uses ONLY explicitly classified incoming documents with an actual issue date.
// Historical subset is retained as-is. A native timeline date alone is not an issue date.
export function godotAdditions(canonical,institutions){
 const names=new Map(institutions.map(i=>[i.id,i]));
 return canonical.documents.filter(d=>['fastpublish','legacy_verified_publication'].includes(d.publication_origin)&&d.submission_side===incoming&&d.document_type==='state_record'&&day.test(d.issue_date||'')&&d.issue_date>='2026-11-24').map(d=>{
  const i=names.get(d.institution_id);if(!i||!nonempty(i.name)||!nonempty(d.title_en)||!path.test('/'+d.public.pdf)||!sha.test(d.public.sha256))throw Error('Godot source identity');
  return {...d,authority:i.name};
 }).sort((a,b)=>a.issue_date.localeCompare(b.issue_date)||a.id.localeCompare(b.id));
}
export function attachGodot(html,add,lang){
 if(!add.length)return html;
 const en=lang==='en',table=en?'en-chronology-list':'chronologie-seznam',start=html.indexOf('<table id="'+table+'"');
 if(start<0)return html;
 const end=html.indexOf('</table>',start);if(end<0)throw Error('Godot table boundary');
 let body=html.slice(start,end);
 const matches=[...body.matchAll(/data-row-number="(\d+)"/g)];
 const count=matches.length;
 if(count!==193||Math.max(...matches.map(x=>Number(x[1])))!==193||new Set(matches.map(x=>x[1])).size!==193)throw Error('Godot baseline numbering');
 const rows=add.map((d,i)=>{
  if(body.includes('data-document-id="'+d.id+'"')||body.includes('data-state-love-id="'+d.id+'"'))throw Error('Godot duplicate ID');
  const date=new Intl.DateTimeFormat(en?'en-GB':'cs-CZ',{day:'numeric',month:en?'long':'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(d.issue_date+'T00:00:00Z'));
  const empty='<td class="state-love-relation-cell"><span class="state-love-empty">—</span></td>';
  return '<tr id="'+(en?'en-':'')+esc(d.id)+'" '+(en?'data-document-id':'data-state-love-id')+'="'+esc(d.id)+'" data-row-number="'+(194+i)+'" data-issue-date="'+esc(d.issue_date)+'" data-submission-side="'+incoming+'"><td class="slalom-number">'+(194+i)+'</td><td><time datetime="'+esc(d.issue_date)+'">'+esc(date)+'</time></td><td>'+esc(d.authority)+'</td><td>'+esc(d.reference)+'</td><td>'+esc(en?d.title_en:d.user_title)+' · <a href="/ai-advocate-evidence-lab/'+esc(d.public.pdf)+'" target="_blank" rel="noopener">'+(en?'PDF document':'Dokument v PDF')+'</a></td>'+empty+empty+'</tr>';
 }).reverse().join('');
 body=body.replace('<tbody>','<tbody>'+rows).replace('data-english-chronology-count="193"','data-english-chronology-count="'+(193+add.length)+'"');
 return (html.slice(0,start)+body+html.slice(end)).replaceAll(en?'193 responses of state love':'193 reakcí státní lásky',(193+add.length)+(en?' responses of state love':' reakcí státní lásky')).replaceAll('193 source-linked records',(193+add.length)+' source-linked records').replaceAll('193 source-linked Czech public records',(193+add.length)+' source-linked Czech public records');
}

// Only exact live legacy mirrors already verified in the canonical projection.
// Attachments remain outside the standalone Godot decision count.
export function attachPublishedAttachments(html,canonical,lang){
 const en=lang==='en',begin='<!-- LIVE-PUBLISHED-ATTACHMENTS:BEGIN -->',end='<!-- LIVE-PUBLISHED-ATTACHMENTS:END -->';
 const a=html.indexOf(begin),b=html.indexOf(end);
 if(a>=0||b>=0){if(a<0||b<a)throw Error('Attachment panel boundary');html=html.slice(0,a)+html.slice(b+end.length);}
 const rows=canonical.documents.filter(d=>d.publication_origin==='legacy_verified_publication'&&hasAttachmentContext(d)).sort((a,b)=>b.timeline_date.localeCompare(a.timeline_date)||a.id.localeCompare(b.id));
 if(!rows.length)return html;
 const items=rows.map(d=>{
  if(!validDocumentIssueDate(d)||!id.test(d.id)||!path.test('/'+d.public?.pdf)||!sha.test(d.public?.sha256)||!nonempty(d.user_title)||!nonempty(d.title_en))throw Error('Published attachment identity');
  if(html.includes('data-attachment-id="'+d.id+'"'))throw Error('Published attachment duplicate');
  const label=(en?'Covering record dated: ':'Datum průvodní listiny: ')+d.timeline_date+' · '+(d.issue_date?(en?'Issue date: ':'Datum vydání: ')+d.issue_date:(en?'Issue date unknown':'Datum vydání nedoloženo'));
  const note=d.public.source_original_format==='doc'?(en?' · Text reproduction, not a facsimile':' · Textový přepis, nikoli faksimile'):'';
  return '<li data-attachment-id="'+esc(d.id)+'"><a href="/ai-advocate-evidence-lab/'+esc(d.public.pdf)+'">'+esc(en?d.title_en:d.user_title)+'</a> <span>('+esc(label+note)+')</span></li>';
 }).join('');
 const panel=begin+'<section class="state-attachments"><h3>'+(en?'Verified published attachments':'Ověřené zveřejněné přílohy')+'</h3><p>'+(en?'Listed separately from standalone state records.':'Evidovány samostatně mimo počet samostatných státních listin.')+'</p><ul>'+items+'</ul></section>'+end;
 const anchor=/<main(?:\s[^>]*)?>/;
 if(!anchor.test(html))throw Error('Attachment article boundary');
 return html.replace(anchor,m=>m+panel);
}
