"""One exact, same-Worker D1-only correction in the existing Publisher.

This is not a generic metadata editor. It accepts one immutable 20-row ledger,
its reviewed proof digests, and an exact new owner capsule on protected main.
The generic append/recipient capsule parser intentionally rejects this kind.
Raw D1 bytes, SQL and private review details stay in the protected runner.
"""
import argparse
import copy
import datetime
import hashlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'ops/release-pipeline'))
import publisher_capsule as contract
import publisher_public_copy_sha_reconciliation as a10

KIND='public_copy_sha_reconciliation_20_v1'
OPERATION='a10_metadata_only'
REPO='dusandvorak-byte/ai-advocate-evidence-lab'
WORKFLOW='.github/workflows/cannainsider-publish.yml'
AUDIT_WORKFLOW='.github/workflows/trusted-pdf-shard-diagnostic.yml'
LEDGER_PATH='ops/release-pipeline/a10-review-ledger.json'
INVENTORY_PATH='.release/cannainsider-source/a10-ready20.json'
HOSTS=('https://cannainsider.eu','https://www.cannainsider.eu')
PATHS=('/api/release','/data/documents-2026.json','/api/registry','/data/justice-slalom.json')
HELD='doc-cz-ekk-2026-10-15-pcr-krpo-krpt-gibs-infz-tp'
HELD_SLALOM=frozenset(HELD+'--'+k for k in ('CZ-GIBS','CZ-PCR-KRPO','CZ-PCR-KRPT'))
OLD_PROOF_RUN=51504174420
OLD_PROOF_SOURCE='97ab2c0195e0d051450a7134d3cb6fc442b33c86'
OLD_PROOF_SHA='f525b1eb450f5cd21d79ea0715729f3dc3154fe9e036d6d42e431cd064cb7a52'
MACHINE_RUN=51504553920
MACHINE_SHA='8ed63fed93f3451a4e7df492a384b711ee3b0d6bac312c949051382679585a4f'
# The private report is NOT uploaded. The owner authorization must bind this
# reviewed digest and the explicit 20-record inventory. No implied consent.
CONTEXT_SCREEN_SHA='6dec6e76c02df2244783f570b9f71554d94cd0984b5a1e32e0549f8d15ce2c5c'
PRIOR_RUN=51562596523
PRIOR_RECEIPT_SHA='6d70268c01e57ac472f60b438daf4d3e015f31d8be021a9c117768efa906ba8d'
PRIOR_AUTH='269fb886a4bd53de5d012df52c957ca7bff46189'
D1_PRIOR_RUN=51548490642
D1_PRIOR_RECEIPT_SHA='ce4f43a73d69a426330a37fa43dfc3e6de133a57215013efce8503f6d5ba5232'
D1_PRIOR_AUTH='a45678f9345826d6709ac76f9e67f209bc79d63b'
PRIOR_REV='320e987d10d99930419662ffd9d5a4aa559968c8'
WORKER='1204a907-3451-4197-9172-8738bcee67ac'
MODULE_SHA='2cdf104a9b0b34165a5ebc8d46cad7ba139dc33edbbab3e2d070c5db21b0f4cf'
PRIOR_SNAPSHOT='1d6f9608003b4076cccc24c2f10351a7e3b9ad13a218bcb8724aee8a7111aa95'
MANIFEST_SHA='bbc934e756f04aac7f78abf34c63d8d7ad3fb39d89fc0de5a9b8b1a808688ed9'
GIT_CANONICAL_SHA='31f409b4c3940c5970337418f7e4c45fbe048570f061c1069a50aad68e73e2a2'
PUBLIC_SHA={
 'release':'ec27c971c6a060b6e1f0468b89bb8aced1285fb9aa06da6621636c94eb34cb1d',
 'canonical':'165221d9d1c800289814cbabb6a5c1ee2d0eb1e9abfff59bccc0f66d6d9eb93e',
 'api':'d1a5f94af9979089362ac1f66fabe79d8f34e4c8f89c3c12671abb73b5e4c833',
 'slalom':'498bd8de6ad54b651f4ba6461952b548870b086251e370cefc402f922932e1a8'}
TARGET_PUBLIC_SHA={'canonical':'4e4c2b7cc6496a774292f4cd20cc41070eacb76da1fc16385a475234dce9a7ee',
    'api':'c3cc14a44dba0b6b859b53f91ad908a17109217d1cfb29f8f3dc741d6682681b',
    'slalom':PUBLIC_SHA['slalom']}
COUNT=492
SLALOM_COUNT=349
MANIFEST_COUNT=99
POINTER_FIELDS=('revision','authorization_sha','manifest_sha256','snapshot_sha256','document_count')
D1_FIELDS=frozenset(POINTER_FIELDS)|{'canonical_json','slalom_json'}
D1_READ='SELECT '+','.join('r.'+k for k in POINTER_FIELDS+('canonical_json','slalom_json'))+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1'
# Fixed read-only observation of the exact interrupted #494 apply, bound to
# its authenticated #493 dry-run plan. Never remove this inactive row or its
# chunks, never read arbitrary revision content.
FAILED_494_AUTH='ae18d5f42b8ce4ddd9acd91758b08ae0be7b2065'
FAILED_494_TARGET='9e93bc7110918db0b6eab69c001a5d0f6775c30b'
FAILED_494_SNAPSHOT='821ff73012cabc72d837eea5172e6f575f75d1db319338313fea56dd55c92045'
D1_POINTER_READ='SELECT '+','.join('r.'+k+' AS '+k for k in POINTER_FIELDS)+' FROM runtime_pointer p JOIN runtime_release r ON r.revision=p.revision WHERE p.singleton=1'
FAILED_494_CHUNKS_READ="SELECT COUNT(*) AS chunk_count FROM runtime_snapshot_chunks WHERE revision='"+FAILED_494_TARGET+"'"
DIAGNOSTIC_STAGES=frozenset(('authorize','historical','predecessor','target_git','sealed_proof',
    'provider_initial','active_capture','public_capture','derive','capture_stable','sealed_plan_match',
    'pointer_read','pointer_shape','pointer_crosscheck','failed_target_git','failed_target_read',
    'failed_target_shape','failed_target_chunks','failed_target_chunk_shape','failed_target_observe',
    'transition_pointer','transition_guard','transition_prior','transition_existing','stage_prepare','stage_write',
    'stage_readback','stage_verify','pointer_cas','pointer_verify','target_readback','rollback_cas',
    'rollback_verify','rollback_readback','final_provider','receipt_write','dryrun_pdf_readback','dryrun_verify'))

def diagnostic(stage,fn,*args,**kwargs):
    # Only code-selected fixed stage IDs and closed categories are printable.
    # Do not log exception text, SQL, response body, raw row or credentials.
    require(stage in DIAGNOSTIC_STAGES,'unknown A10 diagnostic stage')
    try:
        result=fn(*args,**kwargs)
    except Exception as exc:
        category=('value' if isinstance(exc,ValueError) else 'key' if isinstance(exc,KeyError)
                  else 'type' if isinstance(exc,TypeError) else 'io' if isinstance(exc,OSError)
                  else 'subprocess' if isinstance(exc,subprocess.SubprocessError) else 'other')
        event={'event':'a10_phase','stage':stage,'status':'hold','category':category}
        # Existing D1 helper emits *only* this fixed format for HTTP errors;
        # even then copy only bounded numeric status and code values.
        if isinstance(exc,ValueError) and len(exc.args)==1 and isinstance(exc.args[0],str):
            match=re.fullmatch(r'D1 query HTTP ([1-5][0-9]{2}) provider codes ((?:[0-9]{1,10}(?:,[0-9]{1,10}){0,7})?)',exc.args[0])
            if match:event.update(http_status=int(match[1]),provider_codes=[int(v) for v in match[2].split(',') if v])
        print(json.dumps(event,separators=(',',':')),file=sys.stderr,flush=True)
        raise
    print(json.dumps({'event':'a10_phase','stage':stage,'status':'pass'},separators=(',',':')),file=sys.stderr,flush=True)
    return result

