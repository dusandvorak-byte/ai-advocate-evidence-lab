"""One exact retained editorial successor policy; no publication side effects."""
import hashlib
import json
from pathlib import Path
import re
import subprocess

INTENT=".release/cannainsider-web-successor.json"
EXPLORER_TEST="test/spisovna-thematic.test.mjs"
PIN=".release/cannainsider-web-source/"
FIELDS={"schema","base_sha","prior_receipt_run","prior_receipt_sha256","prior_worker_version",
        "prior_release_sha","changes","explorer_test_change"}
HOMES=("index.html","en.html")
EXPLORER=("explorer/app.mjs","explorer/index.html","explorer/thematic.mjs")
PATHS=frozenset(HOMES+EXPLORER)
CHARTA=frozenset(("zpravy/15122026-014.html","news/15122026-014.html"))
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
    controls=[pairs[0][1].removesuffix(pairs[0][0]),*(new for _,new in pairs[1:]),target]
    require(all(raw.count(x)==live.count(x)==1 for x in controls)
            and all(b'id="'+mark+b'"' not in raw and b'id="'+mark+b'"' not in live for mark in ASIDE_NAMES),
            "live homepage successor controls differ "+p)

def verify_live_charta_successor(raw,live,p):
    mark=b'<style id="ci-charter-journal">'
    if mark not in raw:return
    styles=CHARTA_STYLE.findall(raw)
    require(len(styles)==1 and raw.count(mark)==live.count(mark)==1 and CHARTA_STYLE.findall(live)==styles,
            "live Charter typography differs "+p)


def require(ok,why):
    if not ok:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def exact(value,fields):return isinstance(value,dict) and set(value)==fields
def matches(pattern,x):return isinstance(x,str) and pattern.fullmatch(x) is not None
def check_intent(intent):
    require(exact(intent,FIELDS) and intent["schema"]=="explorer-housekeeping-v1"
            and matches(COMMIT,intent["base_sha"]) and matches(COMMIT,intent["prior_release_sha"])
            and matches(UUID,intent["prior_worker_version"]) and matches(SHA,intent["prior_receipt_sha256"])
            and type(intent["prior_receipt_run"]) is int and intent["prior_receipt_run"]>0,
            "invalid exact successor intent")
    test_change=intent["explorer_test_change"]
    require(test_change is None or (exact(test_change,{"before_sha256","after_sha256"})
            and all(matches(SHA,v) for v in test_change.values()) and test_change["before_sha256"]!=test_change["after_sha256"]),
            "invalid exact Explorer test change")
    changes=intent["changes"]
    require(exact(changes,PATHS) or exact(changes,PATHS|CHARTA),"wrong successor change set")
    for p in changes:
        row=changes[p]
        require(exact(row,{"prior_payload_sha256","next_payload_sha256","prior_source_sha256","next_source_sha256"})
                and all(matches(SHA,v) for v in row.values()) and row["prior_payload_sha256"]!=row["next_payload_sha256"]
                and row["prior_source_sha256"]!=row["next_source_sha256"],"invalid successor file identities "+p)
    return intent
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


def verify_source_delta(repo,before,after):
    require(matches(COMMIT,before) and matches(COMMIT,after) and before!=after,
            "invalid exact successor source range")
    raw=read_blob(repo,after,INTENT)
    require(0<len(raw)<=8192,"invalid successor intent size")
    def unique_pairs(pairs):
        d=dict(pairs)
        require(len(d)==len(pairs),"duplicate successor intent key")
        return d
    intent=check_intent(json.loads(raw,object_pairs_hook=unique_pairs))
    require(intent["base_sha"]==before,"successor base not exact")
    verify_first_parent(repo,before,after)
    changed=git(repo,"diff","--name-only","--no-renames","-z",before,after).split(b"\0")[:-1]
    expected={INTENT}|{prefix+p for prefix in ("web/",PIN) for p in intent["changes"]}
    tc=intent["explorer_test_change"]
    if tc is not None:
        expected.add(EXPLORER_TEST)
        require(digest(read_blob(repo,before,EXPLORER_TEST))==tc["before_sha256"]
                and digest(read_blob(repo,after,EXPLORER_TEST))==tc["after_sha256"],
                "successor Explorer test bytes differ from intent")
    require(len(changed)==len(expected) and set(changed)=={p.encode() for p in expected},
            "successor source commit changes unapproved paths")
    for p in intent["changes"]:
        r=intent["changes"][p]
        for prefix,kind in (("web/","source"),(PIN,"payload")):
            for ref,name in ((before,"prior"),(after,"next")):
                require(digest(read_blob(repo,ref,prefix+p))==r[name+"_"+kind+"_sha256"],
                        "successor Git bytes differ from intent "+prefix+p)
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

def projection(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source=None):
    check_intent(intent)
    require(digest(receipt_bytes)==intent["prior_receipt_sha256"]
            and prior_receipt.get("runtime_version")==intent["prior_worker_version"]
            and prior_receipt.get("target_sha")==intent["prior_release_sha"]
            and prior_receipt.get("status")=="live_readback_verified","successor prior protected receipt differs")
    desc=prior_receipt.get("editorial_overlay") or {}
    require(matches(COMMIT,desc.get("payload_source_sha")) and exact(desc.get("files"),set(paths)),"missing prior audited editorial descriptor")
    result={}
    charter_styles=[]
    for p in paths:
        old=read_prior(p);record=desc["files"][p]
        require(exact(record,{"git_blob","size","sha256"}) and matches(COMMIT,record["git_blob"])
                and digest(old)==record["sha256"] and len(old)==record["size"]
                and old==immutable_reader(PIN+p,desc["payload_source_sha"],record["git_blob"]),
                "successor current snapshot differs from prior sealed payload "+p)
        if p in HOMES:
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
    require(not charter_styles or (len(charter_styles)==2 and charter_styles[0]==charter_styles[1]),
            "Charter typography must match both languages")
    return result
