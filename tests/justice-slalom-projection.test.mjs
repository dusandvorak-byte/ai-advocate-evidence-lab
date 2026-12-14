import test from 'node:test';
import assert from 'node:assert/strict';
import {projectSlalom} from '../web/justice-slalom-projection.mjs';
const a='a'.repeat(64),b='b'.repeat(64),c='c'.repeat(64);
const filing=(id,date,hash,recipients)=>({id,issue_date:date,document_type:'user_submission',submission_side:'outgoing_from_user_or_alliance',user_title:'Podání '+id,public:{pdf:'documents/'+id+'.pdf',sha256:hash,source_original_sha256:c,verification_status:'published'},recipients});
const recipient={institution_id:'CZ-TEST',role:'primary',reference:'1/2026'};
const fixture=()=>{
 const one=filing('doc-one','2026-07-01',a,[recipient]),two=filing('doc-two','2026-12-01',b,[recipient,{institution_id:'CZ-OTHER',role:'copy',reference:''}]);
 one.public.source_original_sha256=a;
 const old={id:'doc-one--CZ-TEST',document_id:'doc-one',date:one.issue_date,pdf:one.public.pdf,pdf_sha256:a,pdf_kind:'original',archive_number:2,recipient_order:0,recipient_id:'CZ-TEST',recipient_en:'Test authority',number:1};
 return [{documents:[one,two]},{filings:1,rows:[old]},{public_pdf_links:[one.public.pdf,two.public.pdf]},{institutions:[{id:'CZ-TEST',name:'Úřad'},{id:'CZ-OTHER',name:'Další úřad'}]}];
};
test('two recipients, same public PDF, descending dates and stable numbering',()=>{
 const f=fixture(), before=JSON.stringify(f),r=projectSlalom(...f);
 assert.equal(r.filings,2);assert.equal(r.rows.length,3);assert.deepEqual(r.rows.map(x=>x.number),[3,2,1]);assert.equal(r.rows[0].pdf,r.rows[1].pdf);assert.equal(r.rows[0].pdf_kind,'redacted_public_copy');assert.equal(r.rows[0].subject_en,null);assert.equal(JSON.stringify(f),before);assert.deepEqual(projectSlalom(...f),r);
});
test('mixed release snapshots fail closed; existing view remains usable',()=>{
 const f=fixture();f[0].documents[0].public.sha256=b;assert.throws(()=>projectSlalom(...f),/baseline disagrees/);
});
test('unpublished, unaddressed and attachments do not create rows',()=>{
 for(const [mutate,reason] of [[d=>d.recipients=[],'recipient_metadata_missing'],[d=>d.public.verification_status='pending','no_verified_public_pdf'],[d=>d.document_type='user_submission_attachment','not_independent_submission'],[d=>d.recipients.push(recipient),'recipient_metadata_incomplete']]){
  const f=fixture();mutate(f[0].documents[1]);const r=projectSlalom(...f);assert.equal(r.rows.length,1);assert.equal(r.pending[0].reason,reason);
 }
});
test('duplicate PDF is not counted twice',()=>{
 const f=fixture();f[0].documents[1].public.sha256=a;const r=projectSlalom(...f);assert.equal(r.rows.length,1);assert.equal(r.pending[0].reason,'possible_duplicate');
});
