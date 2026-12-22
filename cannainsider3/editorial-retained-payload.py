"""Pure local Publisher helper: validate a protected exact-scope design ZIP.
The caller must first bind the run/commit/artifact digest to its authorized
capsule. This helper cannot upload, deploy, touch R2/D1 or authorize anything.
"""
import hashlib
import io
import json
import re
import stat
import zipfile

PATHS=(
 'en.html','explorer/app.mjs','explorer/case-cards.mjs','explorer/curated-labels.mjs',
 'explorer/document-evidence.mjs','explorer/index.html','explorer/registry.mjs',
 'explorer/spisovna.css','explorer/thematic.mjs','index.html','live-dockets.js',
 'news/15122026-014.html','news/index.html','zpravy/15122026-014.html','zpravy/index.html',
)
PREFIX='editorial-site/'
MARKER=PREFIX+'.editorial-source-commit'
LIMIT=1024*1024
TOTAL=2*1024*1024

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verify_artifact(data,source,artifact_sha,paths):
    if (not re.fullmatch(r'[0-9a-f]{40}',source) or not re.fullmatch(r'[0-9a-f]{64}',artifact_sha)
            or digest(data)!=artifact_sha or len(paths)!=len(PATHS) or set(paths)!=set(PATHS)):
        raise ValueError('editorial artifact does not match the authorized capsule')
    manifest={}; files={}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        names=[entry.filename for entry in entries]
        required={PREFIX+p for p in PATHS}|{PREFIX+'web/'+p for p in PATHS}|{MARKER}
        if len(names)!=len(required) or set(names)!=required:
            raise ValueError('editorial ZIP requires exact root and historical alias inventory')
        total=0
        for e in entries:
            if e.is_dir() or stat.S_IFMT(e.external_attr>>16) not in (0,stat.S_IFREG) or not 1<=e.file_size<=LIMIT:
                raise ValueError('nonregular, empty, or oversized editorial member')
            total+=e.file_size
        if total>2*TOTAL+41 or archive.read(MARKER)!=source.encode('ascii')+b'\n':
            raise ValueError('editorial source marker or total size differs')
        for path in PATHS:
            raw=archive.read(PREFIX+path)
            if raw!=archive.read(PREFIX+'web/'+path):
                raise ValueError('nonidentical historical editorial alias: '+path)
            # Strict UTF-8; JS TextEncoder must recreate exact original bytes.
            text=raw.decode('utf-8')
            if text.encode('utf-8')!=raw:
                raise ValueError('noncanonical editorial source bytes')
            files[path]=text
            manifest[path]={'sha256':digest(raw),'size':len(raw)}
    return manifest,files

def payload_module(source,manifest,files):
    """Emit deterministic data module without copying ZIPs or live storage."""
    canonical=lambda value:json.dumps(value,ensure_ascii=True,separators=(',',':'),sort_keys=True)
    return ('export const editorialSource='+canonical(source)+';\n'+
            'export const editorialManifest='+canonical(manifest)+';\n'+
            'export const editorialFiles='+canonical(files)+';\n').encode('ascii')

GIT_PREFIX='.release/cannainsider-web-source/'

def retain_overlay_from_verified_receipt(prior_receipt,anchor,actual_module_sha,actual_active,actual_latest,git_read):
    """Pure next-build handoff. Caller authenticates receipt and provider metadata.
    No alternative store: Git blobs authenticated by the predecessor receipt.
    Includes a separate module proof: keep_assets inherits *latest*, not active.
    """
    if (prior_receipt.get('status')!='live_readback_verified' or prior_receipt.get('runtime_version')!=anchor
            or actual_active!=anchor or actual_latest!=anchor):
        raise ValueError('prior editorial Worker is not the verified active/latest version')
    return immutable_overlay_from_verified_receipt(prior_receipt,anchor,actual_module_sha,git_read)

