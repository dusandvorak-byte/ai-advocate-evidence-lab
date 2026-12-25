"""Exact P2 documentary-data/UI review and future typed Worker-first apply seam.
No new publisher. No authority until protected proof and separate exact owner.
"""
import copy,json,re
import publisher_r498_review as r
import publisher_r498_apply as p1
import publisher_r498_citations_review as p
MODE='r498_p2_citations_worker_first_v1'
# Explicit owner withdrawal applies even to cryptographically valid old PASS.
REVOKED_PROOF_RUN=51796498910
REVOKED_PROOF_SHA='dd9be223bd9f5e816ae61d5ee99c5218b507b6677937f08b025107fd98344ea8'
REVOKED_CAPSULE_SHA='a20861c54d07056c6e13601b9ad84d797cd6a550ba78b535c1db0e8e2d55fcf6'

def require_semantic_proof(q,proof_sha,run):
    req(run!=REVOKED_PROOF_RUN and proof_sha!=REVOKED_PROOF_SHA and
        q.get('citation_ledger_sha256')!=r.REVOKED_CITATION_SHA,
        'P2 owner-revoked protected review; new semantic review required')
    req(q.get('semantic_identity_schema')==r.P2_SEMANTIC_IDENTITY_SCHEMA,
        'P2 protected semantic identity witness review required')

PRIOR_BUILDER_SHA='ce488f5ffdc177327808f8847d992333e54a3a43'
BASE_CODE='0cc6a6b56df70d70a0f21c39a02911bedf6917fd'
PUBLIC_TRANSPORT={'run_id':51784614436,'run_attempt':1,'source_sha':'b589458096a91194bbe9cae665cdd96e404750cf',
 'artifact_id':17846929814,'artifact_zip_sha256':'9803df32f1bd4588f66b4c79683ea51a90097d224f58e42e92e782b0b9523329',
 'proof_sha256':'a3ce52c9337220ca747311c40b2e1fe6a6e60b08d906a96d1eb155de7ac95315'}
STALE_ID='doc-cz-batch-2026-11-24-29-ks-brno-doplneni-zasahove-zaloby'
STALE_PATH='/documents/2026-11-19/29-ks-brno-doplneni-zasahove-zaloby-verejna-kopie.pdf'
OLD_PDF='cbf2694d0b2647c5685f48664286f18e6179198212ebbe69d8ed9012efa5af98'
NEW_PDF='6a3ed6b1fd3ce14dc5ddfb76cd969f2e04a5c332825e4419c28cafdd2a18e83c'
RESTORE_RUN=51205955635
RESTORE_RECEIPT_SHA='b755d44bcb027ca1b7f6ea6c52f4690d9705c89db07b9c72428d4d809b361128'
RESTORE_ARTIFACT=17610113585
RESTORE_ZIP_SHA='a79659466092ca76b7a0e676d1b19558b1e7b664b4825b641d45f83c4fb94cb2'
RESTORE_SOURCE='69a15a580ad403ad425ac23cf13986e3224a87b5'
RESTORE_AUTH='561339f9284a94d5abf4d93b305eeba60b394765'
RESTORE_BLOB='f9b5fbb25a8c6d6cfd6dc800323cb0bdcf4cb0b5'
RESTORE_SIZE=1423438
GIT_PRIOR_BLOB=p1.GIT_TARGET_BLOB
GIT_PRIOR_SHA=p1.GIT_TARGET_SHA
GIT_TARGET_BLOB='3a23864e1f43a19a4d113d58c08498b19f881e11'
GIT_TARGET_SHA='d7c389b0fb09dacd96a9ece16b98cacf38ac4ef44fb263ac99c554d4cf0c7734'
GIT_PATHS=p1.GIT_PATHS
FIELDS=('relations','document_relation_evidence_v1')
STALE_FIELDS={'sha256','verification_status','public_copy_note'}
ASSET_PINS={
'index.html':('7c405ca33ad74d67e6aa634de1dcf3b91dc44d607d3cdd8a5abb1d250c9c6d44',752817,'efe5668ce12a67645d851fc272c5328519da0245'),
'en.html':('a693c91aac5dc15599e2a96bc627dd4d4ee8b6a31ad756617d3a9636d4cdf3b2',839768,'a4e61e0dd622895d15d9b111b06ee20c2088c29e'),
'explorer/index.html':('1cebb5e83733703e444a82e740c17af1b2f65b48b69f5aac889a57c3bc293543',22494,'1b57d59b05090848a147e422165adf6ade460a84'),
'explorer/app.mjs':('ac09e1f29b453d4da38bb08175561dde176b68f8db25f4596fd3c1f662cb70a2',68295,'cd9ea559b3186be8f82847681b01283f5ad6a142'),
'explorer/registry.mjs':('97e413a65bbc35f9c3e3b2d184c89c371fc5c3583551160036918c631bcac299',23092,'fcafeb559fa0f1ab89e13dd97d12d2cc8365d952'),
'explorer/document-evidence.mjs':('add87a014bb68d51593310cb405b2dd2ed1fb16e9ba71dae805328a75a3ebc0b',9615,'490078f719c0d46b0a2242a99de77490a8b3380f'),
}
req,sha,seal,git_blob=p1.req,p1.sha,p1.seal,p1.git_blob

