"""Cross-check parity on benign synthetic PDF fixtures only."""
import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

import fitz
from pypdf import PdfReader

source = Path(__file__).resolve().parents[1] / 'ops/release-pipeline/private_pdf_preflight.py'
spec = importlib.util.spec_from_file_location('preflight', source)
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)


class Crosscheck(unittest.TestCase):
    def make_pdf(self, with_text=False, with_attachment=False, pages=1):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        p = Path(temp.name) / "synthetic.pdf"
        with fitz.open() as doc:
            for page_no in range(pages):
                page = doc.new_page()
                if with_text and page_no == 0:
                    page.insert_text((72, 72), "Synthetic letters only")
            if with_attachment:
                doc.embfile_add("example.txt", b"Benign fixture")
            doc.save(p)
        return p

    def check(self, path, pages, text_pages):
        preflight.crosscheck_qpdf_pypdf(str(path), PdfReader(path, strict=True), pages, text_pages)

    def test_text_and_blank_accepted(self):
        for text in (False, True):
            with self.subTest(text=text):
                p = self.make_pdf(with_text=text, pages=2)
                before = p.read_bytes()
                self.check(p, 2, int(text))
                self.assertEqual(p.read_bytes(), before)

    def test_publisher_backend_marker_on_real_synthetic_pdf(self):
        p = self.make_pdf(with_text=True)
        before = p.read_bytes()
        policy = preflight.POLICY.with_name("private-pdf-policy-publisher-bound.json")
        policy_sha = hashlib.sha256(policy.read_bytes()).hexdigest()
        result = preflight.inspect_structure(
            p, expected_sha=hashlib.sha256(before).hexdigest(),
            expected_size=len(before), declared_pages=1,
            policy_sha=policy_sha, policy_path=policy, publisher_poppler_free=True,
        )
        old_policy_sha = hashlib.sha256(preflight.POLICY.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "policy does not authorize"):
            preflight.inspect_structure(
                p, expected_sha=hashlib.sha256(before).hexdigest(),
                expected_size=len(before), declared_pages=1,
                policy_sha=old_policy_sha, publisher_poppler_free=True,
            )
        self.assertIn("qpdf_pypdf_text_and_structure_bound", result["checks"])
        self.assertNotIn("qpdf_pypdf_text_and_structure_development", result["checks"])
        self.assertIs(result["policy_authenticated"], False)
        self.assertIs(result["publication_authorized"], False)
        self.assertEqual(p.read_bytes(), before)

    def test_wrong_page_count_fails(self):
        p = self.make_pdf()
        with self.assertRaisesRegex(ValueError, 'qpdf page count mismatch'):
            self.check(p, 2, 0)

    def test_benign_attachment_fails_independent_qpdf_check(self):
        p = self.make_pdf(with_attachment=True)
        with self.assertRaisesRegex(ValueError, 'qpdf attachment disagreement'):
            self.check(p, 1, 0)

    def test_text_disagreement_fails(self):
        p = self.make_pdf(with_text=True)
        with self.assertRaisesRegex(ValueError, 'text extraction disagreement'):
            self.check(p, 1, 0)