def read_pointer_identity(query):
    rows=diagnostic('pointer_read',query,D1_POINTER_READ)
    diagnostic('pointer_shape',require,isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],dict)
               and set(rows[0])==set(POINTER_FIELDS),'A10 fixed pointer identity unavailable')
    row=rows[0]
    diagnostic('pointer_shape',require,
        all(contract.matches(contract.COMMIT,row[k]) for k in ('revision','authorization_sha')) and
        all(contract.matches(contract.SHA,row[k]) for k in ('manifest_sha256','snapshot_sha256')) and
        type(row['document_count']) is int and row['document_count']>0,'A10 fixed pointer value shape differs')
    return row

def observe_failed_494(sync,query,read_row,active_pointer):
    # This observation is deliberately separate from the new authorized
    # transaction. Verify immutable previous Git tag/commit before SELECT.
    require(active_pointer==fixed_prior_pointer(),'A10 failed-target observation requires exact predecessor')
    def git_check():
        commit=sync.api('git/commits/'+FAILED_494_TARGET)
        require(sync.direct_revision(FAILED_494_AUTH)==FAILED_494_TARGET and
              [p['sha'] for p in commit['parents']]==[PRIOR_REV] and
              commit['message']=='CannaInsider exact public capsule '+FAILED_494_AUTH and
              commit['tree']['sha']==sync.api('git/commits/'+PRIOR_REV)['tree']['sha'],
              'A10 failed #494 immutable target differs')
    diagnostic('failed_target_git',git_check)
    row=diagnostic('failed_target_read',read_row,FAILED_494_TARGET,allow_missing=True)
    if row is not None:
        expected=dict(revision=FAILED_494_TARGET,authorization_sha=FAILED_494_AUTH,
            manifest_sha256=MANIFEST_SHA,snapshot_sha256=FAILED_494_SNAPSHOT,document_count=COUNT)
        diagnostic('failed_target_shape',inspect_d1,row,expected)
    chunks=diagnostic('failed_target_chunks',query,FAILED_494_CHUNKS_READ)
    diagnostic('failed_target_chunk_shape',require,isinstance(chunks,list) and len(chunks)==1 and
            isinstance(chunks[0],dict) and set(chunks[0])=={'chunk_count'} and
            type(chunks[0]['chunk_count']) is int and chunks[0]['chunk_count']>=0,
            'A10 failed target chunk count identity unavailable')
    result={'event':'a10_failed_494_observation','inactive_target':'exact_present' if row is not None else 'absent',
            'remaining_chunks':chunks[0]['chunk_count'],'active_predecessor_unchanged':True,
            'provider_writes':0}
    print(json.dumps(result,separators=(',',':')),file=sys.stderr,flush=True)
    return result



def require(ok,message):
    if not ok: raise ValueError(message)

def sha(raw):return hashlib.sha256(raw).hexdigest()
def enc(value):return json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def stable(value):return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def load(raw):return a10.load(raw)
def idx(rows,label='records'):return a10.idx(rows,'id',label)
def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def reviewed_inventory(ledger_raw):
    _,review=a10.exact_review(ledger_raw)
    require(HELD in review and frozenset(review[HELD]['affected_slalom_rows'])==HELD_SLALOM,
            'A10 held record scope differs')
    rows=[{'id':k,'pdf':'/'+r['path'],'sha256':r['old_sha256'],'successor_sha256':r['new_sha256'],
           'source_original_sha256':r['source_original_sha256']} for k,r in review.items() if k!=HELD]
    require(len(rows)==20 and all(not review[r['id']]['affected_slalom_rows'] for r in rows),
            'A10 Slalom correction prohibited in twenty-row scope')
    return {'review_ledger_sha256':a10.REVIEW_SHA,'publisher_proof_run':OLD_PROOF_RUN,'publisher_proof_sha256':OLD_PROOF_SHA,
            'machine_policy_run':MACHINE_RUN,'machine_policy_sha256':MACHINE_SHA,'individual_screen_sha256':CONTEXT_SCREEN_SHA,
            'excluded_id':HELD,'corrections':sorted(rows,key=lambda r:r['id'])}


def verify_capsule(raw,auth_raw,ledger_raw,inventory_raw):
    c=contract.parse(raw); a=contract.parse(auth_raw)
    contract.exact_keys(c,{'schema_version','source_sha','prior_release_sha','prior_worker_version','documents',KIND})
    contract.exact_keys(a,{'schema_version','authorization_scope','authorized','authorized_target_sha','capsule_sha256'})
    reviewed=reviewed_inventory(ledger_raw)
    require(type(c['schema_version']) is int and c['schema_version']==1 and c['documents']==[]
        and contract.matches(contract.COMMIT,c['source_sha']) and c['prior_release_sha']==PRIOR_REV
        and c['prior_worker_version']==WORKER and c[KIND]==reviewed,'A10 exact scope or predecessor differs')
    require(type(a['schema_version']) is int and a['schema_version']==1 and a['authorization_scope']==contract.SCOPE
        and a['authorized'] is True and a['authorized_target_sha']==c['source_sha'] and a['capsule_sha256']==sha(raw),
        'A10 exact new owner authorization missing')
    inventory=contract.parse(inventory_raw)
    require(inventory=={'schema_version':1,KIND:reviewed} and type(inventory['schema_version']) is int,
            'A10 exact source inventory differs')
    return c


def verify_historical_evidence(ledger_raw,proof_raw,machine_raw):
    """Pinned prior protected proof+machine evidence, not a publication authorization."""
    _,review=a10.exact_review(ledger_raw)
    require(sha(proof_raw)==OLD_PROOF_SHA and sha(machine_raw)==MACHINE_SHA,'A10 protected history digest differs')
    proof,machine=map(load,(proof_raw,machine_raw))
    require(proof['status']=='a10_readonly_exact_sha_evidence_verified' and proof['source_sha']==OLD_PROOF_SOURCE
        and proof['run_id']==OLD_PROOF_RUN and proof['run_attempt']==1 and proof['review_ledger_sha256']==a10.REVIEW_SHA
        and proof['production_authority'] is False and proof['private_policy_provenance_receipt_issued'] is False
        and proof['document_count']==491 and proof['changed_scope']=={'canonical':21,'api':42,'slalom':3}
        and proof['pdf_writes']==proof['r2_writes']==0 and proof['history']['historical_exclusion_verified'] is True
        and proof['history']['historical_authorization_covers_this_repair'] is False,'A10 historical proof differs')
    require(machine['status']=='a10_private_machine_review_completed' and machine['source_sha']==OLD_PROOF_SOURCE
        and machine['proof_run']==OLD_PROOF_RUN and machine['proof_attempt']==1 and machine['pinned_proof_sha256']==OLD_PROOF_SHA
        and machine['review_ledger_sha256']==a10.REVIEW_SHA and machine['release']==proof['release'] and machine['scope']==21
        and machine['production_authority'] is False and machine['human_privacy_review_required'] is True
        and machine['private_policy_provenance_receipt_issued'] is False and machine['pdf_writes']==machine['r2_writes']==0,
        'A10 historical machine evidence differs')
    P=idx(proof['records']); M=idx(machine['records'])
    require(set(P)==set(M)==set(review),'A10 historical coverage differs')
    for key,r in review.items():
        p,m=P[key],M[key]
        require(p['path']==r['path'] and p['old_sha256']==r['old_sha256'] and p['new_sha256']==m['new_sha256']==r['new_sha256']
            and p['source_original_sha256']==r['source_original_sha256'] and p['hosts_verified']==list(HOSTS)
            and sorted(p['affected_slalom_rows'])==sorted(r['affected_slalom_rows'])
            and m['machine_gate_pass'] is True and m['human_contextual_review']=='PENDING' and m['production_authority'] is False
            and len(m['checks'])==18 and all(v is True for v in m['checks'].values()),'A10 historical row evidence differs')
    return reviewed_inventory(ledger_raw)


