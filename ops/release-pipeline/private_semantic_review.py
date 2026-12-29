"""Private, read-only exact-source documentary admission. Not an OCR engine,
legal classifier, publishing authority, duplicate merger, or second database.
All text and quotes remain in the existing owner-only receipt zone.
Trusted digests must originate outside this module from the authenticated
existing Publisher review transport. Never accept them from candidate JSON.
"""
import hashlib
import json
import re
import unicodedata
from datetime import date
from pathlib import Path

SCHEMA = 'cannainsider-private-semantic-review-v1'
EXTRACTION = 'cannainsider-private-page-extraction-v1'
NORMALIZATION = 'unicode-nfc-whitespace-v1'
SHA = re.compile(r'[a-f0-9]{64}\Z')
TYPES = frozenset(('state_record','user_submission','state_record_attachment','appeal',
                   'official_response','user_submission_attachment','court_order',
                   'alliance_submission','private_institution_reply','author_analysis'))
SIDES = frozenset(('incoming_from_state_or_public_institution','outgoing_from_user_or_alliance',
                   'incoming_from_private_institution','unclassified'))
ROLES = frozenset(('primary','copy','simultaneous','through'))
PURPOSE_TYPES = frozenset(('challenge','criminalReport','decision','delay','infoRequest','infoResponse','notification','procedureRequest','reviewRequest','supplement'))
REVIEWED_FIELDS = ('document_type','user_title','title_en','submission_side','institution_id',
                   'reference','issue_date','received_date','timeline_date','timeline_date_basis',
                   'submission_side_basis','author_cs','author_en',
                   'recipients','case_ids','topics','relations','parent_document_id','annex_index','purpose_evidence_v1')
REQUIRED = frozenset(('document_type','user_title','title_en','submission_side'))
ARRAY = frozenset(('recipients','case_ids','topics','relations'))
MAX_PAGES = 1000
MAX_PAGE_TEXT = 1_000_000
MAX_TEXT = 16_000_000
MAX_SPAN = 1200
MAX_CLAIMS = 4096

class ReviewHold(ValueError):
    """Only this document is held; message contains no source text or PII."""

def req(ok, code):
    if not ok:
        raise ReviewHold(code)

def sha(b):
    return hashlib.sha256(b).hexdigest()

def seal(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def same(a,b):
    return seal(a) == seal(b)

def keys(obj, names):
    return isinstance(obj,dict) and set(obj)==set(names.split())

def normalized(text):
    return ' '.join(unicodedata.normalize('NFC',text).split())

def native_quality(text):
    """Conservative screening only. Good scores never prove OCR correctness."""
    visible=[c for c in text if not c.isspace()]
    bad=sum(unicodedata.category(c) in ('Cc','Cf','Co','Cs','Cn') or c=='\ufffd' for c in visible)
    word_units=sum(c.isalnum() for c in visible)
    return {'visible':len(visible),'bad':bad,'alnum':word_units,
            'screen_pass':bool(visible) and bad==0 and word_units>=min(12,len(visible))
                           and word_units*3>=len(visible)}


def make_extraction_candidate(pdf, expected_sha, expected_pages, *, extractor_id, ocr_page=None):
    """Call only *inside the already approved isolated private runner* after
    authenticated structural preflight has verified these exact bytes/pages.
    Returns unreviewed candidate page evidence. No OCR dependency/platform is
    installed here. Optional OCR callback consumes transient exact grayscale
    raster and returns text; its engine/version belongs in authenticated
    extractor_id. Absence of OCR does NOT fabricate recognized text.
    """
    import fitz
    req(isinstance(pdf,bytes) and 0<len(pdf)<=64*1024*1024 and sha(pdf)==expected_sha,
        'EXTRACTION_PDF_IDENTITY')
    req(type(expected_pages) is int and 0<expected_pages<=MAX_PAGES,'PAGE_COUNT_UNAVAILABLE')
    req(isinstance(extractor_id,str) and 0<len(extractor_id)<=256,'EXTRACTOR_IDENTITY_MISSING')
    pages=[];total=0
    with fitz.open(stream=pdf,filetype='pdf') as doc:
        req(not doc.is_encrypted and not doc.is_repaired and doc.page_count==expected_pages,
            'EXTRACTION_PARSER_MISMATCH')
        for n,page in enumerate(doc,1):
            # Bounded deterministic grayscale raster. Reduce scale for very
            # large page dimensions rather than unbounded memory. No file write.
            w,h=page.rect.width,page.rect.height
            req(0<w<=10000 and 0<h<=10000 and w*h<=20_000_000,'RENDER_BUDGET')
            scale=min(2.0,(3_800_000/(w*h))**0.5)
            pix=page.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csGRAY,alpha=False)
            req(0<pix.width*pix.height<=4_000_000 and len(pix.samples)<=4_000_000,'RENDER_BUDGET')
            raster=pix.samples
            raster_sha=sha(seal({'pixel_format':'gray8','width':pix.width,'height':pix.height})+b'\0'+raster)
            text=page.get_text();method='native'
            req(isinstance(text,str) and len(text)<=MAX_PAGE_TEXT,'TEXT_BUDGET_EXCEEDED')
            if not native_quality(text)['screen_pass'] and ocr_page is not None:
                candidate=ocr_page(n,pix.width,pix.height,raster,raster_sha)
                req(isinstance(candidate,str) and len(candidate)<=MAX_PAGE_TEXT,'OCR_CANDIDATE_SHAPE')
                text=candidate;method='ocr'
            total+=len(text)
            req(total<=MAX_TEXT,'TEXT_BUDGET_EXCEEDED')
            pages.append({'page':n,'render_sha256':raster_sha,'text':text,
                          'text_sha256':sha(text.encode()),'method':method,
                          'visual_review':'unresolved','quality':native_quality(text)})
    return {'schema':EXTRACTION,'pdf_sha256':expected_sha,'page_count':expected_pages,
            'normalization':NORMALIZATION,'extractor':extractor_id,'pages':pages}

