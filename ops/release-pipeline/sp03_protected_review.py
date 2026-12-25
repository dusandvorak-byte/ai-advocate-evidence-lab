"""SP03 protected review seam. No provider writes, credentials, or apply authority.

The caller must supply independently authenticated protected-artifact and provider
readers from existing approved infrastructure. No CLI, file or environment fallback.
"""
import json,re
import sp03_identity_review as s

BASE='417269fca1faa7bb74d873ec6a9d83b27ce4e6f6'
OLD_DRAFT='51f6451cfa1ce3fe7f1cc9adcbd836478b187269'
PRIOR_RUN=51829810614
PRIOR_RECEIPT='16dfe90e9efb31a3f5b84fd3e00b8ca3538574532993840e5138588e607bbf5e'
WORKER='863ed5c7-e45f-4e59-86de-f045ab13b2b2'
MODULE='0403fdca5b1ed0ad7821b63aef4afc82bb2004964c2e29041a31ae0935c52e2d'
POINTER=dict(revision='abb8b85cce992f04d970609c47ab2640c67a7b2b',
             authorization_sha='3dc41e653d3c33432d2c5e0eddb3687f109b8803',
             manifest_sha256='5c0761825b28d281821d910b245e1524b06074bbb6161ce5ddd34cadab086d87',
             snapshot_sha256='3e7f81953f8f4cf3ab7f6c592c32fc66cfccccaaf9d3dc85bf684d775c8b701c',
             document_count=500)
ALIASES=('data/documents-2026.json','web/data/documents-2026.json')
ALIAS_SHA='9fcd3c8e5e0cd691e7780e92104b8e533cd4699e1b5018bdf8b869ca43aa74d4'
ALIAS_POST='0acdbfba7595727659a05088e9abfd8dd03fc4eb1094477e56188f8deb33f8e1'
POST='99cfb41d061a3930795be224dd916df79eb9b1071a419be4ba277916e846b725'

def issha(value,n=64):
    return isinstance(value,str) and re.fullmatch('[a-f0-9]{%s}'%n,value) is not None

def request(source, locator):
    s.req(issha(source,40) and source!=OLD_DRAFT,'STALE_SOURCE')
    s.req(isinstance(locator,dict) and set(locator)=={'run','attempt','artifact','zip_sha256','receipt_sha256'}
          and all(type(locator[k]) is int and locator[k]>0 for k in ('run','attempt','artifact'))
          and all(issha(locator[k]) for k in ('zip_sha256','receipt_sha256')),'INVALID_PRIVATE_RECEIPT_LOCATOR')
    return dict(scope='SP03_PROTECTED_REVIEW_ONLY',source_sha=source,prior_run=PRIOR_RUN,
                prior_receipt_sha256=PRIOR_RECEIPT,ledger_sha256=s.LEDGER_SHA,locator=locator)

def authenticated_review(source,locator,lookup=None):
    """Trusted application-provided lookup verifies run owner, artifact and reviewer;
    never accept a self-declared receipt routed through a caller-supplied path.
    """
    r=request(source,locator)
    s.req(lookup is not None,'HOLD_NO_ADOPTED_PROTECTED_PRIVATE_REVIEW_TRANSPORT')
    # The protected producer is not yet adopted. This is a dependency-injection seam,
    # not a replacement for cryptographic/identity verification in that producer.
    evidence=lookup(r)
    s.req(isinstance(evidence,dict) and set(evidence)=={'locator','ledger_raw','receipt_raw'}
          and evidence['locator']==locator,'WRONG_AUTHENTICATED_ARTIFACT')
    ledger=evidence['ledger_raw'];raw=evidence['receipt_raw']
    s.req(isinstance(ledger,bytes) and isinstance(raw,bytes) and
          s.sha(ledger)==s.LEDGER_SHA and s.sha(raw)==locator['receipt_sha256'],'WRONG_REVIEW_DIGEST')
    receipt=s.load(raw)
    expected=dict(scope='SP03_PROTECTED_REVIEW_ONLY',source_sha=source,
                  predecessor_receipt_sha256=PRIOR_RECEIPT,ledger_sha256=s.LEDGER_SHA,
                  id=s.ID,field=s.FIELD,field_sha256=s.VALUE_SHA,pdf_sha256=s.PDF_SHA,
                  canonical_sha256=s.CANONICAL_SHA,release_sha256=s.RELEASE_SHA,
                  decision='INDEPENDENT_IDENTITY_REVIEW_PASS',production_authorized=False)
    s.req(set(receipt)==set(expected)|{'reviewer_id','capture_sha256'} and
          all(receipt[k]==v for k,v in expected.items()) and receipt['production_authorized'] is False
          and isinstance(receipt['reviewer_id'],str) and bool(receipt['reviewer_id'].strip())
          and issha(receipt['capture_sha256']),'WRONG_REVIEW_SCOPE_OR_AUTHORITY')
    return ledger

