"""Protected retained editorial successor policies; no publication side effects."""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

def final_search_contract():
    spec=importlib.util.spec_from_file_location("editorial_final_search",Path(__file__).with_name("editorial-final-search-contract.py"))
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
FINAL_SEARCH_SCHEMA="retained-editorial-final-search-v1"
def r498_ui_contract():
    spec=importlib.util.spec_from_file_location("editorial_r498_ui",Path(__file__).with_name("editorial-r498-ui-contract.py"))
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
R498_UI_SCHEMA="retained-editorial-r498-ui-v1"
def r498_p2_ui_contract():
    spec=importlib.util.spec_from_file_location("editorial_r498_p2_ui",Path(__file__).with_name("editorial-r498-p2-ui-contract.py"))
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
R498_P2_UI_SCHEMA="retained-editorial-r498-p2-ui-v1"
OUT01_SCHEMA="retained-editorial-out01-v1"
def out01_contract():
    spec=importlib.util.spec_from_file_location("editorial_out01",Path(__file__).with_name("editorial-out01-contract.py"))
    out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
INTENT=".release/cannainsider-web-successor.json"
EXPLORER_TEST="test/spisovna-thematic.test.mjs"
PIN=".release/cannainsider-web-source/"
FIELDS={"schema","base_sha","prior_receipt_run","prior_receipt_sha256","prior_worker_version",
        "prior_release_sha","changes","explorer_test_change"}
HOMES=("index.html","en.html")
EXPLORER=("explorer/app.mjs","explorer/index.html","explorer/thematic.mjs")
PATHS=frozenset(HOMES+EXPLORER)
CHARTA=frozenset(("zpravy/15122026-014.html","news/15122026-014.html"))
# Exactly the existing retained payload inventory, no prefix exceptions.
V2_PATHS=frozenset(HOMES+EXPLORER+("explorer/registry.mjs","explorer/spisovna.css",
    "explorer/case-cards.mjs","explorer/curated-labels.mjs","explorer/document-evidence.mjs",
    "live-dockets.js","news/index.html","zpravy/index.html"))|CHARTA
V2_DYNAMIC=frozenset(HOMES+("news/index.html","zpravy/index.html"))|CHARTA
V2_SCHEMA="retained-editorial-review-v2"
COVER_SCHEMA="retained-editorial-v9-cover-v1"
HOME_LAYOUT_SCHEMA="retained-editorial-home-layout-v1"
# Exact one-time companion-authored profile for the independently reviewed
# A11/UX successor. It is the same retained v2 projection and protected
# esbuild test, NOT a broader asset/path authorization. The old v2 routes are
# untouched. Only these nine source+payload identities and seven exact
# readable generator companions may change, all other paths forbidden.
A11_SCHEMA="retained-editorial-a11-companion-v1"
V2_SCHEMAS=(V2_SCHEMA,COVER_SCHEMA,HOME_LAYOUT_SCHEMA,A11_SCHEMA)
A11_ASSET_PINS={'en.html': {'next_payload_sha256': '918dcaf261e8d0d369efc8d9407ff8368a0a6466be9f3f415652d7d1f957475e',
             'next_source_sha256': 'f45a52d17b2b2c25279e90655e6254f3fe2ac36f5ef60bb06f8e40b540cd5410',
             'prior_payload_sha256': '6aa5b64a47fcb03654feffaaa28b8bd295f4646af5e169a191022dd8e3c06122',
             'prior_source_sha256': '8b97063bc44b93a7fa88f9b039931bd7db393a7eeb04cf88016aeb4e1a191ddc',
             'splices_sha256': 'feea813e4fbec9029b781fd0158ac2ac74d0ba39392852361d55512e9d614d4c'},
 'explorer/app.mjs': {'next_payload_sha256': 'c4a7ed24f78466dab8dc643cd4ab48b77b41fa651122cde25e3d453937db2e95',
                      'next_source_sha256': 'c4a7ed24f78466dab8dc643cd4ab48b77b41fa651122cde25e3d453937db2e95',
                      'prior_payload_sha256': 'b078fb7f2f3e7d3d6f563d031c05515d35921ed96e9f747b825cd1ef838407d2',
                      'prior_source_sha256': 'b078fb7f2f3e7d3d6f563d031c05515d35921ed96e9f747b825cd1ef838407d2',
                      'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'explorer/case-cards.mjs': {'next_payload_sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                             'next_source_sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                             'prior_payload_sha256': 'f42c1c2f946b54ee6129bf30229c32981a7b91a915070e7bbad1fbbb89ee7ca8',
                             'prior_source_sha256': 'f42c1c2f946b54ee6129bf30229c32981a7b91a915070e7bbad1fbbb89ee7ca8',
                             'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'explorer/curated-labels.mjs': {'next_payload_sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                 'next_source_sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                 'prior_payload_sha256': '7ee8e8b2bbdd90f989704e8730b9782e86070cbcf63468dc35eb9ca9748c46b9',
                                 'prior_source_sha256': '7ee8e8b2bbdd90f989704e8730b9782e86070cbcf63468dc35eb9ca9748c46b9',
                                 'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'explorer/document-evidence.mjs': {'next_payload_sha256': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
                                    'next_source_sha256': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
                                    'prior_payload_sha256': '4cc42d6ccb921ea91f50761167bb7c1f93fed560b1a5d544d9929903384fdc73',
                                    'prior_source_sha256': '4cc42d6ccb921ea91f50761167bb7c1f93fed560b1a5d544d9929903384fdc73',
                                    'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'explorer/registry.mjs': {'next_payload_sha256': '385d27d24b6e445f7df4c52aad1a7ed1ccd1021158ebc8109e128f041a75fc05',
                           'next_source_sha256': '385d27d24b6e445f7df4c52aad1a7ed1ccd1021158ebc8109e128f041a75fc05',
                           'prior_payload_sha256': '9983a1b6cadb7755441743e7d98d6c91a534c131f82b639c4b09dab870b6295d',
                           'prior_source_sha256': '9983a1b6cadb7755441743e7d98d6c91a534c131f82b639c4b09dab870b6295d',
                           'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'explorer/spisovna.css': {'next_payload_sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                           'next_source_sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                           'prior_payload_sha256': 'b16918f2569305a732a2188e2f4eeab631aa198400e5a155a126c9c9016d7390',
                           'prior_source_sha256': 'b16918f2569305a732a2188e2f4eeab631aa198400e5a155a126c9c9016d7390',
                           'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'explorer/thematic.mjs': {'next_payload_sha256': '41a6c1e5797c46db1ec58f55b749756f625993915aa03a54bcf125ab4506fc03',
                           'next_source_sha256': '41a6c1e5797c46db1ec58f55b749756f625993915aa03a54bcf125ab4506fc03',
                           'prior_payload_sha256': '6d97dcccf121b0ae818aa7fe4fe693c8d568e82bfa9c22b36b8cef21bd7a8913',
                           'prior_source_sha256': '6d97dcccf121b0ae818aa7fe4fe693c8d568e82bfa9c22b36b8cef21bd7a8913',
                           'splices_sha256': '4f53cda18c2baa0c0354bb5f9a3ecbe5ed12ab4d8e11ba873c2f11161202b945'},
 'index.html': {'next_payload_sha256': '0b20b04d13679a7d2484c7ef4e218f203927cd097d0816f4a456e56cdc85b7c3',
                'next_source_sha256': '9c4882be89bc9ed84c38f7947f6df28b5d4924ced4852561a6b58fede8a8626c',
                'prior_payload_sha256': '4e4698ca2303d84d1b7cd48d334de65014f8f347d01fc2ff28e585a44e2c53d6',
                'prior_source_sha256': '380bbe12c2015ee671d72f84df0b2c294428749761026d6ac06e5ef066bdbd99',
                'splices_sha256': 'feea813e4fbec9029b781fd0158ac2ac74d0ba39392852361d55512e9d614d4c'}}
