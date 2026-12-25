"""Pure local Publisher helper: validate a protected exact-scope design ZIP.
The caller must first bind the run/commit/artifact digest to its authorized
capsule. This helper cannot upload, deploy, touch R2/D1 or authorize anything.
"""
import base64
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
COVER_PATH="assets/editorial/charta-77-redakcni-ilustrace.webp"
COVER_SHA256="5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa"
COVER_SIZE=527204
COVER_PATHS=tuple(sorted((*PATHS,COVER_PATH)))
COVER_MODULE_MARKER=b"export const editorialCoverV9=true;\n"
CATALOG_PATH="data/institutions.json"
CATALOG_PATHS=tuple(sorted((*COVER_PATHS,CATALOG_PATH)))
CATALOG_PRIOR_SHA256="92bf853fa4a2f93b71f5e956752c5cf258b3aa4ffdbb2f973cc7b54d1198adb4"
CATALOG_SHA256="041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65"
CATALOG_DIA_SHA256="1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55"
CATALOG_LIMIT=16*1024
A35_PATH="auto-translate.js"
A35_PRIOR_SHA256="486b0100c46d4127b4cc5ded2a007e7fb53b295d888c3f31f3023e1d26da3ea3"
A35_SHA256="9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd"
A35_PATHS=tuple(sorted((*COVER_PATHS,A35_PATH)))
A35_CATALOG_PATHS=tuple(sorted((*CATALOG_PATHS,A35_PATH)))
HOME_LAYOUT_PATH="home-layout.css"
HOME_LAYOUT_SHA256="5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74"
HOME_LAYOUT_SIZE=30206
HOME_LAYOUT_PATHS=tuple(sorted((*A35_CATALOG_PATHS,HOME_LAYOUT_PATH)))
HOME_LAYOUT_MODULE_MARKER=b"export const reviewedHomeLayout=true;\n"
SITE_SEARCH_PATH="site-search.js"
SITE_SEARCH_SHA256="57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9"
SITE_SEARCH_SIZE=3959
SITE_SEARCH_PATHS=tuple(sorted((*HOME_LAYOUT_PATHS,SITE_SEARCH_PATH)))
SITE_SEARCH_MODULE_MARKER=b"export const reviewedSiteSearch=true;\n"
CURRENT_PATHS=(COVER_PATHS,CATALOG_PATHS,A35_PATHS,A35_CATALOG_PATHS,HOME_LAYOUT_PATHS,SITE_SEARCH_PATHS)
A35_MODULE_MARKER=b"export const reviewedTranslationA35=true;\n"

def a35_module(data):
    return bool(data and data.endswith((A35_MODULE_MARKER+COVER_MODULE_MARKER,
                                        A35_MODULE_MARKER+CATALOG_MODULE_MARKER+COVER_MODULE_MARKER)))

CATALOG_MODULE_MARKER=b"export const reviewedInstitutionCatalog=true;\n"
PREFIX='editorial-site/'
MARKER=PREFIX+'.editorial-source-commit'
LIMIT=1024*1024
TOTAL=2*1024*1024

def digest(data):
    return hashlib.sha256(data).hexdigest()

def inventory(paths):
    if len(paths)==len(PATHS) and set(paths)==set(PATHS):return PATHS
    for allowed in CURRENT_PATHS:
        if len(paths)==len(allowed) and set(paths)==set(allowed):return allowed
    raise ValueError("unapproved retained editorial inventory")

def verify_dia_catalog_transition(previous,manifest,*,intent,prior_run):
    """One exact catalog replacement, without changing any other retained asset."""
    if not (isinstance(intent,dict) and set(intent)=={"schema","base_sha","prior_receipt_run"}
            and intent["schema"]=="retained-institution-dia-catalog-v2"
            and type(prior_run) is int and prior_run==intent["prior_receipt_run"]==51818423090
            and set(previous)==set(manifest)==set(SITE_SEARCH_PATHS)
            and previous[CATALOG_PATH]["sha256"]==CATALOG_SHA256
            and manifest[CATALOG_PATH]["sha256"]==CATALOG_DIA_SHA256
            and previous[CATALOG_PATH]["size"]==13899 and manifest[CATALOG_PATH]["size"]==14123
            and all(previous[p]["sha256"]==manifest[p]["sha256"] and previous[p]["size"]==manifest[p]["size"]
                    for p in previous if p!=CATALOG_PATH)):
        raise ValueError("DIA catalog replacement must be the exact isolated 76-to-77 successor")

def text_or_cover(path,raw):
    if path==COVER_PATH:
        if (len(raw)!=COVER_SIZE or digest(raw)!=COVER_SHA256 or raw[:4]!=b"RIFF"
                or raw[8:12]!=b"WEBP" or int.from_bytes(raw[4:8],"little")!=len(raw)-8):
            raise ValueError("exact reviewed Charter cover bytes differ")
        return base64.b64encode(raw).decode("ascii")
    if path==CATALOG_PATH and (not 0<len(raw)<=CATALOG_LIMIT or digest(raw) not in (CATALOG_SHA256,CATALOG_DIA_SHA256)):
        raise ValueError("exact reviewed institution catalog bytes differ")
    if path==A35_PATH and digest(raw)!=A35_SHA256:
        raise ValueError("exact reviewed A35 language menu bytes differ")
    if path==HOME_LAYOUT_PATH and (len(raw)!=HOME_LAYOUT_SIZE or digest(raw)!=HOME_LAYOUT_SHA256):
        raise ValueError("exact shared home layout CSS differs")
    if path==SITE_SEARCH_PATH and (len(raw)!=SITE_SEARCH_SIZE or digest(raw)!=SITE_SEARCH_SHA256):
        raise ValueError("exact reviewed site-search bytes differ")
    return raw.decode("utf-8")

