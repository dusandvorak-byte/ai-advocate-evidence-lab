"""Existing serialized Publisher exact MV apply. No new workflow or PDF writes."""
import argparse, datetime, importlib.util, json, os, re, subprocess, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;HERE=ROOT/'cannainsider3'
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_mv_metadata_review as c
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj
a=module('mv_apply_activation',HERE/'activate-public-mirror.py');sync=a.sync
PRIOR_RUN=51780785592;LEDGER='.release/cannainsider-source/mv-metadata-correction-review.json'
JOB={'git-plan':'verify-release','git':'create-public-revision','intent':'a11-protected-apply','prepare':'a11-protected-apply','commit':'a11-protected-apply','final':'final-readback'}
STEPS={'Seal exact MV inactive upload intent (read only)','Prepare exact MV inactive Worker','Stage and activate exact MV Worker-first D1 CAS with rollback'}
PATHS={'release':'/api/release','api':'/api/registry','canonical':'/data/documents-2026.json','slalom':'/data/justice-slalom.json'}
def env_check(env,phase):
    auth=env.get('AUTH_SHA','')
    c.require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==sync.REPO and env.get('GITHUB_REF')=='refs/heads/main'
       and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==JOB[phase] and env.get('PUBLISH_OPERATION')==c.MODE
       and c.valid(auth,40) and env.get('GITHUB_SHA')==auth and env.get('RECIPIENT_APPLY')=='true' and env.get('RECIPIENT_DRY_RUN')=='false'
       and env.get('GITHUB_RUN_ATTEMPT')=='1' and re.fullmatch('[1-9][0-9]*',env.get('GITHUB_RUN_ID','')) and env.get('PRIOR_RECEIPT_RUN')==str(PRIOR_RUN)
       and not env.get('ORIGINAL_RUN') and not env.get('ORIGINAL_ATTEMPT') and env.get('RECIPIENT_RESUME_PREPARED','false')!='true','exact protected MV first-attempt apply only')
    if phase in ('git-plan','git','final'):c.require(not any(env.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),'Git-only phase cannot inherit provider credentials')
    return auth
def owner(auth_commit,*,historical=False):
    cap,raw,auth,expected=c.owner(sync,auth_commit,a,historical=historical)
    prior_raw=sync.receipt_for(PRIOR_RUN,evidence=True).raw;prior=c.load(prior_raw)
    c.require(c.sha(prior_raw)==c.RECEIPT_SHA,'exact authenticated prior receipt')
    manifest=sync.prior_manifest_bytes(PRIOR_RUN,prior,None);ledger=sync.raw(LEDGER,cap['source_sha'])
    c.require(c.sha(manifest)==c.OLD_POINTER['manifest_sha256'] and c.sha(ledger)==c.LEDGER_SHA,'exact manifest/ledger')
    return dict(auth_commit=auth_commit,cap=cap,raw=raw,auth=auth,expected=expected,prior_raw=prior_raw,prior=prior,manifest=manifest,ledger=ledger,scope=cap['metadata_delta'])
def live_old():
    raw={h:{k:sync.read_host_raw(h,p) for k,p in PATHS.items()} for h in c.HOSTS}
    c.require(all(item[1]==c.OLD_WORKER for rows in raw.values() for item in rows.values()),'prior Worker changed')
    observed={h:{k:v[0] for k,v in rows.items()} for h,rows in raw.items()}
    c.readback(observed,c.OLD_WORKER,c.OLD_POINTER,c.PRIOR_PUBLIC)
    return observed
