"""Review-only adapter seam for the existing serialized Publisher.
NO standalone CLI, network, authorization issuance, permissions or dispatch.
The protected workflow must bind and authenticate its proof/capsule/intents first;
this module just checks the exact metadata and delegates to existing operations.
"""
from mv_metadata_delta import *
import re
PRIOR_PUBLIC={'canonical':CANONICAL_SHA,'api':'386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed','slalom':'20ef01d9e3a4065e4c1b9e39012b858952e713f4e98a6503a8d37c9dd451ce23'}
TARGET_PUBLIC={'canonical':'1a0f5eaf5a9ee7196e7f80d18f20a9d33e74aef3e71af06bfa9c56afaf490be1','api':'410f75403480fd8ef48f5d7f90368d4fe1632b886319ee20dfc7714940e4b5bc','slalom':'f3545dda8c07d6557dd9c5be02409390ebcd8aafcf6efa83b7a4e01d7bd1705e'}
GIT_TARGET_SHA='64d82f89462fdfd6c2efcccf3ee6393fb6002ef24adefec90cadd9d6e72edca1'
GIT_TARGET_BLOB='cf09f42707725e79b59260e71b1c95c70738935e'
HOSTS=('https://cannainsider.eu','https://www.cannainsider.eu')
def readback(observations,version,pointer,hashes):
    """Only sealed, authenticated, no-cache, bilateral protected observations."""
    require(set(observations)==set(HOSTS),'both public hosts required')
    expected_release={'version':version,'runtime_revision':pointer['revision'],'runtime_snapshot_sha256':pointer['snapshot_sha256'],'scope':'d1-authoritative'}
    for host,obs in observations.items():
        require(set(obs)=={'release','canonical','api','slalom'} and load(obs['release'])==expected_release,'runtime release readback mismatch')
        require({k:sha(obs[k]) for k in ('canonical','api','slalom')}==hashes,'public projection byte drift')
    return True
def derive_review(*,ledger,prior_row,receipt,manifest,aliases,observations):
    """No mutation; protected runner must supply authenticated raw D1 and source proof."""
    r=load(receipt);old={k:prior_row[k] for k in ('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')}
    parts,target_snapshot=derive_protected(ledger,prior_row,receipt,manifest)
    require(readback(observations,r['runtime_version'],old,PRIOR_PUBLIC),'exact public predecessor')
    target_git=git_project(ledger,prior_row['canonical_json'].encode(),receipt,aliases)
    require(sha(target_git)==GIT_TARGET_SHA and git_blob(target_git)==GIT_TARGET_BLOB and sha(parts['canonical'])==TARGET_PUBLIC['canonical'],'target projections differ')
    proof={'schema':'mv_exact_metadata_only_review_v1','authorization':False,'review_ledger_sha256':LEDGER_SHA,'prior_receipt_sha256':RECEIPT_SHA,'document_id':ID,
       'prior_pointer':old,'prior_worker_version':r['runtime_version'],'prior_runtime_module_sha256':r['runtime_module_sha256'],'target_snapshot_sha256':target_snapshot,
       'target_manifest_sha256':sha(manifest),'target_public_hashes':TARGET_PUBLIC,'target_git_blob':GIT_TARGET_BLOB,'target_git_sha256':GIT_TARGET_SHA,
       'changed_metadata_records':1,'unchanged_pdf_identities':498,'document_count':498,'pdf_writes':0,'r2_writes':0}
    return proof,parts,target_git
def stage_sql(d1,parts,target,old):
    """Protected capsule must have authorized exact target pointer before invocation."""
    require(sha(parts['canonical'])==TARGET_PUBLIC['canonical'] and sha(parts['manifest'])==target['manifest_sha256']==old['manifest_sha256']
            and sha(parts['canonical']+b'\0'+parts['slalom'])==target['snapshot_sha256'] and old['document_count']==target['document_count']==498,'exact metadata stage bytes')
    sql,snapshot=d1.recipient_stage_sql({'canonical':parts['canonical'],'slalom':parts['slalom']},target['revision'],target['authorization_sha'],target['manifest_sha256'],old['revision'],old['snapshot_sha256'],498)
    require(snapshot==target['snapshot_sha256'],'stage snapshot mismatch')
    return sql
