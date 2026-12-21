"""Private structural preflight regressions using only synthetic PDFs.

Run explicitly in a provisioned Linux environment with QPDF, Poppler,
PyMuPDF and pypdf. Set CANNAINSIDER_TEST_QPDF_LIBRARY to test the native
QPDFJob backend instead of the CLI. This suite does not grant authorization.
"""
import hashlib
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

import pymupdf

SOURCE = Path(__file__).resolve().parents[1] / 'ops/release-pipeline/private_pdf_preflight.py'
SPEC = importlib.util.spec_from_file_location('private_pdf_preflight', SOURCE)
PRE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(PRE)


class StructuralPreflightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'candidate.pdf'
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72,72), 'Synthetic test content')
            doc.save(self.path)
        self.library = os.getenv('CANNAINSIDER_TEST_QPDF_LIBRARY')

    def check(self, **overrides):
        raw = self.path.read_bytes()
        args = dict(expected_sha=hashlib.sha256(raw).hexdigest(),
                    expected_size=len(raw), declared_pages=1,
                    policy_sha=PRE.sha(PRE.POLICY.read_bytes()),
                    qpdf_library=self.library)
        args.update(overrides)
        try:
            return PRE.inspect_structure(self.path, **args)
        finally:
            self.assertEqual(raw, self.path.read_bytes())

    def test_exact_simple_pdf(self):
        receipt = self.check()
        self.assertEqual(receipt['status'], 'development_preflight_completed')
        self.assertFalse(receipt['publication_authorized'])
        self.assertFalse(receipt['policy_authenticated'])

    def test_incorrect_hash(self):
        with self.assertRaisesRegex(ValueError,'candidate bytes differ'):
            self.check(expected_sha='0'*64)

    def test_incorrect_size(self):
        with self.assertRaisesRegex(ValueError,'candidate bytes differ'):
            self.check(expected_size=1)

    def test_incorrect_policy(self):
        with self.assertRaisesRegex(ValueError,'policy identity mismatch'):
            self.check(policy_sha='0'*64)

    def test_incorrect_page_count(self):
        with self.assertRaisesRegex(ValueError,'page count or parser disagreement'):
            self.check(declared_pages=2)

    def test_invalid_intake(self):
        with self.assertRaisesRegex(ValueError,'missing verified intake'):
            PRE.inspect(self.path,{},policy_sha=PRE.sha(PRE.POLICY.read_bytes()))

    def test_qpdf_actual_rejection(self):
        self.path.write_bytes(b'Not a PDF')
        with self.assertRaisesRegex(ValueError,'external parser rejected or warned'):
            PRE.qpdf_check(str(self.path), library=self.library)

    def test_native_missing_library(self):
        with self.assertRaisesRegex(ValueError,'explicit absolute runtime path'):
            PRE.qpdf_check(str(self.path),library=self.path.parent/'missing.so')

    def test_embedded_file(self):
        out=self.path.with_name('temp.pdf')
        with pymupdf.open(self.path) as doc:
            doc.embfile_add('example.txt', b'not public')
            doc.save(out)
        out.replace(self.path)
        with self.assertRaises(ValueError):
            self.check()

    def test_disallowed_http_uri(self):
        out=self.path.with_name('temp.pdf')
        with pymupdf.open(self.path) as doc:
            doc[0].insert_link({'kind':pymupdf.LINK_URI,'from':pymupdf.Rect(10,10,30,30),'uri':'http://example.test'})
            doc.save(out)
        out.replace(self.path)
        with self.assertRaisesRegex(ValueError,'unsupported .*URI destination'):
            self.check()

    def test_https_requires_context(self):
        out=self.path.with_name('temp.pdf')
        with pymupdf.open(self.path) as doc:
            doc[0].insert_link({'kind':pymupdf.LINK_URI,'from':pymupdf.Rect(10,10,30,30),'uri':'https://example.test'})
            doc.save(out)
        out.replace(self.path)
        self.assertTrue(self.check()['navigation']['uri_context_review_required'])

    def test_trailing_content(self):
        with self.path.open('ab') as stream:
            stream.write(b'not an EOF envelope')
        with self.assertRaisesRegex(ValueError,'invalid final EOF'):
            self.check()


if __name__ == '__main__':
    unittest.main()
