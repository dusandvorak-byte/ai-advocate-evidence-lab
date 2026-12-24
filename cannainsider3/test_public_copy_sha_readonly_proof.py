"""Synthetic protected proof guards and reuse of existing D1 stage/CAS/rollback.
No secrets, provider requests, R2 or production writes.
"""
import copy
import importlib.util
import json
import pathlib
import sqlite3
import sys
import unittest
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"ops/release-pipeline"))
import publisher_public_copy_sha_reconciliation as a
from test_publisher_public_copy_sha_reconciliation import fixture,enc
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
p=load("proof",pathlib.Path(__file__).with_name("public-copy-sha-readonly-proof.py"))
d1=load("d1_runtime",ROOT/"cannainsider3/d1-runtime-state.py")

class Proof(unittest.TestCase):
 def setUp(self):
  ledger,args,records,C,A,S=fixture()
  # 21 sealable pairs plus 463 synthetic unchanged records and 344 non-A10 roles.
  # Keep the original three synthetic A10 roles, no duplicate IDs.
  for i in range(len(C["documents"]),p.CURRENT_DOCUMENT_COUNT):
   key="doc-padding-"+str(i);path="documents/pad/"+str(i)+".pdf";h=a.sha(key.encode())
   C["documents"].append({"id":key,"public":{"pdf":path,"sha256":h}})
   A["documents"].append({"id":key,"pdf":"/"+path,"sha256":h,"registry_sha256":h})
  for i in range(p.CURRENT_SLALOM_COUNT-3):
   doc=C["documents"][22+i]["id"];pub=C["documents"][22+i]["public"]
   S["rows"].append({"id":doc+"--A","document_id":doc,"pdf":pub["pdf"],"pdf_sha256":pub["sha256"]})
  A["counts"]["total"]=p.CURRENT_DOCUMENT_COUNT
  git=json.loads(args["git_registry_raw"]);git["documents"]+=copy.deepcopy(C["documents"][22:])
  # Synthetic source manifest proof: 15 manifests, exact two supplement-only records.
  manifest_rows={};aggregate=[];missing=set(r["id"] for r in records[:2])
  for i,r in enumerate(records):
   key=r["id"];source="project-memory/documents-2026-supplement-synthetic-"+str(i%15)+".json"
   for collection in (C["documents"],git["documents"]):
    next(x for x in collection if x["id"]==key)["public"]["source_manifest"]=source
   original=copy.deepcopy(next(x for x in C["documents"] if x["id"]==key))
   original["public"]["sha256"]=None if key in missing else a.sha(("source-"+key).encode())
   manifest_rows.setdefault(source,[]).append(original)
   if key not in missing:aggregate.append(original)
  self.source_files={k:enc({"documents":v}) for k,v in manifest_rows.items()}
  self.source_files["project-memory/documents-2026.json"]=enc({"documents":aggregate})
  self.source_files[p.REDACTION_MANIFEST]=enc({"documents":[]})
  self.C=C;self.A=A;self.S=S;self.git=enc(git);self.ledger=ledger
  cr,ar,sr=enc(C),enc(A),enc(S);version=args["context"]["worker_version"];revision=args["context"]["revision"];snap=a.sha(cr+b"\0"+sr)
  rel=enc({"version":version,"runtime_revision":revision,"runtime_snapshot_sha256":snap,"scope":"d1-authoritative"})
  prior=enc({"status":"live_readback_verified","target_sha":revision,"runtime_version":version,"runtime_module_sha256":"a"*64,"hosts":[{"host":h,"registry_count":p.CURRENT_DOCUMENT_COUNT} for h in p.HOSTS]})
  self.pin=patch.multiple(p,REVIEW_SHA=a.sha(ledger),PRIOR_RECEIPT_SHA=a.sha(prior),PRIOR_REV=revision,PRIOR_VERSION=version,PRIOR_SNAPSHOT=snap,CANONICAL_SHA=a.sha(cr),API_SHA=a.sha(ar),SLALOM_SHA=a.sha(sr),SOURCE_REGISTRY_SHA=a.sha(self.source_files["project-memory/documents-2026.json"]),MISSING_FROM_AGGREGATE=frozenset(missing),CURRENT_GIT_REGISTRY_SHA=a.sha(self.git));self.pin.start();self.addCleanup(self.pin.stop)
  self.current={"revision":revision,"snapshot_sha256":snap,"document_count":p.CURRENT_DOCUMENT_COUNT,"canonical_json":cr.decode(),"slalom_json":sr.decode()}
  self.responses={h:{"/api/release":rel,"/api/registry":ar,"/data/documents-2026.json":cr,"/data/justice-slalom.json":sr} for h in p.HOSTS}
  self.trees={p.FROZEN:{},p.BASELINE:{},revision:{"data/documents-2026.json":self.git,"web/data/documents-2026.json":self.git}}
  for r in records:
   key=r["id"];path=r["path"];old=args["old_git"][key][2];new=args["new_git"][key][2]
   self.trees[p.FROZEN][path]=old
   for ref in (p.BASELINE,revision):
    self.trees[ref][path]=self.trees[ref]["web/"+path]=new
   for h in p.HOSTS:self.responses[h]["/"+path]=new
  self.bad_step=False;self.bad_history_note=False;self.bad_history_artifact=False;self.active_value=version;self.guards=0;self.proof_prior=prior
  def guard():self.guards+=1
  def api(path):
   runs={p.AUDIT:(p.AUDIT_SOURCE,("Reverify canonical PDF provenance on exact staged tree","Upload prepared public tree and hardening report")),
        p.TRANSPORT:(p.OLD_AUTH,("Stáhnout a kryptograficky svázat auditovaný release tree","Publikovat ověřené soubory do jediné větve gh-pages","Ověřit mezikrok GitHub Pages po přenosu")),
        p.OLD_READBACK:(p.OLD_AUTH,("Verify exact new and repaired PDFs on the authoritative production domain",))}
   if path=="commits/"+p.OLD_AUTH:return {"sha":p.OLD_AUTH,"parents":[{"sha":p.AUDIT_SOURCE}],"files":[{"filename":".release/evidence-lab-publication-authorization.json"}]}
   rid=int(path.split("/")[2]);head,steps=runs[rid]
   if '/artifacts' in path:return {"artifacts":[{"id":p.OLD_READBACK_ARTIFACT,"name":"cannainsider-production-receipt","digest":"sha256:"+("f"*64 if self.bad_history_artifact else p.OLD_READBACK_ARTIFACT_SHA)}]}
   if path.endswith('/jobs'):return {"jobs":[{"conclusion":"success","steps":[{"name":step,"conclusion":"failure" if self.bad_step else "success"} for step in steps]}]}
   return {"id":rid,"head_sha":head,"head_branch":"main","conclusion":"success","head_repository":{"full_name":p.REPO}}
  def raw(path,ref):
   if path==".source-commit":return (p.AUDIT_SOURCE+"\n").encode()
   if ref==p.AUDIT_SOURCE:return self.source_files[path]
   return enc({"authorized":True,"authorized_target_sha":p.AUDIT_SOURCE,"authorization_scope":"publish-evidence-lab-gh-pages",
               "note":"different" if self.bad_history_note else "No other document or archive repair authorized"})
  self.kw={"ledger_raw":ledger,"prior_receipt_raw":prior,"guard":guard,"active":lambda:self.active_value,"latest":lambda:version,
          "details":lambda v:{}, "verify_module":lambda x,v,h:h,"query":lambda:[copy.deepcopy(self.current)],
          "public":lambda h,k,v:(self.responses[h][k],{"X-CannaInsider-Version":v}),"tree":lambda ref:self.trees[ref],
          "blob":lambda k,t:t[k],"api":api,"raw":raw,"parallel":lambda f,items:[f(i) for i in items]}
 def capture(self):return p.capture(**self.kw)
 def reject(self,fn):
  fn()
  with self.assertRaises((ValueError,TypeError,KeyError)):self.capture()
 def test_success_only_readonly_evidence_not_privacy_receipt(self):
  proof=self.capture()
  self.assertEqual(len(proof["records"]),21);self.assertEqual(sum(len(x["affected_slalom_rows"]) for x in proof["records"]),3)
  self.assertFalse(proof["production_authority"]);self.assertFalse(proof["private_policy_provenance_receipt_issued"])
  self.assertFalse(proof["history"]["historical_authorization_covers_this_repair"])
  self.assertEqual(proof["r2_writes"],0);self.assertEqual(proof["pdf_writes"],0)
  self.assertTrue(all(x["private_policy_provenance_re_attestation"]=="PENDING" for x in proof["records"]))
  self.assertNotIn("canonical_json",proof)
  self.assertEqual(len({x["source_proof"]["source_manifest_path"] for x in proof["records"]}),15)
  self.assertEqual(sum(not x["source_proof"]["source_aggregate_row_present"] for x in proof["records"]),2)
 def test_ledger_tamper(self):self.reject(lambda:self.kw.update(ledger_raw=self.ledger+b" "))
 def test_wrong_prior_receipt(self):self.reject(lambda:self.kw.update(prior_receipt_raw=self.proof_prior+b" "))
 def test_failed_historical_step(self):self.reject(lambda:setattr(self,"bad_step",True))
 def test_scope_exclusion_missing(self):self.reject(lambda:setattr(self,"bad_history_note",True))
 def test_historical_readback_artifact_wrong(self):self.reject(lambda:setattr(self,"bad_history_artifact",True))
 def test_inactive_worker(self):self.reject(lambda:setattr(self,"active_value","wrong"))
 def test_raw_D1_snapshot_tamper(self):self.reject(lambda:self.current.update(canonical_json=self.current["canonical_json"]+" "))
 def test_public_host_mismatch(self):self.reject(lambda:self.responses[p.HOSTS[1]].update({"/api/registry":b"tamper"}))
 def test_actual_pdf_wrong(self):self.reject(lambda:self.responses[p.HOSTS[1]].update({"/documents/synthetic/0.pdf":b"%PDF-wrong"}))
 def test_frozen_git_wrong(self):self.reject(lambda:self.trees[p.FROZEN].update({"documents/synthetic/0.pdf":b"%PDF-wrong"}))
 def test_source_aggregate_tamper(self):self.reject(lambda:self.source_files.update({"project-memory/documents-2026.json":b"tamper"}))
 def test_source_manifest_original_tamper(self):
  key=next(k for k in self.source_files if "supplement" in k)
  data=json.loads(self.source_files[key]);data["documents"][0]["public"]["source_original_sha256"]="f"*64
  self.reject(lambda:self.source_files.update({key:enc(data)}))
 def test_source_manifest_row_missing(self):
  key=next(k for k in self.source_files if "supplement" in k)
  data=json.loads(self.source_files[key]);data["documents"].pop()
  self.reject(lambda:self.source_files.update({key:enc(data)}))
 def test_git_alias_wrong(self):self.reject(lambda:self.trees[p.BASELINE].update({"web/documents/synthetic/0.pdf":b"%PDF-wrong"}))