def switch_existing(*,activation,prior_worker,target_worker,prior,target,active,latest,pointer,query,deploy,guard,public_read,html_verify,recovering=False):
    """Review-only seam: invoke after existing protected capsule/intent/staged-row checks.
    Uses existing reviewed Worker-first rollback; no separate deployment workflow.
    """
    def phase(version,ptr,expected,corrected):
        return readback(public_read(version),version,ptr,expected) and html_verify(version,corrected) is True
    return activation.recipient_worker_first_switch(prior_worker=prior_worker,target_worker=target_worker,prior=prior,target=target,
       active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,recovering=recovering,
       worker_first_readback=lambda:phase(target_worker,prior,PRIOR_PUBLIC,False),
       readback=lambda:phase(target_worker,target,TARGET_PUBLIC,True),
       rollback_readback=lambda:phase(prior_worker,prior,PRIOR_PUBLIC,False))

SCOPE='r498_mv_worker_first_v1'
MODE='r498_mv_metadata_apply'
REVIEW_MODE='r498_mv_metadata_review'
PROOF_SCHEMA='mv_exact_metadata_only_review_v1'
WORKFLOW='.github/workflows/cannainsider-publish.yml'
OLD_WORKER='df1651f6-b9fd-4a7a-8772-b9d3429b5158'
OLD_POINTER={'revision':'d06aca0062670c8fe593d0126a955d18dc5ab8ce','authorization_sha':'494178f3b75ab0a90c41cafe8bce877bd7ba1c20','manifest_sha256':'e97448173abfb3032120eebfadeb4f63918accf16f0ce43ed520f4570ae8a37e','snapshot_sha256':'b87bfeb90198c3fb29c817d1fb81a23dff1d085f671e2db6b208cc4e0a8f8089','document_count':498}
def seal(o):return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'
def valid(v,n):return isinstance(v,str) and re.fullmatch('[a-f0-9]{'+str(n)+'}',v) is not None
def pos(v):return type(v) is int and v>0
def capsule_candidate(proof_raw,*,source,run,attempt,artifact_id,artifact_zip_sha,authenticated_proof_sha):
    """Call only after authenticate_proof() proved the successful protected producer."""
    p=load(proof_raw)
    require(sha(proof_raw)==authenticated_proof_sha and valid(source,40) and valid(artifact_zip_sha,64) and pos(run) and attempt==1 and pos(artifact_id),'exact protected artifact identity')
    required={'schema','authorization','review_ledger_sha256','prior_receipt_sha256','document_id','prior_pointer','prior_worker_version','prior_runtime_module_sha256','target_snapshot_sha256','target_manifest_sha256','target_public_hashes','target_git_blob','target_git_sha256','changed_metadata_records','unchanged_pdf_identities','document_count','pdf_writes','r2_writes','status','source_sha','run_id','run_attempt','prior_builder_sha','target_builder_sha','target_runtime_module_sha256','target_runtime_module_bytes','configuration_sha256','retained_editorial_overlay_sha256','d1_writes','worker_writes','publication_capsule_issued'}
    require(set(p)==required and p['schema']==PROOF_SCHEMA and p['status']=='mv_protected_readonly_verified' and p['authorization'] is False and p['publication_capsule_issued'] is False and p['review_ledger_sha256']==LEDGER_SHA and p['prior_receipt_sha256']==RECEIPT_SHA
       and p['document_id']==ID and p['prior_pointer']==OLD_POINTER and p['prior_worker_version']==OLD_WORKER and p['prior_builder_sha']=='ce488f5ffdc177327808f8847d992333e54a3a43'
       and p['source_sha']==p['target_builder_sha']==source and p['run_id']==run and p['run_attempt']==1
       and p['target_manifest_sha256']==OLD_POINTER['manifest_sha256'] and p['target_public_hashes']==TARGET_PUBLIC and p['target_git_blob']==GIT_TARGET_BLOB and p['target_git_sha256']==GIT_TARGET_SHA
       and p['changed_metadata_records']==1 and p['unchanged_pdf_identities']==p['document_count']==498 and all(p[k]==0 for k in ('pdf_writes','r2_writes','d1_writes','worker_writes'))
       and all(valid(p[k],64) for k in ('target_snapshot_sha256','target_runtime_module_sha256','prior_runtime_module_sha256','configuration_sha256','retained_editorial_overlay_sha256'))
       and p['prior_runtime_module_sha256']=='95966f374c461744e2d0bb37a2a445cb8f03abc3358ce529144913881d0ad9fd'
       and p['target_snapshot_sha256']!=OLD_POINTER['snapshot_sha256'] and p['target_runtime_module_sha256']!=p['prior_runtime_module_sha256'] and pos(p['target_runtime_module_bytes']), 'exact protected metadata proof scope')
    return seal({'schema_version':1,'scope':SCOPE,'source_sha':source,'documents':[],'combined_proof_sha256':authenticated_proof_sha,
     'combined_proof_run_id':run,'combined_proof_run_attempt':attempt,'combined_proof_artifact_id':artifact_id,'combined_proof_zip_sha256':artifact_zip_sha,'metadata_delta':p})