def page_extraction(pdf_sha, expected_pages, record, trusted_extraction_sha):
    req(isinstance(pdf_sha,str) and SHA.fullmatch(pdf_sha),'INVALID_PDF_IDENTITY')
    req(type(expected_pages) is int and 0<expected_pages<=MAX_PAGES,'PAGE_COUNT_UNAVAILABLE')
    req(isinstance(trusted_extraction_sha,str) and SHA.fullmatch(trusted_extraction_sha)
        and sha(seal(record))==trusted_extraction_sha,'UNAUTHENTICATED_EXTRACTION')
    req(keys(record,'schema pdf_sha256 page_count normalization extractor pages')
        and record['schema']==EXTRACTION and record['pdf_sha256']==pdf_sha
        and record['page_count']==expected_pages and record['normalization']==NORMALIZATION
        and isinstance(record['extractor'],str) and 0<len(record['extractor'])<=256
        and isinstance(record['pages'],list) and len(record['pages'])==expected_pages,
        'EXTRACTION_IDENTITY_MISMATCH')
    all_text=[]; qualified=[]; total=0
    for i,p in enumerate(record['pages'],1):
        req(keys(p,'page render_sha256 text text_sha256 method visual_review quality')
            and type(p['page']) is int and p['page']==i
            and isinstance(p['render_sha256'],str) and SHA.fullmatch(p['render_sha256'])
            and isinstance(p['text'],str) and len(p['text'])<=MAX_PAGE_TEXT
            and isinstance(p['text_sha256'],str) and sha(p['text'].encode())==p['text_sha256'],
            'PAGE_ARTIFACT_MISMATCH')
        total+=len(p['text'])
        req(total<=MAX_TEXT,'TEXT_BUDGET_EXCEEDED')
        method=p['method']; q=native_quality(p['text'])
        req(p['visual_review'] in ('confirmed','blank_confirmed','nontext_confirmed','short_text_confirmed','unresolved'),
            'UNKNOWN_PAGE_REVIEW_STATUS')
        req(p['quality']==q,'PAGE_QUALITY_METRIC_MISMATCH')
        if method in ('blank','non_text'):
            req(not normalized(p['text']) and p['visual_review']==('blank_confirmed' if method=='blank' else 'nontext_confirmed'),'BLANK_NOT_CONFIRMED')
            qualified.append(False)
        elif method in ('native','ocr','visual_transcription'):
            # Native layer can be garbled or only a signature block. Even a
            # high heuristic score needs authenticated page-level visual review.
            req((q['screen_pass'] and p['visual_review']=='confirmed') or (0<q['visible']<=12 and q['bad']==0 and q['alnum']>0 and p['visual_review']=='short_text_confirmed'),'PAGE_UNREADABLE_OR_UNREVIEWED')
            qualified.append(True)
        else:
            raise ReviewHold('UNRESOLVED_PAGE_EXTRACTION')
        all_text.append(normalized(p['text']))
    req(any(qualified),'NO_QUALIFIED_DOCUMENT_TEXT')
    return {'pages':record['pages'],'qualified':qualified,
            # Whitespace/page break variation intentionally ignored. This is a
            # versioned *candidate fingerprint*, NOT legal document identity.
            'text_fingerprint':sha((NORMALIZATION+'\0'+' '.join(x for x in all_text if x)).encode())}