def restore_evidence(receipt_raw,public_pdfs):
    req(sha(receipt_raw)==RESTORE_RECEIPT_SHA,'exact authenticated historical restoration receipt')
    receipt=r.load(receipt_raw)
    expected={'id':STALE_ID,'path':STALE_PATH,'sha256':NEW_PDF,'size':RESTORE_SIZE,'git_blob':RESTORE_BLOB}
    arc=receipt['archive_restoration_v1']
    req(receipt['status']=='live_readback_verified' and receipt['authorization_sha']==RESTORE_AUTH
      and arc['source_commit']==RESTORE_SOURCE and [x for x in arc['rows'] if x['id']==STALE_ID]==[expected],'exact approved historical restoration identity')
    req(set(public_pdfs)==set(r.HOSTS),'both actual public PDF reads required')
    for host,b in public_pdfs.items():
        req(sha(b)==NEW_PDF and len(b)==RESTORE_SIZE and git_blob(b)==RESTORE_BLOB,'exact live restored PDF hash/size: '+host)
        req({'host':host,'path':STALE_PATH,'sha256':NEW_PDF,'size':RESTORE_SIZE} in receipt['restoration_verified'],'historical restoration readback missing')
    return {'id':STALE_ID,'path':STALE_PATH,'old_sha256':OLD_PDF,'new_sha256':NEW_PDF,'historical_source_commit':RESTORE_SOURCE,
       'historical_git_blob':RESTORE_BLOB,'historical_receipt_run':RESTORE_RUN,'historical_receipt_sha256':RESTORE_RECEIPT_SHA,
       'historical_receipt_artifact_id':RESTORE_ARTIFACT,'historical_receipt_zip_sha256':RESTORE_ZIP_SHA,
       'size':RESTORE_SIZE,'fields':sorted(STALE_FIELDS),'git_aliases':list(GIT_PATHS),'d1_changes':0,'pdf_writes':0}

