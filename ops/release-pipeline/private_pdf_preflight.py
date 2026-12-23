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



# Exact, separately reviewed historical URI profile. Never use as a generic
# scheme allowlist. Production policy/profile and exact signed-original proof
# must authorize the caller; both parsers also independently bind their input.
_REVIEWED_URI_INPUTS = {
    (222306, "021babfa9d2b5b8a625ded418b646c1522e120466ba134ce851ded2fbe436368"),
    (129416, "635be14ab16965bd9da4e7cc3a71310dd237ed51841f7340d95b9248c863b14e"),
}
_REVIEWED_URI_LINKS = {
    2: (3, 'mailto', '39385b784e6f7b16ad0ef5e5755b51282b9ac0bc7757aa658a55d55adaa48862'),
    4: (5, 'http', 'df00ac34597e28898a4678bdeab830c07cd25755fe696fe8c5b5ef203a312cd6'),
}

def _reviewed_uri_identity(raw):
    require(isinstance(raw, bytes) and (len(raw), sha(raw)) in _REVIEWED_URI_INPUTS,
            'reviewed historical URI exact input mismatch')

def _reviewed_uri_value(uri, spec):
    from urllib.parse import urlsplit
    parsed = urlsplit(uri)
    require(uri.isascii() and all(33 <= ord(c) < 127 for c in uri)
            and parsed.scheme == spec[1] and sha(uri.encode('ascii')) == spec[2]
            and not parsed.query and not parsed.fragment
            and parsed.username is None and parsed.password is None,
            'reviewed historical URI exact destination mismatch')
    if parsed.scheme == 'mailto':
        require(not parsed.netloc and re.fullmatch(r'[A-Za-z0-9._+-]+@konice\.cz', parsed.path),
                'historical mailto requires one reviewed recipient')
    else:
        require(parsed.netloc == 'www.konice.cz' and parsed.path in ('', '/'),
                'historical HTTP requires reviewed root URL')

def _reviewed_raw_uri_bindings(reader):
    from pypdf.generic import DictionaryObject, IndirectObject
    pos = reader.stream.tell()
    try:
        reader.stream.seek(0)
        raw = reader.stream.read(222307)
    finally:
        reader.stream.seek(pos)
    _reviewed_uri_identity(raw)
    require(len(reader.pages) == 1, 'historical URI page count')
    page = reader.pages[0]
    links = {}
    for ref in page.get('/Annots', []):
        obj = ref.get_object()
        if str(obj.get('/Subtype')) != '/Link':
            require(str(obj.get('/Subtype')) == '/Widget' and str(obj.get('/FT')) == '/Sig',
                    'historical URI unrelated annotation')
            continue
        require(isinstance(ref, IndirectObject) and ref.generation == 0
                and ref.idnum in _REVIEWED_URI_LINKS and ref.idnum not in links,
                'historical URI link identity')
        require(set(obj.keys()) == {'/Type','/Subtype','/Rect','/Border','/F','/P','/A'}
                and str(obj.get('/Type')) == '/Annot', 'historical URI link dictionary')
        action_ref = obj.raw_get('/A')
        spec = _REVIEWED_URI_LINKS[ref.idnum]
        require(isinstance(action_ref, IndirectObject) and action_ref.generation == 0
                and action_ref.idnum == spec[0], 'historical URI action identity')
        action = action_ref.get_object()
        require(isinstance(action, DictionaryObject) and set(action.keys()) == {'/S','/URI'}
                and str(action.get('/S')) == '/URI', 'historical URI action dictionary')
        _reviewed_uri_value(str(action.get('/URI')), spec)
        links[ref.idnum] = (id(obj), id(action))
    require(set(links) == set(_REVIEWED_URI_LINKS), 'historical URI complete link set')
    return {action: parent for parent, action in links.values()}

def _reviewed_native_uri_bindings(doc):
    from urllib.parse import urlsplit
    _reviewed_uri_identity(doc.stream)
    require(len(doc) == 1, 'historical URI page count')
    return dict(_REVIEWED_URI_LINKS)

def check_navigation(doc, *, allow_reviewed_legacy_uris=False):
    from urllib.parse import urlsplit

    links = 0
    signatures = 0
    reviewed_links = _reviewed_native_uri_bindings(doc) if allow_reviewed_legacy_uris else {}
    seen_reviewed_links = set()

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

                xref = link.get('xref')
                if xref in reviewed_links:
                    require(xref not in seen_reviewed_links, 'duplicate historical URI link')
                    _reviewed_uri_value(uri, reviewed_links[xref])
                    seen_reviewed_links.add(xref)
                    continue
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

    require(seen_reviewed_links == set(reviewed_links), 'historical URI native complete link set')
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
        **({'reviewed_legacy_uri_links': len(seen_reviewed_links)} if reviewed_links else {}),
        'outline_entries': len(outline),
        'signature_widgets': signatures,
        'uri_context_review_required': bool(links or seen_reviewed_links),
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



def signature_inventory(doc, raw_size, *, verified_absent=()):
    found = []

    for xref in range(1, doc.xref_length()):
        if xref in verified_absent: continue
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



def check_raw_pdf_actions(reader, max_objects, *, allow_reviewed_legacy_uris=False, verified_classic_proof=None):
    require(not (allow_reviewed_legacy_uris and verified_classic_proof is not None),'signature profile exceptions cannot be combined')
    verified_classic_root=classic_raw_action_identity(reader,verified_classic_proof) if verified_classic_proof is not None else None
    from pypdf.generic import (
        DictionaryObject, ArrayObject,
        IndirectObject, NameObject
    )
    from urllib.parse import urlsplit

    reviewed_actions = _reviewed_raw_uri_bindings(reader) if allow_reviewed_legacy_uris else {}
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
                id(obj) in reviewed_actions or (parsed.scheme.lower() == 'https'
                and bool(parsed.hostname)
                and parsed.username is None
                and parsed.password is None
                and not any(
                    ord(c) < 32 or ord(c) == 127
                    for c in uri
                )),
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

            require('/AA' not in value, 'automatic PDF action prohibited')
            if '/OpenAction' in value:
                require(verified_classic_root is not None and value is reader.trailer['/Root'] and signed_xref_ref(reader.trailer.raw_get('/Root'))==verified_classic_root and classic_internal_destination(value,reader),'automatic PDF action prohibited')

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
                    if id(action) in reviewed_actions:
                        require(reviewed_actions[id(action)] == id(value), 'historical URI action has another parent')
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


def crosscheck_qpdf_pypdf(path, reader, pages, text_pages, *, signed_proof=None):
    """Development-only comparison; does not replace contextual review."""
    choose=lambda args: signed_xref_qpdf(path,args,signed_proof) if signed_proof is not None else run(['qpdf',*args,path])
    require(choose(['--show-npages']).strip() == str(pages).encode('ascii'),
            'qpdf page count mismatch')
    inventory = json.loads(choose(['--json', '--json-key=attachments']))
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


import io,re,zlib,hashlib
from pypdf import PdfReader
from pypdf.generic import IndirectObject,DictionaryObject,ArrayObject
import pymupdf as fitz

def signed_xref_digest(b):return hashlib.sha256(b).hexdigest()
def signed_xref_ref(v):
 require(isinstance(v,IndirectObject) and v.generation==0 and 0<v.idnum<=20000,'invalid signed reference');return v.idnum
def signed_xref_keys(obj,exact):require(isinstance(obj,DictionaryObject) and set(map(str,obj.keys()))==set(exact),'unexpected signature dictionary fields')
def signed_xref_markers(raw,t):return list(re.finditer(rb'(?:\A|(?<=[\r\n]))'+re.escape(t)+rb'[ \t]*(?:\r(?=\n|\Z))?(?=[\r\n]|\Z)',raw))
def signed_xref_arr(doc,xref,name):
 typ,value=doc.xref_get_key(xref,name);require(typ=='array' and re.fullmatch(r'\[\s*(?:\d+\s*)+\]',value),'invalid xref integer array');return list(map(int,re.findall(r'\d+',value)))
def signed_xref_intval(doc,n,key):
 t,v=doc.xref_get_key(n,key);require(t=='int' and re.fullmatch(r'\d+',v),'noninteger xref field');return int(v)
def signed_xref_refnum(doc,n,key):
 t,v=doc.xref_get_key(n,key);require(t=='xref' and re.fullmatch(r'[1-9]\d* 0 R',v),'xref reference invalid');return int(v.split()[0])
def signed_xref_zero_array(v):return isinstance(v,ArrayObject) and len(v)==4 and all(float(k)==0 for k in v)
def signed_xref_read_revision(raw):
 require(0<len(raw)<=32*1024*1024 and raw.startswith(b'%PDF-'),'invalid input identity/size');s=signed_xref_markers(raw,b'startxref');e=signed_xref_markers(raw,b'%%EOF');require(len(s)==len(e)==2 and s[0].start()<e[0].start()<s[1].start()<e[1].start(),'unsupported revision count/order');p=raw[:e[0].end()];before=re.fullmatch(rb'startxref\s+(\d{1,10})\s+%%EOF[ \t\r]*',p[s[0].start():]);after=re.fullmatch(rb'startxref\s+(\d{1,10})\s+%%EOF[ \t\r\n]*',raw[s[1].start():]);require(before and after,'malformed signature revision boundaries');prev,offset=int(before.group(1)),int(after.group(1));require(0<prev<len(p)<offset<s[1].start(),'signature offset bounds');return p,prev,offset,s[1].start()