def quote_witness(w, page_state):
    req(keys(w,'page start end quote quote_sha256 text_sha256 render_sha256'),
        'WITNESS_SHAPE')
    n=w['page']
    req(type(n) is int and 1<=n<=len(page_state['pages']),'WITNESS_PAGE_OUT_OF_RANGE')
    req(page_state['qualified'][n-1],'WITNESS_PAGE_NOT_QUALIFIED')
    p=page_state['pages'][n-1]
    a,b=w['start'],w['end']
    req(type(a) is int and type(b) is int and 0<=a<b<=len(p['text'])
        and b-a<=MAX_SPAN,'WITNESS_SPAN_OUT_OF_RANGE')
    req(isinstance(w['quote'],str) and normalized(w['quote'])
        and p['text'][a:b]==w['quote'] and sha(w['quote'].encode())==w['quote_sha256']
        and w['text_sha256']==p['text_sha256'] and w['render_sha256']==p['render_sha256'],
        'WITNESS_NOT_EXACT_PAGE_SPAN')

def assertions(row):
    req(isinstance(row,dict),'METADATA_SHAPE')
    req(row.get('document_type') in TYPES,'TYPE_UNRESOLVED_OR_UNSUPPORTED')
    req(row.get('submission_side') in SIDES,'DIRECTION_UNRESOLVED_OR_UNSUPPORTED')
    for f in ('user_title','title_en'):
        req(isinstance(row.get(f),str) and 0<len(row[f].strip())<=1000,'TITLE_UNRESOLVED')
    for f in ('issue_date','received_date','timeline_date'):
        v=row.get(f)
        if v is not None:
            try: valid=isinstance(v,str) and date.fromisoformat(v).isoformat()==v
            except ValueError: valid=False
            req(valid,'INVALID_DATE')
    expected={}
    for field in REVIEWED_FIELDS:
        val=row.get(field)
        if field=='purpose_evidence_v1' and val is not None:
            req(keys(val,'basis pdf_sha256 components') and val['basis']=='source_page_review'
                and val['pdf_sha256']==(row.get('public') or {}).get('sha256')
                and isinstance(val['components'],list) and 0<len(val['components'])<=16,
                'PURPOSE_EVIDENCE_SHAPE')
            used=set()
            for i,component in enumerate(val['components']):
                req(keys(component,'type subtype label_cs page') and component['type'] in PURPOSE_TYPES
                    and isinstance(component['subtype'],str) and re.fullmatch(r'[a-z0-9_]{1,100}',component['subtype'])
                    and isinstance(component['label_cs'],str) and 0<len(component['label_cs'].strip())<=200
                    and type(component['page']) is int and component['page']>0,
                    'PURPOSE_COMPONENT_SHAPE')
                k=(component['type'],component['subtype'])
                req(k not in used,'DUPLICATE_PURPOSE_COMPONENT');used.add(k)
                expected[f'{field}/components/{i}']=component
        elif field in ARRAY:
            req(val is None or isinstance(val,list),'ARRAY_METADATA_SHAPE')
            if val:
                for i,item in enumerate(val):
                    if field=='recipients':
                        req(isinstance(item,dict) and item.get('role') in ROLES
                            and isinstance(item.get('institution_id'),str)
                            and bool(item['institution_id'].strip()),'INVALID_RECIPIENT_ROLE')
                    expected[f'{field}/{i}']=item
            else:
                expected[field]=None
        else:
            expected[field]=val if val not in (None,'') else None
    req(len(expected)<=MAX_CLAIMS,'CLAIM_LIMIT')
    return expected

