import sqlite3,pathlib,unittest
ROOT=pathlib.Path(__file__).resolve().parents[1]
class Metadata(unittest.TestCase):
 def setUp(self):
  self.db=sqlite3.connect(':memory:');self.addCleanup(self.db.close);self.db.execute('PRAGMA foreign_keys=ON')
  self.db.execute('CREATE TABLE publications(id TEXT PRIMARY KEY, sha256 TEXT)')
  self.db.executescript((ROOT/'native-public-metadata.sql').read_text('utf-8'))
  self.seed=(ROOT/'seed-advent-public-metadata.sql').read_text('utf-8')
 def publication(self,sha='73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548'):
  self.db.execute("INSERT INTO publications VALUES ('doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428',?)",(sha,))
 def test_unpublished_denied(self):
  with self.assertRaises(sqlite3.IntegrityError):self.db.executescript(self.seed)
 def test_wrong_hash_denied(self):
  self.publication('a'*64)
  with self.assertRaises(sqlite3.IntegrityError):self.db.executescript(self.seed)
 def test_exact_metadata(self):
  self.publication();self.db.executescript(self.seed)
  self.assertEqual(self.db.execute('SELECT archive_number FROM native_document_metadata').fetchone()[0],166)
  self.assertEqual(self.db.execute('SELECT recipient_id FROM native_filing_recipients').fetchone()[0],'CZ-MS-PHA')
 def test_no_overwrite(self):
  self.publication();self.db.executescript(self.seed)
  with self.assertRaises(sqlite3.IntegrityError):self.db.execute('UPDATE native_document_metadata SET archive_number=167')
  with self.assertRaises(sqlite3.IntegrityError):self.db.execute('DELETE FROM native_filing_recipients')
 def migrate_dates(self):
  self.db.executescript((ROOT/'native-public-metadata-dates.sql').read_text('utf-8'))
 def test_migration_preserves_existing_row_and_immutability(self):
  self.publication();self.db.executescript(self.seed)
  old=self.db.execute('SELECT * FROM native_document_metadata').fetchone()
  self.migrate_dates()
  self.assertEqual(self.db.execute('SELECT * FROM native_document_metadata').fetchone(),old+(None,None))
  with self.assertRaises(sqlite3.IntegrityError):self.db.execute("UPDATE native_document_metadata SET issue_date='2026-12-03'")
 def test_date_validation_and_exact_identity(self):
  self.migrate_dates()
  self.db.execute("INSERT INTO publications VALUES ('doc-test',?)",('a'*64,))
  insert="INSERT INTO native_document_metadata(document_id,public_sha256,document_type,submission_side,institution_id,reference,issue_date,received_date) VALUES ('doc-test',?,'state_record','incoming_from_state_or_public_institution','CZ-MS-PHA','Test',?,?)"
  for bad in ('2026-02-29','2026-02-30','2026-13-01','0000-01-01','2026-1-01'):
   for dates in ((bad,None),(None,bad)):
    with self.assertRaises(sqlite3.IntegrityError):self.db.execute(insert,('a'*64,*dates))
  with self.assertRaises(sqlite3.IntegrityError):self.db.execute(insert,('b'*64,'2026-11-29',None))
  self.db.execute(insert,('a'*64,'2024-02-29',None))
  self.assertEqual(self.db.execute('SELECT issue_date,received_date FROM native_document_metadata').fetchone(),('2024-02-29',None))
if __name__=='__main__':unittest.main()