def git_projection(git_raw,prior_canonical,target_canonical,restore_receipt_raw,public_pdfs):
    evidence=restore_evidence(restore_receipt_raw,public_pdfs)
    req(sha(git_raw)==GIT_PRIOR_SHA and git_blob(git_raw)==GIT_PRIOR_BLOB and sha(prior_canonical)==p.PUBLIC_HASHES['canonical']
       and sha(target_canonical)==p.TARGET_CANONICAL,'exact P2 public Git prior and target pins')
    g=r.load(git_raw);old=r.index(r.load(prior_canonical));new=r.index(r.load(target_canonical));rows=r.index(g);before=copy.deepcopy(g)
    changed={k for k in old if old[k]!=new[k]};req(len(changed)==154 and set(rows)==set(old)==set(new) and STALE_ID in changed,'P2 exact Git changed records')
    for k in changed:
        d=rows[k];o=old[k];n=new[k]
        req(d['public']['pdf']==o['public']['pdf'],'P2 exact Git PDF path')
        if k==STALE_ID:
            x,y=d['public'],o['public'];diff={f for f in set(x)|set(y) if x.get(f)!=y.get(f) or (f in x)!=(f in y)}
            req(diff==STALE_FIELDS and '/'+x['pdf']==STALE_PATH and x['sha256']==OLD_PDF and y['sha256']==NEW_PDF,'only exact approved stale Git row')
            for field in sorted(STALE_FIELDS):x[field]=copy.deepcopy(y[field])
        else:req(d['public']['sha256']==o['public']['sha256'],'P2 unrelated Git public SHA differs')
        for field in FIELDS:
            if o.get(field)!=n.get(field) or (field in o)!=(field in n):
                req((field in d)==(field in o) and d.get(field)==o.get(field) and field in n,'P2 exact Git prior field')
                d[field]=copy.deepcopy(n[field])
    # Permit the public object only on the exactly identified restoration row,
    # after checking its three exact differences and historical receipt above.
    r.require_delta(before,g,changed,set(FIELDS)|{'public'})
    oldrows=r.index(before)
    req({k for k in oldrows if oldrows[k]['public']!=rows[k]['public']}=={STALE_ID},'P2 Git-only restored metadata single row scope')
    raw=(json.dumps(g,ensure_ascii=False,indent=2)+'\n').encode()
    req(sha(raw)==GIT_TARGET_SHA and git_blob(raw)==GIT_TARGET_BLOB and len(raw)==1507971,'P2 exact reconciled target Git aliases')
    return raw,evidence

def git_plan(sync,prior_canonical,target_canonical,restore_receipt_raw,public_pdfs):
    tree=sync.release_tree(p.PRIOR_REV)
    req(all(tree.get(path,{}).get('mode')=='100644' and tree[path].get('type')=='blob' for path in GIT_PATHS),'P2 exact prior Git alias inventory')
    raw=sync.git_blob(GIT_PATHS[0],tree)
    req(raw==sync.git_blob(GIT_PATHS[1],tree),'P2 Git aliases differ')
    new,evidence=git_projection(raw,prior_canonical,target_canonical,restore_receipt_raw,public_pdfs)
    return tree,dict.fromkeys(GIT_PATHS,GIT_TARGET_BLOB),{GIT_TARGET_BLOB:new},evidence

def rederive(receipt_raw,public,manifest_raw,ledger_raw,prior_row):
    p.receipt_check(receipt_raw)
    canonical=p.public_check(public)
    prior={'revision':p.PRIOR_REV,'authorization_sha':p.PRIOR_AUTH,'manifest_sha256':p.PRIOR_MANIFEST,'snapshot_sha256':p.PRIOR_SNAPSHOT,'document_count':498}
    req(set(prior_row)==set(prior)|{'canonical_json','slalom_json'} and all(prior_row[k]==v for k,v in prior.items()),'exact #553 authenticated D1 pointer')
    c=prior_row['canonical_json'].encode();s=prior_row['slalom_json'].encode()
    req(c==canonical and sha(c+b'\0'+s)==p.PRIOR_SNAPSHOT,'actual raw D1 prior hash differs')
    target,manifest=p.project(c,manifest_raw,ledger_raw)
    return target,s,manifest,sha(target+b'\0'+s)

def validate_overlay(receipt_raw,descriptor,files):
    old=p.receipt_check(receipt_raw)['editorial_overlay']
    req(set(descriptor)==set(old) and p1.valid_commit(descriptor['design_source_sha']) and descriptor['design_source_sha']==descriptor['payload_source_sha']!=old['payload_source_sha']
        and p1.positive(descriptor['audit_run']) and descriptor['audit_run']!=old['audit_run'] and p1.valid_sha(descriptor['artifact_sha256']),'exact protected P2 UI source')
    fields=descriptor['files'];before=old['files']
    req(set(fields)==set(before)==set(files) and len(fields)==20,'P2 exact retained inventory')
    req({k for k in fields if fields[k]!=before[k]}==set(ASSET_PINS),'P2 exact six-file UI delta')
    for path,b in files.items():
        actual={'sha256':sha(b),'size':len(b),'git_blob':git_blob(b)}
        req(fields[path]==actual,'P2 protected actual UI bytes differ')
        if path in ASSET_PINS:req((actual['sha256'],actual['size'],actual['git_blob'])==ASSET_PINS[path],'P2 exact changed UI pin')
    req(sum(len(b) for k,b in files.items() if not k.endswith('.webp') and k!='data/institutions.json')==2095031<=2097152,'P2 text capacity differs')
    return descriptor