A11_AUTHORED_PINS={'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs': {'after_sha256': '97f2185961f89da815b771ae12e26231ec62b0daafe80a2d75d0869234f7d03c',
                                                                  'before_sha256': 'abf91ac30a569a95fe9c97352c4e6772af0503a5a0cfdbcd97d68bbbf0d186b2'},
 'ops/release-pipeline/r8.1-authored/case-cards.mjs': {'after_sha256': 'f42c1c2f946b54ee6129bf30229c32981a7b91a915070e7bbad1fbbb89ee7ca8',
                                                       'before_sha256': None},
 'ops/release-pipeline/r8.1-authored/curated-labels.mjs': {'after_sha256': '7ee8e8b2bbdd90f989704e8730b9782e86070cbcf63468dc35eb9ca9748c46b9',
                                                           'before_sha256': None},
 'ops/release-pipeline/r8.1-authored/document-evidence.mjs': {'after_sha256': '1b4bc4caeea74e1299bb3ddf8d411254d51523064fd77d15d63db2369ce8eb97',
                                                              'before_sha256': None},
 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs': {'after_sha256': 'ced2c6774a086bdf6e7e7f51d0b259c282be6d6c99c22d46ed0877d42c25755c',
                                                                       'before_sha256': 'a31ab81055f78100546ef5605ca8fa574155ab853e5121c08438e99751f7a9ac'},
 'ops/release-pipeline/r8.1-authored/spisovna.css': {'after_sha256': 'b16918f2569305a732a2188e2f4eeab631aa198400e5a155a126c9c9016d7390',
                                                     'before_sha256': None},
 'ops/release-pipeline/r8.1-authored/thematic.r81-04.mjs': {'after_sha256': '19c64ea0d739adabacdaff2f2edee88ec8ae020ab144a6b1b25f6cda5bab18ff',
                                                            'before_sha256': '58a1d803cf21970fc11c93eb5eb4048d33cb57ef3443ac275f23cdf3958105b2'}}
A11_TEST_PINS={'after_sha256': 'a46f90333e11b5cd09c6dad350d7fb062dd836e31edf821ca23c57aa2ba36669',
 'before_sha256': 'f3317db364ca634729799e4cb4e73455ca03982c410cd236173c7e50c8209ef5'}
HOME_LAYOUT_PATH="home-layout.css"
HOME_LAYOUT_CHANGES=frozenset((*HOMES,HOME_LAYOUT_PATH,"explorer/app.mjs","explorer/case-cards.mjs","explorer/index.html","explorer/registry.mjs","explorer/spisovna.css","explorer/thematic.mjs","live-dockets.js"))
HOME_LAYOUT_SHA="5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74"
HOME_LAYOUT_EMPTY=hashlib.sha256(b"").hexdigest()
HOME_LAYOUT_LINK=b'<link id="ci-v7-home-layout" rel="stylesheet" href="/home-layout.css">'
HOME_LAYOUT_PATTERN=re.compile(rb'<style id="ci-v7-home-layout">(.*?)</style>',re.S)
def exact_home_layout(raw):
    require(type(raw) is bytes and len(raw)==30206 and digest(raw)==HOME_LAYOUT_SHA,"exact home layout CSS changed")
    return raw
def extract_home_layout(raw):
    found=list(HOME_LAYOUT_PATTERN.finditer(raw))
    require(len(found)==1 and raw.count(b'ci-v7-home-layout')==1,"shared home style anchor differs")
    hit=found[0]
    return raw[:hit.start()]+HOME_LAYOUT_LINK+raw[hit.end():],exact_home_layout(hit[1])

