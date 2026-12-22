"""Canonical Publisher private PDF preflight. Not an approval issuer.

This program checks an already connector-verified candidate. Authenticated
connector readback of policy and source, actual contextual review and owner
consent are separate prerequisites; this script never claims them or writes Git.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
import pymupdf as fitz
from pypdf import PdfReader

POLICY = Path(__file__).with_name('private-pdf-policy.json')
ACTIVE_KEYS = {'OpenAction', 'AA', 'JS', 'JavaScript', 'EmbeddedFiles', 'EmbeddedFile', 'EF', 'AF', 'XFA', 'RichMedia', 'Launch', 'SubmitForm', 'ImportData', 'GoToR', 'Rendition'}
ACTIVE_VALUES = {'/JavaScript', '/Launch', '/SubmitForm', '/ImportData', '/GoToR', '/GoToE', '/Rendition', '/Movie', '/Sound', '/RichMedia', '/EmbeddedFile', '/Filespec'}

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def require(ok, message):
    if not ok:
        raise ValueError(message)

import subprocess
import selectors
import time
import os
import signal

def run_bounded(
    cmd,
    timeout=30,
    stdout_limit=16*1024*1024,
    stderr_limit=1024*1024
):
    if not isinstance(cmd, (list, tuple)) or not cmd:
        raise ValueError("Invalid command")

    deadline = time.monotonic() + timeout

    with subprocess.Popen(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        shell=False,
        start_new_session=True
    ) as process:

        buffers = {
            "stdout": bytearray(),
            "stderr": bytearray()
        }

        limits = {
            "stdout": stdout_limit,
            "stderr": stderr_limit
        }

        try:
            with selectors.DefaultSelector() as selector:

                selector.register(
                    process.stdout,
                    selectors.EVENT_READ,
                    "stdout"
                )

                selector.register(
                    process.stderr,
                    selectors.EVENT_READ,
                    "stderr"
                )

                while selector.get_map():

                    remaining = deadline - time.monotonic()

                    if remaining <= 0:
                        raise TimeoutError("Parser timeout")

                    events = selector.select(remaining)

                    for key, _ in events:

                        name = key.data

                        chunk = os.read(
                            key.fileobj.fileno(), 65536
                        )

                        if not chunk:
                            selector.unregister(key.fileobj)
                            continue

                        if len(buffers[name]) + len(chunk) > limits[name]:
                            raise ValueError(
                                name + " output budget exceeded"
                            )

                        buffers[name].extend(chunk)

            remaining = deadline - time.monotonic()

            if remaining <= 0:
                raise TimeoutError("Parser timeout")

            code = process.wait(timeout=remaining)

            return (
                code,
                bytes(buffers["stdout"]),
                bytes(buffers["stderr"])
            )

        except BaseException:
            # The parser owns a separate session. Terminate the entire group
            # on failure, even if its direct leader has already exited.
            # A caller-enforced aggregate resource envelope remains required.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=10)
            raise

def run(cmd):
    code, stdout, stderr = run_bounded(
        cmd,
        timeout=30,
        stdout_limit=16*1024*1024,
        stderr_limit=1024*1024
    )
    require(
        code == 0 and not stderr.strip(),
        'external parser rejected or warned'
    )
    return stdout

# Explicit native-library backend for environments that ship QPDF but not
# its executable. QPDFJob implements the actual command-line job API.
# Invoke a separate process, retaining the same time and output bounds and
# fail-closed exit-code checks. The caller must attest the runtime separately.
_QPDF_JOB = r"""
import ctypes
import os
import sys
lib = ctypes.CDLL(sys.argv[1])
lib.qpdfjob_run_from_argv.argtypes = [ctypes.POINTER(ctypes.c_char_p)]
lib.qpdfjob_run_from_argv.restype = ctypes.c_int
args = [b"qpdf", b"--check", os.fsencode(sys.argv[2])]
argv = (ctypes.c_char_p * (len(args)+1))(*args, None)
sys.exit(lib.qpdfjob_run_from_argv(argv))
"""

def qpdf_check(path, library=None):
    if library is None:
        run(['qpdf', '--check', path])
        return 'qpdf_cli'
    library = Path(library)
    require(library.is_absolute() and library.is_file(),
            'QPDF library requires explicit absolute runtime path')
    run([sys.executable, '-I', '-c', _QPDF_JOB,
         str(library.resolve(strict=True)), path])
    return 'qpdf_job_c_api'


def revision_envelope(raw):
    require(raw.startswith(b'%PDF-'), 'invalid PDF header')
    require(re.search(rb'%%EOF\s*\Z', raw), 'invalid final EOF')

    # PDF accepts LF, CRLF and bare CR as end-of-line markers. Python re.M
    # only starts lines after LF. Match line boundaries in the original bytes
    # so offsets and the exact binary prefix/revision comparisons never shift.
    def markers(token):
        return list(re.finditer(
            rb'(?:\A|(?<=[\r\n]))' + re.escape(token)
            + rb'[ \t]*(?:\r(?=\n|\Z))?(?=[\r\n]|\Z)', raw
        ))
    ends = markers(b'%%EOF')
    starts = markers(b'startxref')

    require(len(ends) == len(starts), 'revision marker mismatch')

    if len(ends) == 1:
        return 'single_revision', None

    require(len(ends) == 2, 'unsupported revision count')

    prefix = raw[:ends[0].end()]
    suffix = raw[ends[0].end():]

    # Only the narrowly defined hybrid-xref compatibility
    # trailer is eligible. No appended object definitions.
    pattern = (
        rb'\s*xref\s+0\s+0\s+trailer\s*'
        rb'<<\s*/Size\s+(\d+)\s*'
        rb'/Root\s+(\d+)\s+0\s+R\s*'
        rb'/Info\s+(\d+)\s+0\s+R\s*'
        rb'/ID\s*\[\s*<[0-9A-Fa-f]+>\s*'
        rb'<[0-9A-Fa-f]+>\s*\]\s*'
        rb'/Prev\s+(\d+)\s*'
        rb'/XRefStm\s+(\d+)\s*>>\s*'
        rb'startxref\s+(\d+)\s+%%EOF\s*'
    )

    match = re.fullmatch(pattern, suffix)
    require(match is not None, 'unsupported incremental update')

    size, root, info, prev, stream, offset = map(
        int, match.groups()
    )

    require(0 < size <= 20000, 'xref size limit')
    require(0 < root < size and 0 < info < size,
            'invalid trailer references')
    require(0 <= prev < len(prefix), 'invalid Prev offset')
    require(0 <= stream < len(prefix), 'invalid XRefStm offset')
    require(raw[offset:offset+4] == b'xref',
            'invalid final startxref')
    require(offset >= len(prefix), 'invalid final xref position')

    # Bind Prev to the exact startxref of the preceding revision.
    previous_start = re.search(
        rb'startxref\s+(\d+)\s+%%EOF[ \t\r]*\Z',
        prefix
    )

    require(previous_start is not None,
            'missing previous startxref')

    require(int(previous_start.group(1)) == prev,
            'Prev does not match previous startxref')

    require(raw[prev:prev+4] == b'xref',
            'previous xref is not a classic table')

    require(prev != stream,
            'xref stream aliases classic xref')

    # XRefStm must point to an indirect object header,
    # followed by an actual xref stream dictionary.
    require(
        stream > 0
        and prefix[stream-1:stream] in (
            b'\n', b'\r'
        ),
        'XRefStm is not at an object boundary'
    )

    stream_header = re.match(
        rb'(\d+)\s+(\d+)\s+obj\b',
        prefix[stream:]
    )

    require(stream_header is not None,
            'XRefStm does not point to an object')

    stream_number = int(stream_header.group(1))

    require(0 < stream_number < size,
            'xref stream object outside trailer Size')

    stream_start = stream + stream_header.end()

    stream_region = prefix[
        stream_start:min(len(prefix), stream_start + 65536)
    ]

    dictionary_end = re.search(
        rb'\bstream(?:\r\n|\n|\r)',
        stream_region
    )

    require(dictionary_end is not None,
            'xref stream data marker missing')

    dictionary = stream_region[:dictionary_end.start()]

    require(re.search(rb'/Type\s*/XRef\b', dictionary)
            is not None,
            'XRefStm target is not an xref stream')

    require(re.search(rb'/W\s*\[', dictionary)
            is not None,
            'xref stream field widths missing')

    # The final startxref must identify the exact start
    # of the appended compatibility table.
    suffix_start = len(prefix)

    expected_offset = (
        suffix_start + len(suffix) - len(suffix.lstrip())
    )

    require(offset == expected_offset,
            'final startxref does not match appended table')

    return 'hybrid_xref_candidate', prefix


def compare_hybrid_prefix(prefix, final):
    import io

    with fitz.open(stream=prefix, filetype='pdf') as earlier:
        require(not earlier.is_repaired, 'earlier parser repair')
        require(not earlier.is_encrypted, 'earlier encryption')
        require(earlier.embfile_count() == 0,
                'earlier embedded files')
        require(len(earlier) == len(final),
                'revision page count disagreement')

        require(earlier.metadata == final.metadata,
                'revision metadata disagreement')
        require(earlier.get_toc() == final.get_toc(),
                'revision outline disagreement')

        for a, b in zip(earlier, final):
            require(a.get_text() == b.get_text(),
                    'revision text disagreement')
            require(a.rect == b.rect,
                    'revision page geometry disagreement')

            require(0 < a.rect.width <= 10000
                    and 0 < a.rect.height <= 10000
                    and a.rect.width*a.rect.height <= 20000000,
                    'revision rendering budget')

            require(
                sha(a.get_pixmap(alpha=False).samples)
                == sha(b.get_pixmap(alpha=False).samples),
                'revision rendering disagreement'
            )

        require(earlier.xref_length() == final.xref_length(),
                'revision object count disagreement')

        total_decoded = 0

        for i in range(1, earlier.xref_length()):
            old = earlier.xref_object(i, compressed=False)

            if not old or old == 'null':
                continue

            new = final.xref_object(i, compressed=False)

            require(new and new != 'null',
                    'historical object removed')

            tokens = re.findall(
                r'/([^\s/<>()\[\]{}%]+)', old
            )
            tokens = {
                re.sub(r'#([0-9A-Fa-f]{2})',
                       lambda m: chr(int(m.group(1),16)), n)
                for n in tokens
            }

            require(not (tokens & ACTIVE_KEYS)
                    and not ({'/'+n for n in tokens}
                             & ACTIVE_VALUES),
                    'historical active object')

            old_stream = earlier.xref_is_stream(i)
            new_stream = final.xref_is_stream(i)

            require(old_stream == new_stream,
                    'historical stream type changed')

            if old_stream:
                a = earlier.xref_stream(i)
                b = final.xref_stream(i)

                require(a is not None and b is not None,
                        'undecodable historical stream')

                total_decoded += len(a)
                require(total_decoded <= 134217728,
                        'historical decoded budget')

                require(sha(a) == sha(b),
                        'historical decoded stream changed')

            if old != new:
                require(
                    earlier.xref_get_key(i, 'Type')[1]
                    == final.xref_get_key(i, 'Type')[1]
                    == '/XRef',
                    'non-xref historical object changed'
                )

                # Changed xref dictionary still requires
                # independent consistency review.



def check_navigation(doc):
    from urllib.parse import urlsplit

    links = 0
    signatures = 0

    for page in doc:
        require(not list(page.annots() or []),
                'unsupported annotation')

        for widget in page.widgets() or []:
            require(
                widget.field_type == fitz.PDF_WIDGET_TYPE_SIGNATURE,
                'unsupported interactive widget'
            )
            signatures += 1

        for link in page.get_links():
            kind = link.get('kind')

            if kind == fitz.LINK_GOTO:
                require(
                    0 <= link.get('page', -1) < len(doc),
                    'invalid internal destination'
                )

            elif kind == fitz.LINK_URI:
                uri = link.get('uri', '')
                parsed = urlsplit(uri)

                require(
                    parsed.scheme.lower() == 'https'
                    and bool(parsed.hostname)
                    and not parsed.username
                    and not parsed.password
                    and not any(
                        ord(c) < 33 or ord(c) == 127
                        for c in uri
                    ),
                    'unsupported URI destination'
                )
                links += 1

            else:
                raise ValueError('unsupported link action')

    outline = doc.get_toc(simple=False)

    for entry in outline:
        dest = entry[3]
        kind = dest.get('kind', fitz.LINK_NONE)

        require(
            kind in {fitz.LINK_NONE, fitz.LINK_GOTO},
            'unsupported outline action'
        )

        if kind == fitz.LINK_GOTO:
            require(
                1 <= entry[2] <= len(doc),
                'invalid outline destination'
            )

    return {
        'https_links': links,
        'outline_entries': len(outline),
        'signature_widgets': signatures,
        'uri_context_review_required': bool(links),
        'signature_trust_review_required': bool(signatures)
    }



def check_signature_fields(form, raw_size):
    form = form.get_object()
    require('/XFA' not in form, 'XFA form prohibited')

    visited = set()
    signatures = set()
    fields = 0

    def identity(ref, obj):
        indirect = getattr(obj, 'indirect_reference', None)
        if indirect is None:
            indirect = ref
        if hasattr(indirect, 'idnum'):
            return ('indirect', indirect.idnum,
                    indirect.generation)
        return ('direct', id(obj))

    def visit(field, inherited=None, depth=0):
        nonlocal fields

        require(depth <= 32, 'field nesting limit')

        obj = field.get_object()
        key = identity(field, obj)

        require(key not in visited, 'field cycle')
        visited.add(key)

        require(len(visited) <= 10000, 'field count limit')
        require('/AA' not in obj and '/A' not in obj,
                'active form field')

        kind = obj.get('/FT', inherited)
        kids = obj.get('/Kids', [])

        if kind is not None:
            require(kind == '/Sig',
                    'non-signature form field')

        if kind == '/Sig' and '/V' in obj:
            value = obj.raw_get('/V')
            sig = value.get_object()

            require(hasattr(sig, 'get'),
                    'invalid signature dictionary')
            require('/ByteRange' in sig
                    and '/Contents' in sig,
                    'incomplete signature dictionary')

            ranges = sig['/ByteRange']

            require(len(ranges) == 4,
                    'unsupported signature byte ranges')

            numbers = [int(x) for x in ranges]

            require(numbers[0] == 0
                    and numbers[1] > 0
                    and numbers[2] > numbers[1]
                    and numbers[3] > 0
                    and numbers[2] + numbers[3] <= raw_size,
                    'invalid signature byte ranges')

            signatures.add(identity(value, sig))

        if kids:
            for child in kids:
                visit(child, kind, depth + 1)
        else:
            require(kind == '/Sig',
                    'non-signature form field')
            fields += 1

    for field in form.get('/Fields', []):
        visit(field)

    return {
        'signature_fields': fields,
        'signed_values': len(signatures)
    }



def signature_inventory(doc, raw_size):
    found = []

    for xref in range(1, doc.xref_length()):
        if doc.xref_get_key(xref, 'Type')[1] != '/Sig':
            continue

        kind, value = doc.xref_get_key(xref, 'ByteRange')
        contents_kind, contents = doc.xref_get_key(
            xref, 'Contents'
        )

        require(kind == 'array'
                and contents_kind == 'string'
                and bool(contents),
                'incomplete signature object')

        require(
            re.fullmatch(r'\[\s*\d+(?:\s+\d+){3}\s*\]', value)
            is not None,
            'invalid signature ByteRange'
        )

        ranges = [int(x) for x in re.findall(r'\d+', value)]
        a, b, c, d = ranges

        require(a == 0 and b > 0
                and c > b and d > 0
                and c + d <= raw_size,
                'signature ByteRange outside document')

        found.append({
            'xref': xref,
            'byte_range': ranges,
            'covers_document_end': c + d == raw_size
        })

    return found



def check_raw_pdf_actions(reader, max_objects):
    from pypdf.generic import (
        DictionaryObject, ArrayObject,
        IndirectObject, NameObject
    )
    from urllib.parse import urlsplit

    seen_refs = set()
    seen_direct = set()
    nodes = 0
    actions = 0

    known_actions = {
        '/GoTo', '/GoToR', '/GoToE',
        '/Launch', '/Thread', '/URI',
        '/Sound', '/Movie', '/Hide',
        '/Named', '/SubmitForm', '/ResetForm',
        '/ImportData', '/JavaScript',
        '/SetOCGState', '/Rendition',
        '/Trans', '/GoTo3DView'
    }

    allowed_actions = {'/GoTo', '/URI'}

    def validate_action(obj):
        nonlocal actions

        require(isinstance(obj, DictionaryObject),
                'invalid PDF action dictionary')

        kind = str(obj.get('/S', ''))

        require(kind in allowed_actions,
                'unsupported PDF action type')

        require('/Next' not in obj,
                'chained PDF action prohibited')

        if kind == '/URI':
            allowed_keys = {
                '/Type', '/S', '/URI', '/IsMap'
            }

            require(set(obj.keys()) <= allowed_keys,
                    'unexpected URI action keys')

            uri = str(obj.get('/URI', ''))
            parsed = urlsplit(uri)

            require(
                parsed.scheme.lower() == 'https'
                and bool(parsed.hostname)
                and parsed.username is None
                and parsed.password is None
                and not any(
                    ord(c) < 32 or ord(c) == 127
                    for c in uri
                ),
                'unsupported raw URI destination'
            )

            require(not bool(obj.get('/IsMap', False)),
                    'interactive URI map prohibited')

        else:
            require(set(obj.keys()) <= {
                '/Type', '/S', '/D'
            }, 'unexpected GoTo action keys')

            require('/D' in obj,
                    'missing internal destination')

        actions += 1

    def visit(value, depth=0):
        nonlocal nodes

        require(depth <= 128,
                'PDF object nesting limit')

        if isinstance(value, IndirectObject):
            key = (value.idnum, value.generation)

            if key in seen_refs:
                return

            seen_refs.add(key)

            require(len(seen_refs) <= max_objects,
                    'raw PDF reference budget exceeded')

            value = value.get_object()

        if not isinstance(
            value, (DictionaryObject, ArrayObject)
        ):
            return

        key = id(value)

        if key in seen_direct:
            return

        seen_direct.add(key)
        nodes += 1

        require(nodes <= max_objects * 16,
                'raw PDF traversal budget exceeded')

        if isinstance(value, DictionaryObject):

            require('/AA' not in value
                    and '/OpenAction' not in value,
                    'automatic PDF action prohibited')

            action_type = str(value.get('/S', ''))

            if (str(value.get('/Type', '')) == '/Action'
                    or action_type in known_actions):
                validate_action(value)

            if '/A' in value:
                action = value.raw_get('/A').get_object()

                # Structure-element attributes can also use /A.
                # Only action-bearing dictionaries are validated
                # as PDF actions here.
                if (isinstance(action, DictionaryObject)
                        and '/S' in action):
                    validate_action(action)

                elif str(value.get('/Subtype', '')) == '/Link':
                    raise ValueError('invalid link action')

            if str(value.get('/Type', '')) == '/Annot':
                require(
                    str(value.get('/Subtype', ''))
                    in {'/Link', '/Widget'},
                    'unsupported raw annotation subtype'
                )

            for child in value.values():
                visit(child, depth + 1)

        else:
            for child in value:
                visit(child, depth + 1)

    visit(reader.trailer)

    # Also inspect indirect objects outside the reachable
    # document catalog, including compressed objects.
    references = set()

    for generation, objects in reader.xref.items():
        for number in objects:
            if number > 0:
                references.add((number, generation))

    for number in reader.xref_objStm:
        if number > 0:
            references.add((number, 0))

    require(len(references) <= max_objects,
            'raw xref object budget exceeded')

    for number, generation in sorted(references):
        visit(IndirectObject(number, generation, reader))

    return {
        'raw_pdf_action_checks_completed': True,
        'raw_pdf_action_checks': actions,
        'raw_pdf_references': len(seen_refs)
    }


def crosscheck_qpdf_pypdf(path, reader, pages, text_pages):
    """Development-only comparison; does not replace contextual review."""
    require(run(['qpdf', '--show-npages', path]).strip() == str(pages).encode('ascii'),
            'qpdf page count mismatch')
    inventory = json.loads(run(['qpdf', '--json', '--json-key=attachments', path]))
    require(inventory.get('version') == 2 and inventory.get('attachments') == {},
            'qpdf attachment disagreement')
    present = False
    total_bytes = 0
    for page in reader.pages:
        extracted = page.extract_text()
        total_bytes += len(extracted.encode("utf-8"))
        require(total_bytes <= 16 * 1024 * 1024, 'secondary text budget exceeded')
        present = present or bool(extracted.strip())
    require(present == bool(text_pages), 'text extraction disagreement')


def inspect(pdf, intake, *, policy_sha, policy_path=POLICY, qpdf_library=None,
            development_without_poppler=False, publisher_poppler_free=False):
    # This boundary checks receipt shape and exact byte binding. Receipt
    # authenticity is the connector caller's responsibility, not this script's.
    require(intake.get('schema') == 'cannainsider-private-cloud-intake-v1' and intake.get('status') == 'intake_bytes_verified' and intake.get('materialized_bytes_verified') is True and intake.get('connector_snapshot_match') is True, 'missing verified intake')
    candidate = intake['candidate']
    result = inspect_structure(pdf, expected_sha=candidate['sha256'],
        expected_size=candidate['size_bytes'],
        declared_pages=intake['declared_page_count'],
        policy_sha=policy_sha, policy_path=policy_path,
        qpdf_library=qpdf_library, development_without_poppler=development_without_poppler,
        publisher_poppler_free=publisher_poppler_free)
    return {**result, 'document_id':intake['document_id'],
            'source_revision_id':candidate['revision_id']}


def inspect_structure(pdf, *, expected_sha, expected_size, declared_pages,
                      policy_sha, policy_path=POLICY, qpdf_library=None,
                      development_without_poppler=False, publisher_poppler_free=False):
    require(not (development_without_poppler and publisher_poppler_free),
            'cross-check modes are mutually exclusive')
    require(not (development_without_poppler or publisher_poppler_free) or qpdf_library is None,
            'Poppler-free cross-check requires the pinned QPDF CLI')
    # Development structural analysis can run independently without
    # constructing an intake receipt or claiming authenticated approval.
    raw_policy = Path(policy_path).read_bytes()
    require(sha(raw_policy) == policy_sha, 'policy identity mismatch')
    policy = json.loads(raw_policy)
    profile = policy['simple_pdf_profile']
    if publisher_poppler_free:
        require(policy.get('runtime_backend') == 'qpdf-pypdf-pymupdf-poppler-free-v1'
                and 'qpdf_pypdf_text_and_structure_bound' in profile['requires']
                and 'poppler_text_and_structure' not in profile['requires'],
                'policy does not authorize the bound Poppler-free backend')
    else:
        require(not policy.get('runtime_backend'), 'bound policy requires the Publisher backend')
    max_input_bytes = profile['max_bytes']
    require(type(max_input_bytes) is int and max_input_bytes > 0,
            'invalid input byte budget')
    with pdf.open('rb') as input_file:
        raw = input_file.read(max_input_bytes + 1)
    require(len(raw) <= max_input_bytes,
            'input byte budget exceeded')
    require(0 < len(raw) <= profile['max_bytes'] and sha(raw) == expected_sha and len(raw) == expected_size, 'candidate bytes differ')
    revision_profile, prefix = revision_envelope(raw)
    # All parsers read a private immutable Linux memfd snapshot, never the
    # mutable Drive path or a copied file in public Git.
    import fcntl
    fd = os.memfd_create('cannainsider-cloud-pdf', os.MFD_ALLOW_SEALING | getattr(os, 'MFD_CLOEXEC', 0))
    try:
        with os.fdopen(os.dup(fd), 'wb') as f: f.write(raw)
        # Linux UAPI constants from linux/fcntl.h and asm-generic/fcntl.h.
        # Some Linux Python builds omit these names, although the kernel
        # supports them. Always read back all seals; never use an unsealed file.
        require(sys.platform == 'linux', 'Linux sealed snapshot required')
        seals = (getattr(fcntl, 'F_SEAL_WRITE', 0x0008)
                 | getattr(fcntl, 'F_SEAL_GROW', 0x0004)
                 | getattr(fcntl, 'F_SEAL_SHRINK', 0x0002)
                 | getattr(fcntl, 'F_SEAL_SEAL', 0x0001))
        fcntl.fcntl(fd, getattr(fcntl, 'F_ADD_SEALS', 1033), seals)
        require(fcntl.fcntl(fd, getattr(fcntl, 'F_GET_SEALS', 1034)) & seals == seals,
                'snapshot not sealed')
        path = f'/proc/{os.getpid()}/fd/{fd}'
        reader = PdfReader(path, strict=True)
        require(not reader.is_encrypted, 'encrypted PDF')
        require(prefix is not None or '/Prev' not in reader.trailer,
                'unexpected incremental PDF')
        qpdf_backend = qpdf_check(path, library=qpdf_library)
        doc = fitz.open(stream=raw, filetype='pdf')
        try:
            pages = len(doc)
            require(
                doc.xref_length() <= profile['max_objects'],
                'object budget exceeded'
            )
            require(not doc.is_encrypted and not doc.is_repaired and pages == len(reader.pages) == declared_pages and 0 < pages <= profile['max_pages'], 'page count or parser disagreement')
            raw_action_info = check_raw_pdf_actions(
                reader, profile['max_objects']
            )
            if prefix is not None:
                compare_hybrid_prefix(prefix, doc)
            signature_info = {'signature_fields': 0, 'signed_values': 0}
            root = reader.trailer['/Root']; form = root.get('/AcroForm')
            if form is not None:
                form = form.get_object()
                signature_info = check_signature_fields(form, len(raw))
            require(doc.embfile_count() == 0, 'embedded files')
            navigation = check_navigation(doc)
            signature_objects = signature_inventory(doc, len(raw))
            # Object budget already enforced.
            total_decoded = streams = metadata_streams = 0
            # Inspect every xref object's actual dictionary and decode streams.
            # Textual values, metadata, all visible pages and image content are
            # still reviewed in context privately by the publisher.
            for i in range(1, doc.xref_length()):
                obj = doc.xref_object(i, compressed=False)
                if not obj or obj == 'null': continue
                keys = set(doc.xref_get_keys(i)) if obj.lstrip().startswith('<<') else set()
                require(not (keys & ACTIVE_KEYS), 'active or embedded content')
                for name in ('Type', 'Subtype', 'S'):
                    require(doc.xref_get_key(i, name)[1] not in ACTIVE_VALUES, 'active or embedded object')
                # PDF name escapes and nested dictionaries cannot evade the
                # conservative name-token checks. False positives are holds.
                names = re.findall(r'/([^\s/<>()\[\]{}%]+)', obj)
                names = {re.sub(r'#([0-9A-Fa-f]{2})', lambda m: chr(int(m.group(1),16)), n) for n in names}
                require(not (names & ACTIVE_KEYS) and not ({'/'+n for n in names} & ACTIVE_VALUES), 'unsupported active name')
                if doc.xref_is_stream(i):
                    decoded = doc.xref_stream(i)
                    require(decoded is not None, 'undecodable stream')
                    total_decoded += len(decoded); streams += 1
                    require(total_decoded <= profile['max_decoded_bytes'], 'decoded stream budget exceeded')
                    if doc.xref_get_key(i, 'Type')[1] == '/Metadata' or doc.xref_get_key(i, 'Subtype')[1] == '/XML': metadata_streams += 1
            text_pages = 0
            for page in doc:
                require(not list(page.annots() or []), 'unsupported annotation')
                require(0 < page.rect.width <= 10000 and 0 < page.rect.height <= 10000 and page.rect.width * page.rect.height <= 20000000, 'page render budget exceeded')
                page.get_pixmap(matrix=fitz.Matrix(1,1), alpha=False)
                if page.get_text().strip(): text_pages += 1
            if development_without_poppler or publisher_poppler_free:
                crosscheck_qpdf_pypdf(path, reader, pages, text_pages)
                crosscheck = ('qpdf_pypdf_text_and_structure_bound' if publisher_poppler_free
                              else 'qpdf_pypdf_text_and_structure_development')
            else:
                info = run(['pdfinfo', path]).decode('utf-8', 'replace')
                require(re.search(r'^Pages:\s*'+str(pages)+r'\s*$', info, re.M), 'poppler page count mismatch')
                require(run(['pdfdetach','-list',path]).strip() == b'0 embedded files', 'poppler attachment disagreement')
                text = run(['pdftotext','-layout',path,'-'])
                require(bool(text.strip()) == bool(text_pages), 'text extraction disagreement')
                crosscheck = 'poppler_text_and_structure'
            require(sha(Path(path).read_bytes()) == expected_sha, 'sealed bytes differ')
            return {'schema':'cannainsider-cloud-simple-pdf-preflight-v1','status':'development_preflight_completed','candidate_sha256':expected_sha,'candidate_size_bytes':len(raw),'qpdf_backend':qpdf_backend,'policy_sha256':policy_sha,'pages':pages,'decoded_streams':streams,'metadata_streams':metadata_streams,'decoded_bytes':total_decoded,'text_pages':text_pages,'revision_profile':revision_profile,'checks':['qpdf_check','pypdf_strict','pymupdf_no_repair',crosscheck,'sealed_exact_bytes'],'navigation':{
                **navigation,
                **raw_action_info,
                **signature_info,
                'signature_objects':signature_objects,
                'signature_trust_review_required':bool(
                    signature_objects
                    or signature_info['signed_values']
                    or navigation['signature_widgets']
                )
            },'development_candidate':True,'contextual_review_required':True,'policy_authenticated':False,'publication_authorized':False,'published':False}
        finally: doc.close()
    finally: os.close(fd)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pdf',type=Path,required=True);p.add_argument('--intake',type=Path,required=True);p.add_argument('--policy-sha256',required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--policy',type=Path,default=POLICY);p.add_argument('--qpdf-library',type=Path)
    modes = p.add_mutually_exclusive_group()
    modes.add_argument('--development-without-poppler',action='store_true')
    modes.add_argument('--publisher-poppler-free',action='store_true')
    a=p.parse_args()
    try: result=inspect(a.pdf,json.loads(a.intake.read_bytes()),policy_sha=a.policy_sha256,policy_path=a.policy,qpdf_library=a.qpdf_library,development_without_poppler=a.development_without_poppler,publisher_poppler_free=a.publisher_poppler_free)
    except Exception as exc:
        print(json.dumps({'status':'blocked_preflight','error_type':type(exc).__name__,'publication_authorized':False,'published':False}));return 2
    fd=os.open(a.output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'w') as f:json.dump(result,f,sort_keys=True,indent=2);f.write('\n')
    print('development_preflight_completed; not authorization')
    return 0
if __name__=='__main__':raise SystemExit(main())