def verify_public_review(sync,transport,expected,*,source=None):
    """Authenticate actual successful public-only P2 review; no arbitrary proof."""
    req(transport==PUBLIC_TRANSPORT,'exact authenticated #556 public proof transport')
    req(set(transport)=={'run_id','run_attempt','source_sha','artifact_id','artifact_zip_sha256','proof_sha256'}
      and all(p1.positive(transport[k]) for k in ('run_id','run_attempt','artifact_id')) and p1.valid_commit(transport['source_sha'])
      and all(p1.valid_sha(transport[k]) for k in ('artifact_zip_sha256','proof_sha256')),'exact P2 public review transport')
    run,attempt=transport['run_id'],transport['run_attempt'];head=transport['source_sha']
    actual=sync.run_checked(run,sync.DIRECT_PUBLISH)
    req(actual.get('head_sha')==head and actual.get('event')=='workflow_dispatch' and actual.get('run_attempt')==attempt,'P2 public review producer identity')
    if source: req(sync.api('compare/'+head+'...'+source).get('status') in ('identical','ahead'),'P2 public proof not ancestor of combined source')
    jobs=sync.api(f'actions/runs/{run}/attempts/{attempt}/jobs?per_page=100')
    req(jobs['total_count']==len(jobs['jobs'])<=100 and all(j['conclusion'] in ('success','skipped') for j in jobs['jobs']),'P2 public review job inventory')
    selected=[j for j in jobs['jobs'] if j['name']=='relation-review' and j['conclusion']=='success']
    required={'Verify exact P2 public documentary citations (no provider credentials)','Retain sealed P2 public documentary review (no raw D1 snapshot)'}
    req(len(selected)==1 and required<={s['name'] for s in selected[0]['steps'] if s['conclusion']=='success'}
       and any(s['name']=='Capture authoritative D1 relation proof (GET and fixed SELECT only)' and s['conclusion']=='skipped' for s in selected[0]['steps']),
       'P2 public review was not credential-free exact route')
    req(all(j['conclusion']=='skipped' for j in jobs['jobs'] if j['name'] in ('verify-release','create-public-revision','production','a11-protected-apply','final-readback','recover-production')),'P2 public review reached mutation phase')
    result=sync.api(f'actions/runs/{run}/artifacts?per_page=100');name=f'cannainsider-r498-citation-readonly-{run}-{attempt}'
    items=[x for x in result['artifacts'] if x['name']==name and x.get('expired') is False]
    req(result['total_count']==len(result['artifacts'])==1 and len(items)==1 and items[0]['id']==transport['artifact_id']
      and items[0]['digest']=='sha256:'+transport['artifact_zip_sha256'],'P2 protected public artifact identity')
    raw=sync.trusted_artifact(run,name,'r498-citation-readonly-proof.json')
    req(sha(raw)==transport['proof_sha256'] and r.load(raw)=={**expected,'source_sha':head,'run_id':run,'run_attempt':attempt},'exact P2 public proof payload')
    return raw

