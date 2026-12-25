"""Finite OUT01 contract tests. Real prior fixture checked separately in protected review."""
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location('out01',Path(__file__).with_name('editorial-out01-contract.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Out01ContractTest(unittest.TestCase):
    def test_exact_intent(self):
        value=m.exact_intent('a'*40)
        self.assertEqual(value,m.intent_check(value,'a'*40))
        for bad in ({**value,'production_authority':True},{**value,'prior_worker_version':'x'},{**value,'extra':True}):
            with self.assertRaises(ValueError):m.intent_check(bad)
        with self.assertRaises(ValueError):m.intent_check(value,'b'*40)
    def test_bound_gate(self):
        old=m.BOUND
        try:
            m.BOUND=False
            with self.assertRaises(ValueError):m.require_protected_bound()
        finally:m.BOUND=old
    def test_exact_marker_compaction(self):
        old=b'<html><head></head><body><section id="latest-records"><p class="kicker">x</p><div class="latest-record-grid"><a class="latest-record-pdf" href="/pdf">PDF</a></div></section></body></html>'
        new=old
        for a,b in m.PAIRS:new=new.replace(a,b)
        new=new.replace(b'</head>',m.MARKER+b'</head>')
        self.assertEqual(new,m.compact_pair(old,new,(1,1,1)))
        for x in (new.replace(m.MARKER,b''),new.replace(m.MARKER,m.MARKER*2),new.replace(b'PDF',b'wrong'),new.replace(b'/pdf',b'/wrong')):
            with self.assertRaises(ValueError):m.compact_pair(old,x,(1,1,1))
        with self.assertRaises(ValueError):m.compact_pair(old,new,(2,1,1))
    def test_exact_proof_shape(self):
        p=m.PINS;prior=p['prior_receipt'];anchor={'prior_receipt_sha256':p['prior_receipt_sha256'],'prior_snapshot_sha256':p['prior_snapshot_sha256'],'prior_public_hashes':p['prior_public_hashes'],'prior_manifest_sha256':prior['manifest_sha256'],'prior_worker_module_sha256':prior['runtime_module_sha256']}
        proof={'source_sha':'a'*40,'prior_worker_version':prior['runtime_version'],'prior_release_sha':prior['target_sha'],'prior_receipt_run':p['prior_run'],'payload_sha256':'b'*64,**anchor,'out01_part_count':6,'out01_logical_rows':495,'out01_hydration_replay_count':4,'text_bytes':p['text_bytes']}
        self.assertEqual(proof,m.verify_audit_proof(proof,'a'*40,'b'*64,anchor))
        for bad in ({**proof,'out01_part_count':5},{**proof,'text_bytes':p['text_bytes']+1},{**proof,'out01_hydration_replay_count':0}):
            with self.assertRaises(ValueError):m.verify_audit_proof(bad,'a'*40,'b'*64,anchor)

    def test_exact_direct_producer(self):
        import copy
        r=m.PINS['prior_receipt'];run={'id':m.PINS['prior_run'],'head_sha':m.PRIOR_BUILDER_SHA,'run_attempt':1,'head_branch':'main','event':'push','path':'.github/workflows/cannainsider-publish.yml','status':'completed','conclusion':'success','repository':{'full_name':'dusandvorak-byte/ai-advocate-evidence-lab'},'head_repository':{'full_name':'dusandvorak-byte/ai-advocate-evidence-lab'}}
        jobs=[{'name':name,'id':ident,'conclusion':'success','steps':[{'name':s,'conclusion':'success'} for s in steps]} for name,(ident,steps) in m.PRIOR_PRODUCER_JOBS.items()]
        arts=[{'name':name,'id':ident,'digest':sha,'expired':False,'workflow_run':{'id':run['id'],'head_sha':run['head_sha']}} for name,(ident,sha) in m.PRIOR_PRODUCER_ARTIFACTS.items()]
        self.assertEqual(m.verify_prior_builder(r,run,jobs,arts,authenticated_run=run['id']),m.PRIOR_BUILDER_SHA)
        for bad in ({**run,'head_sha':'a'*40},{**run,'run_attempt':2},{**run,'head_branch':'other'},{**run,'conclusion':'failure'},{**run,'event':'pull_request'}):
            with self.assertRaises(ValueError):m.verify_prior_builder(r,bad,jobs,arts,authenticated_run=run['id'])
        j=copy.deepcopy(jobs);j[0]['steps'][0]['conclusion']='skipped'
        with self.assertRaises(ValueError):m.verify_prior_builder(r,run,j,arts,authenticated_run=run['id'])
        a=copy.deepcopy(arts);a[0]['digest']='sha256:'+'0'*64
        with self.assertRaises(ValueError):m.verify_prior_builder(r,run,jobs,a,authenticated_run=run['id'])
        a=copy.deepcopy(arts);a[0]['expired']=True
        with self.assertRaises(ValueError):m.verify_prior_builder(r,run,jobs,a,authenticated_run=run['id'])
        with self.assertRaises(ValueError):m.verify_prior_builder({**r,'runtime_module_sha256':'0'*64},run,jobs,arts,authenticated_run=run['id'])

    def test_hydration_uses_canonical_renderer_import(self):
        # The imported module is at the root of cannainsider3, not the
        # historical final-search variant. Exact Git blob pin is unchanged.
        key='hydration-fixture/cannainsider3/runtime-godot.mjs'
        self.assertEqual(m.HYDRATION_READER[key],'cannainsider3/runtime-godot.mjs')
        self.assertEqual(m.HYDRATION_PINS[key]['git_blob'],'2b7d0967da36fcdd0d6ccdcfc627bbf6a4058552')
        self.assertEqual(m.HYDRATION_PINS[key]['size'],22392)
