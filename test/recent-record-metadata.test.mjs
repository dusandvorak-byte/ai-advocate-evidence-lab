import test from 'node:test';
import assert from 'node:assert/strict';
import {collectRecentRecordMetadata} from '../scripts/finalize-state-attachment-surfaces.mjs';
const d={id:'doc-fixture',issue_date:'2026-12-03',institution_id:'CZ-DD',document_type:'user_submission',public:{pdf:'documents/fixture.pdf',sha256:'a'.repeat(64)}};
const t={documents:{'doc-fixture':'Test title'},institutions:{'CZ-DD':'Test sender'}};
test('missing translation fails without reading PDF',()=>assert.throws(()=>collectRecentRecordMetadata([d],{...t,documents:{}}),/translation missing/));
test('missing institution or nonstring translation fails',()=>{assert.throws(()=>collectRecentRecordMetadata([d],{...t,institutions:{}}),/translation missing/);assert.throws(()=>collectRecentRecordMetadata([d],{...t,documents:{'doc-fixture':true}}),/translation missing/);});
test('early preflight may precede generated digest; final validation cannot',()=>{const x={...d,public:{pdf:d.public.pdf}};assert.equal(collectRecentRecordMetadata([x],t,{requireDigest:false}).length,1);assert.throws(()=>collectRecentRecordMetadata([x],t),/identity mismatch/);});
test('excluded and attachment records do not require recent translations',()=>assert.equal(collectRecentRecordMetadata([{...d,release_excluded:true},{...d,document_type:'state_record_attachment'}],{}).length,0));

import {validDocumentIssueDate,attachmentEvidenceDate} from '../scripts/attachment-record-date.mjs';
import {attachmentPanel} from '../scripts/finalize-state-attachment-surfaces.mjs';
test('undated state attachment uses separately documented covering date, never an invented issue date',()=>{
 const doc={id:'doc-attachment',document_type:'state_record_attachment',submission_side:'incoming_from_state_or_public_institution',issue_date:null,timeline_date:'2026-12-09',timeline_date_basis:'dated covering letter',user_title:'Příloha',title_en:'Attachment',public:{pdf:'documents/2026-12-09/attachment.pdf'}};
 assert.equal(validDocumentIssueDate(doc),true);assert.equal(attachmentEvidenceDate(doc),'2026-12-09');assert.equal(doc.issue_date,null);
 for(const change of [{document_type:'state_record'},{submission_side:'outgoing_from_user_or_alliance'},{timeline_date:'2026-02-30'},{timeline_date_basis:''},{issue_date:undefined},{issue_date:'2026-02-30'}])assert.equal(validDocumentIssueDate({...doc,...change}),false);
 assert.equal(validDocumentIssueDate({...doc,issue_date:'2011-09-20'}),true);
 assert.match(attachmentPanel([doc],'cs'),/Datum vydání nedoloženo/);assert.match(attachmentPanel([doc],'en'),/Issue date unknown/);
 assert.match(attachmentPanel([{...doc,issue_date:'2011-09-20'}],'en'),/Issue date: 20 September 2011/);
 assert.match(attachmentPanel([doc],'en'),/>Attachment<\/a>/);
});
