"""Cross-check parity on benign synthetic PDF fixtures only."""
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


if __name__ == "__main__":
    unittest.main()