class RevisionLineEndings(unittest.TestCase):
    def pdf(self, eol):
        raw=bytearray(b'%PDF-1.4'+eol); offsets=[]
        objects=(
            b'<< /Type /Catalog /Pages 2 0 R >>',
            b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
            b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >>',
        )
        for n,body in enumerate(objects,1):
            offsets.append(len(raw))
            raw.extend(eol.join((f'{n} 0 obj'.encode(),body,b'endobj',b'')))
        xref=len(raw);raw.extend(eol.join((b'xref',b'0 4',b'')))
        pad=b' ' if len(eol)==1 else b''
        raw.extend(b'0000000000 65535 f'+pad+eol)
        for offset in offsets: raw.extend(f'{offset:010d} 00000 n'.encode()+pad+eol)
        raw.extend(eol.join((b'trailer',b'<< /Size 4 /Root 1 0 R >>',b'startxref',
                             str(xref).encode(),b'%%EOF',b'')))
        return bytes(raw)

    def test_exact_pdf_envelope_all_pdf_line_endings(self):
        for eol in (b'\n',b'\r\n',b'\r'):
            raw=self.pdf(eol)
            with self.subTest(eol=eol):
                self.assertEqual(preflight.revision_envelope(raw),('single_revision',None))
                temp=tempfile.TemporaryDirectory()
                self.addCleanup(temp.cleanup)
                path=Path(temp.name)/'synthetic-eol.pdf'
                path.write_bytes(raw)
                self.assertEqual(len(PdfReader(path,strict=True).pages),1)
                with fitz.open(path) as doc:
                    self.assertEqual(len(doc),1)
                    self.assertFalse(doc.is_repaired)
                self.assertEqual(path.read_bytes(),raw)

    def test_publisher_read_only_structural_backend_all_pdf_line_endings(self):
        baseline=Crosscheck.make_pdf(self, with_text=True)
        original=baseline.read_bytes()
        marker=original.rindex(b'\nstartxref\n')
        prefix, suffix=original[:marker], original[marker:]
        for eol in (b'\n',b'\r\n',b'\r'):
            raw=prefix+suffix.replace(b'\n',eol)
            with self.subTest(eol=eol), tempfile.TemporaryDirectory() as temp:
                path=Path(temp)/'synthetic-eol.pdf'; path.write_bytes(raw)
                policy=preflight.POLICY.with_name('private-pdf-policy-publisher-bound.json')
                result=preflight.inspect_structure(path, expected_sha=hashlib.sha256(raw).hexdigest(),
                    expected_size=len(raw), declared_pages=1, policy_path=policy,
                    policy_sha=hashlib.sha256(policy.read_bytes()).hexdigest(), publisher_poppler_free=True)
                self.assertEqual(result['revision_profile'],'single_revision')
                self.assertFalse(result['publication_authorized'])
                self.assertEqual(path.read_bytes(),raw)

    def hybrid(self,eol,bogus_prev=False,hidden_tail=False):
        first=eol.join((b'%PDF-1.7',b'9 0 obj',b'<< /Type /XRef /W [1 2 1] >>',b'stream',b'data',b'endstream',b'endobj',b''))
        prev=len(first)
        first+=eol.join((b'xref',b'0 0',b'trailer',b'<< /Size 10 /Root 1 0 R /Info 2 0 R >>',
                       b'startxref',str(prev).encode(),b'%%EOF',b''))
        tail=eol.join((b'xref',b'0 0',b'trailer',
          b'<< /Size 10 /Root 1 0 R /Info 2 0 R /ID [<aa><bb>] /Prev '
          +str(prev+(1 if bogus_prev else 0)).encode()+b' /XRefStm '+str(first.index(b'9 0 obj')).encode()+b' >>',
          b'startxref',str(len(first)).encode(),b'%%EOF',b''))
        return first+tail+(b'NOT-TRAILING-WHITESPACE' if hidden_tail else b'')

    def test_hybrid_offsets_and_invalid_endings_stay_fail_closed(self):
        for eol in (b'\n',b'\r\n',b'\r'):
            with self.subTest(eol=eol):
                raw=self.hybrid(eol)
                mode,prefix=preflight.revision_envelope(raw)
                expected_boundary=raw.index(b'%%EOF')+len(b'%%EOF')+(eol==b'\r\n')
                self.assertEqual((mode,prefix),('hybrid_xref_candidate',raw[:expected_boundary]))
                with self.assertRaisesRegex(ValueError,'Prev does not match'):
                    preflight.revision_envelope(self.hybrid(eol,bogus_prev=True))
                with self.assertRaisesRegex(ValueError,'invalid final EOF'):
                    preflight.revision_envelope(self.hybrid(eol,hidden_tail=True))

    def test_inline_missing_and_excess_revision_still_fail(self):
        bad=(b'%PDF-1.7\rprefix startxref\r0\r%%EOF\r',
             self.pdf(b'\n')+b'%%EOF\n',self.pdf(b'\r')+b'startxref\r0\r%%EOF\r',
             self.pdf(b'\r')+b'startxref\r0\r%%EOF\rstartxref\r0\r%%EOF\r')
        for raw in bad:
            with self.subTest(raw_len=len(raw)),self.assertRaises(ValueError):
                preflight.revision_envelope(raw)


if __name__ == "__main__":
    unittest.main()
