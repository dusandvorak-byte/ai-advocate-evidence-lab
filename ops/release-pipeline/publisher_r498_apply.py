"""Exact R498 P1 combined metadata/UI admission. No standalone publisher.
Call ONLY from existing protected serialization with authenticated artifacts.
All serialized proof and attempt objects contain digests/identities, never D1 rows.
"""
import copy, json, hashlib, re
import publisher_r498_review as r

DATA_PROOF_SHA='b18364ce8ca338e1ae709ed1d2703dd3fcbfc99e67c34a5f637fe347b3fe0b2a'
DATA_RUN=51773551412
DATA_ARTIFACT=17844195591
DATA_SOURCE='58d5722563d19226f47ad04a9139ae74baee8219'
DATA_ZIP_SHA='a1a0a353486d00d8a4ec013f64ec639d065ed6bea6540cb3cf9960324a48df2f'
TARGET_SNAPSHOT='b87bfeb90198c3fb29c817d1fb81a23dff1d085f671e2db6b208cc4e0a8f8089'
TARGET_CANONICAL='093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af'
TARGET_MANIFEST='e97448173abfb3032120eebfadeb4f63918accf16f0ce43ed520f4570ae8a37e'
DATA_MODULE='dcc40bc8385934b9ca3e8ff67d08855a59ddce509fcaf4e0d2d3d86048c15a1d'
UI_PINS={
'explorer/app.mjs':('5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',67817),
'explorer/registry.mjs':('1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',22917),
'explorer/document-evidence.mjs':('96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',8320),
}

GIT_PRIOR_BLOB='44f79442d413c0f53fdc4bbb8e2b7bea8065e12b'
GIT_PRIOR_SHA='7fac96f05ca142487d61c5d3795feb8330d68e0cb8537783fdf02eba38d6ed55'
GIT_TARGET_BLOB='8f9ba429a2d2e89210df845b4cdc161c98f61919'
GIT_TARGET_SHA='be76a45de0a629ba6231fa17552f17ec52f4491ac1f08329c4399b46d9859138'
GIT_PATHS=('data/documents-2026.json','web/data/documents-2026.json')
FIELDS=('relations','godot_relation_evidence_v1','purpose_evidence_v1')
def git_projection(git_raw,prior_canonical,target_canonical):
    req(sha(git_raw)==GIT_PRIOR_SHA and git_blob(git_raw)==GIT_PRIOR_BLOB and sha(prior_canonical)==r.PUBLIC_HASHES['canonical']
       and sha(target_canonical)==TARGET_CANONICAL,'exact public Git / D1 predecessor and target pins')
    g=r.load(git_raw);old=r.index(r.load(prior_canonical));new=r.index(r.load(target_canonical));rows=r.index(g)
    changed={k for k in old if old[k]!=new[k]};req(len(changed)==169 and set(rows)==set(old)==set(new),'Git projection exact records')
    before=copy.deepcopy(g)
    for k in changed:
        d=rows[k];o=old[k];n=new[k]
        req(d['public']['pdf']==o['public']['pdf'] and d['public']['sha256']==o['public']['sha256'],'Git endpoint PDF identity')
        for field in FIELDS:
            if o.get(field)!=n.get(field) or (field in o)!=(field in n):
                req((field in d)==(field in o) and d.get(field)==o.get(field) and field in n,'Git before field identity')
                d[field]=copy.deepcopy(n[field])
    r.require_delta(before,g,changed,set(FIELDS))
    raw=(json.dumps(g,ensure_ascii=False,indent=2)+'\n').encode()
    req(sha(raw)==GIT_TARGET_SHA and git_blob(raw)==GIT_TARGET_BLOB,'exact Git target bytes differ')
    return raw
def git_plan(sync,prior_canonical,target_canonical):
    tree=sync.release_tree(r.PRIOR_REV)
    req(all(tree.get(p,{}).get('mode')=='100644' and tree[p].get('type')=='blob' for p in GIT_PATHS),'Git canonical aliases unavailable')
    raw=sync.git_blob(GIT_PATHS[0],tree)
    req(raw==sync.git_blob(GIT_PATHS[1],tree),'Git prior canonical aliases differ')
    new=git_projection(raw,prior_canonical,target_canonical)
    return tree,dict.fromkeys(GIT_PATHS,GIT_TARGET_BLOB),{GIT_TARGET_BLOB:new}

