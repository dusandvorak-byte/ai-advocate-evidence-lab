"""Existing Publisher read-only P2 documentary review, no provider credentials."""
import importlib.util,json,os,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent;HERE=ROOT/'cannainsider3'
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_r498_review as r
import publisher_r498_citations_review as p
PATHS={'release':'/api/release','registry':'/api/registry','canonical':'/data/documents-2026.json',
 'slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
def request(source):
    return {'schema':'r498_p2_public_documentary_review_request_v1','source_sha':source,'prior_run':p.PRIOR_RUN,
           'prior_receipt_sha256':p.PRIOR_RECEIPT_SHA,'citation_ledger_sha256':p.LEDGER_SHA,'production_authority':False}
def check_env(e):
    source=e.get('AUTH_SHA','')
    r.req(e.get('GITHUB_ACTIONS')=='true' and e.get('GITHUB_REPOSITORY')=='dusandvorak-byte/ai-advocate-evidence-lab'
      and e.get('GITHUB_REF')=='refs/heads/main' and e.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and e.get('GITHUB_JOB')=='relation-review'
      and e.get('PUBLISH_OPERATION')=='r498_citation_review' and e.get('GITHUB_SHA')==source and re.fullmatch('[a-f0-9]{40}',source),
      'protected exact P2 read-only dispatch only')
    r.req(not any(e.get(k) for k in ('CLOUDFLARE_API_TOKEN','CLOUDFLARE_D1_API_TOKEN','CLOUDFLARE_ACCOUNT_ID')),'P2 public review must have no provider credentials')
    r.req(e.get('PRIOR_RECEIPT_RUN')==str(p.PRIOR_RUN) and e.get('PRIOR_RECEIPT_SHA')==p.PRIOR_RECEIPT_SHA
       and e.get('RELATION_REVIEW_SHA')==p.LEDGER_SHA and e.get('RELATION_CAPSULE_SHA')==r.sha(r.enc(request(source))),'P2 exact read-only request')
    for k in ('GITHUB_RUN_ID','GITHUB_RUN_ATTEMPT'):r.req(re.fullmatch('[1-9][0-9]*',e.get(k,'')),'P2 exact run identity')
    return source
def run():
    env=os.environ;source=check_env(env)
    spec=importlib.util.spec_from_file_location('r498_p2_activation',HERE/'activate-public-mirror.py')
    a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
    sync=a.sync
    def guard():r.req(sync.branch('main')==source,'protected P2 review main moved')
    guard()
    source_commit=sync.api('git/commits/'+source)
    r.req(len(source_commit['parents'])==1,'P2 exact source-only commit')
    base=source_commit['parents'][0]['sha']
    diff=sync.api('compare/'+base+'...'+source)
    r.req(diff.get('status')=='ahead' and diff.get('total_commits')==1 and len(diff['files'])==1 and diff['files'][0]['filename']==p.LEDGER_PATH
      and diff['files'][0]['status'] in ('added','modified'),'P2 exact one-ledger source commit')
    r.req(sync.api('compare/'+p.PRIOR_AUTH+'...'+base).get('status') in ('identical','ahead'),'P2 prior successful P1 authorization not ancestor')
    ledger=sync.raw(p.LEDGER_PATH,source)
    r.req(ledger==(ROOT/p.LEDGER_PATH).read_bytes() and r.sha(ledger)==p.LEDGER_SHA,'P2 exact protected ledger bytes')
    receipt=sync.receipt_for(p.PRIOR_RUN,evidence=True).raw;prior=p.receipt_check(receipt)
    manifest=sync.prior_manifest_bytes(p.PRIOR_RUN,prior,None)
    public={h:{k:a.read_public(h,path,p.PRIOR_VERSION)[0] for k,path in PATHS.items()} for h in r.HOSTS}
    proof=p.review(receipt,public,manifest,ledger)
    guard()
    for h in r.HOSTS:r.req(a.read_public(h,PATHS['release'],p.PRIOR_VERSION)[0]==public[h]['release'],'P2 live release moved during public review')
    proof.update(source_sha=source,run_id=int(env['GITHUB_RUN_ID']),run_attempt=int(env['GITHUB_RUN_ATTEMPT']))
    payload=r.enc(proof)+b'\n';out=Path(env['RUNNER_TEMP'])/'r498-citation-readonly-proof.json'
    r.req(not out.exists() and not out.is_symlink(),'P2 proof already exists')
    fd=os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(payload)
    print(json.dumps({'status':proof['status'],'proof_sha256':r.sha(payload),'documentary_citations':438,'production_authority':False}))
if __name__=='__main__':run()
