import importlib.util
import base64
import hashlib
import json
import copy
import unittest

spec=importlib.util.spec_from_file_location(
    "runtime","cannainsider3/d1-runtime-state.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class WebOnlyTests(unittest.TestCase):
    def setUp(self):
        self.rev="a"*40
        self.auth="b"*40
        self.raw=b'{"documents":[]}'
        self.sha=hashlib.sha256(self.raw).hexdigest()
        self.baseline={"documents":[{"id":"historical"}]}
        self.context={
            "attempt":{
                "target_sha":self.rev,
                "authorization_sha":self.auth,
                "manifest_sha256":self.sha
            },
            "manifest_base64":base64.b64encode(self.raw).decode(),
            "canonical":copy.deepcopy(self.baseline),
            "unified":copy.deepcopy(self.baseline),
            "sync_receipt":{
                "status":"staged",
                "added":[],
                "pending_activation":[],
                "live_documents":1
            },
            "slalom":{"rows":[],"filings":0}
        }

    def invoke(self, target=None, web_only=True):
        return m.append_live_snapshot(
            self.baseline if target is None else target,
            self.context,self.rev,self.auth,self.sha,
            web_only=web_only)

    def test_preserve_registry(self):
        canonical,slalom=self.invoke()
        self.assertEqual(canonical,self.baseline)
        self.assertEqual(slalom,self.context["slalom"])

    def test_empty_append_refused(self):
        with self.assertRaises(ValueError):
            self.invoke(web_only=False)

    def test_new_document_refused(self):
        with self.assertRaises(ValueError):
            self.invoke({"documents":[
                {"id":"historical"},{"id":"new"}]})

    def test_removed_document_refused(self):
        with self.assertRaises(ValueError):
            self.invoke({"documents":[]})

    def test_changed_authorization_refused(self):
        self.context["attempt"]["authorization_sha"]="c"*40
        with self.assertRaises(ValueError):
            self.invoke()

    def test_changed_manifest_refused(self):
        self.context["manifest_base64"]=base64.b64encode(
            b'{"documents":[{}]}').decode()
        with self.assertRaises(ValueError):
            self.invoke()

    def test_nonempty_manifest_refused(self):
        raw=b'{"documents":[{"canonical":{"id":"new"}}]}'
        self.sha=hashlib.sha256(raw).hexdigest()
        self.context["attempt"]["manifest_sha256"]=self.sha
        self.context["manifest_base64"]=base64.b64encode(raw).decode()
        with self.assertRaises(ValueError):
            self.invoke()

if __name__=="__main__":
    unittest.main()
