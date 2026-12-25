"""One exact R500 SP03 additive quarantine clone. No write/provider/release APIs."""
import copy, hashlib, json
from pathlib import Path
ID='doc-cz-mv-2026-07-15-mv-108890-3-tp-2026'
PDF='documents/report-04082026-010/podnet-uoou-prezkum-mv-ku-2026-07-15.pdf'
PDF_SHA='a37a255eafefdb32f59976422b1f75c88e020d0d44efb610f4e160c7b2066a14'
FIELD='source_identity_review_v1'
CANONICAL_SHA='9a8df4b150f632fcc9c6702bea652d500471074e2166eb2b25ffd4eee87533e1'
RELEASE_SHA='2c121faaa49b90ae2ae4f38ecea4e4e0f129a458f2d67351564b7c0b41009b86'
VALUE_SHA='33f64993e0b9d12b6f7003ea499a4060b480149659c2621a1fe3c3ab3f7001cd'
ROW_SHA='b1941813ce03995f72ce067133e84ba81eef58c6f87feb5024983764add0bcf3'
POST_SHA='e604613630f493c7e690e5b6b7d6c29d36ce957b9dba63ddd78c2a173d1727e4'
LEDGER_SHA='232567cd1b2e9e654e466d0b64796c85b3e8374277bb97c07833ed132fca6cff'
ROOT=Path(__file__).resolve().parents[2]
LEDGER=ROOT/'.release/cannainsider-source/sp03-identity-review-r500.json'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def enc(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def req(ok,reason):
    if not ok:raise ValueError(reason)
def unique(pairs):
    out={}
    for k,v in pairs:
        req(k not in out,'DUPLICATE_JSON_KEY');out[k]=v
    return out
def load(raw):return json.loads(raw,object_pairs_hook=unique)
def index(c):
    rows=c['documents'];i={r['id']:r for r in rows}
    req(len(rows)==len(i)==500,'WRONG_CARDINALITY')
    return i
def clone(canonical_raw,release_raw,ledger_raw):
    req(sha(canonical_raw)==CANONICAL_SHA,'STALE_CANONICAL')
    req(sha(release_raw)==RELEASE_SHA,'STALE_RELEASE')
    req(sha(ledger_raw)==LEDGER_SHA,'LEDGER_PIN_CHANGED')
    m=load(ledger_raw);r=load(release_raw)
    req(m['production_authorized'] is False and m['scope']=='READ_ONLY_PROPOSED_EXISTING_CANONICAL_FIELD_NOT_PRODUCTION' and
        m['document_count']==500 and m['worker_version']==r['version'] and m['runtime_revision']==r['runtime_revision']
        and m['canonical_sha256']==CANONICAL_SHA and m['release_sha256']==RELEASE_SHA,'WRONG_AUTHORITY_OR_RELEASE')
    req(m['id']==ID and m['field']==FIELD and m['public_pdf']=='https://cannainsider.eu/'+PDF and m['public_pdf_size']==403752,'WRONG_SCOPE')
    before=load(canonical_raw);idx=index(before);old=idx[ID]
    req(not any(FIELD in doc for doc in idx.values()),'FIELD_EXISTS_OR_SECOND_CLAIMANT')
    req(sha(enc(old))==m['preimage_row_sha256']==ROW_SHA and old['public']['pdf']==PDF and old['public']['sha256']==PDF_SHA,'WRONG_PREIMAGE')
    v=m['value'];req(sha(enc(v))==m['review_field_sha256']==VALUE_SHA and v['pdf_sha256']==PDF_SHA and
        v['publish'] is False and v['owner_approval'] is None and v['target_citation']['target_id'] is None and
        all(c['delivery'] is None for c in v['component_observations']),'WRONG_REVIEW_OR_AUTHORITY')
    after=copy.deepcopy(before);out=index(after);out[ID][FIELD]=copy.deepcopy(v)
    req(sha(enc(after))==m['postimage_compact_sha256']==POST_SHA,'WRONG_POSTIMAGE')
    # Prove exactly one additive field, not a replacement row, ID or PDF.
    restored=copy.deepcopy(after);del index(restored)[ID][FIELD]
    req(restored==before,'UNREQUESTED_MUTATION')
    return after
