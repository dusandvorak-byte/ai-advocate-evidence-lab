import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {validateReleaseMetadata,createProductionReadback} from './production-readback.mjs';
const bytes=Buffer.from('%PDF-synthetic-only'),sha256=createHash('sha256').update(bytes).digest('hex');
const d={id:'doc-test-only',url_path:'/documents/test-only.pdf',sha256,byte_length:bytes.length,timeline_date:'2026-12-12',title_cs:'Test',title_en:'Test EN',approval_ref:'synthetic only'};
const rec={recipient_id:'CZ-MS-PHA',recipient_order:0,recipient_cs:'Soud',recipient_en:'Court',role:'primary',reference:'Ref'};
const m={submission_side:'outgoing_from_user_or_alliance',document_type:'user_submission',institution_id:'CZ-DD',reference:'Ref',issue_date:'2026-12-12',received_date:null,archive_number:167,recipients:[rec]};
const v='12345678-1234-1234-1234-123456789012';
function fixture(fault){
 const calls=[];
 const fetchImpl=async(u,opts)=>{
  const p=new URL(u),h={'x-cannainsider-version':fault==='version'?'different':v};calls.push([p.host,p.pathname,opts.method]);
  if(p.pathname===d.url_path)return new Response(opts.method==='HEAD'?null:fault==='bytes'?Buffer.from('%PDF-tampered-only!'):bytes,{headers:{...h,'content-type':'application/pdf','content-length':String(bytes.length)}});
  let obj,status=200;
  if(p.pathname==='/api/chronology')obj=[{id:d.id,url_path:d.url_path,sha256,timeline_date:d.timeline_date,title:d[p.searchParams.get('lang')==='en'?'title_en':'title_cs']}];
  else if(p.pathname==='/api/registry')obj={counts:{total:1},documents:[{id:d.id,pdf:d.url_path,sha256,date:d.timeline_date,title_cs:d.title_cs,title_en:d.title_en,side:m.submission_side,document_type:m.document_type,institution_id:m.institution_id,issue_date:m.issue_date}]};
  else if(p.pathname==='/data/documents-2026.json')obj={documents:fault==='missing'?[]:[{id:d.id,public:{pdf:d.url_path.slice(1),sha256},issue_date:m.issue_date,received_date:fault==='receipt-date'?'2026-12-13':m.received_date,timeline_date:d.timeline_date,submission_side:m.submission_side,institution_id:m.institution_id,document_type:m.document_type,reference:m.reference,user_title:d.title_cs,title_en:d.title_en}]};
  else if(p.pathname==='/data/justice-slalom.json')obj={filings:1,rows:fault==='recipient'?[]:[{...rec,document_id:d.id,archive_number:m.archive_number,pdf:d.url_path.slice(1),pdf_sha256:sha256}]};
  else if(p.pathname==='/private/x.pdf')status=fault==='private'?200:404;
  else if(p.pathname==='/index.html')status=405;
  return new Response(obj===undefined?null:JSON.stringify(obj),{status,headers:h});
 };
 return {calls,run:()=>createProductionReadback({fetchImpl})(d,m,{expectedVersion:v})};
}
test('exact readback on both production hosts including metadata and recipient',async()=>{const f=fixture();const r=await f.run();assert.equal(r.hosts.length,2);assert.equal(r.status,'live_readback_verified');assert.ok(f.calls.every(x=>['cannainsider.eu','www.cannainsider.eu'].includes(x[0])));});
test('reject inconsistent metadata before checking public web',()=>{assert.throws(()=>validateReleaseMetadata(d,{...m,submission_side:'incoming_from_state_or_public_institution'}));assert.throws(()=>validateReleaseMetadata(d,{...m,recipients:[]}));assert.throws(()=>validateReleaseMetadata(d,{...m,recipients:[rec,rec]}));});
for(const fault of ['version','bytes','missing','recipient','private','receipt-date'])test('fail closed: '+fault,async()=>assert.rejects(fixture(fault).run()));

test('requires both explicit real calendar dates or null before network',()=>{for(const k of ['issue_date','received_date']){for(const bad of [undefined,'2026-02-29','2026-02-30','0000-01-01',42])assert.throws(()=>validateReleaseMetadata(d,{...m,[k]:bad}));assert.doesNotThrow(()=>validateReleaseMetadata(d,{...m,[k]:'2024-02-29'}));assert.doesNotThrow(()=>validateReleaseMetadata(d,{...m,[k]:null}));}});