def source_bytes(path,text):
    if path==COVER_PATH:
        raw=base64.b64decode(text,validate=True)
        if text_or_cover(path,raw)!=text:raise ValueError("noncanonical Charter cover encoding")
        return raw
    raw=text.encode("utf-8")
    if path in (CATALOG_PATH,A35_PATH,HOME_LAYOUT_PATH,SITE_SEARCH_PATH):text_or_cover(path,raw)
    return raw


def verify_artifact(data,source,artifact_sha,paths):
    if (not re.fullmatch(r'[0-9a-f]{40}',source) or not re.fullmatch(r'[0-9a-f]{64}',artifact_sha)
            or digest(data)!=artifact_sha):
        raise ValueError('editorial artifact does not match the authorized capsule')
    paths=inventory(paths)
    manifest={}; files={}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        names=[entry.filename for entry in entries]
        required={PREFIX+p for p in paths}|{PREFIX+'web/'+p for p in paths}|{MARKER}
        if len(names)!=len(required) or set(names)!=required:
            raise ValueError('editorial ZIP requires exact root and historical alias inventory')
        total=0
        for e in entries:
            if e.is_dir() or stat.S_IFMT(e.external_attr>>16) not in (0,stat.S_IFREG) or not 1<=e.file_size<=LIMIT:
                raise ValueError('nonregular, empty, or oversized editorial member')
            total+=e.file_size
        allowed_total=2*(TOTAL+(COVER_SIZE if COVER_PATH in paths else 0)+(CATALOG_LIMIT if CATALOG_PATH in paths else 0))+41
        if total>allowed_total or archive.read(MARKER)!=source.encode('ascii')+b'\n':
            raise ValueError('editorial source marker or total size differs')
        text_total=0
        for path in paths:
            raw=archive.read(PREFIX+path)
            if path not in (COVER_PATH,CATALOG_PATH):
                text_total+=len(raw)
                if text_total>TOTAL:raise ValueError("editorial text payload too large")
            if raw!=archive.read(PREFIX+'web/'+path):
                raise ValueError('nonidentical historical editorial alias: '+path)
            # Strict UTF-8; JS TextEncoder must recreate exact original bytes.
            text=text_or_cover(path,raw)
            if source_bytes(path,text)!=raw:
                raise ValueError('noncanonical editorial source bytes')
            files[path]=text
            manifest[path]={'sha256':digest(raw),'size':len(raw)}
    return manifest,files

def payload_module(source,manifest,files):
    """Emit deterministic data module without copying ZIPs or live storage."""
    canonical=lambda value:json.dumps(value,ensure_ascii=True,separators=(',',':'),sort_keys=True)
    if SITE_SEARCH_PATH in files:
        inventory(files);inventory(manifest)
        raw=source_bytes(SITE_SEARCH_PATH,files[SITE_SEARCH_PATH])
        if manifest[SITE_SEARCH_PATH]!={'sha256':SITE_SEARCH_SHA256,'size':SITE_SEARCH_SIZE}:raise ValueError('site-search exact module identity differs')
    return ('export const editorialSource='+canonical(source)+';\n'+
            'export const editorialManifest='+canonical(manifest)+';\n'+
            'export const editorialFiles='+canonical(files)+';\n').encode('ascii')+(SITE_SEARCH_MODULE_MARKER if SITE_SEARCH_PATH in files else b'')+(HOME_LAYOUT_MODULE_MARKER if HOME_LAYOUT_PATH in files else b'')+(A35_MODULE_MARKER if A35_PATH in files else b'')+(CATALOG_MODULE_MARKER if CATALOG_PATH in files else b'')+(COVER_MODULE_MARKER if COVER_PATH in files else b'')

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
            or type(overlay.get('audit_run')) is not int or overlay['audit_run']<1):
        raise ValueError('invalid prior editorial overlay proof')
    texts={}; manifest={}; total=0
    for p in inventory(overlay.get('files') or {}):
        entry=overlay['files'][p]
        if (not isinstance(entry,dict) or set(entry)!={'git_blob','sha256','size'}
                or not re.fullmatch(r'[0-9a-f]{40}',entry['git_blob']) or not re.fullmatch(r'[0-9a-f]{64}',entry['sha256'])
                or type(entry['size']) is not int or not 1<=entry['size']<=LIMIT):
            raise ValueError('invalid prior editorial blob identity '+p)
        data=git_read(GIT_PREFIX+p,overlay['payload_source_sha'],entry['git_blob'])
        oid=hashlib.sha1(b'blob '+str(len(data)).encode('ascii')+b'\0'+data).hexdigest()
        if oid!=entry['git_blob'] or digest(data)!=entry['sha256'] or len(data)!=entry['size']:
            raise ValueError('prior editorial Git bytes differ '+p)
        if p not in (COVER_PATH,CATALOG_PATH):total+=len(data)
        if total>TOTAL:raise ValueError('prior editorial payload too large')
        texts[p]=text_or_cover(p,data)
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
