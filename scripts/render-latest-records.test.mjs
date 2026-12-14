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
