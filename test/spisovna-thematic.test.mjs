import test from 'node:test';import assert from 'node:assert/strict';
import {project} from '../web/explorer/registry.mjs';import {slalomRows,courtRows,renderThematic,safeHref} from '../web/explorer/thematic.mjs';
const sha='a'.repeat(64),id='synthetic-one',p='/documents/test.pdf';
const a={documents:[{id,pdf:p,sha256:sha,issue_date:'2026-01-01',institution_id:'X'}]}, b={documents:[{id,issue_date:'2026-01-01',institution_id:'X',case_ids:['case-one','15 Nt 3104/2026'],public:{pdf:p.slice(1),html:'listiny/test.html',sha256:sha}}]};
const docs=project(a,b);
test('registry case identities are N:M, including canonical docket strings, with distinct public HTML and PDF',()=>{
 assert.deepEqual(docs[0].caseIds,['case-one','15 Nt 3104/2026']);assert.equal(docs[0].url,p);assert.equal(docs[0].html,'/listiny/test.html');
 const wrong=structuredClone(b);wrong.documents[0].public.sha256='b'.repeat(64);assert.throws(()=>project(a,wrong),/hash/);wrong.documents[0].public.pdf=null;assert.throws(()=>project(a,wrong),/availability/);
});
test('Slalom retains separate recipient rows and rejects wrong hashes/missing rows',()=>{
 const row={id:'r1',document_id:id,recipient_id:'X',recipient_order:0,role:'primary',pdf:p,pdf_sha256:sha};let v=slalomRows({rows:[row,{...row,id:'r2',recipient_id:'Y',role:'cc',recipient_order:1}]},docs);
 assert.equal(v.length,2);assert.match(renderThematic('slalom',v),/data-projection-id="r2"/);assert.throws(()=>slalomRows({rows:[{...row,pdf_sha256:'b'.repeat(64)}]},docs));assert.throws(()=>slalomRows({rows:[row,row]},docs));
});
test('court preserves contextual no-ID records without fabricating a joining record',()=>{
 const x={rows:[{id:'one',godot_document_ids:[id],slalom_document_ids:[]}]},y={rows:[{docket_id:'one',groups:[{id:'incoming',items:[{document_id:id,href:p,link_kind:'pdf'}]}]}]},z={groups:[{id:'archival',items:[{archive_reference_id:'context-only',title_cs:'Historický záznam',href:'https://example.org/archive',link_kind:'archive'}]}]};
 const c=courtRows(x,y,z,docs);assert.equal(c.branches[0].groups[0].items[0].doc.id,id);assert.equal(c.nszGroups[0].items[0].doc,null);assert.match(renderThematic('courts',c),/Historický kontext bez ID/);assert.throws(()=>courtRows(x,{rows:[{...y.rows[0],docket_id:'other'}]},z,docs));assert.throws(()=>safeHref('javascript:alert(1)'));
});
