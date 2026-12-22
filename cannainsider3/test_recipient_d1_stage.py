import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('d1_runtime_state',HERE/'d1-runtime-state.py')
d1=importlib.util.module_from_spec(spec);spec.loader.exec_module(d1)

ANCHOR='657d7d32-6a0d-40ec-8bfc-9180aa113797'
OLD='767319519011c4960c7bce1936799e5ac9ef81c3'
TARGET='b'*40
AUTH='c'*40
MANIFEST='d'*64
RAW_SHA=lambda x:hashlib.sha256(x).hexdigest()

class RecipientD1StageTest(unittest.TestCase):
    def setUp(self):
        self.home=tempfile.TemporaryDirectory()
        self.addCleanup(self.home.cleanup)
        home=Path(self.home.name)
        self.args=SimpleNamespace(repo=home,stage_only=True,replace_unpublished=False,activation_context=None,
                                  authorization=AUTH,revision=TARGET,manifest_sha256=MANIFEST,output=home/'stage.sql')
        changes=[{'id':'doc-fixture','issue_date':'2026-12-13','pdf':'/documents/fixture.pdf','sha256':'a'*64,
                  'recipient':{'institution_id':'CZ-CAK','role':'primary'}}]
        prior={'documents':[{'id':'doc-fixture','issue_date':'2026-12-13','document_type':'user_submission',
                             'submission_side':'outgoing_from_user_or_alliance','public':{'pdf':'documents/fixture.pdf',
                             'sha256':'a'*64,'verification_status':'published'},'user_title':'Č'*16000}]}
        target=json.loads(json.dumps(prior));target['documents'][0]['justice_slalom']={'recipients':[changes[0]['recipient']]}
        self.canonical=d1.encode(prior)
        self.slalom=b'{"schema":"unchanged","rows":[]}'
        self.snapshot=d1.digest(self.canonical,self.slalom)
        self.git_old=d1.encode(prior)
        self.git_target=d1.encode(target)
        prior['live_projection']={'inherited':'D1-only'}
        prior['documents'][0]['publication_origin']='legacy_verified_publication'
        self.canonical=d1.encode(prior)
        target['live_projection']=prior['live_projection']
        target['documents'][0]['publication_origin']='legacy_verified_publication'
        self.target=d1.encode(target)
        self.snapshot=d1.digest(self.canonical,self.slalom)
        c={'schema_version':1,'source_sha':'e'*40,'prior_release_sha':OLD,
           'prior_worker_version':ANCHOR,'documents':[],'recipient_corrections':changes}
        raw=d1.encode(c)
        self.cap=home/'cap.json';self.cap.write_bytes(raw)
        self.auth=home/'auth.json';self.auth.write_bytes(d1.encode({'schema_version':1,'authorization_scope':'publish-cannainsider-capsule',
             'authorized':True,'authorized_target_sha':c['source_sha'],'capsule_sha256':RAW_SHA(raw)}))
        self.ctx=home/'ctx.json'
        self.record={'prior_revision':OLD,'prior_worker_version':ANCHOR,'prior_snapshot_sha256':self.snapshot,
            'prior_document_count':1,'registry_sha256':'5'*64,'prior_runtime_module_sha256':'6'*64,
            'target_revision':TARGET,'authorization_commit':AUTH,'capsule_sha256':RAW_SHA(raw),'manifest_sha256':MANIFEST,
            'canonical_json':self.canonical.decode(),'slalom_json':self.slalom.decode(),
            'prior_public_canonical_json':self.canonical.decode(),'institution_ids':['CZ-CAK']}
        self.conn=sqlite3.connect(':memory:')
        self.addCleanup(self.conn.close)
        self.conn.executescript('''CREATE TABLE runtime_release (revision TEXT PRIMARY KEY,authorization_sha TEXT,
            manifest_sha256 TEXT,snapshot_sha256 TEXT,canonical_json TEXT,slalom_json TEXT,document_count INTEGER);
            CREATE TABLE runtime_pointer(singleton INTEGER PRIMARY KEY,revision TEXT);
            CREATE TABLE runtime_snapshot_chunks(revision TEXT,component TEXT,ordinal INTEGER,payload TEXT,
                                                PRIMARY KEY(revision,component,ordinal));''')
        self.conn.execute('INSERT INTO runtime_release VALUES(?,?,?,?,?,?,?)',
                          (OLD,'0'*40,'0'*64,self.snapshot,self.canonical.decode(),self.slalom.decode(),1))
        self.conn.execute('INSERT INTO runtime_pointer VALUES(1,?)',(OLD,))

    def stage(self, left=None, right=None):
        raw=d1.encode(self.record);self.ctx.write_bytes(raw)
        with patch.object(d1,'blob',side_effect=[self.git_old,self.git_old,left or self.git_target,right or self.git_target]),contextlib.redirect_stdout(io.StringIO()) as out:
            d1.recipient_correction_stage(self.args,self.ctx,RAW_SHA(raw),self.cap,self.auth)
        return json.loads(out.getvalue()),self.args.output.read_text()

    def test_exact_chunked_stage_keeps_old_pointer_and_slalom_bytes(self):
        result,sql=self.stage();self.assertEqual(result['document_count'],1);self.assertEqual(result['r2_writes'],0)
        self.assertIn('runtime_snapshot_chunks SELECT',sql)
        self.conn.executescript(sql);self.conn.executescript(sql)
        self.assertEqual(self.conn.execute('SELECT revision FROM runtime_pointer').fetchone(),(OLD,))
        staged_snapshot,staged_canonical,staged_slalom=self.conn.execute('SELECT snapshot_sha256,canonical_json,slalom_json FROM runtime_release WHERE revision=?',(TARGET,)).fetchone()
        self.assertEqual(staged_snapshot,result['snapshot_sha256'])
        self.assertEqual(staged_snapshot,d1.digest(staged_canonical.encode(),staged_slalom.encode()))
        self.assertEqual(json.loads(staged_canonical),json.loads(self.target))
        self.assertEqual(staged_slalom,self.slalom.decode())
        self.assertEqual(self.conn.execute('SELECT snapshot_sha256 FROM runtime_release WHERE revision=?',(OLD,)).fetchone(),(self.snapshot,))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM runtime_snapshot_chunks').fetchone(),(0,))

    def test_stale_committed_anchor_and_foreign_stage_are_nonwriting(self):
        _,sql=self.stage()
        self.conn.execute('UPDATE runtime_release SET snapshot_sha256=? WHERE revision=?',('f'*64,OLD))
        self.conn.executescript(sql)
        self.assertEqual(self.conn.execute('SELECT count(*) FROM runtime_release').fetchone(),(1,))
        self.assertEqual(self.conn.execute('SELECT count(*) FROM runtime_snapshot_chunks').fetchone(),(0,))
        self.conn.execute('UPDATE runtime_release SET snapshot_sha256=? WHERE revision=?',(self.snapshot,OLD))
        foreign=(TARGET,'3'*40,'4'*64,'9'*64,'{}','{}',1)
        self.conn.execute('INSERT INTO runtime_release VALUES(?,?,?,?,?,?,?)',foreign)
        self.conn.executescript(sql)
        self.assertEqual(self.conn.execute('SELECT * FROM runtime_release WHERE revision=?',(TARGET,)).fetchone(),foreign)

    def test_alias_mismatch_tampered_prior_or_scope_never_produces_sql(self):
        with self.assertRaisesRegex(ValueError,'aliases differ'):self.stage(right=b'{}')
        attacked=json.loads(self.git_target);attacked['documents'][0]['issue_date']='2026-01-01'
        with self.assertRaisesRegex(ValueError,'unauthorized'):self.stage(left=d1.encode(attacked),right=d1.encode(attacked))
        self.record['slalom_json']='{}'
        with self.assertRaisesRegex(ValueError,'snapshot hash differs'):self.stage()
        self.assertFalse(self.args.output.exists())

    def test_never_enters_append_or_nonstage_lanes(self):
        self.args.stage_only=False
        with self.assertRaisesRegex(ValueError,'stage-only'):self.stage()

    def test_exact_d1_cas_switch_and_rollback_without_worker_or_document_updates(self):
        result,sql=self.stage();self.conn.executescript(sql)
        def identity(revision):
            field_list=("revision","authorization_sha","manifest_sha256","snapshot_sha256","document_count")
            values=self.conn.execute("SELECT "+",".join(field_list)+" FROM runtime_release WHERE revision=?",(revision,)).fetchone()
            return dict(zip(field_list,values))
        prior,target=identity(OLD),identity(TARGET)
        self.assertEqual(self.conn.execute(d1.recipient_pointer_sql(prior,{**target,"manifest_sha256":"a"*64})).rowcount,0)
        self.assertEqual(self.conn.execute(d1.recipient_pointer_sql(prior,target)).rowcount,1)
        self.assertEqual(self.conn.execute(d1.recipient_pointer_sql(prior,target)).rowcount,0)
        self.assertEqual(self.conn.execute('SELECT revision FROM runtime_pointer').fetchone(),(TARGET,))
        self.assertEqual(self.conn.execute(d1.recipient_pointer_sql(prior,target,rollback=True)).rowcount,1)
        self.assertEqual(self.conn.execute('SELECT revision FROM runtime_pointer').fetchone(),(OLD,))
        self.assertEqual(identity(OLD),prior)
        self.assertEqual(identity(TARGET),target)
        self.assertEqual(target["snapshot_sha256"],result["snapshot_sha256"])
        with self.assertRaisesRegex(ValueError,'metadata-only'):
            d1.recipient_pointer_sql(prior,{**target,"document_count":2})

if __name__=='__main__':unittest.main()
