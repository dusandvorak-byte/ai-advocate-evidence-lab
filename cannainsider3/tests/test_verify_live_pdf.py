import hashlib
import io
import unittest
from unittest.mock import patch, MagicMock
import verify_live_pdf as v

class VerifyTests(unittest.TestCase):
    def run_check(self, url=None, digest=None, elapsed=1, status=200):
        payload = b"%PDF-1.4\nsynthetic test only"
        url = url or ("https://" + v.HOST + "/test.pdf")
        digest = digest or hashlib.sha256(payload).hexdigest()
        response = MagicMock()
        response.status = status
        response.headers.get_content_type.return_value = "application/pdf"
        response.read.side_effect = io.BytesIO(payload).read
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch("sys.argv", ["verify", url, digest, "1000"]), patch.object(v.time, "time", return_value=1000+elapsed), patch.object(v.urllib.request, "build_opener", return_value=opener):
            v.main()

    def test_valid(self):
        self.run_check()

    def test_wrong_hash(self):
        with self.assertRaises(SystemExit):
            self.run_check(digest="0"*64)

    def test_deadline(self):
        with self.assertRaises(SystemExit):
            self.run_check(elapsed=121)

    def test_production_rejected(self):
        with self.assertRaises(SystemExit):
            self.run_check(url="https://cannainsider.eu/test.pdf")

    def test_http_failure(self):
        with self.assertRaises(SystemExit):
            self.run_check(status=404)

    def test_redirect_rejected(self):
        self.assertIsNone(v.NoRedirect().redirect_request(None, None, 302, "", {}, "https://cannainsider.eu/"))

if __name__ == "__main__":
    unittest.main()