def derive(canonical,release,ledger,receipt_raw,manifest,d1,aliases,worker,module_sha):
    """Exact immutable prior readbacks in; in-memory one-field clone out."""
    s.req(s.sha(receipt_raw)==PRIOR_RECEIPT and s.sha(manifest)==POINTER['manifest_sha256'],
          'WRONG_PRIOR_RECEIPT_OR_MANIFEST')
    s.req(worker==WORKER and module_sha==MODULE,'WRONG_ACTIVE_WORKER')
    s.req(isinstance(d1,dict) and set(d1)==set(POINTER)|{'canonical_json','slalom_json'}
          and all(type(d1[k]) is type(v) and d1[k]==v for k,v in POINTER.items()),'STALE_D1_POINTER')
    can=d1['canonical_json'].encode();slalom=d1['slalom_json'].encode()
    s.req(can==canonical and s.sha(can+b'\0'+slalom)==POINTER['snapshot_sha256'],'WRONG_D1_SNAPSHOT')
    after=s.clone(canonical,release,ledger)
    compact=json.dumps(after,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    s.req(s.sha(compact)==POST,'WRONG_D1_POSTIMAGE')
    s.req(set(aliases)==set(ALIASES),'WRONG_GIT_ALIAS_SET')
    out={}
    for path,raw in aliases.items():
        s.req(s.sha(raw)==ALIAS_SHA,'STALE_GIT_ALIAS')
        obj=s.load(raw)
        idx=s.index(obj)
        s.req(not any(s.FIELD in row for row in idx.values()) and
              s.sha(s.enc(idx[s.ID]))==s.ROW_SHA,'WRONG_ALIAS_PREIMAGE_OR_SECOND_CLAIMANT')
        idx[s.ID][s.FIELD]=s.index(after)[s.ID][s.FIELD]
        new=json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False).encode()+b'\n'
        s.req(s.sha(new)==ALIAS_POST,'WRONG_ALIAS_POSTIMAGE')
        out[path]=new
    return compact,out,dict(status='READONLY_CANDIDATE_NOT_AUTHORIZATION',
        predecessor=POINTER,worker_version=WORKER,prior_module_sha256=MODULE,
        canonical_sha256=s.sha(compact),new_snapshot_sha256=s.sha(compact+b'\0'+slalom),
        alias_sha256={k:s.sha(v) for k,v in out.items()},document_count=500,
        changed_fields=1,production_authorized=False)

def review(source,locator,lookup=None,read_prior=None,verify_source=None):
    """No provider callback is touched before independent authenticated review.
    Future caller must also prove exact current main ancestry and bilateral readback,
    then recheck provider state; this seam alone is NOT an active protected gate.
    """
    ledger=authenticated_review(source,locator,lookup)
    s.req(verify_source is not None and verify_source(BASE,source) is True,
          'HOLD_NO_EXACT_AUTHENTICATED_SOURCE_SCOPE')
    s.req(read_prior is not None,'HOLD_NO_PROTECTED_PROVIDER_READBACK')
    prior=read_prior(source)
    return derive(ledger=ledger,**prior)
