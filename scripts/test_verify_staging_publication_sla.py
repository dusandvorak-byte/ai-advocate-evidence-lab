"""Offline regression tests; never contact Cloudflare or execute a publisher."""
import hashlib
import importlib.util
import pathlib
import tempfile
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError

spec = importlib.util.spec_from_file_location("sla", pathlib.Path(__file__).with_name("verify-staging-publication-sla.py"))
sla = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sla)

class PublicationTests(unittest.TestCase):
    def test_preflight_and_verified_bytes(self):
        data = b"%PDF-1.4\nsynthetic test only"
        url = "https://cannainsider-3-staging.openroyalacademy.workers.dev/test.pdf"
        with tempfile.TemporaryDirectory() as d:
            pdf = pathlib.Path(d) / "test.pdf"
            pdf.write_bytes(data)
            args = ["sla", "--pdf", str(pdf), "--sha256", hashlib.sha256(data).hexdigest(), "--url", url, "--", "mock-publisher"]
            for status in (200, 403, 404):
                with self.subTest(status=status), patch("sys.argv", args), patch.object(sla.urllib.request, "build_opener") as build, patch.object(sla.subprocess, "run") as run:
                    response = MagicMock()
                    response.__enter__.return_value = response
                    response.status = 200
                    response.headers.get_content_type.return_value = "application/pdf"
                    response.read.return_value = data
                    opener = build.return_value
                    if status == 404:
                        opener.open.side_effect = [HTTPError(url, 404, "absent", {}, None), response]
                        sla.main()
                        run.assert_called_once()
                    else:
                        opener.open.side_effect = [response] if status == 200 else [HTTPError(url, status, "denied", {}, None)]
                        with self.assertRaises(SystemExit):
                            sla.main()
                        run.assert_not_called()

if __name__ == "__main__":
    unittest.main()
