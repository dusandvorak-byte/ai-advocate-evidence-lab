import hashlib, importlib.util, pathlib, tempfile, unittest
import pymupdf
spec=importlib.util.spec_from_file_location('preflight',pathlib.Path(__file__).resolve().parents[1]/'operator-pdf-preflight.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Preflight(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)
    def create(self,name,active=False):
        p=self.root/name
        with pymupdf.open() as d:
            d.new_page().insert_text((72,72),'Synthetic test only')
            if active: d.xref_set_key(d.pdf_catalog(),'OpenAction','[ 1 0 R /Fit ]')
            d.save(str(p))
        return p
    def test_plain_pdf(self):
        p=self.create('plain.pdf')
        self.assertEqual(m.structure(p)['pages'],1)
        self.assertEqual(m.sha(p),hashlib.sha256(p.read_bytes()).hexdigest())
    def test_active_action_rejected(self):
        with self.assertRaises(ValueError): m.structure(self.create('action.pdf',True))
    def test_wrong_hash_stops_before_scan(self):
        p=self.create('plain.pdf')
        with self.assertRaisesRegex(ValueError,'SHA mismatch'): m.scan(p,'a'*64,self.root/'nonexistent.exe')
    def test_small_input_rejected(self):
        p=self.root/'short.pdf';p.write_bytes(b'%PDF-')
        with self.assertRaises(ValueError): m.sha(p)

if __name__=='__main__':unittest.main()