class StageReuse(unittest.TestCase):
 def setup_db(self):
  self.db=sqlite3.connect(":memory:")
  self.db.executescript("""CREATE TABLE runtime_release(revision TEXT PRIMARY KEY,authorization_sha TEXT,manifest_sha256 TEXT,snapshot_sha256 TEXT,canonical_json TEXT,slalom_json TEXT,document_count INTEGER);
 CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT);
 CREATE TABLE runtime_snapshot_chunks(revision TEXT,component TEXT,ordinal INTEGER,payload TEXT,PRIMARY KEY(revision,component,ordinal));""")
  ledger,args,records,C,A,S=fixture()
  with patch.object(a,"REVIEW_SHA",a.sha(ledger)):plan=a.plan(ledger,**args)
  c,s=enc(C),enc(S);nc,ns=enc(plan["canonical"]),enc(plan["slalom"])
  prior={"revision":"1"*40,"authorization_sha":"2"*40,"manifest_sha256":"3"*64,"snapshot_sha256":d1.digest(c,s),"document_count":len(C["documents"])}
  target={"revision":"4"*40,"authorization_sha":"5"*40,"manifest_sha256":"6"*64,"snapshot_sha256":d1.digest(nc,ns),"document_count":len(C["documents"])}
  self.db.execute("INSERT INTO runtime_release VALUES(?,?,?,?,?,?,?)",(*[prior[k] for k in ("revision","authorization_sha","manifest_sha256","snapshot_sha256")],c.decode(),s.decode(),prior["document_count"]))
  self.db.execute("INSERT INTO runtime_pointer VALUES(1,?)",(prior["revision"],))
  sql,snap=d1.recipient_stage_sql({"canonical":nc,"slalom":ns},target["revision"],target["authorization_sha"],target["manifest_sha256"],prior["revision"],prior["snapshot_sha256"],target["document_count"])
  self.assertEqual(snap,target["snapshot_sha256"]);self.assertEqual(plan["r2_write_count"],0)
  self.prior,self.target,self.sql,self.nc,self.ns=prior,target,sql,nc,ns
 def pointer(self):return self.db.execute("SELECT revision FROM runtime_pointer WHERE singleton=1").fetchone()[0]
 def test_stage_immutable_inactive_and_bytes(self):
  self.setup_db();self.db.executescript(self.sql);self.assertEqual(self.pointer(),self.prior["revision"])
  c,s=self.db.execute("SELECT canonical_json,slalom_json FROM runtime_release WHERE revision=?",(self.target["revision"],)).fetchone()
  self.assertEqual(c.encode(),self.nc);self.assertEqual(s.encode(),self.ns)
  self.db.executescript(self.sql);self.assertEqual(self.db.execute("SELECT COUNT(*) FROM runtime_release").fetchone()[0],2)
 def test_CAS_and_rollback_exact_same_existing_primitive(self):
  self.setup_db();self.db.executescript(self.sql)
  self.db.execute(d1.recipient_pointer_sql(self.prior,self.target));self.assertEqual(self.pointer(),self.target["revision"])
  self.db.execute(d1.recipient_pointer_sql(self.prior,self.target,rollback=True));self.assertEqual(self.pointer(),self.prior["revision"])
 def test_stale_stage_does_not_insert(self):
  self.setup_db();self.db.execute("UPDATE runtime_pointer SET revision='other'");self.db.executescript(self.sql)
  self.assertIsNone(self.db.execute("SELECT revision FROM runtime_release WHERE revision=?",(self.target["revision"],)).fetchone())
 def test_bad_target_hash_CAS_does_not_switch(self):
  self.setup_db();self.db.executescript(self.sql);self.db.execute("UPDATE runtime_release SET snapshot_sha256=? WHERE revision=?",("f"*64,self.target["revision"]))
  self.db.execute(d1.recipient_pointer_sql(self.prior,self.target));self.assertEqual(self.pointer(),self.prior["revision"])
 def test_rollback_does_not_switch_wrong_current(self):
  self.setup_db();self.db.executescript(self.sql)
  self.db.execute(d1.recipient_pointer_sql(self.prior,self.target,rollback=True));self.assertEqual(self.pointer(),self.prior["revision"])
if __name__=="__main__":unittest.main(verbosity=2)
