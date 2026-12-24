"""Synthetic-only regression of the active historical appendix materializer."""
from __future__ import annotations
import ast
import hashlib
from pathlib import Path
import tempfile
import unittest

import fitz


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/materialize-redacted-originals-2026-10-16.py"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def source_with_fixture_id() -> bytes:
    with fitz.open() as pdf:
        pdf.new_page(width=595.276, height=841.89).insert_text((72, 72), "SYNTHETIC TEST ONLY")
        pdf.set_metadata({"title": "Synthetic input"})
        return pdf.tobytes(garbage=4, deflate=True)


def tested_function(root: Path, scans: list[tuple[str, str]]):
    # The script's module-level body writes real files. Execute only the exact
    # production function and inject synthetic, hash-pinned fixture inputs.
    module = ast.parse(SCRIPT.read_text("utf-8"))
    function = next(node for node in module.body if isinstance(node, ast.FunctionDef)
                    and node.name == "append_scans")
    globals_ = {"fitz": fitz, "ROOT": root, "SCAN_SPECS": scans, "sha": sha}
    exec(compile(ast.Module(body=[function], type_ignores=[]), str(SCRIPT), "exec"), globals_)
    return globals_["append_scans"]


class DeterministicRedactedPdf(unittest.TestCase):
    def make_scans(self, root: Path):
        (root / "project-memory").mkdir()
        scans = []
        for i, pixel in enumerate((b"\x80\x20\x40", b"\x20\x80\x40")):
            name = f"synthetic-{i}.png"
            image = fitz.Pixmap(fitz.csRGB, 90, 120, pixel * 90 * 120, 0)
            image.save(str(root / name))
            scans.append((name, sha((root / name).read_bytes())))
        return scans

    def test_exact_bytes_pages_and_source_render(self):
        raw = source_with_fixture_id()
        outputs = []
        for _ in range(2):
            # Two independent roots ensure neither output is reused.
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                scans = self.make_scans(root)
                result = tested_function(root, scans)(raw)
                outputs.append(result)
                self.assertEqual(0, len(list((root / "project-memory").iterdir())))
                for rel, digest in scans:
                    self.assertEqual(sha((root / rel).read_bytes()), digest)
        self.assertEqual(sha(outputs[0]), sha(outputs[1]), "Identical inputs changed public SHA")
        self.assertEqual(outputs[0], outputs[1])
        with fitz.open(stream=raw, filetype="pdf") as source, fitz.open(stream=outputs[0], filetype="pdf") as result:
            self.assertEqual(3, len(result))
            self.assertEqual(source.xref_get_key(-1, "ID")[1], result.xref_get_key(-1, "ID")[1])
            self.assertEqual(source[0].get_text(), result[0].get_text())
            self.assertEqual(source[0].get_pixmap().samples, result[0].get_pixmap().samples)
            self.assertEqual([1, 1], [len(result[i].get_images(full=True)) for i in (1, 2)])
            self.assertEqual("Žádost policii 15. 10. 2026 - redigovaný originál + historická příloha 11. 8. 2014", result.metadata["title"])

    def test_scan_hash_mismatch_remains_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scans = self.make_scans(root)
            scans[1] = (scans[1][0], "0" * 64)
            with self.assertRaisesRegex(SystemExit, "Historical scan SHA mismatch"):
                tested_function(root, scans)(source_with_fixture_id())
            self.assertEqual([], list((root / "project-memory").iterdir()))


if __name__ == "__main__":
    unittest.main()
