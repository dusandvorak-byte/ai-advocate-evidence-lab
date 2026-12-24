"""Exact public A10 transport overlay and successor Worker authorization contract.

No provider access; does not authorize or mutate production. The old same-
Worker lane cannot serve the corrected registry, so this distinct capsule
must be newly approved, independently built and validated by the existing
Publisher protected Worker/D1 transaction.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
MARKER='a10_transport_reconciliation_v1'
MODE='a10_metadata_worker_v1'
KIND='public_copy_sha_reconciliation_worker_20_v1'
INVENTORY_PATH='.release/cannainsider-source/a10-worker-ready20.json'
HISTORICAL_483_MANIFEST_SHA='bbc934e756f04aac7f78abf34c63d8d7ad3fb39d89fc0de5a9b8b1a808688ed9'
PRIOR_RUN=51601265313
PRIOR_AUTH='3db4a39c71eaf236bb37cbe88826221d173ee138'
PRIOR_RECEIPT_SHA='8ba9e06ee1e9608cdc591fc2e9add56be93107a806560e5f8ffad6e84ff374df'
D1_PRIOR_RUN=PRIOR_RUN
D1_PRIOR_AUTH=PRIOR_AUTH
D1_PRIOR_RECEIPT_SHA=PRIOR_RECEIPT_SHA
PRIOR_REV='0f6df0bd78d468e6234aa08719abab57fb7cd2be'
WORKER='f5571fe9-5548-4a9b-97e5-792e463fd4ce'
MODULE_SHA='0881a974cd2281eb50f5d3b7775e5d3ce09402cfbbf367af1fbcf90391daa403'
PRIOR_SNAPSHOT='f54938d8f253154b52f4916a42d3f8d7baf253bf8933813975966cbf397fe324'
PRIOR_MANIFEST_SHA='a58c9cfa0ec09c85f432ce78d6281ccea05c78b1be4594372ac353a4921a9192'
MANIFEST_SHA=PRIOR_MANIFEST_SHA
GIT_CANONICAL_SHA='3bd86d9fb1d7ff52ecac7025e08f2fc01708a8368e3c706b5d31b618e70f1c73'
PUBLIC_SHA={'release':'837d6c51202a0bc759f9aac4a65a19fb82fcceb8be291ab5f7cc0131256bb38b',
    'canonical':'7919d0270e074e122f64a559ef8e5543f8264dce4ed70277ee669558e84a7067',
    'api':'1be93d62485db7880c55e1286f2e5b6bc7b8d7c8832b122c8a9dc459f2f53418',
    'slalom':'498bd8de6ad54b651f4ba6461952b548870b086251e370cefc402f922932e1a8'}
TARGET_PUBLIC_SHA={'canonical':'cac91725ee8b98b4107fa261d490d917dd10820578186d80e4549b348b93425c',
    'api':'386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed',
    'slalom':PUBLIC_SHA['slalom']}
COUNT=498
MANIFEST_COUNT=105
SLALOM_COUNT=349
REVIEW_SHA='7eb3079185e45da17412d24b434e709ed30544a7fb3283d281ac76dd2482dd17'
SCOPE_SHA='8677b60f58f156b471fe662d1d4f860401c6eb381a61a8a5af2f36f1e62c166d'
OLD_REGISTRY_BLOB='62b8a789d6e8c6440deb706fa65b705fad2a43c7'
TRANSPORT_MODULE_SHA='745d027da5c98d4f0fd05d893645c6f99679c7e102e767e3cf0f46c7a6e9336f'
MODULE_PATH='cannainsider3/runtime-a10-transport-reconciliation.mjs'
TEST_PATH='cannainsider3/runtime-a10-transport-reconciliation.test.mjs'
TEST_SHA='ebd6a28fda2b75e5882a4cdf40c4396c67e9cd507e65eae5e4c7eb363e3d305a'
BASE_CODE_COMMIT='0cc6a6b56df70d70a0f21c39a02911bedf6917fd'
OLD_PRIOR_BUILDER=PRIOR_AUTH
TARGET_SNAPSHOT='9fca8c905efe384cecbd2d03995da6f7a14526f5f357600b03449748bca6ede3'

def req(ok,message):
    if not ok:raise ValueError(message)

def sha(b):return hashlib.sha256(b).hexdigest()
def stable(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def blob(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def unique(pairs):
    result={}
    for k,v in pairs:
        req(k not in result,'duplicate A10 manifest key');result[k]=v
    return result
def load(raw):return json.loads(raw,object_pairs_hook=unique)
def exact_sha(s,n=64):return isinstance(s,str) and re.fullmatch('[a-f0-9]{'+str(n)+'}',s) is not None

def a10_module():
    spec=importlib.util.spec_from_file_location('a10_reviewed_inventory',HERE/'a10-same-worker-transaction.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def current_anchor():
    # Fixed, exact authenticated #504 successor of #483. The historical
    # read-only inventory and machine proof remain unchanged, not runtime
    # authority. Never derive any of these pins from a mutable live registry.
    return dict(PRIOR_RUN=PRIOR_RUN,PRIOR_AUTH=PRIOR_AUTH,PRIOR_RECEIPT_SHA=PRIOR_RECEIPT_SHA,
        D1_PRIOR_RUN=D1_PRIOR_RUN,D1_PRIOR_AUTH=D1_PRIOR_AUTH,D1_PRIOR_RECEIPT_SHA=D1_PRIOR_RECEIPT_SHA,
        PRIOR_REV=PRIOR_REV,WORKER=WORKER,MODULE_SHA=MODULE_SHA,PRIOR_SNAPSHOT=PRIOR_SNAPSHOT,
        MANIFEST_SHA=MANIFEST_SHA,GIT_CANONICAL_SHA=GIT_CANONICAL_SHA,PUBLIC_SHA=dict(PUBLIC_SHA),
        TARGET_PUBLIC_SHA=dict(TARGET_PUBLIC_SHA),COUNT=COUNT,MANIFEST_COUNT=MANIFEST_COUNT,SLALOM_COUNT=SLALOM_COUNT,
        TARGET_SNAPSHOT=TARGET_SNAPSHOT)

def planner_module():
    # New isolated module object, never mutate shared original historical
    # worker constants. Reuse its exact PURE planner for current 498 anchors;
    # do not invoke its old protected same-Worker write path.
    module=a10_module()
    for key,value in current_anchor().items():
        if key!="TARGET_SNAPSHOT":setattr(module,key,value)
    return module

def fixed_prior_pointer():
    return planner_module().fixed_prior_pointer()

def inspect_d1(row,expected):
    return planner_module().inspect_d1(row,expected)

def target_registry(reviewed,prior,*,api=False,reverse=False):
    return planner_module().target_registry(reviewed,prior,api=api,reverse=reverse)

def derive_plan(**kwargs):
    # Reuse the exact old immutable review inventory + identity gates,
    # but current anchor is now the independently verified #504 receipt.
    seal,canonical,slalom=planner_module().derive_plan(**kwargs)
    req(seal['target_pointer']['snapshot_sha256']==TARGET_SNAPSHOT,
        'A10 #504 freshly observed raw target snapshot differs')
    seal['target_pointer']['manifest_sha256']=sha(successor_manifest(kwargs['manifest_raw']))
    return seal,canonical,slalom

def protected_prior(sync):
    # D1 pointer and Worker are both owned by the exact same #504 receipt.
    # No duplicate receipt download; full prior identity remains verified.
    raw=sync.receipt_for(PRIOR_RUN,evidence=True).raw
    manifest=sync.prior_manifest_bytes(PRIOR_RUN,load(raw),None)
    prior=planner_module().validate_receipts(raw,raw,manifest)
    req(prior.get('changed_documents')==6 and prior.get('code_commit')==BASE_CODE_COMMIT,
        'A10 #504 prior publication scope differs')
    return prior,manifest

def verify_git_revision(sync,auth,target,tree):
    return planner_module().verify_git_revision(sync,auth,target,tree)

def marker():
    return dict(schema_version=1,review_ledger_sha256=REVIEW_SHA,transport_scope_sha256=SCOPE_SHA,correction_count=20)

def verify_manifest(manifest):
    req(isinstance(manifest,dict),'A10 manifest not object')
    if MARKER not in manifest:return False
    value=manifest[MARKER]
    req(isinstance(value,dict) and type(value.get('schema_version')) is int
        and type(value.get('correction_count')) is int and value==marker(),'A10 transport marker differs')
    return True

def successor_manifest(prior_raw):
    # Pin exact original manifest bytes and append only one unique root key.
    # Preserve the old bytes, including formatting, up to final delimiter.
    req(sha(prior_raw)==PRIOR_MANIFEST_SHA and prior_raw.endswith(b'\n}\n'),'A10 prior manifest bytes differ')
    prior=load(prior_raw)
    req(not verify_manifest(prior) and isinstance(prior.get('documents'),list) and len(prior['documents'])==MANIFEST_COUNT,
        'A10 previously verified manifest inventory differs')
    members=json.dumps({MARKER:marker()},ensure_ascii=False,indent=2).encode()[2:-2]
    result=prior_raw[:-3]+b',\n'+members+b'\n}\n'
    req(load(result)=={**prior,MARKER:marker()} and verify_manifest(load(result)),'A10 marker changed unrelated manifest fields')
    return result

def verify_successor_manifest(prior_raw,target_raw):
    req(successor_manifest(prior_raw)==target_raw,'A10 exact one-key successor manifest differs')
    return True

def review_basis(ledger_raw,prior_manifest_raw,runtime_builder_sha):
    a=a10_module();inventory=a.reviewed_inventory(ledger_raw)
    req(sha(prior_manifest_raw)==PRIOR_MANIFEST_SHA,'A10 #504 exact prior manifest required')
    req(sha(ledger_raw)==REVIEW_SHA and sha(stable(inventory['corrections']))==SCOPE_SHA
        and exact_sha(runtime_builder_sha,40),'A10 exact review/builder proof differs')
    return {'reviewed_a10':inventory,'prior_manifest_sha256':PRIOR_MANIFEST_SHA,
        'target_manifest_sha256':sha(successor_manifest(prior_manifest_raw)),
        'transport_marker':marker(),'runtime_builder_sha':runtime_builder_sha,
        'prior_receipt_run':PRIOR_RUN,'prior_receipt_sha256':PRIOR_RECEIPT_SHA,
        'prior_snapshot_sha256':PRIOR_SNAPSHOT,'target_snapshot_sha256':TARGET_SNAPSHOT,
        'prior_module_sha256':MODULE_SHA,'prior_builder_sha':OLD_PRIOR_BUILDER,'base_code_commit':BASE_CODE_COMMIT}

def reviewed_scope(ledger_raw,prior_manifest_raw,runtime_builder_sha,protected_review_raw):
    a=a10_module();basis=review_basis(ledger_raw,prior_manifest_raw,runtime_builder_sha)
    proof=load(protected_review_raw)
    expected={'status':'a10_worker_review_verified','runtime_builder_sha':runtime_builder_sha,
        'prior_manifest_sha256':PRIOR_MANIFEST_SHA,'target_manifest_sha256':basis['target_manifest_sha256'],
        'prior_worker_version':WORKER,'prior_runtime_module_sha256':MODULE_SHA,
        'prior_snapshot_sha256':PRIOR_SNAPSHOT,'target_snapshot_sha256':TARGET_SNAPSHOT,
        'canonical_sha256':TARGET_PUBLIC_SHA['canonical'],'registry_sha256':TARGET_PUBLIC_SHA['api'],
        'slalom_sha256':TARGET_PUBLIC_SHA['slalom'],'verified_existing_public_pdf_gets':40,
        'production_authority':False,'worker_writes':0,'r2_writes':0,'pdf_writes':0}
    dynamic={'run_id','run_attempt','prior_overlay_sha256','target_runtime_module_sha256'}
    req(set(proof)==set(expected)|dynamic and all(proof[k]==v and type(proof[k]) is type(v) for k,v in expected.items())
        and all(type(proof[k]) is int and proof[k]>0 for k in ('run_id','run_attempt'))
        and all(exact_sha(proof[k]) for k in ('prior_overlay_sha256','target_runtime_module_sha256'))
        and proof['target_runtime_module_sha256']!=MODULE_SHA,'A10 protected Worker review proof differs')
    return {**basis,'prior_overlay_sha256':proof['prior_overlay_sha256'],
            'target_runtime_module_sha256':proof['target_runtime_module_sha256'],
            'protected_review_run':proof['run_id'],'protected_review_sha256':sha(protected_review_raw)}

def verify_capsule(raw,auth_raw,ledger_raw,inventory_raw,prior_manifest_raw,runtime_builder_sha,protected_review_raw):
    a=a10_module();cap=load(raw);auth=load(auth_raw)
    req(set(cap)=={'schema_version','source_sha','prior_release_sha','prior_worker_version','documents',KIND}
        and type(cap['schema_version']) is int and cap['schema_version']==1 and exact_sha(cap['source_sha'],40)
        and cap['prior_release_sha']==PRIOR_REV and cap['prior_worker_version']==WORKER and cap['documents']==[],
        'A10 exact successor Worker capsule scope differs')
    req(set(auth)=={'schema_version','authorization_scope','authorized','authorized_target_sha','capsule_sha256'}
        and type(auth['schema_version']) is int and auth['schema_version']==1
        and auth['authorization_scope']==a.contract.SCOPE and auth['authorized'] is True
        and auth['authorized_target_sha']==cap['source_sha'] and auth['capsule_sha256']==sha(raw),
        'A10 new exact Worker authorization required')
    expected=reviewed_scope(ledger_raw,prior_manifest_raw,runtime_builder_sha,protected_review_raw)
    inv=load(inventory_raw)
    req(cap[KIND]==expected and inv=={'schema_version':1,KIND:expected}
        and type(inv.get('schema_version')) is int,'A10 exact Worker correction differs from isolated reviewed source')
    return cap

def patch_generated_unified_fixture(work):
    """Add the reviewed original hash to the historical synthetic D1 fixture only."""
    fixture=work/'cannainsider3/unified-preview-worker.test.mjs'
    raw=fixture.read_bytes()
    req(not fixture.is_symlink(),'A10 exact generated test fixture is not regular')
    before=b'sha256:d.pdf?d.sha256:(d.registry_sha256??null)}}'
    after=(b"sha256:d.pdf?d.sha256:(d.registry_sha256??null),..."
           b"(d.id==='doc-cz-msz-pha-2026-10-01-3-kzn-974-2026-114'?"
           b"{source_original_sha256:'8d24d78a97051ab6ed70c55806277f74880a7e06d6216101976ff6a53b5a5aaf'}:{})}}")
    req(raw.count(before)==1,'A10 exact generated D1 test fixture seam differs')
    fixture.write_bytes(raw.replace(before,after,1))

def install_worker(work,manifest):
    """Apply only to marker-bearing candidate; no-marker build stays bit-identical."""
    if not verify_manifest(manifest):return set()
    target=work/'cannainsider3/runtime-registry-contract.mjs'
    raw=target.read_bytes()
    req(not target.is_symlink() and blob(raw)==OLD_REGISTRY_BLOB,'A10 exact runtime registry seam differs')
    before=b'    const row = source.get(doc.id);'
    after=b'    const row = a10ReviewedArchiveTransport(doc, source.get(doc.id));'
    req(raw.count(before)==1,'A10 exact transport projection seam differs')
    module=(HERE/Path(MODULE_PATH).name).read_bytes()
    req(sha(module)==TRANSPORT_MODULE_SHA,'A10 exact transport module bytes differ')
    # The predecessor marker is absent, so its original contract and module
    # inventory remain identical. Future marker-bearing builds retain the fix.
    with (work/MODULE_PATH).open('xb') as f:f.write(module)
    target.write_bytes(b"import {a10ReviewedArchiveTransport} from './runtime-a10-transport-reconciliation.mjs';\n"+raw.replace(before,after,1))
    test=(HERE/Path(TEST_PATH).name).read_bytes()
    req(sha(test)==TEST_SHA,'A10 exact transport regression source differs')
    with (work/TEST_PATH).open('xb') as f:f.write(test)
    patch_generated_unified_fixture(work)
    return {MODULE_PATH,TEST_PATH}

def verify_receipt(receipt,cap,raw,prior_manifest_raw,target_manifest_raw):
    a=a10_module();verify_successor_manifest(prior_manifest_raw,target_manifest_raw)
    req(isinstance(receipt,dict) and receipt.get('status')=='live_readback_verified'
        and receipt.get('mode')==MODE and receipt.get('held_id')==a.HELD and receipt.get('prior_worker_version')==WORKER
        and receipt.get('prior_runtime_module_sha256')==MODULE_SHA
        and receipt.get('prior_builder_sha')==OLD_PRIOR_BUILDER
        and receipt.get('runtime_builder_sha')==cap[KIND]['runtime_builder_sha']
        and receipt.get('worker_writes')==1 and receipt.get('runtime_version')!=WORKER
        and a.contract.matches(a.contract.VERSION,receipt.get('runtime_version'))
        and receipt.get('runtime_module_sha256')==cap[KIND]['target_runtime_module_sha256']
        and receipt.get('code_commit')==cap[KIND]['base_code_commit']
        and receipt.get('prior_overlay_sha256')==receipt.get('runtime_overlay_sha256')==cap[KIND]['prior_overlay_sha256']
        and receipt.get('protected_review_run')==cap[KIND]['protected_review_run']
        and receipt.get('protected_review_sha256')==cap[KIND]['protected_review_sha256']
        and receipt.get('prior_manifest_sha256')==PRIOR_MANIFEST_SHA
        and receipt.get('manifest_sha256')==sha(target_manifest_raw)==cap[KIND]['target_manifest_sha256']
        and receipt.get('baseline_sha')==PRIOR_REV and exact_sha(receipt.get('target_sha'),40)
        and receipt['target_sha']==receipt.get('runtime_revision')!=PRIOR_REV
        and receipt.get('source_sha')==cap['source_sha'] and exact_sha(receipt.get('authorization_sha'),40)
        and receipt.get('capsule_sha256')==sha(raw) and receipt.get('changed_metadata_records')==20
        and receipt.get('runtime_snapshot_sha256')==TARGET_SNAPSHOT
        and receipt.get('registry_sha256')==TARGET_PUBLIC_SHA['api']
        and receipt.get('canonical_sha256')==TARGET_PUBLIC_SHA['canonical']
        and receipt.get('slalom_sha256')==TARGET_PUBLIC_SHA['slalom']
        and receipt.get('verified_existing_public_pdf_gets')==40
        and receipt.get('changed_documents')==receipt.get('downloaded_pdfs')==receipt.get('r2_writes')==receipt.get('pdf_writes')==0
        and [h['host'] for h in receipt.get('hosts',[])]==list(a.HOSTS)
        and all(h['registry_count']==COUNT for h in receipt['hosts']),
        'A10 exact new Worker receipt differs')
    return True