def allowed_basis(field, value):
    """Distinguish own identification from cited/related identifiers and
    roles from mention or actual dispatch. A basis is a human review assertion
    bound to evidence, not a machine-derived legal finding."""
    if field=='reference': return {'self_identifier','related_reference_not_self'}
    if field.startswith('recipients/'):
        return {{'primary':'explicit_primary_recipient','copy':'explicit_copy_recipient',
                 'simultaneous':'explicit_parallel_recipient','through':'explicit_through_recipient'}[value['role']]}
    if field.startswith('case_ids/'): return {'explicit_case_membership_not_own_identity'}
    if field.startswith('relations/'): return {'reviewed_recorded_relationship_not_outcome'}
    if field.startswith('purpose_evidence_v1/components/'): return {'reviewed_document_function'}
    if field.startswith('topics/'): return {'reviewed_topic_context'}
    return { {'document_type':'reviewed_document_function','user_title':'descriptive_title_from_source',
              'title_en':'reviewed_translation','submission_side':'documented_direction_not_delivery',
              'institution_id':'reviewed_institution_context','issue_date':'explicit_issue_date',
              'received_date':'documented_received_date','timeline_date':'reviewed_context_date',
              'timeline_date_basis':'reviewed_context_date','author_cs':'reviewed_author_not_dispatch',
              'author_en':'reviewed_author_not_dispatch','submission_side_basis':'documented_direction_not_delivery',
              'parent_document_id':'reviewed_attachment_parent','annex_index':'reviewed_attachment_number'}.get(field,'reviewed_source_context') }


def review_semantics(row, pdf_sha, expected_pages, extraction, reviewed,
                     *, trusted_extraction_sha, trusted_review_sha, existing=()):
    """Pure review gate. Digests come from authenticated transport/owner
    authority, not the proof object. Never returns READY or publication true.
    'existing' is a bounded read-only view of exact existing private receipts;
    it is NOT an authoritative new index. The caller must reconcile matches.
    """
    state=page_extraction(pdf_sha,expected_pages,extraction,trusted_extraction_sha)
    row_sha=sha(seal(row))
    req(isinstance(trusted_review_sha,str) and SHA.fullmatch(trusted_review_sha)
        and sha(seal(reviewed))==trusted_review_sha,'UNAUTHENTICATED_SOURCE_REVIEW')
    req(keys(reviewed,'schema pdf_sha256 extraction_sha256 metadata_sha256 claims logical_anchor consideration')
        and reviewed['schema']==SCHEMA and reviewed['pdf_sha256']==pdf_sha
        and reviewed['extraction_sha256']==trusted_extraction_sha
        and reviewed['metadata_sha256']==row_sha and
        isinstance(reviewed['claims'],list),'REVIEW_BINDING_MISMATCH')
    e=assertions(row);seen=set();bases={}
    for claim in reviewed['claims']:
        req(keys(claim,'field value status confidence basis witnesses reason')
            and isinstance(claim['field'],str) and claim['field'] in e
            and claim['field'] not in seen and same(claim['value'],e[claim['field']])
            and isinstance(claim['reason'],str) and 0<len(claim['reason'].strip())<=1000
            and isinstance(claim['witnesses'],list) and len(claim['witnesses'])<=8,
            'CLAIM_NOT_EXACT_REVIEWED_VALUE')
        field=claim['field'];seen.add(field);status=claim['status'];bases[field]=claim['basis']
        if claim['value'] is None or (field=='submission_side' and claim['value']=='unclassified'):
            req((field not in REQUIRED or field=='submission_side') and status=='unknown' and claim['confidence']=='unresolved' and claim['basis']=='unknown' and not claim['witnesses'],
                'UNKNOWN_VALUE_NOT_EXPLICIT')
        else:
            # Reviewer's interpretation is authenticated and quote-bound, not
            # machine-proved legal semantics. No title-only/candidate accept.
            req(status=='source_reviewed' and claim['confidence']=='confirmed_source_context' and claim['witnesses'],'CLAIM_NOT_SOURCE_REVIEWED')
            req(isinstance(claim['basis'],str) and claim['basis'] in allowed_basis(field,claim['value']),'CLAIM_BASIS_NOT_EXACT_ROLE_OR_IDENTITY')
            for witness in claim['witnesses']:
                quote_witness(witness,state)
            if field.startswith('purpose_evidence_v1/components/'):
                req(any(w['page']==claim['value']['page'] for w in claim['witnesses']),'PURPOSE_PAGE_NOT_WITNESSED')
    req(seen==set(e),'MISSING_FIELD_REVIEW')
    # Logical anchor only from already reviewed fields, no title/date fallback.
    anchor=reviewed['logical_anchor']
    fields=('institution_id','reference','issue_date','document_type')
    expected_anchor={k:e[k] for k in fields}
    if anchor is not None:
        req(all(isinstance(expected_anchor[k],str) and expected_anchor[k].strip() for k in fields)
            and same(anchor,expected_anchor) and bases.get('reference')=='self_identifier','LOGICAL_ANCHOR_NOT_REVIEWED')
        anchor_fingerprint=sha(seal({k:normalized(v) for k,v in anchor.items()}))
    else: anchor_fingerprint=None
    req(reviewed['consideration']=='source_reviewed_not_release_authorized','UNRESOLVED_REVIEW_CONSIDERATION')
    req(isinstance(existing,(tuple,list)) and len(existing)<=20_000,'DUPLICATE_CONTEXT_LIMIT')
    matches=[]
    for old in existing:
        req(keys(old,'id pdf_sha256 text_fingerprint logical_anchor_fingerprint') and
            isinstance(old['id'],str) and isinstance(old['pdf_sha256'],str) and SHA.fullmatch(old['pdf_sha256'])
            and isinstance(old['text_fingerprint'],str) and SHA.fullmatch(old['text_fingerprint'])
            and (old['logical_anchor_fingerprint'] is None or
                 isinstance(old['logical_anchor_fingerprint'],str) and SHA.fullmatch(old['logical_anchor_fingerprint'])),
            'DUPLICATE_CONTEXT_SHAPE')
        reasons=[]
        if old['pdf_sha256']==pdf_sha: reasons.append('exact_bytes')
        if old['text_fingerprint']==state['text_fingerprint']: reasons.append('qualified_text_match_candidate')
        if anchor_fingerprint and old['logical_anchor_fingerprint']==anchor_fingerprint: reasons.append('reviewed_anchor_match_candidate')
        if reasons: matches.append({'id':old['id'],'reasons':reasons})
    # Match never decides duplicate, replacement, publish or no-op.
    return {'schema':SCHEMA,'status':'duplicate_review_required' if matches else 'source_review_validated',
            'pdf_sha256':pdf_sha,'page_count':expected_pages,'metadata_sha256':row_sha,
            'review_sha256':trusted_review_sha,'extraction_sha256':trusted_extraction_sha,
            'semantic_fields_sha256':sha(seal(e)),
            'review_contract_sha256':sha(Path(__file__).read_bytes()),
            'text_fingerprint':state['text_fingerprint'],'logical_anchor_fingerprint':anchor_fingerprint,
            'same_document_candidates':matches,'publication_authorized':False,'published':False,
            'technical_preflight_substituted':False}

