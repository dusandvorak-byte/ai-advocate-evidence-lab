import sqlite3, pathlib, unittest
SQL=(pathlib.Path(__file__).resolve().parents[1]/'private-intake-staging.sql').read_text(encoding='utf-8')
class Intake(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.execute('PRAGMA foreign_keys=ON');self.db.executescript(SQL)
  self.db.execute("INSERT INTO intake_versions VALUES ('fixture',1,?,'test-only/quarantine/fixture.pdf','quarantined',NULL)",('a'*64,))
 def approve(self): self.db.execute("UPDATE intake_versions SET state='approved',receipt_json='{}' WHERE intake_id='fixture'")
 def acquire(self,token='owner'):
  self.db.execute("INSERT INTO publication_jobs VALUES ('fixture',1,?,?,'held','2026-12-12T12:00:00Z',NULL)",('b'*64,token))
 def test_unapproved(self):
  with self.assertRaises(sqlite3.IntegrityError): self.acquire()
 def test_single_owner(self):
  self.approve();self.acquire()
  with self.assertRaises(sqlite3.IntegrityError): self.acquire('other')
 def test_no_revoke_while_held(self):
  self.approve();self.acquire()
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE intake_versions SET state='revoked' WHERE intake_id='fixture'")
 def test_reconcile_blocks_mutation(self):
  self.approve();self.acquire();self.db.execute("UPDATE publication_jobs SET state='reconcile',finished_at='2026-12-12T12:01:00Z'")
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE intake_versions SET state='revoked' WHERE intake_id='fixture'")
 def test_verified_job_is_terminal(self):
  self.approve();self.acquire();self.db.execute("UPDATE publication_jobs SET state='verified',finished_at='2026-12-12T12:01:00Z'")
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute("UPDATE publication_jobs SET state='held',finished_at=NULL")
 def test_no_history_delete(self):
  self.approve();self.acquire()
  with self.assertRaises(sqlite3.IntegrityError): self.db.execute('DELETE FROM publication_jobs')
if __name__=='__main__':unittest.main()
