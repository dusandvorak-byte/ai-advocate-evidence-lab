"""Regression for reviewed metadata only: no network or publication authority."""
import copy
import importlib.util
import json
from pathlib import Path
import unittest

HERE=Path(__file__).resolve().parent
def mod(name,p):
    spec=importlib.util.spec_from_file_location(name,p);x=importlib.util.module_from_spec(spec);spec.loader.exec_module(x);return x
contract=mod('party_capsule',HERE.parent/'ops/release-pipeline/publisher_capsule.py')

# This exact fixture is public-source provenance: four source-addressed institutions;
# the fifth is confirmed by the author, not proof of dispatch/delivery.
CHANGES=[{'id': 'doc-cz-2026-12-16-uoou-05032-26-8', 'sha256': 'dbfc5779423e42a1434012f2b50daeb0df28edf69fef4c4f25f8159c7c370581', 'recipient_id': 'CZ-DD', 'issue_date': '2026-12-16', 'pdf': '/documents/2026-12-16/2026-12-16-uoou-05032-26-8.pdf'}, {'id': 'doc-cz-2026-12-14-msp-stav-ctyr-spz', 'sha256': '452baecae1ee4a05648113c7b8423e1e987a64f91391ae070aa98ae090ab34b6', 'author_cs': 'Dušan Dvořák', 'author_en': 'Dušan Dvořák', 'issue_date': '2026-12-14', 'pdf': '/documents/2026-12-14/2026-12-14-msp-stav-ctyr-spz.pdf'}, {'id': 'doc-cz-dd-2026-12-14-adventni-podani-os-osz-gibs-pcr', 'sha256': '293c7514c1fcb1dd4fd7ed4d2285b51320c5dba4aed3ac32127cfc9390c3b43d', 'author_cs': 'Dušan Dvořák', 'author_en': 'Dušan Dvořák', 'issue_date': '2026-12-14', 'pdf': '/documents/2026-12-14/adventni-podani-verejna-kopie.pdf', 'recipients': [{'institution_id': 'CZ-PCR-KRPO', 'role': 'primary', 'reference': 'KRPM-155553-3/ČJ-2026-141271; KRPM-100092/ČJ-2026-1412UO', 'unit_cs': 'Územní odbor Prostějov, oddělení obecné kriminality'}, {'institution_id': 'CZ-GIBS', 'role': 'simultaneous', 'reference': 'GI-3794/ČJ-2026-840502-P'}, {'institution_id': 'CZ-OS-PRO', 'role': 'simultaneous', 'reference': '15 Nt 3103/2026; 15 Nt 3104/2026; 15 Nt 3105/2026; 15 Nt 3106/2026'}, {'institution_id': 'CZ-OSZ-PV', 'role': 'simultaneous', 'reference': '1 ZT 11/2010; ZN 4/2026'}, {'institution_id': 'CZ-MSP', 'role': 'simultaneous', 'reference': 'MSP-898/2026-OP-OSV/16', 'basis': 'owner_attestation'}]}]
IDS={"CZ-DD","CZ-PCR-KRPO","CZ-GIBS","CZ-OS-PRO","CZ-OSZ-PV","CZ-MSP"}
def fixture():
    records=[]
    for i,r in enumerate(CHANGES):
        d={"id":r["id"],"issue_date":r["issue_date"],"document_type":"state_record" if i==0 else "user_submission",
           "submission_side":"incoming_from_state_or_public_institution" if i==0 else "outgoing_from_user_or_alliance",
           "public":{"pdf":r["pdf"][1:],"sha256":r["sha256"],"verification_status":"published"}}
        if i==1:d["justice_slalom"]={"recipients":[{"institution_id":"CZ-MSP","role":"primary"}]}
        records.append(d)
    return {"documents":records}
def cap(changes=CHANGES):return {"documents":[],"recipient_corrections":changes}
class ReviewPartyTests(unittest.TestCase):
    def test_exact_scope_three_records_five_roles(self):
        old=fixture();target=contract.recipient_corrected_registry(cap(),old,IDS)
        self.assertEqual(contract.verify_recipient_correction(cap(),old,target,IDS),"recipient_metadata_only")
        self.assertEqual([r["public"] for r in old["documents"]],[r["public"] for r in target["documents"]])
        self.assertEqual(target["documents"][1]["justice_slalom"],old["documents"][1]["justice_slalom"])
        self.assertEqual(len(target["documents"][2]["justice_slalom"]["recipients"]),5)
        self.assertEqual(target["documents"][2]["justice_slalom"]["recipients"][4]["basis"],"owner_attestation")
    def test_changed_author_recipient_and_basis_not_admitted(self):
        for mutate in [lambda c:c[0].update(recipient_id="CZ-MSP"),lambda c:c[1].update(author_cs="someone else"),lambda c:c[2]["recipients"][4].pop("basis"),lambda c:c[2]["recipients"].pop()]:
            changed=copy.deepcopy(CHANGES);mutate(changed)
            with self.assertRaises(ValueError):contract.validate_recipient_corrections(changed)
    def test_no_overwriting_and_exact_hash(self):
        old=fixture();old["documents"][2]["justice_slalom"]={"recipients":[{"institution_id":"CZ-MSP"}]}
        with self.assertRaises(ValueError):contract.recipient_corrected_registry(cap(),old,IDS)
        old=fixture();old["documents"][1]["public"]["sha256"]="f"*64
        with self.assertRaises(ValueError):contract.recipient_corrected_registry(cap(),old,IDS)
    def test_offscope_rejected(self):
        old=fixture();target=copy.deepcopy(contract.recipient_corrected_registry(cap(),old,IDS))
        target["documents"][0]["issue_date"]="2026-01-01"
        with self.assertRaises(ValueError):contract.verify_recipient_correction(cap(),old,target,IDS)
        with self.assertRaises(ValueError):contract.recipient_corrected_registry(cap(),old,IDS-{"CZ-GIBS"})
if __name__=="__main__":unittest.main()