COVER_PATH="assets/editorial/charta-77-redakcni-ilustrace.webp"
COVER_SHA="5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa"
COVER_SIZE=527204
CATALOG_SCHEMA="retained-institution-catalog-v1"
CATALOG_DIA_SCHEMA="retained-institution-dia-catalog-v2"
CATALOG_DIA_PRIOR_RUN=51818423090
A35_SCHEMA="retained-translation-a35-v1"
A35_PATH="auto-translate.js"
A35_SHA="9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd"
EXACT_EXTENSION_PATHS={CATALOG_SCHEMA:"data/institutions.json",CATALOG_DIA_SCHEMA:"data/institutions.json",A35_SCHEMA:A35_PATH}

def exact_a35(raw):
    require(type(raw) is bytes and digest(raw)==A35_SHA,"exact approved A35 script differs")
    return raw
CATALOG_PATH="data/institutions.json"
CATALOG_SHA="041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65"
CATALOG_DIA_SHA="1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55"

def exact_catalog(raw):
    require(type(raw) is bytes and 0<len(raw)<=16384 and digest(raw) in (CATALOG_SHA,CATALOG_DIA_SHA),
            "exact reviewed institution catalog differs")
    return raw

def exact_cover(raw):
    require(len(raw)==COVER_SIZE and digest(raw)==COVER_SHA and raw[:4]==b"RIFF"
            and raw[8:12]==b"WEBP" and int.from_bytes(raw[4:8],"little")==len(raw)-8,
            "exact reviewed Charter cover differs")
    return raw
MAX_V2_INTENT=64*1024
MAX_COVER_INTENT=96*1024
CHARTA_STYLE=re.compile(rb'<style id="ci-charter-journal">\n([^<]{1,8192})\n</style>\n')
SHA=re.compile(r"[0-9a-f]{64}")
COMMIT=re.compile(r"[0-9a-f]{40}")
UUID=re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}")
CSS_OLD=b"#latest-records .latest-record-pdf{color:#284b39}"
CSS_NEW=(b"#latest-records .latest-record-pdf,#latest-records .latest-record-pdf:link,"
         b"#latest-records .latest-record-pdf:visited,#latest-records .latest-record-pdf:hover,"
         b"#latest-records .latest-record-pdf:focus-visible{color:#fff3dd}")
ASIDES={
    "index.html":("741eed13ecb01d8630d1dbd39fbfbb1c58bd2f70584d6b18e7bb3ab47812d82b","2b08e1c1f1d4c122ce8a43daab2586e1a900d970f7a2cf634f6a0e46845d21cf"),
    "en.html":("45474e0f194b338806b581e98a1467c16b122b73b34bbea560c43afe29e3b771","2f872d75b598e85eab47fea0712f179dbc9bb33d39d455f20d60e7cad4e9ec07")
}
ASIDE_NAMES=(b"originals-november-2026",b"historical-interpellation-380")
SUPPORT_CSS_ANCHOR=b"body:not(.church-site) .masthead .brand-promise{color:#89342e}"
SUPPORT_CSS=b"""body:not(.church-site) .masthead .brand-promise{grid-template-columns:minmax(0,1fr) max-content;gap:12px}
body:not(.church-site) .masthead .home-support-link{display:inline-flex;align-items:center;gap:.45rem;min-height:44px;padding:.4rem .65rem;border:1px solid currentColor;border-radius:6px;color:#89342e;background:#fff3dd;font-weight:800;font-size:.9rem;line-height:1.2;text-decoration:none}
body:not(.church-site) .masthead .home-support-link:visited{color:#89342e}
body:not(.church-site) .masthead .home-support-link:hover,body:not(.church-site) .masthead .home-support-link:focus-visible{color:#fff3dd;background:#89342e;outline:2px solid #89342e;outline-offset:3px}
body:not(.church-site) .masthead .home-support-link svg{width:1em;height:1em;flex:none}
.latest-records-date-note{margin:1rem 0 0;color:#374d39;font-size:.85rem;line-height:1.45}"""
HEART=b'<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M12 21s-8-4.9-10-10.1C.2 6.2 6.1 2.5 12 8c5.9-5.5 11.8-1.8 10 2.9C20 16.1 12 21 12 21Z"/></svg>'
HOME_UX={
    "index.html":("Nejnovější ověřené listiny",'<p class="latest-records-date-note"><strong>Datum listiny:</strong> datum dokumentu. <strong>Datum zveřejnění:</strong> zatím není v registru doloženo.</p>',
                  "Godot online – co udělal stát","Justiční slalom","Justiční slalom – co jsme podali my",
                  "Červené srdce s křídly na dlani, Jiří Votruba","#podpora","Podpořit","Podpořte nás"),
    "en.html":("Latest verified records",'<p class="latest-records-date-note"><strong>Document date:</strong> date of the document. <strong>Publication date:</strong> not yet documented in the registry.</p>',
               "Godot online – what the state did","Justice Slalom","Justice Slalom – our filings",
               "A red winged heart on a hand, Jiří Votruba","#support","Support","Support us"),
}

def home_ux_pairs(p):
    section,note,godot,old_slalom,slalom,alt,href,nav,label=HOME_UX[p]
    opener=('<section id="latest-records" class="latest-records" aria-label="'+section+'">').encode()
    link=lambda view,text:('<a href="/explorer/?view='+view+'">'+text+'</a>').encode()
    image=('<img class="heart-logo" src="assets/votruba/heart-red-grayscale.png" alt="'+alt+'">').encode()
    target=('<a href="'+href+'">'+nav+'</a>').encode()
    support=('<a class="home-support-link" href="'+href+'">').encode()+HEART+label.encode()+b'</a>'
    return target,((opener,note.encode()+opener),(link("godot","Godot online"),link("godot",godot)),
                   (link("slalom",old_slalom),link("slalom",slalom)),(image,support),
                   (SUPPORT_CSS_ANCHOR,SUPPORT_CSS_ANCHOR+b"\n"+SUPPORT_CSS),
                   (CSS_OLD,CSS_NEW))

