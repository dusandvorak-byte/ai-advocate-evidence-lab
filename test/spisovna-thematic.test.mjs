import test from 'node:test';import assert from 'node:assert/strict';
import {project} from '../web/explorer/registry.mjs';import {slalomRows,courtRows,renderThematic,safeHref,acquireThematic,assertMembershipParity} from '../web/explorer/thematic.mjs';
const sha='a'.repeat(64),id='synthetic-one',p='/documents/test.pdf',schema_version='1.0';
const a={documents:[{id,pdf:p,sha256:sha,issue_date:'2026-01-01',institution_id:'X'}]}, b={documents:[{id,issue_date:'2026-01-01',institution_id:'X',case_ids:['case-one','15 Nt 3104/2026'],public:{pdf:p.slice(1),html:'listiny/test.html',sha256:sha}}]};
const docs=project(a,b);
test('registry case identities are N:M, including canonical docket strings, with distinct public HTML and PDF',()=>{
 assert.deepEqual(docs[0].caseIds,['case-one','15 Nt 3104/2026']);assert.equal(docs[0].url,p);assert.equal(docs[0].html,'/listiny/test.html');
 const wrong=structuredClone(b);wrong.documents[0].public.sha256='b'.repeat(64);assert.throws(()=>project(a,wrong),/hash/);wrong.documents[0].public.pdf=null;assert.throws(()=>project(a,wrong),/availability/);
});
test('Slalom matches independent original table; rejects missing, duplicate, wrong recipient, version, role, hash and order',()=>{
 const row={id:'r1',document_id:id,recipient_id:'X',recipient_order:0,role:'primary',date:'2026-01-01',pdf:p,pdf_sha256:sha};const second={...row,id:'r2',recipient_id:'Y',role:'copy',recipient_order:1};const original=[row,second];const source={schema_version,filings:1,rows:[row,second]};
 const v=slalomRows(source,docs,original);assert.equal(v.length,2);assert.match(renderThematic('slalom',v),/data-projection-id="r2"/);
 for(const rows of [[row],[row,row],[row,{...second,recipient_id:'X'}],[row,{...second,pdf_sha256:'b'.repeat(64)}],[row,{...second,role:'made-up'}],[row,{...second,recipient_order:2}],[row,{...second,recipient_order:0}]])assert.throws(()=>slalomRows({...source,rows},docs,original));
 assert.throws(()=>slalomRows({...source,schema_version:'unexpected'},docs,original));assert.throws(()=>slalomRows(source,docs,[row]),/Neshoda/);
 assert.equal(slalomRows(source,docs,original).length,2,'recovery does not duplicate or use stale rows');
});
function sources(){return [{schema_version,rows:[{id:'one',case_ids:['case-one'],godot_document_ids:[id],slalom_document_ids:[]}]},{schema_version,rows:[{docket_id:'one',case_ids:['case-one'],counts:{incoming:1,outgoing:0,total:1},groups:[{id:'incoming',items:[{document_id:id,href:p,link_kind:'pdf'}]},{id:'outgoing',items:[]}]}]},{schema_version,counts:{incoming:0,outgoing:0,archival:1,total:1},groups:[{id:'incoming_nsz',items:[]},{id:'outgoing_to_nsz',items:[]},{id:'historical_archive',items:[{archive_reference_id:'context-only',title_cs:'Historický záznam',href:'https://example.org/archive',link_kind:'archive'}]}]}];}
test('court preserves contextual no-ID records without fabricating a joining record',()=>{
 const [active,court,nsz]=sources();const c=courtRows(active,court,nsz,docs,{court:structuredClone(court),nsz:structuredClone(nsz)});assert.equal(c.branches[0].groups[0].items[0].doc.id,id);assert.equal(c.nszGroups[2].items[0].doc,null);assert.match(renderThematic('courts',c),/Historický kontext bez ID/);assert.throws(()=>safeHref('javascript:alert(1)'));
});
test('courts and NSZ fail closed on missing member, group, version, mismatch or duplicate',()=>{
 for(const mutate of [s=>s[1].rows[0].groups[0].items.pop(),s=>s[1].rows[0].groups.pop(),s=>s[1].rows[0].case_ids=['different'],s=>s[1].rows[0].docket_id='other',s=>s[1].schema_version='x',s=>s[1].rows[0].groups[0].items.push(s[1].rows[0].groups[0].items[0]),s=>s[2].groups[2].items.pop()]){const v=sources();const independent=sources();mutate(v);assert.throws(()=>courtRows(...v,docs,{court:independent[1],nsz:independent[2]}));}
 const v=sources(),independent=sources();assert.equal(courtRows(...v,docs,{court:independent[1],nsz:independent[2]}).branches.length,1);
});

test('consistent truncation, same-count substitution and wrong group reject against independent fixture; restored source succeeds',()=>{
 const original=sources(), reference={court:original[1],nsz:original[2]};
 const second={...docs[0],id:'different-existing-doc',url:'/documents/second.pdf'};const both=[...docs,second];
 const runs=[
  v=>{v[1].rows[0].groups[0].items.pop();v[1].rows[0].counts={incoming:0,outgoing:0,total:0};},
  v=>{v[2].groups[2].items.pop();v[2].counts={incoming:0,outgoing:0,archival:0,total:0};},
  v=>{const item=v[1].rows[0].groups[0].items[0];item.document_id=second.id;item.href=second.url;},
  v=>{const row=v[1].rows[0];row.groups[1].items.push(row.groups[0].items.pop());row.counts={incoming:0,outgoing:1,total:1};},
  v=>{v[2].groups[2].items[0].archive_reference_id='different-context';},
  v=>{v[2].groups[2].items[0].href='https://example.org/other-archive';}
 ];
 for(const mutate of runs){const v=sources();mutate(v);assert.throws(()=>courtRows(...v,both,reference),/Neshoda přesných členství/);}
 const restored=sources();assert.equal(courtRows(...restored,docs,reference).branches.length,1);
});
test('without an independently verified same-edition source, withhold court/NSZ view, including the browser entry point',async()=>{
 assert.throws(()=>courtRows(...sources(),docs),{code:'PROJECTION_COMPLETENESS_UNVERIFIED'});
 await assert.rejects(acquireThematic('courts',docs),{code:'PROJECTION_COMPLETENESS_UNVERIFIED'});
});