COMMIT=re.compile('[a-f0-9]{40}\\Z')
UUID=re.compile('[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}\\Z')
def req(ok,msg):r.req(ok,msg)
def sha(b):return r.sha(b)
def seal(v):return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()+b'\n'
def valid_sha(v):return isinstance(v,str) and r.SHA.fullmatch(v)
def valid_commit(v):return isinstance(v,str) and COMMIT.fullmatch(v)
def positive(v):return type(v) is int and v>0
def git_blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def metadata_proof(raw):
    req(sha(raw)==DATA_PROOF_SHA,'R498 protected producer proof digest')
    p=r.load(raw)
    req(p['source_sha']==DATA_SOURCE and p['run_id']==DATA_RUN and p['run_attempt']==1 and p['status']=='r498_read_only_review_verified'
      and p['production_authority'] is False and p['publication_capsule_issued'] is False and p['final_ui_overlay_review_required'] is True
      and p['target_snapshot_sha256']==TARGET_SNAPSHOT and p['target_canonical_sha256']==TARGET_CANONICAL and p['target_manifest_sha256']==TARGET_MANIFEST
      and p['metadata_only_runtime_module_sha256']==DATA_MODULE and p['metadata_only_runtime_module_bytes']==4170900
      and p['changed_records']==169 and p['retained_changed_records']==30 and p['relations']==58 and p['godot_annotations']==36
      and p['purpose_records']==123 and p['purpose_components']==174 and p['document_count']==498
      and p['worker_first_required'] is True and all(p[k]==0 for k in ('pdf_writes','r2_writes','worker_writes','d1_writes')),
      'R498 protected producer exact scope')
    return p
def rederive(*,data_proof_raw,receipt_raw,manifest_raw,prior_row,public,core,purpose):
    sealed=metadata_proof(data_proof_raw)
    actual,target_manifest=r.protected_review(receipt_raw=receipt_raw,manifest_raw=manifest_raw,prior_row=prior_row,public=public,core=core,purpose=purpose)
    req(all(sealed.get(k)==v for k,v in actual.items()),'fresh R498 projection differs from #547')
    c,m,_,_=r.project(core,purpose,prior_row['canonical_json'].encode(),manifest_raw)
    s=prior_row['slalom_json'].encode()
    req(m==target_manifest and sha(c)==TARGET_CANONICAL and sha(c+b'\0'+s)==TARGET_SNAPSHOT and sha(m)==TARGET_MANIFEST,'fresh target bytes differ')
    return c,s,m
def validate_overlay(receipt_raw,descriptor,files):
    req(sha(receipt_raw)==r.PRIOR_RECEIPT_SHA,'exact retained overlay predecessor')
    old=r.load(receipt_raw)['editorial_overlay']
    req(set(descriptor)==set(old) and valid_commit(descriptor['design_source_sha']) and valid_commit(descriptor['payload_source_sha'])
      and descriptor['design_source_sha']==descriptor['payload_source_sha']!=old['payload_source_sha']
      and positive(descriptor['audit_run']) and descriptor['audit_run']!=old['audit_run'] and valid_sha(descriptor['artifact_sha256']),
      'new protected editorial source required')
    fields=descriptor['files'];before=old['files']
    req(set(fields)==set(before)==set(files) and len(fields)==20,'retained overlay inventory')
    req({path for path in fields if fields[path]!=before[path]}==set(UI_PINS),'exact three-file overlay delta')
    for path,b in files.items():
        expected={'sha256':sha(b),'size':len(b),'git_blob':git_blob(b)}
        req(fields[path]==expected,'overlay actual bytes drift: '+path)
        if path in UI_PINS:req((expected['sha256'],expected['size'])==UI_PINS[path],'changed UI pin differs: '+path)
    return descriptor