def combined_review(*,receipt_raw,public,manifest_raw,ledger_raw,prior_row,public_transport,public_proof_raw,
    restore_receipt_raw,public_pdfs,git_raw,descriptor,files,old_bundle,target_bundle,config_sha,source_sha,run_id,run_attempt):
    expected=p.review(receipt_raw,public,manifest_raw,ledger_raw)
    req(public_transport==PUBLIC_TRANSPORT and sha(public_proof_raw)==public_transport['proof_sha256'] and r.load(public_proof_raw)=={**expected,
        'source_sha':public_transport['source_sha'],'run_id':public_transport['run_id'],'run_attempt':public_transport['run_attempt']},
        'P2 exact authenticated public proof content')
    target,slalom,manifest,snapshot=rederive(receipt_raw,public,manifest_raw,ledger_raw,prior_row)
    _,restoration=git_projection(git_raw,prior_row['canonical_json'].encode(),target,restore_receipt_raw,public_pdfs)
    validate_overlay(receipt_raw,descriptor,files)
    req(p1.valid_commit(source_sha) and descriptor['payload_source_sha']==source_sha and p1.positive(run_id) and p1.positive(run_attempt)
        and source_sha!=public_transport['source_sha'] and p1.valid_sha(config_sha),'P2 exact distinct protected combined producer')
    prior=p.receipt_check(receipt_raw)
    req(prior['source_sha']==PRIOR_BUILDER_SHA and prior['code_commit']==BASE_CODE,'exact prior P1 combined builder source')
    req(sha(old_bundle)==p.PRIOR_MODULE and target_bundle!=old_bundle and 0<len(target_bundle)<=10*1024*1024,'P2 exact previous and distinct target Worker')
    return {'schema':'r498_p2_combined_protected_review_v1','production_authority':False,'publication_capsule_issued':False,
        'source_sha':source_sha,'run_id':run_id,'run_attempt':run_attempt,'public_review':public_transport,'prior_receipt_run':p.PRIOR_RUN,
        'prior_receipt_sha256':p.PRIOR_RECEIPT_SHA,'prior_authorization_sha':p.PRIOR_AUTH,'prior_revision':p.PRIOR_REV,
        'prior_worker_version':p.PRIOR_VERSION,'prior_snapshot_sha256':p.PRIOR_SNAPSHOT,'prior_manifest_sha256':p.PRIOR_MANIFEST,
        'prior_module_sha256':p.PRIOR_MODULE,'base_code_commit':prior['code_commit'],'prior_builder_sha':prior['source_sha'],
        'target_builder_sha':source_sha,'target_snapshot_sha256':snapshot,'target_canonical_sha256':p.TARGET_CANONICAL,
        'target_manifest_sha256':p.TARGET_MANIFEST,'target_module_sha256':sha(target_bundle),'target_module_bytes':len(target_bundle),
        'configuration_sha256':config_sha,'editorial_overlay':descriptor,'editorial_overlay_sha256':sha(seal(descriptor)),
        'git_prior_blob':GIT_PRIOR_BLOB,'git_prior_sha256':GIT_PRIOR_SHA,'git_target_blob':GIT_TARGET_BLOB,'git_target_sha256':GIT_TARGET_SHA,
        'git_only_restoration_reconciliation':restoration,'semantic_identity_schema':r.P2_SEMANTIC_IDENTITY_SCHEMA,'citation_ledger_sha256':p.LEDGER_SHA,'document_count':498,'documentary_citations':438,
        'changed_records':154,'retained_changed_records':44,'new_process_edges':0,'new_godot_annotations':0,'purpose_records_preserved':123,
        'purpose_components_preserved':174,'worker_first_required':True,'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0}

def pointer_proof(authorization,revision,target_snapshot):
    req(p1.valid_commit(authorization) and p1.valid_commit(revision) and revision!=p.PRIOR_REV and p1.valid_sha(target_snapshot)
        and target_snapshot!=p.PRIOR_SNAPSHOT,'P2 distinct authenticated target pointer')
    return ({'revision':p.PRIOR_REV,'authorization_sha':p.PRIOR_AUTH,'manifest_sha256':p.PRIOR_MANIFEST,'snapshot_sha256':p.PRIOR_SNAPSHOT,'document_count':498},
            {'revision':revision,'authorization_sha':authorization,'manifest_sha256':p.TARGET_MANIFEST,'snapshot_sha256':target_snapshot,'document_count':498})

def readback(public,version,revision,snapshot,canonical_sha):
    req(set(public)==set(r.HOSTS) and public[r.HOSTS[0]]==public[r.HOSTS[1]],'P2 bilateral versioned readback differs')
    values=public[r.HOSTS[0]]
    req(set(values)==set(p.PUBLIC_HASHES) and sha(values['canonical'])==canonical_sha,'P2 canonical/public path readback')
    req(all(sha(values[k])==p.PUBLIC_HASHES[k] for k in set(values)-{'release','canonical'}),'P2 unrelated registry/Slalom/catalog differs')
    req(r.load(values['release'])=={'version':version,'runtime_revision':revision,'runtime_snapshot_sha256':snapshot,'scope':'d1-authoritative'},
      'P2 exact release pointer mismatch')
    return True

def capsule_candidate(proof_raw, *, authenticated_proof_sha, artifact_id, artifact_zip_sha, source, run_id, run_attempt):
    """Protected producer authentication happens outside this pure constructor."""
    req(sha(proof_raw)==authenticated_proof_sha and p1.positive(artifact_id) and p1.valid_sha(artifact_zip_sha),'P2 exact reviewed artifact')
    q=r.load(proof_raw)
    require_semantic_proof(q,authenticated_proof_sha,run_id)
    req(q['schema']=='r498_p2_combined_protected_review_v1' and q['production_authority'] is False and q['publication_capsule_issued'] is False
        and (q['source_sha'],q['run_id'],q['run_attempt'])==(source,run_id,run_attempt) and p1.valid_commit(source)
        and p1.positive(run_id) and p1.positive(run_attempt),'P2 exact combined producer')
    expected={'prior_receipt_run':p.PRIOR_RUN,'prior_receipt_sha256':p.PRIOR_RECEIPT_SHA,'prior_authorization_sha':p.PRIOR_AUTH,
        'prior_revision':p.PRIOR_REV,'prior_worker_version':p.PRIOR_VERSION,'prior_snapshot_sha256':p.PRIOR_SNAPSHOT,
        'prior_manifest_sha256':p.PRIOR_MANIFEST,'prior_module_sha256':p.PRIOR_MODULE,'base_code_commit':BASE_CODE,'prior_builder_sha':PRIOR_BUILDER_SHA,'target_builder_sha':source,
        'target_canonical_sha256':p.TARGET_CANONICAL,'target_manifest_sha256':p.TARGET_MANIFEST,'git_prior_blob':GIT_PRIOR_BLOB,
        'git_prior_sha256':GIT_PRIOR_SHA,'git_target_blob':GIT_TARGET_BLOB,'git_target_sha256':GIT_TARGET_SHA,'citation_ledger_sha256':p.LEDGER_SHA,
        'semantic_identity_schema':r.P2_SEMANTIC_IDENTITY_SCHEMA,'document_count':498,'documentary_citations':438,'changed_records':154,'retained_changed_records':44,'new_process_edges':0,
        'new_godot_annotations':0,'purpose_records_preserved':123,'purpose_components_preserved':174,'worker_first_required':True,
        'pdf_writes':0,'r2_writes':0,'d1_writes':0,'worker_writes':0}
    req(q['public_review']==PUBLIC_TRANSPORT and all(q.get(k)==v for k,v in expected.items()) and q['worker_first_required'] is True and p1.valid_sha(q['target_snapshot_sha256'])
       and q['target_snapshot_sha256']!=p.PRIOR_SNAPSHOT and p1.valid_sha(q['target_module_sha256']) and q['target_module_sha256']!=p.PRIOR_MODULE
       and p1.valid_sha(q['configuration_sha256']) and q['editorial_overlay_sha256']==sha(seal(q['editorial_overlay'])),'P2 exact combined scope differs')
    req(set(q)==set(expected)|{'schema','production_authority','publication_capsule_issued','source_sha','run_id','run_attempt','public_review',
        'target_snapshot_sha256','target_module_sha256','target_module_bytes','configuration_sha256','editorial_overlay','editorial_overlay_sha256',
        'git_only_restoration_reconciliation'},'P2 combined proof unexpected fields')
    req(type(q['target_module_bytes']) is int and 0<q['target_module_bytes']<=10*1024*1024,'P2 approved target Worker capacity')
    correction=q['git_only_restoration_reconciliation']
    req(correction['id']==STALE_ID and correction['path']==STALE_PATH and correction['old_sha256']==OLD_PDF and correction['new_sha256']==NEW_PDF
       and correction['historical_receipt_run']==RESTORE_RUN and correction['historical_receipt_sha256']==RESTORE_RECEIPT_SHA
       and correction['historical_source_commit']==RESTORE_SOURCE and correction['historical_git_blob']==RESTORE_BLOB
       and correction['historical_receipt_artifact_id']==RESTORE_ARTIFACT and correction['historical_receipt_zip_sha256']==RESTORE_ZIP_SHA and correction['size']==RESTORE_SIZE
       and correction['fields']==sorted(STALE_FIELDS) and correction['git_aliases']==list(GIT_PATHS)
       and correction['d1_changes']==0 and correction['pdf_writes']==0,'P2 exact Git-only restored metadata scope')
    return seal({'schema_version':1,'scope':MODE,'source_sha':source,'documents':[],'combined_proof_sha256':authenticated_proof_sha,
      'combined_proof_artifact_id':artifact_id,'combined_proof_zip_sha256':artifact_zip_sha,'combined_proof_run_id':run_id,
      'combined_proof_run_attempt':run_attempt,'metadata_delta':q})

def verify_authorization(capsule,authorization,expected):
    req(sha(capsule)!=REVOKED_CAPSULE_SHA,'P2 owner-revoked publication capsule; new exact authorization required')
    req(capsule==expected,'P2 exact protected combined review capsule')
    q=r.load(capsule);a=r.load(authorization)
    req(q.get('scope')==MODE and q.get('documents')==[] and a=={'schema_version':1,'authorization_scope':'publish-cannainsider-capsule',
       'authorized':True,'authorized_target_sha':q['source_sha'],'capsule_sha256':sha(capsule)} and a['authorized'] is True,
       'P2 separate exact owner authorization required')
    require_semantic_proof(q.get('metadata_delta') or {},q.get('combined_proof_sha256'),q.get('combined_proof_run_id'))
    return q

def stage_sql(d1,capsule,authorization,expected,canonical,slalom,manifest,auth_commit,revision,guard,active_pointer):
    q=verify_authorization(capsule,authorization,expected)['metadata_delta'];snapshot=q['target_snapshot_sha256']
    prior,target=pointer_proof(auth_commit,revision,snapshot)
    req(sha(canonical)==p.TARGET_CANONICAL and sha(canonical+b'\0'+slalom)==snapshot and sha(manifest)==p.TARGET_MANIFEST,'P2 exact private stage bytes')
    guard();req(active_pointer()==prior,'P2 exact active prior pointer')
    sql,actual=d1.recipient_stage_sql({'canonical':canonical,'slalom':slalom},revision,auth_commit,p.TARGET_MANIFEST,p.PRIOR_REV,p.PRIOR_SNAPSHOT,498)
    req(actual==snapshot,'P2 stage digest differs')
    return sql

def prepared_state(*,capsule,authorization,expected,auth_commit,revision,version,run_id,attempt,config_sha):
    cap=verify_authorization(capsule,authorization,expected);q=cap['metadata_delta']
    req(config_sha==q['configuration_sha256'] and p1.positive(run_id) and p1.positive(attempt) and p1.UUID.fullmatch(version) and version!=p.PRIOR_VERSION,
        'P2 exact inactive prepared identity')
    prior,target=pointer_proof(auth_commit,revision,q['target_snapshot_sha256'])
    return seal({'schema':'r498_p2_inactive_prepared_v1','run_id':run_id,'run_attempt':attempt,'capsule_sha256':sha(capsule),
        'owner_authorization_sha256':sha(authorization),'proof_sha256':cap['combined_proof_sha256'],'configuration_sha256':config_sha,
        'prior':prior,'target':target,'target_worker_version':version,'target_runtime_module_sha256':q['target_module_sha256'],
        'editorial_overlay_sha256':q['editorial_overlay_sha256']})

def commit_prepared(*,activation,capsule,authorization,expected,state,authenticated_state,canonical,slalom,manifest,prior_canonical,
    prior_slalom,auth_commit,revision,version,run_id,attempt,config_sha,prior_row,target_row,provider_verify,active,latest,pointer,
    query,deploy,guard,public_read,editorial_verify):
    req(state==authenticated_state==prepared_state(capsule=capsule,authorization=authorization,expected=expected,auth_commit=auth_commit,
        revision=revision,version=version,run_id=run_id,attempt=attempt,config_sha=config_sha),'P2 exact durable inactive state')
    q=r.load(capsule)['metadata_delta'];target_snapshot=q['target_snapshot_sha256']
    req(sha(canonical)==p.TARGET_CANONICAL and sha(canonical+b'\0'+slalom)==target_snapshot and sha(manifest)==p.TARGET_MANIFEST
       and sha(prior_canonical)==p.PUBLIC_HASHES['canonical'] and sha(prior_canonical+b'\0'+prior_slalom)==p.PRIOR_SNAPSHOT
       and prior_slalom==slalom,'P2 exact staged raw D1 rows')
    prior,target=pointer_proof(auth_commit,revision,target_snapshot)
    activation.recipient_verified_pointer(prior_row,prior,prior_canonical.decode(),prior_slalom.decode())
    activation.recipient_verified_pointer(target_row,target,canonical.decode(),slalom.decode())
    guard();req(provider_verify(version,q['target_module_sha256'],config_sha) is True
       and provider_verify(p.PRIOR_VERSION,p.PRIOR_MODULE,config_sha) is True,'P2 exact provider ownership')
    def phase(v,ptr,digest,overlay):
        return readback(public_read(v),v,ptr['revision'],ptr['snapshot_sha256'],digest) is True and editorial_verify(v,overlay) is True
    # Exactly the existing P1 Worker-first transaction, including pointer-first rollback.
    return activation.recipient_worker_first_switch(prior_worker=p.PRIOR_VERSION,target_worker=version,prior=prior,target=target,
        active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,
        worker_first_readback=lambda:phase(version,prior,p.PUBLIC_HASHES['canonical'],q['editorial_overlay_sha256']),
        readback=lambda:phase(version,target,p.TARGET_CANONICAL,q['editorial_overlay_sha256']),
        rollback_readback=lambda:phase(p.PRIOR_VERSION,prior,p.PUBLIC_HASHES['canonical'],None))

def prepare_inactive(*,activation,capsule,authorization,expected,receipt_raw,prior_manifest,target_manifest,
    prior_overlay,target_overlay,descriptor,repo,wrangler,cfg,bindings,active,latest,details,metadata,configuration,upload,guard):
    """Reuse the existing strict inactive upload after exact fresh protected admission.
    Caller must independently authenticate same-run durable intent & Git revision.
    """
    cap=verify_authorization(capsule,authorization,expected);q=cap['metadata_delta'];prior=p.receipt_check(receipt_raw)
    req(descriptor==q['editorial_overlay'] and sha(seal(descriptor))==q['editorial_overlay_sha256']
        and sha(prior_manifest)==p.PRIOR_MANIFEST and sha(target_manifest)==p.TARGET_MANIFEST
        and sha(seal({'config':cfg,'bindings':bindings}))==q['configuration_sha256']
        and prior['code_commit']==q['base_code_commit'] and prior['source_sha']==q['prior_builder_sha']==PRIOR_BUILDER_SHA,
        'P2 exact protected artifact and build identities')
    guard()
    return activation.prepare_exact_reviewed_metadata_version(anchor=p.PRIOR_VERSION,base_code_commit=q['base_code_commit'],
        prior_builder_sha=q['prior_builder_sha'],target_builder_sha=q['target_builder_sha'],prior_manifest=prior_manifest,target_manifest=target_manifest,
        prior_manifest_sha256=p.PRIOR_MANIFEST,target_manifest_sha256=p.TARGET_MANIFEST,prior_module_sha256=p.PRIOR_MODULE,
        target_module_sha256=q['target_module_sha256'],prior_overlay=prior_overlay,target_overlay=target_overlay,repo=repo,wrangler=wrangler,
        cfg=cfg,bindings=bindings,active=active,latest=latest,details=details,metadata=metadata,configuration=configuration,upload=upload,guard=guard)
