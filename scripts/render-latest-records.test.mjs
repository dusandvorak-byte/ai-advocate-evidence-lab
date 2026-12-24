import test from 'node:test';
import assert from 'node:assert/strict';
import {renderLatestRecords,recordIssueDate,recordDisplayDate} from './render-latest-records.mjs';
const html='<html><head></head><body><section id="latest-records"><section>old</section></section><footer>keep</footer></body></html>';
const rec=(id,issue_date,received_date)=>({id:'doc-'+id,issue_date,received_date,user_title:'Listina '+id,title_en:'Record '+id,public:{pdf:'documents/'+id+'.pdf'}});
const docs=[rec('a','2026-12-03','2026-12-14'),rec('b','2026-12-11'),rec('c','2026-12-09'),rec('d','2026-12-11'),rec('e','2026-12-02'),rec('f',null,'2026-12-14')];
test('three latest issue days, all records, localized native disclosure, stable rerender',()=>{for(const lang of ['cs','en']){const out=renderLatestRecords(html,docs,lang);const first=out.split('<details')[0];assert.deepEqual([...first.matchAll(/data-timeline-date="([^"]+)"/g)].map(x=>x[1]),['2026-12-11','2026-12-09','2026-12-03']);assert.equal([...out.matchAll(/data-document-id=/g)].length,6);assert.match(out,/data-canonical-document-count="6"/);assert.match(out,/<details class="latest-record-older"><summary>/);assert.match(out,/<footer>keep<\/footer>/);assert.match(out,/data-undated="true"/);assert.equal(renderLatestRecords(out,docs,lang),out);assert.ok(out.includes(lang==='en'?'Show more verified records':'Zobrazit další ověřené listiny'));}});
test('reject duplicates; dates are not inferred from receipt',()=>{assert.throws(()=>renderLatestRecords(html,[docs[0],docs[0]],'cs'));assert.equal(recordIssueDate(docs.at(-1)),null);assert.equal(recordIssueDate({issue_date:'2026-02-30'}),null);});

test('covering date groups attachment without fabricating its issue date',()=>{
 const a={...rec('attachment',null),document_type:'state_record_attachment',submission_side:'incoming_from_state_or_public_institution',timeline_date:'2026-12-09',timeline_date_basis:'covering letter',public:{pdf:'documents/attachment.pdf',source_original_format:'doc'}};
 assert.equal(recordIssueDate(a),null);assert.equal(recordDisplayDate(a),'2026-12-09');
 for(const lang of ['cs','en']){
  const out=renderLatestRecords(html,[a,...docs],lang);
  const card=out.match(/<article[^>]*data-document-id="doc-attachment"[^>]*>[\s\S]*?<\/article>/)[0];
  assert.ok(card.includes('data-covering-date="2026-12-09"'));assert.ok(!card.includes('data-issue-date='));
  assert.ok(card.includes(lang==='en'?'Issue date unknown':'Datum vydání nedoloženo'));
  assert.ok(card.includes(lang==='en'?'Text reproduction (PDF)':'Textový přepis (PDF)'));
  assert.equal(renderLatestRecords(out,[a,...docs],lang),out);
 }
});
test('typed order event date and verified publication readback remain distinct',()=>{
 const hash='e48f9ef213cc03f3151cf5cf863d6a79e4d510e2d039e3d8aa5b792df7ec2c14';
 const order={id:'doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021',document_type:'state_record',submission_side:'incoming_from_state_or_public_institution',
  issue_date:'2021-11-11',received_date:'2026-08-20',timeline_date:'2026-08-20',timeline_date_basis:'recorded_received_date_and_covering_police_reply_not_issue_date',
  issue_date_evidence:{basis:'verified_public_text_transcription_not_original',page:1,quote:'ze dne 11. listopadu 2021,',pdf_sha256:hash},user_title:'Order',
  public:{pdf:'documents/report-04082026-010/67-krpt-priloha-rr-ku-54-2021.pdf',sha256:hash,verification_status:'generated_public_copy_from_verified_text; not_byte_identical_original'}};
 const a={...rec('proof','2026-12-03'),publication_verified_at:'2026-12-22T23:59:37.145Z',publication_verified_date:'2026-12-23',
  public:{pdf:'documents/proof.pdf',sha256:'a'.repeat(64)},publication_verification:{basis:'successful_protected_production_append_readback_both_hosts',
  workflow_run:123,receipt_artifact_id:456,receipt_json_sha256:'b'.repeat(64),receipt_zip_sha256:'c'.repeat(64),target_revision:'d'.repeat(40),
  verified_hosts:['https://cannainsider.eu','https://www.cannainsider.eu'],pdf_sha256:'a'.repeat(64)}};
 assert.equal(recordIssueDate(order),'2021-11-11');assert.equal(recordDisplayDate(order),'2026-08-20');
 const out=renderLatestRecords(html,[order,a],'cs');
 assert.match(out,/1 listin státu a veřejných institucí v Godotu/);
 assert.match(out,/Datum evidence policejní odpovědi/);assert.match(out,/Zveřejnění ověřeno:/);
 assert.doesNotMatch(renderLatestRecords(html,[{...a,publication_verified_date:'2026-12-22'}],'cs'),/Zveřejnění ověřeno:/);
});