def verify_revision(i,revision,*,historical=False):
    auth=i['auth_commit'];c.require(c.valid(revision,40) and sync.direct_revision(auth)==revision,'exact immutable MV public tag')
    parent=c.OLD_POINTER['revision'];base=sync.release_tree(parent);actual=sync.release_tree(revision);entries=dict.fromkeys(c.GIT_PATHS,c.GIT_TARGET_BLOB)
    commit=sync.api('git/commits/'+revision)
    c.require([p['sha'] for p in commit['parents']]==[parent] and commit['message']=='CannaInsider exact public capsule '+auth,'immutable MV public revision lineage')
    sync.verify_revision_tree(base,actual,entries)
    for p in c.GIT_PATHS:
        b=sync.git_blob(p,actual);c.require(c.sha(b)==c.GIT_TARGET_SHA and c.git_blob(b)==c.GIT_TARGET_BLOB,'exact public canonical mirrors')
    if not historical:sync.direct_guard(auth,revision)
def git_phase(i,create):
    auth=i['auth_commit'];parent=c.OLD_POINTER['revision'];prior=live_old();tree=sync.release_tree(parent)
    aliases={p:sync.git_blob(p,tree) for p in c.GIT_PATHS};target=c.git_project(i['ledger'],prior['https://cannainsider.eu']['canonical'],i['prior_raw'],aliases)
    c.require(c.sha(target)==c.GIT_TARGET_SHA and c.git_blob(target)==c.GIT_TARGET_BLOB,'exact target mirrors')
    entries=dict.fromkeys(c.GIT_PATHS,c.GIT_TARGET_BLOB);blobs={c.GIT_TARGET_BLOB:target}
    def guard():c.require(sync.branch('main')==auth and live_old()==prior,'Git predecessor moved')
    guard();revision=sync.direct_revision(auth)
    if revision:verify_revision(i,revision)
    elif create:revision=sync.write_exact_public_revision(auth,parent,tree,entries,blobs,guard,lambda rev:verify_revision(i,rev))
    if create:
        c.require(c.valid(revision,40),'immutable public MV revision missing')
        return {'status':'revision_ready','release_mode':c.MODE,'target_sha':revision}
    return {'status':c.MODE,'prior_receipt_run':PRIOR_RUN}
