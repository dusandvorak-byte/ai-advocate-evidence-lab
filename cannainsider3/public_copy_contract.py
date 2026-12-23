"""One reviewed historical copy label correction and one exact live route alias."""
import hashlib
MARKER = "pr367_public_copy_correction_v1"
VALUE = {'id': 'doc-cz-2026-11-29-selected-os-3104-prelozeni', 'legacy_path': 'documents/2026-11-12/os-3104-prelozeni-original.pdf', 'legacy_sha256': 'e826bbee668ff279608ec29df94c0c7eec540573a18eb84b9cecf19d17a48d9e', 'legacy_bytes': 172628, 'canonical_path': 'documents/2026-11-12/25-os-prostejov-3104-prelozeni-verejna-kopie.pdf', 'canonical_sha256': '44062f740b5d9da88431aea9283175a42381c19b489356339e21e76ad118671b', 'canonical_bytes': 172050, 'ledger_sha256': '059cff490f1d191f37478154d88ec1508b17e17fb4ee10b5cfad4573036e5c62'}
def req(ok, message):
    if not ok: raise ValueError(message)
def validate_manifest(manifest):
    if MARKER not in manifest: return False
    req(manifest[MARKER]==VALUE,"unknown PR367 alias marker")
    return True
def verify_registry(registry):
    rows=[r for r in registry["documents"] if r["id"]==VALUE["id"]]
    req(len(rows)==1,"missing reviewed alias canonical row")
    p=rows[0]["public"]
    req(p["pdf"]==VALUE["canonical_path"] and p["sha256"]==VALUE["canonical_sha256"],"reviewed alias canonical identity differs")
def paths():
    return [prefix+"/"+VALUE["legacy_path"] for prefix in ("","/web","/ai-advocate-evidence-lab","/ai-advocate-evidence-lab/web")]
def verify_live(hosts, version, read, *, successor):
    count=0
    for host in hosts:
        targets=[("/"+VALUE["canonical_path"],"canonical")]
        targets += [(p,"canonical" if successor else "legacy") for p in (paths() if successor else paths()[:1])]
        for path,kind in targets:
            body,headers=read(host,path,version)
            req(len(body)==VALUE[kind+"_bytes"] and hashlib.sha256(body).hexdigest()==VALUE[kind+"_sha256"]
                and headers.get("Content-Type","").split(";")[0].lower()=="application/pdf",
                "reviewed alias public identity differs: "+host+path)
            count+=1
    return count
def install_worker(text,manifest):
    req(validate_manifest(manifest),"alias marker required")
    old="  const r=await handler.fetch(request,env,ctx);"
    req(text.count(old)==1,"immutable alias wrapper anchor differs")
    return 'import {serveReviewedCopyAlias} from "./public-copy-alias.mjs";\n'+text.replace(old,
        "  const r=await serveReviewedCopyAlias(request,env,ctx,handler) ?? await handler.fetch(request,env,ctx);")