def signed_xref_validate(raw,*,check_actions,check_navigation,check_signature_fields,signature_inventory):
 prefix,prev,offset,end=signed_xref_read_revision(raw)
 # Both parsers independently interpret the same immutable byte string.
 before=PdfReader(io.BytesIO(prefix),strict=True);reader=PdfReader(io.BytesIO(raw),strict=True);require(not before.is_encrypted and not reader.is_encrypted,'encrypted signature PDF');
 with fitz.open(stream=prefix,filetype='pdf') as a,fitz.open(stream=raw,filetype='pdf') as b:
  require(not a.is_repaired and not b.is_repaired and not a.is_encrypted and not b.is_encrypted,'native PDF repair/encryption');require(a.embfile_count()==b.embfile_count()==0,'embedded file');require(1<=len(a)==len(b)<=300 and a.xref_length()+5==b.xref_length()<=20000,'signed page/object budget');
  # Final stream is a new bounded xref-stream, not an arbitrary extra object.
  n=b.xref_length()-1;xs=raw[offset:end];head=re.match(rb'%d 0 obj[ \t\r\n]+<<'%n,xs);require(head is not None,'final xref object boundary');m=re.search(rb'>>[ \t]*[\r\n]+stream(?:\r\n|\n|\r)',xs);require(m is not None,'xref stream boundary');
  expected={'Type','Size','W','Index','Root','Info','ID','Prev','Length','Filter'};head_names=re.findall(rb'/([A-Za-z][A-Za-z0-9]*)\b',xs[:m.start()]);require(all(head_names.count(k.encode())==1 for k in expected) and set(head_names)=={k.encode() for k in expected}|{b'XRef',b'FlateDecode'},'duplicate or extra raw xref names');require(set(b.xref_get_keys(n))==expected and b.xref_get_key(n,'Type')==('name','/XRef') and b.xref_get_key(n,'Filter')==('name','/FlateDecode'),'unsupported xref stream keys/filter');require(signed_xref_intval(b,n,'Size')==b.xref_length() and signed_xref_intval(b,n,'Prev')==prev,'xref stream Prev/Size');
  require(signed_xref_arr(b,n,'W')==[1,3,0],'unsupported xref stream W');idx=signed_xref_arr(b,n,'Index');require(2<=len(idx)<=12 and len(idx)%2==0,'xref index budget');length=signed_xref_intval(b,n,'Length');require(0<length<=4096,'xref stream raw budget');packed=xs[m.end():m.end()+length];require(len(packed)==length and re.fullmatch(rb'(?:\r\n|\n|\r)endstream[ \t\r\n]+endobj[ \t\r\n]*',xs[m.end()+length:]),'unexpected xref stream suffix');
  decomp=zlib.decompressobj();decoded=decomp.decompress(packed,129);require(decomp.eof and not decomp.unconsumed_tail and not decomp.unused_data and len(decoded)<=128 and b.xref_stream(n)==decoded,'xref decode mismatch or limit');nums=[]
  for start,count in zip(idx[::2],idx[1::2]):
   require(1<=count<=12 and 0<=start<start+count<=n,'xref subsection limits');nums.extend(range(start,start+count))
  require(len(nums)==7 and nums==sorted(set(nums)) and nums[0]==0 and len(decoded)==4*len(nums),'xref index cardinality or overlap');offsets={}
  for i,num in enumerate(nums):
   typ=decoded[i*4];off=int.from_bytes(decoded[i*4+1:i*4+4],'big');
   if num==0:require(typ==0 and off==0,'noncanonical free entry');continue
   require(typ==1 and len(prefix)<off<offset and re.match(rb'%d 0 obj\b'%num,raw[off:]) is not None and raw[off-1:off] in (b'\r',b'\n'),'invalid appended object offset');offsets[num]=off
  require(len(set(offsets.values()))==6 and {i:v for i,v in reader.xref.get(0,{}).items() if v>=len(prefix)}==offsets,'independent xref offsets disagree');require(not any(i>=a.xref_length() for i in reader.xref_objStm),'compressed appended objects prohibited');ordered=sorted((v,k) for k,v in offsets.items());require(not raw[len(prefix):ordered[0][0]].strip(),'unindexed appended preamble');
  # Exact identity of prior catalog, page and metadata. No active action mechanism or content edits.
  prior_root=before.trailer['/Root'];root=reader.trailer['/Root'];rid=signed_xref_ref(reader.trailer.raw_get('/Root'));require(signed_xref_ref(before.trailer.raw_get('/Root'))==rid==signed_xref_refnum(b,n,'Root'),'root moved');require(signed_xref_ref(before.trailer.raw_get('/Info'))==signed_xref_ref(reader.trailer.raw_get('/Info'))==signed_xref_refnum(b,n,'Info'),'Info moved');require(len(before.trailer['/ID'])==len(reader.trailer['/ID'])==2 and before.trailer['/ID'][0]==reader.trailer['/ID'][0],'document ID changed');require('/AcroForm' not in prior_root and '/Extensions' not in prior_root and '/Perms' not in prior_root and '/Perms' not in root,'unsupported prior signature form or permissions');
  ext=root['/Extensions'];signed_xref_keys(ext,{'/ADBE'});signed_xref_keys(ext['/ADBE'],{'/BaseVersion','/ExtensionLevel'});require(str(ext['/ADBE']['/BaseVersion'])=='/1.7' and int(ext['/ADBE']['/ExtensionLevel'])==8,'unsupported PDF extension');
  form=root.raw_get('/AcroForm');signed_xref_keys(form,{'/Fields','/SigFlags'});require(int(form['/SigFlags'])==3 and len(form['/Fields'])==1,'unsupported signature form');wid=signed_xref_ref(form['/Fields'][0]);widget=form['/Fields'][0].get_object();signed_xref_keys(widget,{'/AP','/F','/FT','/P','/Rect','/Subtype','/T','/Type','/V'});require(str(widget['/Type'])=='/Annot' and str(widget['/Subtype'])=='/Widget' and str(widget['/FT'])=='/Sig' and int(widget['/F'])==132 and signed_xref_zero_array(widget['/Rect']) and len(str(widget['/T']))<=256,'unsupported inactive signature widget');
  apid=signed_xref_ref(widget.raw_get('/AP'));ap=widget['/AP'];signed_xref_keys(ap,{'/N'});appid=signed_xref_ref(ap.raw_get('/N'));appearance=ap['/N'];signed_xref_keys(appearance,{'/Type','/Subtype','/BBox'});require(str(appearance['/Type'])=='/XObject' and str(appearance['/Subtype'])=='/Form' and signed_xref_zero_array(appearance['/BBox']) and b.xref_is_stream(appid) and b.xref_stream_raw(appid)==b'' and b.xref_stream(appid)==b'' and set(b.xref_get_keys(appid))=={'Type','Subtype','BBox','Length'},'signature appearance must be empty');
  sid=signed_xref_ref(widget.raw_get('/V'));sig=widget['/V'];signed_xref_keys(sig,{'/ByteRange','/Contents','/Filter','/M','/SubFilter','/Type'});require(str(sig['/Type'])=='/Sig' and str(sig['/Filter'])=='/Adobe.PPKLite' and str(sig['/SubFilter'])=='/ETSI.CAdES.detached','unsupported signature type');br=list(map(int,sig['/ByteRange']));require(len(br)==4 and br[0]==0 and 0<br[1]<br[2]<len(raw) and br[2]+br[3]==len(raw),'signature range not complete');
  check_actions(before,20000);check_actions(reader,20000);check_navigation(a);check_navigation(b);check_signature_fields(form,len(raw));inv=signature_inventory(b,len(raw));require(not signature_inventory(a,len(prefix)) and len(inv)==1 and inv[0]['xref']==sid and inv[0]['byte_range']==br and inv[0]['covers_document_end'],'native signature range mismatch');
  physical_end=raw.find(b'endobj',br[2]);pos=offsets.get(sid,0);require(len(prefix)<pos<br[1]<br[2]<physical_end<offset,'signature physical object mismatch');contents=list(re.finditer(rb'/Contents[ \t\r\n]*(<([0-9A-Fa-f]+)>)',raw[pos:physical_end]));require(len(contents)==1 and pos+contents[0].start(1)==br[1] and pos+contents[0].end(1)==br[2] and bytes.fromhex(contents[0].group(2).decode())==bytes(sig['/Contents']),'unsigned gap not the exact CMS token');
  page=None
  for bp,fp in zip(before.pages,reader.pages):
   pid=signed_xref_ref(fp.indirect_reference);require(pid==signed_xref_ref(bp.indirect_reference),'page reference moved');fann=fp['/Annots'] if '/Annots' in fp else [];bann=bp['/Annots'] if '/Annots' in bp else [];x=[signed_xref_ref(v) for v in fann];y=[signed_xref_ref(v) for v in bann];
   if x!=y:require(page is None and x==y+[wid],'non-signature annotations changed');page=pid
  require(page is not None and signed_xref_ref(widget.raw_get('/P'))==page,'signature widget not on expected page');new={wid,sid,apid,appid};require(new==set(range(a.xref_length(),a.xref_length()+4)) and set(offsets)==new|{rid,page},'signature appended object inventory mismatch');
  # Confirm no hidden physical objects between table offsets. Only one empty form stream is allowed.
  for j,(pos,num) in enumerate(ordered):
   stop=ordered[j+1][0] if j+1<len(ordered) else offset;chunk=raw[pos:stop];require(re.search(rb'\bendobj\s*\Z',chunk) and len(re.findall(rb'(?:^|[\r\n])\s*\d+\s+\d+\s+obj\b',chunk))==1 and len(re.findall(rb'(?:^|[\r\n])\s*endobj\b',chunk))==1,'unindexed/extra physical object');
   streams=len(re.findall(rb'(?:^|[\r\n])\s*stream\b',chunk));require(streams==int(num==appid),'unexpected appended stream');
  require(a.metadata==b.metadata and a.get_toc()==b.get_toc(),'metadata or outline changed');decoded_total=0
  for i in range(1,a.xref_length()):
   x=a.xref_object(i,compressed=False);y=b.xref_object(i,compressed=False);require(bool(x and x!='null')==bool(y and y!='null'),'historical object changed presence');
   if not x or x=='null':continue
   if i in (rid,page):
    allowance={'AcroForm','Extensions'} if i==rid else {'Annots'};ak=set(a.xref_get_keys(i));bk=set(b.xref_get_keys(i));require(ak-allowance==bk-allowance and all(a.xref_get_key(i,k)==b.xref_get_key(i,k) for k in ak-allowance),'historical dictionary changed outside signature wiring')
   else:require(x==y,'historical object changed')
   require(a.xref_is_stream(i)==b.xref_is_stream(i),'historical stream type changed');
   if a.xref_is_stream(i):
    old=a.xref_stream(i);newstream=b.xref_stream(i);require(old is not None and newstream is not None and signed_xref_digest(old)==signed_xref_digest(newstream),'historical decoded stream changed');decoded_total+=len(old);require(decoded_total<=134217728,'historical stream budget')
  for pa,pb in zip(a,b):
   require(pa.rect==pb.rect and 0<pa.rect.width<=10000 and 0<pa.rect.height<=10000 and pa.rect.width*pa.rect.height<=20000000,'page geometry mismatch');require(pa.get_text()==pb.get_text() and signed_xref_digest(pa.get_pixmap(alpha=False).samples)==signed_xref_digest(pb.get_pixmap(alpha=False).samples),'page rendering or text changed')
 return {'profile':'one_inactive_xref_stream_signature_v1','sha256':signed_xref_digest(raw),'bound_preflight':False,'certificate_trust':'separate proof required','reported_object_count':n+1,'highest_indexed_object':n-1}