def home_ux_variant(p,old):
    target,pairs=home_ux_pairs(p)
    require(old.count(target)==1,"existing Support navigation target changed "+p)
    for old_part,new_part in pairs:
        require(old.count(old_part)==1 and new_part not in old,"old homepage UX anchor not exact "+p)
        old=old.replace(old_part,new_part,1)
    return old

def verify_live_home_successor(raw,live,p):
    if CSS_NEW not in raw:return
    target,pairs=home_ux_pairs(p)
    # The latest-records subtree is hydrated by the Worker; the note is
    # outside it. Check the note only, not the dynamic section opener.
    # Both localized notes are explicitly reviewed: historical builds did not
    # carry publication evidence, current builds show it only when documented.
    # Require exactly one version and the same exact raw/live bytes; no
    # generic text allowance or relaxation of the remaining home controls.
    current_notes={
        "index.html":'<p class="latest-records-date-note"><strong>Datum listiny:</strong> datum dokumentu. Ověřené datum zveřejnění uvádíme pouze tam, kde je doloženo.</p>',
        "en.html":'<p class="latest-records-date-note"><strong>Document date:</strong> date of the document. We show a verified publication date only where it is documented.</p>',
    }
    notes=(pairs[0][1].removesuffix(pairs[0][0]),current_notes[p].encode())
    note_marker=b'<p class="latest-records-date-note">'
    require(raw.count(note_marker)==live.count(note_marker)==1
            and sum(raw.count(x) for x in notes)==sum(live.count(x) for x in notes)==1
            and all(raw.count(x)==live.count(x) for x in notes),
            "live homepage publication date note differs "+p)
    controls=[*(new for _,new in pairs[1:]),target]
    require(all(raw.count(x)==live.count(x)==1 for x in controls)
            and all(b'id="'+mark+b'"' not in raw and b'id="'+mark+b'"' not in live for mark in ASIDE_NAMES),
            "live homepage successor controls differ "+p)

def charter_support(p):
    href,label=("/#podpora","Podpořte nás") if p=="zpravy/15122026-014.html" else ("/en.html#support","Support us")
    return ('<a class="ci-charter-support" href="'+href+'">').encode()+HEART+label.encode()+b'</a>'

def charter_article_equal(old,new,p):
    article=re.compile(rb"<article>.*?</article>",re.S)
    previous,current=article.findall(old),article.findall(new)
    require(len(previous)==len(current)==1,"v2 Charter authored text differs "+p)
    if previous==current:return True
    anchor=b'<header class="article-header">'
    control=charter_support(p)
    return (previous[0].count(anchor)==1 and control not in previous[0]
            and current[0]==previous[0].replace(anchor,anchor+control,1))

def verify_live_charta_successor(raw,live,p):
    mark=b'<style id="ci-charter-journal">'
    cover_markers=((b"style",b"ci-v9-article-reading"),(b"script",b"ci-v9-source-reader"))
    for tag,ident in cover_markers:
        marker=b'id="'+ident+b'"'
        if marker not in raw and marker not in live:continue
        pattern=rb'<'+tag+rb' id="'+ident+rb'">.*?</'+tag+rb'>'
        expected=re.findall(pattern,raw,re.S)
        require(raw.count(marker)==live.count(marker)==len(expected)==1 and re.findall(pattern,live,re.S)==expected,
                "live V9 Charter reading controls differ "+p)
        if tag==b"script":
            require(("/"+COVER_PATH).encode() in expected[0],"live V9 Charter cover reference differs "+p)
    if mark not in raw:return
    styles=CHARTA_STYLE.findall(raw)
    require(len(styles)==1 and raw.count(mark)==live.count(mark)==1 and CHARTA_STYLE.findall(live)==styles,
            "live Charter typography differs "+p)
    for tag,ident in ((b"style",b'ci-charter-reading-polish'),(b"script",b"ci-charter-reading-enhancement")):
        marker=b'id="'+ident+b'"'
        if marker not in raw and marker not in live:continue
        pattern=rb'<'+tag+rb' id="'+ident+rb'">.*?</'+tag+rb'>'
        expected=re.findall(pattern,raw,re.S)
        require(raw.count(marker)==live.count(marker)==len(expected)==1 and re.findall(pattern,live,re.S)==expected,
                "live Charter reading controls differ "+p)
    control=charter_support(p)
    if b'class="ci-charter-support"' in raw or b'class="ci-charter-support"' in live:
        exact=b'<header class="article-header">'+control
        require(raw.count(exact)==live.count(exact)==1 and raw.count(b'class="ci-charter-support"')==live.count(b'class="ci-charter-support"')==1,
                "live Charter support differs "+p)


def verify_live_search(raw,live,p):
    if p not in V2_DYNAMIC:return
    style_mark=b'id="ci-global-search-style"'
    form_mark=b'class="ci-global-search"'
    if all(mark not in raw and mark not in live for mark in (style_mark,form_mark)):return
    for mark,pattern in ((style_mark,rb'<style id="ci-global-search-style">.*?</style>'),
                         (form_mark,rb'<form id="(?:search|vyhledat)" class="ci-global-search".*?</form>')):
        expected=re.findall(pattern,raw,re.S)
        require(raw.count(mark)==live.count(mark)==len(expected)==1 and re.findall(pattern,live,re.S)==expected,
                "live search gateway differs "+p)

