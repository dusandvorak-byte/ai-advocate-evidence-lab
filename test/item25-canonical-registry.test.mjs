import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const read = p => JSON.parse(readFileSync(new URL('../'+p, import.meta.url), 'utf8'));
const id = 'doc-cz-2026-11-29-selected-os-3104-prelozeni';
const duplicate = 'doc-cz-batch-2026-11-27-25-os-prostejov-3104-prelozeni';
const original = 'e6e2e7566779d4652d973477d36a9058409ee143453be67d679acf2696f5ccf5';
const approved = '44062f740b5d9da88431aea9283175a42381c19b489356339e21e76ad118671b';
test('item 25 merges into its established canonical ID and uses the reviewed public copy', () => {
  const sources = read('project-memory/document-sources.json').sources;
  const merged = new Map();
  for (const source of sources) {
    for (const doc of read(source.path).documents) {
      const previous = merged.get(doc.id) || {};
      merged.set(doc.id, {...previous,...doc,public:{...previous.public,...doc.public}});
    }
  }
  assert.equal(merged.has(duplicate), false);
  assert.deepEqual([...merged.values()].filter(d=>d.public?.source_original_sha256===original).map(d=>d.id), [id]);
  const d=merged.get(id);
  assert.equal(d.public.sha256, approved);
  assert.equal(d.public.source_original_sha256, original);
  assert.equal(d.public.pdf, 'documents/2026-11-12/25-os-prostejov-3104-prelozeni-verejna-kopie.pdf');
  assert.equal(d.public.html, 'listiny/'+id+'.html');
  assert.ok(d.case_ids.includes('case-cz-os-pro-2t104-2010-obnova'));
  for (const file of ['active-court-dockets.json','cases.json','english-godot-translations.json']) {
    const data=JSON.stringify(read('project-memory/'+file));
    assert.ok(data.includes(id), file);
    assert.ok(!data.includes(duplicate), file);
  }
});
