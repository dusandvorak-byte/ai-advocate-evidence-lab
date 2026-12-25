import copy, json, unittest
from unittest.mock import patch, Mock
import sp03_identity_review as s
import sp03_protected_review as p

class TestProtectedReview(unittest.TestCase):
    def setUp(self):
        self.src='e'*40
        self.loc=dict(run=1,attempt=1,artifact=2,zip_sha256='a'*64,receipt_sha256='b'*64)
        self.ledger=b'private synthetic review'
        r=dict(scope='SP03_PROTECTED_REVIEW_ONLY',source_sha=self.src,
            predecessor_receipt_sha256=p.PRIOR_RECEIPT,ledger_sha256=s.sha(self.ledger),
            id=s.ID,field=s.FIELD,field_sha256=s.VALUE_SHA,pdf_sha256=s.PDF_SHA,
            canonical_sha256=s.CANONICAL_SHA,release_sha256=s.RELEASE_SHA,
            decision='INDEPENDENT_IDENTITY_REVIEW_PASS',production_authorized=False,
            reviewer_id='synthetic reviewer',capture_sha256='c'*64)
        self.receipt=r
    def load(self,receipt=None):
        raw=s.enc(self.receipt if receipt is None else receipt)
        self.loc['receipt_sha256']=s.sha(raw)
        return dict(locator=self.loc.copy(),ledger_raw=self.ledger,receipt_raw=raw)
    def test_absent_independent_read_receipt(self):
        provider=Mock()
        with self.assertRaisesRegex(ValueError,'HOLD_NO_ADOPTED'):
            p.review(self.src,self.loc,read_prior=provider)
        provider.assert_not_called()
    def test_old_draft(self):
        lookup=Mock()
        with self.assertRaisesRegex(ValueError,'STALE_SOURCE'):
            p.review(p.OLD_DRAFT,self.loc,lookup)
        lookup.assert_not_called()
    def test_valid_synthetic_receipt_requires_verified_source(self):
        evidence=self.load()
        provider=Mock()
        with patch.object(s,'LEDGER_SHA',s.sha(self.ledger)):
            self.assertEqual(p.authenticated_review(self.src,self.loc,lambda _:evidence),self.ledger)
            with self.assertRaisesRegex(ValueError,'HOLD_NO_EXACT_AUTHENTICATED_SOURCE_SCOPE'):
                p.review(self.src,self.loc,lambda _:evidence,provider)
        provider.assert_not_called()
    def test_wrong_digest(self):
        evidence=self.load();evidence['receipt_raw']+=b' '
        with patch.object(s,'LEDGER_SHA',s.sha(self.ledger)),self.assertRaisesRegex(ValueError,'WRONG_REVIEW_DIGEST'):
            p.authenticated_review(self.src,self.loc,lambda _:evidence)
    def test_wrong_fields(self):
        for key,v in [('field','title'),('id','another'),('production_authorized',True),
                      ('field_sha256','f'*64),('reviewer_id',' '),('source_sha','a'*40)]:
            with self.subTest(key=key):
                r=dict(self.receipt);r[key]=v;evidence=self.load(r)
                with patch.object(s,'LEDGER_SHA',s.sha(self.ledger)),self.assertRaisesRegex(ValueError,'WRONG_REVIEW_SCOPE'):
                    p.authenticated_review(self.src,self.loc,lambda _:evidence)
    def test_stale_snapshot_and_wrong_worker(self):
        receipt=b'x';manifest=b'y';canonical=b'{"documents":[]}'
        ptr=dict(p.POINTER,manifest_sha256=s.sha(manifest))
        row=dict(ptr,canonical_json=canonical.decode(),slalom_json='{}')
        kwargs=dict(canonical=canonical,release=b'{}',ledger=self.ledger,receipt_raw=receipt,
                    manifest=manifest,d1=row,aliases={},worker=p.WORKER,module_sha=p.MODULE)
        with patch.object(p,'PRIOR_RECEIPT',s.sha(receipt)),patch.object(p,'POINTER',ptr):
            with self.assertRaisesRegex(ValueError,'WRONG_D1_SNAPSHOT'):
                p.derive(**kwargs)
            with self.assertRaisesRegex(ValueError,'WRONG_ACTIVE_WORKER'):
                p.derive(**dict(kwargs,worker='wrong'))
            with self.assertRaisesRegex(ValueError,'STALE_D1_POINTER'):
                p.derive(**dict(kwargs,d1=dict(row,revision='stale')))
    def test_second_claimant(self):
        rows=[dict(id=str(i)) for i in range(499)]+[dict(id=s.ID)]
        rows[0][s.FIELD]={}
        obj={'documents':rows}
        raw=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode()
        with patch.object(s,'CANONICAL_SHA',s.sha(raw)),patch.object(s,'RELEASE_SHA',s.sha(b'{}')),patch.object(s,'LEDGER_SHA',s.sha(b'{}')):
            # Actual clone rejects at its earlier exact ledger authority checks;
            # alias stage separately rejects another claimant even under valid clone.
            receipt=b'x';manifest=b'y';ptr=dict(p.POINTER,manifest_sha256=s.sha(manifest),snapshot_sha256=s.sha(raw+b'\0{}'))
            row=dict(ptr,canonical_json=raw.decode(),slalom_json='{}')
            with patch.object(p,'PRIOR_RECEIPT',s.sha(receipt)),patch.object(p,'POINTER',ptr),patch.object(p,'POST',s.sha(raw)),patch.object(p,'ALIAS_SHA',s.sha(raw)),patch.object(s,'clone',return_value=obj):
                with self.assertRaisesRegex(ValueError,'SECOND_CLAIMANT'):
                    p.derive(raw,b'{}',b'{}',receipt,manifest,row,{k:raw for k in p.ALIASES},p.WORKER,p.MODULE)
if __name__=='__main__':unittest.main()
