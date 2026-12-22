import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {jointFilingId,publicationEvidence,evidenceRelations,evidenceDirection,evidenceType} from '../web/explorer/document-evidence.mjs';
import {cards,projectCard} from '../web/explorer/case-cards.mjs';
import {project} from '../web/explorer/registry.mjs';

test('URL or document name alone never marks a public file as checked',()=>{
 assert.equal(publicationEvidence({id:jointFilingId,url:null}).state,'no-public-url');
 assert.equal(publicationEvidence({id:jointFilingId,url:'/documents/wrong.pdf',publicSha:'a'.repeat(64)}).state,'registered-url');
 assert.equal(publicationEvidence({id:'another',url:'/documents/file.pdf',publicSha:'a'.repeat(64)}).state,'registered-url');
});
test('recorded relations are directional and unknown targets remain unknown',()=>{
 const x={id:'a',registerLinks:[{type:'doklada',target:'b'},{type:'souvisi',target:'missing'}]};
 const y={id:'b',registerLinks:[{type:'reakce_na',target:'a'}]};
 const r=evidenceRelations(x,[x,y]);
 assert.deepEqual(r.outgoing,[{kind:'dokládá',target:y},{kind:'souvisí s',target:null}]);
 assert.deepEqual(r.incoming,[{kind:'reaguje na',target:y}]);
});
if(process.argv.length===4)test('both case cards point to a single live ID and the bound public proof', async()=>{
 const pair=await Promise.all(process.argv.slice(2).map(async p=>JSON.parse(await readFile(p,'utf8'))));
 const docs=project(...pair);
 const doc=docs.find(d=>d.id===jointFilingId);
 const on=cards.filter(c=>projectCard(c,docs).groups.flatMap(g=>g.steps).some(s=>s.doc===doc));
 assert.deepEqual(on.map(c=>c.reference).sort(),['18 A 17/2026','18 A 23/2026']);
 assert.ok(on.every(c=>doc.caseIds.includes(c.exactCaseId)));
 assert.equal(evidenceType(doc,'Podání'),'Důkazní doplnění');
 assert.equal(evidenceDirection(doc),'Odchozí podání');
 assert.equal(doc.receivedDate,null);
 assert.equal(doc.differentFromSource,true);
 assert.equal(publicationEvidence(doc).state,'matching-readback');
 assert.equal(publicationEvidence({...doc,publicSha:'0'.repeat(64)}).state,'registered-url');
 assert.equal(publicationEvidence({...doc,url:'/documents/alternative.pdf'}).state,'registered-url');
 const rel=evidenceRelations(doc,docs);
 assert.deepEqual(rel.outgoing.map(x=>x.kind),['navazuje na','navazuje na','dokládá']);
 assert.ok(rel.outgoing.every(x=>x.target));
});

test("HTML-only record is clearly distinct from no public link",()=>{assert.equal(publicationEvidence({id:"html-only",html:"/listiny/test.html",url:null}).state,"registered-html");});
