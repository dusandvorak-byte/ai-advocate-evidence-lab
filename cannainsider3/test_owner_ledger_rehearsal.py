"""Synthetic SQLite rehearsal; no cloud access or production authorization."""
import sqlite3, tempfile, unittest
from pathlib import Path
from contextlib import closing
SCHEMA=Path(__file__).with_name("owner-ledger-rehearsal.sql").read_text(encoding="utf-8")
A="a"*32; H="b"*64; F="fixture-fence"; NOW=1000
class Ledger(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory()
  self.path=str(Path(self.tmp.name)/"test.sqlite")
  self.db=sqlite3.connect(self.path,isolation_level=None)
  self.db.executescript(SCHEMA)
  self.add()
 def tearDown(self):
  self.db.close(); self.tmp.cleanup()
 def add(self,r=A,h=H,doc="doc-fixture",rev=1,clause=""):
  self.db.execute(f"INSERT {clause} INTO rehearsal_owner_requests(request_id,request_sha256,document_id,revision,expires_ms,created_ms,updated_ms) VALUES(?,?,?,?,?,?,?)",(r,h,doc,rev,2000,NOW,NOW))
 def reserve(self,when=1100):
  return self.db.execute("UPDATE rehearsal_owner_requests SET state='reserved',fence=?,updated_ms=? WHERE request_id=? AND state='pending' AND expires_ms>?",(F,when,A,when)).rowcount
 def revoke(self,conn=None):
  return (conn or self.db).execute("UPDATE rehearsal_owner_requests SET state='revoked',updated_ms=1200 WHERE request_id=? AND state IN ('pending','reserved')",(A,)).rowcount
 def commit(self,when=1300,fence=F,fail=False):
  self.db.execute("BEGIN IMMEDIATE")
  try:
   n=self.db.execute("UPDATE rehearsal_owner_requests SET state='consumed',updated_ms=? WHERE request_id=? AND request_sha256=? AND fence=? AND state='reserved' AND expires_ms>?",(when,A,H,fence,when)).rowcount
   if n!=1: raise ValueError("not eligible")
   if fail: raise RuntimeError("simulated failure")
   self.db.execute("INSERT INTO rehearsal_commit_markers VALUES(?,?,?)",(A,fence,when))
   self.db.execute("COMMIT")
  except Exception:
   self.db.execute("ROLLBACK"); raise
 def state(self):
  return self.db.execute("SELECT state FROM rehearsal_owner_requests WHERE request_id=?",(A,)).fetchone()[0]
 def test_once(self):
  self.assertEqual(self.reserve(),1); self.commit(); self.assertEqual(self.state(),"consumed")
  with self.assertRaises(ValueError): self.commit()
  self.assertEqual(self.db.execute("SELECT COUNT(*) FROM rehearsal_commit_markers").fetchone()[0],1)
 def test_revocation_from_second_connection(self):
  self.reserve()
  with closing(sqlite3.connect(self.path,isolation_level=None)) as other: self.assertEqual(self.revoke(other),1)
  with self.assertRaises(ValueError): self.commit()
  self.assertEqual(self.state(),"revoked")
 def test_consumption_precedes_revocation(self):
  self.reserve(); self.commit(); self.assertEqual(self.revoke(),0)
 def test_expiry(self):
  self.reserve()
  with self.assertRaises(ValueError): self.commit(2000)
 def test_reserve_expiry(self):
  self.assertEqual(self.reserve(2000),0)
 def test_wrong_fence(self):
  self.reserve()
  with self.assertRaises(ValueError): self.commit(fence="wrong")
 def test_rollback(self):
  self.reserve()
  with self.assertRaises(RuntimeError): self.commit(fail=True)
  self.assertEqual(self.state(),"reserved"); self.commit()
 def test_duplicate_revision(self):
  with self.assertRaises(sqlite3.IntegrityError): self.add("c"*32,"d"*64)
 def test_new_request_after_revocation(self):
  self.revoke(); self.add("c"*32,"d"*64)
  self.assertEqual(self.state(),"revoked")
 def test_replace_history_forbidden(self):
  self.revoke()
  with self.assertRaises(sqlite3.IntegrityError): self.add(clause="OR REPLACE")
 def test_delete_forbidden(self):
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("DELETE FROM rehearsal_owner_requests")
 def test_direct_consumption_forbidden(self):
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE rehearsal_owner_requests SET state='consumed',fence='x'")
 def test_marker_without_consumption(self):
  self.reserve()
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("INSERT INTO rehearsal_commit_markers VALUES(?,?,?)",(A,F,1100))
 def test_changed_hash(self):
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE rehearsal_owner_requests SET request_sha256=? WHERE request_id=?",("e"*64,A))
 def test_reopen_persists(self):
  self.reserve(); self.commit(); self.db.close(); self.db=sqlite3.connect(self.path,isolation_level=None)
  self.assertEqual(self.state(),"consumed")
  with self.assertRaises(ValueError): self.commit()
if __name__=="__main__": unittest.main(verbosity=2)
