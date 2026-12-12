import test from 'node:test';
import assert from 'node:assert/strict';
import {collectRecentRecordMetadata} from '../scripts/finalize-state-attachment-surfaces.mjs';
const d={id:'doc-fixture',issue_date:'2026-12-03',institution_id:'CZ-DD',document_type:'user_submission',public:{pdf:'documents/fixture.pdf',sha256:'a'.repeat(64)}};
const t={documents:{'doc-fixture':'Test title'},institutions:{'CZ-DD':'Test sender'}};
test('missing translation fails without reading PDF',()=>assert.throws(()=>collectRecentRecordMetadata([d],{...t,documents:{}}),/translation missing/));
test('missing institution or nonstring translation fails',()=>{assert.throws(()=>collectRecentRecordMetadata([d],{...t,institutions:{}}),/translation missing/);assert.throws(()=>collectRecentRecordMetadata([d],{...t,documents:{'doc-fixture':true}}),/translation missing/);});
test('early preflight may precede generated digest; final validation cannot',()=>{const x={...d,public:{pdf:d.public.pdf}};assert.equal(collectRecentRecordMetadata([x],t,{requireDigest:false}).length,1);assert.throws(()=>collectRecentRecordMetadata([x],t),/identity mismatch/);});
test('excluded and attachment records do not require recent translations',()=>assert.equal(collectRecentRecordMetadata([{...d,release_excluded:true},{...d,document_type:'state_record_attachment'}],{}).length,0));
