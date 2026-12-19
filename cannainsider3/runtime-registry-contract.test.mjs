import test from 'node:test';
import assert from 'node:assert/strict';
import {assertRegistryIdentity,projectRuntimeRegistry} from './runtime-registry-contract.mjs';

const hash = 'a'.repeat(64);
const doc = {
  id:'doc-sandbox-test',
  public:{pdf:'documents/test.pdf',sha256:hash}
};
const row = {
  id:doc.id,
  pdf:'/documents/test.pdf',
  sha256:hash
};
const canonical = (...documents)=>({documents});
const registry = (...documents)=>({
  documents,
  counts:{total:documents.length}
});

test('empty baseline',()=>{
  assert.equal(assertRegistryIdentity(canonical(),registry()),true);
});

test('matching publication',()=>{
  assert.equal(assertRegistryIdentity(canonical(doc),registry(row)),true);
});

test('historical rows outside D1 rejected',()=>{
  assert.throws(()=>assertRegistryIdentity(canonical(),registry(row)));
});

test('duplicate IDs rejected',()=>{
  assert.throws(()=>assertRegistryIdentity(canonical(doc,doc),registry(row,row)));
});

test('equal counts with different IDs rejected',()=>{
  assert.throws(()=>assertRegistryIdentity(
    canonical(doc),registry({...row,id:'doc-other'})
  ));
});

test('different PDF digest rejected',()=>{
  assert.throws(()=>assertRegistryIdentity(
    canonical(doc),registry({...row,sha256:'b'.repeat(64)})
  ));
});

test('different PDF path rejected',()=>{
  assert.throws(()=>assertRegistryIdentity(
    canonical(doc),registry({...row,pdf:'/documents/other.pdf'})
  ));
});

test('historical issue_date drift is rejected before projection',()=>{
  const canonicalDoc={...doc,issue_date:'2026-11-29'};
  assert.throws(()=>assertRegistryIdentity(
    canonical(canonicalDoc),registry({...row,issue_date:'2026-11-28'})
  ),/issue_date mismatch/);
  assert.equal(projectRuntimeRegistry(
    canonical(canonicalDoc),registry({...row,issue_date:'2026-11-29'})
  ).documents[0].issue_date,'2026-11-29');
});

test('rollback to empty baseline',()=>{
  assertRegistryIdentity(canonical(doc),registry(row));
  assert.equal(assertRegistryIdentity(canonical(),registry()),true);
});


test('D1 excludes historical rows outside active snapshot',()=>{
  const result=projectRuntimeRegistry(canonical(),registry(row));
  assert.equal(result.documents.length,0);
  assert.equal(result.counts.total,0);
});

test('D1 publication selects exact transport identity',()=>{
  const extra={...row,id:'doc-historical-extra'};
  const result=projectRuntimeRegistry(
    canonical(doc),registry(row,extra)
  );
  assert.equal(result.documents.length,1);
  assert.equal(result.documents[0].id,doc.id);
});

test('missing PDF transport fails closed',()=>{
  assert.throws(()=>projectRuntimeRegistry(
    canonical(doc),registry()
  ));
});

test('projection preserves PDF integrity',()=>{
  assert.throws(()=>projectRuntimeRegistry(
    canonical(doc),registry({...row,sha256:'b'.repeat(64)})
  ));
});

test('duplicate transport rejected',()=>{
  assert.throws(()=>projectRuntimeRegistry(
    canonical(doc),registry(row,row)
  ));
});

test('publication and rollback use same projection',()=>{
  assert.equal(projectRuntimeRegistry(
    canonical(doc),registry(row)
  ).counts.total,1);

  assert.equal(projectRuntimeRegistry(
    canonical(),registry(row)
  ).counts.total,0);
});


test('source digest without public PDF is preserved',()=>{
  const d={id:'doc-source',public:{pdf:null,sha256:hash}};
  const r={id:d.id,pdf:null,sha256:null,registry_sha256:hash};
  assert.equal(assertRegistryIdentity(canonical(d),registry(r)),true);
  assert.equal(projectRuntimeRegistry(
    canonical(d),registry(r)
  ).documents[0].registry_sha256,hash);
});

test('different source digest without PDF rejected',()=>{
  const d={id:'doc-source',public:{pdf:null,sha256:hash}};
  const r={id:d.id,pdf:null,sha256:null,registry_sha256:'b'.repeat(64)};
  assert.throws(()=>assertRegistryIdentity(canonical(d),registry(r)));
});

test('public digest without PDF rejected',()=>{
  const d={id:'doc-source',public:{pdf:null,sha256:hash}};
  const r={id:d.id,pdf:null,sha256:hash,registry_sha256:hash};
  assert.throws(()=>assertRegistryIdentity(canonical(d),registry(r)));
});

test('published PDF requires digest',()=>{
  const d={...doc,public:{...doc.public,sha256:null}};
  assert.throws(()=>assertRegistryIdentity(
    canonical(d),registry({...row,sha256:null})
  ));
});

test('record without PDF or source digest remains valid',()=>{
  const d={id:'doc-source',public:{pdf:null,sha256:null}};
  const r={id:d.id,pdf:null,sha256:null,registry_sha256:null};
  assert.equal(assertRegistryIdentity(canonical(d),registry(r)),true);
});

test('malformed digest rejected',()=>{
  const d={...doc,public:{...doc.public,sha256:'invalid'}};
  assert.throws(()=>assertRegistryIdentity(
    canonical(d),registry({...row,sha256:'invalid'})
  ));
});


test('native mirror count follows active D1 membership',()=>{
  const r={...row,origin:'archive'};
  const t={
    documents:[r],
    counts:{total:1,native_mirrors:1},
    native_mirror_ids:[r.id]
  };
  const active=projectRuntimeRegistry(canonical(doc),t);
  assert.equal(active.counts.native_mirrors,1);
  assert.equal(active.documents.length,1);
  assert.equal('native_mirror_ids' in active,false);
  const rollback=projectRuntimeRegistry(canonical(),t);
  assert.equal(rollback.counts.native_mirrors,0);
});

test('native mirror count without identity rejected',()=>{
  const t={
    documents:[{...row,origin:'archive'}],
    counts:{total:1,native_mirrors:1}
  };
  assert.throws(()=>projectRuntimeRegistry(canonical(doc),t));
});

test('duplicate native mirror identity rejected',()=>{
  const t={
    documents:[{...row,origin:'archive'}],
    counts:{total:1,native_mirrors:2},
    native_mirror_ids:[row.id,row.id]
  };
  assert.throws(()=>projectRuntimeRegistry(canonical(doc),t));
});

test('registry order follows original chronology',()=>{
  const a={id:'doc-a',public:{pdf:null,sha256:null}};
  const b={id:'doc-b',public:{pdf:null,sha256:null}};
  const c={id:'doc-c',public:{pdf:null,sha256:null}};
  const t=registry(
    {id:a.id,date:'2026-01-01'},
    {id:c.id,date:'2026-12-01'},
    {id:b.id,date:'2026-12-01'}
  );
  const p=projectRuntimeRegistry(canonical(a,c,b),t);
  assert.deepEqual(p.documents.map(d=>d.id),
    ['doc-b','doc-c','doc-a']);
});

test('archive repair count follows active snapshot',()=>{
  const t=registry({...row,origin:'archive',archive_repair:true});
  t.counts.archive_repairs=1;
  assert.equal(projectRuntimeRegistry(
    canonical(doc),t
  ).counts.archive_repairs,1);
  assert.equal(projectRuntimeRegistry(
    canonical(),t
  ).counts.archive_repairs,0);
});
