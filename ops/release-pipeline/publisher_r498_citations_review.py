"""Exact #553 documentary-citation review only, no production authority.
Uses existing P1 source endpoint validation, but cannot admit process edges.
"""
import copy,json
import publisher_r498_review as r
PRIOR_RUN=51780785592
PRIOR_RECEIPT_SHA='7828e1f0ba99b9e1653e9515a50669609582a189b39808d2e7aef7d052d30655'
PRIOR_AUTH='494178f3b75ab0a90c41cafe8bce877bd7ba1c20'
PRIOR_REV='d06aca0062670c8fe593d0126a955d18dc5ab8ce'
PRIOR_VERSION='df1651f6-b9fd-4a7a-8772-b9d3429b5158'
PRIOR_MODULE='95966f374c461744e2d0bb37a2a445cb8f03abc3358ce529144913881d0ad9fd'
PRIOR_SNAPSHOT='b87bfeb90198c3fb29c817d1fb81a23dff1d085f671e2db6b208cc4e0a8f8089'
PRIOR_MANIFEST='e97448173abfb3032120eebfadeb4f63918accf16f0ce43ed520f4570ae8a37e'
PUBLIC_HASHES={**r.PUBLIC_HASHES,'canonical':'093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af','release':'2602fd314469f0a097959d3423fa33efb5b66a9e2fef2649ba4900c83877b23c'}
TARGET_CANONICAL='abcd603180b639ca01a66005e09d937fd9c57342ffaa30c59bf205954357e7c6'
TARGET_MANIFEST='4bf9df2baf81ff31a00c2a99dae298ba88052a6d4e287d7af8a8029bfe04440f'
LEDGER_SHA=r.CITATION_SHA
LEDGER_PATH='.release/cannainsider-source/r498-citation438-review.json'

def receipt_check(raw):
    r.req(r.sha(raw)==PRIOR_RECEIPT_SHA,'exact authenticated #553 receipt bytes')
    p=r.load(raw)
    expected={'authorization_sha':PRIOR_AUTH,'status':'live_readback_verified','mode':'r498_p1_worker_first_v1','runtime_version':PRIOR_VERSION,
      'runtime_module_sha256':PRIOR_MODULE,'runtime_snapshot_sha256':PRIOR_SNAPSHOT,'runtime_revision':PRIOR_REV,'target_sha':PRIOR_REV,
      'manifest_sha256':PRIOR_MANIFEST,'canonical_sha256':PUBLIC_HASHES['canonical'],'registry_sha256':PUBLIC_HASHES['registry'],
      'slalom_sha256':PUBLIC_HASHES['slalom'],'changed_metadata_records':169,'changed_documents':0,'downloaded_pdfs':0,'pdf_writes':0,'r2_writes':0,
      'hosts':[{'host':h,'registry_count':498,'verified_documents':0} for h in r.HOSTS]}
    r.req(all(p[k]==v for k,v in expected.items()),'exact #553 receipt identity')
    return p

def public_check(public):
    r.req(set(public)==set(r.HOSTS) and public[r.HOSTS[0]]==public[r.HOSTS[1]],'bilateral P2 predecessor differs')
    p=public[r.HOSTS[0]]
    r.req(set(p)==set(PUBLIC_HASHES) and all(r.sha(p[k])==v for k,v in PUBLIC_HASHES.items()),'P2 predecessor public bytes differ')
    r.req(r.load(p['release'])=={'version':PRIOR_VERSION,'runtime_revision':PRIOR_REV,'runtime_snapshot_sha256':PRIOR_SNAPSHOT,'scope':'d1-authoritative'},
      'exact #553 public release pointer')
    return p['canonical']

