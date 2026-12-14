"""Bounded read-only inspection of a specifically reviewed signed original.

No generic multi-revision exemption. A byte identity is a routing pin, not
content approval. Production requires the ordinary independent repair receipts,
authenticated policy, all historical revision scans and final exact release.
"""
import hashlib
import re
import subprocess
import os

ID = "doc-cz-os-pro-2026-09-14-15-nt-3104-2026"
PATH = "documents/report-04082026-010/90-os-prostejov-15-nt-3104-2026-2026-09-14.pdf"
SHA = "f23e5e35c49f919fbb850afcf64b5e328ef9174d4612b86b2a9b0b7847fed2be"
SIZE = 200984
PAGES = 1

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def exact_candidate(row, digest):
    p = row.get("public") or {}
    return (row.get("id") == ID and row.get("release_excluded") is not True
            and p.get("pdf") == PATH and p.get("sha256") == digest == SHA
            and p.get("source_original_sha256") == SHA
            and p.get("verification_status") == "verified_byte_identical_original"
            and p.get("source_public_size_bytes") == SIZE
            and p.get("source_public_page_count") == PAGES)

def revision_prefixes(raw):
    import fitz
    if not raw.startswith(b"%PDF-") or len(raw)>64*1024*1024:
        raise ValueError("signed original envelope")
    eof = list(re.finditer(rb"%%EOF",raw))
    marks = list(re.finditer(rb"startxref[ \t\r\n]+(\d+)[ \t\r\n]+%%EOF",raw))
    if not 2 <= len(marks) <= 16 or [m.end() for m in marks] != [m.end() for m in eof]:
        raise ValueError("signed original revision marker coverage")
    if raw[marks[-1].end():].strip():
        raise ValueError("signed original trailing payload")
    previous_offset=None
    previous_end=0
    prefixes=[]
    budget=0
    for i,m in enumerate(marks):
        off=int(m.group(1))
        if not previous_end <= off < m.start():
            raise ValueError("signed original xref offset")
        tail=raw[off:off+2048]
        if not (tail.startswith(b"xref") or (re.match(rb"\d+\s+\d+\s+obj\b",tail)
                and re.search(rb"/Type\s*/XRef\b",tail))):
            raise ValueError("signed original xref target")
        end=m.end()
        while end<len(raw) and raw[end] in b" \t\r\n":end+=1
        if i==len(marks)-1:end=len(raw)
        budget+=end
        if budget>128*1024*1024:raise ValueError("signed original revision budget")
        prefix=raw[:end]
        with fitz.open(stream=prefix,filetype="pdf") as doc:
            if doc.is_repaired or doc.is_encrypted or doc.page_count!=PAGES:
                raise ValueError("signed original revision parse")
            kind,value=doc.xref_get_key(-1,"Prev")
            if previous_offset is None:
                if kind!="null":raise ValueError("signed original initial xref")
            elif kind!="int" or int(value)!=previous_offset:
                raise ValueError("signed original xref chain")
        prefixes.append(prefix)
        previous_offset=off
        previous_end=end
    return prefixes

def verify_full_signature(path,raw):
    import fitz
    # pdfsig is included in the existing pinned poppler-utils runtime.
    # No certificate trust claim: -nocert validates the mathematical signature.
    proc=subprocess.run(["pdfsig","-nocert",str(path)],stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE,timeout=60,env={**os.environ,"LC_ALL":"C"})
    if proc.returncode!=0 or len(proc.stdout)>65536:
        raise ValueError("signed original signature tool failed")
    text=proc.stdout.decode("utf-8",errors="strict")
    with fitz.open(stream=raw,filetype="pdf") as doc:
        full=[]
        for n in range(1,doc.xref_length()):
            try:kind,value=doc.xref_get_key(n,"ByteRange")
            except Exception:continue
            if kind!="array":continue
            values=[int(v) for v in re.findall(r"\d+",value)]
            if len(values)==4:
                x,y,z,w=values
                if x==0 and 0<y<z<len(raw) and z+w==len(raw):
                    full.append((y,z))
    if len(full)!=1:
        raise ValueError("signed original full byte range")
    y,z=full[0]
    if re.fullmatch(rb"<[0-9a-fA-F]+>",raw[y:z]) is None:
        raise ValueError("signed original signature Contents gap")
    target=f"Signed Ranges: [0 - {y}], [{z} - {len(raw)}]"
    blocks=re.split(r"(?m)^Signature #[0-9]+:[ \t]*$",text)[1:]
    if sum(re.search(r"(?m)^\s*- "+re.escape(target)+r"[ \t]*$",b) is not None and
           re.search(r"(?m)^\s*- Total document signed[ \t]*$",b) is not None and
           re.search(r"(?m)^\s*- Signature Validation: Signature is Valid\.[ \t]*$",b) is not None
           for b in blocks)!=1:
        raise ValueError("signed original full signature not verified")

