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

MK69581_SHA='63647036cc8323f5d4213a06dd887180031490604027b61c81008e2723ad2331'
MK69581_URI='mailto:epodatelna@mkcr.cz'; MK69581_URI_SHA='83cee7993d0efc76dfba38285ac93c2ddfb00db616fd9a994332995ea34ed1c7'
def _mk69581_exact(b):require(isinstance(b,bytes) and len(b)==272778 and hashlib.sha256(b).hexdigest()==MK69581_SHA,'exact candidate mismatch')
def _mk69581_value(u,spec):
 from urllib.parse import urlsplit
 x=urlsplit(u);require(u==MK69581_URI and u.isascii() and all(33<=ord(c)<127 for c in u) and hashlib.sha256(u.encode('ascii')).hexdigest()==MK69581_URI_SHA and x.scheme=='mailto' and not x.netloc and not x.query and not x.fragment and x.username is None and x.password is None and x.path=='epodatelna@mkcr.cz','exact reviewed URI mismatch')
def _mk69581_raw_bindings(r):
 pos=r.stream.tell();r.stream.seek(0);b=r.stream.read(272779);r.stream.seek(pos);_mk69581_exact(b)
 require(len(r.pages)==3 and not r.is_encrypted,'page count/encryption')
 refs=[(i,ref) for i,page in enumerate(r.pages) for ref in page.get('/Annots',[])]
 require(len(refs)==1 and refs[0][0]==0,'exact annotation count/page')
 ref=refs[0][1];obj=ref.get_object();require(isinstance(ref,IndirectObject) and (ref.idnum,ref.generation)==(2,0) and set(obj.keys())=={'/Type','/Subtype','/Rect','/Border','/F','/P','/StructParent','/A'} and str(obj['/Type'])=='/Annot' and str(obj['/Subtype'])=='/Link' and obj.raw_get('/P').idnum==1 and int(obj['/StructParent'])==1,'exact annotation identity')
 a=obj.raw_get('/A');v=a.get_object();require(isinstance(a,IndirectObject) and (a.idnum,a.generation)==(3,0) and isinstance(v,DictionaryObject) and set(v.keys())=={'/S','/URI'} and str(v['/S'])=='/URI','exact action identity');_mk69581_value(str(v['/URI']),None)
 return {id(v):id(obj)}
def _mk69581_native_bindings(d):
 _mk69581_exact(d.stream);require(len(d)==3 and not d.is_repaired and d.xref_length()==116,'native count')
 ls=[(i,x) for i,page in enumerate(d) for x in page.get_links()]
 require(len(ls)==1 and ls[0][0]==0 and ls[0][1]['xref']==2 and ls[0][1]['kind']==fitz.LINK_URI,'native exact link')
 _mk69581_value(ls[0][1]['uri'],None);return {2:(3,'mailto',MK69581_URI_SHA)}

MK69581_URI_PROFILE="exact_mk69581_single_revision_one_official_historical_mailto_v1"

# Individually reviewed historical MK attachment bytes only. No generic
# mailto allowance; independently bind each exact annotation, action and graph.
MK_ANNEX_URI_PROFILE = "exact_mk73197_mk34460_single_revision_official_mailto_v1"
MK_ANNEX_URI_INPUTS = {
    "062eb8434c118d36af466cc66f6a80e30f42de248b19fda8cef19c96458c7fff": (122193, 3, 125, 120, 1, 2, 3, 124),
    "185800c980cb925e811245eb8f8cf81a0ebf2502571d2d609935defae5d72fb3": (124868, 2, 123, 2, 69, 67, 68, 117),
}


def _mk_annex_uri_exact(raw):
    require(isinstance(raw, bytes), "MK annex exact candidate type")
    row = MK_ANNEX_URI_INPUTS.get(hashlib.sha256(raw).hexdigest())
    require(row is not None and len(raw) == row[0], "MK annex exact candidate mismatch")
    require(revision_envelope(raw) == ("single_revision", None), "MK annex revision mismatch")
    return row


def _mk_annex_uri_ref_is(ref, xref):
    return isinstance(ref, IndirectObject) and (ref.idnum, ref.generation) == (xref, 0)


def _mk_annex_uri_raw_bindings(reader):
    stream = reader.stream
    position = stream.tell()
    try:
        stream.seek(0)
        raw = stream.read(max(row[0] for row in MK_ANNEX_URI_INPUTS.values()) + 1)
    finally:
        stream.seek(position)
    _, pages, _, root, page, annot, action, _ = _mk_annex_uri_exact(raw)
    require(len(reader.pages) == pages and not reader.is_encrypted
            and _mk_annex_uri_ref_is(reader.trailer.raw_get('/Root'), root), "MK annex raw root/pages")
    refs = [(i, ref) for i, p in enumerate(reader.pages) for ref in p.get('/Annots', [])]
    require(len(refs) == 1 and refs[0][0] == 0, "MK annex exact annotation location/count")
    ref = refs[0][1]
    obj = ref.get_object()
    require(_mk_annex_uri_ref_is(ref, annot) and isinstance(obj, DictionaryObject)
            and set(obj.keys()) == {'/Type','/Subtype','/Rect','/Border','/F','/P','/StructParent','/A'}
            and str(obj['/Type']) == '/Annot' and str(obj['/Subtype']) == '/Link'
            and _mk_annex_uri_ref_is(obj.raw_get('/P'), page)
            and _mk_annex_uri_ref_is(reader.pages[0].indirect_reference, page)
            and int(obj['/StructParent']) == 1, "MK annex exact annotation identity")
    action_ref = obj.raw_get('/A')
    value = action_ref.get_object()
    require(_mk_annex_uri_ref_is(action_ref, action) and isinstance(value, DictionaryObject)
            and set(value.keys()) == {'/S','/URI'} and str(value['/S']) == '/URI', "MK annex exact action identity")
    _mk69581_value(str(value['/URI']), None)
    return {id(value): id(obj)}


def _mk_annex_uri_native_bindings(doc):
    _, pages, xref, root, page, annot, action, _ = _mk_annex_uri_exact(doc.stream)
    require(len(doc) == pages and not doc.is_repaired and not doc.needs_pass
            and not doc.is_encrypted and doc.xref_length() == xref and doc.pdf_catalog() == root
            and doc[0].xref == page, "MK annex native identity")
    links = [(i, link) for i, p in enumerate(doc) for link in p.get_links()]
    require(len(links) == 1 and links[0][0] == 0 and links[0][1]['xref'] == annot
            and links[0][1]['kind'] == fitz.LINK_URI, "MK annex native exact link")
    _mk69581_value(links[0][1]['uri'], None)
    return {annot: (action, 'mailto', MK69581_URI_SHA)}


# Exact owner-reviewed A-06 original: three visible click-only email links,
# including the same organization address on page 2 twice. Never authorize a
# mailto scheme generally, even for an institutional address. No URI bytes
# or addresses need to be persisted in source or receipts.
A06_URI_PROFILE = "exact_a06_hybrid_three_reviewed_mailto_v1"
A06_SHA = "90f2fa574bb8032e0736d8f49ff096545f69105104ae39fdbae481a431ce16f3"
A06_SIZE = 134654
A06_PREFIX_SHA = "ac5edc2451e44617bd4a4fbdebd4dc353e14912a6ddb705af24241336692b153"
A06_PREFIX_SIZE = 134470
# xref -> (page index, owning page xref, StructParent, URI SHA-256)
A06_LINKS = {
    28: (0, 3, 1, "7cdd7479e6e77baab2266452776a213da244a437a35fb95b4810f97df022d5f5"),
    31: (1, 29, 3, "65c383444655bc623810fd40055becfd77c32dce253f35e7f285869f1f7d9dbf"),
    32: (1, 29, 4, "65c383444655bc623810fd40055becfd77c32dce253f35e7f285869f1f7d9dbf"),
}


def _a06_uri_value(uri, spec):
    from urllib.parse import urlsplit
    require(isinstance(uri, str) and uri.isascii() and all(33 <= ord(c) < 127 for c in uri)
            and re.fullmatch(r"mailto:[A-Za-z0-9._+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", uri) is not None
            and sha(uri.encode("ascii")) == spec[-1], "A06 reviewed URI exact destination mismatch")
    parsed = urlsplit(uri)
    require(parsed.scheme == "mailto" and not parsed.netloc and not parsed.query and not parsed.fragment
            and parsed.username is None and parsed.password is None, "A06 reviewed URI shape mismatch")


def _a06_exact(raw, *, prefix=False):
    require(isinstance(raw, bytes), "A06 exact candidate type")
    if prefix:
        require(len(raw) == A06_PREFIX_SIZE and sha(raw) == A06_PREFIX_SHA,
                "A06 exact historical prefix mismatch")
        require(revision_envelope(raw) == ("single_revision", None), "A06 historical revision mismatch")
    else:
        require(len(raw) == A06_SIZE and sha(raw) == A06_SHA, "A06 exact candidate mismatch")
        kind, earlier = revision_envelope(raw)
        require(kind == "hybrid_xref_candidate" and earlier is not None, "A06 exact hybrid revision mismatch")
        _a06_exact(earlier, prefix=True)


def _a06_raw_uri_bindings(reader, *, prefix=False):
    import math
    stream = reader.stream
    position = stream.tell()
    try:
        stream.seek(0)
        raw = stream.read(A06_SIZE + 1)
    finally:
        stream.seek(position)
    _a06_exact(raw, prefix=prefix)
    require(len(reader.pages) == 2 and not reader.is_encrypted
            and _mk_annex_uri_ref_is(reader.trailer.raw_get('/Root'), 1), "A06 raw root/pages")
    reviewed = {}
    seen = set()
    for i, page in enumerate(reader.pages):
        require(_mk_annex_uri_ref_is(page.indirect_reference, (3, 29)[i]), "A06 exact page identity")
        for ref in page.get('/Annots', []):
            spec = A06_LINKS.get(getattr(ref, 'idnum', None))
            require(spec is not None and _mk_annex_uri_ref_is(ref, ref.idnum)
                    and ref.idnum not in seen and spec[0] == i and spec[1] == page.indirect_reference.idnum,
                    "A06 exact link location/count")
            obj = ref.get_object()
            require(isinstance(obj, DictionaryObject)
                    and set(obj.keys()) == {'/A','/BS','/F','/Rect','/StructParent','/Subtype'}
                    and str(obj['/Subtype']) == '/Link' and int(obj['/StructParent']) == spec[2]
                    and int(obj['/F']) == 4, "A06 exact annotation identity")
            border = obj.raw_get('/BS')
            require(isinstance(border, DictionaryObject) and set(border.keys()) == {'/W'}
                    and int(border['/W']) == 0, "A06 exact annotation border")
            rect = obj.raw_get('/Rect')
            require(isinstance(rect, ArrayObject) and len(rect) == 4
                    and all(math.isfinite(float(x)) for x in rect)
                    and float(rect[0]) < float(rect[2]) and float(rect[1]) < float(rect[3]), "A06 visible link rectangle")
            value = obj.raw_get('/A')
            require(isinstance(value, DictionaryObject) and set(value.keys()) == {'/S','/Type','/URI'}
                    and str(value['/Type']) == '/Action' and str(value['/S']) == '/URI'
                    and id(value) not in reviewed, "A06 exact direct action dictionary")
            _a06_uri_value(str(value['/URI']), spec)
            reviewed[id(value)] = id(obj)
            seen.add(ref.idnum)
    require(seen == set(A06_LINKS), "A06 complete raw URI link set")
    return reviewed


def _a06_native_uri_bindings(doc, *, prefix=False):
    _a06_exact(doc.stream, prefix=prefix)
    require(len(doc) == 2 and not doc.is_repaired and not doc.needs_pass and not doc.is_encrypted
            and doc.xref_length() == 140 and doc.pdf_catalog() == 1, "A06 native root/object identity")
    seen = {}
    for i, page in enumerate(doc):
        require(page.xref == (3, 29)[i], "A06 native page identity")
        for link in page.get_links():
            xref = link.get('xref')
            spec = A06_LINKS.get(xref)
            require(spec is not None and xref not in seen and spec[0] == i
                    and link.get('kind') == fitz.LINK_URI, "A06 native exact link identity")
            rect = link.get('from')
            require(rect is not None and not rect.is_empty and not rect.is_infinite and page.rect.contains(rect),
                    "A06 native link rectangle outside visible page")
            _a06_uri_value(link.get('uri', ''), spec)
            seen[xref] = (None, 'mailto', spec[-1])
    require(set(seen) == set(A06_LINKS), "A06 complete native URI link set")
    return seen


from urllib.parse import urlsplit
import math
from pypdf.generic import TextStringObject

# Separately gated ordinary strict single-revision mailto profile. It is not
# a generic URI scheme allowlist and never applies to signed or hybrid routes.
ORDINARY_MAILTO_PROFILE = "single_revision_visible_bare_mailto_v1"

