import pathlib
import sqlite3
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
UPGRADE=(ROOT/'legacy-staging-upgrade.sql').read_text(encoding='utf-8')
OLD_SCHEMA="""CREATE TABLE publications (id TEXT PRIMARY KEY,url_path TEXT UNIQUE NOT NULL,object_key TEXT NOT NULL,sha256 TEXT NOT NULL,byte_length INTEGER NOT NULL,timeline_date TEXT NOT NULL,title_cs TEXT NOT NULL,title_en TEXT NOT NULL);"""
LEGACY=('doc-legacy','/documents/legacy.pdf','a'*64+'.pdf','a'*64,10,'2026-11-24','CS','EN')
VALID=('doc-new','/documents/new.pdf','b'*64+'.pdf','b'*64,11,'2026-12-12','CS','EN','review receipt','2026-12-12T12:00:00Z')
INSERT='INSERT INTO publications VALUES (?,?,?,?,?,?,?,?,?,?)'

class LegacyUpgrade(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.db.executescript(OLD_SCHEMA)
        self.db.execute('INSERT INTO publications VALUES (?,?,?,?,?,?,?,?)',LEGACY)
        self.db.executescript(UPGRADE)
    def test_existing_record_and_unknown_provenance(self):
        self.assertEqual(self.db.execute('SELECT * FROM publications').fetchone(),LEGACY+('legacy-unrecorded','legacy-unknown'))
    def test_independent_valid_insert(self):
        self.db.execute(INSERT,VALID)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM publications').fetchone()[0],2)
    def test_bad_path_or_receipt(self):
        for col,val in [(1,'/private/a.pdf'),(1,'/documents/../a.pdf'),(1,'/documents/%2e%2e/a.pdf'),(1,'/documents/a.pdf?x'),(8,'legacy-unrecorded'),(9,'legacy-unknown'),(3,'bad')]:
            with self.subTest(col=col,val=val):
                row=list(VALID);row[col]=val
                with self.assertRaises(sqlite3.IntegrityError): self.db.execute(INSERT,row)
    def test_duplicate_key_cannot_overwrite(self):
        row=list(VALID);row[2]=LEGACY[2];row[3]=LEGACY[3]
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute(INSERT,row)
    def test_new_insert_without_receipt_rejected(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.db.execute('INSERT INTO publications(id,url_path,object_key,sha256,byte_length,timeline_date,title_cs,title_en) VALUES (?,?,?,?,?,?,?,?)',VALID[:8])
    def test_update_cannot_break_identity(self):
        self.db.execute(INSERT,VALID)
        with self.assertRaises(sqlite3.IntegrityError):self.db.execute("UPDATE publications SET url_path='/admin/a.pdf' WHERE id='doc-new'")
if __name__=='__main__': unittest.main()