def sealed_v2_pdf_snapshot(raw, digest):
    # Metadata-only baseline validators run without PDF decoding dependencies.
    # Load the existing kernel-sealed implementation only when scanning bytes.
    from publication_redaction import sealed_v2_pdf_snapshot as seal
    return seal(raw,digest)


def scan(raw,inspect):
    """Scan every exact prefix using the caller's existing authenticated audit.

    inspect(path, checked_revision_prefix=True) may relax only the already
    independently proven envelope. It must still enforce all privacy/structure
    gates. No synthetic one-revision flag or mutable intermediate PDF.
    """
    if len(raw)!=SIZE or sha(raw)!=SHA:
        raise ValueError("signed original outside exact routing pin")
    prefixes=revision_prefixes(raw)
    with sealed_v2_pdf_snapshot(raw,SHA) as path:
        verify_full_signature(path,raw)
    result=None
    for prefix in prefixes:
        with sealed_v2_pdf_snapshot(prefix,sha(prefix)) as path:
            facts=inspect(path,checked_revision_prefix=True)
        if (facts.get("page_count")!=PAGES
            or facts.get("qpdf_structurally_valid") is not True
            or facts.get("pdf_revision_markers_bound") is not True
            or facts.get("machine_privacy_status") not in
                ("NO_OBVIOUS_HIGH_RISK_PATTERN","FLAGGED_FOR_HUMAN_CONTENT_REVIEW")
            or facts.get("decoded_stream_scan_ok") is not True
            or any(facts.get(k)!=[] for k in ("known_private_identifier_hits",
                "decoded_object_private_identifier_hits","suspicious_metadata_keys",
                "xmp_known_private_identifier_hits"))
            or facts.get("xmp_suspicious") is not False
            or facts.get("non_whitespace_prefix_before_pdf_header") is not False
            or facts.get("non_whitespace_suffix_after_pdf_eof") is not False
            or any(facts.get(k)!=0 for k in ("embedded_file_count","inline_image_stream_count",
                "file_attachment_annotation_count","associated_file_reference_count","embedded_file_object_count"))):
            raise ValueError("signed original historical revision failed authenticated audit")
        result=facts
    if result is None or result.get("pdf_single_revision_only") is not False:
        raise ValueError("signed original final revision facts")
    return {**result,"pdf_signed_original_revisions_verified":True,
            "pdf_signed_original_revision_count":len(prefixes),
            "pdf_full_signature_math_valid":True,"pdf_certificate_trust_verified":False}


def report_evidence(facts, checks):
    """Report the actual revision facts, not a fictional single-revision pass."""
    if checks.get("pdf_signed_original_revisions_verified") is not True:
        return {}
    return {"pdf_single_revision_only": facts["pdf_single_revision_only"],
            "pdf_signed_original_revision_count": facts["pdf_signed_original_revision_count"],
            "pdf_full_signature_math_valid": facts["pdf_full_signature_math_valid"],
            "pdf_certificate_trust_verified": facts["pdf_certificate_trust_verified"]}


def exceptional_report_row(row):
    """Only the exact signed original and its canonical compatibility alias."""
    alias = row.get("compatibility_copy")
    return (type(alias) is bool
            and row.get("published_path") == ("web/" if alias else "") + PATH
            and row.get("source_web_path") == PATH
            and row.get("registered") is True
            and row.get("registry_ids") == [ID]
            and row.get("verification_statuses") == ["verified_byte_identical_original"]
            and row.get("derivative") is False
            and row.get("sha256") == SHA
            and type(row.get("page_count")) is int and row["page_count"] == PAGES
            and row.get("pdf_single_revision_only") is False
            and type(row.get("pdf_signed_original_revision_count")) is int
            and row["pdf_signed_original_revision_count"] == 5
            and row.get("pdf_full_signature_math_valid") is True
            and row.get("pdf_certificate_trust_verified") is False)