def _ordinary_bare_mailto(uri):
    # Exactly one ASCII mailbox; deliberately excludes quoted names, unicode,
    # escapes, comments, display names, query/fragment, bcc, body and CR/LF.
    require(isinstance(uri,str) and uri.isascii() and len(uri)<=261,'bare mailto type/length')
    match=re.fullmatch(r'mailto:([A-Za-z0-9_+.-]{1,64})@([A-Za-z0-9.-]{1,253})',uri)
    require(match is not None,'bare mailto shape')
    local,domain=match.groups(); labels=domain.split('.')
    require(not local.startswith('.') and not local.endswith('.') and '..' not in local
            and len(labels)>=2 and re.fullmatch(r'[A-Za-z]{2,63}',labels[-1]) is not None
            and all(re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?',x) is not None for x in labels),
            'bare mailto mailbox syntax')
    parsed=urlsplit(uri);require(parsed.scheme=='mailto' and not parsed.netloc and not parsed.query and not parsed.fragment
            and parsed.username is None and parsed.password is None,'bare mailto parsed components')
    return sha(uri.encode('ascii'))

def _ordinary_ref_identity(ref):
    require(isinstance(ref,IndirectObject) and ref.generation==0 and ref.idnum>0,'mail link indirect identity')
    return ref.idnum

def _ordinary_rectangle(raw):
    require(len(raw)==4,'mail link rectangle shape')
    rect=[float(x) for x in raw]
    require(all(math.isfinite(x) and abs(x)<=10000 for x in rect) and rect[0]<rect[2] and rect[1]<rect[3], 'mail link rectangle bounds')
    return tuple(rect)

def _ordinary_mailto_raw_bindings(reader, *, max_objects):
    require(not reader.is_encrypted and '/Prev' not in reader.trailer and '/XRefStm' not in reader.trailer,'ordinary strict single revision only')
    require('/AcroForm' not in reader.trailer['/Root'],'ordinary mailto forms prohibited')
    rows={}; actions={}; owners={}
    for i,page in enumerate(reader.pages):
        page_ref=_ordinary_ref_identity(page.indirect_reference)
        array=page.get('/Annots', [])
        array=array.get_object() if hasattr(array,'get_object') else array
        require(isinstance(array,(list,ArrayObject)),'invalid annotations array')
        for ref in array:
            anno=ref.get_object();a=anno.get('/A')
            if a is None:continue
            value=a.get_object();uri=str(value.get('/URI','')) if isinstance(value,DictionaryObject) else ''
            if not uri.lower().startswith('mailto:'):continue
            require(_ordinary_ref_identity(ref) not in rows,'duplicate mail annotation')
            xref=ref.idnum
            require(str(anno.get('/Subtype'))=='/Link' and set(anno.keys())<={'/Type','/Subtype','/Rect','/Border','/BS','/F','/P','/A'}
                    and ('/Type' not in anno or str(anno['/Type'])=='/Annot')
                    and int(anno.get('/F',0)) in (0,4),'mail link visible ordinary dictionary')
            if '/P' in anno: require(_ordinary_ref_identity(anno.raw_get('/P'))==page_ref,'mail link wrong owning page')
            if '/Border' in anno:
                border=anno.raw_get('/Border');require(isinstance(border,ArrayObject) and len(border)==3 and all(float(x)==0 for x in border),'mail link border unsupported')
            if '/BS' in anno:
                border=anno.raw_get('/BS'); require(isinstance(border,DictionaryObject) and set(border.keys())=={'/W'} and float(border['/W'])==0,'mail link border unsupported')
            require(isinstance(anno.raw_get('/A'),DictionaryObject) and set(value.keys()) in ({'/S','/URI'},{'/Type','/S','/URI'})
                    and str(value.get('/S'))=='/URI' and ('/Type' not in value or str(value['/Type'])=='/Action')
                    and isinstance(value['/URI'],TextStringObject) and id(value) not in actions,'mail link direct action dictionary')
            rows[xref]=(i,page_ref,_ordinary_rectangle(anno.raw_get('/Rect')),_ordinary_bare_mailto(uri))
            actions[id(value)]=id(anno); owners[xref]=id(array)
    # Ownership and all indirect objects are checked by the existing single
    # raw action traversal below; do not repeat the full object graph here.
    return rows,actions,owners

def _ordinary_mailto_native_bindings(doc):
    require(not doc.is_repaired and not doc.is_encrypted and doc.embfile_count()==0,'ordinary native structure')
    rows={}
    for i,page in enumerate(doc):
        require(not list(page.widgets() or []),'ordinary native widgets prohibited')
        for link in page.get_links():
            uri=link.get('uri','')
            if not uri.lower().startswith('mailto:'):continue
            xref=link.get('xref');rect=link.get('from')
            require(type(xref) is int and xref>0 and xref not in rows and link.get('kind')==fitz.LINK_URI
                    and rect is not None and not rect.is_empty and not rect.is_infinite and page.rect.contains(rect),'native visible unique mail link')
            typ,value=doc.xref_get_key(xref,'Rect')
            require(typ=='array' and re.fullmatch(r'\[[\s+0-9.-]+\]',value),'native raw rectangle shape')
            rows[xref]=(i,page.xref,_ordinary_rectangle(value[1:-1].split()),_ordinary_bare_mailto(uri))
    return rows


def _ordinary_mailto_set_digest(rows):
    return sha(json.dumps(sorted(rows.items()),separators=(",",":")).encode())

def check_navigation(doc, *, allow_reviewed_legacy_uris=False, allow_mk69581_uri=False, allow_mk_annex_uri=False, allow_a06_uri=False, allow_ordinary_mailto=False):
    from urllib.parse import urlsplit

    links = 0
    signatures = 0
    require(sum((bool(allow_reviewed_legacy_uris), bool(allow_mk69581_uri), bool(allow_mk_annex_uri), bool(allow_a06_uri), bool(allow_ordinary_mailto))) <= 1, "profile exceptions cannot be combined")
    reviewed_links = (_a06_native_uri_bindings(doc) if allow_a06_uri else
                      _mk_annex_uri_native_bindings(doc) if allow_mk_annex_uri else
                      _mk69581_native_bindings(doc) if allow_mk69581_uri else
                      _reviewed_native_uri_bindings(doc) if allow_reviewed_legacy_uris else {})
    ordinary_rows = _ordinary_mailto_native_bindings(doc) if allow_ordinary_mailto else {}
    seen_ordinary = set()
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
                if xref in ordinary_rows:
                    require(xref not in seen_ordinary and _ordinary_bare_mailto(uri) == ordinary_rows[xref][-1],
                            "ordinary mailto native link mismatch")
                    seen_ordinary.add(xref)
                    continue
                if xref in reviewed_links:
                    require(xref not in seen_reviewed_links, 'duplicate historical URI link')
                    (_a06_uri_value if allow_a06_uri else _mk69581_value if allow_mk69581_uri or allow_mk_annex_uri else _reviewed_uri_value)(uri, reviewed_links[xref])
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

    require(seen_ordinary == set(ordinary_rows), "ordinary mailto native complete link set")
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
        **({'ordinary_mailto_links': len(seen_ordinary), 'ordinary_mailto_link_set_sha256': _ordinary_mailto_set_digest(ordinary_rows)} if ordinary_rows else {}),
        'uri_context_review_required': bool(links or seen_reviewed_links or seen_ordinary),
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



A09P1_SHA = "f80be0b481efa31011554d8354331510ba7325b60851273f3b664d3dd28aefea"
A09P1_ORPHAN_PROFILE = "exact_a09p1_two_unreferenced_http_actions_v1"
A09P1_LINKS = {
    47: ("http://www.konopijelek.cz/", 3, (60.1,253.59,160.05,273.08)),
    48: ("http://www.cannainsider.eu/", 4, (165.22,253.59,273.62,273.08)),
}

def _a09p1_orphan_bindings(reader, raw, max_objects):
    """Only these exact detached objects in the sealed source; never allow a live HTTP link."""
    from pypdf.generic import DictionaryObject, ArrayObject, IndirectObject
    require(len(raw)==252583 and sha(raw)==A09P1_SHA, "A09P1 exact original identity")
    require(not reader.is_encrypted and len(reader.pages)==13 and '/Prev' not in reader.trailer
            and not reader.xref_objStm, "A09P1 exact single revision graph")
    refs={(i,g) for g,objects in reader.xref.items() for i in objects if i>0}
    require(refs=={(i,0) for i in range(1,86)} and len(refs)<=max_objects,
            "A09P1 exact complete object inventory")
    forbidden={(47,0),(48,0)}
    seen=set()
    nodes=0
    def visit(value,depth=0):
        nonlocal nodes
        require(depth<=128,"A09P1 object nesting")
        if isinstance(value,IndirectObject):
            require((value.idnum,value.generation) not in forbidden,"A09P1 legacy URI object is referenced")
            return
        if not isinstance(value,(DictionaryObject,ArrayObject)):return
        if id(value) in seen:return
        seen.add(id(value));nodes+=1
        require(nodes<=max_objects*16,"A09P1 graph object budget")
        for child in (value.values() if isinstance(value,DictionaryObject) else value):visit(child,depth+1)
    visit(reader.trailer)
    bindings={}
    for number,generation in sorted(refs):
        obj=IndirectObject(number,generation,reader).get_object()
        visit(obj)
        if number in A09P1_LINKS:
            uri,struct,rect=A09P1_LINKS[number]
            require(isinstance(obj,DictionaryObject) and set(obj)=={'/A','/BS','/F','/Rect','/StructParent','/Subtype'}
                    and str(obj['/Subtype'])=='/Link' and obj['/F']==4 and obj['/StructParent']==struct
                    and tuple(float(x) for x in obj['/Rect'])==rect and obj['/BS']=={'/W':0},
                    "A09P1 detached Link identity")
            action=obj.raw_get('/A')
            require(isinstance(action,DictionaryObject) and set(action)=={'/S','/Type','/URI'}
                    and str(action['/S'])=='/URI' and str(action['/Type'])=='/Action'
                    and str(action['/URI'])==uri, "A09P1 detached URI identity")
            bindings[id(action)]=id(obj)
    require(len(bindings)==2,"A09P1 exact detached action count")
    return bindings

def check_raw_pdf_actions(reader, max_objects, *, allow_reviewed_legacy_uris=False, allow_mk69581_uri=False, allow_mk_annex_uri=False, allow_a06_uri=False, allow_ordinary_mailto=False, verified_classic_proof=None, verified_c2pa_proof=None, exact_a09p1_raw=None):
    require(sum((bool(allow_reviewed_legacy_uris),bool(allow_mk69581_uri),bool(allow_mk_annex_uri),bool(allow_a06_uri),bool(allow_ordinary_mailto),verified_classic_proof is not None,verified_c2pa_proof is not None,exact_a09p1_raw is not None))<=1,'profile exceptions cannot be combined')
    verified_classic_root=classic_raw_action_identity(reader,verified_classic_proof) if verified_classic_proof is not None else None
    verified_c2pa_roots=c2pa_raw_action_identity(reader,verified_c2pa_proof) if verified_c2pa_proof is not None else ()
    from pypdf.generic import (
        DictionaryObject, ArrayObject,
        IndirectObject, NameObject
    )
    from urllib.parse import urlsplit

    ordinary_rows, ordinary_actions, ordinary_owners = _ordinary_mailto_raw_bindings(reader,max_objects=max_objects) if allow_ordinary_mailto else ({},{},{})
    ordinary_seen_refs = {xref: 0 for xref in ordinary_rows}
    ordinary_seen_actions = {action: 0 for action in ordinary_actions}
    reviewed_actions = (_a09p1_orphan_bindings(reader,exact_a09p1_raw,max_objects) if exact_a09p1_raw is not None else
                        ordinary_actions if allow_ordinary_mailto else
                        _a06_raw_uri_bindings(reader) if allow_a06_uri else
                        _mk_annex_uri_raw_bindings(reader) if allow_mk_annex_uri else
                        _mk69581_raw_bindings(reader) if allow_mk69581_uri else
                        _reviewed_raw_uri_bindings(reader) if allow_reviewed_legacy_uris else {})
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

    def visit(value, depth=0, parent=None, parent_key=None, enumeration=False):
        nonlocal nodes

        require(depth <= 128,
                'PDF object nesting limit')

        if isinstance(value, IndirectObject):
            if allow_ordinary_mailto and value.idnum in ordinary_rows and not enumeration:
                require(value.generation == 0 and id(parent) == ordinary_owners[value.idnum],
                        "ordinary mail annotation referenced outside owning page array")
                ordinary_seen_refs[value.idnum] += 1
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
        if (allow_ordinary_mailto and isinstance(value, DictionaryObject)
                and str(value.get("/S", "")) == "/URI"
                and str(value.get("/URI", "")).lower().startswith("mailto:")):
            require(key in ordinary_actions and not enumeration and id(parent) == ordinary_actions[key]
                    and parent_key == "/A", "ordinary hidden or unbound mailto action")
            ordinary_seen_actions[key] += 1

        if key in seen_direct:
            return

        seen_direct.add(key)
        nodes += 1

        require(nodes <= max_objects * 16,
                'raw PDF traversal budget exceeded')

        if isinstance(value, DictionaryObject):

            require('/AA' not in value, 'automatic PDF action prohibited')
            if '/OpenAction' in value:
                require((verified_classic_root is not None and value is reader.trailer['/Root'] and signed_xref_ref(reader.trailer.raw_get('/Root'))==verified_classic_root and classic_internal_destination(value,reader)) or
                        (any(value is root for root in verified_c2pa_roots) and c2pa_exact_destination(value)),'automatic PDF action prohibited')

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

            for child_key, child in value.items():
                visit(child, depth + 1, value, str(child_key))

        else:
            for child in value:
                visit(child, depth + 1, value)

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
        visit(IndirectObject(number, generation, reader),enumeration=True)

    require(all(x == 1 for x in ordinary_seen_refs.values()) and all(x == 1 for x in ordinary_seen_actions.values()),
            "ordinary mail exact ownership/count")
    return {
        'raw_pdf_action_checks_completed': True,
        'raw_pdf_action_checks': actions,
        'raw_pdf_references': len(seen_refs),
        **({'ordinary_mailto_raw_links': len(ordinary_rows), 'ordinary_mailto_raw_link_set_sha256': _ordinary_mailto_set_digest(ordinary_rows)} if ordinary_rows else {})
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


# The independently reviewed MV-127234-6/OBP-2026 original alone: two
# identical historical revisions except the visible signature wiring and
# resources. No exception to HTTPS actions, strict QPDF, or privacy gates.
MV144_SHA = "913bcdf7ae3cc5f6c822ac083688bda3030cbe738d915172f5b7afaebd1a44a1"
MV144_PROFILE = "exact_mv144_visible_xref_stream_signature_v1"

def signed_visible_mv144_validate(raw):
    require(sha(raw)==MV144_SHA and len(raw)==189582, 'MV144 exact identity mismatch')
    prefix,prev,off,end=signed_xref_read_revision(raw)
    require((len(prefix),prev,off,end)==(101104,100542,189071,189556)
            and sha(prefix)=="0a070a8b2c32734daf4470df0861b6c9229205365bb94a00c2325453e5334c36",
            'MV144 strict revision envelope')
    before=PdfReader(io.BytesIO(prefix),strict=True)
    reader=PdfReader(io.BytesIO(raw),strict=True)
    require(not before.is_encrypted and not reader.is_encrypted,'MV144 encrypted PDF')
    with fitz.open(stream=prefix,filetype='pdf') as a,fitz.open(stream=raw,filetype='pdf') as b:
        require(not a.is_repaired and not b.is_repaired and not a.is_encrypted and not b.is_encrypted
                and a.embfile_count()==b.embfile_count()==0 and len(a)==len(b)==1
                and a.xref_length()==158 and b.xref_length()==178,'MV144 signature inventory')
        n=177
        require(set(b.xref_get_keys(n))=={'Root','Info','ID','Prev','Length','Index','W','Type','Size'}
                and b.xref_get_key(n,'Type')==('name','/XRef')
                and signed_xref_intval(b,n,'Prev')==prev
                and signed_xref_intval(b,n,'Size')==178
                and signed_xref_arr(b,n,'W')==[1,4,1]
                and signed_xref_intval(b,n,'Length')==132,'MV144 xref shape')
        nums=[1,153,*range(158,178)]
        require(signed_xref_arr(b,n,'Index')==[v for num in nums for v in (num,1)],
                'MV144 exact xref index')
        data=b.xref_stream(n);require(len(data)==132,'MV144 xref length')
        offsets={}
        for i,num in enumerate(nums):
            entry=data[6*i:6*i+6];pos=int.from_bytes(entry[1:5],'big')
            require(entry[0]==1 and entry[5]==0 and len(prefix)<pos<=off
                    and re.match(rb'%d 0 obj\b'%num,raw[pos:]) is not None,'MV144 xref offset')
            offsets[num]=pos
        require(offsets[n]==off and len(set(offsets.values()))==22
                and {i:v for i,v in reader.xref.get(0,{}).items() if v>=len(prefix)}==offsets
                and not any(i>=158 for i in reader.xref_objStm),'MV144 parser offset disagreement')
        require(signed_xref_ref(reader.trailer.raw_get('/Root'))==signed_xref_ref(before.trailer.raw_get('/Root'))==153
                and signed_xref_refnum(b,n,'Root')==153
                and signed_xref_ref(reader.trailer.raw_get('/Info'))==signed_xref_ref(before.trailer.raw_get('/Info'))==154
                and signed_xref_refnum(b,n,'Info')==154
                and reader.trailer['/ID']==before.trailer['/ID'],'MV144 trailer mismatch')
        root=reader.trailer['/Root'];prior=before.trailer['/Root']
        require('/AcroForm' not in prior and '/Perms' not in prior and '/Perms' not in root
                and signed_xref_ref(root.raw_get('/AcroForm'))==158,'MV144 form wiring')
        form=root['/AcroForm'];signed_xref_keys(form,{'/DA','/Fields','/SigFlags','/DR'})
        require(int(form['/SigFlags'])==3 and signed_xref_ref(form.raw_get('/Fields'))==159
                and len(form['/Fields'])==1 and signed_xref_ref(form['/Fields'][0])==163,'MV144 field wiring')
        w=form['/Fields'][0].get_object()
        signed_xref_keys(w,{'/FT','/T','/Type','/Subtype','/F','/P','/AP','/DA','/MK','/Rect','/V'})
        require(str(w['/FT'])=='/Sig' and str(w['/Type'])=='/Annot' and str(w['/Subtype'])=='/Widget'
                and int(w['/F'])==132 and list(map(float,w['/Rect']))==[485,10,585,60]
                and signed_xref_ref(w.raw_get('/P'))==1
                and signed_xref_ref(w.raw_get('/V'))==176,'MV144 widget')
        signed_xref_keys(w['/AP'],{'/N'})
        require(signed_xref_ref(w['/AP'].raw_get('/N'))==164,'MV144 appearance link')
        types={160:('/Encoding','null'),161:('/Font','/Type1'),162:('/Font','/Type1'),
               164:('/XObject','/Form'),165:('/XObject','/Form'),166:('/XObject','/Form'),
               167:('/XObject','/Form'),170:('/FontDescriptor','null'),173:('/Font','/CIDFontType2'),
               174:('/Font','/Type0'),175:('/XObject','/Image')}
        for i,(typ,sub) in types.items():
            require(b.xref_get_key(i,'Type')[1]==typ and b.xref_get_key(i,'Subtype')[1]==sub,'MV144 resource type')
        streams={164:28,165:56,166:13,167:1213,169:60628,171:562,172:131072,175:15000}
        require({i:len(b.xref_stream(i)) for i in range(158,177) if b.xref_is_stream(i)}==streams,
                'MV144 resource stream inventory')
        sig=w['/V'];signed_xref_keys(sig,{'/SubFilter','/Filter','/Type','/Contents','/ByteRange','/M'})
        br=list(map(int,sig['/ByteRange']))
        require(str(sig['/Type'])=='/Sig' and str(sig['/Filter'])=='/Adobe.PPKMS'
                and str(sig['/SubFilter'])=='/ETSI.CAdES.detached'
                and br==[0,159062,188974,608] and br[2]+br[3]==len(raw),'MV144 signature byte range')
        pos=offsets[176];stop=raw.find(b'endobj',br[2])
        contents=list(re.finditer(rb'/Contents[ \t\r\n]*(<([0-9A-Fa-f]+)>)',raw[pos:stop]))
        require(pos<br[1]<br[2]<stop<off and len(contents)==1
                and pos+contents[0].start(1)==br[1] and pos+contents[0].end(1)==br[2]
                and bytes.fromhex(contents[0].group(2).decode())==bytes(sig['/Contents']),'MV144 CMS token mismatch')
        prior_actions=check_raw_pdf_actions(before,20000)
        final_actions=check_raw_pdf_actions(reader,20000)
        require(prior_actions=={'raw_pdf_action_checks_completed':True,'raw_pdf_action_checks':2,'raw_pdf_references':157}
                and final_actions=={'raw_pdf_action_checks_completed':True,'raw_pdf_action_checks':2,'raw_pdf_references':177},
                'MV144 action inventory')
        pnav=check_navigation(a);fnav=check_navigation(b)
        require(pnav=={'https_links':1,'outline_entries':0,'signature_widgets':0,
                       'uri_context_review_required':True,'signature_trust_review_required':False}
                and fnav=={**pnav,'signature_widgets':1,'signature_trust_review_required':True},
                'MV144 navigation inventory')
        require(a[0].get_links()==b[0].get_links() and len(a[0].get_links())==1
                and a[0].get_links()[0]['uri']=='https://mv.gov.cz/', 'MV144 click-only HTTPS link mismatch')
        require(check_signature_fields(form,len(raw))=={'signature_fields':1,'signed_values':1},
                'MV144 signature fields')
        inv=signature_inventory(b,len(raw))
        require(not signature_inventory(a,len(prefix)) and inv==[{'xref':176,'byte_range':br,'covers_document_end':True}],
                'MV144 signature inventory mismatch')
        require(a.metadata==b.metadata and a.get_toc()==b.get_toc(),'MV144 metadata changed')
        for i in range(1,158):
            x=a.xref_object(i,compressed=False);y=b.xref_object(i,compressed=False)
            if i in (1,153):
                extra={'Annots'} if i==1 else {'AcroForm'}
                ak=set(a.xref_get_keys(i));bk=set(b.xref_get_keys(i))
                require(bk==ak|extra and all(a.xref_get_key(i,k)==b.xref_get_key(i,k) for k in ak-extra),
                        'MV144 historical dictionary changed')
            else:require(x==y,'MV144 historical object changed')
            require(a.xref_is_stream(i)==b.xref_is_stream(i),'MV144 historical stream type')
            if a.xref_is_stream(i):require(a.xref_stream(i)==b.xref_stream(i),'MV144 historical stream changed')
        require([signed_xref_ref(v) for v in before.pages[0]['/Annots']]==[2]
                and [signed_xref_ref(v) for v in reader.pages[0]['/Annots']]==[2,163],
                'MV144 existing link or signature annotation changed')
        pa,pb=a[0],b[0]
        require(pa.rect==pb.rect and pa.rotation==pb.rotation==0 and pa.rect.width*pa.rect.height<=20000000,
                'MV144 page geometry')
        require(pa.get_pixmap(annots=False,alpha=False).samples==pb.get_pixmap(annots=False,alpha=False).samples,
                'MV144 underlying page appearance changed')
        old=pa.get_pixmap(alpha=False);new=pb.get_pixmap(alpha=False)
        require(old.width==new.width and old.height==new.height and old.n==new.n==3,'MV144 raster geometry')
        widget=pb.first_widget
        require(widget is not None and widget.next is None and widget.field_type_string=='Signature','MV144 native widget')
        rect=widget.rect
        require(pa.rect.contains(rect) and rect.width==100 and rect.height==50
                and rect.x0==485 and rect.x1==585,'MV144 widget bounds')
        require(not any(fitz.Rect(v[:4]).intersects(rect) for v in pa.get_text('words'))
                and set(pa.get_pixmap(clip=rect,alpha=False).samples)=={255},'MV144 signature region not blank')
        ox,oy,ex,ey=rect.irect;osamp=old.samples;nsamp=new.samples;changed=False
        for y in range(old.height):
            off0=y*old.width*3;off1=off0+old.width*3
            if oy<=y<ey:
                a0=off0+ox*3;a1=off0+ex*3
                require(osamp[off0:a0]==nsamp[off0:a0] and osamp[a1:off1]==nsamp[a1:off1],
                        'MV144 signature pixels outside rectangle')
                changed|=osamp[a0:a1]!=nsamp[a0:a1]
            else:require(osamp[off0:off1]==nsamp[off0:off1],'MV144 signature pixels outside rectangle')
        require(changed,'MV144 visible signature not rendered')
        prev_words={(v[:4],v[4]) for v in pa.get_text('words')}
        final_words={(v[:4],v[4]) for v in pb.get_text('words')}
        require(prev_words<=final_words and all(fitz.Rect(rect.x0,rect.y0,rect.x1,rect.y1+0.25).contains(fitz.Rect(v[0])) for v in final_words-prev_words),
                'MV144 signature text outside widget')
    return {'profile':MV144_PROFILE,'sha256':sha(raw),'bound_preflight':False,
            'certificate_trust':'separate proof required'}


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


# Development candidate, not an installed policy. The two exact reviewed files
# are Adobe linearized, not incrementally appended; startxref=0 is the structural
# first-section sentinel and final startxref=116 addresses the first xref
# stream. The complete raw sequential index is independently cross-checked.
# QPDF --check still emits exact linearization warnings (exit 3); this optional
# profile records that fact, requires explicit policy adoption, and never
# represents a warning-free final inspection.
LINEARIZED_SIGNED_PROFILE = 'exact_adobe_linearized_signed_hint_warning_v1'
LINEARIZED_SIGNED_INPUTS = {
    # (size, split, total, front, tail, tailoff, hint, hintoff, hintlen,
    # firstend, pages, sigxref, fieldxref, check warning count, normalized hash)
    'fc73ed0c958ef3c5c296e5d22a0da406da9153ab2809264f97e4e4480c97a4ce': (
        169236,46,74,64,24,168862,73,495,283,45919,4,14,31,24,
        '4a25e9f053bd46a93a5a17f9c6922b8905fe88ca7f9f62e60be1920db56e8d56'),
    '0f76707a63f4c8db8f7dfda02d5f5cc5c33c2543b079a7cfb82faf402a2ccd0d': (
        182992,48,80,68,26,182615,79,502,298,56724,6,20,37,25,
        '55b59c1d747c96fc00a784052f5512cf12d8f629802f497c1b40c8c3afde313d'),
}

def exact_linearized_profile_enabled(profile, publisher_poppler_free, expected_sha):
    return (publisher_poppler_free and expected_sha in LINEARIZED_SIGNED_INPUTS
            and profile.get('exact_linearized_signed_profile') == LINEARIZED_SIGNED_PROFILE
            and LINEARIZED_SIGNED_PROFILE in profile.get('revision_profiles', []))

def linearized_qpdf_check_result(code, stdout, stderr, path, proof):
    # No generic warning or exit-code exception. Only the exact QPDF 12.4.4
    # diagnostic bytes after replacing its actual path prefix are eligible.
    require(isinstance(proof, dict) and proof.get('profile') == LINEARIZED_SIGNED_PROFILE
            and proof.get('sha256') in LINEARIZED_SIGNED_INPUTS, 'linearized proof identity')
    bounds = LINEARIZED_SIGNED_INPUTS[proof['sha256']]
    path = os.fsencode(path)
    require(proof.get('xref_rows') == bounds[2] and proof.get('full_signed_range') is True
            and proof.get('warning_count') == bounds[-2] and proof.get('warning_sha256') == bounds[-1],
            'linearized proof mismatch')
    require(code == 3 and stdout == (b'checking ' + path + b'\nPDF Version: 1.7\nFile is not encrypted\nFile is linearized\n'),
            'expected exact linearized warning exit/output')
    lines = stderr.splitlines(keepends=True)
    prefix = b'WARNING: ' + path + b': '
    require(len(lines) == bounds[-2] + 1 and lines[-1] == b'qpdf: operation succeeded with warnings\n'
            and all(line.startswith(prefix) and line.endswith(b'\n') for line in lines[:-1]),
            'unexpected linearized warning shape')
    normalized = b''.join(b'WARNING: <PDF>: ' + line[len(prefix):] for line in lines[:-1]) + lines[-1]
    require(sha(normalized) == bounds[-1], 'unexpected linearized warning bytes')
    return 'qpdf_cli_exact_linearization_warning'

def exact_linearized_signed_validate(raw, path, reader):
    # The caller runs this on the full sealed original before any warning
    # exception; path/raw/strict reader identities must agree. No bytes altered.
    digest=sha(raw); require(digest in LINEARIZED_SIGNED_INPUTS,'not an exact pinned linearized candidate')
    size,split,total,front,tail,tailoff,hint,hintoff,hintlen,firstend,pages,sigx,fieldx,wcount,wsha=LINEARIZED_SIGNED_INPUTS[digest]
    require(len(raw)==size and Path(path).read_bytes()==raw,'linearized sealed input mismatch')
    where=reader.stream.tell()
    try:
        reader.stream.seek(0); require(reader.stream.read(size+1)==raw,'linearized strict reader input mismatch')
    finally: reader.stream.seek(where)
    a=reader
    marker=list(re.finditer(rb'(?:(?<=\r)|(?<=\n)|\A)startxref[\r\n]+(\d+)[\r\n]+%%EOF[\r\n]',raw))
    require(len(marker)==2 and [int(x[1]) for x in marker]==[0,116]
            and not raw[marker[-1].end():].strip(),'linearized structural markers')
    require(not a.is_encrypted and len(a.pages)==pages and set(a.trailer)=={'/Root','/Info','/ID','/Size'}
            and int(a.trailer['/Size'])==total,'linearized parser and merged trailer')
    lin=a.get_object(split)
    signed_xref_keys(lin,{'/Linearized','/L','/O','/E','/N','/T','/H'})
    require(int(lin['/Linearized'])==1 and int(lin['/L'])==len(raw) and int(lin['/O'])==signed_xref_ref(a.pages[0].indirect_reference)
            and int(lin['/E'])==firstend and int(lin['/N'])==pages and int(lin['/T'])==tailoff-1 and list(lin['/H'])==[hintoff,hintlen],
            'linearized fields')
    require(a.xref[0][split]==16 and a.xref[0][front]==116 and a.xref[0][tail]==tailoff and a.xref[0][hint]==hintoff
            and raw[hintoff:hintoff+hintlen].rstrip().endswith(b'endobj'),'linearized indexed structures')
    rows={}; physical={}
    with fitz.open(stream=raw,filetype='pdf') as d:
        require(not d.is_encrypted and not d.is_repaired and len(d)==pages and d.xref_length()==total and d.embfile_count()==0,
                'linearized native parser')
        for xid,start,count,widths,expected_prev in ((front,split,total-split,[1,2,1],tailoff),(tail,0,split,[1,3,1],None)):
            x=a.get_object(xid)
            signed_xref_keys(x,{'/DecodeParms','/Filter','/ID','/Info','/Root','/Size','/Type','/W'} |
                             ({'/Index','/Prev'} if xid==front else set()))
            require(x['/Type']=='/XRef' and x['/Filter']=='/FlateDecode' and list(x.get('/Index',[0,x['/Size']]))==[start,count]
                    and int(x['/Size'])==start+count and list(x['/W'])==widths,'linearized xref shape')
            signed_xref_keys(x['/DecodeParms'],{'/Columns','/Predictor'})
            require(int(x['/DecodeParms']['/Columns'])==sum(widths) and int(x['/DecodeParms']['/Predictor'])==12,'linearized predictor')
            require(x.get('/Prev')==expected_prev and signed_xref_ref(x.raw_get('/Root'))==signed_xref_ref(a.trailer.raw_get('/Root'))
                    and signed_xref_ref(x.raw_get('/Info'))==signed_xref_ref(a.trailer.raw_get('/Info'))
                    and list(x['/ID'])==list(a.trailer['/ID']),'linearized xref identity/linkage')
            data=x.get_data();width=sum(widths);require(len(data)==count*width and data==d.xref_stream(xid),'linearized xref decode agreement')
            for i in range(count):
                off=i*width;line=[];k=start+i
                for w in widths:line.append(int.from_bytes(data[off:off+w],'big'));off+=w
                require(k not in rows,'linearized xref coverage overlap');rows[k]=tuple(line)
                typ,loc,gen=line
                if typ==0: require(k==0 and loc==0 and gen==0,'linearized unexpected free row')
                elif typ==1:
                    require(k>0 and gen==0 and 0<loc<len(raw) and re.match(rb'%d 0 obj\b'%k,raw[loc:]) is not None,'linearized physical object')
                    physical[k]=loc
                elif typ==2: require(k>0 and loc>0 and gen>=0,'linearized compressed entry')
                else: raise ValueError('unsupported linearized xref type')
        require(set(rows)==set(range(total)) and len(set(physical.values()))==len(physical),'linearized xref closure')
        require(a.xref=={0:physical} and a.xref_objStm=={k:v[1:] for k,v in rows.items() if v[0]==2},
                'linearized strict pypdf xref mismatch')
        scanned={}
        for m in re.finditer(rb'(?:\A|(?<=[\r\n]))(\d+) 0 obj\b',raw):
            k=int(m[1]);require(k not in scanned,'linearized duplicate physical header');scanned[k]=m.start(1)
        require(scanned==physical,'linearized physical xref closure')
        require(raw[:16].startswith(b'%PDF-1.7'),'linearized original header')
        ordered=sorted((v,k) for k,v in physical.items())
        for j,(offset,k) in enumerate(ordered):
            stop=ordered[j+1][0] if j+1<len(ordered) else len(raw);chunk=raw[offset:stop]
            ends=list(re.finditer(rb'(?:\A|(?<=[\r\n]))endobj\b',chunk))
            require(len(ends)==1,'linearized physical object end')
            ending=chunk[ends[0].end():]
            if k in (front,tail):
                require(re.fullmatch(rb'\s*startxref\s+\d+\s+%%EOF\s*',ending) is not None,'linearized trailer closure')
            else: require(not ending.strip(),'linearized unindexed content')
        qrows={}
        for line in run(['qpdf','--show-xref',path]).decode('ascii').splitlines():
            m=re.fullmatch(r'(\d+)/0: uncompressed; offset = (\d+)',line)
            if m:k,loc=map(int,m.groups());v=(1,loc,0)
            else:
                m=re.fullmatch(r'(\d+)/0: compressed; stream = (\d+), index = (\d+)',line)
                require(m is not None,'unexpected linearized qpdf xref row');k,loc,i=map(int,m.groups());v=(2,loc,i)
            require(k not in qrows,'duplicate linearized qpdf xref');qrows[k]=v
        require(qrows=={k:v for k,v in rows.items() if k},'linearized independent QPDF xref mismatch')
        from pypdf.generic import StreamObject
        for objstm in sorted(set(v[1] for v in rows.values() if v[0]==2)):
            o=a.get_object(objstm);require(isinstance(o,StreamObject) and o['/Type']=='/ObjStm' and o['/Filter']=='/FlateDecode','linearized object stream')
            signed_xref_keys(o,{'/Filter','/First','/N','/Type'})
            stream=o.get_data();cnt=int(o['/N']);first=int(o['/First'])
            require(0<cnt<=total and 0<first<len(stream) and d.xref_stream(objstm)==stream,'linearized object stream decode')
            header=stream[:first]
            require(re.fullmatch(rb'(?:\s*\d+\s+\d+){%d}\s*'%cnt,header) is not None,'linearized object stream header')
            nums=list(map(int,re.findall(rb'\d+',header)));pairs=list(zip(nums[::2],nums[1::2]));offs=[t[1] for t in pairs]
            require(len(set(x[0] for x in pairs))==cnt and offs==sorted(set(offs)) and offs[0]==0 and offs[-1]<len(stream)-first,'linearized object stream offsets')
            require({k:(2,objstm,j) for j,(k,off) in enumerate(pairs)}=={k:v for k,v in rows.items() if v[0]==2 and v[1]==objstm},'linearized compressed index closure')
        # Strictly establish physical signature contents-only exclusion and
        # exact full-file signed range. Ordinary action/navigation/widget scans
        # still run in inspect_structure unmodified, after this proof.
        form=a.trailer['/Root']['/AcroForm'];require(len(form['/Fields'])==1,'linearized field count')
        field=form['/Fields'][0];require(signed_xref_ref(field)==fieldx,'linearized exact field')
        sig=field.get_object().raw_get('/V');require(signed_xref_ref(sig)==sigx,'linearized exact signature')
        sig=sig.get_object();require(sig['/SubFilter']=='/adbe.pkcs7.detached','linearized signature subfilter')
        br=list(map(int,sig['/ByteRange']));require(len(br)==4 and br[0]==0 and 0<br[1]<br[2]<len(raw)
                    and br[2]+br[3]==len(raw),'linearized full ByteRange')
        inv=signature_inventory(d,len(raw))
        require(len(inv)==1 and inv[0]['xref']==sigx and inv[0]['byte_range']==br and inv[0]['covers_document_end'],'linearized native signature inventory')
        pos=physical[sigx];end=raw.find(b'endobj',br[2]);match=list(re.finditer(rb'/Contents[ \r\n\t]*(<([A-Fa-f0-9]+)>)',raw[pos:end]))
        require(len(match)==1 and pos+match[0].start(1)==br[1] and pos+match[0].end(1)==br[2]
                and bytes.fromhex(match[0][2].decode())==bytes(sig['/Contents']),'linearized physical Contents gap')
        require(all(bool(d.xref_object(k,compressed=False)) and d.xref_object(k,compressed=False)!='null' for k in range(1,total)),
                'linearized native xref closure')
    return {'profile':LINEARIZED_SIGNED_PROFILE,'sha256':digest,'xref_rows':total,
            'full_signed_range':True,'warning_count':wcount,'warning_sha256':wsha}

def exact_linearized_qpdf(path,proof):
    require(proof.get('sha256') in LINEARIZED_SIGNED_INPUTS
            and sha(Path(path).read_bytes())==proof['sha256'],'linearized QPDF exact source mismatch')
    return linearized_qpdf_check_result(*run_bounded(['qpdf','--check',path],timeout=30,
              stdout_limit=16*1024*1024,stderr_limit=1024*1024),path,proof)



# Exactly one owner-reviewed C2PA append candidate. This profile asserts
# structural evidence only; separate independently authenticated C2PA
# signature, issuer revocation, untrusted-time limitation, provenance, privacy
# and owner review remain mandatory. No generic embedded-file exception.
from pypdf.generic import StreamObject, TextStringObject, ByteStringObject, BooleanObject
import struct
C2PA_OUT49_PROFILE='exact_out49_c2pa_append_v1'
C2PA_OUT49_SHA='ff64c35f15aaebf60ab7f2df236ee6ac907bff4ef747f8936d74544168e1055c'
C2PA_OUT49_PREFIX_SHA='b299d071e476bc7ea3771eb5c88dff93ad6c78e79149ba78d932d8e9d386c22b'
C2PA_OUT49_MANIFEST_SHA='bb906625f11c912c3f838da443a0b7cb11952df836d8febf9424f16730a18402'
C2PA_OUT49_GRAPH_SHA='1d9bd2920ed83423dbe77f8aa6afd5bc3cac4f1294b840531c9cf4f3f3596fb4'
C2PA_OUT49_ASSET_SHA='de3f3d767b3642c67fcfde37e867cee1b53b6453bbda0dcfb3edf4df0d212bd5'
C2PA_OUT49_EXTERNAL_VALIDATOR_REPORT_SHA='61118352b5d648a6f4ea5de1f0ee08e19649348fb44e14a9db7597e4342520b6'

def c2pa_canon(v):
    if isinstance(v, IndirectObject):return ['ref', v.idnum, v.generation]
    if isinstance(v, DictionaryObject):return ['dict', [[k,c2pa_canon(v.raw_get(k))] for k in sorted(v.keys(), key=str)], [sha(v.get_data()),sha(v._data)] if isinstance(v,StreamObject) else None]
    if isinstance(v, ArrayObject):return ['array',[c2pa_canon(x) for x in v]]
    if isinstance(v, BooleanObject):return ['bool',v.value]
    if isinstance(v, NullObject):return ['null']
    if isinstance(v, NameObject):return ['name',str(v)]
    if isinstance(v, TextStringObject):return ['text',str(v),sha(v.original_bytes)]
    if isinstance(v, ByteStringObject):return ['bytes',sha(bytes(v))]
    if isinstance(v, NumberObject):return ['int',int(v)]
    if isinstance(v, FloatObject):return ['float',str(v)]
    raise ValueError('unsupported graph primitive '+type(v).__name__)
def c2pa_exactref(ref,n,g):return isinstance(ref,IndirectObject) and (ref.idnum,ref.generation)==(n,g)
def c2pa_digest(v):return sha(json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())
def c2pa_jumbf_boxes(b):
    ans=[]
    def walk(p,q,depth):
        require(depth<=8,'JUMBF depth')
        while p<q:
            require(len(ans)<64 and q-p>=8,'JUMBF count/header')
            n,t=struct.unpack_from('>I4s',b,p)
            require(n>=8 and p+n<=q and t in (b'jumb',b'jumd',b'bfdb',b'bidb',b'cbor'),'JUMBF type/length')
            ans.append([depth,p,n,t.decode()])
            if t==b'jumb':walk(p+8,p+n,depth+1)
            p+=n
        require(p==q,'JUMBF trailing bytes')
    walk(0,len(b),0)
    require(len(ans)==22 and ans[0]==[0,0,24296,'jumb'],'JUMBF shape')
    return ans
def c2pa_exact_destination(root):
    a=root.raw_get('/OpenAction')
    return isinstance(a,ArrayObject) and len(a)==5 and c2pa_exactref(a[0],1,0) and str(a[1])=='/XYZ' and isinstance(a[2],NullObject) and isinstance(a[3],NullObject) and isinstance(a[4],NumberObject) and int(a[4])==0


def c2pa_raw_action_identity(reader, proof):
    require(proof=={'profile':C2PA_OUT49_PROFILE,'sha256':C2PA_OUT49_SHA,'prefix_sha256':C2PA_OUT49_PREFIX_SHA},'exact C2PA proof missing')
    where=reader.stream.tell()
    try:
        reader.stream.seek(0); data=reader.stream.read(125163)
    finally: reader.stream.seek(where)
    full=len(data)==125162 and sha(data)==C2PA_OUT49_SHA
    prior=len(data)==99997 and sha(data)==C2PA_OUT49_PREFIX_SHA
    require(full or prior,'exact C2PA action reader identity mismatch')
    require(c2pa_exactref(reader.trailer.raw_get('/Root'),216,1 if full else 0),'exact C2PA root binding mismatch')
    require(c2pa_exactref(reader.pages[0].indirect_reference,1,0),'exact C2PA first page binding')
    roots=(reader.trailer['/Root'], reader.get_object(IndirectObject(216,0,reader))) if full else (reader.trailer['/Root'],)
    require(all(c2pa_exact_destination(r) for r in roots),'exact C2PA internal destination')
    return roots

def c2pa_validate_graph(raw, profile):
    require(len(raw)==125162 and sha(raw)==C2PA_OUT49_SHA,'candidate bytes differ')
    pfx=raw[:99997];require(sha(pfx)==C2PA_OUT49_PREFIX_SHA,'prefix differs')
    require([(m.start(),int(m.group(1))) for m in re.finditer(rb'startxref\s*(\d+)\s*%%EOF',raw)]==[(99975,95429),(125139,124934)],'revision pointers')
    require(raw[95429:95429+11]==b'xref\n0 218\n','prefix xref header')
    old_entries={}
    lines=raw[95440:99800].splitlines()
    require(len(lines)==218,'prefix entry count')
    for n,line in enumerate(lines):
        m=re.fullmatch(rb'(\d{10}) (\d{5}) ([fn]) ?',line)
        require(m is not None,'prefix xref row')
        off,g,status=int(m[1]),int(m[2]),m[3]
        if n==0:require((off,g,status)==(0,65535,b'f'),'prefix free entry')
        else:
            require(g==0 and status==b'n' and raw[off:off+len(f'{n} 0 obj')]==f'{n} 0 obj'.encode(),'prefix xref points to wrong object')
            old_entries[n]=off
    tail=raw[124934:]
    require(tail.startswith(b'xref\n216 1\n0000099997 00001 n \n218 2\n0000100336 00000 n \n0000124736 00000 n \ntrailer\n<< /Size 220 /Root 216 1 R /Prev 95429 /ID ['),'append xref/trailer exact shape')
    require([(99997+m.start(),m.group(0)) for m in re.finditer(rb'(?m)^\d+ \d+ obj\r?$',raw[99997:])]==[(99997,b'216 1 obj'),(100336,b'218 0 obj'),(124736,b'219 0 obj')],'append object inventory')
    old=PdfReader(io.BytesIO(pfx),strict=True);new=PdfReader(io.BytesIO(raw),strict=True)
    require(not old.is_encrypted and not new.is_encrypted and len(old.pages)==len(new.pages)==5,'pypdf page/crypto')
    require(old.xref[0]==old_entries and new.xref[0]=={**old_entries,218:100336,219:124736} and new.xref[1]=={216:99997} and not old.xref_objStm and not new.xref_objStm,'independent xref disagreement')
    require(c2pa_exactref(old.trailer.raw_get('/Root'),216,0) and c2pa_exactref(new.trailer.raw_get('/Root'),216,1),'root generation')
    require(c2pa_exactref(old.trailer.raw_get('/Info'),217,0) and c2pa_exactref(new.trailer.raw_get('/Info'),217,0),'pypdf inherited Info')
    require(c2pa_canon(old.trailer.raw_get('/ID'))==c2pa_canon(new.trailer.raw_get('/ID')) and c2pa_canon(old.trailer.raw_get('/DocChecksum'))==c2pa_canon(new.trailer.raw_get('/DocChecksum')),'ID/checksum changed')
    oldroot=old.trailer['/Root'];newroot=new.trailer['/Root'];historical=new.get_object(IndirectObject(216,0,new))
    require(c2pa_canon(oldroot)==c2pa_canon(historical),'historical root changed')
    require(set(newroot.keys())-set(oldroot.keys())=={'/AF','/Names'} and not set(oldroot.keys())-set(newroot.keys()),'root changed outside manifest edges')
    require(all(c2pa_canon(oldroot.raw_get(k))==c2pa_canon(newroot.raw_get(k)) for k in oldroot.keys()),'root prior values changed')
    require(c2pa_exact_destination(oldroot) and c2pa_exact_destination(newroot) and c2pa_exact_destination(historical),'non-internal destination')
    entries=[]
    for n in range(1,218):
        x=old.get_object(IndirectObject(n,0,old));y=new.get_object(IndirectObject(n,0,new))
        require(c2pa_canon(x)==c2pa_canon(y),'old raw graph object changed '+str(n))
        entries.append([n,0,c2pa_digest(c2pa_canon(x))])
    af=newroot.raw_get('/AF');names=newroot.raw_get('/Names')
    require(isinstance(af,ArrayObject) and len(af)==1 and c2pa_exactref(af[0],219,0),'bad AF edge')
    require(set(names.keys())=={'/EmbeddedFiles'} and set(names['/EmbeddedFiles'].keys())=={'/Names'},'unexpected name trees')
    namearr=names['/EmbeddedFiles'].raw_get('/Names')
    require(isinstance(namearr,ArrayObject) and len(namearr)==2 and str(namearr[0])=='Content Credentials' and c2pa_exactref(namearr[1],219,0),'bad names edge')
    filespec=new.get_object(IndirectObject(219,0,new));stream=new.get_object(IndirectObject(218,0,new))
    require(set(filespec)=={'/AFRelationship','/Desc','/F','/EF','/Subtype','/Type','/UF'} and str(filespec['/AFRelationship'])=='/C2PA_Manifest' and str(filespec['/Type'])=='/Filespec' and str(filespec['/Subtype'])=='application/c2pa' and all(str(filespec[x])=='Content Credentials' for x in ('/Desc','/F','/UF')),'filespec exact dictionary')
    require(set(filespec['/EF'])=={'/F'} and c2pa_exactref(filespec['/EF'].raw_get('/F'),218,0),'filespec stream edge')
    require(isinstance(stream,StreamObject) and set(stream)=={'/Type','/Subtype'} and str(stream['/Type'])=='/EmbeddedFile' and str(stream['/Subtype'])=='/application/c2pa','manifest stream exact fields')
    manifest=stream.get_data();require(len(manifest)==24296 and sha(manifest)==C2PA_OUT49_MANIFEST_SHA and manifest==stream._data==raw[100422:124718],'manifest bytes/offset')
    require(list(new.attachments)==['Content Credentials'] and new.attachments['Content Credentials']==[manifest] and not list(old.attachments),'pypdf sole expected attachment')
    boxes=c2pa_jumbf_boxes(manifest)
    with fitz.open(stream=pfx,filetype='pdf') as a, fitz.open(stream=raw,filetype='pdf') as b:
        require(220<=profile['max_objects'] and 5<=profile['max_pages'],'exact C2PA object/page budget')
        require(not a.is_encrypted and not b.is_encrypted and not a.is_repaired and not b.is_repaired and a.page_count==b.page_count==5 and a.xref_length()==218 and b.xref_length()==220,'native structure')
        require(a.embfile_count()==0 and b.embfile_count()==1 and b.embfile_get(0)==manifest,'native sole attachment')
        require(all(a.xref_object(n,compressed=False)==b.xref_object(n,compressed=False) and (not a.xref_is_stream(n) or a.xref_stream_raw(n)==b.xref_stream_raw(n)) for n in old_entries if n!=216),'old native object changed')
        require(a.get_xml_metadata()==b.get_xml_metadata() and a.get_toc(simple=False)==b.get_toc(simple=False),'XMP/TOC disagreement')
        diffs=[k for k in a.metadata.keys()|b.metadata.keys() if a.metadata.get(k)!=b.metadata.get(k)]
        require(set(diffs)=={'author','title','creator','producer','creationDate'} and all(a.metadata[k] and b.metadata[k]=='' for k in diffs),'unexpected native metadata distinction')
        require(c2pa_canon(old.trailer['/Info'])==c2pa_canon(new.trailer['/Info']),'Info object identity changed')
        pages=[];text_pages=0;text_bytes=0
        for n in range(5):
            pa,pb=a[n],b[n];require(0<pa.rect.width<=10000 and 0<pa.rect.height<=10000 and pa.rect.width*pa.rect.height<=20000000,'page render budget exceeded');ta,tb=pa.get_text(),pb.get_text();pix=pa.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False);qix=pb.get_pixmap(matrix=fitz.Matrix(1,1),alpha=False)
            require(pa.rect==pb.rect and ta==tb and pix.samples==qix.samples and old.pages[n].extract_text()==new.pages[n].extract_text(),'page content changed')
            require(not list(pa.annots() or []) and not list(pb.annots() or []) and not list(pa.widgets() or []) and not list(pb.widgets() or []),'unexpected page annotation/widget')
            text_bytes+=len(ta.encode('utf-8'));require(text_bytes<=16*1024*1024,'text budget exceeded');text_pages+=bool(ta.strip())
            pages.append({'page':n+1,'pixels_sha256':sha(pix.samples),'text_sha256':sha(ta.encode()),'visible_geometry_equal':True})
        nav=check_navigation(b)
        require(check_navigation(a)==nav and nav['https_links']==0 and nav['signature_widgets']==0 and nav['outline_entries']==10 and signature_inventory(a,len(pfx))==signature_inventory(b,len(raw))==[],'navigation/signature inventory')
        require('/AcroForm' not in oldroot and '/AcroForm' not in newroot,'unexpected signature form')
        proof={'profile':C2PA_OUT49_PROFILE,'sha256':C2PA_OUT49_SHA,'prefix_sha256':C2PA_OUT49_PREFIX_SHA}
        raw_checks=[check_raw_pdf_actions(old,profile['max_objects'],verified_c2pa_proof=proof),check_raw_pdf_actions(new,profile['max_objects'],verified_c2pa_proof=proof)]
        require([x['raw_pdf_action_checks'] for x in raw_checks]==[0,0] and [x['raw_pdf_references'] for x in raw_checks]==[217,220],'unexpected exact action inventory')
        # Use exactly current native dictionary name scans, allowing only known
        # exact edges after independent complete object binding above.
        for d,exc in ((a,{216:({'OpenAction'},set())}),(b,{216:({'OpenAction','AF','EmbeddedFiles'},set()),218:({'EmbeddedFile'},{'/EmbeddedFile'}),219:({'EF'},{'/Filespec'})})):
            total=streams=metadata_streams=0
            for n in range(1,d.xref_length()):
                obj=d.xref_object(n,compressed=False)
                require(obj and obj!='null','missing native xref object')
                names={re.sub(r'#([0-9A-Fa-f]{2})',lambda m:chr(int(m.group(1),16)),v) for v in re.findall(r'/([^\s/<>()\[\]{}%]+)',obj)}
                flags=(names&ACTIVE_KEYS,{'/'+v for v in names}&ACTIVE_VALUES)
                require(flags==exc.get(n,(set(),set())),'unsupported native active name '+str(n))
                if d.xref_is_stream(n):
                    dec=d.xref_stream(n);require(dec is not None,'undecodable stream')
                    total+=len(dec);streams+=1
                    require(total<=min(profile['max_decoded_bytes'],64*1024*1024),'decoded stream budget')
                    if d.xref_get_key(n,'Type')[1]=='/Metadata' or d.xref_get_key(n,'Subtype')[1]=='/XML': metadata_streams+=1
        require(d is b,'exact native scan order')
        require(c2pa_digest(entries)==C2PA_OUT49_GRAPH_SHA,'historical graph digest mismatch')
        # The independent official signed C2PA report bound this exact manifest
        # to this exact asset-exclusion interval. We rederive the asset hash
        # locally without calling a validator/network or claiming certificate trust.
        require(sha(raw[:100422]+raw[124718:])==C2PA_OUT49_ASSET_SHA,'asset hash mismatch')
        require(manifest.count(bytes.fromhex(C2PA_OUT49_ASSET_SHA))==1 and manifest[3074:3106]==bytes.fromhex(C2PA_OUT49_ASSET_SHA),'manifest asset digest binding mismatch')
        return {'prefix':pfx,'final_reader':new,'prefix_reader':old,'navigation':nav,
                'raw_actions':raw_checks[1],'streams':streams,'metadata_streams':metadata_streams,
                'decoded_bytes':total,'text_pages':text_pages,'pages':len(pages),
                'graph_sha256':c2pa_digest(entries),'jumbf_box_count':len(boxes),
                'projection_fields':sorted(diffs)}


def c2pa_inspect_structure(raw, *, declared_pages, profile, policy_sha):
    require(len(raw)==125162 and sha(raw)==C2PA_OUT49_SHA and declared_pages==5,'exact C2PA candidate identity/page mismatch')
    import fcntl
    require(sys.platform=='linux','Linux sealed snapshot required')
    seals=(getattr(fcntl,'F_SEAL_WRITE',0x0008)|getattr(fcntl,'F_SEAL_GROW',0x0004)|
           getattr(fcntl,'F_SEAL_SHRINK',0x0002)|getattr(fcntl,'F_SEAL_SEAL',0x0001))
    fds=[]
    try:
        for label,data in (('cannainsider-c2pa-full',raw),('cannainsider-c2pa-prefix',raw[:99997])):
            fd=os.memfd_create(label,os.MFD_ALLOW_SEALING|getattr(os,'MFD_CLOEXEC',0));fds.append(fd)
            with os.fdopen(os.dup(fd),'wb') as fp:fp.write(data)
            fcntl.fcntl(fd,getattr(fcntl,'F_ADD_SEALS',1033),seals)
            require(fcntl.fcntl(fd,getattr(fcntl,'F_GET_SEALS',1034))&seals==seals,'exact C2PA snapshot not sealed')
        full_path,prefix_path=(f'/proc/{os.getpid()}/fd/{f}' for f in fds)
        require(Path(full_path).read_bytes()==raw and sha(Path(prefix_path).read_bytes())==C2PA_OUT49_PREFIX_SHA,'exact C2PA sealed bytes mismatch')
        # Native QPDF must pass without any warnings for BOTH revisions.
        require(qpdf_check(prefix_path)=='qpdf_cli' and qpdf_check(full_path)=='qpdf_cli','exact C2PA QPDF check')
        proof=c2pa_validate_graph(Path(full_path).read_bytes(),profile)
        require(proof['prefix']==Path(prefix_path).read_bytes(),'exact C2PA prefix binding mismatch')
        crosscheck_qpdf_pypdf(prefix_path,proof['prefix_reader'],5,proof['text_pages'])
        require(run(['qpdf','--show-npages',full_path]).strip()==b'5','exact C2PA QPDF page count')
        inventory=json.loads(run(['qpdf','--json','--json-key=attachments',full_path]))
        c2pa_check_attachments(inventory)
        total=0;present=False
        for page in proof['final_reader'].pages:
            x=page.extract_text()
            total+=len(x.encode('utf-8'));require(total<=16*1024*1024,'secondary text budget exceeded')
            present=present or bool(x.strip())
        require(present==bool(proof['text_pages']),'exact C2PA secondary text disagreement')
        require(sha(Path(full_path).read_bytes())==C2PA_OUT49_SHA,'exact C2PA sealed bytes differ')
        markers={
            'verified_c2pa_attachment_count':1,'verified_c2pa_manifest_bytes':24296,
            'verified_c2pa_jumbf_boxes':proof['jumbf_box_count'],
            'verified_c2pa_manifest_sha256':C2PA_OUT49_MANIFEST_SHA,
            'verified_c2pa_asset_sha256':C2PA_OUT49_ASSET_SHA,
            'verified_c2pa_prefix_sha256':C2PA_OUT49_PREFIX_SHA,
            'verified_c2pa_historical_graph_sha256':proof['graph_sha256'],
            'verified_c2pa_old_objects_equal':217,'verified_c2pa_page_content_equal':5,
            'verified_c2pa_raw_info_xmp_equal':True,
            'verified_c2pa_native_metadata_equal':False,
            'verified_c2pa_native_info_projection_omits':proof['projection_fields'],
            'verified_c2pa_internal_destination':True,
            'c2pa_external_validator_report_sha256_required':C2PA_OUT49_EXTERNAL_VALIDATOR_REPORT_SHA,
            'c2pa_signature_and_revocation_review_required':True,
            'c2pa_context_review_required':True,'c2pa_trusted_signing_time_asserted':False
        }
        return {'schema':'cannainsider-cloud-simple-pdf-preflight-v1','status':'development_preflight_completed',
                'candidate_sha256':C2PA_OUT49_SHA,'candidate_size_bytes':len(raw),'qpdf_backend':'qpdf_cli',
                'policy_sha256':policy_sha,'pages':proof['pages'],'decoded_streams':proof['streams'],
                'metadata_streams':proof['metadata_streams'],'decoded_bytes':proof['decoded_bytes'],
                'text_pages':proof['text_pages'],'revision_profile':C2PA_OUT49_PROFILE,
                'checks':['qpdf_check','pypdf_strict','pymupdf_no_repair','qpdf_pypdf_text_and_structure_bound','sealed_exact_bytes'],
                'navigation':{**proof['navigation'],**proof['raw_actions'],**markers,
                              'signature_fields':0,'signed_values':0,'signature_objects':[],
                              'signature_trust_review_required':True},
                'development_candidate':True,'contextual_review_required':True,
                'policy_authenticated':False,'publication_authorized':False,'published':False}
    finally:
        for fd in fds:os.close(fd)


def c2pa_check_attachments(inventory):
    require(inventory.get('version')==2 and inventory.get('attachments')=={
        'Content Credentials':{'description':'Content Credentials','filespec':'219 0 R',
        'names':{'/F':'Content Credentials','/UF':'Content Credentials'},
        'preferredcontents':'218 0 R','preferredname':'Content Credentials',
        'streams':{'/F':{'checksum':None,'creationdate':None,'mimetype':'application/c2pa','modificationdate':None}}}},
        'exact C2PA QPDF attachment disagreement')


# Separately pinned IN71 profile: exact source and independently closed historical graph.
IN71_SHA='26a94f103343a867e531b8de2466c8e39be21906dd298d966c1412d8ef74286e'
IN71_PROFILE='exact_in71_five_classic_revisions_v1'
def exact_in71_validate(raw, profile):
    import fcntl
    PROFILE = 'exact_in71_five_classic_revisions_v1'
    SIZES = (349961,359818,370444,393210,473210)
    DIGESTS = (
     '3fbef812fae79a29e7618a9a679606f6b038fb62335544d62886ce1795e0b063',
     '0eacdead00df0e68215b5774ab4d55176138bcc637468ea384d859e2e305b65b',
     '8f520b0c7bd8f910d347f1afee5fe31166a209868954e1678d83778f75fb087b',
     '7df4fa51c95d41bc62e6e72a4c638b798ec0bb49de552ff4d3c377d50ecb7bc4',
     '26a94f103343a867e531b8de2466c8e39be21906dd298d966c1412d8ef74286e')
    OFFSETS=(347721,359607,370087,392932,472576)
    DECLARED=(104,105,112,114,128)
    ABSENT=({4},{4,104},{4,104,111},{4,104,111},{4,104,111})
    CHANGED=(set(range(1,104))-{4},{2,103},{1,2,13,*range(105,111)},{1,2,105,112,113},{1,2,3,20,103,105,107,*range(114,128)})
    XMP=('9a147d47b237ee76045905d14eecfae3d6b04b62274ca402a82fc01999db23aa',
         '0a77f7ececacba7db1caf5ab6fe7573e3bc2d7edc5eb3b94a409d3a4307823e6',
         'aac6d67863c9afd21d73d9cb993f0b95b575028a7ae37ca2bed10ab7edf7b271',
         'e998ecb02e61e673f63f6fd25d353cba452f5841820613397c1d89b2913aa171',
         '34f5dc2d0ee51f42b818c6b87b7310e93dde85fdc3d3c2f690871e53a531df41')
    ALLOWED_KEYS=({}, {2:{'Length'},103:{'Producer','ModDate'}},
     {1:{'AcroForm'},13:{'Annots'},2:{'Length'}},
     {1:{'Perms','Version'},105:{'SigFlags'},2:{'Length'}},
     {1:set(),2:{'Length'},3:{'ITXT'},20:{'Annots','Resources'},103:{'Producer'},105:{'DA','Fields'},107:{'XObject'}})
    def require(v,m):
     if not v: raise ValueError(m)
    def sha(b):return hashlib.sha256(b).hexdigest()
    def identity(raw):
     require(len(raw)==SIZES[-1] and sha(raw)==DIGESTS[-1],'IN71 exact original mismatch')
     return [raw[:n] for n in SIZES]
    def parse_table(raw,idx,previous):
     ends=list(re.finditer(rb'(?m)^startxref\s+(\d+)\s+%%EOF',raw))
     require([int(e[1]) for e in ends]==list(OFFSETS[:idx+1]) and not raw[ends[-1].end():].strip(),'IN71 EOF history')
     offset=OFFSETS[idx]; lines=raw[offset:ends[-1].start()].splitlines()
     require(lines.pop(0)==b'xref','IN71 classic xref')
     entries={}
     while lines and lines[0]!=b'trailer':
      m=re.fullmatch(rb'(\d+) (\d+) *',lines.pop(0)); require(m is not None,'IN71 xref subsection')
      start,count=map(int,m.groups()); require(0<count<=128,'IN71 xref budget')
      for n in range(start,start+count):
       m=re.fullmatch(rb'(\d{10}) (\d{5}) ([nf]) *',lines.pop(0)); require(m and n not in entries,'IN71 duplicate/bad xref')
       entries[n]=(int(m[1]),int(m[2]),m[3])
     require(lines.pop(0)==b'trailer' and len(lines)==1,'IN71 xref trailer')
     free={k:v for k,v in entries.items() if v[2]==b'f'}
     require(free==({0:(0,65535,b'f'),4:(0,0,b'f')} if idx==0 else {0:(0,65535,b'f')} if idx==4 else {}),'IN71 exact free entries')
     active={k:v[0] for k,v in entries.items() if v[2]==b'n'}
     require(set(active)==CHANGED[idx] and all(entries[n][1]==0 for n in active),'IN71 indexed changes')
     begin=SIZES[idx-1] if idx else 0
     for n,pos in active.items():
      require(begin<=pos<offset and re.match(rb'%d 0 obj\b'%n,raw[pos:]) is not None,'IN71 xref object header')
     physical=[(int(m[1]),begin+m.start(1)) for m in re.finditer(rb'(?:\A|(?<=[\r\n]))(\d+) 0 obj\b',raw[begin:offset])]
     require(len(physical)==len(active) and dict(physical)==active,'IN71 unindexed physical object')
     merged={**previous,**active}
     require(set(merged)==set(range(1,DECLARED[idx]))-ABSENT[idx] and len(set(merged.values()))==len(merged),'IN71 resolved xref inventory')
     return merged
    def all_refs(reader,index):
     seen=set()
     def visit(v,depth=0):
      require(depth<=128,'IN71 graph depth')
      if isinstance(v,IndirectObject):
       require(v.generation==0 and v.idnum in index,'IN71 unresolved raw reference')
       if v.idnum in seen:return
       seen.add(v.idnum);v=v.get_object()
      if isinstance(v,DictionaryObject):
       for c in v.values():visit(c,depth+1)
      elif isinstance(v,ArrayObject):
       for c in v:visit(c,depth+1)
     visit(reader.trailer)
     for k in index:visit(IndirectObject(k,0,reader))
     require(seen==set(index),'IN71 graph closure')
    def check_warning(code, stdout, stderr, path, idx):
     # Never claim prefix 2/3 are strict PASS.
     if idx not in (1,2):
      require(code==0 and not stderr.strip(),'IN71 strict QPDF failed')
      return {'qpdf_exit':0,'strict_pass':True}
     actual=(f'WARNING: {path}: reported number of objects ({DECLARED[idx]}) is not one plus the highest object number ({max(set(range(1,DECLARED[idx]))-ABSENT[idx])})\nqpdf: operation succeeded with warnings\n').encode()
     require(code==3 and stderr==actual,'IN71 unexpected historical QPDF diagnostic')
     return {'qpdf_exit':3,'strict_pass':False,'warning_sha256':sha(stderr.replace(os.fsencode(path),b'<sealed-prefix>'))}
    def sealed_check(raw,idx,index,run_bounded):
     seals=0x000f
     fd=os.memfd_create('in71-historical-revision',os.MFD_ALLOW_SEALING|os.MFD_CLOEXEC)
     try:
      with os.fdopen(os.dup(fd),'wb') as out:out.write(raw)
      fcntl.fcntl(fd,getattr(fcntl,'F_ADD_SEALS',1033),seals)
      path=f'/proc/{os.getpid()}/fd/{fd}'
      require(fcntl.fcntl(fd,getattr(fcntl,'F_GET_SEALS',1034))&seals==seals and Path(path).read_bytes()==raw,'IN71 sealed prefix binding')
      def invoke(args):
       code,stdout,stderr=run_bounded(['qpdf',*args,path],timeout=30,stdout_limit=16*1024*1024,stderr_limit=1024*1024)
       return stdout,check_warning(code,stdout,stderr,path,idx)
      _,outcome=invoke(['--check'])
      rows={}
      for line in invoke(['--show-xref'])[0].decode('ascii').splitlines():
       m=re.fullmatch(r'(\d+)/0: uncompressed; offset = (\d+)',line)
       require(m is not None,'IN71 native xref row')
       n,pos=map(int,m.groups());require(n not in rows,'IN71 duplicate native xref row');rows[n]=pos
      require(rows==index,'IN71 QPDF exact independently resolved xref disagreement')
      require(invoke(['--show-npages'])[0].strip()==b'8','IN71 historical QPDF page count')
      attachments=json.loads(invoke(['--json','--json-key=attachments'])[0])
      require(attachments.get('version')==2 and attachments.get('attachments')=={},'IN71 historical attachments')
      return {**outcome,'native_xref_match':True,'native_page_count':8,'native_attachments':0}
     finally:os.close(fd)
    def ref(v,n):return isinstance(v,IndirectObject) and (v.idnum,v.generation)==(n,0)
    def validate_signed_ranges(raw,reader,idx):
     expected = [(112,(0,380422,392654,556))] if idx==3 else [(112,(0,380422,392654,556)),(114,(0,403811,436581,36629))] if idx==4 else []
     if not expected:return
     root=reader.trailer['/Root']
     require(ref(root.raw_get('/Perms'),113),'IN71 permissions root')
     perms=root['/Perms']; require(set(perms)=={'/UR3'} and ref(perms.raw_get('/UR3'),112),'IN71 rights signature link')
     for n,br in expected:
      s=IndirectObject(n,0,reader).get_object()
      require(s['/Type']=='/Sig' and s['/Filter']=='/Adobe.PPKLite' and s['/SubFilter']=='/adbe.pkcs7.detached' and tuple(map(int,s['/ByteRange']))==br,'IN71 signature shape or range')
      end=br[2]+br[3]; pos=reader.xref[0][n]
      require(end==(SIZES[3] if n==112 else SIZES[4]) and pos<br[1]<br[2]<end,'IN71 signature revision coverage')
      require(re.fullmatch(rb'<[0-9A-Fa-f]+>',raw[br[1]:br[2]]) is not None and bytes.fromhex(raw[br[1]+1:br[2]-1].decode())==bytes(s['/Contents']),'IN71 signature excluded bytes')
      require(re.search(rb'/Contents\s*\Z',raw[pos:br[1]]) is not None,'IN71 Contents binding')
      if n==112:
       refs=s['/Reference']; require(len(refs)==1,'IN71 UR3 transform count')
       r=refs[0]; require(set(r)=={'/Type','/TransformMethod','/TransformParams','/Data'} and r['/Type']=='/SigRef' and r['/TransformMethod']=='/UR3' and ref(r.raw_get('/Data'),1),'IN71 UR3 reference')
       t=r['/TransformParams']; require(set(t)=={'/Type','/V','/Document','/Form','/Signature','/P'} and t['/Type']=='/TransformParams' and t['/V']=='/2.2' and list(t['/Document'])==['/FullSave'] and list(t['/Form'])==['/FillIn','/Add','/Delete'] and list(t['/Signature'])==['/Modify'] and t['/P'].value is False,'IN71 exact reader rights, not signing authority')
      else:
       require('/Reference' not in s and '/V' not in s,'IN71 unexpected signer transform')
       widget=IndirectObject(121,0,reader).get_object(); require(ref(widget.raw_get('/V'),114) and ref(widget.raw_get('/P'),20),'IN71 visible signature binding')
    def compare_page(a,b,idx,page):
     require(a.rect==b.rect and a.rotation==b.rotation and 0<a.rect.width<=10000 and 0<a.rect.height<=10000 and a.rect.width*a.rect.height<=20000000,'IN71 page geometry')
     require(a.xref==b.xref and a.get_links()==b.get_links(),'IN71 page/links changed')
     require(a.get_pixmap(annots=False,alpha=False).samples==b.get_pixmap(annots=False,alpha=False).samples,'IN71 underlying page altered')
     p,q=a.get_pixmap(alpha=False),b.get_pixmap(alpha=False)
     require((p.width,p.height,p.n)==(q.width,q.height,q.n) and p.n==3,'IN71 render geometry')
     aa,bb=p.samples,q.samples
     wa,wb=a.get_text('words'),b.get_text('words')
     if idx!=4 or page!=7:
      require(aa==bb and wa==wb,'IN71 historical page content changed')
     else:
      rect=fitz.Rect(330,713,519,777)
      require(all(w in wb for w in wa) and all((fitz.Rect(w[:4])&rect).is_empty for w in wa) and all(not (fitz.Rect(w[:4])&rect).is_empty for w in wb if w not in wa),'IN71 existing text overlap')
      stride=p.width*p.n; n=0
      for y in range(p.height):
       off=y*stride; x=aa[off:off+stride]; z=bb[off:off+stride]
       if 713<=y<777:
        require(x[:990]==z[:990] and x[1557:]==z[1557:],'IN71 signature outside area')
        n+=sum(x[j:j+3]!=z[j:j+3] for j in range(990,1557,3))
       else:require(x==z,'IN71 signature outside area')
      require(n==3932,'IN71 exact signature raster count')
      require(all(aa[y*stride+990:y*stride+1557]==b'\xff'*567 for y in range(713,777)),'IN71 prior signature location not blank')
    def validate(raw,helpers,profile):
     chunks=identity(raw); prev_index={}; previous=None; previous_text=None; result=[]
     try:
      for idx,b in enumerate(chunks):
       require(sha(b)==DIGESTS[idx],'IN71 prefix identity')
       index=parse_table(b,idx,prev_index)
       reader=PdfReader(io.BytesIO(b),strict=True)
       require(not reader.is_encrypted and not reader.xref_objStm and set(reader.xref)=={0,65535} and not reader.xref[65535] and reader.xref[0]==index and len(reader.pages)==8,'IN71 strict parser/xref disagreement')
       require(set(reader.trailer)==({'/Root','/Info','/Size','/ID'}|({'/Prev'} if idx else set())) and int(reader.trailer['/Size'])==DECLARED[idx] and (idx==0 or int(reader.trailer['/Prev'])==OFFSETS[idx-1]) and ref(reader.trailer.raw_get('/Root'),1) and ref(reader.trailer.raw_get('/Info'),103),'IN71 trailer fields')
       all_refs(reader,index)
       extracted=[p.extract_text() for p in reader.pages]
       require(sum(len(x.encode('utf-8')) for x in extracted)<=16*1024*1024,'IN71 text budget')
       if previous_text is not None:
        require(extracted==previous_text,'IN71 independent historical text')
       previous_text=extracted
       action=helpers.check_raw_pdf_actions(reader,profile['max_objects'])
       require(action['raw_pdf_action_checks']==8 and action['raw_pdf_references']==len(index),'IN71 action graph')
       with fitz.open(stream=b,filetype='pdf') as d:
        require(not d.is_repaired and not d.is_encrypted and d.xref_length()==max(index)+1 and len(d)==8 and d.embfile_count()==0 and not d.get_ocgs(),'IN71 native integrity')
        native=helpers.check_navigation(d)
        require(native['https_links']==0 and native['outline_entries']==1 and native['signature_widgets']==(0 if idx<2 else 1 if idx<4 else 2) and not native['uri_context_review_required'],'IN71 native navigation')
        form=reader.trailer['/Root'].get('/AcroForm')
        fields=helpers.check_signature_fields(form.get_object(),len(b)) if form is not None else {'signature_fields':0,'signed_values':0}
        require(fields=={'signature_fields':0 if idx<2 else 1 if idx<4 else 2,'signed_values':1 if idx==4 else 0},'IN71 signature field inventory')
        signatures=helpers.signature_inventory(d,len(b),verified_absent=ABSENT[idx])
        require([(r['xref'],r['covers_document_end']) for r in signatures]==([] if idx<3 else [(112,True)] if idx==3 else [(112,False),(114,True)]),'IN71 native signature inventory')
        validate_signed_ranges(b,reader,idx)
        decoded=0
        for n in index:
         obj=d.xref_object(n,compressed=False)
         require(obj and obj!='null','IN71 native missing object')
         keys=set(d.xref_get_keys(n)) if obj.lstrip().startswith('<<') else set()
         names={re.sub(r'#([0-9A-Fa-f]{2})',lambda m:chr(int(m.group(1),16)),v) for v in re.findall(r'/([^\s/<>()\[\]{}%]+)',obj)}
         require(not ((keys|names)&helpers.ACTIVE_KEYS) and not ({'/'+v for v in names}&helpers.ACTIVE_VALUES),'IN71 active object')
         if d.xref_is_stream(n):
          data=d.xref_stream(n);require(data is not None,'IN71 undecodable stream');decoded+=len(data)
          require(decoded<=profile['max_decoded_bytes'],'IN71 decoded stream budget')
        if previous is not None:
         require(previous.get_toc()==d.get_toc(),'IN71 historical outline changed')
         for n in prev_index:
          x,y=previous.xref_object(n),d.xref_object(n)
          if n not in CHANGED[idx]:require(x==y,'IN71 unexpected historical dictionary change')
          else:
           k=set(previous.xref_get_keys(n));l=set(d.xref_get_keys(n));allow=ALLOWED_KEYS[idx].get(n,set())
           require(k-allow==l-allow and all(previous.xref_get_key(n,key)==d.xref_get_key(n,key) for key in k-allow),'IN71 historical dictionary scope')
          require(previous.xref_is_stream(n)==d.xref_is_stream(n),'IN71 stream type altered')
          if previous.xref_is_stream(n) and n!=2:require(previous.xref_stream(n)==d.xref_stream(n),'IN71 historical content stream altered')
         for i in range(8):compare_page(previous[i],d[i],idx,i)
        require(sha(d.xref_stream(2))==XMP[idx],'IN71 exact XMP stream')
        require(all(not list(p.annots() or []) for p in d),'IN71 unsupported annotation')
        if previous is not None:previous.close()
        previous=fitz.open(stream=b,filetype='pdf')
       prev_index=index
       result.append({'revision':idx+1,'sha256':DIGESTS[idx],'size':len(b),'objects':len(index),'absent':sorted(ABSENT[idx]),'signatures':signatures,**sealed_check(b,idx,index,helpers.run_bounded)})
     finally:
      if previous is not None:previous.close()
     return {'profile':PROFILE,'sha256':DIGESTS[-1],'historical_qpdf':result,'verified_absent':sorted(ABSENT[-1]),'strict_final_pass':True,'signature_trust_review_required':True}

    from types import SimpleNamespace
    return validate(raw,SimpleNamespace(**globals()),profile)

# Exact owner-approved exhibit bundle only; ordinary resource limits unchanged.
OUT82_SHA = '470414f9b4fb7d220d97fa556064d4d192f3c7f5025936b695c27066e64c7922'
OUT82_SIZE = 9090164
OUT82_PAGES = 62
OUT82_DECODED_BOUND = 135016386
OUT82_PROFILE = 'exact_out82_decoded_resource_v1'

def decoded_stream_budget(profile, expected_sha, expected_size, declared_pages, publisher_poppler_free):
    ordinary = profile['max_decoded_bytes']
    if (expected_sha != OUT82_SHA or not publisher_poppler_free
            or expected_size != OUT82_SIZE or declared_pages != OUT82_PAGES
            or profile.get('exact_out82_decoded_resource_profile') != OUT82_PROFILE):
        return ordinary
    require(ordinary == 128 * 1024**2, 'ordinary decoded resource limit changed')
    return OUT82_DECODED_BOUND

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
    decoded_budget = decoded_stream_budget(profile, expected_sha, expected_size, declared_pages, publisher_poppler_free)
    if expected_sha==C2PA_OUT49_SHA:
        require(publisher_poppler_free and profile.get('exact_c2pa_append_profile')==C2PA_OUT49_PROFILE
                and C2PA_OUT49_PROFILE in profile.get('revision_profiles',[]),'exact C2PA profile not authorized by bound policy')
        return c2pa_inspect_structure(raw,declared_pages=declared_pages,profile=profile,policy_sha=policy_sha)
    in71_enabled=(expected_sha==IN71_SHA and publisher_poppler_free and
        profile.get('exact_in71_revision_profile')==IN71_PROFILE and IN71_PROFILE in profile.get('revision_profiles',[]))
    if expected_sha==IN71_SHA:
        require(in71_enabled and declared_pages==8,'IN71 exact profile not authorized by bound policy')
    signed_xref_enabled=(publisher_poppler_free and profile.get('signed_incremental_profile')=='one_inactive_xref_stream_signature_v1'
        and 'signed_xref_stream_candidate' in profile.get('revision_profiles',[]))
    visible_enabled=(publisher_poppler_free and profile.get('signed_visible_incremental_profile')==VISIBLE_PROFILE
        and 'signed_visible_xref_candidate' in profile.get('revision_profiles',[]) and expected_sha==VISIBLE_IN13_SHA)
    visible_in20_enabled=(publisher_poppler_free and profile.get('signed_visible_in20_incremental_profile')==VISIBLE_IN20_PROFILE
        and profile.get('reviewed_legacy_uri_profile')=='exact_in20_two_historical_institution_links_v1'
        and profile.get('reviewed_signature_overlap_profile')=='exact_in20_horizontal_rule_110_pixels_v1'
        and 'signed_visible_in20_xref_candidate' in profile.get('revision_profiles',[]) and expected_sha==VISIBLE_IN20_SHA)
    classic_enabled=(publisher_poppler_free and profile.get('exact_classic_signed_profile')=='exact_itext_visible_classic_signature_v1' and 'exact_itext_visible_classic_signature_v1' in profile.get('revision_profiles',[]) and expected_sha in VISIBLE_CLASSIC_INPUTS)
    linearized_enabled=exact_linearized_profile_enabled(profile,publisher_poppler_free,expected_sha)
    mv144_enabled=(publisher_poppler_free and expected_sha==MV144_SHA
        and profile.get('exact_mv144_visible_signature_profile')==MV144_PROFILE
        and MV144_PROFILE in profile.get('revision_profiles',[]))
    if expected_sha==MV144_SHA:
        require(mv144_enabled and declared_pages==1,'MV144 exact profile not authorized by bound policy')
    try:
        revision_profile, prefix = revision_envelope(raw)
    except ValueError:
        if in71_enabled:
            prefix=None
            revision_profile=IN71_PROFILE
        elif linearized_enabled:
            prefix=None
            revision_profile=LINEARIZED_SIGNED_PROFILE
        elif classic_enabled:
            prefix=raw[:VISIBLE_CLASSIC_INPUTS[expected_sha][1]]
            revision_profile='exact_itext_visible_classic_signature_v1'
        else:
            if not (signed_xref_enabled or visible_enabled or visible_in20_enabled or mv144_enabled): raise
            prefix,_,_,_=signed_xref_read_revision(raw)
            revision_profile=(MV144_PROFILE if mv144_enabled else
                              'signed_visible_in20_xref_candidate' if visible_in20_enabled else
                              'signed_visible_xref_candidate' if visible_enabled else 'signed_xref_stream_candidate')
    if in71_enabled:
        require(revision_profile==IN71_PROFILE and prefix is None,'IN71 exact revision route')
    if mv144_enabled:
        require(revision_profile==MV144_PROFILE and prefix is not None, 'MV144 exact signed revision route')
    mk69581_enabled=(expected_sha==MK69581_SHA and publisher_poppler_free and profile.get("exact_mk69581_uri_profile")==MK69581_URI_PROFILE)
    if mk69581_enabled:
        _mk69581_exact(raw)
        require(revision_profile=="single_revision" and prefix is None and declared_pages==3, "MK69581 single-revision identity mismatch")
    mk_annex_uri_enabled = (expected_sha in MK_ANNEX_URI_INPUTS and publisher_poppler_free
                            and profile.get("exact_mk_annex_uri_profile") == MK_ANNEX_URI_PROFILE)
    if mk_annex_uri_enabled:
        mk_annex_row = _mk_annex_uri_exact(raw)
        require(revision_profile == "single_revision" and prefix is None
                and declared_pages == mk_annex_row[1], "MK annex single-revision identity mismatch")
    a06_uri_enabled = (expected_sha == A06_SHA and publisher_poppler_free
                       and profile.get("exact_a06_uri_profile") == A06_URI_PROFILE)
    if a06_uri_enabled:
        _a06_exact(raw)
        require(revision_profile == "hybrid_xref_candidate" and prefix is not None
                and declared_pages == 2, "A06 exact hybrid identity mismatch")
    a09p1_enabled=(expected_sha==A09P1_SHA and publisher_poppler_free
        and profile.get("exact_a09p1_orphan_uri_profile")==A09P1_ORPHAN_PROFILE)
    if a09p1_enabled:
        require(len(raw)==252583 and revision_profile=="single_revision" and prefix is None
                and declared_pages==13,"A09P1 exact single revision input")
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
        require(prefix is not None or in71_enabled or '/Prev' not in reader.trailer,
                'unexpected incremental PDF')
        signed_proof=None; classic_proof=None; linearized_proof=None; in71_proof=None
        if in71_enabled:
            require(Path(path).read_bytes()==raw,'IN71 sealed final mismatch')
            in71_proof=exact_in71_validate(raw,profile)
            qpdf_backend=qpdf_check(path)
        elif revision_profile==LINEARIZED_SIGNED_PROFILE:
            linearized_proof=exact_linearized_signed_validate(raw,path,reader)
            qpdf_backend=exact_linearized_qpdf(path,linearized_proof)
        elif revision_profile=='exact_itext_visible_classic_signature_v1':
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
        elif revision_profile in ('signed_xref_stream_candidate','signed_visible_xref_candidate','signed_visible_in20_xref_candidate',MV144_PROFILE):
            require(Path(path).read_bytes()==raw,'signed sealed input mismatch')
            signed_proof=(signed_visible_mv144_validate(raw) if revision_profile==MV144_PROFILE
                else signed_visible_in20_validate(raw) if revision_profile=='signed_visible_in20_xref_candidate'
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
            if revision_profile in ('signed_visible_xref_candidate','signed_visible_in20_xref_candidate',MV144_PROFILE):qpdf_check(path)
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
            # Native visibility selects only ordinary single revision; an
            # invisible/unbound mail action remains subject to default denial.
            ordinary_mailto_enabled = (publisher_poppler_free and revision_profile == "single_revision"
                and expected_sha not in {A06_SHA, MK69581_SHA, *MK_ANNEX_URI_INPUTS}
                and profile.get("ordinary_mailto_profile") == ORDINARY_MAILTO_PROFILE
                and ORDINARY_MAILTO_PROFILE in profile.get("revision_profiles",[])
                and any(link.get("kind") == fitz.LINK_URI and link.get("uri", "").lower().startswith("mailto:")
                        for page in doc for link in page.get_links()))
            raw_action_info = check_raw_pdf_actions(
                reader, profile['max_objects'],allow_reviewed_legacy_uris=revision_profile=='signed_visible_in20_xref_candidate', allow_mk69581_uri=mk69581_enabled, allow_mk_annex_uri=mk_annex_uri_enabled, allow_a06_uri=a06_uri_enabled, allow_ordinary_mailto=ordinary_mailto_enabled, verified_classic_proof=classic_proof, exact_a09p1_raw=raw if a09p1_enabled else None
            )
            if prefix is not None and signed_proof is None and classic_proof is None:
                compare_hybrid_prefix(prefix, doc)
                if a06_uri_enabled:
                    # The prior classic trailer intentionally lacks XRefStm;
                    # pypdf cannot enumerate all compressed objects there.
                    # Bind its exact direct link set, then require native
                    # full-object/pixel equality above and final raw graph.
                    require(len(_a06_raw_uri_bindings(PdfReader(io.BytesIO(prefix),strict=True),prefix=True)) == 3,
                            "A06 historical raw link set mismatch")
                    with fitz.open(stream=prefix,filetype="pdf") as earlier:
                        require(_a06_native_uri_bindings(earlier,prefix=True) == _a06_native_uri_bindings(doc),
                                "A06 historical native link set mismatch")
            signature_info = {'signature_fields': 0, 'signed_values': 0}
            root = reader.trailer['/Root']; form = root.get('/AcroForm')
            if form is not None:
                form = form.get_object()
                signature_info = check_signature_fields(form, len(raw))
            require(doc.embfile_count() == 0, 'embedded files')
            navigation = check_navigation(doc,allow_reviewed_legacy_uris=revision_profile=='signed_visible_in20_xref_candidate',allow_mk69581_uri=mk69581_enabled,allow_mk_annex_uri=mk_annex_uri_enabled,allow_a06_uri=a06_uri_enabled,allow_ordinary_mailto=ordinary_mailto_enabled)
            if a09p1_enabled:
                require(qpdf_backend=="qpdf_cli" and doc.xref_length()==86
                        and not any(page.get_links() or list(page.annots() or []) or list(page.widgets() or []) for page in doc)
                        and len(doc.get_toc())==0 and raw_action_info["raw_pdf_references"]==85
                        and raw_action_info["raw_pdf_action_checks"]==4,
                        "A09P1 native/raw detached URI identity")
            signature_objects = signature_inventory(doc, len(raw), verified_absent=classic_proof['verified_absent'] if classic_proof else in71_proof['verified_absent'] if in71_proof else ())
            if mk69581_enabled:
                require(form is None and not signature_objects and navigation["signature_widgets"]==0 and navigation.get("reviewed_legacy_uri_links")==1 and navigation["https_links"]==0 and navigation["uri_context_review_required"] is True, "MK69581 exact navigation/signature mismatch")
            if mk_annex_uri_enabled:
                require(qpdf_backend == "qpdf_cli" and form is None and not signature_objects
                        and signature_info == {"signature_fields": 0, "signed_values": 0}
                        and navigation["signature_widgets"] == 0 and navigation.get("reviewed_legacy_uri_links") == 1
                        and navigation["https_links"] == 0 and navigation["outline_entries"] == 0
                        and navigation["signature_trust_review_required"] is False
                        and navigation["uri_context_review_required"] is True
                        and raw_action_info["raw_pdf_action_checks"] == 2
                        and raw_action_info["raw_pdf_references"] == mk_annex_row[-1],
                        "MK annex exact navigation/signature/graph mismatch")
            if ordinary_mailto_enabled:
                require(qpdf_backend == "qpdf_cli" and form is None and not signature_objects
                        and signature_info == {"signature_fields": 0, "signed_values": 0}
                        and navigation["signature_widgets"] == 0 and navigation["signature_trust_review_required"] is False
                        and navigation["uri_context_review_required"] is True
                        and navigation.get("ordinary_mailto_links", 0) > 0
                        and navigation["ordinary_mailto_links"] == raw_action_info.get("ordinary_mailto_raw_links")
                        and navigation["ordinary_mailto_link_set_sha256"] == raw_action_info.get("ordinary_mailto_raw_link_set_sha256"),
                        "ordinary mailto raw/native context or signature mismatch")
            if a06_uri_enabled:
                require(qpdf_backend == "qpdf_cli" and form is None and not signature_objects
                        and signature_info == {"signature_fields": 0, "signed_values": 0}
                        and navigation["signature_widgets"] == 0 and navigation.get("reviewed_legacy_uri_links") == 3
                        and navigation["https_links"] == 0 and navigation["outline_entries"] == 0
                        and navigation["signature_trust_review_required"] is False
                        and navigation["uri_context_review_required"] is True
                        and raw_action_info["raw_pdf_action_checks"] == 6
                        and raw_action_info["raw_pdf_references"] == 139,
                        "A06 exact navigation/signature/graph mismatch")
            if linearized_proof is not None:
                require(raw_action_info['raw_pdf_action_checks']==0 and raw_action_info['raw_pdf_references']==linearized_proof['xref_rows']-1 and navigation['signature_widgets']==1 and navigation['https_links']==0 and navigation['outline_entries']==0 and navigation['uri_context_review_required'] is False and navigation['signature_trust_review_required'] is True and signature_info=={'signature_fields':1,'signed_values':1} and len(signature_objects)==1 and signature_objects[0]['covers_document_end'],'linearized active/navigation/signature mismatch')
            # Object budget already enforced.
            total_decoded = streams = metadata_streams = 0
            # Inspect every xref object's actual dictionary and decode streams.
            # Textual values, metadata, all visible pages and image content are
            # still reviewed in context privately by the publisher.
            for i in range(1, doc.xref_length()):
                if classic_proof and i in classic_proof['verified_absent']: continue
                if in71_proof and i in in71_proof['verified_absent']: continue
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
                    require(total_decoded <= decoded_budget, 'decoded stream budget exceeded')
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
            return {'schema':'cannainsider-cloud-simple-pdf-preflight-v1','status':'development_preflight_completed','candidate_sha256':expected_sha,'candidate_size_bytes':len(raw),'qpdf_backend':qpdf_backend,'policy_sha256':policy_sha,'pages':pages,'decoded_streams':streams,'metadata_streams':metadata_streams,'decoded_bytes':total_decoded,'text_pages':text_pages,'revision_profile':ORDINARY_MAILTO_PROFILE if ordinary_mailto_enabled else revision_profile,'checks':['qpdf_check','pypdf_strict','pymupdf_no_repair',crosscheck,'sealed_exact_bytes']+(['qpdf_exact_linearization_warning_reviewed'] if linearized_proof else []),'navigation':{
                **navigation,
                **({'exact_mk69581_uri_profile':MK69581_URI_PROFILE} if mk69581_enabled else {}),
                **({'exact_mk_annex_uri_profile':MK_ANNEX_URI_PROFILE} if mk_annex_uri_enabled else {}),
                **({'exact_a06_uri_profile':A06_URI_PROFILE} if a06_uri_enabled else {}),
                **({'exact_a09p1_orphan_uri_profile':A09P1_ORPHAN_PROFILE,'orphan_http_uri_objects':2} if a09p1_enabled else {}),
                **({'ordinary_mailto_profile':ORDINARY_MAILTO_PROFILE} if ordinary_mailto_enabled else {}),

                **({'exact_mv144_visible_signature_profile':MV144_PROFILE} if mv144_enabled else {}),
                **({'reviewed_horizontal_rule_overlap_pixels':signed_proof['reviewed_horizontal_rule_overlap_pixels']}
                   if revision_profile=='signed_visible_in20_xref_candidate' else {}),
                **({'verified_classic_internal_destination':True,'verified_classic_absent_xref_count':len(classic_proof['verified_absent'])} if classic_proof else {}),
                **({'exact_linearized_xref_rows':linearized_proof['xref_rows'],'exact_linearized_full_signed_range':True,'qpdf_final_exit_code':3,'qpdf_linearization_warning_count':linearized_proof['warning_count'],'qpdf_linearization_warning_sha256':linearized_proof['warning_sha256'],'qpdf_strict_final_pass':False} if linearized_proof else {}),
                **({'exact_in71_revision_profile':IN71_PROFILE,'in71_historical_qpdf':in71_proof['historical_qpdf'],'in71_strict_final_pass':True,'in71_absent_xrefs':in71_proof['verified_absent']} if in71_proof else {}),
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
