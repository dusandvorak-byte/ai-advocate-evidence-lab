import test from 'node:test';
import assert from 'node:assert/strict';
import {a10ReviewedArchiveTransport} from './runtime-a10-transport-reconciliation.mjs';
import {readFileSync} from 'node:fs';
// CI tests the exact marker-bearing projection without modifying the unmarked
// predecessor checkout. A retained build runs the already installed seam.
const seam = '    const row = source.get(doc.id);';
const installed = '    const row = a10ReviewedArchiveTransport(doc, source.get(doc.id));';
const original = readFileSync(new URL('./runtime-registry-contract.mjs', import.meta.url), 'utf8');
let {projectRuntimeRegistry} = await import('./runtime-registry-contract.mjs');
if (!original.includes(installed)) {
  assert.equal(original.split(seam).length,2);
  const locator = new URL('./runtime-a10-transport-reconciliation.mjs', import.meta.url).href;
  const source = `import {a10ReviewedArchiveTransport} from ${JSON.stringify(locator)};\n` + original.replace(seam, installed);
  ({projectRuntimeRegistry} = await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64')));
}


const correction={"id": "doc-cz-gibs-2026-09-08-gi-3794-4-cj-2026-840502-p", "pdf": "/documents/report-04082026-010/gibs-gi-3794-4-cj-2026-840502-p-2026-09-08-verejna-kopie.pdf", "sha256": "da174448d4cb4ba732f62c8a964d4f711d680d42fe15a97ed0b83e04c00314ac", "successor_sha256": "0eddf0732532e72f0ee302527458a4f812134c8d687f29a125d2f0e7a51e43cc", "source_original_sha256": null};
const doc={id:correction.id,user_title:'title',issue_date:'2026-09-08',public:{pdf:correction.pdf.slice(1),sha256:correction.sha256,source_original_sha256:correction.source_original_sha256}};
const row={id:correction.id,origin:'archive',pdf:correction.pdf,sha256:correction.sha256,registry_sha256:correction.sha256,issue_date:doc.issue_date};
const successor={...doc,public:{...doc.public,sha256:correction.successor_sha256}};
test('predecessor remains byte-exact under successor Worker',()=>assert.equal(a10ReviewedArchiveTransport(doc,row),row));
test('only two exact transport digest cells change',()=>{
  const changed=a10ReviewedArchiveTransport(successor,row);
  assert.deepEqual(changed,{...row,sha256:correction.successor_sha256,registry_sha256:correction.successor_sha256});
  assert.equal(row.sha256,correction.sha256);
});
test('foreign hash, path, source, transport-origin and ID fail closed',()=>{
  for(const [d,t] of [
    [{...successor,public:{...successor.public,sha256:'f'.repeat(64)}},row],
    [{...successor,public:{...successor.public,pdf:'other.pdf'}},row],
    [{...successor,public:{...successor.public,source_original_sha256:'f'.repeat(64)}},row],
    [successor,{...row,origin:'legacy_verified_publication'}],
    [successor,{...row,pdf:'/other.pdf'}],
    [successor,{...row,sha256:correction.successor_sha256}],
    [successor,{...row,registry_sha256:'f'.repeat(64)}],
    [successor,{...row,id:'doc-other'}]
  ])assert.throws(()=>a10ReviewedArchiveTransport(d,t),/A10 exact reviewed/);
});
test('unreviewed and held records cannot acquire corrected transport SHA',()=>{
  for(const id of ['doc-unreviewed','doc-cz-ekk-2026-10-15-pcr-krpo-krpt-gibs-infz-tp']){
    const d={...successor,id};const t={...row,id};
    assert.equal(a10ReviewedArchiveTransport(d,t),t);
    assert.throws(()=>projectRuntimeRegistry({documents:[d]},{documents:[t],counts:{native_mirrors:0}}),/Registry PDF identity mismatch/);
  }
});
test('integrated registry guard preserves old and admits exact new only',()=>{
  const transport={documents:[row],counts:{native_mirrors:0}};
  const before=projectRuntimeRegistry({documents:[doc]},transport);
  const after=projectRuntimeRegistry({documents:[successor]},transport);
  assert.equal(before.documents[0].sha256,correction.sha256);
  assert.equal(after.documents[0].sha256,correction.successor_sha256);
  assert.equal(after.documents[0].registry_sha256,correction.successor_sha256);
  assert.equal(before.counts.total,after.counts.total);
});