# Exact, immutable, individually reviewed visible-signature profile. No
# permission for arbitrary visible widgets, URI actions, or altered originals.
VISIBLE_IN13_SHA = "e04bfca5660271aac0f4a4bab9aa0ca921a24af660893bab3d1053b77212b751"
VISIBLE_PROFILE = "one_exact_visible_xref_stream_signature_v1"

def signed_visible_xref_validate(raw):
    require(sha(raw)==VISIBLE_IN13_SHA and len(raw)==157677,
            'visible signature profile exact identity mismatch')
    prefix,prev,off,end=signed_xref_read_revision(raw)
    before=PdfReader(io.BytesIO(prefix),strict=True)
    reader=PdfReader(io.BytesIO(raw),strict=True)
    require(not before.is_encrypted and not reader.is_encrypted,'encrypted visible signature')
    with fitz.open(stream=prefix,filetype='pdf') as a, fitz.open(stream=raw,filetype='pdf') as b:
        require(not a.is_repaired and not b.is_repaired and not a.is_encrypted and not b.is_encrypted
                and a.embfile_count()==b.embfile_count()==0 and len(a)==len(b)==2
                and a.xref_length()==140 and b.xref_length()==160,'visible signature inventory')
        n=159
        require(set(b.xref_get_keys(n))=={'Root','Info','ID','Prev','Length','Index','W','Type','Size'}
                and b.xref_get_key(n,'Type')==('name','/XRef')
                and signed_xref_intval(b,n,'Prev')==prev
                and signed_xref_intval(b,n,'Size')==160
                and signed_xref_arr(b,n,'W')==[1,4,1]
                and signed_xref_intval(b,n,'Length')==132,'visible xref exact shape')
        nums=[56,135,*range(140,160)]
        require(signed_xref_arr(b,n,'Index')==[v for num in nums for v in (num,1)],
                'visible xref exact index')
        data=b.xref_stream(n)
        require(len(data)==132,'visible xref stream size')
        offsets={}
        for i,num in enumerate(nums):
            entry=data[6*i:6*i+6];pos=int.from_bytes(entry[1:5],'big')
            require(entry[0]==1 and entry[5]==0 and len(prefix)<pos<=off
                    and re.match(rb'%d 0 obj\b'%num,raw[pos:]) is not None,'visible xref offset')
            offsets[num]=pos
        require(offsets[n]==off and len(set(offsets.values()))==22
                and {i:v for i,v in reader.xref.get(0,{}).items() if v>=len(prefix)}==offsets
                and not any(i>=140 for i in reader.xref_objStm),'visible parser offset disagreement')
        require(signed_xref_ref(reader.trailer.raw_get('/Root'))==signed_xref_ref(before.trailer.raw_get('/Root'))==135
                and signed_xref_refnum(b,n,'Root')==135
                and signed_xref_ref(reader.trailer.raw_get('/Info'))==signed_xref_ref(before.trailer.raw_get('/Info'))==136
                and signed_xref_refnum(b,n,'Info')==136
                and reader.trailer['/ID']==before.trailer['/ID'],'visible trailer mismatch')
        root=reader.trailer['/Root'];prior=before.trailer['/Root']
        require('/AcroForm' not in prior and '/Perms' not in prior and '/Perms' not in root
                and signed_xref_ref(root.raw_get('/AcroForm'))==140,'visible form wiring')
        form=root['/AcroForm'];signed_xref_keys(form,{'/DA','/Fields','/SigFlags','/DR'})
        require(int(form['/SigFlags'])==3 and signed_xref_ref(form.raw_get('/Fields'))==141
                and len(form['/Fields'])==1 and signed_xref_ref(form['/Fields'][0])==145,'visible field wiring')
        w=form['/Fields'][0].get_object()
        signed_xref_keys(w,{'/FT','/T','/Type','/Subtype','/F','/P','/AP','/DA','/MK','/Rect','/V'})
        require(str(w['/FT'])=='/Sig' and str(w['/Type'])=='/Annot' and str(w['/Subtype'])=='/Widget'
                and int(w['/F'])==132 and list(map(float,w['/Rect']))==[10,10,110,60]
                and signed_xref_ref(w.raw_get('/P'))==56
                and signed_xref_ref(w.raw_get('/V'))==158,'visible widget mismatch')
        signed_xref_keys(w['/AP'],{'/N'})
        require(signed_xref_ref(w['/AP'].raw_get('/N'))==146,'visible appearance link')
        # All new resource objects must have the previously reviewed types.
        # Exact byte identity additionally prevents changed resource payloads,
        # additional edges, hidden text/image replacement, or unknown fonts.
        types={142:('/Encoding','null'),143:('/Font','/Type1'),144:('/Font','/Type1'),
               146:('/XObject','/Form'),147:('/XObject','/Form'),148:('/XObject','/Form'),149:('/XObject','/Form'),
               152:('/FontDescriptor','null'),155:('/Font','/CIDFontType2'),156:('/Font','/Type0'),157:('/XObject','/Image')}
        for i,(typ,sub) in types.items():
            require(b.xref_get_key(i,'Type')[1]==typ and b.xref_get_key(i,'Subtype')[1]==sub,'visible resource type')
        streams={146:28,147:56,148:13,149:1199,151:60068,153:562,154:131072,157:15000}
        require({i:len(b.xref_stream(i)) for i in range(140,159) if b.xref_is_stream(i)}==streams,
                'visible resource stream inventory')
        sig=w['/V'];signed_xref_keys(sig,{'/SubFilter','/Filter','/Type','/Contents','/ByteRange','/M'})
        br=list(map(int,sig['/ByteRange']))
        require(str(sig['/Type'])=='/Sig' and str(sig['/Filter'])=='/Adobe.PPKMS'
                and str(sig['/SubFilter'])=='/ETSI.CAdES.detached'
                and br==[0,124355,157069,608] and br[2]+br[3]==len(raw),'visible signature ByteRange')
        pos=offsets[158]; stop=raw.find(b'endobj',br[2])
        contents=list(re.finditer(rb'/Contents[ \t\r\n]*(<([0-9A-Fa-f]+)>)',raw[pos:stop]))
        require(pos<br[1]<br[2]<stop<off and len(contents)==1
                and pos+contents[0].start(1)==br[1] and pos+contents[0].end(1)==br[2]
                and bytes.fromhex(contents[0].group(2).decode())==bytes(sig['/Contents']),'visible CMS token mismatch')
        check_raw_pdf_actions(before,20000);check_raw_pdf_actions(reader,20000)
        check_navigation(a);check_navigation(b);check_signature_fields(form,len(raw))
        inv=signature_inventory(b,len(raw))
        require(not signature_inventory(a,len(prefix)) and len(inv)==1 and inv[0]['xref']==158
                and inv[0]['byte_range']==br and inv[0]['covers_document_end'],'visible signature inventory mismatch')
        require(a.metadata==b.metadata and a.get_toc()==b.get_toc(),'visible metadata changed')
        for i in range(1,140):
            x=a.xref_object(i,compressed=False);y=b.xref_object(i,compressed=False)
            if i in (56,135):
                extra={'Annots'} if i==56 else {'AcroForm'}
                ak=set(a.xref_get_keys(i));bk=set(b.xref_get_keys(i))
                require(bk==ak|extra and all(a.xref_get_key(i,k)==b.xref_get_key(i,k) for k in ak),
                        'historical dictionary changed')
            else:require(x==y,'historical object changed')
            require(a.xref_is_stream(i)==b.xref_is_stream(i),'historical stream type')
            if a.xref_is_stream(i):require(a.xref_stream(i)==b.xref_stream(i),'historical stream changed')
        require('/Annots' not in before.pages[1] and len(reader.pages[1]['/Annots'])==1
                and signed_xref_ref(reader.pages[1]['/Annots'][0])==145,'visible annots wiring')
        for index,(pa,pb) in enumerate(zip(a,b)):
            require(pa.rect==pb.rect and pa.rotation==pb.rotation==0 and pa.rect.width*pa.rect.height<=20000000,
                    'visible page geometry')
            require(pa.get_pixmap(annots=False,alpha=False).samples==pb.get_pixmap(annots=False,alpha=False).samples,
                    'underlying page appearance changed')
            old=pa.get_pixmap(alpha=False);new=pb.get_pixmap(alpha=False)
            require(old.width==new.width and old.height==new.height and old.n==new.n==3,'visible raster geometry')
            if index==0:
                require(old.samples==new.samples and pa.get_text()==pb.get_text(),'unaffected page changed')
                continue
            widget=pb.first_widget
            require(widget is not None and widget.next is None and widget.field_type_string=='Signature','native widget type')
            rect=widget.rect;require(pa.rect.contains(rect) and rect.width==100 and rect.height==50,'native widget bounds')
            require(not any(fitz.Rect(v[:4]).intersects(rect) for v in pa.get_text('words'))
                    and set(pa.get_pixmap(clip=rect,alpha=False).samples)=={255},'signature region not blank')
            ox,oy,ex,ey=rect.irect
            osamp=old.samples;nsamp=new.samples
            changed=False
            for y in range(old.height):
                off0=y*old.width*3;off1=off0+old.width*3
                if oy<=y<ey:
                    a0=off0+ox*3;a1=off0+ex*3
                    require(osamp[off0:a0]==nsamp[off0:a0] and osamp[a1:off1]==nsamp[a1:off1],
                            'visible signature pixels outside rectangle')
                    changed|=osamp[a0:a1]!=nsamp[a0:a1]
                else:require(osamp[off0:off1]==nsamp[off0:off1],'visible signature pixels outside rectangle')
            require(changed,'expected visible signature not rendered')
            # Every prior word and coordinate must survive. Added word boxes
            # are allowed exclusively inside the separately verified widget.
            prev_words={(v[:4],v[4]) for v in pa.get_text('words')}
            final_words={(v[:4],v[4]) for v in pb.get_text('words')}
            require(prev_words<=final_words and all(fitz.Rect(rect.x0,rect.y0,rect.x1,rect.y1+0.25).contains(fitz.Rect(v[0])) for v in final_words-prev_words),
                    'visible signature text outside widget')
    return {'profile':VISIBLE_PROFILE,'sha256':sha(raw),'bound_preflight':False,
            'certificate_trust':'separate proof required'}