def combined_review(*,data_proof_raw,receipt_raw,descriptor,files,old_bundle,metadata_bundle,target_bundle,source_sha,run_id,run_attempt):
    p=metadata_proof(data_proof_raw)
    validate_overlay(receipt_raw,descriptor,files)
    req(valid_commit(source_sha) and source_sha!=DATA_SOURCE and positive(run_id) and run_id!=DATA_RUN and positive(run_attempt),
        'distinct protected combined-review producer')
    req(sha(old_bundle)==r.PRIOR_MODULE and sha(metadata_bundle)==DATA_MODULE and len(metadata_bundle)==p['metadata_only_runtime_module_bytes']
      and target_bundle not in (old_bundle,metadata_bundle) and len(target_bundle)>0,'exact original, metadata-only and combined rebuilds')
    prior=r.load(receipt_raw)
    return {'schema':'r498_combined_protected_review_v1','production_authority':False,'publication_capsule_issued':False,
      'data_proof_sha256':DATA_PROOF_SHA,'data_run_id':DATA_RUN,'data_artifact_id':DATA_ARTIFACT,'source_sha':source_sha,'run_id':run_id,
      'run_attempt':run_attempt,'prior_run':r.PRIOR_RUN,'prior_receipt_sha256':r.PRIOR_RECEIPT_SHA,'prior_manifest_sha256':r.PRIOR_MANIFEST_SHA,
      'prior_worker_version':r.PRIOR_WORKER,'prior_snapshot_sha256':r.PRIOR_SNAPSHOT,'prior_d1_authorization_sha':r.D1_AUTH,'prior_d1_manifest_sha256':r.D1_MANIFEST,
      'prior_runtime_module_sha256':r.PRIOR_MODULE,'base_code_commit':prior['code_commit'],'prior_builder_sha':prior['authorization_sha'],'target_builder_sha':source_sha,
      'target_snapshot_sha256':TARGET_SNAPSHOT,'target_canonical_sha256':TARGET_CANONICAL,'target_manifest_sha256':TARGET_MANIFEST,
      'target_runtime_module_sha256':sha(target_bundle),'target_runtime_module_bytes':len(target_bundle),
      'git_prior_blob':GIT_PRIOR_BLOB,'git_prior_sha256':GIT_PRIOR_SHA,'git_target_blob':GIT_TARGET_BLOB,'git_target_sha256':GIT_TARGET_SHA,
      'editorial_overlay':descriptor,'editorial_overlay_sha256':sha(seal(descriptor)),'records':169,'retained_records':30,'relations':58,
      'godot_annotations':36,'purpose_records':123,'purpose_components':174,'document_count':498,'worker_first_required':True,
      'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0}
def capsule_candidate(proof_raw, *, authenticated_proof_sha, artifact_id, artifact_zip_sha, source_sha, run_id, run_attempt, receipt_raw):
    # Caller must independently authenticate successful protected combined producer,
    # exact workflow/job, ZIP metadata and member before invoking this constructor.
    req(sha(proof_raw)==authenticated_proof_sha and positive(artifact_id) and valid_sha(artifact_zip_sha),'combined protected proof transport')
    p=r.load(proof_raw);prior=r.load(receipt_raw)
    expected_keys={'schema','production_authority','publication_capsule_issued','data_proof_sha256','data_run_id','data_artifact_id','source_sha','run_id','run_attempt',
      'prior_run','prior_receipt_sha256','prior_manifest_sha256','prior_worker_version','prior_snapshot_sha256','prior_d1_authorization_sha','prior_d1_manifest_sha256',
      'prior_runtime_module_sha256','base_code_commit','prior_builder_sha','target_builder_sha','target_snapshot_sha256','target_canonical_sha256','target_manifest_sha256',
      'target_runtime_module_sha256','target_runtime_module_bytes','git_prior_blob','git_prior_sha256','git_target_blob','git_target_sha256','editorial_overlay',
      'editorial_overlay_sha256','records','retained_records','relations','godot_annotations','purpose_records','purpose_components','document_count','worker_first_required',
      'pdf_writes','r2_writes','d1_writes','worker_writes'}
    req(set(p)==expected_keys,'combined proof contains extra or missing fields')
    req(sha(receipt_raw)==r.PRIOR_RECEIPT_SHA and p['schema']=='r498_combined_protected_review_v1'
      and p['production_authority'] is False and p['publication_capsule_issued'] is False
      and (p['source_sha'],p['run_id'],p['run_attempt'])==(source_sha,run_id,run_attempt) and valid_commit(source_sha) and positive(run_id) and positive(run_attempt)
      and p['data_proof_sha256']==DATA_PROOF_SHA and p['data_run_id']==DATA_RUN and p['data_artifact_id']==DATA_ARTIFACT
      and p['prior_run']==r.PRIOR_RUN and p['prior_receipt_sha256']==r.PRIOR_RECEIPT_SHA and p['prior_manifest_sha256']==r.PRIOR_MANIFEST_SHA
      and p['prior_worker_version']==r.PRIOR_WORKER and p['prior_snapshot_sha256']==r.PRIOR_SNAPSHOT
      and p['prior_d1_authorization_sha']==r.D1_AUTH and p['prior_d1_manifest_sha256']==r.D1_MANIFEST
      and p['target_snapshot_sha256']==TARGET_SNAPSHOT and p['target_canonical_sha256']==TARGET_CANONICAL and p['target_manifest_sha256']==TARGET_MANIFEST
      and p['prior_runtime_module_sha256']==r.PRIOR_MODULE and valid_sha(p['target_runtime_module_sha256'])
      and p['target_runtime_module_sha256'] not in (DATA_MODULE,r.PRIOR_MODULE) and positive(p['target_runtime_module_bytes'])
      and p['base_code_commit']==prior['code_commit'] and p['prior_builder_sha']==prior['authorization_sha'] and p['target_builder_sha']==source_sha
      and p['git_prior_blob']==GIT_PRIOR_BLOB and p['git_prior_sha256']==GIT_PRIOR_SHA and p['git_target_blob']==GIT_TARGET_BLOB and p['git_target_sha256']==GIT_TARGET_SHA
      and p['editorial_overlay_sha256']==sha(seal(p['editorial_overlay']))
      and p['records']==169 and p['retained_records']==30 and p['relations']==58 and p['godot_annotations']==36 and p['purpose_records']==123
      and p['purpose_components']==174 and p['document_count']==498 and p['worker_first_required'] is True
      and all(p[k]==0 for k in ('pdf_writes','r2_writes','d1_writes','worker_writes')),'combined protected proof exact scope')
    return seal({'schema_version':1,'scope':'r498_p1_worker_first_v1','source_sha':source_sha,'documents':[],
       'combined_proof_sha256':authenticated_proof_sha,'combined_proof_artifact_id':artifact_id,'combined_proof_zip_sha256':artifact_zip_sha,
       'combined_proof_run_id':run_id,'combined_proof_run_attempt':run_attempt,
       'metadata_delta':p})
def verify_authorization(capsule_raw,authorization_raw,expected_capsule):
    req(capsule_raw==expected_capsule,'exact R498 reviewed capsule required')
    c=r.load(capsule_raw);a=r.load(authorization_raw)
    req(a=={'schema_version':1,'authorization_scope':'publish-cannainsider-capsule','authorized':True,'authorized_target_sha':c['source_sha'],'capsule_sha256':sha(capsule_raw)}
      and a['authorized'] is True,'separate exact owner authorization required')
    return c
def pointers(authorization,revision):
    req(valid_commit(authorization) and valid_commit(revision) and revision!=r.PRIOR_REV,'exact distinct target Git identities required')
    return ({'revision':r.PRIOR_REV,'authorization_sha':r.D1_AUTH,'manifest_sha256':r.D1_MANIFEST,'snapshot_sha256':r.PRIOR_SNAPSHOT,'document_count':498},
            {'revision':revision,'authorization_sha':authorization,'manifest_sha256':TARGET_MANIFEST,'snapshot_sha256':TARGET_SNAPSHOT,'document_count':498})
def readback(*,public,version,revision,snapshot,canonical_sha):
    req(isinstance(version,str) and UUID.fullmatch(version),'exact runtime version')
    req(set(public)==set(r.HOSTS) and public[r.HOSTS[0]]==public[r.HOSTS[1]],'bilateral readback drift')
    actual=public[r.HOSTS[0]]
    req(set(actual)==set(r.PUBLIC_HASHES),'exact public readback paths')
    for k in set(actual)-{'release','canonical'}:req(sha(actual[k])==r.PUBLIC_HASHES[k],'unrelated public projection drift: '+k)
    req(sha(actual['canonical'])==canonical_sha,'canonical readback differs')
    release=r.load(actual['release'])
    req(release['version']==version and release['runtime_revision']==revision and release['runtime_snapshot_sha256']==snapshot and release['scope']=='d1-authoritative','public release identity differs')
    req(set(release)=={'version','runtime_revision','runtime_snapshot_sha256','scope'},'public release contract differs')
    return True

def prepared_state(*,capsule_raw,authorization_raw,expected_capsule,version,authorization,revision,run_id,run_attempt,configuration_sha256):
    cap=verify_authorization(capsule_raw,authorization_raw,expected_capsule)
    req(isinstance(version,str) and UUID.fullmatch(version) and version!=r.PRIOR_WORKER and positive(run_id) and positive(run_attempt)
        and valid_sha(configuration_sha256),'exact prepared identities')
    prior,target=pointers(authorization,revision)
    return seal({'schema':'r498_p1_inactive_prepared_v1','run_id':run_id,'run_attempt':run_attempt,
        'capsule_sha256':sha(capsule_raw),'owner_authorization_sha256':sha(authorization_raw),'proof_sha256':cap['combined_proof_sha256'],
        'prior':prior,'target':target,'target_worker_version':version,'target_runtime_module_sha256':cap['metadata_delta']['target_runtime_module_sha256'],
        'editorial_overlay_sha256':cap['metadata_delta']['editorial_overlay_sha256'],'configuration_sha256':configuration_sha256})
def stage_sql(*,d1,capsule_raw,authorization_raw,expected_capsule,canonical,slalom,manifest,
              authorization,revision,guard,active_pointer):
    verify_authorization(capsule_raw,authorization_raw,expected_capsule)
    prior,target=pointers(authorization,revision)
    req(sha(canonical)==TARGET_CANONICAL and sha(canonical+b'\0'+slalom)==TARGET_SNAPSHOT and sha(manifest)==TARGET_MANIFEST,'exact target stage bytes')
    guard();req(active_pointer()==prior,'exact predecessor stage pointer')
    sql,snapshot=d1.recipient_stage_sql({'canonical':canonical,'slalom':slalom},revision,authorization,TARGET_MANIFEST,
        r.PRIOR_REV,r.PRIOR_SNAPSHOT,498)
    req(snapshot==TARGET_SNAPSHOT,'stage generated different digest')
    return sql
def commit_prepared(*,activation,capsule_raw,authorization_raw,expected_capsule,state_raw,authenticated_state_raw,
       canonical,slalom,manifest,prior_canonical,prior_slalom,authorization,revision,version,run_id,run_attempt,
       configuration_sha256,prior_row,target_row,provider_verify,active,latest,pointer,query,deploy,guard,public_read,editorial_verify):
    # Existing protected job must authenticate durable proof from *same run/attempt*
    # before passing exact bytes. Never invoke this seam for arbitrary dispatch.
    req(state_raw==authenticated_state_raw==prepared_state(capsule_raw=capsule_raw,authorization_raw=authorization_raw,
        expected_capsule=expected_capsule,version=version,authorization=authorization,revision=revision,
        run_id=run_id,run_attempt=run_attempt,configuration_sha256=configuration_sha256),'same-run durable inactive state differs')
    cap=r.load(capsule_raw);scope=cap['metadata_delta']
    req(sha(canonical)==TARGET_CANONICAL and sha(canonical+b'\0'+slalom)==TARGET_SNAPSHOT and sha(manifest)==TARGET_MANIFEST
        and sha(prior_canonical)==r.PUBLIC_HASHES['canonical'] and sha(prior_canonical+b'\0'+prior_slalom)==r.PRIOR_SNAPSHOT
        and prior_slalom==slalom,'commit exact prior and staged bytes differ')
    prior,target=pointers(authorization,revision)
    activation.recipient_verified_pointer(prior_row,prior,prior_canonical.decode(),prior_slalom.decode())
    activation.recipient_verified_pointer(target_row,target,canonical.decode(),slalom.decode())
    guard()
    req(provider_verify(version,scope['target_runtime_module_sha256'],configuration_sha256) is True
      and provider_verify(r.PRIOR_WORKER,r.PRIOR_MODULE,configuration_sha256) is True,'provider module/configuration proof differs')
    def phase(v,ptr,ch,overlay):
        return readback(public=public_read(v),version=v,revision=ptr['revision'],snapshot=ptr['snapshot_sha256'],canonical_sha=ch) is True and editorial_verify(v,overlay) is True
    # The protected coordinator owns retry/propagation classification; require
    # positive bilateral old-data proof before any exact guarded pointer CAS.
    return activation.recipient_worker_first_switch(prior_worker=r.PRIOR_WORKER,target_worker=version,prior=prior,target=target,
        active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,
        worker_first_readback=lambda:phase(version,prior,r.PUBLIC_HASHES['canonical'],scope['editorial_overlay_sha256']),
        readback=lambda:phase(version,target,TARGET_CANONICAL,scope['editorial_overlay_sha256']),
        rollback_readback=lambda:phase(r.PRIOR_WORKER,prior,r.PUBLIC_HASHES['canonical'],None))