def require(ok,why):
    if not ok:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def exact(value,fields):return isinstance(value,dict) and set(value)==fields
def matches(pattern,x):return isinstance(x,str) and pattern.fullmatch(x) is not None
def check_intent(intent):
    if isinstance(intent,dict) and intent.get("schema")==OUT01_SCHEMA:
        contract=out01_contract();contract.require_protected_bound();return contract.intent_check(intent)
    if isinstance(intent,dict) and intent.get("schema")==FINAL_SEARCH_SCHEMA:return final_search_contract().intent_check(intent)
    if isinstance(intent,dict) and intent.get("schema")==R498_UI_SCHEMA:return r498_ui_contract().intent_check(intent)
    if isinstance(intent,dict) and intent.get("schema")==R498_P2_UI_SCHEMA:return r498_p2_ui_contract().intent_check(intent)
    a11=isinstance(intent,dict) and intent.get("schema")==A11_SCHEMA
    fields=FIELDS|{"authored_changes"} if a11 else FIELDS
    require(exact(intent,fields) and intent["schema"] in ("explorer-housekeeping-v1",*V2_SCHEMAS)
            and matches(COMMIT,intent["base_sha"]) and matches(COMMIT,intent["prior_release_sha"])
            and matches(UUID,intent["prior_worker_version"]) and matches(SHA,intent["prior_receipt_sha256"])
            and type(intent["prior_receipt_run"]) is int and intent["prior_receipt_run"]>0,
            "invalid exact successor intent")
    test_change=intent["explorer_test_change"]
    require(test_change is None or (exact(test_change,{"before_sha256","after_sha256"})
            and all(matches(SHA,v) for v in test_change.values()) and test_change["before_sha256"]!=test_change["after_sha256"]),
            "invalid exact Explorer test change")
    changes=intent["changes"]
    v2=intent["schema"] in V2_SCHEMAS
    shared=intent["schema"]==HOME_LAYOUT_SCHEMA
    require(not shared or (isinstance(changes,dict) and set(changes)==HOME_LAYOUT_CHANGES),
            "shared home layout requires both exact homepage changes and one exact CSS path")
    allowed=V2_PATHS|({HOME_LAYOUT_PATH} if shared else set())
    require((isinstance(changes,dict) and bool(changes) and set(changes)<=allowed) if v2 else
            (exact(changes,PATHS) or exact(changes,PATHS|CHARTA)),"wrong successor change set")
    for p in changes:
        row=changes[p]
        keys={"prior_payload_sha256","next_payload_sha256","prior_source_sha256","next_source_sha256"}
        require(exact(row,keys|{"splices"} if v2 else keys)
                and all(matches(SHA,row[k]) for k in keys) and row["prior_payload_sha256"]!=row["next_payload_sha256"]
                and row["prior_source_sha256"]!=row["next_source_sha256"],"invalid successor file identities "+p)
        if v2:
            edits=row["splices"]
            if shared and p in HOMES:
                require(edits==[],"R8.1 homepage mutation outside exact CSS extraction is prohibited")
            if p==HOME_LAYOUT_PATH:
                require(row["prior_payload_sha256"]==row["prior_source_sha256"]==HOME_LAYOUT_EMPTY
                   and row["next_payload_sha256"]==row["next_source_sha256"]==HOME_LAYOUT_SHA and edits==[],
                   "shared home layout exact identity differs")
            require(isinstance(edits,list) and len(edits)<=16 and (not edits or p in V2_DYNAMIC),
                    "invalid successor splice set "+p)
            for edit in edits:
                require(exact(edit,{"old","new"}) and all(isinstance(v,str) for v in edit.values())
                        and 0<len(edit["old"].encode())<=16384 and len(edit["new"].encode())<=16384
                        and edit["old"]!=edit["new"] and "\x00" not in edit["old"]+edit["new"],
                        "invalid successor splice "+p)
    if a11:
        require(set(changes)==set(A11_ASSET_PINS) and intent["authored_changes"]==A11_AUTHORED_PINS
                and test_change==A11_TEST_PINS,"A11 exact companion asset/authored/test inventory differs")
        for path,row in changes.items():
            canonical=json.dumps(row["splices"],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode("utf-8")
            reviewed={k:v for k,v in row.items() if k!="splices"}
            reviewed["splices_sha256"]=digest(canonical)
            require(reviewed==A11_ASSET_PINS[path]
                    and len(row["splices"])==(1 if path in HOMES else 0),"A11 exact reviewed asset bytes/splices differ "+path)
    return intent

def v2_projection(p,record,before_source,before_payload,after_source,*,move_home_layout=False):
    """Apply identical unambiguous spans in both independently sealed bytes."""
    require(digest(before_source)==record["prior_source_sha256"]
            and digest(before_payload)==record["prior_payload_sha256"]
            and digest(after_source)==record["next_source_sha256"],"v2 source identity mismatch "+p)
    if move_home_layout and p in HOMES:
        before_source,source_css=extract_home_layout(before_source)
        before_payload,pinned_css=extract_home_layout(before_payload)
        require(source_css==pinned_css,"shared home source and prior payload disagree")
        if not record["splices"]:
            require(before_source==after_source,"shared home extraction changed other authored bytes")
            require(digest(before_payload)==record["next_payload_sha256"],"shared home extraction changed other retained bytes")
            return before_payload
    if not record["splices"]:
        require(before_source==before_payload,"v2 diverging source requires reviewed splices "+p)
        result=after_source
    else:
        source,pinned=before_source,before_payload
        for edit in record["splices"]:
            a,b=edit["old"].encode(),edit["new"].encode()
            require(source.count(a)==pinned.count(a)==1,"v2 splice anchor not singular "+p)
            source,pinned=source.replace(a,b,1),pinned.replace(a,b,1)
        require(source==after_source,"v2 source changed outside reviewed splices "+p)
        result=pinned
    if p in CHARTA:
        # This lane updates presentation/search only, not the author's article.
        for old,new in ((before_source,after_source),(before_payload,result)):
            require(charter_article_equal(old,new,p),"v2 Charter authored text differs "+p)
    require(digest(result)==record["next_payload_sha256"],"v2 independently projected payload digest differs "+p)
    return result
def git(repo,*args):
    return subprocess.check_output(["git","-C",str(repo),*args],stderr=subprocess.DEVNULL,timeout=20)
def read_blob(repo,ref,path,*,optional=False):
    entry=git(repo,"ls-tree","-z",ref,"--",path)
    if optional and not entry:return None
    require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+b"\x00",entry),
            "successor path not exact regular blob "+path)
    return git(repo,"show",ref+":"+path)
