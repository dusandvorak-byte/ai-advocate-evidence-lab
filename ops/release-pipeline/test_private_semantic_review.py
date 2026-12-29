import copy
import importlib.util
import pathlib
import unittest
from private_semantic_review import *

TEXT='Ministerstvo spravedlnosti\nŽádost o informace\nDušan Dvořák\nČ. j. A 15/2026\nV Praze dne 2026-12-01\nNa vědomí: Úřad A\nPotvrzení adresáta není dokladem o doručení.'
ROOT=pathlib.Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('adapter',ROOT/'scripts/private-drive-intake-adapter.py')
adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
class TestReview(unittest.TestCase):
    def setUp(self):
        # Synthetic review only. Structural parser isn't exercised and no
        # production PDF/credential/authority is fabricated by these tests.
        self.pdf=b'%PDF-1.7 synthetic test bytes';self.h=sha(self.pdf)
        self.row={'id':'doc-synthetic','user_title':'Žádost o informace','title_en':'Information request',
                  'document_type':'user_submission','submission_side':'outgoing_from_user_or_alliance',
                  'reference':'A 15/2026','issue_date':'2026-12-01','institution_id':'CZ-MSP',
                  'author_cs':'Dušan Dvořák',
                  'recipients':[{'institution_id':'CZ-MSP','role':'primary'},{'institution_id':'CZ-A','role':'copy'}],
                  'public':{'pdf':'documents/synthetic.pdf','sha256':self.h,
                            'source_public_size_bytes':len(self.pdf),'source_public_page_count':1}}
        self.extract={'schema':EXTRACTION,'pdf_sha256':self.h,'page_count':1,'normalization':NORMALIZATION,
                      'extractor':'synthetic-native-fixture-v1','pages':[self.page(TEXT)]}
        self.review={'schema':SCHEMA,'pdf_sha256':self.h,'extraction_sha256':sha(seal(self.extract)),
                     'metadata_sha256':sha(seal(self.row)),'claims':self.claims(self.row),
                     'logical_anchor':{k:self.row[k] for k in ('institution_id','reference','issue_date','document_type')},
                     'consideration':'source_reviewed_not_release_authorized'}
    def page(self, text, n=1, method='native', visual='confirmed'):
        return {'page':n,'render_sha256':'b'*64,'text':text,'text_sha256':sha(text.encode()),
                'method':method,'visual_review':visual,'quality':native_quality(text)}
    def witness(self, quote='Žádost o informace'):
        start=TEXT.index(quote)
        return {'page':1,'start':start,'end':start+len(quote),'quote':quote,'quote_sha256':sha(quote.encode()),
                'text_sha256':sha(TEXT.encode()),'render_sha256':'b'*64}
    def claims(self,row):
        witness={'user_title':'Žádost o informace','title_en':'Žádost o informace','document_type':'Žádost o informace',
                 'submission_side':'Ministerstvo spravedlnosti','institution_id':'Ministerstvo spravedlnosti',
                 'reference':'A 15/2026','issue_date':'2026-12-01','author_cs':'Dušan Dvořák',
                 'recipients/0':'Ministerstvo spravedlnosti','recipients/1':'Na vědomí: Úřad A'}
        return [{'field':f,'value':v,'status':'unknown' if v is None or (f=='submission_side' and v=='unclassified') else 'source_reviewed',
                 'confidence':'unresolved' if v is None or (f=='submission_side' and v=='unclassified') else 'confirmed_source_context',
                 'basis':'unknown' if v is None or (f=='submission_side' and v=='unclassified') else ('self_identifier' if f=='reference' else next(iter(allowed_basis(f,v)))),
                 'reason':'Explicit reviewer decision, synthetic fixture',
                 'witnesses':[] if v is None or (f=='submission_side' and v=='unclassified') else [self.witness(witness.get(f,'Žádost o informace'))]}
                for f,v in assertions(row).items()]
    def run_review(self, row=None, extract=None, review=None, existing=(), trust_extract=None,trust_review=None):
        row=self.row if row is None else row
        extract=self.extract if extract is None else extract
        review=self.review if review is None else review
        return review_semantics(row,self.h,1,extract,review,
                   trusted_extraction_sha=sha(seal(extract)) if trust_extract is None else trust_extract,
                   trusted_review_sha=sha(seal(review)) if trust_review is None else trust_review,existing=existing)
    def test_exact_review_and_private_adapter_no_authorization(self):
        a=self.run_review()
        self.assertEqual(a['status'],'source_review_validated')
        self.assertFalse(a['publication_authorized']);self.assertFalse(a['published'])
        self.assertFalse(a['technical_preflight_substituted'])
        b=adapter.review_semantic_intake(self.pdf,self.row,1,extraction=self.extract,reviewed=self.review,
             trusted_extraction_sha256=sha(seal(self.extract)),trusted_review_sha256=sha(seal(self.review)))
        self.assertEqual(a,b);self.assertNotIn(TEXT,str(b))
    def test_correct_hash_wrong_doc_type(self):
        row=copy.deepcopy(self.row);row['document_type']='court_order';review=copy.deepcopy(self.review)
        review['metadata_sha256']=sha(seal(row))
        with self.assertRaisesRegex(ReviewHold,'CLAIM_NOT_EXACT'):self.run_review(row,review=review)
    def test_correct_hash_wrong_title(self):
        row=copy.deepcopy(self.row);row['title_en']='Court judgement';review=copy.deepcopy(self.review)
        review['metadata_sha256']=sha(seal(row))
        with self.assertRaisesRegex(ReviewHold,'CLAIM_NOT_EXACT'):self.run_review(row,review=review)
    def test_correct_hash_wrong_role(self):
        row=copy.deepcopy(self.row);row['recipients'][1]['role']='primary';review=copy.deepcopy(self.review)
        review['metadata_sha256']=sha(seal(row))
        with self.assertRaisesRegex(ReviewHold,'CLAIM_NOT_EXACT'):self.run_review(row,review=review)
    def test_untrusted_reauth_altered_review(self):
        review=copy.deepcopy(self.review);review['claims'][0]['reason']='altered'
        with self.assertRaisesRegex(ReviewHold,'UNAUTHENTICATED_SOURCE_REVIEW'):self.run_review(review=review,trust_review=sha(seal(self.review)))
    def test_wrong_pdf_identity_in_adapter(self):
        with self.assertRaisesRegex(ValueError,'exact PDF'):
            adapter.review_semantic_intake(self.pdf+b'X',self.row,1,extraction=self.extract,reviewed=self.review,
                trusted_extraction_sha256=sha(seal(self.extract)),trusted_review_sha256=sha(seal(self.review)))
    def test_unreadable_character_mapping(self):
        ex=copy.deepcopy(self.extract);ex['pages']=[self.page('A\x01\ufffd\ue001\ue002B')]
        review=copy.deepcopy(self.review);review['extraction_sha256']=sha(seal(ex))
        with self.assertRaisesRegex(ReviewHold,'PAGE_UNREADABLE'):self.run_review(extract=ex,review=review)
    def test_unreviewed_native_high_score(self):
        ex=copy.deepcopy(self.extract);ex['pages']=[self.page(TEXT,visual='unresolved')]
        with self.assertRaisesRegex(ReviewHold,'PAGE_UNREADABLE'):self.run_review(extract=ex)
    def test_ocr_needs_visual_confirmation(self):
        ex=copy.deepcopy(self.extract);ex['pages']=[self.page(TEXT,method='ocr',visual='unresolved')]
        with self.assertRaisesRegex(ReviewHold,'PAGE_UNREADABLE'):self.run_review(extract=ex)
    def test_independently_reviewed_ocr_positive(self):
        ex=copy.deepcopy(self.extract);ex['pages']=[self.page(TEXT,method='ocr')]
        review=copy.deepcopy(self.review);review['extraction_sha256']=sha(seal(ex))
        self.assertEqual(self.run_review(extract=ex,review=review)['status'],'source_review_validated')
    def test_source_page_out_of_range(self):
        review=copy.deepcopy(self.review);review['claims'][0]['witnesses'][0]['page']=2
        with self.assertRaisesRegex(ReviewHold,'WITNESS_PAGE_OUT_OF_RANGE'):self.run_review(review=review)
    def test_incorrect_quoted_span(self):
        review=copy.deepcopy(self.review);w=review['claims'][0]['witnesses'][0];w['quote']='Rozsudek';w['quote_sha256']=sha(w['quote'].encode())
        with self.assertRaisesRegex(ReviewHold,'WITNESS_NOT_EXACT'):self.run_review(review=review)
    def test_candidate_cannot_authorize(self):
        review=copy.deepcopy(self.review);review['claims'][0]['status']='candidate'
        with self.assertRaisesRegex(ReviewHold,'CLAIM_NOT_SOURCE_REVIEWED'):self.run_review(review=review)
    def test_missing_field_review_holds(self):
        review=copy.deepcopy(self.review);review['claims'].pop()
        with self.assertRaisesRegex(ReviewHold,'MISSING_FIELD_REVIEW'):self.run_review(review=review)
    def test_semantic_candidate_independent_of_pdf_hash(self):
        a=self.run_review();old={'id':'doc-older','pdf_sha256':'a'*64,
                 'text_fingerprint':a['text_fingerprint'],'logical_anchor_fingerprint':a['logical_anchor_fingerprint']}
        b=self.run_review(existing=[old])
        self.assertEqual(b['status'],'duplicate_review_required')
        self.assertEqual(b['same_document_candidates'][0]['reasons'],['qualified_text_match_candidate','reviewed_anchor_match_candidate'])
        self.assertFalse(b['publication_authorized'])
    def test_exact_bytes_still_not_publication(self):
        a=self.run_review();old={'id':'doc-older','pdf_sha256':self.h,
                 'text_fingerprint':a['text_fingerprint'],'logical_anchor_fingerprint':a['logical_anchor_fingerprint']}
        b=self.run_review(existing=[old]);self.assertIn('exact_bytes',b['same_document_candidates'][0]['reasons'])
        self.assertFalse(b['publication_authorized'])
    def test_nonempty_unknown_recipient_rejected(self):
        review=copy.deepcopy(self.review);next(c for c in review['claims'] if c['field']=='recipients/1')['status']='unknown'
        with self.assertRaisesRegex(ReviewHold,'CLAIM_NOT_SOURCE_REVIEWED'):self.run_review(review=review)
    def test_untrusted_extraction(self):
        with self.assertRaisesRegex(ReviewHold,'UNAUTHENTICATED_EXTRACTION'):self.run_review(trust_extract='f'*64)
    def test_unreviewed_logical_anchor(self):
        review=copy.deepcopy(self.review);review['logical_anchor']['reference']='other'
        with self.assertRaisesRegex(ReviewHold,'LOGICAL_ANCHOR_NOT_REVIEWED'):self.run_review(review=review)
    def test_explicit_blank_visual_required(self):
        ex=copy.deepcopy(self.extract);ex['pages']=[self.page('',method='blank',visual='unresolved')]
        with self.assertRaisesRegex(ReviewHold,'BLANK_NOT_CONFIRMED'):self.run_review(extract=ex)
    def test_change_only_incremental(self):
        old=self.run_review()
        self.assertEqual(plan_review_work(self.row,self.h,old,trusted_checkpoint_sha=sha(seal(old))),'reuse_exact_private_review_not_authorization')
        changed=copy.deepcopy(self.row);changed['user_title']='Jiný název'
        self.assertEqual(plan_review_work(changed,self.h,old,trusted_checkpoint_sha=sha(seal(old))),'re_review_metadata_changed_reuse_exact_extraction')
        changed=copy.deepcopy(self.row);changed['public']['sha256']='c'*64
        self.assertEqual(plan_review_work(changed,'c'*64,old,trusted_checkpoint_sha=sha(seal(old))),'re_extract_changed_pdf')
        self.assertEqual(plan_review_work(changed,self.h,old,trusted_checkpoint_sha=sha(seal(old))),'hold_transport_identity_mismatch')
    def test_unauthenticated_checkpoint_not_reused(self):
        old=self.run_review()
        with self.assertRaisesRegex(ReviewHold,'UNAUTHENTICATED_PRIOR_CHECKPOINT'):
            plan_review_work(self.row,self.h,old,trusted_checkpoint_sha='a'*64)
    def test_runtime_timestamp_not_semantic_change(self):
        old=self.run_review()
        changed=copy.deepcopy(self.row);changed['publication_verified_date']='2026-12-30'
        self.assertEqual(plan_review_work(changed,self.h,old,trusted_checkpoint_sha=sha(seal(old))),'reuse_exact_private_review_not_authorization')
    def test_unknown_direction_explicit_remains_unknown(self):
        row=copy.deepcopy(self.row);row['submission_side']='unclassified'
        r=copy.deepcopy(self.review);r['metadata_sha256']=sha(seal(row));r['claims']=self.claims(row)
        a=self.run_review(row,review=r);self.assertEqual(a['status'],'source_review_validated')
        self.assertFalse(a['publication_authorized'])
    def test_missing_pdf_and_missing_review(self):
        self.assertEqual(plan_review_work({'public':{}},None),'hold_no_public_pdf')
        self.assertEqual(plan_review_work(self.row,self.h),'review_missing')
    def test_native_candidate_generation_actual_synthetic_pdf(self):
        import fitz
        with fitz.open() as doc:
            p=doc.new_page();p.insert_text((72,72),'Synthetic information request clearly readable')
            pdf=doc.tobytes()
        raw=make_extraction_candidate(pdf,sha(pdf),1,extractor_id='synthetic-PyMuPDF-test')
        self.assertIn('Synthetic information request',raw['pages'][0]['text'])
        self.assertTrue(raw['pages'][0]['quality']['screen_pass'])
        self.assertEqual(raw['pages'][0]['visual_review'],'unresolved')
        with self.assertRaisesRegex(ReviewHold,'PAGE_UNREADABLE'):
            page_extraction(sha(pdf),1,raw,sha(seal(raw)))
    def test_ocr_candidate_generation_no_auto_promotion(self):
        import fitz
        with fitz.open() as doc:
            doc.new_page()
            pdf=doc.tobytes()
        raw=make_extraction_candidate(pdf,sha(pdf),1,extractor_id='synthetic-OCR-callback-test',
           ocr_page=lambda n,w,h,r,hs:'Synthetic recognized image text')
        self.assertEqual(raw['pages'][0]['method'],'ocr')
        self.assertEqual(raw['pages'][0]['visual_review'],'unresolved')
        with self.assertRaisesRegex(ReviewHold,'PAGE_UNREADABLE'):
            page_extraction(sha(pdf),1,raw,sha(seal(raw)))
    def test_confirmed_nontext_page_preserves_mixed_document(self):
        ex=copy.deepcopy(self.extract);ex['page_count']=2
        ex['pages'].append(self.page('',n=2,method='non_text',visual='nontext_confirmed'))
        self.assertEqual(page_extraction(self.h,2,ex,sha(seal(ex)))['qualified'],[True,False])
        wit=self.witness();wit['page']=2
        with self.assertRaisesRegex(ReviewHold,'WITNESS_PAGE_NOT_QUALIFIED'):
            quote_witness(wit,page_extraction(self.h,2,ex,sha(seal(ex))))
    def test_short_confirmed_page_preserves_legitimate_number(self):
        ex=copy.deepcopy(self.extract);ex['page_count']=2
        ex['pages'].append(self.page('A 1',n=2,visual='short_text_confirmed'))
        self.assertEqual(page_extraction(self.h,2,ex,sha(seal(ex)))['qualified'],[True,True])
    def test_purpose_component_requires_exact_page_witness(self):
        row=copy.deepcopy(self.row);row['purpose_evidence_v1']={'basis':'source_page_review','pdf_sha256':self.h,
                      'components':[{'type':'infoRequest','subtype':'information_access_request','label_cs':'Žádost o informace','page':2}]}
        review=copy.deepcopy(self.review);review['metadata_sha256']=sha(seal(row));review['claims']=self.claims(row)
        with self.assertRaisesRegex(ReviewHold,'PURPOSE_PAGE_NOT_WITNESSED'):
            self.run_review(row,review=review)
        row['purpose_evidence_v1']['components'][0]['page']=1
        review['metadata_sha256']=sha(seal(row));review['claims']=self.claims(row)
        self.assertEqual(self.run_review(row,review=review)['status'],'source_review_validated')
    def test_purpose_evidence_must_match_pdf(self):
        row=copy.deepcopy(self.row);row['purpose_evidence_v1']={'basis':'source_page_review','pdf_sha256':'a'*64,
                      'components':[{'type':'infoRequest','subtype':'information_access_request','label_cs':'Žádost o informace','page':1}]}
        with self.assertRaisesRegex(ReviewHold,'PURPOSE_EVIDENCE_SHAPE'):assertions(row)
    def test_cited_reference_not_own_identity(self):
        r=copy.deepcopy(self.review);claim=next(c for c in r['claims'] if c['field']=='reference')
        claim['basis']='related_reference_not_self'
        with self.assertRaisesRegex(ReviewHold,'LOGICAL_ANCHOR_NOT_REVIEWED'):self.run_review(review=r)
        r['logical_anchor']=None
        self.assertIsNone(self.run_review(review=r)['logical_anchor_fingerprint'])
    def test_recipient_mention_not_primary_or_delivery(self):
        r=copy.deepcopy(self.review);claim=next(c for c in r['claims'] if c['field']=='recipients/1')
        claim['basis']='mentioned_in_text'
        with self.assertRaisesRegex(ReviewHold,'CLAIM_BASIS_NOT_EXACT'):self.run_review(review=r)
    def test_uncertain_confidence_cannot_verify(self):
        r=copy.deepcopy(self.review);r['claims'][0]['confidence']='candidate_only'
        with self.assertRaisesRegex(ReviewHold,'CLAIM_NOT_SOURCE_REVIEWED'):self.run_review(review=r)
    def test_historical_uoou_audit_synthetic_equivalent_949_chars(self):
        # Supplied external audit: real ÚOOÚ 16.12 has 949 native chars
        # including broken mapping/control; no exact PDF/text cached here.
        # This synthetic equivalent is NOT a reconstruction of actual text.
        garbage=('A�'*238)[:949]
        self.assertEqual(len(garbage),949)
        ex=copy.deepcopy(self.extract);ex['pages']=[self.page(garbage)]
        with self.assertRaisesRegex(ReviewHold,'PAGE_UNREADABLE'):self.run_review(extract=ex)
    def test_attachment_parent_and_index_reviewed_as_scalar(self):
        row=copy.deepcopy(self.row);row['parent_document_id']='doc-synthetic-parent';row['annex_index']=2
        review=copy.deepcopy(self.review);review['metadata_sha256']=sha(seal(row));review['claims']=self.claims(row)
        self.assertEqual(self.run_review(row,review=review)['status'],'source_review_validated')
if __name__=='__main__':unittest.main()
