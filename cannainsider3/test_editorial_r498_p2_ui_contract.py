"""Pure test cases for exact P2 read-only UI successor."""
import copy,importlib.util,json,unittest
from pathlib import Path
here=Path(__file__).parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,here/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
c=load("p2_ui","editorial-r498-p2-ui-contract.py")
class P2UI(unittest.TestCase):
    def setUp(self):
        self.base="a"*40;self.src="b"*40
        self.t={"run_id":123,"run_attempt":1,"source_sha":"c"*40,"artifact_id":456,"artifact_zip_sha256":"d"*64,"proof_sha256":"e"*64}
        self.intent=c.exact_intent(self.base,self.t)
        self.old=b'<p class="kicker">outside</p><section id="latest-records"><p class="kicker">\xc4\x8d &amp; text</p><div class="latest-record-grid"><a href="/documents/a.pdf">PDF</a></div></section><div class="latest-record-grid">outside</div>'
        self.new=self.old.replace(b'<p class="kicker">\xc4',b'<p class=kicker>\xc4').replace(b'<div class="latest-record-grid"><a',b'<div class=latest-record-grid><a')
    def test_exact_intent(self):
        self.assertEqual(c.intent_check(self.intent,self.base),self.intent)
        for k,v in [("schema","other"),("production_authority",True),("prior_receipt_run",False),("base_sha","g"*40),("r498_target_manifest_sha256","0"*64)]:
            x=copy.deepcopy(self.intent);x[k]=v
            with self.assertRaises(ValueError):c.intent_check(x,self.base)
        for k,v in [("run_id",True),("artifact_id",0),("source_sha","x"*40),("proof_sha256","0"*63),("run_attempt",-1)]:
            x=copy.deepcopy(self.intent);x["public_transport"][k]=v
            with self.assertRaises(ValueError):c.intent_check(x,self.base)
    def test_exact_compaction(self):
        self.assertEqual(c.compact_pair(self.old,self.new,(1,1)),self.new)
        self.assertEqual(c.parse(self.old),c.parse(self.new))
        for mutated in [self.new.replace(b'outside',b'changed',1),self.new.replace(b'PDF',b'bad'),self.new.replace(b'/documents/a.pdf',b'/documents/b.pdf'),self.new.replace(b'class=kicker',b'class=other')]:
            with self.assertRaises(ValueError):c.compact_pair(self.old,mutated,(1,1))
        for mutated in [self.old.replace(b'id="latest-records"',b'id="elsewhere"'),self.old+self.old,self.new,self.old.replace(b'</section>',b'')]:
            with self.assertRaises(ValueError):c.compact_pair(mutated,self.new,(1,1))
        with self.assertRaises(ValueError):c.compact_pair(self.old,self.new,(2,1))
    def test_scope_and_budget(self):
        self.assertEqual(len(c.PRIOR),20);self.assertEqual(len(c.TARGET),20);self.assertEqual(len(c.SOURCE_PINS),16)
        self.assertEqual(c.CHANGED,{"index.html","en.html","explorer/index.html","explorer/app.mjs","explorer/registry.mjs","explorer/document-evidence.mjs"})
        self.assertEqual(sum(v["size"] for p,v in c.TARGET.items() if not p.endswith(".webp") and p!="data/institutions.json"),2095031)
        self.assertEqual(2097152-2095031,2121)
    def test_proof_exact(self):
        p={"source_sha":self.src,"prior_worker_version":c.PRIOR_VERSION,"prior_release_sha":c.PRIOR_RELEASE,"prior_receipt_run":c.PRIOR_RUN,"payload_sha256":"f"*64,"prior_receipt_sha256":c.PRIOR_RECEIPT_SHA,"prior_snapshot_sha256":c.PRIOR_SNAPSHOT,"prior_public_hashes":c.PUBLIC_HASHES,"r498_p2_public_transport":self.t,"r498_target_canonical_sha256":c.TARGET_CANONICAL,"r498_target_manifest_sha256":c.TARGET_MANIFEST,"hydration_replay_count":8,"text_bytes":2095031}
        self.assertEqual(c.verify_audit_proof(p,self.src,"f"*64,self.t),p)
        for k,v in [("hydration_replay_count",7),("text_bytes",2097153),("source_sha",self.base),("prior_receipt_run",1),("production_authority",True),("r498_target_canonical_sha256","0"*64)]:
            x=copy.deepcopy(p);x[k]=v
            with self.assertRaises(ValueError):c.verify_audit_proof(x,self.src,"f"*64,self.t)
        wrong=copy.deepcopy(self.t);wrong["artifact_id"]=987
        with self.assertRaises(ValueError):c.verify_audit_proof(p,self.src,"f"*64,wrong)
    def test_release(self):
        release={"version":c.PRIOR_VERSION,"runtime_revision":c.PRIOR_RELEASE,"runtime_snapshot_sha256":c.PRIOR_SNAPSHOT,"scope":"d1-authoritative"}
        c.verify_release({},release,self.intent)
        for k in release:
            x=copy.deepcopy(release);x[k]="wrong"
            with self.assertRaises(ValueError):c.verify_release({},x,self.intent)
    def test_fail_closed_before_provider_read(self):
        calls=[]
        def g(*a):calls.append(a);return b"unexpected\0"
        with self.assertRaises(ValueError):c.verify_source(None,self.base,self.src,self.intent,g,lambda *a:None,lambda *a:None)
        self.assertEqual(len(calls),1)
if __name__=="__main__":unittest.main()