def validate_receipts(prior_raw,d1_prior_raw,manifest_raw):
    require(sha(prior_raw)==PRIOR_RECEIPT_SHA and sha(d1_prior_raw)==D1_PRIOR_RECEIPT_SHA and sha(manifest_raw)==MANIFEST_SHA,
            'A10 exact predecessor receipt or manifest digest differs')
    prior,d1prior=map(load,(prior_raw,d1_prior_raw))
    for r,auth in ((prior,PRIOR_AUTH),(d1prior,D1_PRIOR_AUTH)):
        require(r['status']=='live_readback_verified' and r['authorization_sha']==auth and r['target_sha']==PRIOR_REV
            and r['manifest_sha256']==MANIFEST_SHA and [h['host'] for h in r['hosts']]==list(HOSTS)
            and all(h['registry_count']==COUNT for h in r['hosts']), 'A10 predecessor receipt identity differs')
    require(prior['runtime_version']==WORKER and prior['runtime_module_sha256']==MODULE_SHA
        and prior['code_commit']==d1prior['code_commit'] and isinstance(prior.get('editorial_overlay'),dict),
        'A10 retained Worker receipt differs')
    return prior


def fixed_prior_pointer():
    return dict(revision=PRIOR_REV,authorization_sha=D1_PRIOR_AUTH,manifest_sha256=MANIFEST_SHA,
                snapshot_sha256=PRIOR_SNAPSHOT,document_count=COUNT)


def inspect_d1(row,expected):
    require(isinstance(row,dict) and set(row)==D1_FIELDS and all(row[k]==expected[k] for k in POINTER_FIELDS)
        and type(row['document_count']) is int and all(isinstance(row[k],str) for k in ('canonical_json','slalom_json')),
        'A10 exact D1 identity differs')
    raw_c=row['canonical_json'].encode(); raw_s=row['slalom_json'].encode()
    require(sha(raw_c+b'\0'+raw_s)==row['snapshot_sha256'],'A10 exact raw D1 digest differs')
    c,s=map(load,(raw_c,raw_s)); require(len(idx(c['documents']))==COUNT and isinstance(s.get('rows'),list),
          'A10 raw D1 snapshot shape differs')
    return c,s


def target_registry(reviewed,prior,*,api=False,reverse=False):
    """Only 20 exact non-held SHA cells, or 40 in existing public API."""
    old=idx(prior['documents']); changes=idx(reviewed['corrections']); target=copy.deepcopy(prior);new=idx(target['documents'])
    require(len(old)==COUNT and len(changes)==20 and HELD not in changes and set(changes)<=set(old),
            'A10 exact correction scope differs')
    for key,p in changes.items():
        row=old[key]; before,after=(p['successor_sha256'],p['sha256']) if reverse else (p['sha256'],p['successor_sha256'])
        if api:
            require(row['pdf']==p['pdf'] and row['sha256']==row['registry_sha256']==before and
                    not any(k!=key and other.get('sha256')==after for k,other in old.items()),'A10 API row identity/collision differs')
            new[key]['sha256']=new[key]['registry_sha256']=after
        else:
            pub=row['public']; require(pub['pdf']==p['pdf'][1:] and pub['sha256']==before and
                pub.get('source_original_sha256')==p['source_original_sha256'] and
                not any(k!=key and (other.get('public') or {}).get('sha256')==after for k,other in old.items()),
                'A10 canonical row identity/collision differs')
            new[key]['public']['sha256']=after
    require(new[HELD]==old[HELD], 'A10 held row changed')
    return target


def public_reads(observations):
    require(set(observations)==set(HOSTS) and observations[HOSTS[0]]==observations[HOSTS[1]],'A10 public hosts differ')
    require(set(observations[HOSTS[0]])=={'release','canonical','api','slalom'},'A10 public projection coverage differs')
    return observations[HOSTS[0]]


def validate_public_pair(c,a,s,ledger_raw):
    C,A=idx(c['documents']),idx(a['documents']); S=idx(s['rows']); _,review=a10.exact_review(ledger_raw)
    require(set(C)==set(A) and len(C)==a['counts']['total']==COUNT and len(S)==SLALOM_COUNT,
            'A10 exact public registry/Slalom count differs')
    for key,row in C.items():
        p=row.get('public') or {}; u=A[key]; path=p.get('pdf')
        require(u.get('registry_sha256')==p.get('sha256') and u.get('sha256')==(p.get('sha256') if path else None)
            and u.get('pdf')==('/'+path if path else None),'A10 canonical/API identity differs')
    held=review[HELD]
    require(C[HELD]['public']['sha256']==A[HELD]['sha256']==held['old_sha256'] and
        frozenset(k for k,r in S.items() if r['document_id']==HELD)==HELD_SLALOM and
        all(S[k]['pdf']==held['path'] and S[k]['pdf_sha256']==held['old_sha256'] for k in HELD_SLALOM) and
        not any(r['document_id'] in set(review)-{HELD} for r in S.values()),'A10 held public Slalom scope differs')


