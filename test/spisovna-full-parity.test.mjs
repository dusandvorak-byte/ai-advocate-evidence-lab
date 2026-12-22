// Reproduce against current, independently acquired PUBLIC sources only.
// CANNAINSIDER_PUBLIC_FIXTURES must point to a local directory with the seven
// canonical feeds plus slalom-html-rows.json, extracted from the original HTML.
// No figures are hard-coded, no private documents or snapshots are versioned.
import fs from 'node:fs';import path from 'node:path';import test from 'node:test';import assert from 'node:assert/strict';
import {project} from '../web/explorer/registry.mjs';import {graphProjection,renderGraphEdge} from '../web/explorer/document-evidence.mjs';import {slalomRows,courtRows} from '../web/explorer/thematic.mjs';
const dir=process.env.CANNAINSIDER_PUBLIC_FIXTURES;
test('current public-source exact graph parity and projection break/recovery',{skip:!dir},()=>{
 const get=f=>JSON.parse(fs.readFileSync(path.join(dir,f),'utf8'));const canonical=get('details.json'),docs=project(get('registry.json'),canonical),keys=new Set(docs.map(x=>x.id));
 const source=new Set(canonical.documents.flatMap(d=>(d.relations??[]).map(r=>JSON.stringify([d.id,r.type,r.target_id??r.target]))));const edges=new Set(),missing=new Set();
 for(const d of docs){const g=graphProjection(d,docs,true);for(const item of g.items){if(item.mode==='reference')assert.equal(item.edges.length,0);for(const e of item.edges){const rendered=renderGraphEdge(e);const match=/data-edge-source="([^"]+)" data-edge-type="([^"]+)" data-edge-target="([^"]+)"/.exec(rendered);assert.ok(match);edges.add(JSON.stringify(match.slice(1)));}}for(const e of g.missing){const match=/data-edge-source="([^"]+)" data-edge-type="([^"]+)" data-edge-target="([^"]+)"/.exec(renderGraphEdge(e));assert.ok(match);missing.add(JSON.stringify(match.slice(1)));}}
 assert.deepEqual(edges,new Set([...source].filter(x=>keys.has(JSON.parse(x)[2]))));assert.deepEqual(missing,new Set([...source].filter(x=>!keys.has(JSON.parse(x)[2]))));
 const slalom=get('justice-slalom.json'),original=get('slalom-html-rows.json');const s=slalomRows(slalom,docs,original);assert.equal(s.length,original.length);
 const chopped=structuredClone(slalom);chopped.rows.pop();assert.throws(()=>slalomRows(chopped,docs,original));const bad=structuredClone(slalom);bad.rows[0].recipient_id='INVALID';assert.throws(()=>slalomRows(bad,docs,original));
 const active=get('active-court-dockets.json'),index=get('court-publication-index.json'),nsz=get('nsz-prelitigation-timeline.json');const c=courtRows(active,index,nsz,docs);const c2=structuredClone(index);const nonempty=c2.rows.flatMap(x=>x.groups).find(g=>g.items.length);nonempty.items.pop();assert.throws(()=>courtRows(active,c2,nsz,docs));const n2=structuredClone(nsz);n2.groups.find(g=>g.items.length).items.pop();assert.throws(()=>courtRows(active,index,n2,docs));
 console.log('Exact public graph',source.size,'recorded;',edges.size,'available +',missing.size,'missing. Slalom',s.length,'court branches',c.branches.length,'memberships',c.branches.flatMap(x=>x.groups.flatMap(g=>g.items)).length,'NSZ',c.nszGroups.flatMap(g=>g.items).length);
 assert.equal(slalomRows(slalom,docs,original).length, s.length);assert.equal(courtRows(active,index,nsz,docs).branches.length,c.branches.length);
});
