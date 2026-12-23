"""Exact two-record archive restore: local review component, not a Publisher."""
import copy, hashlib, json
SOURCE="69a15a580ad403ad425ac23cf13986e3224a87b5"
ROWS=[
 {"id":"doc-cz-batch-2026-11-24-29-ks-brno-doplneni-zasahove-zaloby","path":"/documents/2026-11-19/29-ks-brno-doplneni-zasahove-zaloby-verejna-kopie.pdf","sha256":"6a3ed6b1fd3ce14dc5ddfb76cd969f2e04a5c332825e4419c28cafdd2a18e83c","size":1423438,"git_blob":"f9b5fbb25a8c6d6cfd6dc800323cb0bdcf4cb0b5"},
 {"id":"doc-cz-uoou-2026-08-26-uoou-05841-26-3","path":"/documents/report-04082026-010/77-uoou-05841-26-3-2026-08-26.pdf","sha256":"276b1be00614fcae3987ca15a9293591cdeb297f5031204142fbef1e2dfa56d9","size":26936,"git_blob":"567ec062bcc0178903b72386a549ac9a3893c667"}
]
KEY="archive_restoration_v1"
VALUE={"schema_version":1,"source_commit":SOURCE,"rows":ROWS}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def validate_manifest(m):
    if KEY in m: require(type(m[KEY]["schema_version"]) is int and m[KEY]==VALUE,"restoration exact typed intent")
    return KEY in m
def target_manifest(prior):
    validate_manifest(prior)
    require(KEY not in prior,"already restored")
    return {**copy.deepcopy(prior),KEY:copy.deepcopy(VALUE)}
def verify_transition(prior,next_):
    require(next_==target_manifest(prior),"restoration changes unrelated manifest")
def verify_live_registry(canonical,unified):
    for r in ROWS:
        c=[d for d in canonical["documents"] if d["id"]==r["id"]]
        u=[d for d in unified["documents"] if d["id"]==r["id"]]
        require(len(c)==len(u)==1,"restoration duplicate or missing id")
        require(c[0]["public"]["pdf"]==r["path"][1:] and c[0]["public"]["sha256"]==r["sha256"],"restoration canonical identity")
        require(u[0]["pdf"]==r["path"] and u[0]["sha256"]==u[0]["registry_sha256"]==r["sha256"] and u[0]["integrity"]=="registry_hash_match","restoration unified identity")
        require(sum(d.get("pdf")==r["path"] for d in unified["documents"])==1,"restoration path collision")
def exact_payloads(git_file):
    out={}
    for r in ROWS:
        path=r["path"][1:]
        b=git_file(path,SOURCE,r["git_blob"])
        require(b==git_file("web/"+path,SOURCE,r["git_blob"]),"restoration historic alias differs")
        require(len(b)==r["size"] and hashlib.sha256(b).hexdigest()==r["sha256"] and hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()==r["git_blob"],"restoration historic bytes differ")
        out[r["sha256"]]=b
    return out
def stage(s,payloads,wrangler,output):
    # Reuse the same serialized Publisher's GET-first/content-addressed R2 stage.
    require(set(payloads)=={r["sha256"] for r in ROWS},"restoration extra/missing payload")
    items=[{"canonical":{"id":r["id"],"public":{"sha256":r["sha256"]}},"object_key":"legacy-public-mirror/"+r["sha256"]+".pdf","size":r["size"]} for r in ROWS]
    for r in ROWS:
        b=payloads[r["sha256"]];require(len(b)==r["size"] and hashlib.sha256(b).hexdigest()==r["sha256"],"restoration staged bytes differ")
    return s.stage_objects(items,payloads,wrangler,output)
def install_worker(worker_text,manifest):
    if not validate_manifest(manifest):return worker_text
    anchor="import {mirrors,mergeLegacyMirrors,findMirror,serveLegacyMirror} from './legacy-public-mirror.mjs';"
    branch="  const mirror=findMirror(path);"
    require(worker_text.count(anchor)==worker_text.count(branch)==1,"restoration worker boundary differs")
    return worker_text.replace(anchor,anchor+"\nimport {findRestoration,serveRestoration} from './archive-restoration.mjs';",1).replace(branch,"  const restoration=findRestoration(path);\n  if(restoration)return serveRestoration(request,env,await load(env),restoration);\n"+branch,1)