def derive_plan(*,cap,ledger_raw,prior_row,public,manifest_raw,git_aliases,auth,target_revision,already_active=False):
    """Bind fresh raw D1 plus public/Git identity, never derive D1 from Git."""
    typed=cap[KIND]; require(typed==reviewed_inventory(ledger_raw) and contract.matches(contract.COMMIT,auth)
      and contract.matches(contract.COMMIT,target_revision) and target_revision!=PRIOR_REV,'A10 invalid transaction identity')
    raw_c,raw_s=inspect_d1(prior_row,fixed_prior_pointer())
    _,review=a10.exact_review(ledger_raw)
    require(sha(manifest_raw)==MANIFEST_SHA,'A10 retained manifest differs')
    retained=idx([d['canonical'] for d in load(manifest_raw)['documents']]);require(len(retained)==MANIFEST_COUNT and not set(retained)&set(review),
       'A10 touches retained Worker manifest')
    require(set(git_aliases)=={'data/documents-2026.json','web/data/documents-2026.json'} and
        git_aliases['data/documents-2026.json']==git_aliases['web/data/documents-2026.json'] and
        sha(git_aliases['data/documents-2026.json'])==GIT_CANONICAL_SHA,'A10 Git alias identity differs')
    git=idx(load(git_aliases['data/documents-2026.json'])['documents']);D=idx(raw_c['documents']);DS=idx(raw_s['rows'])
    require(set(git)==set(D) and len(D)==COUNT,'A10 raw/Git registry inventory differs')
    for k,r in review.items():
        d,g=D[k]['public'],git[k]['public']
        require(d['pdf']==r['path'] and d['sha256']==r['old_sha256'] and
            d.get('source_original_sha256')==r['source_original_sha256'] and {**d,'sha256':r['new_sha256']}==g,
            'A10 pre-existing Git/ D1 SHA divergence differs')
    held=review[HELD]
    require(frozenset(k for k,r in DS.items() if r['document_id']==HELD)==HELD_SLALOM and
       all(DS[k]['pdf']==held['path'] and DS[k]['pdf_sha256']==held['old_sha256'] for k in HELD_SLALOM) and
       not any(r['document_id'] in set(review)-{HELD} for r in DS.values()),'A10 raw held Slalom scope differs')
    new_raw_c=enc(target_registry(typed,raw_c)); old_raw_s=prior_row['slalom_json'].encode()
    target_snapshot=sha(new_raw_c+b'\0'+old_raw_s)
    require(target_snapshot!=PRIOR_SNAPSHOT,'A10 target snapshot is no-op')
    obs=public_reads(public); parsed={k:load(v) for k,v in obs.items()}
    target_pointer=dict(revision=target_revision,authorization_sha=auth,manifest_sha256=MANIFEST_SHA,snapshot_sha256=target_snapshot,document_count=COUNT)
    expected_release=dict(version=WORKER,runtime_revision=target_revision if already_active else PRIOR_REV,
        runtime_snapshot_sha256=target_snapshot if already_active else PRIOR_SNAPSHOT,scope='d1-authoritative')
    require(parsed['release']==expected_release and sha(obs['slalom'])==PUBLIC_SHA['slalom'],'A10 public release/Slalom anchor differs')
    if already_active:
        # Crash replay only: exact prior raw row still exists, reverse the
        # authorized cells in currently serving output, then verify the sealed
        # predecessor/target hashes. Never stage/switch on this branch.
        pc=target_registry(typed,parsed['canonical'],reverse=True); pa=target_registry(typed,parsed['api'],api=True,reverse=True)
        require(sha(enc(pc))==PUBLIC_SHA['canonical'] and sha(enc(pa))==PUBLIC_SHA['api'],'A10 successor does not reconstruct exact predecessor')
    else:
        require({k:sha(v) for k,v in obs.items()}==PUBLIC_SHA,'A10 current public predecessor bytes differ')
        pc,pa=parsed['canonical'],parsed['api']
    validate_public_pair(pc,pa,parsed['slalom'],ledger_raw)
    P=idx(pc['documents']);require(set(P)==set(D) and all(P[k]['public']==D[k]['public'] for k in review),
          'A10 raw/public prior row identity differs')
    nc=target_registry(typed,pc);na=target_registry(typed,pa,api=True)
    if already_active:require(parsed['canonical']==nc and parsed['api']==na,'A10 already-serving successor differs')
    require({'canonical':sha(enc(nc)),'api':sha(enc(na)),'slalom':sha(obs['slalom'])}==TARGET_PUBLIC_SHA,'A10 independently reviewed target projection differs')
    # Only hashes, IDs and counts are retained in the proof. Raw D1, raw
    # public registry and contextual report are never exported as artifacts.
    seal={'schema':KIND,'authorization_sha':auth,'source_sha':cap['source_sha'],'target_revision':target_revision,
          'prior_pointer':fixed_prior_pointer(),'target_pointer':target_pointer,'worker_version':WORKER,'runtime_module_sha256':MODULE_SHA,
          'manifest_sha256':MANIFEST_SHA,'git_registry_sha256':GIT_CANONICAL_SHA,'prior_receipt_run':PRIOR_RUN,
          'prior_receipt_sha256':PRIOR_RECEIPT_SHA,'d1_prior_receipt_run':D1_PRIOR_RUN,'d1_prior_receipt_sha256':D1_PRIOR_RECEIPT_SHA,
          'prior_public_hashes':PUBLIC_SHA,'target_public_hashes':{'canonical':sha(enc(nc)),'api':sha(enc(na)),'slalom':PUBLIC_SHA['slalom']},
          'document_count':COUNT,'canonical_sha_changes':20,'api_sha_changes':40,'slalom_sha_changes':0,
          'held_id':HELD,'held_slalom_rows':3,'worker_writes':0,'r2_writes':0,'pdf_writes':0,'git_tree_changes':0}
    return seal,new_raw_c,old_raw_s


def verify_readback(seal,observations,*,rollback=False):
    obs=public_reads(observations); p=seal['prior_pointer'] if rollback else seal['target_pointer']
    require(load(obs['release'])==dict(version=WORKER,runtime_revision=p['revision'],runtime_snapshot_sha256=p['snapshot_sha256'],scope='d1-authoritative'),
       'A10 live D1 release pointer differs')
    expected=seal['prior_public_hashes'] if rollback else seal['target_public_hashes']
    require(all(sha(obs[k])==expected[k] for k in ('canonical','api','slalom')), 'A10 exact live projection bytes differ')


def transition(*,seal,parts,guard,pointer,read_row,stage,switch,readback,rollback_readback,d1,inspect_row=None,trace=None):
    """Reuse existing D1 stage and pointer CAS. No Worker or R2 callback.

    Same exact authorized apply can reconcile an already active immutable row
    after interruption without restaging, revision changes or pointer writes.
    Foreign state never triggers mutation or rollback.
    """
    inspect_row=inspect_d1 if inspect_row is None else inspect_row
    trace=diagnostic if trace is None else trace
    old,new=seal['prior_pointer'],seal['target_pointer']; before=trace('transition_pointer',pointer); trace('transition_guard',guard)
    require(before in (old,new),'A10 foreign D1 pointer')
    prior=trace('transition_prior',read_row,old['revision']); trace('transition_prior',inspect_row,prior,old)
    staged=trace('transition_existing',read_row,new['revision'],allow_missing=True)
    def verify_stage(row):
        inspect_row(row,new)
        require(row['canonical_json'].encode()==parts['canonical'] and row['slalom_json'].encode()==parts['slalom'],
               'A10 staged exact D1 bytes differ')
    if before==new:
        verify_stage(staged); readback(); guard(); require(pointer()==new,'A10 no-op pointer moved')
        return 'already_live_noop'
    if staged is None:
        sql,snapshot=trace('stage_prepare',d1.recipient_stage_sql,parts,new['revision'],new['authorization_sha'],new['manifest_sha256'],old['revision'],old['snapshot_sha256'],new['document_count'])
        require(snapshot==new['snapshot_sha256'],'A10 derived stage hash differs')
        guard();require(pointer()==old,'A10 predecessor moved before stage')
        trace('stage_write',stage,sql); staged=trace('stage_readback',read_row,new['revision'])
    trace('stage_verify',verify_stage,staged); guard();require(pointer()==old,'A10 predecessor moved after stage')
    try:
        trace('pointer_cas',switch,d1.recipient_pointer_sql(old,new)); guard(); require(trace('pointer_verify',pointer)==new,'A10 CAS did not reach successor')
        trace('target_readback',readback); guard();require(pointer()==new,'A10 successor moved after readback')
        return 'switched'
    except Exception:
        guard(); current=pointer()
        require(current in (old,new),'A10 foreign state after switch; no rollback attempted')
        if current==new:
            trace('rollback_cas',switch,d1.recipient_pointer_sql(old,new,rollback=True));guard();require(trace('rollback_verify',pointer)==old,'A10 rollback CAS failed')
            trace('rollback_readback',rollback_readback);guard();require(pointer()==old,'A10 rollback pointer moved')
        raise


def positive(env,key):
    value=env.get(key,'');require(re.fullmatch(r'[1-9][0-9]*',value or ''),'A10 missing exact run/attempt identity');return int(value)

def check_env(env,phase):
    job={'verify':'verify-release','git':'create-public-revision','dryrun':'production','apply':'production','final':'final-readback'}[phase]
    require(env.get('GITHUB_ACTIONS')=='true' and env.get('GITHUB_REPOSITORY')==REPO and env.get('GITHUB_REF')=='refs/heads/main'
      and env.get('GITHUB_EVENT_NAME')=='workflow_dispatch' and env.get('GITHUB_JOB')==job and env.get('PUBLISH_OPERATION')==OPERATION
      and contract.matches(contract.COMMIT,env.get('AUTH_SHA')) and env.get('AUTH_SHA')==env.get('GITHUB_SHA'),
      'A10 requires protected exact-main manual Publisher phase')
    require((env.get('METADATA_PRIOR_RECEIPT') if phase=='verify' else env.get('PRIOR_RECEIPT_RUN') if phase!='final' else str(PRIOR_RUN))==str(PRIOR_RUN),
       'A10 exact prior receipt run differs')
    dry=env.get('RECIPIENT_DRY_RUN')=='true'; apply=env.get('RECIPIENT_APPLY')=='true'
    if phase!='final':
        require(dry!=apply and (phase!='dryrun' or dry) and (phase!='apply' or apply),'A10 exclusive dry-run/apply required')
    positive(env,'GITHUB_RUN_ID');positive(env,'GITHUB_RUN_ATTEMPT')
    return env['AUTH_SHA']