def provider(i):
    env=os.environ;scope=i['scope'];revision=env.get('PUBLIC_SHA','');verify_revision(i,revision)
    def guard():sync.direct_guard(i['auth_commit'],revision)
    args=argparse.Namespace(config=HERE/'wrangler.production.json',checkout=ROOT,wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js')
    cfg,_,active,latest,details,fixed_query,account,token=a.recipient_provider_inputs(args,guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN'];zone=env.get('CANNAINSIDER_ZONE_ID','')
    c.require(re.fullmatch('[a-f0-9]{32}',zone),'exact production zone')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID'];bindings=a.load(HERE/'production-bindings.json');config_sha=c.sha(c.seal({'config':cfg,'bindings':bindings}))
    c.require(config_sha==scope['configuration_sha256'],'reviewed configuration changed')
    def configuration(version):
        return a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+version),a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),version)
    def verify_config(version):
        actual,observed=configuration(version);c.require(actual==cfg,'production config changed');sync.capsule_contract.verify_bindings(bindings,observed)
    def query(sql):return a.cf_d1_query(account,d1_token,db,sql)
    def pointer():
        fields=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
        rows=query('SELECT '+','.join('r.'+k for k in fields)+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1')
        c.require(len(rows)==1 and set(rows[0])==set(fields),'exact singleton D1 pointer');return rows[0]
    def public(version,peer=None):return {h:{k:a.read_public(h,path,version,recipient_peer=peer)[0] for k,path in PATHS.items()} for h in c.HOSTS}
    def metadata(v):return json.loads(a.cli(['node',args.wrangler,'versions','view',v,'--json','--name',a.WORKER],cwd=ROOT,env=env.copy()))
    guard();return locals()
def capture(i,p,*,expected_latest):
    v=c.OLD_WORKER;scope=i['scope'];c.require(p['active']()==v and p['latest']()==expected_latest and p['pointer']()==c.OLD_POINTER,'exact predecessor/inactive pair')
    p['verify_config'](v);a.verify_provider_worker_module(p['details'](v),v,scope['prior_runtime_module_sha256'])
    row=a.recipient_read_d1_release(p['account'],p['d1_token'],p['db'],c.OLD_POINTER['revision'])
    c.require(p['fixed_query'](a.RECIPIENT_D1_READ)==[{k:row[k] for k in ('revision','snapshot_sha256','canonical_json','slalom_json','document_count')}],'fixed active row differs')
    parts,snapshot=c.derive_protected(i['ledger'],row,i['prior_raw'],i['manifest']);c.require(snapshot==scope['target_snapshot_sha256'],'protected target snapshot differs')
    c.readback(p['public'](v),v,c.OLD_POINTER,c.PRIOR_PUBLIC)
    if expected_latest==v:overlay=a.editorial_payload.retain_overlay_from_verified_receipt(i['prior'],v,scope['prior_runtime_module_sha256'],v,v,a.git_file)
    else:overlay=a.editorial_payload.immutable_overlay_from_verified_receipt(i['prior'],v,scope['prior_runtime_module_sha256'],a.git_file)
    c.require(c.sha(c.seal(i['prior']['editorial_overlay']))==scope['retained_editorial_overlay_sha256'],'exact retained overlay')
    p['guard']();return row,parts,overlay
def intent_bytes(i,p):
    return c.intent(i['raw'],i['auth'],i['expected'],i['auth_commit'],p['revision'],int(os.environ['GITHUB_RUN_ID']),p['config_sha'])
def intent(i,p):
    capture(i,p,expected_latest=c.OLD_WORKER);a.recipient_persist_once(Path(os.environ['RUNNER_TEMP'])/'r498-mv-upload-intent.json',intent_bytes(i,p))
def prepare_state(i,p,version):
    return c.prepared(i['raw'],i['auth'],i['expected'],i['auth_commit'],p['revision'],int(os.environ['GITHUB_RUN_ID']),p['config_sha'],version)
def prepare(i,p):
    run=int(os.environ['GITHUB_RUN_ID']);scope=i['scope'];temp=Path(os.environ['RUNNER_TEMP'])
    sealed=sync.trusted_artifact(run,f'r498-mv-upload-intent-{run}-1','r498-mv-upload-intent.json')
    c.require(sealed==(temp/'r498-mv-upload-intent.json').read_bytes()==intent_bytes(i,p),'same-run durable pre-upload intent')
    row,parts,overlay=capture(i,p,expected_latest=c.OLD_WORKER)
    def guard():
        p['guard']();c.require(p['active']()==c.OLD_WORKER and p['pointer']()==c.OLD_POINTER,'predecessor changed before upload')
    version,digest=a.prepare_exact_reviewed_metadata_version(anchor=c.OLD_WORKER,base_code_commit=i['prior']['code_commit'],prior_builder_sha=scope['prior_builder_sha'],target_builder_sha=scope['target_builder_sha'],prior_manifest=i['manifest'],target_manifest=parts['manifest'],prior_manifest_sha256=c.OLD_POINTER['manifest_sha256'],target_manifest_sha256=scope['target_manifest_sha256'],prior_module_sha256=scope['prior_runtime_module_sha256'],target_module_sha256=scope['target_runtime_module_sha256'],prior_overlay=overlay,target_overlay=overlay,repo=ROOT,wrangler=p['args'].wrangler,cfg=p['cfg'],bindings=p['bindings'],active=p['active'],latest=p['latest'],details=p['details'],metadata=p['metadata'],configuration=p['configuration'],upload=lambda body,ct:a.cf_version_api(p['account'],p['token'],'POST','?bindings_inherit=strict',body,ct),guard=guard,same_manifest_mv=True)
    c.require(digest==scope['target_runtime_module_sha256'],'inactive module differs');p['verify_config'](version)
    a.recipient_persist_once(temp/'r498-mv-prepared.json',prepare_state(i,p,version))
def html_verify(read,corrected):
    # Four public Godot surfaces and two homepage Slalom projections; actual PDF unchanged.
    for h in c.HOSTS:
        for path,lang,home in [('/','cs',True),('/en.html','en',True),('/zpravy/04082026-010.html','cs',False),('/news/04082026-010.html','en',False)]:
            html=read(h,path).decode('utf-8')
            table='chronologie-seznam' if lang=='cs' else 'en-chronology-list'
            m=re.search(r'<table id="'+table+r'"[^>]*>[\s\S]*?</table>',html)
            c.require(m is not None and 'godot-archive-warning' not in html,'Godot exact live table unavailable')
            attr='data-state-love-id' if lang=='cs' else 'data-document-id'
            ids=re.findall(r'<tr\b[^>]* '+attr+r'="([^"]+)"',m.group())
            c.require(len(ids)==len(set(ids))==(220 if corrected else 221) and ((c.ID not in ids)==corrected),'Godot reclassification projection mismatch')
            if corrected:c.require('data-reclassified-document-id="'+c.ID+'"' in html,'explicit Godot correction notice missing')
            if home:
                rows=re.findall(r'<tr\b[^>]* data-slalom-id="'+c.ID+r'--CZ-UOOU"[^>]*>',html)
                c.require(len(rows)==int(corrected) and 'slalom-archive-warning' not in html,'exact Slalom intended role missing')
    return True
def commit(i,p):
    run=int(os.environ['GITHUB_RUN_ID']);temp=Path(os.environ['RUNNER_TEMP']);scope=i['scope']
    state=sync.trusted_artifact(run,f'r498-mv-prepared-{run}-1','r498-mv-prepared.json')
    c.require(state==(temp/'r498-mv-prepared.json').read_bytes(),'same-run durable prepared proof differs')
    version=c.load(state)['target_worker_version'];c.require(state==prepare_state(i,p,version),'exact inactive attempt differs')
    row,parts,overlay=capture(i,p,expected_latest=version)
    def verify_provider(v,module,cfg):
        c.require(cfg==p['config_sha'],'configuration changed');p['verify_config'](v);a.verify_provider_worker_module(p['details'](v),v,module);return True
    c.require(verify_provider(version,scope['target_runtime_module_sha256'],p['config_sha']),'inactive module differs before stage')
    target=a.recipient_read_d1_release(p['account'],p['d1_token'],p['db'],p['revision'],allow_missing=True)
    c.require(target is None,'existing target requires exact interrupted recovery; no retry upload')
    params=dict(raw=i['raw'],auth=i['auth'],expected=i['expected'],state=state,authenticated_state=state,authorization=i['auth_commit'],revision=p['revision'],run=run,cfg_sha=p['config_sha'],version=version,parts=parts)
    sql=c.stage_authorized(d1=a.recipient_local_module('d1-runtime-state'),guard=p['guard'],pointer=p['pointer'],**params)
    fp=temp/'r498-mv-stage.sql';a.recipient_persist_once(fp,sql.encode())
    try:
        cfg_d1=HERE/'wrangler.d1.json';c.require(a.load(cfg_d1)['d1_databases']==p['cfg']['d1_databases'],'exact D1 staging database')
        result=subprocess.run(['node',str(p['args'].wrangler),'d1','execute','DB','--remote','--config',str(cfg_d1),'--yes','--file',str(fp)],cwd=ROOT,env={**os.environ,'CLOUDFLARE_API_TOKEN':p['d1_token']},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
        c.require(result.returncode==0,'immutable metadata stage failed')
    finally:fp.unlink(missing_ok=True)
    target=a.recipient_read_d1_release(p['account'],p['d1_token'],p['db'],p['revision'])
    def deploy(v):
        c.require(v in (c.OLD_WORKER,version),'outside exact MV Worker pair')
        a.cli(['node',p['args'].wrangler,'versions','deploy',v+'@100','--yes','--name',a.WORKER],cwd=ROOT,env=os.environ.copy())
    def observe(v):
        peer=c.OLD_WORKER if v==version else version;ptr=p['pointer']()
        def guard():p['guard']();c.require(p['active']()==v and p['latest']()==version and p['pointer']()==ptr,'propagation ownership drift')
        def check():
            observed=p['public'](v,peer)
            if v==version and ptr['revision']==p['revision']:
                old={'version':version,'runtime_revision':c.OLD_POINTER['revision'],'runtime_snapshot_sha256':c.OLD_POINTER['snapshot_sha256'],'scope':'d1-authoritative'}
                if all(c.load(observed[h]['release'])==old for h in c.HOSTS):
                    c.readback(observed,v,c.OLD_POINTER,c.PRIOR_PUBLIC)
                    raise a.RecipientPropagationPending('exact old D1 predecessor propagation')
            return observed
        return a.recipient_wait_for_propagation(check,guard)
    def html(v,corrected):
        peer=c.OLD_WORKER if v==version else version;ptr=p['pointer']()
        def guard():p['guard']();c.require(p['active']()==v and p['latest']()==version and p['pointer']()==ptr,'HTML propagation ownership')
        def verify():
            a.editorial_readback(a.editorial_target_probes(i['prior']['editorial_overlay']),v,i['prior']['editorial_overlay'],read=lambda h,path,w:a.read_public(h,path,w,recipient_peer=peer),scroll_peer=peer)
            return html_verify(lambda h,path:a.read_public(h,path,v,recipient_peer=peer)[0],corrected)
        return a.recipient_wait_for_propagation(verify,guard)
    ok=c.commit_authorized(activation=a,prior_row=row,target_row=target,provider_verify=verify_provider,active=p['active'],latest=p['latest'],pointer=p['pointer'],query=p['query'],deploy=deploy,guard=p['guard'],public_read=observe,html_verify=html,**params)
    c.require(ok is True,'no verified MV successor receipt')
    rec=receipt_fields(i,p['revision'],version,state);rec['verified_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
    final=temp/'final';stage=temp/'staged';final.mkdir(mode=0o700,exist_ok=False);stage.mkdir(mode=0o700,exist_ok=False)
    a.recipient_persist_once(final/'receipt.json',c.seal(rec));a.recipient_persist_once(stage/'legacy-public-mirror.json',parts['manifest'])
    print(json.dumps({'status':rec['status'],'target_sha':rec['target_sha'],'changed_metadata_records':1}))
def receipt_fields(i,revision,version,state):
    p=i['scope']
    return {'status':'live_readback_verified','mode':c.SCOPE,'runtime_version':version,'runtime_revision':revision,'runtime_module_sha256':p['target_runtime_module_sha256'],'runtime_snapshot_sha256':p['target_snapshot_sha256'],'registry_sha256':c.TARGET_PUBLIC['api'],'canonical_sha256':c.TARGET_PUBLIC['canonical'],'slalom_sha256':c.TARGET_PUBLIC['slalom'],'authorization_sha':i['auth_commit'],'source_sha':i['cap']['source_sha'],'capsule_sha256':c.sha(i['raw']),'baseline_sha':c.OLD_POINTER['revision'],'target_sha':revision,'manifest_sha256':p['target_manifest_sha256'],'code_commit':i['prior']['code_commit'],'editorial_overlay':i['prior']['editorial_overlay'],'changed_metadata_records':1,'changed_documents':0,'downloaded_pdfs':0,'r2_writes':0,'pdf_writes':0,'protected_review_run':i['cap']['combined_proof_run_id'],'protected_review_sha256':i['cap']['combined_proof_sha256'],'prepared_state_sha256':c.sha(state),'hosts':[{'host':h,'registry_count':498,'verified_documents':0} for h in sorted(c.HOSTS)]}
def verify_persisted_receipt(run_id,rec,manifest,*,same_run_final=False):
    auth=rec['authorization_sha'];i=owner(auth,historical=not same_run_final)
    run=sync.api('actions/runs/'+str(run_id)) if same_run_final else sync.run_checked(run_id,c.WORKFLOW)
    c.require(run.get('head_sha')==auth and run.get('path')==c.WORKFLOW and run.get('head_branch')=='main' and run.get('event')=='workflow_dispatch' and run.get('run_attempt')==1 and run.get('repository',{}).get('full_name')==sync.REPO and run.get('head_repository',{}).get('full_name')==sync.REPO,'exact MV receipt producer')
    if same_run_final:c.require(env_check(os.environ,'final')==auth and int(os.environ['GITHUB_RUN_ID'])==run_id and run.get('status')=='in_progress','exact same-run final phase')
    jobs=sync.api(f'actions/runs/{run_id}/attempts/1/jobs?per_page=100');c.require(jobs['total_count']==len(jobs['jobs'])<=100,'exact receipt job inventory')
    success={j['name'] for j in jobs['jobs'] if j['conclusion']=='success'};required={'verify-contract','verify-release','create-public-revision','a11-protected-apply'}|({'final-readback'} if not same_run_final else set())
    c.require(required<=success,'exact protected receipt gates not complete')
    j=[j for j in jobs['jobs'] if j['name']=='a11-protected-apply' and j['conclusion']=='success'];c.require(len(j)==1 and STEPS<={s['name'] for s in j[0]['steps'] if s['conclusion']=='success'},'exact prepare/switch steps')
    state=sync.trusted_artifact(run_id,f'r498-mv-prepared-{run_id}-1','r498-mv-prepared.json');cfg_hash=c.sha(c.seal({'config':c.load(sync.raw('cannainsider3/wrangler.production.json',auth)),'bindings':c.load(sync.raw('cannainsider3/production-bindings.json',auth))}))
    c.require(state==c.prepared(i['raw'],i['auth'],i['expected'],auth,rec['target_sha'],run_id,cfg_hash,rec['runtime_version']),'exact durable prepared state')
    verify_revision(i,rec['target_sha'],historical=not same_run_final)
    expected=receipt_fields(i,rec['target_sha'],rec['runtime_version'],state)
    c.require(set(rec)==set(expected)|{'verified_at'} and all(rec[k]==v for k,v in expected.items()) and c.sha(manifest)==i['scope']['target_manifest_sha256'],'exact MV production receipt')
    return True
def final(auth):
    run=int(os.environ['GITHUB_RUN_ID']);rec=c.load(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'));manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    c.require(rec['authorization_sha']==auth and rec['target_sha']==os.environ['PUBLIC_SHA'],'exact final Git revision')
    verify_persisted_receipt(run,rec,manifest,same_run_final=True)
    v=rec['runtime_version'];ptr=dict(revision=rec['runtime_revision'],snapshot_sha256=rec['runtime_snapshot_sha256'])
    public={h:{k:a.read_public(h,path,v)[0] for k,path in PATHS.items()} for h in c.HOSTS}
    c.readback(public,v,ptr,c.TARGET_PUBLIC);html_verify(lambda h,path:a.read_public(h,path,v)[0],True);sync.direct_guard(auth,rec['target_sha'])
    print(json.dumps({'status':'live_readback_verified','mode':c.SCOPE,'target_sha':rec['target_sha'],'document_count':498}))
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--phase',choices=tuple(JOB),required=True);phase=parser.parse_args().phase
    auth=env_check(os.environ,phase)
    if phase=='final':final(auth);return
    i=owner(auth)
    if phase in ('git-plan','git'):print(json.dumps(git_phase(i,phase=='git')));return
    p=provider(i);{'intent':intent,'prepare':prepare,'commit':commit}[phase](i,p)
if __name__=='__main__':main()
