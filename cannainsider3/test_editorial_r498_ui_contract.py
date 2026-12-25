"""Exact R498 retained UI read-only contract tests, no network/credentials."""
import base64,copy,importlib.util,json,unittest
from pathlib import Path
from unittest.mock import patch
spec=importlib.util.spec_from_file_location("r498_ui",Path(__file__).with_name("editorial-r498-ui-contract.py"))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
PROOF_ZIP=base64.b64decode("UEsDBBQACAAIANlWmV0AAAAAAAAAAAAAAAAcAAAAcmVsYXRpb24tcmVhZG9ubHktcHJvb2YuanNvboWU247cNgyG7/sYup4FqDM1L2NQPOwanbGnsp0gLfruhbdJdoBN0Uv9lD4SpPj/5bad9mNzVzdSw2koybQut2/T0C+zfp2+6JhtVnEX9xirHLzP6zLRsb+tY96/uavRbdMzOK9jGsfirtnX0sCXEsIP/es6ftdxwrZ5XdzVaYm5dbYX4ZBeErC+dKz1RXqINfeATOB+vN4Wemxv6z5tbxRycVeXA6eUCxkkiMmk9mAWzKMkX1kxF0omvSUwRNactdQQLNfWsYv2n+ihrPPjiRzVQmILlqlpSYwak2VDDRQFWk+kwIqCubTUEjQvngJSxRRzzf4n+U7LbLo9F918M47cKANkqZyoQOdGsSlzxw6sWkNUbMFEfGvJmNAa1Bw7nP3gdeh0U3nV8cENgsbBQvYQRI1Ae7BuvuYuUIOvAlJi8NascW2COcSGvQCFSFHpLPkYj3X7jMYSOHMlq5IsKpNCAp8FehPwlluIsRe2Ih1NctXkk7XoI1f2oaG7uJ3Gq+6/mGHH2k17A9+Qo/XQGH0Vbx09hShmXgCzleo1SC89ADInBUJDwPbBZlrWZWa6fcChRZ9AmCv5aBBRKbWSVFmxdcoppi4GGLrniuijpZ6CZo0JeiL7gH+eo7aaEvoaqVuPEIMPoNqNRHuyEptHYjZfDFhTVMkBLOUKpEix6q/Y85/qrhE8IF6crHzcddknXo9ld9fU8OKG3ujcvc1dM17c6yrrPtGyrPsPOZaPQQ7ldcjmrj7ED5XX+2NddNnPQE0Xx2+0vKo8XS/tTLXTvKhMn8IRLu77Lts8tn0a+scxDxV33cdx2oDY9HXMu27uChc3wvNJ/PPpO+dJ2dZjsJ6NPrcFJdcQconiWwjFUiWBRM3HRlpTJ1UM/vwG41imWd6Np8acffLhX5H2Xe+P3V39k0Ht812n+yrHTZ9m6omqNewGicBqzewDBu45QymdrUPTUBJQZfWt+lBrxla8ijaMwV3cXXcS2um7ff5HImFO0Bkj5hZTb0xR0axUAcScKTcR1gzNmCwpSJAoWCAh+0xe/i9R//bezeQrNICLs3mh23TM0/pFx41++vqnwR39NvP7V5qYHtvJmrftOG+8W/zfv/0DUEsHCFJl9tJEAwAALAYAAFBLAQItAxQACAAIANlWmV1SZfbSRAMAACwGAAAcAAAAAAAAAAAAIACAgQAAAAByZWxhdGlvbi1yZWFkb25seS1wcm9vZi5qc29uUEsFBgAAAAABAAEASgAAAI4DAAAAAA==")
RECEIPT_RAW=base64.b64decode("ewogICJzdGF0dXMiOiAibGl2ZV9yZWFkYmFja192ZXJpZmllZCIsCiAgInJ1bnRpbWVfdmVyc2lvbiI6ICJlNjM1OWJjZi1kYzI0LTQwY2UtYjg3Ny1kYjIzNzViMjhjYTAiLAogICJjaGFuZ2VkX2RvY3VtZW50cyI6IDAsCiAgImRvd25sb2FkZWRfcGRmcyI6IDAsCiAgImhvc3RzIjogWwogICAgewogICAgICAiaG9zdCI6ICJodHRwczovL2Nhbm5haW5zaWRlci5ldSIsCiAgICAgICJyZWdpc3RyeV9jb3VudCI6IDQ5OCwKICAgICAgInZlcmlmaWVkX2RvY3VtZW50cyI6IDAKICAgIH0sCiAgICB7CiAgICAgICJob3N0IjogImh0dHBzOi8vd3d3LmNhbm5haW5zaWRlci5ldSIsCiAgICAgICJyZWdpc3RyeV9jb3VudCI6IDQ5OCwKICAgICAgInZlcmlmaWVkX2RvY3VtZW50cyI6IDAKICAgIH0KICBdLAogICJiYXNlbGluZV9zaGEiOiAiMTYxYmRkOWE3M2NmYzQzZmZjZDZmNTc1ZTQwM2Y1OGE5NzY0N2NhNyIsCiAgInRhcmdldF9zaGEiOiAiMTYxYmRkOWE3M2NmYzQzZmZjZDZmNTc1ZTQwM2Y1OGE5NzY0N2NhNyIsCiAgInZlcmlmaWVkX2F0IjogIjIwMjYtMTItMjVUMTA6MjM6MDkuMjE0WiIsCiAgIm1hbmlmZXN0X3NoYTI1NiI6ICI1OTE5ZmMzYzlhNTAwNWQ3YzRhNjBiYzlhMzllY2NiOGIwY2VlNzIzZTg5MmZkZDE5OTRmY2E4ZjkwNzUzYjAwIiwKICAiYXV0aG9yaXphdGlvbl9zaGEiOiAiYjYwMDdiMGRjN2NhOWQ4NjM1NjNkOWQzMjIwMGRmODkxZjc1YmM2NyIsCiAgImNhcHN1bGVfc2hhMjU2IjogImFmNWY5OWVkZmY3M2JlYTgzNjYwMjYwNGYwYTI5YTlmNDc1NjkyY2YwNTk5MDE1MjVlODNkZjAyOTI4ZDQ3ZjQiLAogICJzb3VyY2Vfc2hhIjogImYzOTc0NmZmNTQ0YmY4M2MxY2M1ZmUwNjNmMzdlNjZkZjI3Mzc1MzUiLAogICJjb2RlX2NvbW1pdCI6ICIwY2M2YTZiNTZkZjcwZDcwYTBmMjFjMzlhMDI5MTFiZWRmNjkxN2ZkIiwKICAiZWRpdG9yaWFsX292ZXJsYXkiOiB7CiAgICAiZGVzaWduX3NvdXJjZV9zaGEiOiAiZjM5NzQ2ZmY1NDRiZjgzYzFjYzVmZTA2M2YzN2U2NmRmMjczNzUzNSIsCiAgICAicGF5bG9hZF9zb3VyY2Vfc2hhIjogImYzOTc0NmZmNTQ0YmY4M2MxY2M1ZmUwNjNmMzdlNjZkZjI3Mzc1MzUiLAogICAgImF1ZGl0X3J1biI6IDUxNzY1NTU1MDI1LAogICAgImFydGlmYWN0X3NoYTI1NiI6ICIwMWY5YWQ4MTNkMzc0MmRjN2I4MjhlNzhlOThlZjhkNmM2Yzc3MjRmNWUyZTc4ZDIzNzQyNDI4M2U1ZmZkMmE5IiwKICAgICJmaWxlcyI6IHsKICAgICAgImFzc2V0cy9lZGl0b3JpYWwvY2hhcnRhLTc3LXJlZGFrY25pLWlsdXN0cmFjZS53ZWJwIjogewogICAgICAgICJzaGEyNTYiOiAiNWE1OGNlOGVkNWVmMzA2YmNlOGRkNDVmYTU0ZDQwYjY5ZjJmMDZlNDJkMmViN2NmZDg5ZThjMjY2ZDdjMzlmYSIsCiAgICAgICAgInNpemUiOiA1MjcyMDQsCiAgICAgICAgImdpdF9ibG9iIjogImRkYjk0ODg4NmRiZjJjNjViMjJkYWYyZjc3NDIwNmRjNDcxZGUzYmQiCiAgICAgIH0sCiAgICAgICJhdXRvLXRyYW5zbGF0ZS5qcyI6IHsKICAgICAgICAic2hhMjU2IjogIjllYTdiMjk5MDBiMjA0Mjc1ZTEwODI5NjRlOTUzZjI5YWQ1ZDYxOWM3Y2FkNTFlNDY0NzRiOWUyYzU2OWViYmQiLAogICAgICAgICJzaXplIjogMjgxMiwKICAgICAgICAiZ2l0X2Jsb2IiOiAiZDkxNjg1MDExNmU2YjgxMGRiNTExNTM5YzA5ZTlkMDM1YTVhMTBmZiIKICAgICAgfSwKICAgICAgImRhdGEvaW5zdGl0dXRpb25zLmpzb24iOiB7CiAgICAgICAgInNoYTI1NiI6ICIwNDFiNmJmNGU2OGVlODEyNmM3YWE4ZGQ3NjVkZDFhZWJjZDYyYTVkMmU3MmM3ZDVlZjM2ZWUxOGQ1ODI4ZDY1IiwKICAgICAgICAic2l6ZSI6IDEzODk5LAogICAgICAgICJnaXRfYmxvYiI6ICI1MTU1YjQ5NmMzYzIyMGZlZjcwNTUyMzFmZjBlZTFmZTk5ODUwNWQ2IgogICAgICB9LAogICAgICAiZW4uaHRtbCI6IHsKICAgICAgICAic2hhMjU2IjogIjczYzEzOGNhODRhNDk4ZjA3NWZmMTQ3MGQ1ZjkzNTJmMDI4YTM0MzcyYzNmNWNlYzMyMzQ2ZDk2OGQxNmE2NTciLAogICAgICAgICJzaXplIjogODQwODk0LAogICAgICAgICJnaXRfYmxvYiI6ICI1MGZlZTNiYzQxNDBkMWJkNDNkNzZmZmU4YzliOTIwYjQ4YzM3YWRkIgogICAgICB9LAogICAgICAiZXhwbG9yZXIvYXBwLm1qcyI6IHsKICAgICAgICAic2hhMjU2IjogImZiNWY3MmJmZTJlOTg0NzdkODJjZGE4MDJlMjg3NjRhNzcxYzY1M2M5MDQ1OGNiMmEwNjJjZWQ0NDY4NzAwZDciLAogICAgICAgICJzaXplIjogNjcyNjQsCiAgICAgICAgImdpdF9ibG9iIjogIjIwY2VjNTRhMjlmYzBlMDE0YzBiMWM4NTc4M2ViZjhiNTlmYTY4NzgiCiAgICAgIH0sCiAgICAgICJleHBsb3Jlci9jYXNlLWNhcmRzLm1qcyI6IHsKICAgICAgICAic2hhMjU2IjogIjc0YjE2MmRmMTJmYmQ2NjhkM2RlZGE0NzIwZWIxMDg1NWY1MWI5ZTk4ZTE1MWU1YTM0MGM5ZmE1NjU0YThmM2YiLAogICAgICAgICJzaXplIjogNDc4MywKICAgICAgICAiZ2l0X2Jsb2IiOiAiYWI5MGM4YWEzOTMyNjk5OTQ1ZjBjMTM1NzhlYTczZDU2NDk4ZWI0ZSIKICAgICAgfSwKICAgICAgImV4cGxvcmVyL2N1cmF0ZWQtbGFiZWxzLm1qcyI6IHsKICAgICAgICAic2hhMjU2IjogIjUwNjZlZjM0MDExMGEwMGU1ZGU4YzM3ZjEwNDBjM2M4ZjgzN2M0NGQyZTE1NGQ2ZTM4NDIxZTQxYzNmZTgxNWIiLAogICAgICAgICJzaXplIjogMzk4OCwKICAgICAgICAiZ2l0X2Jsb2IiOiAiYmI3YjcwMGI3MTVjYTI3MGRlNDc1Nzk1MTQwOTQ5MTI5Y2Q0NThlOSIKICAgICAgfSwKICAgICAgImV4cGxvcmVyL2RvY3VtZW50LWV2aWRlbmNlLm1qcyI6IHsKICAgICAgICAic2hhMjU2IjogIjFmYTRjMDY1Nzg0NmNhYTE3OGYwNjkyYjA2NzE3ZDQxYzUzMzEyYTdjOGU5NmJjNzBlOTcyOWM5N2Q2NGY0OTQiLAogICAgICAgICJzaXplIjogODI2NywKICAgICAgICAiZ2l0X2Jsb2IiOiAiMzYzMWI5N2QzODlkN2FmYmRhMWNjY2UwYWJhZTgzNWJmMGFmN2FlOCIKICAgICAgfSwKICAgICAgImV4cGxvcmVyL2luZGV4Lmh0bWwiOiB7CiAgICAgICAgInNoYTI1NiI6ICIyZmEzYzBiNGQ4YzE4YjFkNDMyOWE3ZTM0ZjUxNTZjNjcyNDE0OTBhNmRhY2IwYzkyMGRkNGU4Y2FiYmU3YzYzIiwKICAgICAgICAic2l6ZSI6IDIxOTY0LAogICAgICAgICJnaXRfYmxvYiI6ICI5NzNkMDM0YzU1NTU1ZWVjNGJkM2JjMDExNmNhNmVmOWIxZDc0YmQ1IgogICAgICB9LAogICAgICAiZXhwbG9yZXIvcmVnaXN0cnkubWpzIjogewogICAgICAgICJzaGEyNTYiOiAiNWMzNzVlYzczZTI1MzViYzY0NWIzMjFkYjVkYTA2MzU4Y2IzMGFhMzkxYzQ3ZmIyZWQ0NjY0MjFiYzk1ZGYyMiIsCiAgICAgICAgInNpemUiOiAyMDg4MCwKICAgICAgICAiZ2l0X2Jsb2IiOiAiYjQwMWVjNTk1MTNjZjdiMDA2MmM3YmJkMjY1NzkzYzljMGQ2MmFiNCIKICAgICAgfSwKICAgICAgImV4cGxvcmVyL3NwaXNvdm5hLmNzcyI6IHsKICAgICAgICAic2hhMjU2IjogIjA3ODlmZDY4NzJiYzA4YzYzNjVjOThiYzI4ZDZmNjhmMzM0ZTM2YWUxNjZhNmFjN2NhMGYxZTdjZDI4MzAwMjkiLAogICAgICAgICJzaXplIjogMjM0NDcsCiAgICAgICAgImdpdF9ibG9iIjogIjE4NWMxMmJhMGMwNTA3NDM0YjA3YmY1OWUyNDk5OGE3OWQ3Nzg4OWQiCiAgICAgIH0sCiAgICAgICJleHBsb3Jlci90aGVtYXRpYy5tanMiOiB7CiAgICAgICAgInNoYTI1NiI6ICJlYjJkMDVmYjFhYzE5OTM2ZTkwNjU4NGRhMmJlNTBmN2U2ZDFjZDUxZjIxYjlkZDY2YzQwMzI2YjIyYmYxMTNiIiwKICAgICAgICAic2l6ZSI6IDgyOTA0LAogICAgICAgICJnaXRfYmxvYiI6ICIyOTdhOTVjOTJjNDQ5YzNlM2M0ZTE2YjVmM2QxZDQwNDgzNjQ4YzJiIgogICAgICB9LAogICAgICAiaG9tZS1sYXlvdXQuY3NzIjogewogICAgICAgICJzaGEyNTYiOiAiNTc0MTQ1MDQ3OGNjMWJjMjk2MWYxNTg0ZTJkNjYzYTU5ZGY0Yjk3MjU5ODZhYmNjMTNjMDEwZmI4MTYwYmE3NCIsCiAgICAgICAgInNpemUiOiAzMDIwNiwKICAgICAgICAiZ2l0X2Jsb2IiOiAiZmNiOGE2ZmJkYjkxMjUzYjkwY2NhZGU3NjVmN2JmNTI4ZTc5NWE5YiIKICAgICAgfSwKICAgICAgImluZGV4Lmh0bWwiOiB7CiAgICAgICAgInNoYTI1NiI6ICJkZjU5MmZkOWI1OTM5NmVlZTI2MDM2OTViODBlZTJkMTY0MTY4YzQ3NGY0MTllODM1NTY0NzhlZGJkN2M1YmQ3IiwKICAgICAgICAic2l6ZSI6IDc1Mzk0MywKICAgICAgICAiZ2l0X2Jsb2IiOiAiYjVmZGE2NzcyZmNjNDg1YmJiZDE5YjQ0MWQwNzNmOWVhYWM4ZDlhMCIKICAgICAgfSwKICAgICAgImxpdmUtZG9ja2V0cy5qcyI6IHsKICAgICAgICAic2hhMjU2IjogIjdjYWRjYjg4ZDI5N2M2MjZhZjkwYzc1YjRlMDkzMGJiNTM0N2JiMDVmMjVkY2U1MDMwYTc3NDYzOGE3MWZkNGYiLAogICAgICAgICJzaXplIjogMTc4NTgsCiAgICAgICAgImdpdF9ibG9iIjogImZjMDg5NTk0ODg5MTdhZmNhZjk4YzI2YjkwZWVhZmVmY2VmNzUzY2QiCiAgICAgIH0sCiAgICAgICJuZXdzLzE1MTIyMDI2LTAxNC5odG1sIjogewogICAgICAgICJzaGEyNTYiOiAiMGM3NGQzM2Q1NzA0YTc5OGIxYzk4NTRkZjM2YjgyYmRmYjlkZTg5ZTU5OTdmMWU1YTc5YTBhOTU0MWI0MTQ4YyIsCiAgICAgICAgInNpemUiOiA3OTAxOSwKICAgICAgICAiZ2l0X2Jsb2IiOiAiNTQwYTAzOGExYjA4NzEzNTRmMjUwZDExNTUzNzcyM2NhYTFlZGE2YyIKICAgICAgfSwKICAgICAgIm5ld3MvaW5kZXguaHRtbCI6IHsKICAgICAgICAic2hhMjU2IjogIjQyNWZlOTIwYzk2OGE5NmVkMWM5ZjEwZjhmODQwZGQzYjIxNTY1ZGQ2MmNkY2YyZWRjYzA1N2ExYjVmNmVhZGEiLAogICAgICAgICJzaXplIjogMjY2MDcsCiAgICAgICAgImdpdF9ibG9iIjogImU1MDA1N2FkZWE4YTViNTAwYzk0NmE4Y2NmMzY4MzUzYTdjZjU2NjgiCiAgICAgIH0sCiAgICAgICJzaXRlLXNlYXJjaC5qcyI6IHsKICAgICAgICAic2hhMjU2IjogIjU3MTc1YjFmNmViYjI0NTJkZWU4NGZhMDY5NDVlNzA2ZTE0NTFjMDRmNDM4MjllZDQwODhmNzcwNzU5OWU0YzkiLAogICAgICAgICJzaXplIjogMzk1OSwKICAgICAgICAiZ2l0X2Jsb2IiOiAiOGEwYzkwNjE2MmM0MzU1ZjQ0MDM2ODVhOTJmYjRjNzBlYWM0ZmJiMiIKICAgICAgfSwKICAgICAgInpwcmF2eS8xNTEyMjAyNi0wMTQuaHRtbCI6IHsKICAgICAgICAic2hhMjU2IjogImIxZTg0ZTEwOWZiZjJkYTQ4YTE0MjNhNjgyMWM1ODUwMzI1ZjBiNWQzNGIyNTY5ZTg4MjU4OTQ5YjRhMTUwMjciLAogICAgICAgICJzaXplIjogNzYzOTYsCiAgICAgICAgImdpdF9ibG9iIjogIjljZjdmZTdlYmMwNDFiMzY3M2EyODVlNmYwNDYwOTk2ZGE2NjVhMGQiCiAgICAgIH0sCiAgICAgICJ6cHJhdnkvaW5kZXguaHRtbCI6IHsKICAgICAgICAic2hhMjU2IjogIjE3NWIxMDVjMjFjNGQ3ZWYyY2EyNzk1NjBhMjAwMDQ1NmE4ZmI4OGUwNmYyYjM0ZTkzMmVlYmMyMjRhZDY3ZTAiLAogICAgICAgICJzaXplIjogMjY5NzEsCiAgICAgICAgImdpdF9ibG9iIjogIjRhYWRiNDU5YzhhZDU4ODAxZTA0NzdhZjVmMjcyYjY1MjI0OWM2ZTEiCiAgICAgIH0KICAgIH0KICB9LAogICJydW50aW1lX21vZHVsZV9zaGEyNTYiOiAiZTFhYTdmOThiZjA0YTBmNzc1YzEyODJjYjU1MDY2YmNmYjA5ZTI2NDBhN2NlMTk3MTI3NzU4OTYxZWRlOTgzMiIKfQ==")
RECEIPT=json.loads(RECEIPT_RAW)
BASE="a"*40
AFTER="b"*40
class Sync:
    DIRECT_PUBLISH=".github/workflows/cannainsider-publish.yml"
    def __init__(self):
        self.run={"head_sha":m.REVIEW_SOURCE,"event":"workflow_dispatch","run_attempt":1}
        self.job={"id":160056562598,"name":"relation-review","conclusion":"success","steps":[{"name":n,"conclusion":"success"} for n in ("Validate exact read-only inputs; no publication or recovery options","Capture authoritative D1 relation proof (GET and fixed SELECT only)","Retain sealed read-only relation proof (no raw D1 snapshot)")]}
        self.artifact={"id":m.REVIEW_ARTIFACT,"name":"cannainsider-relation-readonly-51773551412-1","size_in_bytes":len(PROOF_ZIP),"digest":"sha256:"+m.REVIEW_ZIP_SHA,"expired":False}
        self.zip=PROOF_ZIP;self.comparison={"status":"ahead"}
    def run_checked(self,run,path):
        assert (run,path)==(m.REVIEW_RUN,self.DIRECT_PUBLISH);return self.run
    def api(self,path,raw=False):
        if path=="compare/"+m.REVIEW_SOURCE+"..."+BASE:return self.comparison
        if path=="actions/runs/"+str(m.REVIEW_RUN)+"/jobs?per_page=100":return {"jobs":[self.job]}
        if path=="actions/runs/"+str(m.REVIEW_RUN)+"/artifacts?per_page=100":return {"total_count":1,"artifacts":[self.artifact]}
        if path=="actions/artifacts/"+str(m.REVIEW_ARTIFACT)+"/zip" and raw:return self.zip
        raise AssertionError(path)
