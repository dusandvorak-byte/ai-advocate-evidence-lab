"""Repository-native synthetic seam and pin tests; no private/source fixtures.
Actual six captured-source replay is separate review evidence, not CI substitute.
"""
import ast,copy,importlib.util,pathlib,unittest
import private_semantic_review as v1
import private_semantic_vocab_v11 as v11
ROOT=pathlib.Path(__file__).resolve().parents[2]
P=ROOT/'scripts/private-drive-intake-adapter.py'
spec=importlib.util.spec_from_file_location('adapter',P);adapter=importlib.util.module_from_spec(spec);spec.loader.exec_module(adapter)
class ReviewSeam(unittest.TestCase):
 def setUp(self):
  self.loc={'schema':'spisovna-v11-review-locator/v1','run_id':1,'run_attempt':1,'source_commit':'a'*40,'artifact_id':2,'artifact_zip_sha256':'b'*64,'receipt_sha256':'c'*64}
  self.calls=[]
 def call(self,lookup=None,loc=None):
  return adapter.review_exact_semantic_v11(b'{}',b'{}',b'{}',{},review_locator=self.loc if loc is None else loc,authenticated_review_lookup=lookup)
 def mock_lookup(self,loc):
  self.calls.append(loc);return {'locator':loc,'binding':{'receipt_sha256':loc['receipt_sha256']}}
 def test_no_default_transport(self):
  with self.assertRaisesRegex(ValueError,'transport unavailable'):self.call()
 def test_bad_locator(self):
  loc=copy.deepcopy(self.loc);loc['run_attempt']=True
  with self.assertRaisesRegex(ValueError,'locator invalid'):self.call(self.mock_lookup,loc)
  self.assertFalse(self.calls)
 def test_no_arbitrary_extra_locator(self):
  loc=copy.deepcopy(self.loc);loc['authorization']=True
  with self.assertRaisesRegex(ValueError,'locator invalid'):self.call(self.mock_lookup,loc)
  self.assertFalse(self.calls)
 def test_provenance_mismatch(self):
  def fake(loc):
   loc['artifact_id']+=1;return {'locator':loc,'binding':{'receipt_sha256':loc['receipt_sha256']}}
  with self.assertRaisesRegex(ValueError,'receipt mismatch'):self.call(fake)
 def test_receipt_mismatch(self):
  with self.assertRaisesRegex(ValueError,'receipt mismatch'):self.call(lambda loc:{'locator':loc,'binding':{'receipt_sha256':'d'*64}})
 def test_invalid_binding_shape(self):
  with self.assertRaisesRegex(ValueError,'receipt mismatch'):self.call(lambda loc:{'locator':loc,'binding':'candidate-json'})
 def test_matching_locator_still_reaches_guard_not_authorizes(self):
  with self.assertRaisesRegex(ValueError,'V11_VOCABULARY_PIN'):self.call(self.mock_lookup)
  self.assertEqual(self.calls,[self.loc])
 def test_pins_exact_scope(self):
  raw=(ROOT/'ops/release-pipeline/private-semantic-v11-pins.json').read_bytes();self.assertEqual(v1.sha(raw),v11.PINS_SHA)
  rules=v11.bounded_json(raw,v11.MAX_RULE_BYTES,v1);self.assertEqual(len(rules),6);self.assertEqual(set(v11.LABELS),{x['code'] for x in rules.values()});self.assertNotIn('cites',v11.LABELS)
 def test_no_runtime_invocation(self):
  tree=ast.parse(P.read_text());calls=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id in ('review_semantic_intake','review_exact_semantic_v11')];self.assertEqual(calls,[])
 def test_shape_caps(self):
  for v in (None,b'{}'+b' '*70000,b'{"a":1,"a":2}'):
   with self.assertRaises(v1.ReviewHold):v11.bounded_json(v,65536,v1)
 def test_component_key_and_range(self):
  self.assertEqual(v11.endpoint_key({'kind':'component','record_id':'x','page_from':1,'page_to':2},4,v1),('x',1,2))
  for e in ({'kind':'component','record_id':'x','page_from':1,'page_to':5},{'kind':'component','record_id':'x','page_from':1,'page_to':2,'alias':'x'},{'kind':'document','record_id':'x','page_from':2,'page_to':3}):
   with self.assertRaises(v1.ReviewHold):v11.endpoint_key(e,4,v1)
 def test_invalid_vocab_shape(self):
  for raw in (None,b'{}',b' '*100001):
   with self.assertRaisesRegex(v1.ReviewHold,'V11_VOCABULARY_PIN'):v11.review_exact(b'{}',b'{}',raw,{},v1=v1)
if __name__=='__main__':unittest.main(verbosity=2)
