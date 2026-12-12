"""Operator-only preflight for synthetic or already-public approved PDFs.
No automatic approval, signing, upload, redaction, or real-original ingestion.
The parser is NOT sandboxed. Do not feed untrusted/private incoming PDFs.
"""
import argparse, hashlib, json, pathlib, re, subprocess, sys, time
import pymupdf

MAX_BYTES=20*1024*1024
MAX_PAGES=500
MAX_XREF=100000
ACTIVE=re.compile(r'/(?:JavaScript|JS|Launch|OpenAction|AA|EmbeddedFiles|EmbeddedFile|RichMedia|XFA|AcroForm|SubmitForm|ImportData|GoToR|Sound|Movie|Rendition)(?=[\s/<>\[\](){}%]|$)')
def sha(path):
    if not path.is_file() or path.is_symlink() or not 16<=path.stat().st_size<=MAX_BYTES:
        raise ValueError("invalid input size/type")
    return hashlib.sha256(path.read_bytes()).hexdigest()

def structure(path):
    with pymupdf.open(str(path)) as doc:
        if not doc.is_pdf or doc.needs_pass or doc.is_encrypted or doc.is_repaired:
            raise ValueError("non-PDF, encrypted or repaired")
        if not 1<=doc.page_count<=MAX_PAGES or not 1<=doc.xref_length()<=MAX_XREF:
            raise ValueError("page or xref limit")
        if doc.embfile_count():
            raise ValueError("embedded file")
        for i in range(1,doc.xref_length()):
            # Decode escaped PDF name bytes before checking for risky dictionary keys.
            obj=doc.xref_object(i,compressed=False)
            obj=re.sub(r'#([0-9a-fA-F]{2})',lambda m:chr(int(m.group(1),16)),obj)
            if ACTIVE.search(obj):
                raise ValueError("potentially active PDF content")
        for page in doc:
            if not (0<page.rect.width<=14400 and 0<page.rect.height<=14400):
                raise ValueError("page dimension limit")
            if page.first_widget is not None:
                raise ValueError("interactive form")
        return {"pages":doc.page_count,"xref_count":doc.xref_length(),"parser_version":pymupdf.VersionBind}

def scan(path,expected,engine):
    start=time.monotonic()
    if not re.fullmatch(r'[a-f0-9]{64}',expected) or sha(path)!=expected:
        raise ValueError("input SHA mismatch")
    if not engine.is_file() or engine.name.lower()!='mpcmdrun.exe':
        raise ValueError("Defender executable missing")
    # Defender's custom scan runs without remediation; any error or detection fails.
    av=subprocess.run([str(engine),'-Scan','-ScanType','3','-File',str(path),'-DisableRemediation'],
        capture_output=True,timeout=60,check=False)
    if av.returncode!=0:
        raise ValueError("Defender scan rejected or failed, exit "+str(av.returncode))
    # Do not log raw scanner output (may contain local paths).
    if sha(path)!=expected:
        raise ValueError("file changed during AV scan")
    meta=structure(path)
    if sha(path)!=expected:
        raise ValueError("file changed during structural inspection")
    return {"scope":"operator-preflight-only","sha256":expected,"byte_length":path.stat().st_size,
        "defender_exit":0,"structure":meta,"elapsed_ms":round((time.monotonic()-start)*1000),
        "approval_issued":False,"sandboxed":False}

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--approved-public-or-test',action='store_true',required=True)
    p.add_argument('--file',required=True,type=pathlib.Path)
    p.add_argument('--sha256',required=True)
    p.add_argument('--defender',required=True,type=pathlib.Path)
    a=p.parse_args()
    try:
        print(json.dumps(scan(a.file.resolve(strict=True),a.sha256,a.defender),sort_keys=True))
    except Exception as e:
        print(json.dumps({"scope":"operator-preflight-only","status":"rejected","reason":str(e),"approval_issued":False}),file=sys.stderr)
        sys.exit(1)
