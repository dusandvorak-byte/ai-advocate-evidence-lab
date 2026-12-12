// Public-only filing projection. Historical row numbers and bytes remain unchanged.
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'","&#39;");
const id=/^doc-[a-z0-9-]+$/, recipient=/^CZ-[A-Z0-9-]+$/, hash=/^[a-f0-9]{64}$/, day=/^\d{4}-\d{2}-\d{2}$/;
const text=s=>typeof s==='string'&&s.trim();
export function mergeSlalom(base,native){
 if(base?.schema_version!=='1.0'||!Array.isArray(base.rows)||!Array.isArray(native))throw Error('Slalom shape');
 const oldIds=new Set(base.rows.map(r=>r.document_id)), rowIds=new Set(base.rows.map(r=>r.id));
 if(oldIds.size!==base.filings||rowIds.size!==base.rows.length)throw Error('Historical identity');
 let number=Math.max(0,...base.rows.map(r=>r.number)), maxArchive=Math.max(0,...base.rows.map(r=>r.archive_number));
 const latest=base.rows.reduce((a,r)=>r.date>a?r.date:a,'');
 const groups=new Map(),add=[];
 for(const n of native){
  if(!id.test(n.document_id)||oldIds.has(n.document_id)||!recipient.test(n.recipient_id)||!hash.test(n.sha256)||n.sha256!==n.public_sha256||!day.test(n.timeline_date)||n.timeline_date<latest||!Number.isSafeInteger(n.archive_number)||n.archive_number<=maxArchive||!Number.isSafeInteger(n.recipient_order)||n.recipient_order<0||!['primary','copy'].includes(n.role)||!/^\/documents\/[a-zA-Z0-9_-]+(?:\/[a-zA-Z0-9_-]+)*\.pdf$/.test(n.url_path)||!['recipient_cs','recipient_en','title_cs','title_en'].every(k=>text(n[k])))throw Error('Native filing identity');
  if(groups.has(n.document_id)&&groups.get(n.document_id)!==n.archive_number)throw Error('Archive number conflict');
  groups.set(n.document_id,n.archive_number);
  const key=n.document_id+'--'+n.recipient_id;
  if(rowIds.has(key))throw Error('Duplicate recipient');rowIds.add(key);
  add.push({id:key,document_id:n.document_id,archive_number:n.archive_number,recipient_order:n.recipient_order,date:n.timeline_date,recipient_id:n.recipient_id,recipient_cs:n.recipient_cs,recipient_en:n.recipient_en,role:n.role,reference:n.reference||'',subject_cs:n.title_cs,subject_en:n.title_en,pdf:n.url_path.slice(1),pdf_sha256:n.sha256,pdf_kind:'reviewed_public_copy'});
 }
 if(new Set(groups.values()).size!==groups.size)throw Error('Duplicate archive number');
 add.sort((a,b)=>a.archive_number-b.archive_number||b.recipient_order-a.recipient_order);
 for(const r of add)r.number=++number;
 add.reverse();
 return {...base,filings:base.filings+groups.size,rows:[...add,...base.rows],native_new_rows:add.length};
}
export async function loadSlalom(env,origin){
 const baseResponse=await env.ASSETS.fetch(new Request(new URL('/data/justice-slalom.json',origin)));
 if(!baseResponse.ok)throw Error('Frozen filing register unavailable');
 const base=await baseResponse.json();
 const q=await env.DB.prepare("SELECT p.id AS document_id,p.sha256,p.url_path,p.timeline_date,p.title_cs,p.title_en,m.public_sha256,m.archive_number,r.recipient_id,r.recipient_order,r.recipient_cs,r.recipient_en,r.role,r.reference FROM native_document_metadata m JOIN publications p ON p.id=m.document_id JOIN native_filing_recipients r ON r.document_id=m.document_id WHERE m.submission_side='outgoing_from_user_or_alliance' AND m.archive_number IS NOT NULL ORDER BY m.archive_number,r.recipient_order").all();
 if(!Array.isArray(q.results))throw Error('Filing query failed');
 return mergeSlalom(base,q.results);
}
function row(r,lang){
 const en=lang==='en',subject=en?r.subject_en:r.subject_cs, who=en?r.recipient_en:r.recipient_cs;
 const date=new Intl.DateTimeFormat(en?'en-GB':'cs-CZ',{day:'numeric',month:en?'long':'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(r.date+'T00:00:00Z'));
 const link=en?'Reviewed public PDF copy':'Prověřená veřejná kopie PDF';
 return '<tr data-slalom-id="'+esc(r.id)+'" data-row-number="'+r.number+'" data-document-id="'+esc(r.document_id)+'" data-recipient-id="'+esc(r.recipient_id)+'" data-filing-date="'+esc(r.date)+'"><td class="slalom-number">'+r.number+'</td><td><time datetime="'+esc(r.date)+'">'+esc(date)+'</time></td><td>'+esc(who)+(r.role==='copy'?'<small class="slalom-role">'+(en?'Copy':'Na vědomí')+'</small>':'')+'</td><td>'+esc(r.reference)+'</td><td>'+esc(subject)+' <a href="/ai-advocate-evidence-lab/'+esc(r.pdf)+'" target="_blank" rel="noopener">'+link+'</a></td></tr>';
}
export function attachSlalom(html,reg,lang){
 const begin='<!-- JUSTICE-SLALOM:BEGIN -->',end='<!-- JUSTICE-SLALOM:END -->';
 const a=html.indexOf(begin),b=html.indexOf(end);
 if(a<0&&b<0)return html;
 if(a<0||b<a||html.indexOf(begin,a+begin.length)>=0)throw Error('Slalom anchor mismatch');
 let section=html.slice(a,b);
 if(reg.native_new_rows===0)return html;
 const en=lang==='en',oldCount=reg.filings-new Set(reg.rows.slice(0,reg.native_new_rows).map(r=>r.document_id)).size,oldRows=reg.rows.length-reg.native_new_rows;
 const from=en?oldCount+' filings · '+oldRows+' numbered addressee entries':oldCount+' podání · '+oldRows+' číslovaných řádků podle adresáta';
 const to=en?reg.filings+' filings · '+reg.rows.length+' numbered addressee entries':reg.filings+' podání · '+reg.rows.length+' číslovaných řádků podle adresáta';
 if(!section.includes(from)||!section.includes('<tbody>'))throw Error('Slalom count mismatch');
 section=section.replace(from,to).replace('<tbody>','<tbody>'+reg.rows.slice(0,reg.native_new_rows).map(r=>row(r,lang)).join(''));
 return html.slice(0,a)+section+html.slice(b);
}