def plan_review_work(row, transport_sha, checkpoint=None, *, trusted_checkpoint_sha=None):
    """Incremental backward/forward review routing only. An authenticated
    exact prior checkpoint and same PDF/semantic fields allow reuse.
    The public registry and transport are existing sources, never a new DB.
    This planner makes no network calls, extracts no bytes, publishes nothing.
    Critical unsupported facts are routed for review, not guessed.
    """
    public=row.get('public') if isinstance(row,dict) else None
    h=public.get('sha256') if isinstance(public,dict) else None
    if not isinstance(public,dict) or not public.get('pdf'):
        return 'hold_no_public_pdf'  # historical unverifiable file, not delete
    if not isinstance(h,str) or not SHA.fullmatch(h) or h!=transport_sha:
        return 'hold_transport_identity_mismatch'
    # A missing/doubtful type is itself a review item, not an algorithmic
    # determination. No semantic fields need to be parsed for that routing.
    try: fields=assertions(row)
    except ReviewHold: return 'review_unresolved_fields'
    if checkpoint is None: return 'review_missing'
    req(isinstance(trusted_checkpoint_sha,str) and SHA.fullmatch(trusted_checkpoint_sha)
        and sha(seal(checkpoint))==trusted_checkpoint_sha,'UNAUTHENTICATED_PRIOR_CHECKPOINT')
    if checkpoint.get('schema')!=SCHEMA or checkpoint.get('status')!='source_review_validated' or checkpoint.get('publication_authorized') is not False:
        return 'review_previous_unresolved'
    if checkpoint.get('pdf_sha256')!=h or checkpoint.get('page_count')!=public.get('source_public_page_count'):
        return 're_extract_changed_pdf'
    if checkpoint.get('review_contract_sha256')!=sha(Path(__file__).read_bytes()):
        return 're_review_contract_changed'
    if checkpoint.get('semantic_fields_sha256')!=sha(seal(fields)):
        return 're_review_metadata_changed_reuse_exact_extraction'
    return 'reuse_exact_private_review_not_authorization'