def exact_commit_delta(sync,base,head,paths):
    commit=sync.api('git/commits/'+head)
    require(commit.get('sha')==head and [p['sha'] for p in commit['parents']]==[base], 'A10 source/auth commit lineage differs')
    diff=sync.api('compare/'+base+'...'+head)
    require(diff.get('status')=='ahead' and diff.get('total_commits')==1 and len(diff['files'])==len(paths)
        and {f['filename'] for f in diff['files']}==set(paths) and all(f['status'] in ('added','modified') for f in diff['files']),
            'A10 source/auth commit changed unrelated paths')
    tree=sync.release_tree(head)
    require(all(tree.get(p,{}).get('mode')=='100644' and tree[p].get('type')=='blob' for p in paths),
           'A10 exact regular source/auth blobs required')
    return tree


def protected_authorization(sync,auth):
    require(sync.branch('main')==auth,'A10 authorization is not current protected main')
    raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth)
    source=contract.parse(raw).get('source_sha');require(contract.matches(contract.COMMIT,source),'A10 invalid source identity')
    exact_commit_delta(sync,source,auth,(sync.CAPSULE_PATH,sync.AUTH_PATH))
    src=sync.api('git/commits/'+source); parents=src['parents']; require(len(parents)==1,'A10 isolated source commit required')
    source_tree=exact_commit_delta(sync,parents[0]['sha'],source,(INVENTORY_PATH,))
    inventory=sync.git_blob(INVENTORY_PATH,source_tree)
    ledger=sync.raw(LEDGER_PATH,source)
    cap=verify_capsule(raw,auth_raw,ledger,inventory)
    require(sync.raw(LEDGER_PATH,auth)==ledger,'A10 protected ledger moved')
    return cap,raw,ledger


def exact_protected_run(sync,run_id,workflow,source,jobs):
    run=sync.run_checked(run_id,workflow)
    require(run.get('id')==run_id and run.get('head_sha')==source and run.get('run_attempt')==1
        and run.get('event')=='workflow_dispatch','A10 earlier proof run identity differs')
    result=sync.api(f'actions/runs/{run_id}/attempts/1/jobs?per_page=100')
    observed=result['jobs'];require(result.get('total_count')==len(observed)<=100 and len({j['name'] for j in observed})==len(observed),
         'A10 proof job enumeration differs')
    jmap={j['name']:j['conclusion'] for j in observed}
    require(all(jmap.get(k)==v for k,v in jobs.items()) and all(j['conclusion'] in ('success','skipped') for j in observed),
        'A10 earlier proof job failed or skipped')


def historical_evidence(sync,ledger):
    exact_protected_run(sync,OLD_PROOF_RUN,WORKFLOW,OLD_PROOF_SOURCE,
        {'verify-contract':'success','a10-readonly-review':'success','production':'skipped','create-public-revision':'skipped','final-readback':'skipped'})
    exact_protected_run(sync,MACHINE_RUN,AUDIT_WORKFLOW,OLD_PROOF_SOURCE,
        {'route':'success','a10-policy-readonly':'success','audit':'skipped','retained-editorial':'skipped'})
    proof=sync.trusted_artifact(OLD_PROOF_RUN,f'cannainsider-a10-readonly-{OLD_PROOF_RUN}-1','a10-readonly-proof.json')
    machine=sync.trusted_artifact(MACHINE_RUN,f'cannainsider-a10-machine-policy-{MACHINE_RUN}-1','a10-machine-policy.json')
    return verify_historical_evidence(ledger,proof,machine)


def protected_prior(sync):
    prior_raw=sync.receipt_for(PRIOR_RUN,evidence=True).raw; d1prior_raw=sync.receipt_for(D1_PRIOR_RUN,evidence=True).raw
    manifest=sync.prior_manifest_bytes(PRIOR_RUN,load(prior_raw),None)
    return validate_receipts(prior_raw,d1prior_raw,manifest),manifest


def git_aliases(sync,tree):
    paths=('data/documents-2026.json','web/data/documents-2026.json')
    require(all(tree.get(p,{}).get('mode')=='100644' and tree[p].get('type')=='blob' for p in paths),'A10 regular Git aliases required')
    return {p:sync.git_blob(p,tree) for p in paths}


def read_host_public(sync,read):
    bodies=sync.parallel_reads(lambda pair:read(*pair),[(h,p) for h in HOSTS for p in PATHS],workers=4)
    return {host:dict(zip(('release','canonical','api','slalom'),bodies[i*4:(i+1)*4])) for i,host in enumerate(HOSTS)}


def host_reader(sync):
    a=load_module("a10_readonly_activation",HERE/"activate-public-mirror.py")
    def read(host,path):
        require(host in HOSTS and path in PATHS,"A10 public GET outside exact allowlist")
        return a.read_public(host,path,WORKER)[0]
    return read


def verify_public_prior_or_target(sync,auth):
    obs=public_reads(read_host_public(sync,host_reader(sync))); r=load(obs['release'])
    if r.get('runtime_revision')==PRIOR_REV:
        require({k:sha(v) for k,v in obs.items()}==PUBLIC_SHA,'A10 current public predecessor differs')
        return False
    target=sync.direct_revision(auth)
    require(target and r==dict(version=WORKER,runtime_revision=target,runtime_snapshot_sha256=r['runtime_snapshot_sha256'],scope='d1-authoritative')
        and contract.matches(contract.SHA,r['runtime_snapshot_sha256']),'A10 foreign serving state')
    # Actual target identity and projections are checked against authenticated
    # dry-run proof + raw D1 in production; this is only Git/read-only gate.
    return True


