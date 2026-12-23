"""Exact restoration admission and carry-forward; no mutation/network."""
import copy,hashlib,importlib.util,json,unittest
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).parent
def mod(name,path):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
r=mod("restoration",HERE/"restoration_contract.py")
s=mod("sync",HERE/"sync-public-mirrors.py")
a=mod("activate",HERE/"activate-public-mirror.py")
c=s.capsule_contract
def raw(cap):return json.dumps(cap,separators=(",",":")).encode()
def authorization(cap):
 return raw({"schema_version":1,"authorization_scope":c.SCOPE,"authorized":True,"authorized_target_sha":cap["source_sha"],"capsule_sha256":hashlib.sha256(raw(cap)).hexdigest()})
class Typed(unittest.TestCase):
 def setUp(self):
  self.cap={"schema_version":1,"source_sha":"a"*40,"prior_release_sha":"b"*40,"prior_worker_version":"12345678-1234-1234-1234-123456789abc","documents":[],r.KEY:copy.deepcopy(r.VALUE)}
 def test_exclusive_capsule(self):
  self.assertEqual(c.verify_capsule(raw(self.cap),authorization(self.cap)),self.cap)
  with self.assertRaises(ValueError):c.verify_append(self.cap,{"documents":[]},{"documents":[]})
  for v in ("path","sha256","size","git_blob"):
   bad=copy.deepcopy(self.cap);bad[r.KEY]["rows"][0][v]="malicious"
   with self.assertRaises(ValueError):c.verify_capsule(raw(bad),authorization(bad))
  bad=copy.deepcopy(self.cap);bad["documents"]=[{"id":"doc-unrelated"}]
  with self.assertRaises(ValueError):c.verify_capsule(raw(bad),authorization(bad))
  bad=copy.deepcopy(self.cap);bad["web_assets"]={}
  with self.assertRaises(ValueError):c.verify_capsule(raw(bad),authorization(bad))
 def test_default_deny_and_exact_main(self):
  head="c"*40
  def get(path):
   if path=="git/commits/"+head:return {"parents":[{"sha":self.cap["source_sha"]}]}
   if path=="compare/"+self.cap["source_sha"]+"..."+head:return {"status":"ahead","total_commits":1,"files":[{"filename":s.AUTH_PATH,"status":"modified"},{"filename":s.CAPSULE_PATH,"status":"modified"}]}
   self.fail("unexpected provider read "+path)
  with patch.object(s,"branch",return_value=head),patch.object(s,"raw",side_effect=lambda p,h:authorization(self.cap) if p==s.AUTH_PATH else raw(self.cap)),patch.object(s,"api",side_effect=get):
   with self.assertRaises(ValueError):s.direct_authorization(head,raw(self.cap))
   self.assertEqual(s.direct_authorization(head,raw(self.cap),archive_restoration_plan=True)[0],self.cap)
  with patch.object(s,"branch",return_value=head),patch.object(s,"raw",side_effect=lambda p,h:authorization(self.cap) if p==s.AUTH_PATH else raw(self.cap)),patch.object(s,"api",return_value={"parents":[{"sha":"d"*40}]}):
   with self.assertRaises(ValueError):s.direct_authorization(head,raw(self.cap),archive_restoration_plan=True)
 def test_ordinary_manifest_carry_forward(self):
  canonical={"documents":[{"id":x["id"],"public":{"pdf":x["path"][1:],"sha256":x["sha256"]}} for x in r.ROWS]}
  unified={"documents":[{"id":x["id"],"pdf":x["path"],"sha256":x["sha256"],"registry_sha256":x["sha256"],"integrity":"registry_hash_match"} for x in r.ROWS]}
  m=r.target_manifest({"documents":[]})
  result=s.plan(canonical,canonical,m,{"archive_pdf_paths":[]},canonical,unified,"a"*40,"b"*40,1)
  self.assertEqual(result[0],m)
  broken=copy.deepcopy(m);broken[r.KEY]["rows"][1]["sha256"]="0"*64
  with self.assertRaises(ValueError):s.plan(canonical,canonical,broken,{"archive_pdf_paths":[]},canonical,unified,"a"*40,"b"*40,1)
 def staged(self):
  return {"status":"no_append_delta","added":[],"pending_activation":[],"deferred":[],"r2_readback":[],r.KEY:r.VALUE,
          "restoration_readback":[{"id":x["id"],"sha256":x["sha256"],"size":x["size"],"action":"retained"} for x in r.ROWS],
          "restoration_registry_hashes":{"/data/documents-2026.json":"a"*64,"/api/registry":"b"*64},
          "restoration_runtime_snapshot_sha256":"c"*64}
 def test_activate_select_and_resume_exact(self):
  c0={"documents":[{"id":x["id"],"public":{"pdf":x["path"][1:],"sha256":x["sha256"]}} for x in r.ROWS]}
  u0={"documents":[{"id":x["id"],"pdf":x["path"],"sha256":x["sha256"],"registry_sha256":x["sha256"],"integrity":"registry_hash_match"} for x in r.ROWS]}
  prior={"documents":[]};nxt=r.target_manifest(prior);rc=self.staged()
  self.assertEqual(a.select_append(prior,nxt,rc,c0,c0,u0,web_only=True,restoring=True),[])
  with self.assertRaises(ValueError):a.select_append(prior,nxt,rc,c0,c0,u0,web_only=True)
  attempt={"target_sha":self.cap["prior_release_sha"],"prior_version":self.cap["prior_worker_version"]}
  proof=a.web_resume_record(self.cap,attempt,rc,"nothing_new",[],{})
  self.assertEqual(proof["restoration_readback"],rc["restoration_readback"])
  for key in ["sha256","size","id","action"]:
   bad=copy.deepcopy(rc);bad["restoration_readback"][0][key]="malicious"
   with self.assertRaises(ValueError):a.select_append(prior,nxt,bad,c0,c0,u0,web_only=True,restoring=True)
  bad=copy.deepcopy(rc);bad["restoration_runtime_snapshot_sha256"]="wrong"
  with self.assertRaises(ValueError):a.web_resume_record(self.cap,attempt,bad,"nothing_new",[],{})
 def test_same_attempt_r2_read_only(self):
  from types import SimpleNamespace
  calls=[]
  def read(key,*,expected_identity):
   calls.append((key,expected_identity));return False
  r.verify_staged_objects(SimpleNamespace(r2_read=read))
  self.assertEqual(calls,[("legacy-public-mirror/"+x["sha256"]+".pdf",(x["sha256"],x["size"])) for x in r.ROWS])
  with self.assertRaises(ValueError):r.verify_staged_objects(SimpleNamespace(r2_read=lambda *a,**k:True))
 def test_final_receipt_proof(self):
  m=raw(r.target_manifest({"documents":[]}))
  out={r.KEY:r.VALUE,"manifest_sha256":hashlib.sha256(m).hexdigest(),
       "changed_documents":0,"downloaded_pdfs":0,"restored_pdf_count":2,"restored_alias_count":16,"restoration_r2_writes":0,"target_sha":"a"*40,"runtime_revision":"a"*40,"runtime_snapshot_sha256":"c"*64,
       "restoration_readback":self.staged()["restoration_readback"],
       "restoration_verified":[{"host":h,"path":alias,"sha256":row["sha256"],"size":row["size"]} for h in s.HOSTS for row in r.ROWS for alias in r.aliases(row["path"])]}
  s.validate_restoration_final_receipt(out,m)
  bad=copy.deepcopy(out);bad["restoration_verified"].pop()
  with self.assertRaises(ValueError):s.validate_restoration_final_receipt(bad,m)
  bad=copy.deepcopy(out);bad["runtime_revision"]="d"*40
  with self.assertRaises(ValueError):s.validate_restoration_final_receipt(bad,m)
 def test_protected_operation_and_readonly_reconciliation(self):
  import os
  env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main",
       "GITHUB_REPOSITORY":s.REPO,"GITHUB_SHA":"c"*40,"PUBLISH_OPERATION":"archive_restore"}
  with patch.dict(os.environ,env,clear=True):
   s.archive_restoration_protected("c"*40)
   with self.assertRaises(ValueError):s.archive_restoration_protected("d"*40)
  with patch.dict(os.environ,{**env,"PUBLISH_OPERATION":"publish"},clear=True):
   with self.assertRaises(ValueError):s.archive_restoration_protected("c"*40)
  target="a"*40;snapshot="b"*64;new="new"
  queries=[]
  def query(sql):
   queries.append(sql);self.assertEqual(sql,a.WEB_ACTIVATION_POINTER_SQL)
   return [{"revision":target,"snapshot_sha256":snapshot}]
  proof={"status":"live_readback_verified","runtime_version":new,"target_sha":target,
         "runtime_snapshot_sha256":snapshot,"archive_restoration_v1":r.VALUE}
  self.assertEqual(a.reconcile_archive_restoration_active(query,lambda:new,lambda:new,lambda:None,lambda _:proof,target,new,snapshot),proof)
  self.assertEqual(len(queries),2)
  with self.assertRaises(ValueError):a.reconcile_archive_restoration_active(query,lambda:new,lambda:"foreign",lambda:None,lambda _:proof,target,new,snapshot)
 def test_exact_alias_rollback_activation(self):
  canon=b"canonical";unified=b"registry";snap="b"*64;rev="a"*40
  rows=copy.deepcopy(r.ROWS);old={};new={}
  for n,x in enumerate(rows):
   b=("new"+str(n)).encode();prior=("old"+str(n)).encode()
   x["size"]=len(b);x["sha256"]=hashlib.sha256(b).hexdigest();new[x["path"]]=b
   old[x["id"]]={"size":len(prior),"head_size":len(prior)+1 if n==0 else len(prior),"sha256":hashlib.sha256(prior).hexdigest()};new["old"+x["path"]]=prior
  state=["old"];switches=[];paths=[]
  def read(host,path,method,ver):
   paths.append(path)
   if path=="/data/documents-2026.json":return canon,{}
   if path=="/api/registry":return unified,{}
   if path=="/api/release":return json.dumps({"version":ver,"runtime_revision":rev,"runtime_snapshot_sha256":snap}).encode(),{}
   b=new[("old" if ver=="old" else "")+path.removeprefix("/ai-advocate-evidence-lab").removeprefix("/web")]
   # New deployment serves a valid header but one corrupt GET; rollback exact previous.
   if ver=="new" and host==r.HOSTS[1] and path==rows[1]["path"] and method=="GET":b=b"x"+b[1:]
   return b if method=="GET" else b"",{"Content-Type":"application/pdf","Content-Length":str(len(b)+(1 if ver=="old" and method=="HEAD" and path.endswith(rows[0]["path"]) else 0))}
  def deploy(v):switches.append(v);state[0]=v
  with patch.object(r,"ROWS",rows),patch.object(r,"PREDECESSOR",old):
   verify=lambda ver,restored:r.exact_public_readback(read,ver,hashlib.sha256(canon).hexdigest(),hashlib.sha256(unified).hexdigest(),rev,snap,restored=restored)
   self.assertEqual(len(verify("old",False)),16)
   with self.assertRaises(ValueError):
    a.activate_transaction(lambda:state[0],deploy,lambda v:verify(v,True),lambda v:verify(v,False),lambda:None,"old","new",wait=lambda t:None)
   self.assertEqual(state[0],"old");self.assertEqual(switches,["new","old"])
   self.assertFalse(any(path.startswith("/snapshot/") for path in paths))
 def test_stage_reuses_existing_writer_exactly(self):
  from types import SimpleNamespace
  rows=copy.deepcopy(r.ROWS);payloads={}
  for n,row in enumerate(rows):
   blob=("synthetic approved "+str(n)).encode()
   row["sha256"]=hashlib.sha256(blob).hexdigest();row["size"]=len(blob);payloads[row["sha256"]]=blob
  calls=[]
  def writer(items,blobs,wrangler,output):
   calls.append((items,blobs,wrangler,output))
   return [{"id":x["canonical"]["id"],"sha256":x["canonical"]["public"]["sha256"],"size":x["size"],"action":"retained"} for x in items]
  sync=SimpleNamespace(stage_objects=writer)
  with patch.object(r,"ROWS",rows):
   proofs=r.stage(sync,payloads,"existing-wrangler","existing-output");self.assertEqual(len(proofs),2)
   self.assertEqual(len(calls),1);self.assertEqual(calls[0][1],payloads)
   self.assertEqual([x["object_key"] for x in calls[0][0]],["legacy-public-mirror/"+x["sha256"]+".pdf" for x in rows])
   with self.assertRaises(ValueError):r.stage(sync,{**payloads,"foreign":b"x"},"existing-wrangler","existing-output")
   bad=dict(payloads);bad[rows[0]["sha256"]]=b"wrong"
   with self.assertRaises(ValueError):r.stage(sync,bad,"existing-wrangler","existing-output")
   self.assertEqual(len(calls),1)
 def test_cli_mandatory_plan_before_any_tag(self):
  import contextlib,io,os,sys
  head="c"*40;target=self.cap["prior_release_sha"];version=self.cap["prior_worker_version"]
  receipt={"target_sha":target,"runtime_version":version}
  checked={"status":"archive_restoration_plan_verified","target_sha":target,"runtime_version":version,
           "prior_receipt_run":7,"capsule_sha256":hashlib.sha256(raw(self.cap)).hexdigest()}
  env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_dispatch","GITHUB_REF":"refs/heads/main",
       "GITHUB_REPOSITORY":s.REPO,"GITHUB_SHA":head,"PUBLISH_OPERATION":"archive_restore"}
  calls=[]
  def cli(mode):
   argv=["sync","--direct-capsule",mode,"--capsule","unused","--authorization-ref",head,"--receipt-run","7"]
   with patch.object(sys,"argv",argv),patch.object(Path,"read_bytes",return_value=raw(self.cap)),contextlib.redirect_stdout(io.StringIO()) as out:
    s.main()
    return json.loads(out.getvalue())
  def write(path,payload):
   calls.append(("tag",path));return {"ref":s.direct_ref(head),"object":{"sha":target}}
  def planner(*args):
   calls.append(("plan",args[2]));return checked,b"candidate",{}
  with patch.dict(os.environ,env,clear=True),patch.object(s,"direct_archive_restoration_plan",side_effect=planner),patch.object(s,"direct_inputs",return_value=(self.cap,7,receipt,"web_only",{}, {},{},{})),patch.object(s,"branch",return_value=head),patch.object(s,"live_registry",return_value=(version,{},{})),patch.object(s,"direct_revision",return_value=None),patch.object(s,"direct_guard"),patch.object(s,"write_api",side_effect=write):
   self.assertEqual(cli("--plan-revision")["restoration_plan"],checked)
   self.assertEqual(cli("--create-revision")["restoration_plan"],checked)
   self.assertEqual(calls,[("plan",7),("plan",7),("tag","git/refs")])
  with patch.dict(os.environ,env,clear=True),patch.object(s,"direct_archive_restoration_plan",side_effect=ValueError("historic blob mismatch")),patch.object(s,"direct_inputs") as inputs,patch.object(s,"write_api") as writer:
   with self.assertRaises(ValueError):cli("--create-revision")
   inputs.assert_not_called();writer.assert_not_called()
 def test_head_known_peer_only(self):
  from types import SimpleNamespace
  host=r.HOSTS[0];path=r.aliases(r.ROWS[0]["path"])[-1]
  class Response:
   def __init__(self,status,version,url):self.status=status;self.headers={"X-CannaInsider-Version":version};self.url=url
   def __enter__(self):return self
   def __exit__(self,*args):pass
   def geturl(self):return self.url
   def read(self):return b""
  for status,version,url,error in [(200,"old",host+path,a.RecipientPropagationPending),(200,"foreign",host+path,ValueError),(200,None,host+path,ValueError),(503,"old",host+path,ValueError),(200,"old",host+"/foreign",ValueError),(200,"new",host+path,None)]:
   resp=Response(status,version,url)
   with patch.object(a.urllib.request,"build_opener",return_value=SimpleNamespace(open=lambda *args,**kw:resp)):
    if error:
     with self.assertRaises(error) as got:a.restoration_http_read(host,path,"HEAD","new",peer="old")
     self.assertIs(type(got.exception),error)
    else:self.assertEqual(a.restoration_http_read(host,path,"HEAD","new",peer="old")[0],b"")
 def test_plain_recover_missing_new_object_rolls_back_no_sql_or_put(self):
  old="12345678-1234-1234-1234-123456789abc";new="22345678-1234-1234-1234-123456789abc"
  target="a"*40;snap="b"*64
  for initial,missing,expected in [(old,True,"previous_version_verified"),(new,True,"deployment_failed_rolled_back"),(new,False,"published")]:
   calls=[];state=[initial]
   def query(sql):
    self.assertEqual(sql,a.WEB_ACTIVATION_POINTER_SQL);calls.append("select");return [{"revision":target,"snapshot_sha256":snap}]
   def check():
    calls.append("r2-get")
    if missing:raise ValueError("missing")
   def deploy(v):
    self.assertEqual(v,old);calls.append("rollback");state[0]=v
   def read(v):calls.append("read-new");return True
   def rollback(v):calls.append("read-old");return True
   fresh,prior=a.archive_restoration_recovery_callbacks(query,lambda:state[0],lambda:new,lambda:None,target,new,snap,check,read,rollback)
   self.assertEqual(c.reconcile_interrupted(old,new,lambda:state[0],fresh,deploy,prior),expected)
   self.assertEqual("r2-get" in calls,initial==new)
   self.assertEqual("rollback" in calls,initial==new and missing)
   self.assertGreaterEqual(calls.count("select"),2)
   self.assertFalse(any("put" in x or "update" in x for x in calls))
 def test_exact_cloud_only_bootstrap_rejects_mixed_and_changed_paths(self):
  import ast,re
  root=HERE.parent
  source=(root/"scripts/routine_publication.py").read_text()
  wanted={"ARCHIVE_RESTORE_BOOTSTRAP_BASE","ARCHIVE_RESTORE_BOOTSTRAP_DELTA","ARCHIVE_RESTORE_BOOTSTRAP_PATHS","exact_archive_restore_bootstrap"}
  selected=[]
  for node in ast.parse(source).body:
   name=node.name if isinstance(node,ast.FunctionDef) else node.targets[0].id if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) else None
   if name in wanted:selected.append(node)
  ns={"SHA":re.compile("[a-f0-9]{40}"),"re":re,"hashlib":hashlib,"json":json}
  exec(compile(ast.Module(body=selected,type_ignores=[]),"routine_publication.py","exec"),ns)
  base=ns["ARCHIVE_RESTORE_BOOTSTRAP_BASE"];head="d"*40;paths=ns["ARCHIVE_RESTORE_BOOTSTRAP_PATHS"]
  # This is a behavioral fixture, not a reconstruction of the one-shot
  # deployed bootstrap. Later approved commits necessarily change its bytes.
  payloads={path:(root/path).read_bytes() for path in paths}
  digest_rows=[]
  for path,payload in sorted(payloads.items()):
   if path=="scripts/routine_publication.py":
    payload,n=re.subn(rb'(?m)^ARCHIVE_RESTORE_BOOTSTRAP_DELTA = "[0-9a-f]{64}"$',
                       b'ARCHIVE_RESTORE_BOOTSTRAP_DELTA = "'+b'0'*64+b'"',payload)
    self.assertEqual(n,1)
   digest_rows.append([path,hashlib.sha256(payload).hexdigest()])
  ns["ARCHIVE_RESTORE_BOOTSTRAP_DELTA"]=hashlib.sha256(json.dumps(digest_rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
  changes=[("A" if path in ("cannainsider3/archive-restoration.mjs","cannainsider3/restoration_contract.py","cannainsider3/test_archive_restoration.py") else "M",path) for path in paths]
  def git(*args):
   if args==("rev-parse",head+"^1"):return (base+"\n").encode()
   if args[:2]==("ls-tree",head):return ("100644 blob "+"c"*40+"\t"+args[-1]+"\n").encode()
   if args[0]=="show":return payloads[args[1].split(":",1)[1]]
   self.fail("unexpected git operation")
  ns["git"]=git;check=ns["exact_archive_restore_bootstrap"]
  self.assertTrue(check(base,head,changes))
  self.assertFalse(check(base,head,changes+[("M","web/other.pdf")]))
  self.assertFalse(check("a"*40,head,changes))
  self.assertFalse(check(base,head,changes[:-1]))
  payloads[paths[1]]+=b"tamper"
  self.assertFalse(check(base,head,changes))
 def test_exact_authorization_routing_no_source_or_other_path(self):
  import ast,re,subprocess
  root=HERE.parent
  source=(root/"scripts/routine_publication.py").read_text()
  wanted={"PUBLISHER_AUTH","PUBLISHER_CAPSULE","PUBLISHER_SOURCE","archive_restore_authorization_delta","verified_publisher_handoff","cloud_only_push"}
  selected=[]
  for node in ast.parse(source).body:
   name=node.name if isinstance(node,ast.FunctionDef) else node.targets[0].id if isinstance(node,ast.Assign) and isinstance(node.targets[0],ast.Name) else None
   if name in wanted:selected.append(node)
  ns={"SHA":re.compile("[a-f0-9]{40}"),"re":re,"hashlib":hashlib,"json":json,"subprocess":subprocess,
      "ROOT":root,"import_at":lambda *args:c,"require":c.require,
      "exact_archive_restore_bootstrap":lambda *args:False,"CLOUD_ONLY_CODE":set()}
  exec(compile(ast.Module(body=selected,type_ignores=[]),"routine_publication.py","exec"),ns)
  base=self.cap["source_sha"];head="d"*40;paths=[ns["PUBLISHER_AUTH"],ns["PUBLISHER_CAPSULE"]]
  payloads={paths[0]:authorization(self.cap),paths[1]:raw(self.cap)}
  changes=[("M",x) for x in paths];parents=[head,base];modes={x:"100644" for x in paths}
  def tree(p,b,mode):
   return (mode+" blob "+hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()+"\t"+p+"\n").encode()
  def git(*args):
   if args==("rev-parse","HEAD"):return (head+"\n").encode()
   if args==("merge-base","--is-ancestor",base,head):return b""
   if args==("rev-list","--parents","-n","1",head):return (" ".join(parents)+"\n").encode()
   if args[:2]==("rev-list","--reverse"):return (head+"\n").encode()
   if args[:2]==("ls-tree",base):return tree(args[-1],b"prior","100644")
   if args[:2]==("ls-tree",head):return tree(args[-1],payloads[args[-1]],modes[args[-1]])
   if args[0]=="show" and args[1].startswith(head+":"):return payloads[args[1].split(":",1)[1]]
   self.fail("unexpected read including any PDF source "+repr(args))
  ns["git"]=git;ns["changes_between"]=lambda *args:changes
  check=ns["archive_restore_authorization_delta"];cloud=ns["cloud_only_push"];verified=ns["verified_publisher_handoff"]
  self.assertTrue(check(base,head,changes))
  self.assertTrue(cloud(base,head))
  self.assertEqual(verified(base,head,changes),frozenset(paths))
  modes[paths[1]]="120000";self.assertFalse(cloud(base,head));modes[paths[1]]="100644"
  parents.append("f"*40);self.assertFalse(cloud(base,head));parents.pop()
  changes.append(("M","web/other.pdf"));self.assertFalse(cloud(base,head));changes.pop()
  changes.pop();self.assertFalse(cloud(base,head));changes.append(("M",paths[1]))
  for bad in (dict(self.cap,source_sha="f"*40),dict(self.cap,documents=[{"id":"other"}]),dict(self.cap,archive_restoration_v1={}),dict(self.cap,web_assets={})):
   payloads.update({paths[0]:authorization(bad),paths[1]:raw(bad)})
   self.assertFalse(cloud(base,head))
  payloads.update({paths[0]:authorization(self.cap),paths[1]:raw(self.cap)+b" "})
  self.assertFalse(cloud(base,head))
 def test_exact_worker_install_boundary(self):
  prior={"documents":[]}
  text="import {mirrors,mergeLegacyMirrors,findMirror,serveLegacyMirror} from './legacy-public-mirror.mjs';\n  const mirror=findMirror(path);"
  self.assertEqual(r.install_worker(text,prior),text)
  candidate=r.install_worker(text,r.target_manifest(prior))
  self.assertIn("serveRestoration(request,env,await load(env),restoration)",candidate)
  self.assertEqual(candidate.count("const restoration=findRestoration(path);"),1)
  with self.assertRaises(ValueError):r.install_worker(text.replace("mirrors,","availableMirrors,"),r.target_manifest(prior))
  with self.assertRaises(ValueError):r.install_worker(text+"\n  const mirror=findMirror(path);",r.target_manifest(prior))
if __name__=="__main__":unittest.main()