class ExactTest(unittest.TestCase):
    def setUp(self):self.intent=m.exact_intent(BASE)
    def test_exact_20_and_three_paths(self):
        self.assertEqual(len(m.PRIOR),20);self.assertEqual(set(m.PRIOR),set(m.TARGET))
        self.assertEqual({p for p in m.PRIOR if m.PRIOR[p]!=m.TARGET[p]},m.CHANGED)
        self.assertEqual(len(m.SOURCE_PINS),10)
        text=sum(v["size"] for p,v in m.TARGET.items() if not p.endswith(".webp") and p!="data/institutions.json")
        self.assertEqual(text,2094805);self.assertEqual(2097152-text,2347)
    def test_intent(self):
        self.assertEqual(m.intent_check(self.intent,BASE),self.intent)
        for key,value in (("production_authority",True),("prior_receipt_run",1),("r498_data_review_run",1),("r498_target_manifest_sha256","f"*64),("r498_data_review_sha256","f"*64),("extra","bad")):
            with self.assertRaises(ValueError):m.intent_check({**self.intent,key:value},BASE)
        with self.assertRaises(ValueError):m.intent_check(self.intent,"c"*40)
    def test_authenticated_proof(self):
        self.assertEqual(m.authenticate_data_proof(Sync(),base_sha=BASE),m.DATA_PROOF)
        s=Sync();s.comparison={"status":"diverged"}
        with self.assertRaises(ValueError):m.authenticate_data_proof(s,base_sha=BASE)
        self.assertEqual(m.digest(m.authenticate_data_proof(Sync(),raw_result=True)),m.REVIEW_PROOF_SHA)
    def test_proof_rejects_replaced_or_expired(self):
        for stage,k,v in (("run","head_sha","a"*40),("run","run_attempt",2),("job","conclusion","skipped"),("job","steps",[]),("artifact","id",1),("artifact","expired",True),("artifact","digest","sha256:"+"0"*64)):
            s=Sync();getattr(s,stage)[k]=v
            with self.assertRaises(ValueError):m.authenticate_data_proof(s)
        s=Sync();s.zip=PROOF_ZIP[:-1]+bytes([PROOF_ZIP[-1]^1])
        with self.assertRaises(ValueError):m.authenticate_data_proof(s)
    def test_prior_receipt_and_pointer(self):
        anchor=m.receipt_anchor(self.intent,RECEIPT,RECEIPT_RAW,authenticated_run=m.PRIOR_RUN)
        release={"version":m.PRIOR_VERSION,"runtime_revision":m.PRIOR_RELEASE,"runtime_snapshot_sha256":m.PRIOR_SNAPSHOT,"scope":"d1-authoritative"}
        m.verify_release(anchor,release,self.intent)
        with self.assertRaises(ValueError):m.verify_release(anchor,{**release,"runtime_snapshot_sha256":"a"*64},self.intent)
        with self.assertRaises(ValueError):m.receipt_anchor(self.intent,RECEIPT,RECEIPT_RAW+b" ",authenticated_run=m.PRIOR_RUN)
        with self.assertRaises(ValueError):m.receipt_anchor(self.intent,RECEIPT,RECEIPT_RAW,authenticated_run=1)
    def test_audit_proof_exact(self):
        source=AFTER;digest="c"*64
        proof={"source_sha":source,"payload_sha256":digest,"prior_worker_version":m.PRIOR_VERSION,"prior_release_sha":m.PRIOR_RELEASE,"prior_receipt_run":m.PRIOR_RUN,**m.receipt_anchor(self.intent,RECEIPT,RECEIPT_RAW,authenticated_run=m.PRIOR_RUN)}
        self.assertEqual(m.verify_audit_proof(proof,source,digest),proof)
        for k,v in (("source_sha",BASE),("r498_target_canonical_sha256","a"*64),("r498_data_review_artifact_id",1),("prior_public_hashes",{}),("production_authority",True),("payload_sha256","d"*64)):
            with self.assertRaises(ValueError):m.verify_audit_proof({**proof,k:v},source,digest)
    def test_source_path_delta_is_exact(self):
        expected={*m.SOURCE_PINS,m.INTENT}
        def verify(paths):
            def git(repo,*args):
                self.assertEqual(args,("diff","--name-only","--no-renames","-z",BASE,AFTER))
                return b"".join(p.encode()+b"\0" for p in sorted(paths))
            return m.verify_source(Path("."),BASE,AFTER,self.intent,git,lambda *a:b"not real",lambda *a:None)
        with patch.object(m,"asset",lambda *a:None):
            self.assertEqual(verify(expected),self.intent)
            for paths in (expected|{"web/index.html"},expected-{"web/explorer/app.mjs"}):
                with self.assertRaises(ValueError):verify(paths)
        with self.assertRaises(ValueError):verify(expected)
    def test_asset_pin_all_three_identities(self):
        raw=b"exact";pin={"sha256":m.digest(raw),"git_blob":m.git_blob(raw),"size":len(raw)}
        m.asset(raw,pin,"x")
        for changed in ({**pin,"size":9},{**pin,"sha256":"a"*64},{**pin,"git_blob":"a"*40}):
            with self.assertRaises(ValueError):m.asset(raw,changed,"x")
    def test_project_rejects_missing_inventory_and_old_bytes(self):
        def read(p):return b"wrong"
        for paths in (list(m.PRIOR)[:-1],list(m.PRIOR)):
            with self.assertRaises(ValueError):m.project(paths,self.intent,RECEIPT,RECEIPT_RAW,read,read,read,lambda *a:b"wrong",read,authenticated_run=m.PRIOR_RUN)
    def test_wrong_public_bodies(self):
        with self.assertRaises(ValueError):m.verify_public({}, {})
        with self.assertRaises(ValueError):m.verify_public({}, {h:{k:b"wrong" for k in m.PUBLIC_HASHES} for h in m.HOSTS})
if __name__=="__main__":unittest.main()