def authenticate_proof(sync,cap):
    run=cap['combined_proof_run_id'];attempt=cap['combined_proof_run_attempt']
    require(pos(run) and attempt==1,'exact first attempt protected review')
    info=sync.run_checked(run,WORKFLOW)
    require(info.get('head_sha')==cap['source_sha'] and info.get('run_attempt')==1 and info.get('event')=='workflow_dispatch','protected review run identity')
    jobs=sync.api(f'actions/runs/{run}/attempts/1/jobs?per_page=100')
    require(jobs['total_count']==len(jobs['jobs'])<=100 and all(j['conclusion'] in ('success','skipped') for j in jobs['jobs']),'exact job inventory')
    selected=[j for j in jobs['jobs'] if j['name']=='relation-review' and j['conclusion']=='success']
    required={'Validate exact read-only inputs; no publication or recovery options','Capture authoritative D1 relation proof (GET and fixed SELECT only)','Retain sealed MV exact review (no raw D1 snapshot)'}
    require(len(selected)==1 and required<={s['name'] for s in selected[0]['steps'] if s['conclusion']=='success'} and all(j['conclusion']=='skipped' for j in jobs['jobs'] if j['name'] in ('verify-release','create-public-revision','production','a11-protected-apply','final-readback','recover-production')),'review crossed write scope')
    artifacts=sync.api(f'actions/runs/{run}/artifacts?per_page=100')
    name=f'cannainsider-r498-mv-readonly-{run}-1';items=[x for x in artifacts['artifacts'] if x['name']==name and x.get('expired') is False]
    require(artifacts['total_count']==len(artifacts['artifacts'])==1 and len(items)==1 and items[0]['id']==cap['combined_proof_artifact_id'] and items[0]['digest']=='sha256:'+cap['combined_proof_zip_sha256'],'exact protected review artifact')
    raw=sync.trusted_artifact(run,name,'r498-mv-readonly-proof.json')
    require(sha(raw)==cap['combined_proof_sha256'],'protected proof content digest')
    return raw
def verify_authorization(raw,auth,expected):
    require(raw==expected,'exact reconstructed capsule')
    cap=load(raw); require(cap['scope']==SCOPE and cap['documents']==[] and load(auth)=={'schema_version':1,'authorization_scope':'publish-cannainsider-capsule','authorized':True,'authorized_target_sha':cap['source_sha'],'capsule_sha256':sha(raw)},'separate exact owner authorization required')
    return cap