def verify_first_parent(repo,before,after):
    require(matches(COMMIT,before) and matches(COMMIT,after) and before!=after,
            "invalid exact successor source range")
    require(git(repo,"cat-file","-t",after)==b"commit\n","successor target must be an exact Git commit")
    commit=git(repo,"cat-file","-p",after).split(b"\n\n",1)[0]
    parents=[line[7:] for line in commit.splitlines() if line.startswith(b"parent ")]
    require(parents and parents[0]==before.encode(),"successor must be the immediate first child of the reviewed base")


def verify_catalog_source(repo,before,after,intent):
    require(exact(intent,{"schema","base_sha","prior_receipt_run"}) and intent["schema"] in EXACT_EXTENSION_PATHS
            and intent["base_sha"]==before and type(intent["prior_receipt_run"]) is int
            and intent["prior_receipt_run"]>0,"invalid exact catalog-only protected intent")
    verify_first_parent(repo,before,after)
    path=EXACT_EXTENSION_PATHS[intent["schema"]]
    verify=exact_catalog if path==CATALOG_PATH else exact_a35
    expected={INTENT,"web/"+path,PIN+path}
    changed=git(repo,"diff","--name-only","--no-renames","-z",before,after).split(b"\0")[:-1]
    require(len(changed)==len(expected) and set(changed)=={p.encode() for p in expected},
            "catalog-only source changes unapproved paths")
    replacement=intent["schema"]==CATALOG_DIA_SCHEMA
    if replacement:
        require(intent["prior_receipt_run"]==CATALOG_DIA_PRIOR_RUN,"DIA catalog requires exact #566 predecessor receipt")
        for alias in ("web/"+path,PIN+path):
            require(digest(read_blob(repo,before,alias))==CATALOG_SHA,"DIA catalog predecessor bytes differ")
            require(digest(verify(read_blob(repo,after,alias)))==CATALOG_DIA_SHA,"DIA exact successor bytes differ")
    else:
        require(read_blob(repo,before,PIN+path,optional=True) is None,
                "extension enrollment must not replace an existing pin")
        for alias in ("web/"+path,PIN+path):
            raw=verify(read_blob(repo,after,alias))
            if path==CATALOG_PATH:
                require(digest(raw)==CATALOG_SHA,"historical enrollment must retain original catalog")
    for prefix in ("web/",PIN):
        exact_cover(read_blob(repo,before,prefix+COVER_PATH))
    return intent