def read_proof(sync,env,cap,raw,target):
    run,attempt,artifact=[positive(env,k) for k in ('PROOF_RUN','PROOF_ATTEMPT','PROOF_ARTIFACT')]
    auth=env['AUTH_SHA'];zip_sha=env.get('PROOF_ZIP_SHA');inner_sha=env.get('PROOF_INNER_SHA')
    require(all(contract.matches(contract.SHA,x) for x in (zip_sha,inner_sha)) and run!=positive(env,'GITHUB_RUN_ID'),
        'A10 missing separate protected dry-run proof')
    producer=sync.api(f'actions/runs/{run}/attempts/{attempt}')
    require(producer.get('id')==run and producer.get('run_attempt')==attempt and producer.get('path')==WORKFLOW
      and producer.get('status')=='completed' and producer.get('conclusion')=='success' and producer.get('event')=='workflow_dispatch'
      and producer.get('head_branch')=='main' and producer.get('head_sha')==auth
      and producer.get('head_repository',{}).get('full_name')==producer.get('repository',{}).get('full_name')==REPO,
      'A10 separate dry-run producer identity differs')
    jobs=sync.api(f'actions/runs/{run}/attempts/{attempt}/jobs?per_page=100')
    jmap={j['name']:j for j in jobs['jobs']}
    require(jobs['total_count']==len(jmap)==len(jobs['jobs']) and all(jmap.get(k,{}).get('conclusion')=='success'
        for k in ('verify-contract','verify-release','create-public-revision','production')) and
        jmap.get('final-readback',{}).get('conclusion')=='skipped' and
        any(s['name']=='Verify A10 same-Worker dry-run (no D1 writes)' and s['conclusion']=='success' for s in jmap['production']['steps']),
        'A10 dry-run did not execute protected read-only gate')
    listing=sync.api(f'actions/runs/{run}/artifacts?per_page=100'); items=[x for x in listing['artifacts'] if x['id']==artifact]
    require(listing['total_count']<=100 and len(items)==1,'A10 exact proof artifact missing')
    row=items[0];require(row['name']==f'cannainsider-a10-dry-run-{run}-{attempt}' and not row['expired'] and
        0<row['size_in_bytes']<=65536 and row['digest']=='sha256:'+zip_sha,'A10 dry-run artifact identity differs')
    zraw=sync.api(f'actions/artifacts/{artifact}/zip',raw=True)
    require(len(zraw)==row['size_in_bytes'] and sha(zraw)==zip_sha,'A10 dry-run proof ZIP bytes differ')
    with zipfile.ZipFile(io.BytesIO(zraw)) as z:
        require(z.namelist()==['proof.json'] and 0<z.getinfo('proof.json').file_size<=32768,'A10 dry-run proof ZIP shape differs')
        proof_raw=z.read('proof.json')
    require(sha(proof_raw)==inner_sha,'A10 dry-run inner proof differs')
    proof=load(proof_raw)
    require(set(proof)=={'status','run_id','run_attempt','capsule_sha256','plan','pdf_gets','production_authority'}
      and proof['status']=='a10_dry_run_verified' and proof['run_id']==run and proof['run_attempt']==attempt
      and proof['capsule_sha256']==sha(raw) and proof['production_authority'] is False and proof['pdf_gets']==40,
       'A10 dry-run proof identity differs')
    p=proof['plan'];require(p['schema']==KIND and p['authorization_sha']==auth and p['source_sha']==cap['source_sha']
        and p['target_revision']==target and p['prior_pointer']==fixed_prior_pointer() and p['worker_version']==WORKER
        and p['runtime_module_sha256']==MODULE_SHA and p['manifest_sha256']==MANIFEST_SHA
        and p['prior_public_hashes']==PUBLIC_SHA and p['target_public_hashes']==TARGET_PUBLIC_SHA
        and p['canonical_sha_changes']==20 and p['api_sha_changes']==40 and p['slalom_sha_changes']==0
        and p['document_count']==COUNT and p['held_id']==HELD and p['held_slalom_rows']==3
        and p['worker_writes']==p['r2_writes']==p['pdf_writes']==p['git_tree_changes']==0
        and p['target_pointer']=={'revision':target,'authorization_sha':auth,'manifest_sha256':MANIFEST_SHA,
            'snapshot_sha256':p['target_pointer']['snapshot_sha256'],'document_count':COUNT}
        and contract.matches(contract.SHA,p['target_pointer']['snapshot_sha256'])
        and p['target_pointer']['snapshot_sha256']!=PRIOR_SNAPSHOT,
        'A10 dry-run plan detached from exact predecessor/auth')
    return proof


def verify_pdf_observations(sync,cap,read):
    rows=cap[KIND]['corrections']
    def one(pair):
        host,r=pair;raw=read(host,r['pdf'])
        require(raw.startswith(b'%PDF-') and sha(raw)==r['successor_sha256'],'A10 exact public PDF differs')
        return True
    result=sync.parallel_reads(one,[(h,r) for h in HOSTS for r in rows],workers=4)
    require(len(result)==40 and all(result),'A10 public PDF readback coverage differs')
    return 40


def save_private(path,raw):
    require(not path.exists() and not path.is_symlink(),'A10 runner output already exists')
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as stream:stream.write(raw)


def verify_git_revision(sync,auth,target,tree):
    require(sync.api('git/commits/'+target)['tree']['sha']==sync.api('git/commits/'+PRIOR_REV)['tree']['sha'],
        'A10 immutable revision must have literally the same Git tree')
    sync.verify_direct_revision(auth,target,PRIOR_REV,tree,{})


def protected_git_phase(sync,env,phase):
    auth=check_env(env,phase); cap,raw,ledger=protected_authorization(sync,auth)
    historical_evidence(sync,ledger);protected_prior(sync)
    tree=sync.release_tree(PRIOR_REV);aliases=git_aliases(sync,tree)
    require(aliases['data/documents-2026.json']==aliases['web/data/documents-2026.json'] and
            sha(aliases['data/documents-2026.json'])==GIT_CANONICAL_SHA,'A10 exact immutable Git registry differs')
    already=verify_public_prior_or_target(sync,auth)
    dry=env.get('RECIPIENT_DRY_RUN')=='true';target=sync.direct_revision(auth)
    if dry:require(not already and all(not env.get(k) for k in ('PROOF_RUN','PROOF_ATTEMPT','PROOF_ARTIFACT','PROOF_ZIP_SHA','PROOF_INNER_SHA')),
                   'A10 dry-run cannot reuse an apply proof or already-live state')
    else:
        require(contract.matches(contract.COMMIT,target),'A10 protected dry-run revision missing')
        verify_git_revision(sync,auth,target,tree);proof=read_proof(sync,env,cap,raw,target)
        if already:verify_readback(proof['plan'],read_host_public(sync,host_reader(sync)))
    if phase=='verify':
        result={'status':OPERATION,'prior_receipt_run':PRIOR_RUN}
        if not dry:result.update(proven_revision=target,proven_context_sha256=sha(stable(proof['plan'])))
        return result
    if dry:
        def guard():
            require(sync.branch("main")==auth,"A10 auth moved before same-tree revision")
            for h in HOSTS:
                b,v=sync.read_host_raw(h,"/api/release")
                require(v==WORKER and sha(b)==PUBLIC_SHA["release"],"A10 prior moved before same-tree revision")
        # Same immutable tree, only a new provenance commit/tag for the real
        # target D1 revision. No registry/PDF/source marker or Worker change.
        target=sync.write_exact_public_revision(auth,PRIOR_REV,tree,{}, {}, guard,
             verify=lambda t:verify_git_revision(sync,auth,t,tree),same_tree=True)
    else:require(target==env.get('PROVEN_RECIPIENT_REVISION'),'A10 target differs from verified release output')
    verify_git_revision(sync,auth,target,tree)
    return {'status':'revision_ready','release_mode':OPERATION,'target_sha':target}


