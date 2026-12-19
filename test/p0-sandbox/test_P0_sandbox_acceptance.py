import importlib.util,os,unittest,uuid
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
spec=importlib.util.spec_from_file_location('sandbox',Path(__file__).with_name('P0-sandbox-acceptance.py'));s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
OLD='c10593d3-0000-4000-8000-000000000001';NEW='25b68511-7107-460f-beba-f9e0c844f0b8'
class SandboxTests(unittest.TestCase):
 def fake(self,newest):
  import re
  bindings=[{**x} for x in s.BINDINGS]
  for x in bindings:
   if x['name']=='DB':x['database_id']=s.DB
   elif x['name']=='PUBLIC_PDF':x['bucket_name']=s.BUCKET
  base='/accounts/'+s.ACCOUNT+'/workers/'; worker_id='a'*32; events=[]
  def cf_read(account,token,path):
   self.assertEqual(account,s.ACCOUNT); self.assertTrue(path.startswith(base)); events.append(path)
   if path==base+'workers':return [{'name':s.WORKER,'id':worker_id}]
   if path.endswith('/deployments'):return {'deployments':[{'versions':[{'version_id':OLD,'percentage':100}]}]}
   if path==base+'workers/'+worker_id:return {'name':s.WORKER}
   if path.endswith('/versions/'+OLD):return {'id':OLD,'bindings':bindings,'compatibility_date':'2026-12-17','assets':{'config':s.ASSETS}}
   self.fail('unexpected API request '+path)
  def version(account,token,method,suffix,*args):
   self.assertEqual(account,s.ACCOUNT);self.assertEqual((method,suffix),('GET','?per_page=1'));return {'items':[{'id':newest}]}
  a=SimpleNamespace(valid_asset_token=lambda token:bool(token),cf_read=cf_read,cf_version_api=version,parse_active=lambda row:row['versions'][0]['version_id'],UUID=re.compile(r'[a-f0-9-]{36}'),sync=SimpleNamespace(capsule_contract=SimpleNamespace(verify_bindings=lambda exp,got:self.assertEqual({(x['name'],x['type']) for x in exp},{(x['name'],x['type']) for x in got}))))
  return a,events
 def test_missing_secret(self):
  with patch.object(s,'load_source',return_value=SimpleNamespace(valid_asset_token=lambda token:bool(token))),patch.dict(os.environ,{},clear=True):
   with self.assertRaisesRegex(ValueError,'missing CLOUDFLARE_SANDBOX_API_TOKEN'):s.run(Path('.'),True)
 def test_rejects_unreconciled_sandbox_before_any_write(self):
  a,events=self.fake(NEW)
  with patch.object(s,'load_source',return_value=a),patch.dict(os.environ,{'CLOUDFLARE_SANDBOX_API_TOKEN':'synthetic'}):
   with self.assertRaisesRegex(ValueError,'not latest'):s.run(Path('.'),True)
  self.assertEqual(len(events),2)
 def test_readonly_accepts_exact_reconciled_sandbox(self):
  a,events=self.fake(OLD)
  with patch.object(s,'load_source',return_value=a),patch.dict(os.environ,{'CLOUDFLARE_SANDBOX_API_TOKEN':'synthetic'}):s.run(Path('.'),False)
  self.assertEqual(len(events),4)
if __name__=='__main__':unittest.main()