# Prior actual edge bytes independently observed on both public hosts.
PREDECESSOR={
 ROWS[0]["id"]:{"size":1408481,"head_size":1423438,"sha256":"cbf2694d0b2647c5685f48664286f18e6179198212ebbe69d8ed9012efa5af98"},
 ROWS[1]["id"]:{"size":26936,"head_size":26936,"sha256":"667201111ea373fec028f1002ed716d4679cdd2864abaf267551773eef78f758"}
}
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
ALIAS_PREFIXES=("","/web","/ai-advocate-evidence-lab","/ai-advocate-evidence-lab/web")
def aliases(path):return tuple(prefix+path for prefix in ALIAS_PREFIXES)
def exact_public_readback(read,version,canonical_bytes,unified_bytes,revision,snapshot,*,restored):
    """read(host,path,method,expected_version) uses existing no-redirect/version guard.
    Return proof only after exact public aliases and unchanged registry/snapshot.
    Neither /snapshot nor historical asset upload participates.
    """
    proof=[]
    for host in HOSTS:
        for path,prior in (("/data/documents-2026.json",canonical_bytes),("/api/registry",unified_bytes)):
            b,h=read(host,path,"GET",version);require((hashlib.sha256(b).hexdigest()==prior if isinstance(prior,str) else b==prior),"restoration changed registry bytes")
        release=json.loads(read(host,"/api/release","GET",version)[0])
        require(release.get("version")==version and release.get("runtime_revision")==revision and release.get("runtime_snapshot_sha256")==snapshot,"restoration changed D1 identity")
        for r in ROWS:
            expected=r if restored else PREDECESSOR[r["id"]]
            for alias in aliases(r["path"]):
                for method in ("HEAD","GET"):
                    b,h=read(host,alias,method,version)
                    # The observed old ASSETS HEAD for the KS Brno comparator
                    # reports the baseline size while GET delivers older bytes.
                    # Pin this specific predecessor defect, never accept it forward.
                    header_size=expected.get("head_size",expected["size"]) if method=="HEAD" and not restored else expected["size"]
                    require(h.get("Content-Type","").lower().startswith("application/pdf") and h.get("Content-Length")==str(header_size),"restoration PDF response headers differ")
                    require((method=="HEAD" and b==b"") or (method=="GET" and len(b)==expected["size"] and hashlib.sha256(b).hexdigest()==expected["sha256"]),"restoration PDF bytes differ")
                proof.append({"host":host,"path":alias,"sha256":expected["sha256"],"size":expected["size"]})
    return proof

def validate_staged_receipt(receipt):
    require(receipt.get(KEY)==VALUE and receipt.get("status")=="no_append_delta" and
            all(receipt.get(k)==[] for k in ("added","pending_activation","deferred","r2_readback")),
            "restoration staging is not exclusive")
    proofs=receipt.get("restoration_readback")
    require(isinstance(proofs,list) and len(proofs)==2,"missing restoration R2 proofs")
    require(len({p["id"] for p in proofs})==2,"duplicate restoration R2 proof")
    for row in ROWS:
        matched=[p for p in proofs if p["id"]==row["id"]]
        require(len(matched)==1 and set(matched[0])=={"id","sha256","size","action"} and
                matched[0]["sha256"]==row["sha256"] and matched[0]["size"]==row["size"] and
                matched[0]["action"] in ("uploaded","retained"),"restoration R2 identity differs")
    snapshot=receipt.get("restoration_runtime_snapshot_sha256")
    require(isinstance(snapshot,str) and len(snapshot)==64 and all(ch in "0123456789abcdef" for ch in snapshot),"restoration prior D1 snapshot missing")
    hs=receipt.get("restoration_registry_hashes")
    require(isinstance(hs,dict) and set(hs)=={"/api/registry","/data/documents-2026.json"}
            and all(isinstance(v,str) and len(v)==64 and all(ch in "0123456789abcdef" for ch in v) for v in hs.values()),
            "restoration prior exact registry hash missing")
def verify_staged_objects(sync):
    for row in ROWS:
        require(not sync.r2_read("legacy-public-mirror/"+row["sha256"]+".pdf",
                    expected_identity=(row["sha256"],row["size"])),
                "restoration R2 object absent; same-attempt resume cannot upload")
