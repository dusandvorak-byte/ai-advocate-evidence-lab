"""Restore six historical generator receipts, not PDFs.

The fixed pre-hardening SHA pins were read from successful trusted main run
49191748920, prepare job 151328432410, source 627413c8cb8ecd0b680e13bfe177dc496889760e.
They must agree with the authenticated retained audit, exact public inventory,
original source identity and existing generator-specific validation. No SHA is
inferred from a final output and no original-source pin is changed.
"""
import json
from pathlib import Path

PREFIX = "project-memory/documents-2026-supplement-"
# (supplement, id, independently recorded generated input SHA, source original SHA,
#  generator kind, original pages when explicitly recorded by generator)
PINS = (
    ("2026-10-02-ekk-os-pro", "doc-cz-ekk-2026-10-02-os-pro-procesni-dukazni-navrh",
     "415be4868a90f03f2b8c1db19b7067de5ce7cd4bf83a2528c7c773cc9906a39b",
     "b697024e256b3f3d16fed31c6d0785248f3eec971fd366a00f139592fd00638f", "ekk", 5),
    ("2026-10-02-ekk-os-pro", "doc-cz-ekk-2026-10-02-dukazni-chronologie-kjl-2008-2026",
     "644f9d95264377fd883ac2f8a1829f763dd74309c648ed66d2371795c03024d3",
     "6a54415e26fe4fc36e577329a7883382c656f5e3bcc9946d4f405c61fae26afe", "ekk", 33),
    ("2026-10-03-four-records", "doc-cz-ks-brn-2026-09-03-9-to-315-2026-140",
     "e4fccdcc100d6d90708ceb7c4cb73f8dad0e8ad7cb2592a46e00388c942321a8",
     "e565b7e3bb122f00ff04720f1acce031525c1b9c2a2457a87cdac96055ec64a6", "four", None),
    ("2026-10-03-four-records", "doc-cz-ms-pha-2026-10-02-18-a-17-2026-191",
     "c9986fc36514feb5f603c23a02b74632ff901ff37659658827e27285fe4b9b30",
     "394d9db7e01099561138c77382e162b59810a4fdb77f1114b471fdc2e336f293", "four", None),
    ("2026-10-07-two-state-responses", "doc-cz-ksz-brn-2026-10-01-1-kzn-1079-2026-41",
     "0adb741cabe2a0110534ab2b2bf06c302df869bfe3fd9f0916c63f4a76d86712",
     "f21487295ab845769b9e4a610c7d5fce4f9e7446c3cdc42af8094cf81bdd9f4e", "state", 3),
    ("2026-10-07-two-state-responses", "doc-cz-pcr-pp-2026-10-07-ppr-52605-2-cj-2026-990210-pd",
     "eb46c6954d6f2f8cd90e117b1b0701e27066a27a1d3508a5d2f9cbce89dc1b4d",
     "796deaddb0723757a023dd27d2f88fc97ef525a7a653ebad1da15c4ee38f2c68", "state", 2),
)

def require(ok):
    if not ok:
        raise ValueError("historical generator receipt mismatch")

def one(rows, key):
    matches = [r for r in rows if r.get("id") == key]
    require(len(matches) == 1)
    return matches[0]

def restore(root, registry, hardening, inventory):
    """Call only after verify_baseline authenticates report and complete bytes."""
    root = Path(root)
    require(hardening.get("hard_failure_count") == 0 and hardening.get("hard_failures") == [])
    files = {}
    for supplement, key, generated, original, kind, pages in PINS:
        rel = PREFIX + supplement + ".json"
        path = root / rel
        require(path.is_file() and not path.is_symlink())
        if path not in files:
            files[path] = json.loads(path.read_bytes())
        doc = one(files[path]["documents"], key)
        public = doc["public"]
        final = one(registry["documents"], key)["public"]
        target = public.get("pdf") or public.get("intended_pdf")
        require(target and public.get("source_manifest") == rel and
                public.get("source_original_sha256") == final.get("source_original_sha256") == original and
                public.get("sha256") in (None, generated) and generated != original and
                final.get("pdf") == target and inventory.get(target) == final.get("sha256") == generated)
        rows = [r for r in hardening["documents"] if r.get("id") == key]
        if kind == "ekk":
            # The prior full-build gate verified these clean unchanged copies;
            # there is no hardening row for an unchanged noncandidate.
            require(not rows)
            status = ("verified_text_public_copy_from_complete_extracted_text; "
                      f"original_sha256={original}; original_pages={pages}; "
                      "not_byte_identical_original; graphical_scans_not_reproduced")
            if public.get("public_copy_manifest") is not None:
                manifest = public["public_copy_manifest"]
                require(manifest.get("original_sha256") == original and
                        manifest.get("original_pages_reviewed") == pages and
                        manifest.get("byte_identical_original") is False)
                manifest["public_sha256"] = generated
        else:
            require(len(rows) == 1)
            row = rows[0]
            require(row.get("registered") is True and row.get("public_path") == target and
                    row.get("changed") is False and row.get("input_sha256") == row.get("output_sha256") == generated and
                    row.get("known_private_identifier_hits_after") == [] and
                    row.get("decoded_private_identifier_hits_after") == [])
            status = "verified_deterministic_public_text_copy; not_byte_identical_original; "
            if kind == "state":
                require(public.get("intended_pdf") == target and final.get("source_original_page_count") == pages)
                public["source_original_page_count"] = pages
                status += "complete_extracted_text; "
            status += "source_original_sha256=" + original
        # These fields are the exact metadata previously emitted by the
        # historical generators. Do not copy final status into source status.
        public["pdf"] = target
        public["sha256"] = generated
        public["verification_status"] = status
        if doc.get("justice_slalom"):
            doc["justice_slalom"]["public_sha256"] = generated
    # All receipts verified before any working-source metadata is written.
    for path, data in files.items():
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return len(PINS)