def manifest_projection(prior,after,manifest_raw,changed):
    r.req(r.sha(manifest_raw)==PRIOR_MANIFEST,'P2 retained predecessor manifest')
    old,new=r.index(prior),r.index(after);manifest=r.load(manifest_raw);result=copy.deepcopy(manifest)
    prior_entries=r.ids([x['canonical'] for x in manifest['documents']])
    def strip(d):return {k:v for k,v in d.items() if k!='publication_origin'}
    r.req(len(prior_entries)==105 and all(prior_entries[k]==strip(old[k]) for k in prior_entries),'P2 retained predecessor metadata drift')
    for before,item in zip(manifest['documents'],result['documents']):
        k=item['canonical']['id']
        if k in changed:item['canonical']=strip(new[k])
        r.req({f:v for f,v in before.items() if f!='canonical'}=={f:v for f,v in item.items() if f!='canonical'}
          and before['canonical']['public']==item['canonical']['public'],'P2 retained PDF/object descriptor drift')
    r.req(len(changed&set(prior_entries))==44,'P2 exact retained impact')
    raw=(json.dumps(result,ensure_ascii=False,indent=2)+'\n').encode()
    r.req(r.sha(raw)==TARGET_MANIFEST and len(raw)==360305,'P2 exact retained target manifest')
    return raw

def project(canonical,manifest_raw,ledger_raw):
    r.req(r.sha(canonical)==PUBLIC_HASHES['canonical'] and r.sha(ledger_raw)==LEDGER_SHA,'P2 exact rebind input')
    prior=r.load(canonical)
    # The immutable #544 source-evidence ledger retains its historical anchor;
    # all endpoint pins and no existing/inverse relation checks are re-run on #553.
    after,changed=r.relation_projection(prior,ledger_raw,stage='citation')
    r.req(len(changed)==154,'P2 exact changed rows')
    r.require_delta(prior,after,changed,{'relations','document_relation_evidence_v1'})
    old,new=r.index(prior),r.index(after)
    for k in old:
        # In particular no P1 response/remedy/continuation or purpose rewrites.
        r.req(old[k].get('godot_relation_evidence_v1')==new[k].get('godot_relation_evidence_v1')
          and old[k].get('purpose_evidence_v1')==new[k].get('purpose_evidence_v1')
          and old[k]['public']==new[k]['public'],'P2 changed P1 or PDF metadata')
        if k in changed:
            prev=old[k].get('relations',[]);rel=new[k]['relations']
            r.req(rel[:len(prev)]==prev and all(e['type']=='odkazuje_na' for e in rel[len(prev):]),'P2 changed existing process relations')
    r.req(sum('purpose_evidence_v1' in d for d in old.values())==123 and
        sum(len(d.get('purpose_evidence_v1',{}).get('components',[])) for d in old.values())==174 and
        sum(len(d.get('godot_relation_evidence_v1',[])) for d in old.values())==105,'P2 P1 predecessor count drift')
    raw=r.enc(after);r.req(r.sha(raw)==TARGET_CANONICAL,'P2 exact target canonical digest')
    return raw,manifest_projection(prior,after,manifest_raw,changed)

def review(receipt_raw,public,manifest_raw,ledger_raw):
    receipt_check(receipt_raw)
    canonical=public_check(public)
    target,manifest=project(canonical,manifest_raw,ledger_raw)
    # Digest-only public projection: no raw D1, no runtime snapshot or Worker
    # proof; separate protected combined review and authorization would be required.
    return {'status':'r498_p2_public_documentary_review_verified','production_authority':False,'publication_capsule_issued':False,
        'prior_run':PRIOR_RUN,'prior_receipt_sha256':PRIOR_RECEIPT_SHA,'prior_authorization_sha':PRIOR_AUTH,
        'prior_worker_version':PRIOR_VERSION,'prior_runtime_revision':PRIOR_REV,'prior_snapshot_sha256':PRIOR_SNAPSHOT,
        'prior_runtime_module_sha256':PRIOR_MODULE,'prior_manifest_sha256':PRIOR_MANIFEST,'prior_public_hashes':PUBLIC_HASHES,
        'citation_ledger_sha256':LEDGER_SHA,'ledger_historical_prior_run':r.PRIOR_RUN,'target_canonical_sha256':r.sha(target),
        'target_manifest_sha256':r.sha(manifest),'target_manifest_size':len(manifest),'document_count':498,
        'documentary_citations':438,'endpoints':229,'changed_records':154,'retained_changed_records':44,
        'new_process_edges':0,'new_godot_annotations':0,'purpose_records_preserved':123,'purpose_components_preserved':174,
        'godot_annotations_preserved':105,'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0,
        'raw_d1_review_required':True,'combined_ui_worker_review_required':True,'owner_authorization_required':True}
