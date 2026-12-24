import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {articles,cards,projectCard} from '../web/explorer/case-cards.mjs';
import {project} from '../web/explorer/registry.mjs';

const [court,order]=cards;
const fixture=(id,date=null,caseIds=[])=>({id,date,caseIds,kind:'state_record',links:[]});
test('timeline never invents missing rows or dates; same days are reported together',()=>{
 const ids=court.groups[0].steps.map(x=>x[0]);
 const result=projectCard(court,[fixture(ids[0]),fixture(ids[1],'2026-10-12'),fixture(ids[2],'2026-10-12')]);
 assert.equal(result.groups[0].steps.length,3);
 assert.equal(result.groups[0].steps.at(-1).doc.date,null);
 assert.equal(result.missing,2);
 assert.deepEqual(result.latest.map(s=>s.doc.id),ids.slice(1,3));
 assert.equal(result.graphId,court.graphId);
 assert.equal(projectCard(court,[]).latest.length,0);
});
test('only exact case tags add context; a mention alone never assigns a listina',()=>{
 const id=court.groups[0].steps[0][0];
 const same=fixture('qa-same','2026-10-01',[court.exactCaseId]);
 const mention={...fixture('qa-mention'),reference:'18 A 23/2026'};
 assert.deepEqual(projectCard(court,[fixture(id),same,mention]).more,[same]);
 assert.deepEqual(projectCard(order,[same,mention]).more,[]);
});
test('articles never appear as timeline steps',()=>{
 const ids=new Set(cards.flatMap(c=>c.groups.flatMap(g=>g.steps.map(([id])=>id))));
 assert.ok(articles.every(a=>a.sources.every(s=>!ids.has(s))));
 assert.equal(new URL(articles[0].href).origin,'https://cannainsider.eu');
});
if(process.argv.length===4)test('both case cards and article source resolve against the public registry',async()=>{
 const input=await Promise.all(process.argv.slice(2).map(async p=>JSON.parse(await readFile(p,'utf8'))));
 const docs=project(...input);
 for(const card of cards){
  const v=projectCard(card,docs);
  assert.equal(v.missing,0);
  assert.ok(v.latest.length>0);
  assert.ok(v.graphId);
  assert.ok(v.groups.flatMap(g=>g.steps).every(x=>x.doc.url?.startsWith('/documents/')));
 }
 assert.ok(projectCard(court,docs).more.length>0);
 assert.ok(articles.every(a=>a.sources.every(id=>docs.some(d=>d.id===id&&d.url))));
});
