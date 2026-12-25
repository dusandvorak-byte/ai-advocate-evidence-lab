export function assertRegistryIdentity(canonical, registry) {
  function index(state, name) {
    if (!Array.isArray(state?.documents)) {
      throw Error(name + ' registry shape');
    }

    const ids = new Map();

    for (const row of state.documents) {
      if (typeof row?.id !== 'string' ||
          !/^doc-[a-z0-9-]+$/.test(row.id) ||
          ids.has(row.id)) {
        throw Error(name + ' registry identity');
      }
      ids.set(row.id, row);
    }

    return ids;
  }

  const c = index(canonical, 'Canonical');
  const r = index(registry, 'Unified');

  if (c.size !== r.size || registry.counts?.total !== r.size) {
    throw Error('Registry count mismatch');
  }

  for (const [id, doc] of c) {
    const row = r.get(id);

    if (!row) {
      throw Error('Registry ID mismatch');
    }

    const pdf = doc.public?.pdf;
    const canonicalPath = pdf ? '/' + pdf.replace(/^\/+/, '') : null;
    const registryPath = row.pdf ? '/' + row.pdf.replace(/^\/+/, '') : null;

    if (canonicalPath !== registryPath) {
      throw Error('Registry PDF path mismatch');
    }

    // The canonical record is authoritative for public metadata. A transport
    // row with a different historical date is a data regression, not a value
    // that may be silently projected into /api/registry.
    if ((doc.issue_date ?? null) !== (row.issue_date ?? null)) {
      throw Error('Registry issue_date mismatch');
    }

    const canonicalHash = doc.public?.sha256 ?? null;
    const publicHash = row.sha256 ?? null;
    const sourceHash = row.registry_sha256 ?? null;

    for (const hash of [canonicalHash, publicHash, sourceHash]) {
      if (hash !== null &&
          (typeof hash !== 'string' || !/^[a-f0-9]{64}$/.test(hash))) {
        throw Error('Invalid registry digest');
      }
    }

    if (canonicalPath !== null) {
      if (canonicalHash === null || canonicalHash !== publicHash) {
        throw Error('Registry PDF identity mismatch');
      }
    } else {
      if (publicHash !== null) {
        throw Error('Public digest without public PDF');
      }

      if (canonicalHash !== sourceHash) {
        throw Error('Registry source identity mismatch');
      }
    }
  }

  return true;
}


export function projectRuntimeRegistry(canonical, transport) {
  if (!Array.isArray(canonical?.documents) ||
      !Array.isArray(transport?.documents)) {
    throw Error('Runtime registry shape');
  }

  const source = new Map();

  for (const row of transport.documents) {
    if (source.has(row.id)) {
      throw Error('Duplicate transport ID');
    }
    source.set(row.id, row);
  }

  const documents = canonical.documents.map(doc => {
    const row = source.get(doc.id);

    if (!row) {
      throw Error('Missing document transport identity');
    }

    return {
      ...row,
      title_cs: doc.user_title ?? row.title_cs,
      title_en: doc.title_en ?? row.title_en,
      side: doc.submission_side ?? null,
      document_type: doc.document_type ?? null,
      institution_id: doc.institution_id ?? null,
      issue_date: doc.issue_date ?? null,
      ...(Object.hasOwn(doc,'source_identity_review_v1')?{source_identity_hold:true}:{})
    };
  });

  documents.sort((a,b)=>
    String(b.date??'').localeCompare(String(a.date??'')) ||
    a.id.localeCompare(b.id)
  );

  const mirrorIds=transport.native_mirror_ids??[];

  if(!Array.isArray(mirrorIds) ||
     new Set(mirrorIds).size!==mirrorIds.length ||
     mirrorIds.length!==(transport.counts?.native_mirrors??0)){
    throw Error('Native mirror identity unavailable');
  }

  for(const id of mirrorIds){
    if(source.get(id)?.origin!=='archive'){
      throw Error('Invalid native mirror identity');
    }
  }

  const activeIds=new Set(documents.map(d=>d.id));
  const counts={
    total:documents.length,
    archive:documents.filter(d=>d.origin==='archive').length,
    native_new:documents.filter(d=>d.origin==='fastpublish').length,
    native_mirrors:mirrorIds.filter(id=>activeIds.has(id)).length
  };

  const legacy=documents.filter(
    d=>d.origin==='legacy_verified_publication'
  ).length;

  if(legacy || 'legacy_public_mirrors' in transport.counts){
    counts.legacy_public_mirrors=legacy;
  }

  const repairs=documents.filter(d=>d.archive_repair===true).length;

  if(repairs || 'archive_repairs' in transport.counts){
    counts.archive_repairs=repairs;
  }

  const {native_mirror_ids,...publicTransport}=transport;

  const registry={
    ...publicTransport,
    documents,
    counts
  };

  assertRegistryIdentity(canonical, registry);
  return registry;
}