def protected_production_phase(sync,env,phase):
    auth=check_env(env,phase);cap,raw,ledger=diagnostic('authorize',protected_authorization,sync,auth)
    diagnostic('historical',historical_evidence,sync,ledger);prior,manifest=diagnostic('predecessor',protected_prior,sync)
    target=env.get('PUBLIC_SHA');require(contract.matches(contract.COMMIT,target) and target==sync.direct_revision(auth),
                                     'A10 immutable target revision differs')
    tree=sync.release_tree(PRIOR_REV);diagnostic('target_git',verify_git_revision,sync,auth,target,tree);aliases=git_aliases(sync,tree)
    proof=None
    if phase=='apply':
        proof=diagnostic('sealed_proof',read_proof,sync,env,cap,raw,target)
        require(target==env.get('PROVEN_RECIPIENT_REVISION') and sha(stable(proof['plan']))==env.get('PROVEN_RECIPIENT_CONTEXT'),
            'A10 production dry-run binding differs')
    a=load_module('a10_activation',HERE/'activate-public-mirror.py')
    d1=load_module('a10_d1',HERE/'d1-runtime-state.py')
    config=ROOT/'cannainsider3/wrangler.production.json'; wrangler=Path(env['RUNNER_TEMP'])/'wrangler/node_modules/wrangler/bin/wrangler.js'
    args=argparse.Namespace(config=config,checkout=ROOT,wrangler=wrangler)
    def git_guard():sync.direct_guard(auth,target)
    cfg,_,active,latest,details,_fixed_read,account,token=a.recipient_provider_inputs(args,git_guard)
    db=cfg['d1_databases'][0]['database_id'];d1_token=env['CLOUDFLARE_D1_API_TOKEN']
    zone=env.get('CANNAINSIDER_ZONE_ID');require(re.fullmatch(r'[a-f0-9]{32}',zone or ''),'A10 exact provider route zone required')
    expected_bindings=a.load(ROOT/'cannainsider3/production-bindings.json')
    prefix='/accounts/'+account+'/workers/workers/'+env['CANNAINSIDER_WORKER_ID']
    def guard():
        git_guard();require(active()==latest()==WORKER,'A10 active/latest Worker moved')
    def verify_provider():
        guard();require(a.verify_provider_worker_module(details(WORKER),WORKER,MODULE_SHA)==MODULE_SHA,
                        'A10 same Worker module differs')
        actual,bindings=a.sanitize_live_config(a.cf_read(account,token,prefix),a.cf_read(account,token,prefix+'/versions/'+WORKER),
                a.cf_read(account,token,'/zones/'+zone+'/workers/routes'),WORKER)
        require(actual==cfg,'A10 same Worker configuration differs');contract.verify_bindings(expected_bindings,bindings);guard()
    def query_pointer():
        rows=a.cf_d1_query(account,d1_token,db,D1_READ)
        require(isinstance(rows,list) and len(rows)==1 and set(rows[0])==D1_FIELDS,'A10 fixed active D1 row unavailable')
        return rows[0]
    def fixed_query(sql):
        require(sql in (D1_POINTER_READ,FAILED_494_CHUNKS_READ),'A10 observation query not fixed')
        return a.cf_d1_query(account,d1_token,db,sql)
    def pointer():
        return read_pointer_identity(fixed_query)
    def read_row(revision,*,allow_missing=False):
        require(revision in (PRIOR_REV,target),'A10 D1 read outside fixed prior/target')
        return a.recipient_read_d1_release(account,d1_token,db,revision,allow_missing=allow_missing)
    def read(host,path):
        require(host in HOSTS and (path in PATHS or path in {r['pdf'] for r in cap[KIND]['corrections']}), 'A10 GET outside exact scope')
        return a.read_public(host,path,WORKER)[0]
    diagnostic('provider_initial',verify_provider);active_row=diagnostic('active_capture',query_pointer);active_pointer={k:active_row[k] for k in POINTER_FIELDS}
    already_active=active_pointer.get('revision')==target
    require((already_active and phase=='apply') or active_pointer==fixed_prior_pointer(),'A10 D1 pointer not exact prior/target')
    old_row=diagnostic('transition_prior',read_row,PRIOR_REV) if already_active else active_row
    obs=diagnostic('public_capture',read_host_public,sync,read)
    seal,raw_c,raw_s=diagnostic('derive',derive_plan,cap=cap,ledger_raw=ledger,prior_row=old_row,public=obs,manifest_raw=manifest,
                          git_aliases=aliases,auth=auth,target_revision=target,already_active=already_active)
    diagnostic('capture_stable',require,query_pointer()==active_row,'A10 D1 pointer moved during capture');guard()
    diagnostic('pointer_crosscheck',require,pointer()==active_pointer,'A10 fixed five-column pointer differs from authenticated row')
    if phase=='dryrun':
        require(target!=FAILED_494_TARGET,'A10 old failed revision is not a fresh authorization target')
        diagnostic('failed_target_observe',observe_failed_494,sync,fixed_query,
            lambda revision,**kw:a.recipient_read_d1_release(account,d1_token,db,revision,**kw),active_pointer)
        pdf_gets=diagnostic('dryrun_pdf_readback',verify_pdf_observations,sync,cap,read);verify_provider();require(query_pointer()==active_row,'A10 D1 changed during dry-run')
        verify_readback(seal,read_host_public(sync,read),rollback=True)
        result={'status':'a10_dry_run_verified','run_id':positive(env,'GITHUB_RUN_ID'),'run_attempt':positive(env,'GITHUB_RUN_ATTEMPT'),
            'capsule_sha256':sha(raw),'plan':seal,'pdf_gets':pdf_gets,'production_authority':False}
        p=Path(env['RUNNER_TEMP'])/'a10-dry-run';p.mkdir(mode=0o700,exist_ok=False)
        save_private(p/'proof.json',enc(result)+b'\n');return {'status':result['status'],'canonical_sha_changes':20,'proof_sha256':sha((p/'proof.json').read_bytes())}
    # Apply reuses exact historical provenance and separately authorized dry-
    # run; no new candidate can be constructed from a different predecessor.
    diagnostic('sealed_plan_match',require,proof['plan']==seal,'A10 freshly derived active context differs from sealed dry-run')
    parts={'canonical':raw_c,'slalom':raw_s}
    def stage(sql):
        require(phase=='apply','A10 writer outside apply');guard()
        p=Path(env['RUNNER_TEMP'])/'a10-stage.sql';save_private(p,sql.encode())
        try:
            # Exact existing D1 writer; only the dedicated D1 credential and
            # fixed, checked D1 config. Never log SQL or provider output.
            config_d1=ROOT/'cannainsider3/wrangler.d1.json'
            dcfg=a.load(config_d1)
            require(dcfg['d1_databases']==cfg['d1_databases'],'A10 D1 stage database binding differs')
            write_env=env.copy();write_env['CLOUDFLARE_API_TOKEN']=d1_token
            result=subprocess.run(['node',str(wrangler),'d1','execute','DB','--remote','--config',str(config_d1),
                '--yes','--file',str(p)],cwd=ROOT,env=write_env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=360)
            require(result.returncode==0,'A10 immutable D1 stage failed')
        finally:p.unlink(missing_ok=True)
    def switch(sql):
        require(phase=='apply' and sql in (d1.recipient_pointer_sql(seal['prior_pointer'],seal['target_pointer']),
            d1.recipient_pointer_sql(seal['prior_pointer'],seal['target_pointer'],rollback=True)), 'A10 pointer write outside exact CAS')
        a.cf_d1_query(account,d1_token,db,sql)
    def readback():
        verify_provider();verify_readback(seal,read_host_public(sync,read))
        verify_pdf_observations(sync,cap,read);verify_provider()
    def rollback():
        verify_provider();verify_readback(seal,read_host_public(sync,read),rollback=True)
    # The previously successful dry-run artifact is the durable pre-switch
    # proof; the immutable Git ref + raw D1 prior/target rows provide recovery.
    # Never download private policy inputs or touch Worker/R2 here.
    result=transition(seal=seal,parts=parts,guard=guard,pointer=pointer,read_row=read_row,stage=stage,switch=switch,
                readback=readback,rollback_readback=rollback,d1=d1)
    diagnostic('final_provider',verify_provider)
    receipt={'status':'live_readback_verified','mode':OPERATION,'runtime_version':WORKER,'runtime_revision':target,
          'runtime_module_sha256':MODULE_SHA,'runtime_snapshot_sha256':seal['target_pointer']['snapshot_sha256'],
          'registry_sha256':seal['target_public_hashes']['api'],'canonical_sha256':seal['target_public_hashes']['canonical'],
          'slalom_sha256':seal['target_public_hashes']['slalom'],'authorization_sha':auth,'source_sha':cap['source_sha'],
          'capsule_sha256':sha(raw),'baseline_sha':PRIOR_REV,'target_sha':target,'manifest_sha256':MANIFEST_SHA,
          'code_commit':prior['code_commit'],'editorial_overlay':prior['editorial_overlay'],
          'verified_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'changed_metadata_records':20,
          'changed_documents':0,'downloaded_pdfs':0,'verified_existing_public_pdf_gets':40,'r2_writes':0,'worker_writes':0,'pdf_writes':0,
          'idempotent_noop':result=='already_live_noop','held_id':HELD,
          'dry_run':{'run':positive(env,'PROOF_RUN'),'attempt':positive(env,'PROOF_ATTEMPT'),'artifact':positive(env,'PROOF_ARTIFACT'),
              'zip_sha256':env['PROOF_ZIP_SHA'],'inner_sha256':env['PROOF_INNER_SHA']},
          'hosts':[{'host':h,'registry_count':COUNT,'verified_documents':0} for h in HOSTS]}
    for dest,data in (('staged/legacy-public-mirror.json',manifest),('final/receipt.json',enc(receipt)+b'\n')):
        p=Path(env['RUNNER_TEMP'])/dest;p.parent.mkdir(mode=0o700,exist_ok=False);save_private(p,data)
    return {'status':receipt['status'],'mode':OPERATION,'target_sha':target,'idempotent_noop':receipt['idempotent_noop']}