def immutable_overlay_from_verified_receipt(prior_receipt,anchor,actual_module_sha,git_read):
    if prior_receipt.get('status')!='live_readback_verified' or prior_receipt.get('runtime_version')!=anchor:
        raise ValueError('prior editorial Worker is not the verified active version')
    overlay=prior_receipt.get('editorial_overlay')
    if overlay is None:
        return None  # pre-editorial/Charter-only stays on existing code path
    if (not re.fullmatch(r'[0-9a-f]{64}',actual_module_sha or '')
            or prior_receipt.get('runtime_module_sha256')!=actual_module_sha):
        raise ValueError('prior editorial Worker module identity differs')
    if (not isinstance(overlay,dict) or set(overlay)!={'design_source_sha','payload_source_sha','audit_run','artifact_sha256','files'}
            or not re.fullmatch(r'[0-9a-f]{40}',overlay.get('design_source_sha',''))
            or not re.fullmatch(r'[0-9a-f]{40}',overlay.get('payload_source_sha',''))
            or not re.fullmatch(r'[0-9a-f]{64}',overlay.get('artifact_sha256',''))
            or type(overlay.get('audit_run')) is not int or overlay['audit_run']<1 or set(overlay.get('files') or {})!=set(PATHS)):
        raise ValueError('invalid prior editorial overlay proof')
    texts={}; manifest={}; total=0
    for p in PATHS:
        entry=overlay['files'][p]
        if (not isinstance(entry,dict) or set(entry)!={'git_blob','sha256','size'}
                or not re.fullmatch(r'[0-9a-f]{40}',entry['git_blob']) or not re.fullmatch(r'[0-9a-f]{64}',entry['sha256'])
                or type(entry['size']) is not int or not 1<=entry['size']<=LIMIT):
            raise ValueError('invalid prior editorial blob identity '+p)
        data=git_read(GIT_PREFIX+p,overlay['payload_source_sha'],entry['git_blob'])
        oid=hashlib.sha1(b'blob '+str(len(data)).encode('ascii')+b'\0'+data).hexdigest()
        if oid!=entry['git_blob'] or digest(data)!=entry['sha256'] or len(data)!=entry['size']:
            raise ValueError('prior editorial Git bytes differ '+p)
        total+=len(data)
        if total>TOTAL:raise ValueError('prior editorial payload too large')
        texts[p]=data.decode('utf-8')
        manifest[p]={'sha256':entry['sha256'],'size':entry['size']}
    return payload_module(overlay['design_source_sha'],manifest,texts)

STYLE=re.compile(rb'<style id="ci-samizdat-review">[^<]*(?:<(?!/style>)[^<]*)*</style>',re.S)
EDITORIAL=re.compile(rb'<!-- CI-EDITORIAL-BEGIN -->.*?<!-- CI-EDITORIAL-END -->',re.S)
EN_FALLBACK=re.compile(rb'<section id="live-dockets" aria-labelledby="live-dockets-fallback-title">.*?</section>',re.S)
CZ_ARTICLE_NOTE=re.compile(rb'<p class="ci-source-ref"><a href="/explorer/\?view=all#doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021">[^<]+</a></p>')
HTML_PATHS={p for p in PATHS if p.endswith('.html') and not p.startswith('explorer/')}
def unique(pattern,data,name):
    matches=list(pattern.finditer(data))
    if len(matches)!=1:raise ValueError('ambiguous editorial transform '+name)
    return matches[0].group()

def insert(data,anchor,new,name):
    if data.count(anchor)!=1 or new in data:raise ValueError('unsafe editorial insertion '+name)
    return data.replace(anchor,new+anchor,1)

def design_only_projection(reviewed,reviewed_hashes,prior,prior_hashes):
    """Transplant reviewed design into exactly six frozen HTML pages.
    Both-host, version-bound readback and owner-reviewed source identities
    are preconditions performed by the protected caller, not by this helper.
    No regenerated article, roster, registry, PDF, or unrelated HTML.
    """
    if set(reviewed)!=set(PATHS) or set(reviewed_hashes)!=set(PATHS) or set(prior)!=HTML_PATHS or set(prior_hashes)!=HTML_PATHS:
        raise ValueError('design-only input path scope')
    if any(digest(reviewed[p])!=reviewed_hashes[p] for p in PATHS) or any(digest(prior[p])!=prior_hashes[p] for p in HTML_PATHS):
        raise ValueError('design-only input digest mismatch')
    result={p:reviewed[p] for p in PATHS if p not in HTML_PATHS}
    for path in HTML_PATHS:
        old=prior[path];source=reviewed[path]
        extra=unique(STYLE,source,path)
        if STYLE.search(old):raise ValueError('prior design already present '+path)
        out=insert(old,b'</head>',extra,path+' style')
        if path in ('index.html','en.html'):
            for invariant in (b'data-nav-current-article',b'justice-slalom-shell state-love-shell',b'id="latest-records"'):
                if invariant not in old:raise ValueError('legacy home feature missing '+path)
            block=unique(EDITORIAL,source,path)
            if EDITORIAL.search(old):raise ValueError('prior editorial content already present '+path)
            if path=='en.html' and b'id="live-dockets"' not in old:
                block+=b'\n'+unique(EN_FALLBACK,source,path)
            if old.count(b'</nav>')!=1:
                # The build may add other footer navs. Scope to the canonical
                # main nav by opening marker, prepend to the first closing tag.
                matches=list(re.finditer(rb'<nav\b[^>]*\bclass="nav"[^>]*>.*?</nav>',old,re.S))
                if len(matches)!=1:raise ValueError('legacy homepage nav is not singular '+path)
                original=matches[0].group()
                if out.count(original)!=1:raise ValueError('legacy homepage nav changed '+path)
                out=out.replace(original,original+b'\n'+block,1)
            else:
                out=out.replace(b'</nav>',b'</nav>\n'+block,1)
        elif path=='zpravy/15122026-014.html':
            label=unique(CZ_ARTICLE_NOTE,source,path)
            original_link=re.compile(rb'<p class="original-pdf">.*?</p>',re.S)
            token=unique(original_link,old,path)
            out=out.replace(token,token+label,1)
        result[path]=out
    return result