def verify_source_delta(repo,before,after):
    require(matches(COMMIT,before) and matches(COMMIT,after) and before!=after,
            "invalid exact successor source range")
    raw=read_blob(repo,after,INTENT)
    require(0<len(raw)<=MAX_COVER_INTENT,"invalid successor intent size")
    def unique_pairs(pairs):
        d=dict(pairs)
        require(len(d)==len(pairs),"duplicate successor intent key")
        return d
    candidate=json.loads(raw,object_pairs_hook=unique_pairs)
    if isinstance(candidate,dict) and candidate.get("schema")==OUT01_SCHEMA:
        require(len(raw)<=4096,"invalid OUT01 intent size")
        contract=out01_contract();contract.require_protected_bound()
        return contract.verify_source(repo,before,after,candidate,git,read_blob,verify_first_parent)
    if isinstance(candidate,dict) and candidate.get("schema")==FINAL_SEARCH_SCHEMA:
        require(len(raw)<=4096,"invalid final search intent size")
        return final_search_contract().verify_source(repo,before,after,candidate,git,read_blob,verify_first_parent)
    if isinstance(candidate,dict) and candidate.get("schema")==R498_UI_SCHEMA:
        require(len(raw)<=4096,"invalid R498 UI intent size")
        return r498_ui_contract().verify_source(repo,before,after,candidate,git,read_blob,verify_first_parent)
    if isinstance(candidate,dict) and candidate.get("schema")==R498_P2_UI_SCHEMA:
        require(len(raw)<=4096,"invalid R498 P2 UI intent size")
        return r498_p2_ui_contract().verify_source(repo,before,after,candidate,git,read_blob,verify_first_parent)
    if isinstance(candidate,dict) and candidate.get("schema") in EXACT_EXTENSION_PATHS:
        require(len(raw)<=4096,"invalid bounded catalog intent")
        return verify_catalog_source(repo,before,after,candidate)
    intent=check_intent(candidate)
    require(len(raw)<=({V2_SCHEMA:MAX_V2_INTENT,COVER_SCHEMA:MAX_COVER_INTENT,HOME_LAYOUT_SCHEMA:MAX_V2_INTENT,A11_SCHEMA:MAX_V2_INTENT}.get(intent["schema"],8192)),
            "invalid schema-specific successor intent size")
    require(intent["base_sha"]==before,"successor base not exact")
    verify_first_parent(repo,before,after)
    changed=git(repo,"diff","--name-only","--no-renames","-z",before,after).split(b"\0")[:-1]
    expected={INTENT}|{prefix+p for prefix in ("web/",PIN) for p in intent["changes"]}
    if intent["schema"]==COVER_SCHEMA:
        require(CHARTA<=set(intent["changes"]) or all(
            ("/"+COVER_PATH).encode() in read_blob(repo,before,"web/"+p) for p in CHARTA),
            "first image generation requires both reviewed Charter HTML files")
        for prefix in ("web/",PIN):
            old=read_blob(repo,before,prefix+COVER_PATH,optional=True)
            exact_cover(read_blob(repo,after,prefix+COVER_PATH))
            if old is None:expected.add(prefix+COVER_PATH)
            else:exact_cover(old)
    extensions={path:verify for path,verify in ((CATALOG_PATH,exact_catalog),(A35_PATH,exact_a35))
                if read_blob(repo,before,PIN+path,optional=True) is not None}
    if extensions:
        for prefix in ("web/",PIN):
            for path,verify in {**extensions,COVER_PATH:exact_cover}.items():
                require(verify(read_blob(repo,before,prefix+path))==verify(read_blob(repo,after,prefix+path)),
                        "successor changed a retained extension")
    if intent["schema"]==A11_SCHEMA:
        # These exact generator files are needed by the already mandatory
        # protected esbuild 0.28.2 compact/source equivalence test. No other
        # authored modules, runtime code or workflows enter this source range.
        for path,pins in A11_AUTHORED_PINS.items():
            old=read_blob(repo,before,path,optional=True)
            require((old is None and pins["before_sha256"] is None) or
                    (old is not None and digest(old)==pins["before_sha256"]),
                    "A11 companion predecessor differs "+path)
            require(digest(read_blob(repo,after,path))==pins["after_sha256"],
                    "A11 companion authored bytes differ "+path)
            expected.add(path)
    tc=intent["explorer_test_change"]
    if tc is not None:
        expected.add(EXPLORER_TEST)
        require(digest(read_blob(repo,before,EXPLORER_TEST))==tc["before_sha256"]
                and digest(read_blob(repo,after,EXPLORER_TEST))==tc["after_sha256"],
                "successor Explorer test bytes differ from intent")
    require(len(changed)==len(expected) and set(changed)=={p.encode() for p in expected},
            "successor source commit changes unapproved paths")
    shared=intent["schema"]==HOME_LAYOUT_SCHEMA
    if not shared:
        for prefix in ("web/",PIN):
            existing=read_blob(repo,before,prefix+HOME_LAYOUT_PATH,optional=True)
            if existing is not None:
                require(exact_home_layout(existing)==exact_home_layout(read_blob(repo,after,prefix+HOME_LAYOUT_PATH)),
                        "ordinary successor changed existing shared home layout")
    for p in intent["changes"]:
        r=intent["changes"][p]
        if p==HOME_LAYOUT_PATH:
            require(shared,"shared home stylesheet path not approved")
            for prefix in ("web/",PIN):
                require(read_blob(repo,before,prefix+p,optional=True) is None,"shared home layout already enrolled")
                exact_home_layout(read_blob(repo,after,prefix+p))
            continue
        for prefix,kind in (("web/","source"),(PIN,"payload")):
            for ref,name in ((before,"prior"),(after,"next")):
                require(digest(read_blob(repo,ref,prefix+p))==r[name+"_"+kind+"_sha256"],
                        "successor Git bytes differ from intent "+prefix+p)
        if intent["schema"] in V2_SCHEMAS:
            require(v2_projection(p,r,read_blob(repo,before,"web/"+p),read_blob(repo,before,PIN+p),
                                 read_blob(repo,after,"web/"+p),move_home_layout=shared)==read_blob(repo,after,PIN+p),
                    "v2 proposed pin differs from source projection "+p)
    if shared or read_blob(repo,before,PIN+HOME_LAYOUT_PATH,optional=True) is not None:
        for name in HOMES:
            for pre in ("web/",PIN):
                retained=read_blob(repo,after,pre+name)
                require(retained.count(HOME_LAYOUT_LINK)==1 and retained.count(b"ci-v7-home-layout")==1,
                        "shared home link must remain at the released stylesheet identity")
    return intent
def approved_push(repo,before,after):
    try:return bool(verify_source_delta(repo,before,after))
    except (ValueError,TypeError,KeyError,subprocess.SubprocessError):return False
def exact_home_variant(p,previous):
    out=previous
    for name,want in zip(ASIDE_NAMES,ASIDES[p]):
        opener=b'<aside id="'+name+b'">'
        require(out.count(opener)==1,"old homepage aside not singular "+p)
        i=out.index(opener);j=out.find(b"</aside>",i)
        require(j>=i and b"<aside" not in out[i+len(opener):j] and digest(out[i:j+8])==want,
                "old homepage aside bytes differ "+p)
        out=out[:i]+out[j+8:]
    return home_ux_variant(p,out)
def exact_charta_variant(previous_payload,previous_source,next_source):
    mark=b'<style id="ci-charter-journal">'
    tail=b'</head>'
    blocks=list(CHARTA_STYLE.finditer(next_source))
    require(len(blocks)==1 and next_source.count(mark)==1 and mark not in previous_source
            and mark not in previous_payload and previous_source.count(tail)==previous_payload.count(tail)==1,
            "Charter typography must be one new style before the exact closing head")
    block=blocks[0].group();css=blocks[0].group(1)
    require(not re.search(rb"@import|url\s*\(|image-set\s*\(|\bcontent\s*:",css,re.I)
            and b"\\" not in css and b"\x00" not in css,"Charter typography cannot introduce resource URLs or generated text")
    require(previous_source.replace(tail,block+tail,1)==next_source,
            "Charter authored source changed outside the approved typography style")
    return previous_payload.replace(tail,block+tail,1),block