def verify_final_scope(receipt,manifest_raw,cap,raw):
    require(receipt.get('status')=='live_readback_verified' and receipt.get('mode')==OPERATION
        and receipt.get('runtime_version')==cap['prior_worker_version']==WORKER and receipt.get('runtime_module_sha256')==MODULE_SHA
        and receipt.get('baseline_sha')==cap['prior_release_sha']==PRIOR_REV and receipt.get('target_sha')==receipt.get('runtime_revision')!=PRIOR_REV
        and receipt.get('source_sha')==cap['source_sha'] and receipt.get('manifest_sha256')==sha(manifest_raw)==MANIFEST_SHA
        and receipt.get('capsule_sha256')==sha(raw) and receipt.get('changed_metadata_records')==20 and receipt.get('held_id')==HELD
        and receipt.get('changed_documents')==receipt.get('downloaded_pdfs')==receipt.get('worker_writes')==receipt.get('pdf_writes')==receipt.get('r2_writes')==0
        and receipt.get('verified_existing_public_pdf_gets')==40 and type(receipt.get('idempotent_noop')) is bool
        and all(contract.matches(contract.SHA,receipt.get(k)) for k in ('runtime_snapshot_sha256','registry_sha256','canonical_sha256','slalom_sha256'))
        and receipt['slalom_sha256']==TARGET_PUBLIC_SHA['slalom'] and receipt['canonical_sha256']==TARGET_PUBLIC_SHA['canonical']
        and receipt['registry_sha256']==TARGET_PUBLIC_SHA['api'] and [h['host'] for h in receipt.get('hosts',[])]==list(HOSTS)
        and all(h['registry_count']==COUNT for h in receipt['hosts']),'A10 production receipt scope differs')


def verify_persisted_receipt(sync,run_id,receipt,manifest_raw):
    """Existing receipt_for calls this narrower branch for subsequent releases."""
    auth=receipt['authorization_sha'];raw=sync.raw(sync.CAPSULE_PATH,auth);auth_raw=sync.raw(sync.AUTH_PATH,auth)
    c=contract.parse(raw);ledger=sync.raw(LEDGER_PATH,c['source_sha']);inventory=sync.raw(INVENTORY_PATH,c['source_sha'])
    cap=verify_capsule(raw,auth_raw,ledger,inventory);verify_final_scope(receipt,manifest_raw,cap,raw)
    run=sync.run_checked(run_id,WORKFLOW)
    require(run.get('head_sha')==auth and run.get('event')=='workflow_dispatch','A10 receipt producer differs')
    jobs=sync.api(f'actions/runs/{run_id}/attempts/{run["run_attempt"]}/jobs?per_page=100')
    m={j['name']:j for j in jobs['jobs']}
    require(jobs['total_count']==len(m)==len(jobs['jobs']) and all(m.get(k,{}).get('conclusion')=='success' for k in
        ('verify-contract','verify-release','create-public-revision','production','final-readback')) and
         any(s['name']=='Apply exact A10 D1 same-Worker CAS' and s['conclusion']=='success' for s in m['production']['steps']),
        'A10 receipt is not a successful actual protected apply and final readback')
    target=receipt['target_sha'];commit=sync.api('git/commits/'+target)
    require([p['sha'] for p in commit['parents']]==[PRIOR_REV] and commit['message']=='CannaInsider exact public capsule '+auth
        and commit['tree']['sha']==sync.api('git/commits/'+PRIOR_REV)['tree']['sha'] and sync.direct_revision(auth)==target,
        'A10 receipt immutable same-tree provenance differs')
    p=receipt['dry_run'];require(set(p)=={'run','attempt','artifact','zip_sha256','inner_sha256'},'A10 detached receipt dry-run identity')
    env={'AUTH_SHA':auth,'GITHUB_RUN_ID':str(run_id),'PROOF_RUN':str(p['run']),'PROOF_ATTEMPT':str(p['attempt']),
         'PROOF_ARTIFACT':str(p['artifact']),'PROOF_ZIP_SHA':p['zip_sha256'],'PROOF_INNER_SHA':p['inner_sha256']}
    proof=read_proof(sync,env,cap,raw,target);seal=proof['plan']
    require(receipt['runtime_snapshot_sha256']==seal['target_pointer']['snapshot_sha256']
       and receipt['registry_sha256']==seal['target_public_hashes']['api'] and receipt['canonical_sha256']==seal['target_public_hashes']['canonical']
       and receipt['slalom_sha256']==seal['target_public_hashes']['slalom'],'A10 receipt differs from sealed dry-run')
    return True


def final_phase(sync,env):
    auth=check_env(env,'final');cap,raw,_=protected_authorization(sync,auth)
    run=positive(env,'GITHUB_RUN_ID');receipt=load(sync.trusted_artifact(run,'cannainsider-production-receipt','receipt.json'))
    manifest=sync.trusted_artifact(run,'cannainsider-public-mirror-manifest','legacy-public-mirror.json',8*1024*1024)
    verify_final_scope(receipt,manifest,cap,raw); target=env['PUBLIC_SHA']
    require(target==receipt['target_sha'] and receipt['authorization_sha']==auth,'A10 final receipt detached')
    verify_git_revision(sync,auth,target,sync.release_tree(PRIOR_REV))
    p=receipt['dry_run']; proof_env={**env,'PROOF_RUN':str(p['run']),'PROOF_ATTEMPT':str(p['attempt']),'PROOF_ARTIFACT':str(p['artifact']),
        'PROOF_ZIP_SHA':p['zip_sha256'],'PROOF_INNER_SHA':p['inner_sha256']}
    proof=read_proof(sync,proof_env,cap,raw,target);seal=proof['plan']
    require(receipt['runtime_snapshot_sha256']==seal['target_pointer']['snapshot_sha256'] and
            receipt['registry_sha256']==seal['target_public_hashes']['api'] and receipt['canonical_sha256']==seal['target_public_hashes']['canonical'] and
            receipt['slalom_sha256']==seal['target_public_hashes']['slalom'],'A10 final receipt differs from dry-run')
    verify_readback(seal,read_host_public(sync,host_reader(sync)));sync.direct_guard(auth,target)
    return {'status':'live_readback_verified','target_sha':target,'same_worker':True}


def main():
    p=argparse.ArgumentParser();p.add_argument('--phase',required=True,choices=('verify','git','dryrun','apply','final'));phase=p.parse_args().phase
    # Exact same-Worker apply was independently proven unable to serve the
    # corrected projection (old transport SHA guard). Preserve historical
    # verification/read-only and rollback primitives, never dispatch this
    # failed route again. The new typed Worker successor needs new approval.
    require(phase!='apply','legacy same-Worker A10 apply permanently held; use exact new reviewed Worker capsule')
    sync=load_module('a10_sync',HERE/'sync-public-mirrors.py');env=os.environ
    if phase in ('verify','git'):result=protected_git_phase(sync,env,phase)
    elif phase=='final':result=final_phase(sync,env)
    else:result=protected_production_phase(sync,env,phase)
    print(json.dumps(result,separators=(',',':')))

if __name__=='__main__':
    try:main()
    except Exception:
        # Never output provider bodies, raw SQL, private D1 rows or arbitrary
        # exception values. A failed gate is a HOLD for the exact run.
        print('A10 protected transaction failed closed; inspect sealed phase identities.',file=sys.stderr)
        raise SystemExit(1) from None