# Separately gated original with exactly two historical institution URI links
# and reviewed signature overlap of a thin horizontal vector rule.
VISIBLE_IN20_SHA = "021babfa9d2b5b8a625ded418b646c1522e120466ba134ce851ded2fbe436368"
VISIBLE_IN20_PROFILE = "one_exact_visible_xref_stream_signature_legacy_uri_v1"
def signed_visible_in20_validate(raw):
    require(sha(raw)==VISIBLE_IN20_SHA and len(raw)==222306,
            'visible signature profile exact identity mismatch')
    prefix,prev,off,end=signed_xref_read_revision(raw)
    before=PdfReader(io.BytesIO(prefix),strict=True)
    reader=PdfReader(io.BytesIO(raw),strict=True)
    require(not before.is_encrypted and not reader.is_encrypted,'encrypted visible signature')
    with fitz.open(stream=prefix,filetype='pdf') as a, fitz.open(stream=raw,filetype='pdf') as b:
        require(not a.is_repaired and not b.is_repaired and not a.is_encrypted and not b.is_encrypted
                and a.embfile_count()==b.embfile_count()==0 and len(a)==len(b)==1
                and a.xref_length()==275 and b.xref_length()==295,'visible signature inventory')
        n=294
        require(set(b.xref_get_keys(n))=={'Root','Info','ID','Prev','Length','Index','W','Type','Size'}
                and b.xref_get_key(n,'Type')==('name','/XRef')
                and signed_xref_intval(b,n,'Prev')==prev
                and signed_xref_intval(b,n,'Size')==295
                and signed_xref_arr(b,n,'W')==[1,4,1]
                and signed_xref_intval(b,n,'Length')==132,'visible xref exact shape')
        nums=[1,270,*range(275,295)]
        require(signed_xref_arr(b,n,'Index')==[v for num in nums for v in (num,1)],
                'visible xref exact index')
        data=b.xref_stream(n)
        require(len(data)==132,'visible xref stream size')
        offsets={}
        for i,num in enumerate(nums):
            entry=data[6*i:6*i+6];pos=int.from_bytes(entry[1:5],'big')
            require(entry[0]==1 and entry[5]==0 and len(prefix)<pos<=off
                    and re.match(rb'%d 0 obj\b'%num,raw[pos:]) is not None,'visible xref offset')
            offsets[num]=pos
        require(offsets[n]==off and len(set(offsets.values()))==22
                and {i:v for i,v in reader.xref.get(0,{}).items() if v>=len(prefix)}==offsets
                and not any(i>=275 for i in reader.xref_objStm),'visible parser offset disagreement')
        require(signed_xref_ref(reader.trailer.raw_get('/Root'))==signed_xref_ref(before.trailer.raw_get('/Root'))==270
                and signed_xref_refnum(b,n,'Root')==270
                and signed_xref_ref(reader.trailer.raw_get('/Info'))==signed_xref_ref(before.trailer.raw_get('/Info'))==271
                and signed_xref_refnum(b,n,'Info')==271
                and reader.trailer['/ID']==before.trailer['/ID'],'visible trailer mismatch')
        root=reader.trailer['/Root'];prior=before.trailer['/Root']
        require('/AcroForm' not in prior and '/Perms' not in prior and '/Perms' not in root
                and signed_xref_ref(root.raw_get('/AcroForm'))==275,'visible form wiring')
        form=root['/AcroForm'];signed_xref_keys(form,{'/DA','/Fields','/SigFlags','/DR'})
        require(int(form['/SigFlags'])==3 and signed_xref_ref(form.raw_get('/Fields'))==276
                and len(form['/Fields'])==1 and signed_xref_ref(form['/Fields'][0])==280,'visible field wiring')
        w=form['/Fields'][0].get_object()
        signed_xref_keys(w,{'/FT','/T','/Type','/Subtype','/F','/P','/AP','/DA','/MK','/Rect','/V'})
        require(str(w['/FT'])=='/Sig' and str(w['/Type'])=='/Annot' and str(w['/Subtype'])=='/Widget'
                and int(w['/F'])==132 and list(map(float,w['/Rect']))==[10,10,110,60]
                and signed_xref_ref(w.raw_get('/P'))==1
                and signed_xref_ref(w.raw_get('/V'))==293,'visible widget mismatch')
        signed_xref_keys(w['/AP'],{'/N'})
        require(signed_xref_ref(w['/AP'].raw_get('/N'))==281,'visible appearance link')
        # All new resource objects must have the previously reviewed types.
        # Exact byte identity additionally prevents changed resource payloads,
        # additional edges, hidden text/image replacement, or unknown fonts.
        types={277:('/Encoding','null'),278:('/Font','/Type1'),279:('/Font','/Type1'),
               281:('/XObject','/Form'),282:('/XObject','/Form'),283:('/XObject','/Form'),284:('/XObject','/Form'),
               287:('/FontDescriptor','null'),290:('/Font','/CIDFontType2'),291:('/Font','/Type0'),292:('/XObject','/Image')}
        for i,(typ,sub) in types.items():
            require(b.xref_get_key(i,'Type')[1]==typ and b.xref_get_key(i,'Subtype')[1]==sub,'visible resource type')
        streams={281:28,282:56,283:13,284:1211,286:60360,288:562,289:131072,292:15000}
        require({i:len(b.xref_stream(i)) for i in range(275,294) if b.xref_is_stream(i)}==streams,
                'visible resource stream inventory')
        sig=w['/V'];signed_xref_keys(sig,{'/SubFilter','/Filter','/Type','/Contents','/ByteRange','/M'})
        br=list(map(int,sig['/ByteRange']))
        require(str(sig['/Type'])=='/Sig' and str(sig['/Filter'])=='/Adobe.PPKMS'
                and str(sig['/SubFilter'])=='/ETSI.CAdES.detached'
                and br==[0,188916,221698,608] and br[2]+br[3]==len(raw),'visible signature ByteRange')
        pos=offsets[293]; stop=raw.find(b'endobj',br[2])
        contents=list(re.finditer(rb'/Contents[ \t\r\n]*(<([0-9A-Fa-f]+)>)',raw[pos:stop]))
        require(pos<br[1]<br[2]<stop<off and len(contents)==1
                and pos+contents[0].start(1)==br[1] and pos+contents[0].end(1)==br[2]
                and bytes.fromhex(contents[0].group(2).decode())==bytes(sig['/Contents']),'visible CMS token mismatch')
        check_raw_pdf_actions(before,20000,allow_reviewed_legacy_uris=True);check_raw_pdf_actions(reader,20000,allow_reviewed_legacy_uris=True)
        check_navigation(a,allow_reviewed_legacy_uris=True);check_navigation(b,allow_reviewed_legacy_uris=True);check_signature_fields(form,len(raw))
        inv=signature_inventory(b,len(raw))
        require(not signature_inventory(a,len(prefix)) and len(inv)==1 and inv[0]['xref']==293
                and inv[0]['byte_range']==br and inv[0]['covers_document_end'],'visible signature inventory mismatch')
        require(a.metadata==b.metadata and a.get_toc()==b.get_toc(),'visible metadata changed')
        for i in range(1,275):
            x=a.xref_object(i,compressed=False);y=b.xref_object(i,compressed=False)
            if i in (1,270):
                extra={'Annots'} if i==1 else {'AcroForm'}
                ak=set(a.xref_get_keys(i));bk=set(b.xref_get_keys(i))
                require(bk==ak|extra and all(a.xref_get_key(i,k)==b.xref_get_key(i,k) for k in ak-extra),
                        'historical dictionary changed')
            else:require(x==y,'historical object changed')
            require(a.xref_is_stream(i)==b.xref_is_stream(i),'historical stream type')
            if a.xref_is_stream(i):require(a.xref_stream(i)==b.xref_stream(i),'historical stream changed')
        require([signed_xref_ref(v) for v in before.pages[0]['/Annots']]==[2,4]
                and [signed_xref_ref(v) for v in reader.pages[0]['/Annots']]==[2,4,280],
                'visible existing links or signature annotation changed')
        for index,(pa,pb) in enumerate(zip(a,b)):
            require(pa.rect==pb.rect and pa.rotation==pb.rotation==0 and pa.rect.width*pa.rect.height<=20000000,
                    'visible page geometry')
            require(pa.get_pixmap(annots=False,alpha=False).samples==pb.get_pixmap(annots=False,alpha=False).samples,
                    'underlying page appearance changed')
            old=pa.get_pixmap(alpha=False);new=pb.get_pixmap(alpha=False)
            require(old.width==new.width and old.height==new.height and old.n==new.n==3,'visible raster geometry')
            widget=pb.first_widget
            require(widget is not None and widget.next is None and widget.field_type_string=='Signature','native widget type')
            rect=widget.rect;require(pa.rect.contains(rect) and rect.width==100 and rect.height==50,'native widget bounds')
            require(not any(fitz.Rect(v[:4]).intersects(rect) for v in pa.get_text('words')),
                    'visible signature overlaps prior text')
            # Unlike the IN-13 blank region, this exact signed original covers
            # 110 antialiased pixels of one preexisting thin horizontal rule.
            # No other nonwhite prior pixel may be within the widget.
            prior_clip=pa.get_pixmap(clip=rect,alpha=False)
            require(prior_clip.width==100 and prior_clip.height==51 and prior_clip.n==3,
                    'reviewed rule raster geometry')
            nonwhite={(i//3%100,i//3//100) for i in range(0,len(prior_clip.samples),3)
                      if prior_clip.samples[i:i+3]!=b'\xff'*3}
            require(nonwhite=={(x,y) for x in range(45,100) for y in (26,27)},
                    'unexpected prior pixels under visible signature')
            final_clip=pb.get_pixmap(clip=rect,alpha=False)
            require(final_clip.width==prior_clip.width and final_clip.height==prior_clip.height
                    and final_clip.n==prior_clip.n,'reviewed rule final raster geometry')
            require(all(prior_clip.samples[(y*100+x)*3:(y*100+x)*3+3]!=final_clip.samples[(y*100+x)*3:(y*100+x)*3+3]
                        for x,y in nonwhite),'reviewed rule overlap pixels mismatch')
            drawings=[v for v in pa.get_drawings() if fitz.Rect(v['rect']).intersects(rect)]
            require(len(drawings)==1 and drawings[0]['type']=='f' and len(drawings[0]['items'])==1
                    and all(abs(x-y)<0.002 for x,y in zip(drawings[0]['rect'],
                        (55.224,807.96,540.124,808.44))), 'reviewed horizontal rule mismatch')
            require(not any(fitz.Rect(v['bbox']).intersects(rect) for v in pa.get_image_info()),
                    'unexpected prior image under visible signature')
            ox,oy,ex,ey=rect.irect
            osamp=old.samples;nsamp=new.samples
            changed=False
            for y in range(old.height):
                off0=y*old.width*3;off1=off0+old.width*3
                if oy<=y<ey:
                    a0=off0+ox*3;a1=off0+ex*3
                    require(osamp[off0:a0]==nsamp[off0:a0] and osamp[a1:off1]==nsamp[a1:off1],
                            'visible signature pixels outside rectangle')
                    changed|=osamp[a0:a1]!=nsamp[a0:a1]
                else:require(osamp[off0:off1]==nsamp[off0:off1],'visible signature pixels outside rectangle')
            require(changed,'expected visible signature not rendered')
            # Every prior word and coordinate must survive. Added word boxes
            # are allowed exclusively inside the separately verified widget.
            prev_words={(v[:4],v[4]) for v in pa.get_text('words')}
            final_words={(v[:4],v[4]) for v in pb.get_text('words')}
            require(prev_words<=final_words and all(fitz.Rect(rect.x0,rect.y0,rect.x1,rect.y1+0.25).contains(fitz.Rect(v[0])) for v in final_words-prev_words),
                    'visible signature text outside widget')
    return {'profile':VISIBLE_IN20_PROFILE,'sha256':sha(raw),'bound_preflight':False,
            'certificate_trust':'separate proof required', 'reviewed_legacy_uri_links':2,
            'reviewed_horizontal_rule_overlap_pixels':110}


"""Candidate helpers for exactly two digest-pinned iText visible-signature PDFs.
Not activated, not a certificate trust or publication approval mechanism.
"""
import xml.etree.ElementTree as ET
from pypdf.generic import NameObject, NullObject, NumberObject, FloatObject, ContentStream

VISIBLE_CLASSIC_INPUTS = {
    'b548fcf2b04c17b6c5fbb4d20c4e6024511c75ca0792cf89394eec47e8ee1719': (142007,79131,78440,141451,27,49,20,4,21,23,36),
    '5368d92c09eadd130afa566e54ab7c0b4bffd7cc2608514eadfe818bc7ca8a35': (126348,64383,63752,125796,24,43,17,1,18,20,30),
}
RDF_NS = '{http://www.w3.org/1999/02/22-rdf-syntax-ns#}'
BOOKKEEP = {'{http://ns.adobe.com/xap/1.0/}ModifyDate','{http://ns.adobe.com/xap/1.0/}MetadataDate','{http://ns.adobe.com/pdf/1.3/}Producer'}

CLASSIC_PREFIX_SHA = {
    'b548fcf2b04c17b6c5fbb4d20c4e6024511c75ca0792cf89394eec47e8ee1719':'1ac35bb5c1a86f0590bab7b1995f91bbab92b5fb7145b70a6140da930f7ee055',
    '5368d92c09eadd130afa566e54ab7c0b4bffd7cc2608514eadfe818bc7ca8a35':'418d9678d4111700a5fcb62d5625b9546dd37a5eed200b5dca48db46bff95154',
}

def classic_raw_action_identity(reader, proof):
    require(isinstance(proof,dict) and proof.get('profile')=='exact_itext_visible_classic_signature_v1' and proof.get('sha256') in VISIBLE_CLASSIC_INPUTS,'classic action proof missing')
    digest=proof['sha256']; size,cut,_,_,_,_,rid,*_=VISIBLE_CLASSIC_INPUTS[digest]
    require(proof.get('prefix_sha256')==CLASSIC_PREFIX_SHA[digest] and proof.get('root')==rid,'classic action proof identity')
    where=reader.stream.tell()
    try:
        reader.stream.seek(0); data=reader.stream.read(size+1)
    finally: reader.stream.seek(where)
    require((len(data)==size and sha(data)==digest) or (len(data)==cut and sha(data)==CLASSIC_PREFIX_SHA[digest]),'classic action reader identity mismatch')
    return rid

def classic_internal_destination(root, reader):
    act=root.raw_get('/OpenAction')
    require(isinstance(act,ArrayObject) and len(act)==5 and signed_xref_ref(act[0])==signed_xref_ref(reader.pages[0].indirect_reference) and isinstance(act[1],NameObject) and act[1]=='/XYZ' and all(isinstance(t,NullObject) for t in act[2:4]) and isinstance(act[4],NumberObject) and act[4]==0,'invalid exact internal destination')
    return True

def classic_xmp(xml):
    # Strictly parse the known RDF/XML syntax, normalizing property shorthand
    # into the same path-sensitive representation while retaining list ordering.
    require(len(xml)<=32768 and '<!DOCTYPE' not in xml.upper() and '<!ENTITY' not in xml.upper(),'XMP unsafe syntax')
    tree=ET.fromstring(xml); require(tree.tag=='{adobe:ns:meta/}xmpmeta' and set(tree.attrib)=={'{adobe:ns:meta/}xmptk'} and len(tree)==1,'XMP wrapper')
    rdf=tree[0]; require(rdf.tag==RDF_NS+'RDF' and not rdf.attrib and len(rdf)==1 and rdf[0].tag==RDF_NS+'Description','XMP RDF shape')
    def no_mixed(node):
        require(not (node.text or '').strip() and all(not (c.tail or '').strip() for c in node),'unexpected RDF mixed text')
    def props(node, top=False):
        no_mixed(node); result={}
        for k,v in node.attrib.items():
            if k==RDF_NS+'about': require(top and v=='','unexpected RDF subject'); continue
            require(k.startswith('{') and not k.startswith(RDF_NS),'unexpected RDF property attribute')
            result[k]=('literal',v)
        for c in node:
            require(c.tag.startswith('{') and not c.tag.startswith(RDF_NS) and c.tag not in result and not c.attrib,'unexpected/duplicate RDF property')
            if not len(c): result[c.tag]=('literal',c.text or '')
            else:
                no_mixed(c); require(len(c)==1,'complex RDF property shape'); result[c.tag]=sequence(c[0])
        return tuple(sorted(result.items()))
    def sequence(node):
        no_mixed(node); require(not node.attrib and node.tag in {RDF_NS+'Alt',RDF_NS+'Seq',RDF_NS+'Bag'},'unsupported RDF array')
        entries=[]
        for li in node:
            require(li.tag==RDF_NS+'li','unsupported RDF list child')
            if not len(li) and set(li.attrib)<={'{http://www.w3.org/XML/1998/namespace}lang'}:
                entries.append(('literal',tuple(sorted(li.attrib.items())),li.text or ''))
            elif len(li)==1:
                no_mixed(li); require(not li.attrib and li[0].tag==RDF_NS+'Description','unexpected RDF nested resource'); entries.append(('resource',props(li[0])))
            else:
                require(not len(li) and bool(li.attrib),'unexpected RDF list resource'); entries.append(('resource',props(li)))
        return (node.tag,tuple(entries))
    mapping=dict(props(rdf[0],True)); require(BOOKKEEP<=set(mapping),'missing bookkeeping fields')
    return mapping

def classic_stream_closure(reader, native, first, page, wid):
    from pypdf.generic import StreamObject
    def obj(i): return IndirectObject(first+i,0,reader).get_object()
    def keys(o, s): signed_xref_keys(o,{'/'+k for k in s.split()})
    def ref(o,k,i): require(signed_xref_ref(o.raw_get('/'+k))==first+i,'appearance reference')
    def refmap(o, expected):
        require(isinstance(o,DictionaryObject) and set(o.keys())=={'/'+k for k in expected},'appearance resource keys')
        for k,i in expected.items(): ref(o,k,i)
    def integer(o,k,v): require(isinstance(o['/'+k],NumberObject) and int(o['/'+k])==v,'numeric shape')
    def name(o,k,v): require(isinstance(o['/'+k],NameObject) and o['/'+k]=='/'+v,'name shape')
    def finite_seq(seq, length):
        import math
        require(isinstance(seq,ArrayObject) and len(seq)==length and all(isinstance(t,(NumberObject,FloatObject)) and math.isfinite(float(t)) and abs(float(t))<=1000000 for t in seq),'numeric array')
    root=reader.trailer['/Root']; form=root.raw_get('/AcroForm'); keys(form,'Fields DA DR SigFlags'); integer(form,'SigFlags',3); require(str(form['/DA'])=='/Helv 0 Tf 0 g ' and len(form['/Fields'])==1 and signed_xref_ref(form['/Fields'][0])==wid,'signature form'); keys(form['/DR'],'Font XObject'); refmap(form['/DR']['/Font'],{'Helv':7,'ZaDb':8}); refmap(form['/DR']['/XObject'],{'FRM':4})
    widget=obj(6); keys(widget,'AP DR F FT P Rect Subtype T Type V'); name(widget,'Type','Annot'); name(widget,'Subtype','Widget'); name(widget,'FT','Sig'); integer(widget,'F',132); require(str(widget['/T'])=='Signature1' and list(widget['/Rect'])==[54,27,194,97] and signed_xref_ref(widget.raw_get('/P'))==page,'widget fields'); ref(widget,'V',0); refmap(widget['/AP'],{'N':5}); keys(widget['/DR'],'XObject'); refmap(widget['/DR']['/XObject'],{'FRM':4})
    sig=obj(0); keys(sig,'Type Filter SubFilter Reason Location Prop_Build ContactInfo M ByteRange Contents'); name(sig,'Type','Sig'); name(sig,'Filter','Adobe.PPKLite'); name(sig,'SubFilter','ETSI.CAdES.detached'); keys(sig['/Prop_Build'],'App'); keys(sig['/Prop_Build']['/App'],'Name');
    ops_expected={1:[],2:[b'BT',b'Tm',b'Tf',b'rg',b'Tj',b'g',b'Tm',b'rg',b'Tj',b'g',b'Tm',b'rg',b'Tj',b'g',b'Tm',b'rg',b'Tj',b'g',b'ET'],4:[b'q',b'cm',b'Do',b'Q',b'q',b'cm',b'Do',b'Q'],5:[b'q',b'cm',b'Do',b'Q']}
    for i,ops in ops_expected.items():
        stream=obj(i); require(isinstance(stream,StreamObject),'appearance stream'); keys(stream,'Type Subtype Resources BBox FormType Matrix Filter'); name(stream,'Type','XObject'); name(stream,'Subtype','Form'); name(stream,'Filter','FlateDecode'); integer(stream,'FormType',1); finite_seq(stream['/BBox'],4); finite_seq(stream['/Matrix'],6); require(len(stream.get_data())<=8192 and stream.get_data()==native.xref_stream(first+i),'appearance decoded equality'); res=stream['/Resources']
        if i==1: keys(res,'')
        elif i==2: keys(res,'Font'); refmap(res['/Font'],{'F1':3})
        elif i==4: keys(res,'XObject'); refmap(res['/XObject'],{'n0':1,'n2':2})
        else: keys(res,'XObject'); refmap(res['/XObject'],{'FRM':4})
        parsed=ContentStream(stream,reader).operations; require([op for operands,op in parsed]==ops,'appearance operator sequence');
        for operands,op in parsed:
            if op==b'Do': require(len(operands)==1 and operands[0] in ({'/n0','/n2'} if i==4 else {'/FRM'}),'unexpected XObject invocation')
            if op==b'Tf': require(len(operands)==2 and operands[0]=='/F1','unexpected font invocation')
    mainfont=obj(3); keys(mainfont,'Type Subtype BaseFont Encoding DescendantFonts ToUnicode'); name(mainfont,'Type','Font'); name(mainfont,'Subtype','Type0'); name(mainfont,'Encoding','Identity-H'); require(len(mainfont['/DescendantFonts'])==1 and signed_xref_ref(mainfont['/DescendantFonts'][0])==first+11,'descendant font'); ref(mainfont,'ToUnicode',12)
    for i,base,tag in [(7,'Helvetica','Helv'),(8,'ZapfDingbats','ZaDb')]:
        font=obj(i); keys(font,'Type BaseFont Name Subtype'+(' Encoding' if i==7 else '')); name(font,'Type','Font'); name(font,'Subtype','Type1'); name(font,'BaseFont',base); name(font,'Name',tag)
        if i==7: name(font,'Encoding','WinAnsiEncoding')
    fontstream=obj(9); keys(fontstream,'Length1 Filter'); name(fontstream,'Filter','FlateDecode'); require(isinstance(fontstream,StreamObject) and 0<len(fontstream.get_data())<=131072 and fontstream.get_data()==native.xref_stream(first+9) and int(fontstream['/Length1'])==len(fontstream.get_data()) and fontstream.get_data()[:4]==b'\0\1\0\0','embedded TrueType font')
    descriptor=obj(10); keys(descriptor,'Type Ascent CapHeight Descent FontBBox FontName ItalicAngle StemV FontFile2 Flags'); name(descriptor,'Type','FontDescriptor'); ref(descriptor,'FontFile2',9)
    desc=obj(11); keys(desc,'Type Subtype BaseFont FontDescriptor CIDToGIDMap CIDSystemInfo DW W'); name(desc,'Type','Font'); name(desc,'Subtype','CIDFontType2'); name(desc,'CIDToGIDMap','Identity'); keys(desc['/CIDSystemInfo'],'Registry Ordering Supplement'); ref(desc,'FontDescriptor',10)
    require(mainfont['/BaseFont']==desc['/BaseFont']==descriptor['/FontName'] and re.fullmatch(r'/[A-Z]{6}\+Calibri-Light',str(mainfont['/BaseFont'])),'font identity')
    cmap=obj(12); keys(cmap,'Filter'); name(cmap,'Filter','FlateDecode'); require(isinstance(cmap,StreamObject) and 0<len(cmap.get_data())<=4096 and cmap.get_data()==native.xref_stream(first+12),'CMap stream')
    return sig

def classic_visible_validate(raw):
    digest=sha(raw); require(digest in VISIBLE_CLASSIC_INPUTS,'not an exact pinned classic signature candidate'); size,cut,prev,offset,sz0,sz1,rid,page,info,meta,first=VISIBLE_CLASSIC_INPUTS[digest]; require(len(raw)==size,'classic size'); prefix=raw[:cut]; require(sha(prefix)==CLASSIC_PREFIX_SHA[digest],'classic prefix hash changed'); wid=first+6
    require(prefix[prev:prev+4]==b'xref' and raw[offset:offset+4]==b'xref','classic table markers'); ends=list(re.finditer(rb'(?m)^startxref\s+(\d+)\s+%%EOF',raw)); require([int(e[1]) for e in ends]==[prev,offset] and not raw[ends[-1].end():].strip(),'classic revision offsets'); lines=raw[offset:ends[-1].start()].splitlines(); require(lines.pop(0)==b'xref','classic table'); entries={}
    while lines and lines[0]!=b'trailer':
        m=re.fullmatch(rb'(\d+) (\d+)',lines.pop(0)); require(m is not None,'classic section'); start,count=map(int,m.groups()); require(0<count<=32,'classic subsection budget')
        for n in range(start,start+count):
            m=re.fullmatch(rb'(\d{10}) (\d{5}) ([nf]) ?',lines.pop(0)); require(m and n not in entries,'classic entry'); entries[n]=(int(m[1]),int(m[2]),m[3])
    require(lines and lines.pop(0)==b'trailer' and lines[-1]==b'%iText-5.5.10','classic trailer suffix'); trailer=b'\n'.join(lines[:-1]); m=re.fullmatch(rb'<<\s*/Size\s+(\d+)\s*/Root\s+(\d+) 0 R\s*/Info\s+(\d+) 0 R\s*/ID\s*\[\s*<[0-9A-Fa-f]+>\s*<[0-9A-Fa-f]+>\s*\]\s*/Prev\s+(\d+)\s*>>',trailer); require(m and tuple(map(int,m.groups()))==(sz1,rid,info,prev),'exact classic trailer'); require(entries.get(0)==(0,65535,b'f') and all(v[1:]==(0,b'n') for k,v in entries.items() if k),'classic free/generation'); expected={rid,page,info,meta}|set(range(first,sz1)); require(set(entries)=={0}|expected,'classic appended set'); offsets={k:v[0] for k,v in entries.items() if k}; require(len(set(offsets.values()))==len(offsets),'classic duplicate offsets')
    for k,off in offsets.items(): require(cut<=off<offset and re.match(rb'%d 0 obj\b'%k,raw[off:]) is not None,'classic offset header')
    ordered=sorted((off,k) for k,off in offsets.items()); require(not raw[cut:ordered[0][0]].strip(),'unindexed preamble')
    for i,(off,k) in enumerate(ordered):
        stop=ordered[i+1][0] if i+1<len(ordered) else offset; chunk=raw[off:stop]; require(re.search(rb'\bendobj\s*\Z',chunk) and len(re.findall(rb'(?:^|[\r\n])\s*\d+\s+\d+\s+obj\b',chunk))==1 and len(re.findall(rb'(?:^|[\r\n])\s*endobj\b',chunk))==1,'unindexed physical object')
    a,b=(PdfReader(io.BytesIO(s),strict=True) for s in (prefix,raw)); require(not a.is_encrypted and not b.is_encrypted and not a.xref_objStm and not b.xref_objStm,'classic prior parser'); require(offsets=={k:v for k,v in b.xref[0].items() if a.xref[0].get(k)!=v},'independent classic offsets'); require(set(a.trailer)=={'/Root','/Info','/ID','/Size'} and set(b.trailer)=={'/Root','/Info','/ID','/Size','/Prev'} and int(a.trailer['/Size'])==first and int(b.trailer['/Size'])==sz1 and int(b.trailer['/Prev'])==prev and a.trailer['/ID'][0]==b.trailer['/ID'][0],'classic trailer identity');
    prior_table=prefix[prev:ends[0].start()].splitlines(); require(prior_table.pop(0)==b'xref' and prior_table.pop(0).strip()==f'0 {sz0}'.encode(),'prior classic table shape')
    prior_offsets={}; prior_free=set()
    for k in range(sz0):
        entry=re.fullmatch(rb'(\d{10}) (\d{5}) ([nf]) ?',prior_table.pop(0)); require(entry is not None,'prior classic entry'); off,g,typ=int(entry[1]),int(entry[2]),entry[3]
        if typ==b'f': require(off==0 and g==65535,'prior free entry'); prior_free.add(k)
        else: require(k>0 and g==0 and 0<off<prev and re.match(rb'%d 0 obj\b'%k,prefix[off:]) is not None,'prior object header'); prior_offsets[k]=off
    require(prior_table.pop(0)==b'trailer' and len(prior_table)==1 and 0 in prior_free and max(prior_offsets)==sz0-1 and prior_offsets==a.xref[0] and len(set(prior_offsets.values()))==len(prior_offsets),'prior independent xref agreement')
    require(re.fullmatch(rb'<<\s*/Root\s+%d 0 R/Info\s+%d 0 R/ID\[<[0-9A-Fa-f]+><[0-9A-Fa-f]+>\]/Size\s+%d>>'%(rid,info,first),prior_table[0]) is not None,'prior exact trailer')
    physical_prior={int(m[1]):m.start(1) for m in re.finditer(rb'(?m)^(\d+) 0 obj\b',prefix[:prev])}; require(physical_prior==prior_offsets,'prior physical xref closure')
    gap=set(range(sz0,first)); require(not gap.intersection(a.xref[0]) and not gap.intersection(b.xref[0]) and not any(re.search(rb'(?:^|[\r\n])\s*%d\s+\d+\s+obj\b'%n,raw) for n in gap),'gap contains physical/indexed object')
    for r in (a,b):
        require(signed_xref_ref(r.trailer.raw_get('/Root'))==rid and signed_xref_ref(r.trailer.raw_get('/Info'))==info,'classic catalog identity'); classic_internal_destination(r.trailer['/Root'],r)
    prior=a.trailer['/Root']; root=b.trailer['/Root']; require(set(root)-set(prior)=={'/AcroForm','/Version','/Extensions'} and set(prior)<=set(root) and root['/Version']=='/1.4','catalog update'); signed_xref_keys(root['/Extensions'],{'/ESIC'}); signed_xref_keys(root['/Extensions']['/ESIC'],{'/BaseVersion','/ExtensionLevel'}); require(root['/Extensions']['/ESIC']['/BaseVersion']=='/1.7' and root['/Extensions']['/ESIC']['/ExtensionLevel']==2,'extension shape')
    require(set(a.metadata)==set(b.metadata) and {k for k in a.metadata if a.metadata[k]!=b.metadata[k]}=={'/Producer','/ModDate'},'Info change scope');
    with fitz.open(stream=prefix,filetype='pdf') as old,fitz.open(stream=raw,filetype='pdf') as new:
        require(not old.is_repaired and not new.is_repaired and not old.is_encrypted and not new.is_encrypted and old.embfile_count()==new.embfile_count()==0 and (old.xref_length(),new.xref_length())==(sz0,sz1) and len(old)==len(new)==len(a.pages)==len(b.pages),'classic native checks'); x,y=map(lambda d:classic_xmp(d.get_xml_metadata()),(old,new)); require(set(x)==set(y) and {k for k in x if x[k]!=y[k]}==BOOKKEEP,'XMP path-sensitive semantic difference'); require(old.get_toc()==new.get_toc(),'outline changed');
        for n in range(1,sz0):
            p=old.xref_object(n,compressed=False); q=new.xref_object(n,compressed=False); require(bool(p and p!='null')==bool(q and q!='null'),'historical presence changed');
            if not p or p=='null': continue
            if n in (rid,page,info,meta):
                allowed={rid:{'AcroForm','Version','Extensions'},page:{'Annots'},info:{'Producer','ModDate'},meta:{'Length','Filter'}}[n]; pk=set(old.xref_get_keys(n)); qk=set(new.xref_get_keys(n)); require(pk-allowed==qk-allowed and all(old.xref_get_key(n,k)==new.xref_get_key(n,k) for k in pk-allowed),'historic object changed beyond scope')
            else: require(p==q,'historical dictionary changed')
            require(old.xref_is_stream(n)==new.xref_is_stream(n),'historical stream type');
            if old.xref_is_stream(n) and n!=meta: require(old.xref_stream(n)==new.xref_stream(n),'historic content stream changed')
        sig=classic_stream_closure(b,new,first,page,wid); br=list(map(int,sig['/ByteRange'])); require(len(br)==4 and br[0]==0 and 0<br[1]<br[2]<len(raw) and br[2]+br[3]==len(raw),'classic ByteRange'); physical_end=raw.find(b'endobj',br[2]); pos=offsets[first]; require(pos<br[1]<br[2]<physical_end<offset,'classic signature range physical'); contents=list(re.finditer(rb'/Contents[ \t\r\n]*(<([0-9A-Fa-f]+)>)',raw[pos:physical_end])); require(len(contents)==1 and pos+contents[0].start(1)==br[1] and pos+contents[0].end(1)==br[2] and bytes.fromhex(contents[0].group(2).decode())==bytes(sig['/Contents']),'classic unsigned gap');
        for i,(pa,pb) in enumerate(zip(old,new)):
            require(pa.rect==pb.rect and 0<pa.rect.width<=10000 and 0<pa.rect.height<=10000 and pa.rect.width*pa.rect.height<=20000000,'page geometry'); require(signed_xref_ref(a.pages[i].indirect_reference)==signed_xref_ref(b.pages[i].indirect_reference),'page ref changed'); oldann=a.pages[i].get('/Annots',[]); newann=b.pages[i].get('/Annots',[]); require(not oldann,'prior annotation'); widgets=list(pb.widgets()); oldwords=pa.get_text('words'); newwords=pb.get_text('words'); require(all(w in newwords for w in oldwords),'historic words changed'); p,q=pa.get_pixmap(alpha=False),pb.get_pixmap(alpha=False); require((p.width,p.height,p.n)==(q.width,q.height,q.n) and p.n==3,'render shape');
            if i==len(old)-1:
                rect=fitz.Rect(54,745,194,815); require(len(widgets)==1 and widgets[0].xref==wid and widgets[0].field_type==fitz.PDF_WIDGET_TYPE_SIGNATURE and widgets[0].rect==rect and len(newann)==1 and signed_xref_ref(newann[0])==wid and signed_xref_ref(b.pages[i].indirect_reference)==page,'widget page'); require(all((fitz.Rect(w[:4]) & rect).is_empty for w in oldwords) and all(not (fitz.Rect(w[:4]) & rect).is_empty for w in newwords if w not in oldwords),'signature text scope'); oldpix=p.samples; newpix=q.samples; stride=p.width*p.n; require(0<=54<194<=p.width and 0<=745<815<=p.height,'widget pixel bounds');
                for row in range(p.height):
                    x=row*stride; o=oldpix[x:x+stride]; z=newpix[x:x+stride]
                    if 745<=row<815: require(o[:54*3]==z[:54*3] and o[194*3:]==z[194*3:] and all(v==255 for v in o[54*3:194*3]),'signature overlay outside blank area')
                    else: require(o==z,'signature pixels outside area')
                require(oldpix!=newpix,'missing visible signature')
            else: require(not widgets and not newann and p.samples==q.samples and oldwords==newwords,'unaffected page changed')
        check_navigation(old); check_navigation(new); check_signature_fields(root['/AcroForm'],len(raw)); inv=signature_inventory(new,len(raw),verified_absent=gap); require(not signature_inventory(old,len(prefix)) and len(inv)==1 and inv[0]['xref']==first and inv[0]['byte_range']==br and inv[0]['covers_document_end'],'native signature range')
    return {'profile':'exact_itext_visible_classic_signature_v1','sha256':digest,'root':rid,'verified_absent':sorted(gap),'prefix_reported_size':first,'prefix_highest_indexed':sz0-1,'prefix_sha256':sha(prefix),'certificate_trust':'separate proof required','bound_preflight':False}


def classic_prefix_qpdf_result(code,stdout,stderr,path,proof):
    require(proof.get('profile')=='exact_itext_visible_classic_signature_v1' and proof.get('sha256') in VISIBLE_CLASSIC_INPUTS,'missing exact classic proof')
    bounds=VISIBLE_CLASSIC_INPUTS[proof['sha256']]; require(proof.get('prefix_reported_size')==bounds[-1] and proof.get('prefix_highest_indexed')==bounds[4]-1,'classic prior inventory mismatch')
    if code==0 and not stderr.strip(): return stdout
    expected=(f"WARNING: {path}: reported number of objects ({proof['prefix_reported_size']}) is not one plus the highest object number ({proof['prefix_highest_indexed']})\nqpdf: operation succeeded with warnings\n").encode()
    require(code==3 and stderr==expected,'unexpected classic prefix QPDF warning')
    return stdout


def classic_prefix_qpdf(path,proof):
    require(proof.get('sha256') in CLASSIC_PREFIX_SHA and proof.get('prefix_sha256')==CLASSIC_PREFIX_SHA[proof['sha256']] and sha(Path(path).read_bytes())==proof['prefix_sha256'],'classic prefix hash changed')
    return classic_prefix_qpdf_result(*run_bounded(['qpdf','--check',path],timeout=30,stdout_limit=16*1024*1024,stderr_limit=1024*1024),path,proof)


def signed_xref_qpdf_result(code, stdout, stderr, path, proof):
    """Only permit the exact missing-self-entry warning after independent profile proof.
    No general warning exemption; any repair, additional warning or different exit is rejected.
    """
    require(isinstance(proof,dict) and proof.get('profile')=='one_inactive_xref_stream_signature_v1'
            and type(proof.get('reported_object_count')) is int and type(proof.get('highest_indexed_object')) is int
            and proof['reported_object_count']==proof['highest_indexed_object']+2,'missing validated signed xref proof')
    if code==0 and not stderr.strip():return stdout
    expected=(f"WARNING: {path}: reported number of objects ({proof['reported_object_count']}) is not one plus the highest object number ({proof['highest_indexed_object']})\nqpdf: operation succeeded with warnings\n").encode()
    # QPDF 12.4.4 describes this exact missing-self-entry condition directly,
    # rather than reporting the equivalent object-count mismatch as QPDF 11.
    # Neither wording is accepted until the proof above has established the
    # exact omitted-self-entry profile, and no additional output is permitted.
    expected_missing_self=(f"WARNING: {path}: xref entry for the xref stream itself is missing - a common error handled correctly by qpdf and most other applications\nqpdf: operation succeeded with warnings\n").encode()
    require(code==3 and stderr in (expected,expected_missing_self),'external parser rejected or warned outside exact signed xref form')
    return stdout


def signed_xref_qpdf(path, argv, proof):
    require(argv in (['--check'],['--show-npages'],['--json','--json-key=attachments']), 'unexpected signed xref QPDF operation')
    code,stdout,stderr=run_bounded(['qpdf',*argv,path],timeout=30,stdout_limit=16*1024*1024,stderr_limit=1024*1024)
    return signed_xref_qpdf_result(code,stdout,stderr,path,proof)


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
    signed_xref_enabled=(publisher_poppler_free and profile.get('signed_incremental_profile')=='one_inactive_xref_stream_signature_v1'
        and 'signed_xref_stream_candidate' in profile.get('revision_profiles',[]))
    visible_enabled=(publisher_poppler_free and profile.get('signed_visible_incremental_profile')==VISIBLE_PROFILE
        and 'signed_visible_xref_candidate' in profile.get('revision_profiles',[]) and expected_sha==VISIBLE_IN13_SHA)
    visible_in20_enabled=(publisher_poppler_free and profile.get('signed_visible_in20_incremental_profile')==VISIBLE_IN20_PROFILE
        and profile.get('reviewed_legacy_uri_profile')=='exact_in20_two_historical_institution_links_v1'
        and profile.get('reviewed_signature_overlap_profile')=='exact_in20_horizontal_rule_110_pixels_v1'
        and 'signed_visible_in20_xref_candidate' in profile.get('revision_profiles',[]) and expected_sha==VISIBLE_IN20_SHA)
    classic_enabled=(publisher_poppler_free and profile.get('exact_classic_signed_profile')=='exact_itext_visible_classic_signature_v1' and 'exact_itext_visible_classic_signature_v1' in profile.get('revision_profiles',[]) and expected_sha in VISIBLE_CLASSIC_INPUTS)
    try:
        revision_profile, prefix = revision_envelope(raw)
    except ValueError:
        if classic_enabled:
            prefix=raw[:VISIBLE_CLASSIC_INPUTS[expected_sha][1]]
            revision_profile='exact_itext_visible_classic_signature_v1'
        else:
            if not (signed_xref_enabled or visible_enabled or visible_in20_enabled): raise
            prefix,_,_,_=signed_xref_read_revision(raw)
            revision_profile=('signed_visible_in20_xref_candidate' if visible_in20_enabled else
                              'signed_visible_xref_candidate' if visible_enabled else 'signed_xref_stream_candidate')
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
        signed_proof=None; classic_proof=None
        if revision_profile=='exact_itext_visible_classic_signature_v1':
            require(Path(path).read_bytes()==raw,'classic sealed input mismatch')
            classic_proof=classic_visible_validate(raw)
            require(classic_proof['sha256']==expected_sha,'classic proof hash mismatch')
            check_raw_pdf_actions(PdfReader(io.BytesIO(prefix),strict=True),profile['max_objects'],verified_classic_proof=classic_proof)
            prefix_fd=os.memfd_create('cannainsider-classic-prefix',os.MFD_ALLOW_SEALING|getattr(os,'MFD_CLOEXEC',0))
            try:
                with os.fdopen(os.dup(prefix_fd),'wb') as fp: fp.write(prefix)
                fcntl.fcntl(prefix_fd,getattr(fcntl,'F_ADD_SEALS',1033),seals)
                require(fcntl.fcntl(prefix_fd,getattr(fcntl,'F_GET_SEALS',1034))&seals==seals,'classic prefix snapshot not sealed')
                prefix_path=f'/proc/{os.getpid()}/fd/{prefix_fd}'
                require(Path(prefix_path).read_bytes()==prefix,'classic prefix snapshot differs')
                classic_prefix_qpdf(prefix_path,classic_proof)
            finally: os.close(prefix_fd)
            qpdf_backend=qpdf_check(path)
        elif revision_profile in ('signed_xref_stream_candidate','signed_visible_xref_candidate','signed_visible_in20_xref_candidate'):
            require(Path(path).read_bytes()==raw,'signed sealed input mismatch')
            signed_proof=(signed_visible_in20_validate(raw) if revision_profile=='signed_visible_in20_xref_candidate'
                else signed_visible_xref_validate(raw) if revision_profile=='signed_visible_xref_candidate'
                else signed_xref_validate(raw,check_actions=check_raw_pdf_actions,check_navigation=check_navigation,
                check_signature_fields=check_signature_fields,signature_inventory=signature_inventory))
            require(signed_proof['sha256']==expected_sha,'signed proof hash mismatch')
            prefix_fd=os.memfd_create('cannainsider-signed-prefix',os.MFD_ALLOW_SEALING|getattr(os,'MFD_CLOEXEC',0))
            try:
                with os.fdopen(os.dup(prefix_fd),'wb') as fp: fp.write(prefix)
                fcntl.fcntl(prefix_fd,getattr(fcntl,'F_ADD_SEALS',1033),seals)
                require(fcntl.fcntl(prefix_fd,getattr(fcntl,'F_GET_SEALS',1034))&seals==seals,'signed prefix snapshot not sealed')
                prefix_path=f'/proc/{os.getpid()}/fd/{prefix_fd}'
                require(Path(prefix_path).read_bytes()==prefix,'signed prefix differs')
                require(qpdf_check(prefix_path)=='qpdf_cli','signed prefix native check failed')
            finally: os.close(prefix_fd)
            if revision_profile in ('signed_visible_xref_candidate','signed_visible_in20_xref_candidate'):qpdf_check(path)
            else:signed_xref_qpdf(path,['--check'],signed_proof)
            qpdf_backend='qpdf_cli'
        else:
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
                reader, profile['max_objects'],allow_reviewed_legacy_uris=revision_profile=='signed_visible_in20_xref_candidate', verified_classic_proof=classic_proof
            )
            if prefix is not None and signed_proof is None and classic_proof is None:
                compare_hybrid_prefix(prefix, doc)
            signature_info = {'signature_fields': 0, 'signed_values': 0}
            root = reader.trailer['/Root']; form = root.get('/AcroForm')
            if form is not None:
                form = form.get_object()
                signature_info = check_signature_fields(form, len(raw))
            require(doc.embfile_count() == 0, 'embedded files')
            navigation = check_navigation(doc,allow_reviewed_legacy_uris=revision_profile=='signed_visible_in20_xref_candidate')
            signature_objects = signature_inventory(doc, len(raw), verified_absent=classic_proof['verified_absent'] if classic_proof else ())
            # Object budget already enforced.
            total_decoded = streams = metadata_streams = 0
            # Inspect every xref object's actual dictionary and decode streams.
            # Textual values, metadata, all visible pages and image content are
            # still reviewed in context privately by the publisher.
            for i in range(1, doc.xref_length()):
                if classic_proof and i in classic_proof['verified_absent']: continue
                obj = doc.xref_object(i, compressed=False)
                if not obj or obj == 'null': continue
                keys = set(doc.xref_get_keys(i)) if obj.lstrip().startswith('<<') else set()
                active_keys=ACTIVE_KEYS
                if classic_proof and i==classic_proof['root']:
                    require(classic_internal_destination(reader.trailer['/Root'],reader) and len(re.findall(r'/OpenAction\b',obj))==1,'classic catalog action mismatch')
                    active_keys=ACTIVE_KEYS-{'OpenAction'}
                require(not (keys & active_keys), 'active or embedded content')
                for name in ('Type', 'Subtype', 'S'):
                    require(doc.xref_get_key(i, name)[1] not in ACTIVE_VALUES, 'active or embedded object')
                # PDF name escapes and nested dictionaries cannot evade the
                # conservative name-token checks. False positives are holds.
                names = re.findall(r'/([^\s/<>()\[\]{}%]+)', obj)
                names = {re.sub(r'#([0-9A-Fa-f]{2})', lambda m: chr(int(m.group(1),16)), n) for n in names}
                require(not (names & active_keys) and not ({'/'+n for n in names} & ACTIVE_VALUES), 'unsupported active name')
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
                crosscheck_qpdf_pypdf(path, reader, pages, text_pages, signed_proof=(signed_proof if revision_profile=='signed_xref_stream_candidate' else None))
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
                **({'reviewed_horizontal_rule_overlap_pixels':signed_proof['reviewed_horizontal_rule_overlap_pixels']}
                   if revision_profile=='signed_visible_in20_xref_candidate' else {}),
                **({'verified_classic_internal_destination':True,'verified_classic_absent_xref_count':len(classic_proof['verified_absent'])} if classic_proof else {}),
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