def projection(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source=None,*,authenticated_receipt_run=None):
    if intent.get("schema")==OUT01_SCHEMA:
        contract=out01_contract();contract.require_protected_bound()
        return contract.project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,authenticated_run=authenticated_receipt_run)
    if intent.get("schema")==FINAL_SEARCH_SCHEMA:
        return final_search_contract().project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,authenticated_run=authenticated_receipt_run)
    if intent.get("schema")==R498_UI_SCHEMA:
        return r498_ui_contract().project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,authenticated_run=authenticated_receipt_run)
    if intent.get("schema")==R498_P2_UI_SCHEMA:
        return r498_p2_ui_contract().project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,authenticated_run=authenticated_receipt_run)
    check_intent(intent)
    require(digest(receipt_bytes)==intent["prior_receipt_sha256"]
            and prior_receipt.get("runtime_version")==intent["prior_worker_version"]
            and prior_receipt.get("target_sha")==intent["prior_release_sha"]
            and prior_receipt.get("status")=="live_readback_verified","successor prior protected receipt differs")
    desc=prior_receipt.get("editorial_overlay") or {}
    prior_inventory=set(desc.get("files") or {})
    extensions={k for k in (CATALOG_PATH,A35_PATH) if k in prior_inventory}
    cover=intent["schema"]==COVER_SCHEMA or bool(extensions)
    prior_required=V2_PATHS|{COVER_PATH}|extensions if extensions else V2_PATHS
    shared=intent["schema"]==HOME_LAYOUT_SCHEMA
    previous_layout=HOME_LAYOUT_PATH in prior_inventory
    if shared:
        require(not previous_layout and extensions=={CATALOG_PATH,A35_PATH},"shared home layout needs exact 18-path A35/catalog predecessor")
    elif previous_layout:
        prior_required|={HOME_LAYOUT_PATH}
    target_inventory=V2_PATHS|({COVER_PATH} if cover else set())|extensions|({HOME_LAYOUT_PATH} if previous_layout or shared else set())
    require(set(paths)==target_inventory,"successor target inventory differs")
    require(matches(COMMIT,desc.get("payload_source_sha"))
            and prior_inventory in ((V2_PATHS,V2_PATHS|{COVER_PATH}) if cover and not extensions else (prior_required,)),
            "missing prior audited editorial descriptor")
    result={}
    charter_styles=[]
    for p in paths:
        if p==HOME_LAYOUT_PATH and shared:
            result[p]=exact_home_layout(read_source(p))
            require(result[p]==exact_home_layout(read_pinned(p)),"shared home source and pin mismatch")
            continue
        if p==COVER_PATH:
            next_bytes=exact_cover(read_source(p))
            require(next_bytes==exact_cover(read_pinned(p)),"cover source and pin differ")
            if p not in prior_inventory:
                result[p]=next_bytes
                continue
        old=read_prior(p);record=desc["files"][p]
        require(exact(record,{"git_blob","size","sha256"}) and matches(COMMIT,record["git_blob"])
                and digest(old)==record["sha256"] and len(old)==record["size"]
                and old==immutable_reader(PIN+p,desc["payload_source_sha"],record["git_blob"]),
                "successor current snapshot differs from prior sealed payload "+p)
        if p in (CATALOG_PATH,A35_PATH):
            verify=exact_catalog if p==CATALOG_PATH else exact_a35
            next_bytes=verify(old)
            require(next_bytes==verify(read_source(p)),"retained extension source differs")
        elif p==HOME_LAYOUT_PATH:
            next_bytes=exact_home_layout(old)
            require(next_bytes==exact_home_layout(read_source(p)),"old shared home layout source differs")
        elif intent["schema"] in V2_SCHEMAS:
            if p in intent["changes"]:
                require(callable(read_base_source),"missing exact v2 prior source")
                next_bytes=v2_projection(p,intent["changes"][p],read_base_source(p),old,read_source(p),move_home_layout=shared)
            else:next_bytes=old
        elif p in HOMES:
            next_bytes=exact_home_variant(p,old)
            require(callable(read_base_source) and home_ux_variant(p,read_base_source(p))==read_source(p),
                    "homepage source bytes changed outside exact reviewed controls "+p)
        elif p in EXPLORER:next_bytes=read_source(p)
        elif p in CHARTA and p in intent["changes"]:
            require(callable(read_base_source),"missing exact prior Charter source")
            next_bytes,style=exact_charta_variant(old,read_base_source(p),read_source(p))
            charter_styles.append(style)
        else:next_bytes=old
        require(next_bytes==read_pinned(p),"successor pinned bytes differ from independent projection "+p)
        if p in intent["changes"]:
            row=intent["changes"][p]
            require(digest(old)==row["prior_payload_sha256"] and digest(next_bytes)==row["next_payload_sha256"],
                    "successor projected digests differ from intent "+p)
        result[p]=next_bytes
    if HOME_LAYOUT_PATH in result:
        for name in HOMES:
            require(result[name].count(HOME_LAYOUT_LINK)==1 and result[name].count(b"ci-v7-home-layout")==1,
                    "shared home stylesheet absent or duplicated")
    if cover:
        link=('/'+COVER_PATH).encode()
        require(all(link in result[p] for p in CHARTA),"approved cover must be linked by both Charter payloads")
    require(not charter_styles or (len(charter_styles)==2 and charter_styles[0]==charter_styles[1]),
            "Charter typography must match both languages")
    return result
