// Production readback only: no upload, credential, private data or approval issuance.
// An exact independently reviewed publication is supplied by the trusted caller.
import assert from 'node:assert/strict';
import {checkBytes,validateReceipt} from './publish-approved-staging.mjs';
const hosts=['https://cannainsider.eu','https://www.cannainsider.eu'];
const sides=['outgoing_from_user_or_alliance','incoming_from_state_or_public_institution','unclassified'];
const id=/^CZ-[A-Z0-9-]+$/;
const uuid=/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/;
const day=/^\d{4}-\d{2}-\d{2}$/;
const validDay=v=>typeof v==='string'&&day.test(v)&&!v.startsWith('0000-')&&Number.isFinite(Date.parse(v+'T00:00:00Z'))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;
function one(rows,predicate,label){
 assert.ok(Array.isArray(rows),label+' shape');
 const a=rows.filter(predicate);assert.equal(a.length,1,label+' identity');return a[0];
}
export function validateReleaseMetadata(d,m){
 validateReceipt(d);
 assert.ok(m&&sides.includes(m.submission_side));
 assert.ok(['user_submission','state_record','other'].includes(m.document_type));
 if(m.document_type==='user_submission')assert.equal(m.submission_side,sides[0]);
 if(m.document_type==='state_record')assert.equal(m.submission_side,sides[1]);
 assert.match(m.institution_id,id);assert.equal(typeof m.reference,'string');
 for(const k of ['issue_date','received_date'])assert.ok(m[k]===null||validDay(m[k]),'Invalid or missing explicit '+k);
 assert.ok(Array.isArray(m.recipients));
 if(m.archive_number!==null){
  assert.equal(m.submission_side,sides[0]);
  assert.ok(Number.isSafeInteger(m.archive_number)&&m.archive_number>165);
  assert.ok(m.recipients.length>0&&m.recipients.some(r=>r.role==='primary'));
 }else assert.equal(m.recipients.length,0);
 const unique=new Set();
 m.recipients.forEach((r,i)=>{
  assert.match(r.recipient_id,id);assert.ok(!unique.has(r.recipient_id));unique.add(r.recipient_id);
  assert.equal(r.recipient_order,i);assert.ok(['primary','copy'].includes(r.role));
  for(const k of ['recipient_cs','recipient_en','reference'])assert.equal(typeof r[k],'string');
  assert.ok(r.recipient_cs.trim()&&r.recipient_en.trim());
 });
 return m;
}
export function createProductionReadback({fetchImpl=fetch,timeoutMs=30000}={}){
 assert.ok(Number.isSafeInteger(timeoutMs)&&timeoutMs>0&&timeoutMs<=120000);
 return async (d,m,{expectedVersion}={})=>{
  validateReleaseMetadata(d,m);assert.match(expectedVersion,uuid);
  const started=Date.now(),signal=AbortSignal.timeout(timeoutMs);
  const get=async(host,path,method='GET',status=200)=>{
   const r=await fetchImpl(host+path,{method,signal,redirect:'error',cache:'no-store'});
   assert.equal(r.status,status,method+' '+path);assert.equal(r.headers.get('x-cannainsider-version'),expectedVersion,'Runtime version changed');return r;
  };
  const out=await Promise.all(hosts.map(async host=>{
   const pdf=await get(host,d.url_path);assert.match(pdf.headers.get('content-type')||'',/^application\/pdf\b/i);
   assert.equal(Number(pdf.headers.get('content-length')),d.byte_length);
   checkBytes(Buffer.from(await pdf.arrayBuffer()),d);
   const head=await get(host,d.url_path,'HEAD');assert.equal(Number(head.headers.get('content-length')),d.byte_length);
   for(const lang of ['cs','en']){
    const row=one(await(await get(host,'/api/chronology?lang='+lang)).json(),x=>x.id===d.id,'Native chronology');
    assert.equal(row.url_path,d.url_path);assert.equal(row.sha256,d.sha256);assert.equal(row.timeline_date,d.timeline_date);assert.equal(row.title,d['title_'+lang]);
   }
   const [reg,canon,filings]=await Promise.all(['/api/registry','/data/documents-2026.json','/data/justice-slalom.json'].map(async p=>(await get(host,p)).json()));
   const r=one(reg.documents,x=>x.id===d.id,'Unified registry');
   assert.equal(r.pdf,d.url_path);assert.equal(r.sha256,d.sha256);assert.equal(r.date,d.timeline_date);assert.equal(r.title_cs,d.title_cs);assert.equal(r.title_en,d.title_en);
   assert.equal(r.side,m.submission_side);assert.equal(r.document_type,m.document_type);assert.equal(r.institution_id,m.institution_id);assert.equal(r.issue_date,m.issue_date);
   const c=one(canon.documents,x=>x.id===d.id,'Canonical registry');
   assert.equal('/'+c.public.pdf,d.url_path);assert.equal(c.public.sha256,d.sha256);assert.equal(c.issue_date,m.issue_date);assert.equal(c.received_date,m.received_date);assert.equal(c.timeline_date,d.timeline_date);
   assert.equal(c.submission_side,m.submission_side);assert.equal(c.institution_id,m.institution_id);assert.equal(c.document_type,m.document_type);assert.equal(c.reference,m.reference);
   assert.equal(c.user_title,d.title_cs);assert.equal(c.title_en,d.title_en);assert.equal(reg.counts.total,canon.documents.length);
   const rows=filings.rows.filter(x=>x.document_id===d.id);assert.equal(rows.length,m.recipients.length);
   for(const recipient of m.recipients){
    const row=one(rows,x=>x.recipient_id===recipient.recipient_id,'Filing recipient');
    assert.equal(row.archive_number,m.archive_number);assert.equal('/'+row.pdf,d.url_path);assert.equal(row.pdf_sha256,d.sha256);
    for(const k of ['recipient_order','recipient_cs','recipient_en','role','reference'])assert.equal(row[k],recipient[k]);
   }
   await get(host,'/private/x.pdf','GET',404);await get(host,'/index.html','POST',405);
   return {host,registry:reg.counts.total,filings:filings.filings,pdfExact:true,metadataExact:true};
  }));
  return Object.freeze({status:'live_readback_verified',id:d.id,sha256:d.sha256,version:expectedVersion,elapsed_ms:Date.now()-started,hosts:out});
 };
}