def owner(sync,auth_commit,activation,*,historical=False):
    """Protected main exact source + owner authorization commit; no generic capsule."""
    require(valid(auth_commit,40),'invalid authorization commit')
    if historical:require(sync.api('compare/'+auth_commit+'...'+sync.branch('main')).get('status') in ('identical','ahead'),'historical MV authorization not retained')
    else:require(sync.branch('main')==auth_commit,'protected main differs')
    raw=sync.raw(sync.CAPSULE_PATH,auth_commit);auth=sync.raw(sync.AUTH_PATH,auth_commit);cap=load(raw)
    require(cap.get('scope')==SCOPE and cap.get('documents')==[],'exact MV capsule shape')
    activation.recipient_local_module('a10-same-worker-transaction').exact_commit_delta(sync,cap['source_sha'],auth_commit,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    proof_raw=authenticate_proof(sync,cap)
    expected=capsule_candidate(proof_raw,source=cap['source_sha'],run=cap['combined_proof_run_id'],attempt=cap['combined_proof_run_attempt'],artifact_id=cap['combined_proof_artifact_id'],artifact_zip_sha=cap['combined_proof_zip_sha256'],authenticated_proof_sha=cap['combined_proof_sha256'])
    verify_authorization(raw,auth,expected)
    return cap,raw,auth,expected
def pointers(authorization,revision,cap):
    require(valid(authorization,40) and valid(revision,40) and revision!=OLD_POINTER['revision'],'distinct exact Git revisions')
    return dict(OLD_POINTER),dict(revision=revision,authorization_sha=authorization,manifest_sha256=OLD_POINTER['manifest_sha256'],snapshot_sha256=cap['metadata_delta']['target_snapshot_sha256'],document_count=498)
def intent(raw,auth,expected,authorization,revision,run,cfg_sha):
    cap=verify_authorization(raw,auth,expected);p=cap['metadata_delta']
    require(pos(run) and cfg_sha==p['configuration_sha256'],'same-run exact protected runtime configuration')
    old,new=pointers(authorization,revision,cap)
    return seal({'schema':'r498_mv_upload_intent_v1','run_id':run,'run_attempt':1,'capsule_sha256':sha(raw),'owner_authorization_sha256':sha(auth),'proof_sha256':cap['combined_proof_sha256'],'prior':old,'target':new,'configuration_sha256':cfg_sha,'target_runtime_module_sha256':p['target_runtime_module_sha256']})
def prepared(raw,auth,expected,authorization,revision,run,cfg_sha,version):
    require(isinstance(version,str) and re.fullmatch('[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',version) and version!=OLD_WORKER,'exact new inactive version')
    o=load(intent(raw,auth,expected,authorization,revision,run,cfg_sha));o.update(schema='r498_mv_prepared_v1',target_worker_version=version)
    return seal(o)
def stage_authorized(*,d1,raw,auth,expected,state,authenticated_state,authorization,revision,run,cfg_sha,version,parts,guard,pointer):
    require(state==authenticated_state==prepared(raw,auth,expected,authorization,revision,run,cfg_sha,version),'exact same-run durable prepared proof')
    cap=verify_authorization(raw,auth,expected);old,new=pointers(authorization,revision,cap)
    guard();require(pointer()==old,'foreign predecessor before D1 stage')
    return stage_sql(d1,parts,new,old)
def commit_authorized(*,activation,raw,auth,expected,state,authenticated_state,authorization,revision,run,cfg_sha,version,parts,prior_row,target_row,provider_verify,active,latest,pointer,query,deploy,guard,public_read,html_verify):
    require(state==authenticated_state==prepared(raw,auth,expected,authorization,revision,run,cfg_sha,version),'exact same-run durable prepared proof')
    cap=verify_authorization(raw,auth,expected);p=cap['metadata_delta'];old,new=pointers(authorization,revision,cap)
    require(sha(parts['canonical'])==TARGET_PUBLIC['canonical'] and sha(parts['manifest'])==new['manifest_sha256'] and sha(parts['canonical']+b'\0'+parts['slalom'])==new['snapshot_sha256'],'exact staged bytes')
    activation.recipient_verified_pointer(prior_row,old,prior_row['canonical_json'],parts['slalom'].decode())
    require(sha(prior_row['canonical_json'].encode())==PRIOR_PUBLIC['canonical'],'exact prior canonical')
    activation.recipient_verified_pointer(target_row,new,parts['canonical'].decode(),parts['slalom'].decode())
    guard();require(provider_verify(OLD_WORKER,p['prior_runtime_module_sha256'],cfg_sha) is True and provider_verify(version,p['target_runtime_module_sha256'],cfg_sha) is True,'exact provider module/config ownership')
    return switch_existing(activation=activation,prior_worker=OLD_WORKER,target_worker=version,prior=old,target=new,active=active,latest=latest,pointer=pointer,query=query,deploy=deploy,guard=guard,public_read=public_read,html_verify=html_verify)
