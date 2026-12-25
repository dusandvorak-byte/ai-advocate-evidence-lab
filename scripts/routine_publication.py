"""Routine append: authenticated prior public tree, exact new copies, shared surfaces.

Not a private-intake or publication-authorization mechanism. No implicit
full reconstruction. Unsupported source changes require explicit recovery.
"""
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile

from pdf_audit_incremental import trusted_origin
from publication_redaction import verified_private_policy_identity
from pdf_transform_snapshot import audit_index
import publication_repair as repair
from historical_validation_metadata import restore as restore_historical_validation_metadata

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "project-memory/document-sources.json"
REGISTRY = "project-memory/documents-2026.json"
TRANSLATIONS = "project-memory/english-godot-translations.json"
HARDENING = "project-memory/privacy-hardening-report.json"
RECONCILIATION = "project-memory/pdf-reconciliation-report.json"
DECEMBER = ".release/pending/december-five-exact-review.json"
TRUSTED_WORKFLOW = ".github/workflows/trusted-pdf-shard-diagnostic.yml"
# Permit only the exact deletion of the unused experimental artifact steps.
# All other changes to the authoritative workflow remain recovery-only.
EXPERIMENTAL_BASELINE_BLOCK = b"      # Optional evidence for the incremental experiment; absence is never\n      # permission to skip the authoritative audit or publication checks.\n      - name: Create baseline byte evidence (experimental)\n        id: incremental_baseline\n        continue-on-error: true\n        run: |\n          set -euo pipefail\n          node scripts/baseline-release-evidence.mjs --create release-site review-artifacts/release-evidence-audit.json review-artifacts/incremental-baseline.json review-artifacts/audited-registry-index.json\n      - name: Upload baseline byte evidence (experimental)\n        if: steps.incremental_baseline.outcome == 'success'\n        continue-on-error: true\n        uses: actions/upload-artifact@v4\n        with:\n          name: incremental-baseline-${{ github.sha }}\n          path: |\n            review-artifacts/incremental-baseline.json\n            review-artifacts/audited-registry-index.json\n          if-no-files-found: error\n          retention-days: 7\n"
OPERATIONAL = {".release/evidence-lab-publication-authorization.json",
               "ops/whole-tree-reuse/refresh-request.json"}
# Auditing implementation and isolated test changes do not modify the
# already-authenticated public tree. The current final scanner, exact registry,
# byte inventory, policy authentication and final release gates still run.
# Explicit paths/statuses only: never allow source/policy/document edits,
# arbitrary Python files, deletions or renames through this exception.
AUDIT_ONLY_DELTA = frozenset({
    ("M", ".github/workflows/pdf-audit-ledger-shadow.yml"),
    ("M", "scripts/pdf_audit_engine_fingerprint.py"),
    ("M", "scripts/pdf_audit_incremental.py"),
    ("A", "scripts/pdf_final_audit_identity.py"),
    ("M", "scripts/pdf_final_audit_identity.py"),
    ("A", "test/pdf-final-audit-identity.test.py"),
    ("M", "test/pdf-final-audit-identity.test.py"),
    ("M", "scripts/audit-release-evidence-2026-11-13.py"),
    ("M", "test/publication_redaction.test.py"),
    ("M", "scripts/routine_publication.py"),
    ("M", "ops/whole-tree-reuse/test_routine_publication.py"),
    ("A", "scripts/publication_repair.py"),
    ("M", "scripts/publication_repair.py"),
    ("A", "ops/whole-tree-reuse/test_publication_repair.py"),
    ("M", "ops/whole-tree-reuse/test_publication_repair.py"),
    ("A", "scripts/publication_queue.py"),
    ("M", "scripts/publication_queue.py"),
    ("A", "docs/two-publication-lanes.md"),
    ("M", "docs/two-publication-lanes.md"),
})
# Reviewed presentation-only change from PR #416. Exact Git blobs, not a
# wildcard for renderer or arbitrary source changes. The authenticated tree,
# immutable PDF inventory, exact registry history and final gates still run.
PRESENTATION_DELTA = {
    ("M", "scripts/finalize-public-labels.mjs"): ("ab532d044499afaf8a8335d74574bc561663122e", "31642cec6bef69b866c67c4e86bf3e9b39c41e0a"),
    ("A", "scripts/render-latest-records.mjs"): (None, "695ea5d58360cd57a1a239797eea5d711f66f199"),
    ("A", "scripts/render-latest-records.test.mjs"): (None, "f73d1585958a17ac8f01aa6a4d69315b64f2436b"),
    ("M", "scripts/validate-public-navigation.mjs"): ("56d7dfe33ffdd72d56d0c418b4db3b1f2f1327fd", "8e465a1b5157184fb013133dc2f65888c6699143"),
    ("M", "test/validate-public-navigation.test.mjs"): ("34d00b67e27ed4f67304229398d16d99fe3e4491", "4923d2a94ebe6245a4116d3694bc1dc95a482b20"),
    ("M", "scripts/validate-live-dockets-contract.mjs"): ("a299e630de675c61a9e0c673c48e5da99398815d", "48ba7c80d7496f38fde60006ad0de7720d52ec7d"),
}
# Exact reviewed cache preflight and concurrency change. No wildcard for workflow changes.
CACHE_PREFLIGHT_DELTA = {
    ('M', '.github/workflows/trusted-pdf-shard-diagnostic.yml'): ('3c73419aad0a11411a4db577ecff0199aa32ed9a', '70fd275f66c5c062e3ecf55bd187da4402e80034'),
    ('A', 'ops/release-pipeline/cache_coverage.py'): (None, '6fc920cf9c9add2b3d3fe9810d4d52e8c9525015'),
    ('A', 'ops/release-pipeline/check-cached-pdf-coverage.sh'): (None, 'ffa4e9de5f40d00ea189a357ef8edf048ae692bb'),
    ('A', 'ops/release-pipeline/test_cache_coverage.py'): (None, 'baa7780e173b95f582a5a23f1cdb16246b2f0cba'),
}
# Exact reviewed date-semantics changes; never a general renderer exemption.
ATTACHMENT_DATE_DELTA = {
    ("M", "scripts/build-dynamic-chronology.mjs"): ("8f31b028ff1c7e75a1f47960c225be2f29922749", "d4cdd72002cd785545e4829c8d69e4c9c791649a"),
    ("M", "scripts/finalize-state-attachment-surfaces.mjs"): ("a858921d7dbc5a57b62ac42b18ee8077a1fbd885", "3664d8ff5f94f6f1e8e7962a9820705dcd063aaa"),
    ("M", "test/recent-record-metadata.test.mjs"): ("734be417f057891d56551bef9cc4c96986b6f090", "eec859459141a485d777e15647a8b8b27e2debc3"),
    ("M", "project-memory/document-schema.json"): ("112068552daad75ee1c9c2073257c6aebadee65b", "9020c6d5b5172fdb83fcc1372e04dbfec52bc943"),
    ("A", "scripts/attachment-record-date.mjs"): (None, "7d23b77b18e138ef0c98a7dbae1236363f22ce12"),
}
# Reviewed signed-original audit migration, exact old/new blobs.
SIGNED_ORIGINAL_AUDIT_DELTA = {('M', 'scripts/audit-release-evidence-2026-11-13.py'): ('2933d24a47621a7c0cef502a4ec371ad1a88f309', '20840930c467572a5922b944e7752ad1538332a0'), ('M', 'scripts/audit-release-evidence-sliced.py'): ('1d6f5ef930553abd6b8f9925fbbf0b0ecb59aca8', 'fec32548179f07e05671c29db48ebe996bc369ac'), ('M', 'scripts/pdf_transform_snapshot.py'): ('4ba05db99ade40f9a93bb6498e35801dab830eaf', 'ddc188dc1aa0095dc3d580e75c5b0e8f1352552e'), ('A', 'scripts/signed_original_revisions.py'): (None, 'fe90296dcd99a03ab1ba316df7d3cefa1e65785f'), ('A', 'test/signed_original_revisions.test.py'): (None, '55754e99bf577324e602dc3ab2e7a8e5d231a9d6')}
# Exact, independently reviewed presentation assets and reporting-only workflow.
# Never permit arbitrary JS/CSS or workflow edits through incremental restore.
PROJECTION_RELEASE_DELTA = {
    ("A", "tests/justice-slalom-projection.test.mjs"): (None, "a7d723dbb4884a15b8e26dd0dcd23edd56bd0016"),
    ("M", "web/justice-slalom-anchor.js"): ("22e598a2605c22fc23802493aee9cb8d5bb8b41a", "637fe99c4984af960fe327de20d55887d5a690e2"),
    ("A", "web/justice-slalom-live.mjs"): (None, "4296d1a3ef34d44d0f61c2003bd603c28343120b"),
    ("A", "web/justice-slalom-projection.mjs"): (None, "b72902564fd6cd6a6ebce897a6aa037cefca09e7"),
    ("M", "web/justice-slalom.css"): ("44948a2be800d95dbf11bc5998ff3ab8650e6050", "02afac50c04956a7c2a7c6966ce3ae8d492f7918"),
}
PUBLISH_SUMMARY_DELTA = {
    ("M", ".github/workflows/publish-gh-pages-branch.yml"): ("cedb015e6576c8dee4f9f9d4258eaa589e8f3a45", "bf1ab44b4a73283634747480a96a968c0180107f"),
}


# Exact reporting/readback-only migration from PR #439. The source audit
# must remain independent of live Cloudflare synchronization.
PRODUCTION_READBACK_DELTA = {
    ("M", ".github/workflows/publish-gh-pages-branch.yml"): ("bf1ab44b4a73283634747480a96a968c0180107f", "8a10a295dabd492b4f13e402f9b35567110f8cf9"),
    ("A", ".github/workflows/cannainsider-production-readback.yml"): (None, "418e25ec4839c4049158a0afbcf7680c8d5d4ea1"),
    ("A", "docs/authoritative-production-readback.md"): (None, "a712fecdfa0f87cd3916504f09844a078a5901e2"),
    ("A", "scripts/verify-cannainsider-production.mjs"): (None, "22f97754cf7f4a8730f66054ceb23b32af50da71"),
    ("A", "test/verify-cannainsider-production.test.mjs"): (None, "1f76f1a8312d0e89cfcf2c282d3ab9c800973fc2"),
}
# Older compatible baselines may predate the earlier reporting-only migration.
CUMULATIVE_PRODUCTION_READBACK_DELTA = {
    **PRODUCTION_READBACK_DELTA,
    ("M", ".github/workflows/publish-gh-pages-branch.yml"): (
        PUBLISH_SUMMARY_DELTA[("M", ".github/workflows/publish-gh-pages-branch.yml")][0],
        PRODUCTION_READBACK_DELTA[("M", ".github/workflows/publish-gh-pages-branch.yml")][1]),
}


# Exact cache-discovery-only maintenance; machine-facts engine and MACs unchanged.
CLOUD_CACHE_DISCOVERY_DELTA = {
    ("M", "ops/release-pipeline/restore_machine_facts.py"): ("ba26d6437120532e5442218473c5cc67c93261f2", "af400a685e727a8809504694f14aeb2a30d81118"),
    ("M", "ops/release-pipeline/test_restore_machine_facts.py"): ("9d4783d95363c073468a1c1cad8855e70a06d3d9", "67446b7cc7df01fa4789c0870350e59045ab440e"),
}


# Exact owner-manual machine-facts seed transport after ordinary #403.
# No machine-facts identities, final scanner, PDF bytes or release authority
# changed. Admit this one tested code transition from its exact baseline only.
OWNER_MANUAL_CACHE_SEED_BASE = "2ebb5325d1c1215ef957e7b329b54b2df3570ba6"
OWNER_MANUAL_SEED_ROUTINE_BASE_BLOB = "5d9da298b70ac1fb72a3807dbb18c714b361b489"
OWNER_MANUAL_SEED_ROUTINE_NORMALIZED_SHA256 = "0198efcf3d6f0d59cbcb9f7b8ba48acadbd298fa99e5e19b7ab4fcdbfb05f991"
OWNER_MANUAL_CACHE_SEED_DELTA = {
    ("M",'.github/workflows/trusted-pdf-shard-diagnostic.yml'): ('64314f299b5d42813bfcae7e9b020481b595a4e8','718f3d5aa5175864748b87fac92ec759f1c26257'),
    ("M",'ops/release-pipeline/restore_machine_facts.py'): ('af400a685e727a8809504694f14aeb2a30d81118','75cb991ed9bb06fa1608cabe993000f71d168e78'),
    ("M",'ops/release-pipeline/test_restore_machine_facts.py'): ('67446b7cc7df01fa4789c0870350e59045ab440e','15c3858c70667cce86766226fc5ebd6a91aa6a75'),
    ("M",'ops/whole-tree-reuse/test_routine_publication.py'): ('ab128e2af2ccb13c6eacd463a35407d66b019f59','285291a679932adf1ad0d97beb638d249cabac02'),
}


# Code-only final search and HTML metadata contract #596: the owner-approved
# 20 blobs plus this exact two-file audit admission amendment. No PDF, source
# registry, retained projection or authorization is admitted by this gate.
CODE596_BASE = "29cce32cd371ed698e0b9afce7fc3b73eb7bb884"
CODE596_PRE_REBIND_BASE = "2ebb5325d1c1215ef957e7b329b54b2df3570ba6"
CODE596_ORIGINAL = "ab01d4944ce33725b0c956d42968780509c0440d"
CODE596_REVIEWED_HEAD = "a32775b7aed0301c208b04fe5ceb434c669e4eea"
CODE596_ROUTINE_BASE_BLOB = "57c2928b5297dd4f21198140f7cbe1eb68d90e9c"
CODE596_TEST_PINS = ("285291a679932adf1ad0d97beb638d249cabac02", "e623bfe3ded778cdd9c2ebe212c3bc1a94d987d2")
CODE596_ROUTINE_NORMALIZED_SHA256 = "f0417d5d940e6b33dba4307f3da3ed3e28a3651ff76d402fcecb2a2785b6fad3"
CODE596_DELTA = {
    ('M', '.github/workflows/cannainsider-publish.yml'): ('61968a666ce41e88692ec2d412ddf8032322762b', '81f54b480c2f5ef022a0168b0b5b2e153c40d6a7'),
    ('M', 'cannainsider3/a10-same-worker-transaction.py'): ('3813ee673a0669e83e633fe7cc3d6346b05f7a8a', '339cf37002301b3e299c96c5775104c7a11b9eb0'),
    ('M', 'cannainsider3/activate-public-mirror.py'): ('621884bdcb06c0fa2f940811356673b297e53ef5', 'c9abdcab63b21859e1467f6ceca5f81127200ae2'),
    ('A', 'cannainsider3/editorial-final-search-contract.py'): (None, '43630fb3f243a8ffe645e31eb87100390de8e567'),
    ('M', 'cannainsider3/editorial-retained-payload.py'): ('5fae970bec7e48bbbbcbe7735e0b68feba7ba39a', 'd80e4e1d4a9ffdf2ffbbdf76849c7450cc0713a2'),
    ('M', 'cannainsider3/editorial-retained-payload.test.py'): ('a9fd64ec69b5a4ce693646f7d08b7a8529c54e7e', '84d864728c82059ce68d913332394178271583b5'),
    ('M', 'cannainsider3/editorial-retained-successor.py'): ('14b0d1e62fe731901d9ed22f328bb1e6a9a72508', 'dd26b36b3d7cc221211554cece8b1a18ed9cc239'),
    ('A', 'cannainsider3/final-search-variants/global-scroll.mjs'): (None, 'a047fdb5c9578d789509d903c92ae4a876c8fcd4'),
    ('A', 'cannainsider3/final-search-variants/global-scroll.test.source.mjs'): (None, '0c5d252e17de550f4c383919156f82404e46ae35'),
    ('A', 'cannainsider3/final-search-variants/runtime-godot.mjs'): (None, '58618e955f51b89cfe40fa350a5805f3f815d40a'),
    ('A', 'cannainsider3/final-search-variants/runtime-thematic.test.source.mjs'): (None, 'b98140129424234f8011b0e10d1b69529d8a80dc'),
    ('A', 'cannainsider3/html-link-metadata-transaction.py'): (None, '28190332324ecfbd85d0d1cdd0d1a59d4deaa306'),
    ('M', 'cannainsider3/prepare-retained-editorial-audit.py'): ('42066d319a6a13a1ffb5f8f60ec2dc15ad4c2d25', '529cd4a249a62ed3623f5ebfb8a210c04b28990a'),
    ('A', 'cannainsider3/site-search-assets.mjs'): (None, 'b8fc628933abd08bd5009188d8270d0da4582b5a'),
    ('M', 'cannainsider3/sync-public-mirrors.py'): ('8d198eab0bdcf2601c53a2b6175db2ceefa00266', '56b6cf07e546364c1fe2ef311bf303302456b322'),
    ('M', 'cannainsider3/test_a10_same_worker_transaction.py'): ('ec69848a42097513591761d24c548ba1167866c2', 'ed07364abb7cab8c3fa56ba083b074464bae749b'),
    ('A', 'cannainsider3/test_final_search_transport.py'): (None, 'c514d9973cd2fd3f3d32962797dd779a99438668'),
    ('A', 'cannainsider3/test_html_link_metadata_transaction.py'): (None, '6416ea4e79be8994784f3e197d9cf8de183351a6'),
    ('M', 'ops/release-pipeline/publisher_capsule.py'): ('58fa8f27ead387a54ed6ebd1895a406e14f2f7d5', '58ec22d01e17e53a93aa814c9147361f397f9190'),
    ('A', 'ops/release-pipeline/publisher_html_metadata.py'): (None, '960f90a262d7d779bf04c7935c8a35ea14323c68'),
}


# Exact HTML19 source-only review and diagnostic repair after #406.
# No PDF, production authorization, metadata write, or scanner waiver.
HTML19_BASE = "4edcbaf050e63b6f0764c7f5c842e0d80ed57bce"
HTML19_FIRST = "1f41853129f843eed62fcef33f23fdfc63effec7"
HTML19_FIX = "5afcbafb9fcb95f4b85e30c3e49d2c45bf793978"
HTML19_MERGE = "967fdb6e461d5f9ae75c469b9da017de6a8e1e75"
HTML19_REVERT = "4734438a78405ae641921d17408d39b27a85e183"
HTML19_SOURCE = "fe6cd10176ebbfcc5db7e2e74ff02d41ec8543ca"
HTML19_ROUTINE_BASE_BLOB = "a046816099f65d95e4c673f37532d3f1044ba04c"
HTML19_TEST_PINS = ("e623bfe3ded778cdd9c2ebe212c3bc1a94d987d2", "f0ad74e18e04b0b354d3b6bee5babf2b04f20b4a")
HTML19_ROUTINE_NORMALIZED_SHA256 = "3b169827334d0fdb42b8194462e37e5dcdced402c0ad681212110185b874db8d"
HTML19_DELTA = {
    ('A', '.release/cannainsider-source/html19-public-observations.json'): (None, 'b313e376b19450bebc1c4fbdd7b0988515fb6c2c'),
    ('A', '.release/cannainsider-source/html19-review-ledger.json'): (None, '245895aec69dba462889ecc7e761d194e56aa89a'),
    ('M', 'cannainsider3/html-link-metadata-transaction.py'): ('28190332324ecfbd85d0d1cdd0d1a59d4deaa306', '1678b39b0318caf44660354c4d255e32853882d9'),
    ('M', 'cannainsider3/test_html_link_metadata_transaction.py'): ('6416ea4e79be8994784f3e197d9cf8de183351a6', '3f32a9bedb7b4f76f600f6648a9ec183a2e8e7c9'),
}
HTML19_JSON = {k:v for k,v in HTML19_DELTA.items() if k[0]=="A"}
HTML19_CODE = {k:v for k,v in HTML19_DELTA.items() if k[0]=="M"}
# Exact diagnostic v2 code amendment after failed #531, no data change.
HTML19_DIAGNOSTIC_CODE = {
    ("M","cannainsider3/html-link-metadata-transaction.py"): ("1678b39b0318caf44660354c4d255e32853882d9","f568cf6e9a6ec948c01fa92f479940bf0b3f81c6"),
    ("M","cannainsider3/test_html_link_metadata_transaction.py"): ("3f32a9bedb7b4f76f600f6648a9ec183a2e8e7c9","55d4d2f27b939eafa4ba4649c607907733ed3b06"),
}
HTML19_COMBINED_DELTA = HTML19_JSON | {key:(old,HTML19_DIAGNOSTIC_CODE[key][1]) for key,(old,_) in HTML19_CODE.items()}
HTML19_REMOVE = {("D",k[1]):(new,old) for k,(old,new) in HTML19_JSON.items()}
HTML19_TRANSITIONS = (
    (HTML19_BASE,HTML19_FIRST,[HTML19_BASE],HTML19_JSON),
    (HTML19_FIRST,HTML19_FIX,[HTML19_FIRST],HTML19_CODE),
    (HTML19_FIX,HTML19_MERGE,[HTML19_FIRST,HTML19_FIX],{}),
    (HTML19_MERGE,HTML19_REVERT,[HTML19_MERGE],HTML19_REMOVE),
    (HTML19_REVERT,HTML19_SOURCE,[HTML19_REVERT],HTML19_JSON),
)


# Exact #408 ordinary baseline and byte-identical HTML19 source rebind,
# followed by only the reviewed pinned-provider-representation code amendment.
# No source metadata, PDF, scanner, or production authorization changes.
RUM19_BASE = "b8195584e961a0cf44fc890086a21e0bd47623cb"
RUM19_RESET = "17a1ccbdd9ac8433115dcb46ec600bf3b69f98c9"
RUM19_SOURCE = "c5757aa40c743d7bba0d33980f91f70c60f978c0"
RUM19_ROUTINE_BASE_BLOB = "67440ca8d828af3e0575b5773a9a5a219c563bd7"
RUM19_TEST_PINS = ("f0ad74e18e04b0b354d3b6bee5babf2b04f20b4a", "cacc6ed635d856af23db907214b51d214dbd79dc")
RUM19_ROUTINE_NORMALIZED_SHA256 = "98c23f0158ce42c4fce2d45a7de48c7e105f710ee46f76925aa850e5468cbe4c"
RUM19_CODE = {
    ("M","cannainsider3/html-link-metadata-transaction.py"): ("f568cf6e9a6ec948c01fa92f479940bf0b3f81c6","725df67f9b523070205167d8116cac97b745aca7"),
    ("M","cannainsider3/test_html_link_metadata_transaction.py"): ("55d4d2f27b939eafa4ba4649c607907733ed3b06","881aff9d18a16ad2161f8432a7bff2cca5497ce5"),
}


# Exact author-preserving bilingual navigation update, merged PR #458.
# Both old and new Git blob identities are bound to the verified audit base.
CHARTA_NAV_DELTA = {
    ("M", "web/en.html"): ("e24f541dd808631c7746d8e00c024ce1756ad905", "d288e312d1e2330e5e5382d685ced8ff3d4988b2"),
    ("M", "web/news-feed.js"): ("b89bbe58a212c58a5820395329116b1ca0921443", "b2689f114f767374b27094c30aa2f889c0aef570"),
    ("M", "web/news/index.html"): ("457e3366d4b6113981df20b43cf4c6d653928248", "b772020bc50a6cb89347dcce3a6fc5e43b6baa0b"),
    ("M", "web/zpravy/15122026-014.html"): ("96e08c73a299497c305297947fabd260016ac39d", "cdba29bf3c991c077a188c4a5cd65c73ef423718"),
    ("M", "web/zpravy/index.html"): ("125a17e3ba83398a745359f83077a3c6181ed018", "7f524b528bb0a06e9892ec6261f1578ccc831845"),
}
# The reviewed authority regression strengthened the cloud single-writer rule;
# it is not a general exception for changes to shared security tests.
AUTHORITY_REGRESSION_DELTA = {
    ("M", "test/production_write_authority.test.py"): ("b4f1393ae9d80a5d798b32785e5a720db7fd309b", "e874b44060a7b1c6a4051372ff547603b7e7d709"),
}


# Exact layout-only revision: both article inputs are pinned, whether the
# authenticated baseline predates or already contains the earlier navigation.
CHARTA_LAYOUT_DELTA = {
    ("M", "web/zpravy/15122026-014.html"): ("cdba29bf3c991c077a188c4a5cd65c73ef423718", "1d86764a401a86c1610a194af46cb7bfbd0a07e5"),
    ("M", "web/news/15122026-014.html"): ("d457993eb8b08f2769b8547ea8cc39452193f3d4", "ea8a2df2f6d19b45de476513c1407fa29f0446ee"),
}
CHARTA_NAV_LAYOUT_DELTA = {
    **CHARTA_NAV_DELTA,
    **CHARTA_LAYOUT_DELTA,
    ("M", "web/zpravy/15122026-014.html"): (
        CHARTA_NAV_DELTA[("M", "web/zpravy/15122026-014.html")][0],
        CHARTA_LAYOUT_DELTA[("M", "web/zpravy/15122026-014.html")][1]),
}
CHARTA_DELTAS = (CHARTA_NAV_DELTA, CHARTA_LAYOUT_DELTA, CHARTA_NAV_LAYOUT_DELTA)
CHARTA_ARTICLES = ("zpravy/15122026-014.html", "news/15122026-014.html")
CHARTA_GENERATED = frozenset(("en.html", "news/index.html", "zpravy/index.html"))
CHARTA_TRANSLATE = b'<script src="/ai-advocate-evidence-lab/auto-translate.js?v=20260817-1-fix-20260825-2255" defer></script>'


def reviewed_charta_paths(base,head,changes):
    """Match one exact complete delta; never admit partial or mixed variants."""
    all_paths={rel for delta in CHARTA_DELTAS for _,rel in delta}
    relevant=[entry for entry in changes if entry[1] in all_paths]
    for delta in CHARTA_DELTAS:
        if set(relevant)==set(delta) and exact_reviewed_delta(base,head,relevant,delta):
            return frozenset(rel for _,rel in delta)
    return frozenset()


def projection_assets(modified, *, verified_snow_paths=frozenset(), verified_a11_paths=frozenset(), verified_final_search_paths=frozenset(), verified_r498_paths=frozenset()):
    # Both seasonally modified source homepages already belong to TEMPLATES.
    # A full, exact retained web transaction was authenticated by the lineage
    # verifier before this point. It is not a partial Charter publication.
    snow_templates=frozenset(("web/index.html","web/en.html"))
    if verified_snow_paths:
        require(verified_snow_paths==frozenset(SNOW_PATHS)
                and verified_snow_paths<=set(modified)
                and all(rel[4:] in TEMPLATES for rel in snow_templates),
                "invalid verified seasonal template scope")
    else:
        snow_templates=frozenset()
    assets=set()
    if verified_a11_paths:
        require(verified_a11_paths==A11_LINEAGE_PATHS and verified_a11_paths<=set(modified)
                and not verified_snow_paths and len(A11_PROJECTION_ASSETS)==7
                and all(rel[4:] in TEMPLATES for rel in A11_HOME_TEMPLATES),
                "invalid verified A11 projection scope")
        snow_templates=A11_HOME_TEMPLATES
        assets.update(A11_PROJECTION_ASSETS)
    if verified_final_search_paths:
        require(verified_final_search_paths==FINAL_SEARCH_544_WEB_PATHS
                and verified_final_search_paths<=set(modified)
                and not verified_snow_paths and not verified_a11_paths
                and len(FINAL_SEARCH_544_ASSETS)==5,
                "invalid verified #544 projection scope")
        # Homepage and archive templates are already copied by TEMPLATES.
        # This is the complete reviewed final-search web delta, not a
        # partial Charter release. Keep all five changed non-template assets.
        snow_templates=frozenset(rel for rel in verified_final_search_paths if rel[4:] in TEMPLATES)
        assets.update(FINAL_SEARCH_544_ASSETS)
    if verified_r498_paths:
        require(verified_r498_paths==R498_553_WEB_PATHS and verified_r498_paths<=set(modified)
                and not (verified_snow_paths or verified_a11_paths or verified_final_search_paths)
                and {rel[4:] for rel in verified_r498_paths}==set(R498_553_ASSET_SHA),
                "invalid verified #553 projection scope")
        assets.update(R498_553_ASSET_SHA)
    paths={rel for _,rel in PROJECTION_RELEASE_DELTA}
    found=paths & set(modified)
    require(not found or found==paths,"incomplete reviewed projection delta")
    assets.update(rel[4:] for rel in found if rel.startswith("web/"))
    variants=tuple({rel for _,rel in delta} for delta in CHARTA_DELTAS)
    found=(set(modified)-snow_templates)&set.union(*variants)
    require(not found or found in variants,"incomplete reviewed Charter delta")
    assets.update(rel[4:] for rel in found)
    return tuple(sorted(assets))


def verify_projection_assets(root,templates,asset_paths,*,built=False,verified_final_search_paths=frozenset(), verified_r498_paths=frozenset()):
    """Exact restore first; verify the generated projection contract after build.

    Immutable JS/CSS remains byte-exact. Both authored HTML inputs remain
    byte-exact except the single known language-access injection. Generated
    landing/archive pages retain their precise Charter navigation and cards;
    all ordinary build, registry and PDF integrity checks remain mandatory.
    """
    def read(rel):
        p=root/rel
        require(p.is_file() and not p.is_symlink(),"nonregular reviewed projection asset")
        return p.read_bytes()
    if verified_final_search_paths:
        require(verified_final_search_paths==FINAL_SEARCH_544_WEB_PATHS
                and set(asset_paths)==FINAL_SEARCH_544_ASSETS,
                "#544 exact final-search projection scope differs")
    if verified_r498_paths:
        require(verified_r498_paths==R498_553_WEB_PATHS and not verified_final_search_paths
                and set(asset_paths)==set(R498_553_ASSET_SHA),"#553 exact projection scope differs")
        require(all(sha(templates[rel])==digest for rel,digest in R498_553_ASSET_SHA.items()),
                "#553 exact restored source bytes differ")
    for rel in asset_paths:
        current=read(rel)
        if built and verified_final_search_paths and rel=="explorer/index.html":
            # Ordinary finalizer build-language-access.mjs (exact historical
            # blob 10da9b1a62a0dcf0d5edbb3c6f62a948916af872) changes just the
            # single reviewed translation script version. Require both exact
            # before/after hashes and the exact replacement, not HTML cleanup.
            source=templates[rel]
            require(sha(source)==FINAL_SEARCH_544_EXPLORER_SOURCE_SHA
                    and source.count(FINAL_SEARCH_544_EXPLORER_TRANSLATION_BEFORE)==1
                    and FINAL_SEARCH_544_EXPLORER_TRANSLATION_AFTER not in source,
                    "#544 exact Explorer template differs")
            expected=source.replace(FINAL_SEARCH_544_EXPLORER_TRANSLATION_BEFORE,
                                    FINAL_SEARCH_544_EXPLORER_TRANSLATION_AFTER,1)
            require(sha(expected)==FINAL_SEARCH_544_EXPLORER_BUILT_SHA and current==expected,
                    "#544 Explorer exact translation version transform differs")
        elif not built or rel not in CHARTA_GENERATED|set(CHARTA_ARTICLES):
            require(current==templates[rel],"reviewed projection asset changed during restoration or build")
    if not built or not (set(asset_paths)&(CHARTA_GENERATED|set(CHARTA_ARTICLES))):
        return
    for rel in CHARTA_ARTICLES:
        source=templates[rel]
        require(source.count(b"</body>")==1 and source.count(CHARTA_TRANSLATE)<=1,
                "invalid Charter source template")
        expected=source if CHARTA_TRANSLATE in source else source.replace(b"</body>",CHARTA_TRANSLATE+b"</body>",1)
        require(read(rel)==expected,"Charter authored page changed during build")
    for rel,prefix in (("index.html","zpravy"),("en.html","news")):
        current=read(rel)
        link=b'data-nav-current-article href="'+prefix.encode()+b'/15122026-014.html"'
        require(current.count(b"data-nav-current-article")==1 and current.count(link)==1,
                "Charter current navigation missing or duplicated")
    for rel in ("news/index.html","zpravy/index.html"):
        pattern=rb'<article class="archive-item">(?:(?!</article>).)*REPORT 15122026-014(?:(?!</article>).)*</article>'
        expected=re.findall(pattern,templates[rel],re.S)
        require(len(expected)==1 and re.findall(pattern,read(rel),re.S)==expected,
                "Charter archive card changed or duplicated")

# Reviewed bounded restore orchestration: exact code and workflow bytes.
# No change to machine-fact identity, MAC validation or authoritative scan.
MULTI_CONTEXT_CACHE_DELTA = {
    ("M", ".github/workflows/trusted-pdf-shard-diagnostic.yml"): ("70fd275f66c5c062e3ecf55bd187da4402e80034", "f7bacb12879eb5535b6e870dce1f6fd13925d08c"),
    ("A", "ops/release-pipeline/restore_machine_facts.py"): (None, "ba26d6437120532e5442218473c5cc67c93261f2"),
    ("A", "ops/release-pipeline/test_restore_machine_facts.py"): (None, "9d4783d95363c073468a1c1cad8855e70a06d3d9"),
}
# The prior exact cache preflight migration may still be part of a cumulative
# delta from an older verified baseline. Bind its original workflow blob to
# the new exact final blob, and require every old/new migration file.
CUMULATIVE_MULTI_CONTEXT_CACHE_DELTA = {
    **CACHE_PREFLIGHT_DELTA,
    **MULTI_CONTEXT_CACHE_DELTA,
    ("M", ".github/workflows/trusted-pdf-shard-diagnostic.yml"): (
        CACHE_PREFLIGHT_DELTA[("M", ".github/workflows/trusted-pdf-shard-diagnostic.yml")][0],
        MULTI_CONTEXT_CACHE_DELTA[("M", ".github/workflows/trusted-pdf-shard-diagnostic.yml")][1]),
}

# Exact, independently reviewed private intake transport from PR #396.
# It does not participate in building the public tree or authorizing publication.
PRIVATE_INTAKE_DELTA = {
    ("A", "scripts/private-drive-intake-adapter.py"): (None, "c550b977e77f05aba0b680634afb9d3eac7a63f2"),
}

# Exact two-file preflight maintenance from PR #451; no public-tree changes.
BOUNDED_CACHE_RECOVERY_DELTA = {
    ("M", "ops/release-pipeline/cache_coverage.py"): ("6fc920cf9c9add2b3d3fe9810d4d52e8c9525015", "e207bdfb35a78f47d0434d8a770456a75f954725"),
    ("M", "ops/release-pipeline/test_cache_coverage.py"): ("baa7780e173b95f582a5a23f1cdb16246b2f0cba", "d68fb38ec5a5e77448903e4b415c24efb344bf68"),
}

SUPPLEMENT = re.compile(r"project-memory/documents-2026-supplement-[a-zA-Z0-9-]+\.json")
PDF_PATH = re.compile(r"web/documents/\d{4}-\d{2}-\d{2}/[a-zA-Z0-9_-]+\.pdf")
HEX = re.compile(r"[0-9a-f]{64}")
SHA = re.compile(r"[0-9a-f]{40}")
TEMPLATES = ("index.html","en.html","kc/index.html","kc/en.html",
             "zpravy/04082026-010.html","news/04082026-010.html",
             "zpravy/index.html","news/index.html","zpravy/07082026-011.html",
             "zpravy/15122026-014.html","news/15122026-014.html")

# Two exact known audited source commits differ only in reviewed guard/audit
# implementation, not public content. Permit this initial migration once.
MIGRATION_BASE = "cfa0c0b636ffd8fc7fcdebdfb8ca3de036cd3f95"
# One-time reviewed boundary between the last authenticated legacy public tree
# and the merged Publisher/CannaInsider 3.0 + bilingual Charta article state.
# This is an exact commit identity, never a path wildcard.
PUBLISHER3_BOUNDARY_SOURCE = "fb885e281c61c2d6942232f62e06691c356ac8de"
PUBLISHER3_BOUNDARY = "508d7c7637620391d015aa48fb64ea8562be4ed8"
PUBLISHER_WEB_CLASSIFIER_SOURCE = "bb69186dc6dd5fe3377f587f1f777eb9f58d5a78"
PUBLISHER_WEB_CLASSIFIER_BOUNDARY = "5b0aebee5fce77167079b6461ad095114994302f"
PUBLISHER_WEB_ASSETS_SOURCE = "dead0627804ecf89e198bdfaa9ab0fefa1041034"
PUBLISHER_WEB_ASSETS_BOUNDARY = "756aeeccbda76424a88e9e5eef1bdcf6c825d104"
DIRECT_PUBLISHER_SOURCE = "2fe6e584747dedd96f4e21969b1e30feff583d1c"
DIRECT_PUBLISHER_BOUNDARY = "3650016bef2473d1a68716790c528cac22d14cfb"
WEB_ONLY_PUBLISHER_SOURCE = "52ee7a344599c5f3aa57f6d855f2cb1bdf422ace"
WEB_ONLY_PUBLISHER_BOUNDARY = "aee12e957a8c9f598709edf1ece426eba017246d"
# Exact reviewed post-boundary navigation repair from PR #471. This is not a
# wildcard for JavaScript changes: both old and new Git blob identities bind it.
WEB_ONLY_INFRA_DELTA = {
    ("M", ".github/workflows/cannainsider-publish.yml"): ("ebb6cca970e8b8c6ab477ad634198ae21a533d8a", "340becbac4dc949499e5d31f73771d22fa20c957"),
    ("M", "cannainsider3/sync-public-mirrors.py"): ("e4b49f7508c048ff792346eef2c29067dd42ac25", "2638e6530e3e3928dfc0fa2383e092e9db2d16f6"),
    ("M", "cannainsider3/activate-public-mirror.py"): ("ac2cded723810b14583b801d782d5169d807ae66", "d5a1662208ad89769b4128563a017bc7d200be1a"),
    ("M", "cannainsider3/test_activate_public_mirror.py"): ("751a8f78d1cbb2564a686489ac44955734436193", "d6f1c846f3258744ac23a0267487c639e1e6fe5a"),
}
CURRENT_NAV_REPAIR_DELTA = {
    ("M", "scripts/sync-public-surfaces.mjs"): (
        "6e238ef3a5eae6f3da1ace4f6616b5c5436c1893",
        "c546b0755f068c38ae3347758c54b5383128b11a"),
}
# Exact reviewed Publisher fast-path classifier transition from PR #475.
PUBLISHER_WEB_CLASSIFIER_DELTA = {
    ("M", ".release/evidence-lab-publication-authorization.json"): ("fb295f0dae12979d82271e0ea7977c975c06fb84", "c576f0c6d997146bea1be6a81bb82c058aa52d75"),
    ("M", "cannainsider3/activate-public-mirror.py"): ("7cdc644489d596527f9eebf008ce456e3f4c7668", "ab9875febaa0b66f144827e3fb36e66c018260ce"),
    ("M", "cannainsider3/test_activate_public_mirror.py"): ("858c9c8d73567eaa4c722f24dfed821f527dbef7", "7020ae24aebaa9d1be1044cf52839d64f212d78f"),
}
LEGACY_BASELINES = {MIGRATION_BASE,"72fdd461f0582086bb0218025541348280a0410e","d234c552a9a9c59f24081f045f7712dae1f2faca","bd57b6cb86d219ab035005c391bf0ef180f8febb","627413c8cb8ecd0b680e13bfe177dc496889760e"}
MIGRATION_DELTA = frozenset({("M",".github/workflows/publish-gh-pages-branch.yml"), ("M",".github/workflows/validate-evidence-lab-2.yml"), ("M","test/release-audit-poll.test.py"), ("M","test/workflow_git_lineage_binding.test.py"), ("M","scripts/routine_publication.py"), ("A","ops/release-pipeline/select_release.py")})

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def file_sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def load(p):
    return json.loads(p.read_bytes())

def dump(p,value):
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def git(*args):
    return subprocess.check_output(["git","-C",str(ROOT),*args],timeout=60)

def git_json(commit,rel):
    return json.loads(git("show",commit+":"+rel))

def changes_between(base,head):
    parts=git("diff","--name-status","-z","--no-renames",base,head).split(b"\0")
    require(parts[-1]==b"" and len(parts)%2==1,"invalid source delta")
    return [(parts[i].decode("ascii"),parts[i+1].decode("utf-8")) for i in range(0,len(parts)-1,2)]

def comparison_base(source,head):
    if source == WEB_ONLY_PUBLISHER_SOURCE:
        status=subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",WEB_ONLY_PUBLISHER_BOUNDARY,head],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode
        require(status in (0,1),"cannot establish reviewed web-only Publisher ancestry")
        if status == 0:
            return WEB_ONLY_PUBLISHER_BOUNDARY
    if source == DIRECT_PUBLISHER_SOURCE:
        status=subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",DIRECT_PUBLISHER_BOUNDARY,head],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode
        require(status in (0,1),"cannot establish reviewed direct Publisher ancestry")
        if status == 0:
            return DIRECT_PUBLISHER_BOUNDARY
    if source == PUBLISHER_WEB_ASSETS_SOURCE:
        status=subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",PUBLISHER_WEB_ASSETS_BOUNDARY,head],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode
        require(status in (0,1),"cannot establish reviewed Publisher web-assets ancestry")
        if status == 0:
            return PUBLISHER_WEB_ASSETS_BOUNDARY
    if source == PUBLISHER_WEB_CLASSIFIER_SOURCE:
        status=subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",PUBLISHER_WEB_CLASSIFIER_BOUNDARY,head],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode
        require(status in (0,1),"cannot establish reviewed Publisher classifier ancestry")
        if status == 0:
            return PUBLISHER_WEB_CLASSIFIER_BOUNDARY
    if source == PUBLISHER3_BOUNDARY_SOURCE:
        status=subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",PUBLISHER3_BOUNDARY,head],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode
        require(status in (0,1),"cannot establish Publisher 3 migration ancestry")
        if status == 0:
            return PUBLISHER3_BOUNDARY
    if source not in LEGACY_BASELINES:
        return source
    # A PR can start before MIGRATION_BASE and integrate it as a second
    # parent. Earlier first-parent commits are not descendants of the
    # corrected baseline and cannot be the reviewed migration boundary.
    commits=git("rev-list","--first-parent","--reverse",MIGRATION_BASE+".."+head).decode().splitlines()
    for commit in commits:
        status=subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",MIGRATION_BASE,commit],
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode
        require(status in (0,1),"cannot establish migration ancestry")
        if status!=0:
            continue
        # A reviewed PR may add its migration files over several commits.
        # Accept only prefixes of the exact reviewed delta, and select the
        # earliest complete boundary. Never absorb an unrelated change or
        # a later update into the migration exemption.
        changes=changes_between(MIGRATION_BASE,commit)
        delta=set(changes)
        require(len(changes)==len(delta) and delta<=MIGRATION_DELTA,
                "unexpected migration scope")
        if delta==MIGRATION_DELTA:
            return commit
    raise ValueError("complete integrated migration missing")

def is_experimental_cleanup(before,after):
    return (before.count(EXPERIMENTAL_BASELINE_BLOCK)==1 and
            before.replace(EXPERIMENTAL_BASELINE_BLOCK,b'',1)==after)

# Isolate only named, cloud-exclusive implementation paths from the legacy
# baseline comparison. Never ignore a public tree, policy, shared scanner,
# actual capsule, arbitrary directory, deletion or rename. Keep the existing
# audit gates for every remaining change.
CLOUD_ONLY_CODE = frozenset({
    ".github/workflows/cannainsider-publish.yml",
    "cannainsider3/activate-public-mirror.py",
    "cannainsider3/d1-runtime-state.py",
    "cannainsider3/prepare-archive-repairs.py",
    "cannainsider3/production-bindings.json",
    "cannainsider3/sync-public-mirrors.py",
    "cannainsider3/test_activate_public_mirror.py",
    "cannainsider3/wrangler.production.json",
    "cannainsider3/wrangler.d1.json",
    "ops/release-pipeline/publisher_capsule.py",
    "ops/release-pipeline/test_publisher_capsule.py",
    "scripts/private-drive-intake-adapter.py",
    "scripts/scoped_owner_v2.py",
    "test/test_private_drive_handoff.py",
    "test/d1_runtime_state.test.py",
    "docs/publisher-optimization-20261217.md",
})
CLOUD_ROUTING_WORKFLOW_BEFORE = frozenset({
    "f7bacb12879eb5535b6e870dce1f6fd13925d08c",
    "f76089963becae35690f4094fb33c845e1bf4828",
})
CLOUD_ROUTING_WORKFLOW_AFTER = "7d891d7cef25fa08e044d9bd816240c3a56978e8"


def legacy_source_delta(base, head, changes):
    require(len({rel for _, rel in changes}) == len(changes), "duplicate delta path")
    retained = []
    for status, rel in changes:
        if rel in CLOUD_ONLY_CODE and status in ("A", "M"):
            before, after = git("ls-tree", base, "--", rel), git("ls-tree", head, "--", rel)
            regular = rb"100644 blob [0-9a-f]{40}\t" + re.escape(rel.encode("utf-8")) + rb"\n"
            if ((status == "A" and before == b"") or
                    (status == "M" and re.fullmatch(regular, before))) and re.fullmatch(regular, after):
                continue
        if status == "M" and rel == TRUSTED_WORKFLOW:
            before, after = git("ls-tree", base, "--", rel), git("ls-tree", head, "--", rel)
            expected = lambda h: f"100644 blob {h}\t{rel}\n".encode()
            if before in {expected(h) for h in CLOUD_ROUTING_WORKFLOW_BEFORE} and after == expected(CLOUD_ROUTING_WORKFLOW_AFTER):
                continue
        retained.append((status, rel))
    return retained


# One exact code-only restoration bootstrap, never a document or capsule bypass.
ARCHIVE_RESTORE_BOOTSTRAP_BASE = "5a56d214d1de9a67642c1acf054008e4c718535d"
ARCHIVE_RESTORE_BOOTSTRAP_DELTA = "c6277a0c5883f6f9460c7b7ebc22b5e4b67a51abb939bdb41bc25e4d2826c26d"
ARCHIVE_RESTORE_BOOTSTRAP_PATHS = (
    ".github/workflows/cannainsider-publish.yml",
    "cannainsider3/activate-public-mirror.py",
    "cannainsider3/archive-restoration.mjs",
    "cannainsider3/restoration_contract.py",
    "cannainsider3/sync-public-mirrors.py",
    "cannainsider3/test_archive_restoration.py",
    "ops/release-pipeline/publisher_capsule.py",
    "scripts/routine_publication.py",
)

def exact_archive_restore_bootstrap(base,head,changes):
    if base!=ARCHIVE_RESTORE_BOOTSTRAP_BASE or not SHA.fullmatch(head):
        return False
    if len(changes)!=len(ARCHIVE_RESTORE_BOOTSTRAP_PATHS) or {p for _,p in changes}!=set(ARCHIVE_RESTORE_BOOTSTRAP_PATHS):
        return False
    if any(status not in ("A","M") for status,_ in changes):
        return False
    if git("rev-parse",head+"^1").strip()!=base.encode():
        return False
    rows=[]
    for path in sorted(ARCHIVE_RESTORE_BOOTSTRAP_PATHS):
        entry=git("ls-tree",head,"--",path)
        if not re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+rb"\n",entry):
            return False
        payload=git("show",head+":"+path)
        if path=="scripts/routine_publication.py":
            payload,n=re.subn(rb'(?m)^ARCHIVE_RESTORE_BOOTSTRAP_DELTA = "[0-9a-f]{64}"$',
                              b'ARCHIVE_RESTORE_BOOTSTRAP_DELTA = "'+b'0'*64+b'"',payload)
            if n!=1:return False
        rows.append([path,hashlib.sha256(payload).hexdigest()])
    return hashlib.sha256(json.dumps(rows,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()==ARCHIVE_RESTORE_BOOTSTRAP_DELTA

def cloud_only_push(base, head):
    """No-secret preflight for the actual push, not an audit or approval.

    Unknown ancestry, empty changes, nonregular files, deletions, shared
    code and any inspection error must run the existing legacy audit.
    """
    if not (SHA.fullmatch(base) and SHA.fullmatch(head)
            and base != "0"*40 and base != head):
        return False
    try:
        if git("rev-parse","HEAD").decode().strip() != head:
            return False
        git("merge-base","--is-ancestor",base,head)
        changes = changes_between(base,head)
        if exact_archive_restore_bootstrap(base,head,changes):return True
        if archive_restore_authorization_delta(base,head,changes):return True
        return bool(changes) and all(rel in CLOUD_ONLY_CODE for _,rel in changes) and not legacy_source_delta(base,head,changes)
    except (OSError, ValueError, UnicodeError, subprocess.SubprocessError):
        return False


def exact_reviewed_delta(base,head,changes,expected_delta):
    paths={rel for _,rel in expected_delta}
    actual={x for x in changes if x[1] in paths}
    if not actual:
        return False
    if actual!=set(expected_delta):
        return False
    for (_,rel),(before,after) in expected_delta.items():
        for commit,digest in ((base,before),(head,after)):
            expected=(f"100644 blob {digest}\t{rel}\n".encode() if digest else b"")
            if git("ls-tree",commit,"--",rel)!=expected:
                return False
    return True


def exact_owner_manual_cache_seed(base,head,changes):
    path="scripts/routine_publication.py"
    if base!=OWNER_MANUAL_CACHE_SEED_BASE or ("M",path) not in changes:
        return False
    if not exact_reviewed_delta(base,head,changes,OWNER_MANUAL_CACHE_SEED_DELTA):
        return False
    if git("ls-tree",base,"--",path)!=f"100644 blob {OWNER_MANUAL_SEED_ROUTINE_BASE_BLOB}\t{path}\n".encode():
        return False
    if not re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+rb"\n",git("ls-tree",head,"--",path)):
        return False
    raw=git("show",head+":"+path)
    raw,count=re.subn(rb'(?m)^OWNER_MANUAL_SEED_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                     b'OWNER_MANUAL_SEED_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
    return count==1 and hashlib.sha256(raw).hexdigest()==OWNER_MANUAL_SEED_ROUTINE_NORMALIZED_SHA256


def reviewed_596_code_paths(base,head,full_delta):
    # The protected ordinary audit still runs. This is only exact legacy
    # lineage classification from the #405 source (once its artifacts exist).
    routine="scripts/routine_publication.py"
    test="ops/whole-tree-reuse/test_routine_publication.py"
    amendment_paths={("M",routine),("M",test)}
    expected=set(CODE596_DELTA)|amendment_paths
    if base!=CODE596_BASE or not SHA.fullmatch(head) or len(full_delta)!=22 or set(full_delta)!=expected:
        return frozenset()
    try:
        # The approved branch was rebound to #597 by its exact two-parent
        # merge. Require both the original and rebased 20-blob endpoints.
        for before,after,parents in (
                (CODE596_PRE_REBIND_BASE,CODE596_ORIGINAL,[CODE596_PRE_REBIND_BASE]),
                (base,CODE596_REVIEWED_HEAD,[CODE596_ORIGINAL,base])):
            if git("rev-list","--parents","-n","1",after).decode().split()!=[after,*parents]:
                return frozenset()
            delta=changes_between(before,after)
            if len(delta)!=20 or set(delta)!=set(CODE596_DELTA) or not exact_reviewed_delta(before,after,delta,CODE596_DELTA):
                return frozenset()
        if not exact_reviewed_delta(base,head,full_delta,CODE596_DELTA):
            return frozenset()
        # A separate two-file direct amendment of the exact approved branch,
        # followed by a normal merge with the unchanged protected baseline.
        parents=git("rev-list","--parents","-n","1",head).decode().split()
        if parents==[head,CODE596_REVIEWED_HEAD]:
            amendment=head
        elif len(parents)==3 and parents[:2]==[head,base] and SHA.fullmatch(parents[2]):
            amendment=parents[2]
            if git("rev-list","--parents","-n","1",amendment).decode().split()!=[amendment,CODE596_REVIEWED_HEAD]:
                return frozenset()
            if changes_between(amendment,head):
                return frozenset()
        else:
            return frozenset()
        delta=changes_between(CODE596_REVIEWED_HEAD,amendment)
        if len(delta)!=2 or set(delta)!=amendment_paths:
            return frozenset()
        test_pins={("M",test):CODE596_TEST_PINS}
        if not exact_reviewed_delta(base,head,full_delta,test_pins) or not exact_reviewed_delta(CODE596_REVIEWED_HEAD,amendment,delta,test_pins):
            return frozenset()
        for rev in (base,CODE596_REVIEWED_HEAD):
            if git("ls-tree",rev,"--",routine)!=f"100644 blob {CODE596_ROUTINE_BASE_BLOB}\t{routine}\n".encode():
                return frozenset()
        for rev in {amendment,head}:
            if not re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(routine.encode())+rb"\n",git("ls-tree",rev,"--",routine)):
                return frozenset()
            raw=git("show",rev+":"+routine)
            raw,count=re.subn(rb'(?m)^CODE596_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'CODE596_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
            if count!=1 or hashlib.sha256(raw).hexdigest()!=CODE596_ROUTINE_NORMALIZED_SHA256:
                return frozenset()
    except (OSError,ValueError,TypeError,UnicodeError,subprocess.SubprocessError):
        return frozenset()
    return frozenset(rel for _,rel in CODE596_DELTA)


def reviewed_html19_paths(base,head,full_delta):
    routine="scripts/routine_publication.py"
    test="ops/whole-tree-reuse/test_routine_publication.py"
    amendment_paths={("M",routine),("M",test)}|set(HTML19_DIAGNOSTIC_CODE)
    expected=set(HTML19_COMBINED_DELTA)|amendment_paths
    if base!=HTML19_BASE or not SHA.fullmatch(head) or len(full_delta)!=6 or set(full_delta)!=expected:
        return frozenset()
    try:
        # Validate the approved source-only material, exact repair, unchanged
        # merge, source removal and immediate byte-identical source restoration.
        for before,after,parents,pins in HTML19_TRANSITIONS:
            if git("rev-list","--parents","-n","1",after).decode().split()!=[after,*parents]:
                return frozenset()
            delta=changes_between(before,after)
            if len(delta)!=len(pins) or set(delta)!=set(pins):
                return frozenset()
            if pins and not exact_reviewed_delta(before,after,delta,pins):
                return frozenset()
        if not exact_reviewed_delta(base,head,full_delta,HTML19_COMBINED_DELTA):
            return frozenset()
        # One exact four-file code-only amendment, then optional normal merge.
        parents=git("rev-list","--parents","-n","1",head).decode().split()
        if parents==[head,HTML19_SOURCE]:
            amendment=head
        elif len(parents)==3 and parents[:2]==[head,HTML19_SOURCE] and SHA.fullmatch(parents[2]):
            amendment=parents[2]
            if git("rev-list","--parents","-n","1",amendment).decode().split()!=[amendment,HTML19_SOURCE] or changes_between(amendment,head):
                return frozenset()
        else:
            return frozenset()
        delta=changes_between(HTML19_SOURCE,amendment)
        if len(delta)!=4 or set(delta)!=amendment_paths or not exact_reviewed_delta(HTML19_SOURCE,amendment,delta,HTML19_DIAGNOSTIC_CODE):
            return frozenset()
        test_pins={("M",test):HTML19_TEST_PINS}
        if not exact_reviewed_delta(base,head,full_delta,test_pins) or not exact_reviewed_delta(HTML19_SOURCE,amendment,delta,test_pins):
            return frozenset()
        for rev in (base,HTML19_SOURCE):
            if git("ls-tree",rev,"--",routine)!=f"100644 blob {HTML19_ROUTINE_BASE_BLOB}\t{routine}\n".encode():
                return frozenset()
        for rev in {amendment,head}:
            if not re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(routine.encode())+rb"\n",git("ls-tree",rev,"--",routine)):
                return frozenset()
            raw=git("show",rev+":"+routine)
            raw,count=re.subn(rb'(?m)^HTML19_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'HTML19_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
            if count!=1 or hashlib.sha256(raw).hexdigest()!=HTML19_ROUTINE_NORMALIZED_SHA256:
                return frozenset()
    except (OSError,ValueError,TypeError,UnicodeError,subprocess.SubprocessError):
        return frozenset()
    # Normal Publisher verification still applies to JSON paths; admit the
    # diagnostic code only via this separate finite lineage.
    return frozenset(rel for _,rel in HTML19_CODE)


def reviewed_rum19_paths(base,head,full_delta):
    routine="scripts/routine_publication.py"
    test="ops/whole-tree-reuse/test_routine_publication.py"
    expected=set(RUM19_CODE)|{("M",routine),("M",test)}
    if base!=RUM19_BASE or not SHA.fullmatch(head) or len(full_delta)!=4 or set(full_delta)!=expected:
        return frozenset()
    try:
        # #408 and the current source are exactly the same tree. Verify the
        # only intermediate changes: remove the two exact JSONs, then restore.
        for before,after,pins in ((base,RUM19_RESET,HTML19_REMOVE),(RUM19_RESET,RUM19_SOURCE,HTML19_JSON)):
            if git("rev-list","--parents","-n","1",after).decode().split()!=[after,before]:
                return frozenset()
            delta=changes_between(before,after)
            if len(delta)!=2 or set(delta)!=set(pins) or not exact_reviewed_delta(before,after,delta,pins):
                return frozenset()
        if changes_between(base,RUM19_SOURCE) or not exact_reviewed_delta(base,head,full_delta,RUM19_CODE):
            return frozenset()
        parents=git("rev-list","--parents","-n","1",head).decode().split()
        if parents==[head,RUM19_SOURCE]:
            amendment=head
        elif len(parents)==3 and parents[:2]==[head,RUM19_SOURCE] and SHA.fullmatch(parents[2]):
            amendment=parents[2]
            if git("rev-list","--parents","-n","1",amendment).decode().split()!=[amendment,RUM19_SOURCE] or changes_between(amendment,head):
                return frozenset()
        else:
            return frozenset()
        delta=changes_between(RUM19_SOURCE,amendment)
        if len(delta)!=4 or set(delta)!=expected or not exact_reviewed_delta(RUM19_SOURCE,amendment,delta,RUM19_CODE):
            return frozenset()
        test_pins={("M",test):RUM19_TEST_PINS}
        if not exact_reviewed_delta(base,head,full_delta,test_pins) or not exact_reviewed_delta(RUM19_SOURCE,amendment,delta,test_pins):
            return frozenset()
        for rev in (base,RUM19_SOURCE):
            if git("ls-tree",rev,"--",routine)!=f"100644 blob {RUM19_ROUTINE_BASE_BLOB}\t{routine}\n".encode():
                return frozenset()
        for rev in {amendment,head}:
            if not re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(routine.encode())+rb"\n",git("ls-tree",rev,"--",routine)):
                return frozenset()
            raw=git("show",rev+":"+routine)
            raw,count=re.subn(rb'(?m)^RUM19_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'RUM19_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
            if count!=1 or hashlib.sha256(raw).hexdigest()!=RUM19_ROUTINE_NORMALIZED_SHA256:
                return frozenset()
    except (OSError,ValueError,TypeError,UnicodeError,subprocess.SubprocessError):
        return frozenset()
    return frozenset(rel for _,rel in RUM19_CODE)


PUBLISHER_AUTH = ".release/cannainsider-capsule-authorization.json"
PUBLISHER_CAPSULE = ".release/cannainsider-public-capsule.json"
PUBLISHER_SOURCE = ".release/cannainsider-source/"

def archive_restore_authorization_delta(base,head,changes):
    """Recognize only the two-file typed authorization, never grant deployment.

    No PDF source is involved: the exact historic bytes are authenticated by
    the existing restoration planner before any public ref or R2 stage.
    """
    paths={PUBLISHER_AUTH,PUBLISHER_CAPSULE}
    if len(changes)!=2 or {rel for _,rel in changes}!=paths or any(status not in ("A","M") for status,_ in changes):
        return False
    if not (SHA.fullmatch(base) and SHA.fullmatch(head)):
        return False
    if git("rev-list","--parents","-n","1",head).decode().split()!=[head,base]:
        return False
    raw={}
    for status,rel in changes:
        prior=git("ls-tree",base,"--",rel)
        regular=rb"100644 blob [a-f0-9]{40}\t"+re.escape(rel.encode())+rb"\n"
        if not ((status=="A" and not prior) or (status=="M" and re.fullmatch(regular,prior))):
            return False
        raw[rel]=git("show",head+":"+rel)
        blob=hashlib.sha1(b"blob "+str(len(raw[rel])).encode()+b"\0"+raw[rel]).hexdigest()
        if git("ls-tree",head,"--",rel)!=f"100644 blob {blob}\t{rel}\n".encode():
            return False
    capsule_contract=import_at("publisher_capsule_contract",ROOT/"ops/release-pipeline/publisher_capsule.py")
    try:
        if "archive_restoration_v1" not in capsule_contract.parse(raw[PUBLISHER_CAPSULE]):
            return False
        cap=capsule_contract.verify_capsule(raw[PUBLISHER_CAPSULE],raw[PUBLISHER_AUTH])
        return cap["source_sha"]==base and cap["documents"]==[]
    except (ValueError,TypeError,KeyError):
        return False


# Retained web-only releases #480–483, each independently audited and
# published successfully against the unchanged #479 document revision.
# Only this precise reviewed historical sequence qualifies; do not make a
# generic web-only capsule exception. Commit identities and exact 100644
# blob transitions bind user-visible source and retained editorial payload.
SNOW_BASE = "0f173beb8487eb2adf59ce9cfe79814068e47a6e"
SNOW_PRIOR_AUTH = "a45678f9345826d6709ac76f9e67f209bc79d63b"
SNOW_RELEASE = "320e987d10d99930419662ffd9d5a4aa559968c8"
SNOW_PATHS = (".release/cannainsider-web-source/index.html",
              ".release/cannainsider-web-source/en.html",
              ".release/cannainsider-web-successor.json",
              "web/index.html","web/en.html")
SNOW_BEFORE_BLOBS = ("5b27218de2861392f977b624df92a806736572c0","4fd07f2b3f53238ddf4f47560c2b0b8e39fe67bc",
                     "3bea3778bee7e383ca2f3a9700fb945ecc733679","1b5dc28be6c3e81a0b96ff38fc9443925bea09af",
                     "12ccd957cec9797b25e835e9aa7c9a022d948151")
# source, authorization, exact capsule hash from successful production receipt,
# prior Worker, retained audit run, ordered target Git blobs.
SNOW_CHAIN = (
    ("97dc20155eaac57cfcdcf2291fa7f8292b73790f","7027dac4e509cf7d12691dab62a6f9a4d7d2244d",
     "dc2b8028e99b5acf3706aab458c12e52044bc3a6fde3cca53f270d48a00d4d50",
     "edf9a7b1-adb4-466a-8fc6-fa02d1f4dced",51553899264,
     ("e9892093675d91c93472f5de88e9f42cdc5981b6","947e88a17e6972ca19b852184ddd179c2a819066","fd2cb933c3fecd981aaf4dd530895d9bc1234f3e","ce56370b33da96b39e1b07e3d4362d47d8d0f5aa","b2907b2f13e6d07dee6f6da40e443f88023c7046")),
    ("308e4cf03425dc23f5c5e7727864bd7a92851a02","561696822fc0cb4457b282909626266623437371",
     "1486109876854c5a1cc3eadafa5afb911c0c59f87dc4e88925d06f86ed91e0f3",
     "7ba92abd-0c3f-451b-9f93-05b1b2d0d788",51555920493,
     ("484baf3de2634ffb3308eeedd6881592df887b8f","f27bca5e495f9a643e5d9920a98ef45aabc27e5f","1e83acf06ba7d4917e1d64037f7aa1ee1d11f61d","508be6ed2b02707c3dd3c707073855f9e20e2c01","c2c3b3d961cb6e9211320a5cdeeb69ae2d886a65")),
    ("62835ddaee83a437ee3cdc042acde9f1cd57424c","a893a21bc78f31203c6ef96038f547afe576a397",
     "aa555fead1bd644b754c6c073d3b395badacdb0391932954e319ef11d1e973e6",
     "25576e30-8e3f-4824-92ba-77a02e06d96f",51558306509,
     ("02778b45610cb57f48200cd11a1b66f03cd9de59","2bca81afb6b840ea406e3f445c1a922c8a7df494","3c79716a4a1cf6370e83dffec5b5309c55c3f7ec","b2f99a2d80161b529d977e0638aa55ce160a3164","60d52c849eea11d21934ff5177c28b24d5f355fd")),
    ("1bd3fc348fe5fef1dda098c46807f4488233fcaf","269fb886a4bd53de5d012df52c957ca7bff46189",
     "848f3aca60ca161cf1b7eba6afec428f383b1408cdfe226afb9df8e3d0db7729",
     "8522ba34-4213-4cd1-a614-1a9b6a8f1d4c",51562232205,
     ("a9ff7665bc4c3724f52043c6d0c1720c0ed63028","14ee21321605b5fe48260a7002752077d3fa49d8","e06f5fafa3d90bfe99cd15dd3917b0e2ce64a092","b512bda95ae895729f82aa1ad70d1a33b3b21056","486e128964d7f6dd55820aef62126f1a087b4bcd")),
)


def verified_snow_handoff(base,head,commit,parent,cap,raw_capsule,seen):
    require(base==SNOW_BASE and len(seen)<len(SNOW_CHAIN),
            "unreviewed retained web authorization")
    source,authorization,digest,worker,audit,blobs=SNOW_CHAIN[len(seen)]
    previous=SNOW_PRIOR_AUTH if not seen else SNOW_CHAIN[len(seen)-1][1]
    prior_blobs=SNOW_BEFORE_BLOBS if not seen else SNOW_CHAIN[len(seen)-1][-1]
    require(commit==authorization and parent==source==cap["source_sha"]
            and cap["documents"]==[] and cap["prior_release_sha"]==SNOW_RELEASE
            and cap["prior_worker_version"]==worker
            and hashlib.sha256(raw_capsule).hexdigest()==digest
            and cap["web_assets"]["audit_run"]==audit
            and cap["web_assets"]["source_sha"]==source,
            "retained web capsule differs from verified release")
    require(git("rev-list","--parents","-n","1",source).decode().split()==[source,previous],
            "retained web source is not exact immediate successor")
    expected={("M",path):(old,new) for path,old,new in zip(SNOW_PATHS,prior_blobs,blobs)}
    source_delta=changes_between(previous,source)
    require(set(source_delta)==set(expected) and len(source_delta)==len(expected)
            and exact_reviewed_delta(previous,source,source_delta,expected),
            "retained web source path or blob differs")
    for path in (PUBLISHER_AUTH,PUBLISHER_CAPSULE):
        require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+rb"\n",
                            git("ls-tree",commit,"--",path)),"retained web authorization is not a regular Git blob")
    seen.append(commit)
    if len(seen)==len(SNOW_CHAIN):
        # Even a legitimate historic pair cannot authorize a later mutation of
        # any of these paths, including an unreviewed content or mode change.
        for path,old,new in zip(SNOW_PATHS,SNOW_BEFORE_BLOBS,blobs):
            for revision,blob in ((base,old),(head,new)):
                require(git("ls-tree",revision,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                        "retained web comparison endpoint differs")


def exact_a10_worker_source(source,parent,delta):
    """Authenticate ONLY the isolated A10 successor-Worker inventory against
    the existing protected review artifact and exact #504 receipt. This
    admits no PDF, registry, code, deployment or provider mutation."""
    require(len(delta)==1 and delta[0][0] in ("A","M") and delta[0][1]==PUBLISHER_SOURCE+"a10-worker-ready20.json",
            "A10 Worker inventory is not isolated")
    transport=import_at("a10_transport_review",ROOT/"cannainsider3/a10-transport-contract.py")
    a10=transport.a10_module()
    sync=import_at("a10_protected_artifact_reader",ROOT/"cannainsider3/sync-public-mirrors.py")
    path=transport.INVENTORY_PATH
    require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+rb"\n",git("ls-tree",source,"--",path)),
            "A10 Worker inventory not a regular Git blob")
    inventory_raw=git("show",source+":"+path);inventory=transport.load(inventory_raw)
    require(set(inventory)=={"schema_version",transport.KIND} and type(inventory["schema_version"]) is int and inventory["schema_version"]==1,
            "A10 Worker source schema differs")
    scope=inventory[transport.KIND]
    require(scope.get("runtime_builder_sha")==parent and type(scope.get("protected_review_run")) is int and scope["protected_review_run"]>0,
            "A10 Worker source is not exact reviewed builder child")
    run_id=scope["protected_review_run"];run=sync.run_checked(run_id,".github/workflows/cannainsider-publish.yml")
    require(run.get("head_sha")==parent and run.get("event")=="workflow_dispatch","A10 Worker protected review producer differs")
    n=run["run_attempt"];jobs=sync.api(f"actions/runs/{run_id}/attempts/{n}/jobs?per_page=100")
    selected=[j for j in jobs["jobs"] if j["name"]=="a11-protected-review"]
    require(jobs["total_count"]==len(jobs["jobs"])<=100 and len(selected)==1 and selected[0]["conclusion"]=="success"
            and any(st["name"]=="Exact A10 Worker protected read-only review and bundle build" and st["conclusion"]=="success" for st in selected[0]["steps"]),
            "A10 Worker protected exact review job differs")
    proof=sync.trusted_artifact(run_id,f"a10-worker-proof-{run_id}-{n}","proof.json")
    candidate=sync.trusted_artifact(run_id,f"a10-worker-inventory-{run_id}-{n}","inventory-candidate.json")
    require(candidate==inventory_raw and hashlib.sha256(proof).hexdigest()==scope["protected_review_sha256"],"A10 Worker inventory differs from exact protected review")
    prior,manifest=transport.protected_prior(sync)
    ledger=git("show",source+":"+a10.LEDGER_PATH)
    require(ledger==git("show",parent+":"+a10.LEDGER_PATH)
            and scope==transport.reviewed_scope(ledger,manifest,parent,proof),"A10 Worker source evidence differs")
    return transport,ledger,inventory_raw,manifest,parent,proof

# Exact A11 protected read-only source classification after the renewed
# ordinary #397 baseline. It is intentionally independent of live A11 apply.
# Only this immutable, independently reviewed 27+6+2+2+2 path transaction is
# admitted. It authorizes neither a generic source change nor any PDF edit.
# A later source or authorization is only admitted by its separately reviewed
# exact path/commit/blob transition; never by these historical pins alone.
A11_LINEAGE_BASE = "b504cc8822eb60f9d4d7b541e0730638f9517c53"
A11_LINEAGE_RETAINED = "9813cdf11d48d763e45dbb4562f8d5135edf4ffc"
A11_LINEAGE_INITIAL_BUILDER = "b4ca6aa4f33fdba0b1df114a027035463cc41459"
A11_LINEAGE_INITIAL_AUTH = "c5199c9263b150030695e0aa8686a6dc4a0f5508"
A11_LINEAGE_FIX_BRANCH = "f9afdad983a25c9f7b010cb86ec7aeb402d8ba08"
A11_LINEAGE_BUILDER = "a886cbda253212aad2c05b0a1e3ce7f55ccb6e0b"
A11_LINEAGE_AUTH = "02a259c54c8a6e4c5fdf748cc6e03a2d43fb28e3"
A11_LINEAGE_APPLY_RUN = 51694040563
A11_LINEAGE_APPLY_TARGET = "8e8c7e4a38e73673e080b8f3de4013a3761595af"
A11_LINEAGE_APPLY_VERSION = "b1ad35fe-6b99-490b-a155-97a5d026af1b"
A11_LINEAGE_APPLY_RECEIPT_SHA = "127e089fb3bb7dbb210967e9e3f10898c4954775d31a23fd4aab9804c4fdfbd4"
A11_LINEAGE_APPLY_ARTIFACT_ID = 17812461758
A11_LINEAGE_APPLY_ARTIFACT_SHA = "f2f6612d7d638fb3a550c46597faaeadcbedab0503a3b039e78448a5c8d2a27b"
A11_LINEAGE_AUDIT_RUN = 51685180304
A11_LINEAGE_REVIEW_RUN = 51690658539
A11_LINEAGE_PRIOR_RECEIPT_RUN = 51674639600
A11_LINEAGE_PRIOR_AUTH = "7e3ce13d47fbf77e816fb4f52bf64e0c83ac3575"
A11_LINEAGE_CAPSULE_SHA = "8cdc795f576a3e44fb252c33d2c6b2c622161bb5df3ff02ea1bfa2b07accf0c6"
A11_LINEAGE_PROOF_SHA = "0d71ecf68d59388f52bbf0ac6da208f451b84fc4af4fa643f9265f605b317529"
A11_LINEAGE_OVERLAY_ARTIFACT_ID = 17809380107
A11_LINEAGE_OVERLAY_ARTIFACT_SHA = "9d372000d9f328a72fbeff9e7e5e90e1fea6c2c42c482c0ac5c24664710bf004"
A11_LINEAGE_PRIOR_RECEIPT_SHA = "367837ab11a665a93e129a24a01607044096afed4ac4258ff4ad5847f34ce92e"
A11_LINEAGE_LEDGER_SHA = "580e7e76a930973d056fe101e5ace13ffc87bac9baf90e34516fee47908f6e05"
A11_LINEAGE_TARGET_SNAPSHOT = "adcc5cae16c639813bd58b965fbcace2d15a8619cbc2d36146ed2f40db4b1ac7"
A11_LINEAGE_TARGET_MODULE = "c2d78381895d6b5a6a5e15822dd1d2578bffc41566aba81fc0168c33090788fb"
A11_LINEAGE_TARGET_MANIFEST = "6c21bf952ee0debd3fe12d3057e03806ecafe3562e882bcb2a6481f3eff5161d"
A11_LINEAGE_RETAINED_DELTA = {
    ('M', '.release/cannainsider-web-source/en.html'): ('14ee21321605b5fe48260a7002752077d3fa49d8', 'ae1b2e5a52a92a57543815cbe8b2325b790ad33b'),
    ('M', '.release/cannainsider-web-source/explorer/app.mjs'): ('da1fb89190d7fd557ccbfca9e418db4ed012e441', '1910c108944a0c64d8eb35ac74df856709f4dbbc'),
    ('M', '.release/cannainsider-web-source/explorer/case-cards.mjs'): ('44ee9cbc06883226ff801b91243b1db0e33d8460', 'ab90c8aa3932699945f0c13578ea73d56498eb4e'),
    ('M', '.release/cannainsider-web-source/explorer/curated-labels.mjs'): ('1f58ec1a3a6999e3bc8c79f221e56b6dcafe1bb6', 'bb7b700b715ca270de475795140949129cd458e9'),
    ('M', '.release/cannainsider-web-source/explorer/document-evidence.mjs'): ('3317b9eaaf2253f5ecb05047677f61d153db5f1b', '3631b97d389d7afbda1ccce0abae835bf0af7ae8'),
    ('M', '.release/cannainsider-web-source/explorer/registry.mjs'): ('07887a6840f263bf121946e0b8a2edd175d2bf47', '376ed25722fb28bbca32c2220e29ed79bb9738b9'),
    ('M', '.release/cannainsider-web-source/explorer/spisovna.css'): ('0c2d0d346c42f33060be87b1eae01ddfb5df5650', '185c12ba0c0507434b07bf59e24998a79d77889d'),
    ('M', '.release/cannainsider-web-source/explorer/thematic.mjs'): ('b991a51438e9a5d92bcd2511ef702ad8aa036383', '5052ef8041b8945de3bf308626a2790d4872aff5'),
    ('M', '.release/cannainsider-web-source/index.html'): ('a9ff7665bc4c3724f52043c6d0c1720c0ed63028', 'ec1591476d0dd890d6ae4f24116be3805c7af5c4'),
    ('M', '.release/cannainsider-web-successor.json'): ('e06f5fafa3d90bfe99cd15dd3917b0e2ce64a092', '3e15aa405bc08bbcfe3fbb731db4eea3f2c7f879'),
    ('M', 'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs'): ('ad1dcf11a64e38285ac5caa4ef059fe452477e06', 'af6c13863bce89169bf1812f153c20fb64fb3f92'),
    ('A', 'ops/release-pipeline/r8.1-authored/case-cards.mjs'): (None, '44ee9cbc06883226ff801b91243b1db0e33d8460'),
    ('A', 'ops/release-pipeline/r8.1-authored/curated-labels.mjs'): (None, '1f58ec1a3a6999e3bc8c79f221e56b6dcafe1bb6'),
    ('A', 'ops/release-pipeline/r8.1-authored/document-evidence.mjs'): (None, '03c258224ddc83ec1c97edf1a7509d6399aad304'),
    ('M', 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs'): ('10e4322989b169e43e9a1a19bb77d3362c605297', '2da60f6a45a2d7c4deff4a7cadfe8ddb0120be3c'),
    ('A', 'ops/release-pipeline/r8.1-authored/spisovna.css'): (None, '0c2d0d346c42f33060be87b1eae01ddfb5df5650'),
    ('M', 'ops/release-pipeline/r8.1-authored/thematic.r81-04.mjs'): ('012d07826fa4d76235007f120463b0bf29677b38', '5df6df16adb0908e50188735560500d2b579b6ea'),
    ('M', 'test/spisovna-thematic.test.mjs'): ('8c49150debcf40f8c799135d38d73c8ca4bf6c18', 'b141ae96ac22d5f4e21a48e0d0f5f1cb25e7f310'),
    ('M', 'web/en.html'): ('486e128964d7f6dd55820aef62126f1a087b4bcd', 'b548f96fa44948300bd02d796cc8f12092c33055'),
    ('M', 'web/explorer/app.mjs'): ('da1fb89190d7fd557ccbfca9e418db4ed012e441', '1910c108944a0c64d8eb35ac74df856709f4dbbc'),
    ('M', 'web/explorer/case-cards.mjs'): ('44ee9cbc06883226ff801b91243b1db0e33d8460', 'ab90c8aa3932699945f0c13578ea73d56498eb4e'),
    ('M', 'web/explorer/curated-labels.mjs'): ('1f58ec1a3a6999e3bc8c79f221e56b6dcafe1bb6', 'bb7b700b715ca270de475795140949129cd458e9'),
    ('M', 'web/explorer/document-evidence.mjs'): ('3317b9eaaf2253f5ecb05047677f61d153db5f1b', '3631b97d389d7afbda1ccce0abae835bf0af7ae8'),
    ('M', 'web/explorer/registry.mjs'): ('07887a6840f263bf121946e0b8a2edd175d2bf47', '376ed25722fb28bbca32c2220e29ed79bb9738b9'),
    ('M', 'web/explorer/spisovna.css'): ('0c2d0d346c42f33060be87b1eae01ddfb5df5650', '185c12ba0c0507434b07bf59e24998a79d77889d'),
    ('M', 'web/explorer/thematic.mjs'): ('b991a51438e9a5d92bcd2511ef702ad8aa036383', '5052ef8041b8945de3bf308626a2790d4872aff5'),
    ('M', 'web/index.html'): ('b512bda95ae895729f82aa1ad70d1a33b3b21056', '0d7b787d2cc59131232c3333e2952211564db980'),
}
A11_LINEAGE_BUILDER_DELTA = {
    ('A', 'cannainsider3/a11-review.mjs'): (None, '0aeddff5b10f094ed3b2cf9d6ccfbb3b18294f86'),
    ('A', 'cannainsider3/a11-review.test.mjs'): (None, '32f0b03a3b671a001afa0766f298ae0ef23b8700'),
    ('M', 'cannainsider3/runtime-godot.mjs'): ('c2a06e9d36175a3f02f18dfde4b3d72de810eca3', '2b7d0967da36fcdd0d6ccdcfc627bbf6a4058552'),
    ('M', 'cannainsider3/runtime-justice-slalom-projection.mjs'): ('030962fd1806d27ff7ca74c7ea33d99ba99cc4fb', '72a52f7150d16b161219e4de907ded9d4c69a22f'),
    ('M', 'cannainsider3/runtime-live-slalom-projection.mjs'): ('e3228a33e9f142a6bcd92e347d1906174ef3bee1', '9152ebcdd89d242d3e2b82aeac8f0335deca2210'),
    ('A', 'ops/release-pipeline/a11-combined-source-ledger.json'): (None, 'ea0e92e05465f269eed178b79a54a98ab1a952fa'),
}
A11_LINEAGE_AUTH_DELTA = {
    ('M', '.release/cannainsider-capsule-authorization.json'): ('e78127c6cc447026f8bc84e9d9ecc20e65d18966', '1ab9fbe886d1be94bd2ef2134063b547efc94118'),
    ('M', '.release/cannainsider-public-capsule.json'): ('9abc8c95c72a2f9c06bd0ab49ce48ab0ad6aa719', '6ca07ba01bd750cb4d67312c89713abc6c868ae6'),
}

A11_LINEAGE_FIX_DELTA = {
    ("M","cannainsider3/recipient-metadata-transaction.py"): ("7a57674178a92fb0a562806b1d8a7c2afbae3f7d","13863ba45ecffe5d510f98453d3bab7ebc1abff4"),
    ("M","cannainsider3/test_a11_protected_transaction.py"): ("9846304987fb242c6de0b9c094d18d90258f6f2d","663f3927dca95ddcb4631446959f0be95a605e36"),
}
A11_LINEAGE_FINAL_AUTH_DELTA = {
    ("M",".release/cannainsider-capsule-authorization.json"): ("1ab9fbe886d1be94bd2ef2134063b547efc94118","b82ffc41200ee88bee629d461d66959b0cd0d59b"),
    ("M",".release/cannainsider-public-capsule.json"): ("6ca07ba01bd750cb4d67312c89713abc6c868ae6","aa2fe3f8f690799f632b5b44bf04ea38034a51e6"),
}
A11_LINEAGE_FULL_DELTA = A11_LINEAGE_RETAINED_DELTA | A11_LINEAGE_BUILDER_DELTA | A11_LINEAGE_FIX_DELTA | {
    key:(old,A11_LINEAGE_FINAL_AUTH_DELTA[key][1]) for key,(old,_) in A11_LINEAGE_AUTH_DELTA.items()
}
A11_LINEAGE_TRANSITIONS = (
    (A11_LINEAGE_BASE,A11_LINEAGE_RETAINED,A11_LINEAGE_RETAINED_DELTA),
    (A11_LINEAGE_RETAINED,A11_LINEAGE_INITIAL_BUILDER,A11_LINEAGE_BUILDER_DELTA),
    (A11_LINEAGE_INITIAL_BUILDER,A11_LINEAGE_INITIAL_AUTH,A11_LINEAGE_AUTH_DELTA),
    (A11_LINEAGE_INITIAL_AUTH,A11_LINEAGE_BUILDER,A11_LINEAGE_FIX_DELTA),
    (A11_LINEAGE_BUILDER,A11_LINEAGE_AUTH,A11_LINEAGE_FINAL_AUTH_DELTA),
)
A11_LINEAGE_PATHS = frozenset(rel for _, rel in A11_LINEAGE_FULL_DELTA)
A11_PROJECTION_ASSETS = frozenset(rel[4:] for rel in A11_LINEAGE_PATHS if rel.startswith("web/explorer/"))
A11_HOME_TEMPLATES = frozenset(("web/index.html", "web/en.html"))


def verify_exact_a11_producer_run(sync, rid, source, workflow, job, step):
    run=sync.run_checked(rid,workflow)
    require(run.get("id")==rid and run.get("head_sha")==source and run.get("event")=="workflow_dispatch"
            and run.get("run_attempt")==1,"A11 exact protected workflow producer differs")
    jobs=sync.api(f"actions/runs/{rid}/attempts/1/jobs?per_page=100")
    selected=[j for j in jobs["jobs"] if j["name"]==job]
    require(jobs["total_count"]==len(jobs["jobs"])<=100 and len(selected)==1
            and all(j["conclusion"] in ("success","skipped") for j in jobs["jobs"])
            and selected[0]["conclusion"]=="success"
            and any(st["name"]==step and st["conclusion"]=="success" for st in selected[0]["steps"]),
            "A11 exact protected workflow job differs")


def verified_a11_handoff(base,head,changes,commit,parent,raw_capsule,raw_auth,capsule_contract):
    """Recognize this exact A11 source, protected review and owner capsule chain.

    This is only legacy baseline compatibility. The original verified legacy
    PDF inventory, policy authentication, final checks, and any subsequent
    append's own provenance stay unchanged. It does not import live D1 rows
    into the distinct legacy audit or confer production write authority.
    """
    require(base==A11_LINEAGE_BASE and commit==A11_LINEAGE_AUTH and parent==A11_LINEAGE_BUILDER,
            "A11 is not the exact reviewed successor of the authenticated baseline")
    for before,after,pins in A11_LINEAGE_TRANSITIONS:
        expected=[after,before]
        if after==A11_LINEAGE_BUILDER:
            expected.append(A11_LINEAGE_FIX_BRANCH)
            require(git("rev-list","--parents","-n","1",A11_LINEAGE_FIX_BRANCH).decode().split()
                    ==[A11_LINEAGE_FIX_BRANCH,before],"A11 exact fix branch parent differs")
            branch_delta=changes_between(before,A11_LINEAGE_FIX_BRANCH)
            require(len(branch_delta)==len(pins) and set(branch_delta)==set(pins)
                    and exact_reviewed_delta(before,A11_LINEAGE_FIX_BRANCH,branch_delta,pins),
                    "A11 exact fix branch path/blob delta differs")
            require(not changes_between(A11_LINEAGE_FIX_BRANCH,after),"A11 fix merge differs from reviewed branch")
        require(git("rev-list","--parents","-n","1",after).decode().split()==expected,
                "A11 exact source parent differs")
        delta=changes_between(before,after)
        require(len(delta)==len(pins) and set(delta)==set(pins) and exact_reviewed_delta(before,after,delta,pins),
                "A11 exact commit path/blob delta differs")
    # The current endpoint must still have all those exact regular-file bytes.
    # Any other allowed audit or future append delta is checked independently.
    related=[row for row in changes if row[1] in A11_LINEAGE_PATHS]
    require(len(related)==len(A11_LINEAGE_FULL_DELTA)
            and exact_reviewed_delta(base,head,related,A11_LINEAGE_FULL_DELTA),
            "A11 exact comparison endpoint differs")
    require(hashlib.sha256(raw_capsule).hexdigest()==A11_LINEAGE_CAPSULE_SHA,
            "A11 exact capsule bytes differ")
    cap=capsule_contract.verify_a11_capsule(raw_capsule,raw_auth)
    scope=cap["a11_combined_metadata_v1"]
    web=scope["web_assets"]
    require(cap["source_sha"]==parent and cap["documents"]==[]
            and scope["protected_review_run"]==A11_LINEAGE_REVIEW_RUN
            and scope["protected_review_sha256"]==A11_LINEAGE_PROOF_SHA
            and scope["target_builder_sha"]==parent and scope["prior_receipt_run"]==A11_LINEAGE_PRIOR_RECEIPT_RUN
            and scope["prior_receipt_sha256"]==A11_LINEAGE_PRIOR_RECEIPT_SHA
            and scope["review_ledger_sha256"]==A11_LINEAGE_LEDGER_SHA
            and scope["target_snapshot_sha256"]==A11_LINEAGE_TARGET_SNAPSHOT
            and scope["target_manifest_sha256"]==A11_LINEAGE_TARGET_MANIFEST
            and scope["target_runtime_module_sha256"]==A11_LINEAGE_TARGET_MODULE
            and web["source_sha"]==A11_LINEAGE_RETAINED and web["audit_run"]==A11_LINEAGE_AUDIT_RUN
            and web["artifact_sha256"]==A11_LINEAGE_OVERLAY_ARTIFACT_SHA,
            "A11 protected capsule scope differs")
    sync=import_at("a11_protected_artifact_reader",ROOT/"cannainsider3/sync-public-mirrors.py")
    verify_exact_a11_producer_run(sync,A11_LINEAGE_AUDIT_RUN,A11_LINEAGE_RETAINED,TRUSTED_WORKFLOW,
        "retained-editorial","Verify the exact retained projection against both anchored snapshots")
    listing=sync.api(f"actions/runs/{A11_LINEAGE_AUDIT_RUN}/artifacts?per_page=100")
    rows=[a for a in listing["artifacts"] if a.get("name")=="trusted-public-tree-"+A11_LINEAGE_RETAINED
          and a.get("expired") is False]
    require(listing["total_count"]==len(listing["artifacts"])<=100 and len(rows)==1
            and rows[0]["id"]==A11_LINEAGE_OVERLAY_ARTIFACT_ID
            and rows[0]["digest"]=="sha256:"+A11_LINEAGE_OVERLAY_ARTIFACT_SHA,
            "A11 retained artifact identity differs")
    publish=".github/workflows/cannainsider-publish.yml"
    verify_exact_a11_producer_run(sync,A11_LINEAGE_REVIEW_RUN,parent,publish,
        "a11-protected-review","Exact A11 post-A10 protected read-only review and bundle build")
    proof_raw=sync.trusted_artifact(A11_LINEAGE_REVIEW_RUN,f"a11-protected-proof-{A11_LINEAGE_REVIEW_RUN}-1","proof.json")
    candidate=sync.trusted_artifact(A11_LINEAGE_REVIEW_RUN,f"a11-capsule-candidate-{A11_LINEAGE_REVIEW_RUN}-1","capsule-candidate.json")
    require(hashlib.sha256(proof_raw).hexdigest()==A11_LINEAGE_PROOF_SHA and candidate==raw_capsule,
            "A11 exact protected review artifact differs")
    proof=capsule_contract.parse(proof_raw)
    require(proof.get("production_authority") is False and proof.get("document_count")==498
            and proof.get("metadata_changed")==64 and proof.get("worker_uploads")==proof.get("r2_writes")==proof.get("d1_writes")==0,
            "A11 exact protected proof scope differs")
    # The protected A11 review used this already-verified A10 production
    # predecessor. Authenticate that exact historical receipt independently
    # from the now-successful corrected apply. Neither confers authority
    # to this read-only legacy audit to write the production runtime.
    receipt_evidence=sync.receipt_for(A11_LINEAGE_PRIOR_RECEIPT_RUN,evidence=True)
    receipt=capsule_contract.parse(receipt_evidence.raw)
    require(receipt_evidence.run_id==A11_LINEAGE_PRIOR_RECEIPT_RUN
            and hashlib.sha256(receipt_evidence.raw).hexdigest()==A11_LINEAGE_PRIOR_RECEIPT_SHA
            and receipt_evidence.identity[0]==publish and receipt_evidence.identity[1]==A11_LINEAGE_PRIOR_AUTH
            and receipt_evidence.identity[2]==1 and receipt_evidence.identity[3]=="workflow_dispatch"
            and receipt.get("status")=="live_readback_verified" and receipt.get("mode")=="a10_metadata_worker_v1"
            and receipt.get("authorization_sha")==A11_LINEAGE_PRIOR_AUTH
            and receipt.get("target_sha")==cap["prior_release_sha"]
            and receipt.get("runtime_version")==cap["prior_worker_version"]
            and receipt.get("runtime_module_sha256")==scope["prior_module_sha256"]
            and receipt.get("runtime_snapshot_sha256")==scope["prior_snapshot_sha256"]
            and receipt.get("manifest_sha256")==scope["prior_manifest_sha256"]
            and [h.get("host") for h in receipt.get("hosts",[])]==list(sync.HOSTS)
            and all(h.get("registry_count")==498 for h in receipt["hosts"])
            and receipt.get("changed_documents")==receipt.get("downloaded_pdfs")==receipt.get("pdf_writes")==receipt.get("r2_writes")==0,
            "A11 exact predecessor production receipt differs")
    # The corrected successor is now a confirmed distinct release. Verify its
    # immutable receipt with the existing historical Publisher verifier, not
    # with a production write or acceptance inferred from source.
    verify_exact_a11_producer_run(sync,A11_LINEAGE_APPLY_RUN,commit,publish,
        "final-readback","Confirm exact receipt still matches both production hosts")
    listing=sync.api(f"actions/runs/{A11_LINEAGE_APPLY_RUN}/artifacts?per_page=100")
    rows=[a for a in listing["artifacts"] if a.get("name")=="cannainsider-production-receipt" and a.get("expired") is False]
    require(listing["total_count"]==len(listing["artifacts"])<=100 and len(rows)==1
            and rows[0]["id"]==A11_LINEAGE_APPLY_ARTIFACT_ID
            and rows[0]["digest"]=="sha256:"+A11_LINEAGE_APPLY_ARTIFACT_SHA,
            "A11 corrected apply receipt artifact identity differs")
    applied=sync.receipt_for(A11_LINEAGE_APPLY_RUN,evidence=True)
    final=capsule_contract.parse(applied.raw)
    require(applied.run_id==A11_LINEAGE_APPLY_RUN and applied.identity==(publish,commit,1,"workflow_dispatch")
            and hashlib.sha256(applied.raw).hexdigest()==A11_LINEAGE_APPLY_RECEIPT_SHA
            and final.get("status")=="live_readback_verified" and final.get("mode")=="a11_combined_metadata_v1"
            and final.get("authorization_sha")==commit and final.get("source_sha")==parent
            and final.get("capsule_sha256")==A11_LINEAGE_CAPSULE_SHA
            and final.get("target_sha")==final.get("runtime_revision")==A11_LINEAGE_APPLY_TARGET
            and final.get("runtime_version")==A11_LINEAGE_APPLY_VERSION
            and final.get("runtime_module_sha256")==A11_LINEAGE_TARGET_MODULE
            and final.get("runtime_snapshot_sha256")==A11_LINEAGE_TARGET_SNAPSHOT
            and final.get("manifest_sha256")==A11_LINEAGE_TARGET_MANIFEST
            and final.get("protected_review_run")==A11_LINEAGE_REVIEW_RUN
            and final.get("protected_review_sha256")==A11_LINEAGE_PROOF_SHA
            and final.get("changed_metadata_records")==64
            and final.get("changed_documents")==final.get("downloaded_pdfs")==final.get("pdf_writes")==final.get("r2_writes")==0
            and [h.get("host") for h in final.get("hosts",[])]==list(sync.HOSTS)
            and all(h.get("registry_count")==498 for h in final["hosts"]),
            "A11 corrected authenticated final receipt differs")
    return A11_LINEAGE_PATHS


# Exact #540 authenticated metadata-only successor. These pins classify its
# already-verified Git lineage for the ordinary PDF audit, never authorize
# production, accept new metadata, or substitute for the protected receipt.
HTML19_540_AUDIT_BASE = "aa2542d1900872f745317ebb98b03f90355300b2"
HTML19_540_RESET = "7b6d4990b7cb0c1c09b4585a10dbdb4cc31d3084"
HTML19_540_SOURCE = "aaf1aa7088215b23ea223e5828f7f93207b23c31"
HTML19_540_AUTH = "1877c57fae64b549cf6f3444156391c464d81ec3"
HTML19_540_AUTH_DELTA = {
    ("M", PUBLISHER_AUTH): ("b82ffc41200ee88bee629d461d66959b0cd0d59b", "8e1fdfdc83fa6b07049c0db3f1f561ef81750369"),
    ("M", PUBLISHER_CAPSULE): ("aa2fe3f8f690799f632b5b44bf04ea38034a51e6", "e50dc1649323581bf58c5a1fc811f671b2d88fea"),
}
HTML19_540_CAPSULE_SHA = "afa13877758b92cdeeac704fd5dbc8e55e71ae76177650f19d1a04c37da65375"
FINAL_SEARCH_540_ROUTE_DELTA = {
    ("M", ".github/workflows/trusted-pdf-shard-diagnostic.yml"): ("718f3d5aa5175864748b87fac92ec759f1c26257", "55effec980248009ea0189865d2ed39ce0ecef03"),
    ("M", "cannainsider3/test_final_search_transport.py"): ("c514d9973cd2fd3f3d32962797dd779a99438668", "d4ae1b91f556e67a3a8cd4fa10ca6a5199660a47"),
}

def reviewed_html19_540_handoff(base,head,changes):
    """Precisely the immutable #409 -> #540 net authorization; no waiver."""
    if base != HTML19_540_AUDIT_BASE or not SHA.fullmatch(head):
        return frozenset()
    relevant=[v for v in changes if v[1] in (PUBLISHER_AUTH,PUBLISHER_CAPSULE) or v[1].startswith(PUBLISHER_SOURCE)]
    if len(relevant)!=2 or set(relevant)!=set(HTML19_540_AUTH_DELTA):
        return frozenset()
    try:
        # All intermediate source mutations are exactly the known reset/re-add.
        commits=git("rev-list","--reverse","--topo-order",base+".."+head,"--",
                    PUBLISHER_AUTH,PUBLISHER_CAPSULE,PUBLISHER_SOURCE).decode().splitlines()
        if commits!=[HTML19_540_RESET,HTML19_540_SOURCE,HTML19_540_AUTH]:
            return frozenset()
        for before,after,pins in (
            (base,HTML19_540_RESET,HTML19_REMOVE),
            (HTML19_540_RESET,HTML19_540_SOURCE,HTML19_JSON),
            (HTML19_540_SOURCE,HTML19_540_AUTH,HTML19_540_AUTH_DELTA),
        ):
            delta=changes_between(before,after)
            if (git("rev-list","--parents","-n","1",after).decode().split()!=[after,before]
                    or len(delta)!=len(pins) or set(delta)!=set(pins)
                    or not exact_reviewed_delta(before,after,delta,pins)):
                return frozenset()
        if changes_between(base,HTML19_540_SOURCE) or not exact_reviewed_delta(base,head,relevant,HTML19_540_AUTH_DELTA):
            return frozenset()
        # Verify the exact raw approved capsule and its single immediate-child
        # authorization, not merely a matching mode or an untrusted JSON field.
        raw=git("show",HTML19_540_AUTH+":"+PUBLISHER_CAPSULE)
        if sha(raw)!=HTML19_540_CAPSULE_SHA:
            return frozenset()
        auth=json.loads(git("show",HTML19_540_AUTH+":"+PUBLISHER_AUTH))
        expected={"schema_version":1,"authorization_scope":"publish-cannainsider-capsule",
                  "authorized":True,"authorized_target_sha":HTML19_540_SOURCE,
                  "capsule_sha256":HTML19_540_CAPSULE_SHA}
        if auth!=expected or type(auth["schema_version"]) is not int or auth["authorized"] is not True:
            return frozenset()
    except (OSError,ValueError,TypeError,UnicodeError,subprocess.SubprocessError):
        return frozenset()
    return frozenset(rel for _,rel in relevant)

# The exact deployed #544 web-only successor and subsequent #602 source-only
# review are not the earlier seasonal #480–483 sequence. Recognize this one
# immutable history for the legacy PDF baseline, with no production authority.
FINAL_SEARCH_544_BASE = "d0b42a0170f01a5f341a81d019cf6b73b748c73d"
FINAL_SEARCH_544_SOURCE = "f39746ff544bf83c1cc5fe063f37e66df2737535"
FINAL_SEARCH_544_AUTH = "b6007b0dc7ca9d863563d9d32200df891f75bc67"
FINAL_SEARCH_544_CODE = "eb1508d4290717616df3b5531fd9bc050dba0d98"
FINAL_SEARCH_544_MERGE = "ec0f00c386e4db98f101b450c8bd4faffead6a05"
FINAL_SEARCH_544_LEDGERS = "58d5722563d19226f47ad04a9139ae74baee8219"
FINAL_SEARCH_544_BASE_RUN = 51764414653
FINAL_SEARCH_544_BASE_ARTIFACTS = {
    "tree": (17840585927,"b7904ef93dd58b4f199ba50b356a1e51b0390081bd5348e952f1fd0fc5d135fc"),
    "report": (17840741160,"d03e8a107586748cc9b7e7c4d8db37f7535ae7d11d37e1e356e02c7978051d70"),
}
FINAL_SEARCH_544_CAPSULE_SHA = "af5f99edff73bea836602604f0a29a9f475692cf059901525e83df02928d47f4"
FINAL_SEARCH_544_AUDIT_RUN = 51765555025
FINAL_SEARCH_544_AUDIT_ARTIFACT = 17840990787
FINAL_SEARCH_544_AUDIT_ZIP = "01f9ad813d3742dc7b828e78e98ef8d6c6c7724f5e2e78d237424283e5ffd2a9"
FINAL_SEARCH_544_AUDIT_BYTES = 1681640
FINAL_SEARCH_544_PAYLOAD_BYTES = 1821070
FINAL_SEARCH_544_PROOF_BYTES = 861
FINAL_SEARCH_544_PROOF_SHA = "1b8f75545f4ee6ea70f5c8bb70c7a899680df7da804e16c8c48699cf1f8f700a"
FINAL_SEARCH_544_PAYLOAD_SHA = "693c796e6d8fc46b47a94c37fa502626e9217943b2ebd5abc3149c0be2c52b9d"
FINAL_SEARCH_544_PRIOR_RECEIPT_SHA = "99f53d7c88cc633ca925109d0d3de2e4622b67bb691fb058afa9775ee306caa0"
FINAL_SEARCH_544_PRIOR_RECEIPT_RUN = 51760863615
FINAL_SEARCH_544_REVISION = "161bdd9a73cfc43ffcd6f575e403f58a97647ca7"
FINAL_SEARCH_544_PRIOR_WORKER = "b1ad35fe-6b99-490b-a155-97a5d026af1b"
FINAL_SEARCH_544_SNAPSHOT = "52c4456af04034fd7b2ff2f18d417ce856a4fdb940f88ce55e6722f579b8bdeb"
FINAL_SEARCH_544_RUN = 51769016622
FINAL_SEARCH_544_RECEIPT_ARTIFACT = 17842835114
FINAL_SEARCH_544_RECEIPT_ZIP = "fe4533af031fbdc98aad8cf6bbd359370b1df8b27387be0b058a8d8987be571b"
FINAL_SEARCH_544_RECEIPT_SHA = "3ef24cf2f5a9e64c8e34f5f8e2a3d09b4ae0ce8d8569494091d1a28a78435751"
FINAL_SEARCH_544_WORKER = "e6359bcf-dc24-40ce-b877-db2375b28ca0"
FINAL_SEARCH_544_MODULE_SHA = "e1aa7f98bf04a0f775c1282cb55066bcfb09e2640a7ce197127758961ede9832"
FINAL_SEARCH_544_MANIFEST_SHA = "5919fc3c9a5005d7c4a60bc9a39eccb8b0cee723e892fdd1994fca8f90753b00"
FINAL_SEARCH_544_ROUTINE = "scripts/routine_publication.py"
FINAL_SEARCH_544_TEST = "ops/whole-tree-reuse/test_routine_publication.py"
FINAL_SEARCH_544_OLD_ROUTINE_BLOB = "b663b9ba2d74fc0e109bb95a72860c6e9639e616"
FINAL_SEARCH_544_OLD_TEST_BLOB = "01e0c407fc7125b7fae10012206f9b0932cdcc47"
FINAL_SEARCH_544_NEW_TEST_BLOB = "07d3c6f71575abf6f7f148ae91815ea3a40937f1"
FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256 = "346b177a6c96c32cd967a276f88972ba29b0557ac3a405d91af0bc71129a3205"
# Preserve the immutable #603 history; #414 accepted this exact lineage but
# the ordinary build's deterministic translation version change was omitted.
FINAL_SEARCH_544_FIX1_BRANCH = "0657156e8608b3b62d797d5d0d106f6dc243cb81"
FINAL_SEARCH_544_FIX1_MERGE = "181244e6475621b76e9248cccf7d0725ba1e4829"
FINAL_SEARCH_544_FIX1_ROUTINE_BLOB = "516f70fa1f6b9c33b7382ced693bbb0ef7344336"
FINAL_SEARCH_544_FIX2_TEST_BLOB = "38ade770868ae524960854a0b73267189cc2b2a9"
FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256 = "46dc66bbb7006e55e27368f6ce366197d44c5544c87a00187a758f72e643361f"
# The exact #604 repair succeeded through the built projection on #415.
# The terminal legacy search literal then failed. Admit its exact three-file
# semantic validator/test repair plus these two audit-code files, once only.
FINAL_SEARCH_544_FIX2_BRANCH = "5e06c5ee5331c04b2849411febff94be394b730f"
FINAL_SEARCH_544_FIX2_MERGE = "fc9a32f034d0f05e438b23ea061c1d2817b83034"
FINAL_SEARCH_544_FIX2_ROUTINE_BLOB = "ed62c0fae7c369d253adaddadeccf3369e2a0249"
FINAL_SEARCH_544_FIX3_TEST_BLOB = "be18e64779db59d420b1771062495e0b8ac17357"
FINAL_SEARCH_544_FIX3_ROUTINE_NORMALIZED_SHA256 = "00e58c64a1e53900497fabc786c6df5efbf6fa6dbc08f1133338805cb7385948"
FINAL_SEARCH_544_FIX3_CODE_DELTA = {
    ("M","scripts/validate-live-dockets-contract.mjs"):("afe3900aadf59e43c3c2ae04e72d65a98f07b492","5da72a5c0b4a8cd6bded7fe9ed9585b23b1d9c31"),
    ("A","scripts/validate-site-search-contract.mjs"):(None,"06ea46ea7effc5e06cbea5f92bef337ea48d9a71"),
    ("A","test/validate-site-search-contract.test.mjs"):(None,"5d9ce59dc6dde163cede98abee625492bfc84ff1"),
}

FINAL_SEARCH_544_EXPLORER_SOURCE_SHA = "2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63"
FINAL_SEARCH_544_EXPLORER_BUILT_SHA = "6d17e98c525bc386a8f64fe28872c6a824fd3e0bccefc9804716292172ae51b0"
FINAL_SEARCH_544_EXPLORER_TRANSLATION_BEFORE = b'<script src="/ai-advocate-evidence-lab/auto-translate.js?v=20260817-1" defer></script>'
FINAL_SEARCH_544_EXPLORER_TRANSLATION_AFTER = b'<script src="/ai-advocate-evidence-lab/auto-translate.js?v=20260817-1-fix-20260825-2255" defer></script>'

FINAL_SEARCH_544_SOURCE_DELTA = {
    ("M", ".release/cannainsider-web-source/en.html"): ("ae1b2e5a52a92a57543815cbe8b2325b790ad33b", "50fee3bc4140d1bd43d76ffe8c9b920b48c37add"),
    ("M", ".release/cannainsider-web-source/explorer/app.mjs"): ("1910c108944a0c64d8eb35ac74df856709f4dbbc", "20cec54a29fc0e014c0b1c85783ebf8b59fa6878"),
    ("M", ".release/cannainsider-web-source/explorer/index.html"): ("92667fb27bf701faa6eeb2c60536d6ec56b36935", "973d034c55555eec4bd3bc0116ca6ef9b1d74bd5"),
    ("M", ".release/cannainsider-web-source/explorer/registry.mjs"): ("376ed25722fb28bbca32c2220e29ed79bb9738b9", "b401ec59513cf7b0062c7bbd265793c9c0d62ab4"),
    ("M", ".release/cannainsider-web-source/explorer/thematic.mjs"): ("5052ef8041b8945de3bf308626a2790d4872aff5", "297a95c92c449c3e3c4e16b5f3d1d40483648c2b"),
    ("M", ".release/cannainsider-web-source/index.html"): ("ec1591476d0dd890d6ae4f24116be3805c7af5c4", "b5fda6772fcc485bbbd19b441d073f9eaac8d9a0"),
    ("M", ".release/cannainsider-web-source/news/index.html"): ("020886c62d2e400210b4645b5cdb3d6c423129f9", "e50057adea8a5b500c946a8ccf368353a7cf5668"),
    ("A", ".release/cannainsider-web-source/site-search.js"): (None, "8a0c906162c4355f4403685a92fb4c70eac4fbb2"),
    ("M", ".release/cannainsider-web-source/zpravy/index.html"): ("948326a8dbe7f4c5d9091016626242a57a005094", "4aadb459c8ad58801e0477af5f272b652249c6e1"),
    ("M", ".release/cannainsider-web-successor.json"): ("3e15aa405bc08bbcfe3fbb731db4eea3f2c7f879", "a632edb816034f9721af40396d42581cad66d3df"),
    ("M", "ops/release-pipeline/r8.1-authored/app.classification-v1.mjs"): ("af6c13863bce89169bf1812f153c20fb64fb3f92", "0cddb33edaf6728fab3e77b7c08016ab402020d9"),
    ("M", "ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs"): ("2da60f6a45a2d7c4deff4a7cadfe8ddb0120be3c", "b6eb8288d9ca615b15aa1198a8c80a2a6c5a17e6"),
    ("A", "ops/release-pipeline/r8.1-authored/site-search.js"): (None, "219539d329539dbee52a900e74a366f5ad474a6b"),
    ("M", "ops/release-pipeline/r8.1-authored/thematic.r81-04.mjs"): ("5df6df16adb0908e50188735560500d2b579b6ea", "2ef173d59c02f9c08354dd71e9756f2248b56602"),
    ("M", "test/spisovna-thematic.test.mjs"): ("b141ae96ac22d5f4e21a48e0d0f5f1cb25e7f310", "e00e92468816e1ee19764d525bb19ecbd2fb199b"),
    ("M", "web/en.html"): ("b548f96fa44948300bd02d796cc8f12092c33055", "a6748b94e9387883e4357a6e5c35d6ea8afce8fa"),
    ("M", "web/explorer/app.mjs"): ("1910c108944a0c64d8eb35ac74df856709f4dbbc", "20cec54a29fc0e014c0b1c85783ebf8b59fa6878"),
    ("M", "web/explorer/index.html"): ("92667fb27bf701faa6eeb2c60536d6ec56b36935", "973d034c55555eec4bd3bc0116ca6ef9b1d74bd5"),
    ("M", "web/explorer/registry.mjs"): ("376ed25722fb28bbca32c2220e29ed79bb9738b9", "b401ec59513cf7b0062c7bbd265793c9c0d62ab4"),
    ("M", "web/explorer/thematic.mjs"): ("5052ef8041b8945de3bf308626a2790d4872aff5", "297a95c92c449c3e3c4e16b5f3d1d40483648c2b"),
    ("M", "web/index.html"): ("0d7b787d2cc59131232c3333e2952211564db980", "b76dd9363a88dd8b6e4b17c57b8a8cfc470f277c"),
    ("M", "web/news/index.html"): ("4297156d94d8019fe5533cbde4298b66df812dd8", "6b9b8e3972da82e35bcb83b501c669c5019b6526"),
    ("M", "web/site-search.js"): ("a85208d2b5c81518977688404c89cf6ba9120914", "8a0c906162c4355f4403685a92fb4c70eac4fbb2"),
    ("M", "web/zpravy/index.html"): ("1238149e6718ee23fcf26ee6458fc0c5447f3529", "400f2d57a68ffa9c05f8862ecf1620eaa9f2ce94"),
}
FINAL_SEARCH_544_AUTH_DELTA = {
    ("M", ".release/cannainsider-capsule-authorization.json"): ("8e1fdfdc83fa6b07049c0db3f1f561ef81750369", "8e9759dcac34775e703c810dd3e729daa0cee26b"),
    ("M", ".release/cannainsider-public-capsule.json"): ("e50dc1649323581bf58c5a1fc811f671b2d88fea", "da2c326953f328d958e824e40f4aec9aa816ad9b"),
}
FINAL_SEARCH_544_CODE_DELTA = {
    ("M", ".github/workflows/cannainsider-publish.yml"): ("81f54b480c2f5ef022a0168b0b5b2e153c40d6a7", "80a64a93a95347461e80c9b9efc2ef432a8accaa"),
    ("A", "cannainsider3/r498-protected-review.py"): (None, "65e5cbca2086fd1a5158c92dad1fb64eb2ddb927"),
    ("A", "ops/release-pipeline/publisher_r498_review.py"): (None, "f475a017d449fb53413f15a7f1413571334039e2"),
    ("A", "ops/release-pipeline/test_publisher_r498_review.py"): (None, "df32207273af420bd00afbb56e42d58c3df8e9e6"),
}
FINAL_SEARCH_544_LEDGERS_DELTA = {
    ("A", ".release/cannainsider-source/r498-core58-review.json"): (None, "14bd5b52258816defc6b7db9afdb636a8faf91ec"),
    ("A", ".release/cannainsider-source/r498-purpose123-review.json"): (None, "5f6b473b9192401242b1c27fa7d544c398480113"),
}
FINAL_SEARCH_544_FULL_DELTA = (FINAL_SEARCH_544_SOURCE_DELTA | FINAL_SEARCH_544_AUTH_DELTA |
                              FINAL_SEARCH_544_CODE_DELTA | FINAL_SEARCH_544_LEDGERS_DELTA)
FINAL_SEARCH_544_SCOPE = frozenset(rel for _,rel in FINAL_SEARCH_544_FULL_DELTA)
FINAL_SEARCH_544_WEB_PATHS = frozenset(rel for _,rel in FINAL_SEARCH_544_SOURCE_DELTA if rel.startswith("web/"))
FINAL_SEARCH_544_ASSETS = frozenset(rel[4:] for rel in FINAL_SEARCH_544_WEB_PATHS if rel[4:] not in TEMPLATES)


def verify_final_search_544_artifacts(sync, raw_capsule, raw_auth, capsule_contract):
    """Authenticate actual successful protected and production producers; read only."""
    import io,zipfile
    require(sha(raw_capsule)==FINAL_SEARCH_544_CAPSULE_SHA,"#544 capsule differs")
    cap=capsule_contract.verify_capsule(raw_capsule,raw_auth)
    web=cap["web_assets"]
    require(cap["source_sha"]==web["source_sha"]==FINAL_SEARCH_544_SOURCE
            and cap["documents"]==[] and cap["prior_release_sha"]==FINAL_SEARCH_544_REVISION
            and cap["prior_worker_version"]==FINAL_SEARCH_544_PRIOR_WORKER
            and web["audit_run"]==FINAL_SEARCH_544_AUDIT_RUN
            and web["artifact_sha256"]==FINAL_SEARCH_544_AUDIT_ZIP and len(web["paths"])==20,
            "#544 exact retained capsule scope differs")

    def jobs(rid,source,workflow,event,required,step=None):
        run=sync.run_checked(rid,workflow)
        require(run.get("id")==rid and run.get("head_sha")==source
                and run.get("event")==event and run.get("run_attempt")==1,
                "#544 exact workflow producer differs")
        listing=sync.api(f"actions/runs/{rid}/attempts/1/jobs?per_page=100")
        all_jobs=listing["jobs"]
        require(listing["total_count"]==len(all_jobs)<=100
                and len({j["name"] for j in all_jobs})==len(all_jobs)
                and all(j["conclusion"] in ("success","skipped") for j in all_jobs),
                "#544 exact workflow jobs differ")
        require(required<={j["name"] for j in all_jobs if j["conclusion"]=="success"},
                "#544 exact producer gates did not all succeed")
        if step:
            name,expected_step=step
            selected=[j for j in all_jobs if j["name"]==name]
            require(len(selected)==1 and any(s["name"]==expected_step and s["conclusion"]=="success"
                    for s in selected[0]["steps"]),"#544 exact producer step differs")

    def artifact(rid,name,artifact_id,digest):
        listing=sync.api(f"actions/runs/{rid}/artifacts?per_page=100")
        all_artifacts=listing["artifacts"]
        selected=[a for a in all_artifacts if a.get("name")==name and a.get("expired") is False]
        require(listing["total_count"]==len(all_artifacts)<=100 and len(selected)==1
                and selected[0]["id"]==artifact_id and selected[0]["digest"]=="sha256:"+digest,
                "#544 exact nonexpired artifact identity differs")
        return selected[0]

    jobs(FINAL_SEARCH_544_AUDIT_RUN,FINAL_SEARCH_544_SOURCE,TRUSTED_WORKFLOW,"workflow_dispatch",
        {"route","retained-editorial"},("retained-editorial","Verify the exact retained projection against both anchored snapshots"))
    item=artifact(FINAL_SEARCH_544_AUDIT_RUN,"trusted-public-tree-"+FINAL_SEARCH_544_SOURCE,
                  FINAL_SEARCH_544_AUDIT_ARTIFACT,FINAL_SEARCH_544_AUDIT_ZIP)
    require(item["size_in_bytes"]==FINAL_SEARCH_544_AUDIT_BYTES,"#412 retained archive size differs")
    raw=sync.api(f"actions/artifacts/{FINAL_SEARCH_544_AUDIT_ARTIFACT}/zip",raw=True)
    require(len(raw)==item["size_in_bytes"] and sha(raw)==FINAL_SEARCH_544_AUDIT_ZIP,
            "#412 retained archive bytes differ")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(sorted(z.namelist())==["editorial-payload.zip","editorial-proof.json"]
                and z.getinfo("editorial-payload.zip").file_size==FINAL_SEARCH_544_PAYLOAD_BYTES
                and z.getinfo("editorial-proof.json").file_size==FINAL_SEARCH_544_PROOF_BYTES,
                "#412 retained archive members differ")
        proof_raw=z.read("editorial-proof.json")
        require(sha(proof_raw)==FINAL_SEARCH_544_PROOF_SHA
                and sha(z.read("editorial-payload.zip"))==FINAL_SEARCH_544_PAYLOAD_SHA,
                "#412 exact protected proof or payload differs")
    proof=capsule_contract.parse(proof_raw)
    require(proof.get("source_sha")==FINAL_SEARCH_544_SOURCE
            and proof.get("payload_sha256")==FINAL_SEARCH_544_PAYLOAD_SHA
            and proof.get("prior_receipt_run")==FINAL_SEARCH_544_PRIOR_RECEIPT_RUN
            and proof.get("prior_receipt_sha256")==FINAL_SEARCH_544_PRIOR_RECEIPT_SHA
            and proof.get("prior_receipt_mode")=="html_metadata_apply"
            and proof.get("prior_release_sha")==FINAL_SEARCH_544_REVISION
            and proof.get("prior_snapshot_sha256")==FINAL_SEARCH_544_SNAPSHOT
            and proof.get("prior_worker_version")==FINAL_SEARCH_544_PRIOR_WORKER,
            "#412 protected receipt anchor differs")

    publish=".github/workflows/cannainsider-publish.yml"
    jobs(FINAL_SEARCH_544_RUN,FINAL_SEARCH_544_AUTH,publish,"push",
         {"verify-contract","verify-release","create-public-revision","production","final-readback"},
         ("final-readback","Confirm exact receipt still matches both production hosts"))
    artifact(FINAL_SEARCH_544_RUN,"cannainsider-production-receipt",FINAL_SEARCH_544_RECEIPT_ARTIFACT,FINAL_SEARCH_544_RECEIPT_ZIP)
    receipt=sync.receipt_for(FINAL_SEARCH_544_RUN,evidence=True)
    final=capsule_contract.parse(receipt.raw)
    require(receipt.run_id==FINAL_SEARCH_544_RUN and receipt.identity==(publish,FINAL_SEARCH_544_AUTH,1,"push")
            and sha(receipt.raw)==FINAL_SEARCH_544_RECEIPT_SHA
            and final.get("status")=="live_readback_verified"
            and final.get("authorization_sha")==FINAL_SEARCH_544_AUTH
            and final.get("source_sha")==FINAL_SEARCH_544_SOURCE
            and final.get("capsule_sha256")==FINAL_SEARCH_544_CAPSULE_SHA
            and final.get("baseline_sha")==final.get("target_sha")==FINAL_SEARCH_544_REVISION
            and final.get("runtime_version")==FINAL_SEARCH_544_WORKER
            and final.get("runtime_module_sha256")==FINAL_SEARCH_544_MODULE_SHA
            and final.get("manifest_sha256")==FINAL_SEARCH_544_MANIFEST_SHA
            and final.get("changed_documents")==final.get("downloaded_pdfs")==0
            and [h.get("host") for h in final.get("hosts",[])]==list(sync.HOSTS)
            and all(h.get("registry_count")==498 and h.get("verified_documents")==0 for h in final["hosts"]),
            "#544 authenticated production receipt differs")
    overlay=final.get("editorial_overlay",{})
    require(overlay.get("design_source_sha")==overlay.get("payload_source_sha")==FINAL_SEARCH_544_SOURCE
            and overlay.get("audit_run")==FINAL_SEARCH_544_AUDIT_RUN
            and overlay.get("artifact_sha256")==FINAL_SEARCH_544_AUDIT_ZIP
            and set(overlay.get("files",{}))==set(web["paths"]),
            "#544 receipt retained editorial overlay differs")


def reviewed_final_search_544_paths(base,head,full_delta,run_id,artifacts):
    """Exact source/auth/code/ledger history plus this two-file audit repair.

    The receipt authenticates a web release only. The new ledgers remain
    review-only; this is not an allowance for arbitrary ledger paths, data
    edits, production writes, or a new document release. No current live
    registry data is imported into the distinct legacy audit baseline.
    """
    require(base==FINAL_SEARCH_544_BASE and run_id==FINAL_SEARCH_544_BASE_RUN
            and artifacts==FINAL_SEARCH_544_BASE_ARTIFACTS and SHA.fullmatch(head),
            "#544 ordinary authenticated baseline differs")
    patch_paths={("M",FINAL_SEARCH_544_ROUTINE),("M",FINAL_SEARCH_544_TEST)}
    parents=git("rev-list","--parents","-n","1",head).decode().split()
    fix3=parents[1:2]==[FINAL_SEARCH_544_FIX2_MERGE]
    validator_delta=FINAL_SEARCH_544_FIX3_CODE_DELTA if fix3 else {}
    endpoint_pins=FINAL_SEARCH_544_FULL_DELTA|validator_delta
    expected=set(endpoint_pins)|patch_paths
    require(len(full_delta)==len(expected) and set(full_delta)==expected
            and exact_reviewed_delta(base,head,full_delta,endpoint_pins),
            "#544 full comparison scope or blobs differ")
    for before,after,pins,expected_parents in (
        (base,FINAL_SEARCH_544_SOURCE,FINAL_SEARCH_544_SOURCE_DELTA,[base]),
        (FINAL_SEARCH_544_SOURCE,FINAL_SEARCH_544_AUTH,FINAL_SEARCH_544_AUTH_DELTA,[FINAL_SEARCH_544_SOURCE]),
        (FINAL_SEARCH_544_AUTH,FINAL_SEARCH_544_CODE,FINAL_SEARCH_544_CODE_DELTA,[FINAL_SEARCH_544_AUTH]),
        (FINAL_SEARCH_544_AUTH,FINAL_SEARCH_544_MERGE,FINAL_SEARCH_544_CODE_DELTA,[FINAL_SEARCH_544_AUTH,FINAL_SEARCH_544_CODE]),
        (FINAL_SEARCH_544_MERGE,FINAL_SEARCH_544_LEDGERS,FINAL_SEARCH_544_LEDGERS_DELTA,[FINAL_SEARCH_544_MERGE]),
    ):
        require(git("rev-list","--parents","-n","1",after).decode().split()==[after,*expected_parents],
                "#544 exact intermediate parent differs")
        delta=changes_between(before,after)
        require(len(delta)==len(pins) and set(delta)==set(pins)
                and exact_reviewed_delta(before,after,delta,pins),"#544 exact intermediate scope or blobs differ")
    require(not changes_between(FINAL_SEARCH_544_CODE,FINAL_SEARCH_544_MERGE),"#602 exact merge changed reviewed branch")

    patch_base=FINAL_SEARCH_544_LEDGERS
    test_blob=FINAL_SEARCH_544_NEW_TEST_BLOB
    routine_pin_name=b"FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256"
    routine_pin=FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256
    if parents[1:2]==[FINAL_SEARCH_544_FIX1_MERGE] or fix3:
        # Only the immediate child (or its unchanged ordinary merge) of
        # the known #603 merge may fix the deterministic projection check.
        require(git("rev-list","--parents","-n","1",FINAL_SEARCH_544_FIX1_BRANCH).decode().split()
                ==[FINAL_SEARCH_544_FIX1_BRANCH,FINAL_SEARCH_544_LEDGERS]
                and git("rev-list","--parents","-n","1",FINAL_SEARCH_544_FIX1_MERGE).decode().split()
                ==[FINAL_SEARCH_544_FIX1_MERGE,FINAL_SEARCH_544_LEDGERS,FINAL_SEARCH_544_FIX1_BRANCH]
                and not changes_between(FINAL_SEARCH_544_FIX1_BRANCH,FINAL_SEARCH_544_FIX1_MERGE),
                "#603 immutable audit repair parent or merge differs")
        prior_pins={
            ("M",FINAL_SEARCH_544_ROUTINE):(FINAL_SEARCH_544_OLD_ROUTINE_BLOB,FINAL_SEARCH_544_FIX1_ROUTINE_BLOB),
            ("M",FINAL_SEARCH_544_TEST):(FINAL_SEARCH_544_OLD_TEST_BLOB,FINAL_SEARCH_544_NEW_TEST_BLOB),
        }
        for rev in (FINAL_SEARCH_544_FIX1_BRANCH,FINAL_SEARCH_544_FIX1_MERGE):
            prior_delta=changes_between(FINAL_SEARCH_544_LEDGERS,rev)
            require(len(prior_delta)==2 and set(prior_delta)==patch_paths
                    and exact_reviewed_delta(FINAL_SEARCH_544_LEDGERS,rev,prior_delta,prior_pins),
                    "#603 immutable audit repair code blobs differ")
            raw=git("show",rev+":"+FINAL_SEARCH_544_ROUTINE)
            normalized,count=re.subn(rb'(?m)^FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                            b'FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
            require(count==1 and sha(normalized)==FINAL_SEARCH_544_ROUTINE_NORMALIZED_SHA256,
                    "#603 immutable audit repair normalized identity differs")
        patch_base=FINAL_SEARCH_544_FIX1_MERGE
        test_blob=FINAL_SEARCH_544_FIX2_TEST_BLOB
        routine_pin_name=b"FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256"
        routine_pin=FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256
    if fix3:
        require(git("rev-list","--parents","-n","1",FINAL_SEARCH_544_FIX2_BRANCH).decode().split()
                ==[FINAL_SEARCH_544_FIX2_BRANCH,FINAL_SEARCH_544_FIX1_MERGE]
                and git("rev-list","--parents","-n","1",FINAL_SEARCH_544_FIX2_MERGE).decode().split()
                ==[FINAL_SEARCH_544_FIX2_MERGE,FINAL_SEARCH_544_FIX1_MERGE,FINAL_SEARCH_544_FIX2_BRANCH]
                and not changes_between(FINAL_SEARCH_544_FIX2_BRANCH,FINAL_SEARCH_544_FIX2_MERGE),
                "#604 immutable audit repair parent or merge differs")
        prior_pins={
            ("M",FINAL_SEARCH_544_ROUTINE):(FINAL_SEARCH_544_FIX1_ROUTINE_BLOB,FINAL_SEARCH_544_FIX2_ROUTINE_BLOB),
            ("M",FINAL_SEARCH_544_TEST):(FINAL_SEARCH_544_NEW_TEST_BLOB,FINAL_SEARCH_544_FIX2_TEST_BLOB),
        }
        for rev in (FINAL_SEARCH_544_FIX2_BRANCH,FINAL_SEARCH_544_FIX2_MERGE):
            prior_delta=changes_between(FINAL_SEARCH_544_FIX1_MERGE,rev)
            require(len(prior_delta)==2 and set(prior_delta)==patch_paths
                    and exact_reviewed_delta(FINAL_SEARCH_544_FIX1_MERGE,rev,prior_delta,prior_pins),
                    "#604 immutable audit repair code blobs differ")
            raw=git("show",rev+":"+FINAL_SEARCH_544_ROUTINE)
            normalized,count=re.subn(rb'(?m)^FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                            b'FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
            require(count==1 and sha(normalized)==FINAL_SEARCH_544_FIX2_ROUTINE_NORMALIZED_SHA256,
                    "#604 immutable audit repair normalized identity differs")
        patch_base=FINAL_SEARCH_544_FIX2_MERGE
        test_blob=FINAL_SEARCH_544_FIX3_TEST_BLOB
        routine_pin_name=b"FINAL_SEARCH_544_FIX3_ROUTINE_NORMALIZED_SHA256"
        routine_pin=FINAL_SEARCH_544_FIX3_ROUTINE_NORMALIZED_SHA256
    if parents==[head,patch_base]:
        amendment=head
    else:
        require(len(parents)==3 and parents[:2]==[head,patch_base] and SHA.fullmatch(parents[2]),
                "#544 audit repair merge differs")
        amendment=parents[2]
        require(git("rev-list","--parents","-n","1",amendment).decode().split()==[amendment,patch_base]
                and not changes_between(amendment,head),"#544 audit repair merge differs from reviewed branch")
    patch_delta=changes_between(patch_base,amendment)
    patch_expected=patch_paths|set(validator_delta)
    require(len(patch_delta)==len(patch_expected) and set(patch_delta)==patch_expected
            and (not validator_delta or exact_reviewed_delta(patch_base,amendment,patch_delta,validator_delta)),
            "#544 audit repair exact code scope or validator blobs differ")
    for rev in (base,FINAL_SEARCH_544_LEDGERS):
        for path,blob in ((FINAL_SEARCH_544_ROUTINE,FINAL_SEARCH_544_OLD_ROUTINE_BLOB),
                          (FINAL_SEARCH_544_TEST,FINAL_SEARCH_544_OLD_TEST_BLOB)):
            require(git("ls-tree",rev,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                    "#544 old audit code blob differs")
    for rev in {amendment,head}:
        require(git("ls-tree",rev,"--",FINAL_SEARCH_544_TEST)==
                f"100644 blob {test_blob}\t{FINAL_SEARCH_544_TEST}\n".encode()
                and re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(FINAL_SEARCH_544_ROUTINE.encode())+rb"\n",
                                git("ls-tree",rev,"--",FINAL_SEARCH_544_ROUTINE)),
                "#544 repaired audit test or routine mode differs")
        raw=git("show",rev+":"+FINAL_SEARCH_544_ROUTINE)
        normalized,count=re.subn(rb'(?m)^'+re.escape(routine_pin_name)+rb' = "[a-f0-9]{64}"$',
                        routine_pin_name+b' = "'+b'0'*64+b'"',raw)
        require(count==1 and sha(normalized)==routine_pin,
                "#544 repaired audit routine identity differs")
    sync=import_at("exact_544_historical_receipt_reader",ROOT/"cannainsider3/sync-public-mirrors.py")
    contract=import_at("exact_544_capsule_contract",ROOT/"ops/release-pipeline/publisher_capsule.py")
    verify_final_search_544_artifacts(sync,git("show",FINAL_SEARCH_544_AUTH+":"+PUBLISHER_CAPSULE),
                                      git("show",FINAL_SEARCH_544_AUTH+":"+PUBLISHER_AUTH),contract)
    return FINAL_SEARCH_544_SCOPE|frozenset(rel for _,rel in validator_delta)


# Next R498 combined code-only compatibility from the exact successful
# ordinary #416 baseline (not the retained editorial source-only lane).
# This map is a finite code review, not a Publisher authorization or waiver.
R498_COMBINED_AUDIT_BASE = "07c9f1b9281267e9c420b8b87b0df3f367d967f6"
R498_COMBINED_AUDIT_RUN = 51778002154
R498_COMBINED_BASE_ARTIFACTS = {'tree': (17845980759, 'e5ac9629fada79611820701a2f6b466e5aa15e96d9608a0e4e8f5d51fd2c25bd'), 'report': (17845706797, '0b6ed0e38c86ce0163ffee71ba75751168f6bf9194259a27f546125debd6778f')}
R498_COMBINED_CODE_DELTA = {
    ('M', '.github/workflows/trusted-pdf-shard-diagnostic.yml'): ('55effec980248009ea0189865d2ed39ce0ecef03', 'b4b9cb1913b8d7a46c48f6c8513d1ca645cc837b'),
    ('A', 'cannainsider3/editorial-r498-ui-contract.py'): (None, '67fe550f2108e8501ed52806b5cc078ab20ad56d'),
    ('M', 'cannainsider3/editorial-retained-successor.py'): ('dd26b36b3d7cc221211554cece8b1a18ed9cc239', 'b2fe47c4dd5a9e9a39184d13a6c36b08ab1f8921'),
    ('M', 'cannainsider3/prepare-retained-editorial-audit.py'): ('529cd4a249a62ed3623f5ebfb8a210c04b28990a', 'e2764e385964f612afcfac2834ca282a813ace48'),
    ('A', 'cannainsider3/test_editorial_r498_ui_contract.py'): (None, '79d4bd95e5e41edaf6cc5f39afccaa2ee9245168'),
    ('M', '.github/workflows/cannainsider-publish.yml'): ('80a64a93a95347461e80c9b9efc2ef432a8accaa', 'bbd5ffa16f01c8419ee972d9eb4b0f0ea87c42b9'),
    ('A', 'cannainsider3/r498-protected-apply.py'): (None, '44e8ba98a1cb6b67419cb07e83b6f79068e7b759'),
    ('A', 'cannainsider3/r498-protected-combined.py'): (None, '36700024972b4b49509625d177ffc47743176cd4'),
    ('M', 'cannainsider3/sync-public-mirrors.py'): ('56b6cf07e546364c1fe2ef311bf303302456b322', '477f009e6e79cf4d302bf33c91ca4f077aa28a9f'),
    ('A', 'ops/release-pipeline/publisher_r498_apply.py'): (None, 'ef7f531de4d8419601cfdbc1298f284c90e92e3b'),
    ('A', 'ops/release-pipeline/test_publisher_r498_dispatch.py'): (None, '473372760666638f2acc5df222841a707385ac79'),
}
R498_COMBINED_ROUTINE = "scripts/routine_publication.py"
R498_COMBINED_TEST = "ops/whole-tree-reuse/test_routine_publication.py"
R498_COMBINED_BASE_ROUTINE_BLOB = "43f02bd6ad26c081d72f0fe86dd909782417e99f"
R498_COMBINED_BASE_TEST_BLOB = "be18e64779db59d420b1771062495e0b8ac17357"
R498_COMBINED_TEST_BLOB = "bf8178fde7c315d7fbbfec7c3f2c7eca4781a7a9"
R498_COMBINED_ROUTINE_NORMALIZED_SHA256 = "21f5ab91ff64a9026c1f350f44656d35e4227e0b1948dee7384c1d1fcdb2af39"


def reviewed_r498_combined_code_paths(base,head,full_delta,run_id,artifacts):
    """Recognize only this immutable code-only child and unchanged normal merge.

    A retained editorial source or typed publication authorization must use its
    own existing protected path. Unrelated paths/statuses, incomplete proof,
    wrong ancestry, mode changes, and later code/data edits fail closed.
    """
    if base!=R498_COMBINED_AUDIT_BASE:
        return frozenset()
    code_paths={rel for _,rel in R498_COMBINED_CODE_DELTA}
    if not any(rel in code_paths for _,rel in full_delta):
        return frozenset()
    require(run_id==R498_COMBINED_AUDIT_RUN and bool(R498_COMBINED_BASE_ARTIFACTS)
            and artifacts==R498_COMBINED_BASE_ARTIFACTS and SHA.fullmatch(head),
            "R498 combined exact ordinary audit baseline differs")
    audit_paths={("M",R498_COMBINED_ROUTINE),("M",R498_COMBINED_TEST)}
    expected=set(R498_COMBINED_CODE_DELTA)|audit_paths
    require(len(full_delta)==len(expected) and set(full_delta)==expected
            and exact_reviewed_delta(base,head,full_delta,R498_COMBINED_CODE_DELTA),
            "R498 combined reviewed code paths or blobs differ")
    parents=git("rev-list","--parents","-n","1",head).decode().split()
    if parents==[head,base]:
        reviewed=head
    else:
        require(len(parents)==3 and parents[:2]==[head,base] and SHA.fullmatch(parents[2]),
                "R498 combined reviewed code merge parent differs")
        reviewed=parents[2]
        require(git("rev-list","--parents","-n","1",reviewed).decode().split()==[reviewed,base]
                and not changes_between(reviewed,head),
                "R498 combined merge differs from reviewed code branch")
    delta=changes_between(base,reviewed)
    require(len(delta)==len(expected) and set(delta)==expected
            and exact_reviewed_delta(base,reviewed,delta,R498_COMBINED_CODE_DELTA),
            "R498 combined reviewed code branch scope or blobs differ")
    for path,blob in ((R498_COMBINED_ROUTINE,R498_COMBINED_BASE_ROUTINE_BLOB),
                      (R498_COMBINED_TEST,R498_COMBINED_BASE_TEST_BLOB)):
        require(git("ls-tree",base,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                "R498 combined base audit code differs")
    for rev in {reviewed,head}:
        require(git("ls-tree",rev,"--",R498_COMBINED_TEST)==
                f"100644 blob {R498_COMBINED_TEST_BLOB}\t{R498_COMBINED_TEST}\n".encode()
                and re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(R498_COMBINED_ROUTINE.encode())+rb"\n",
                                git("ls-tree",rev,"--",R498_COMBINED_ROUTINE)),
                "R498 combined routine/test mode or test blob differs")
        raw=git("show",rev+":"+R498_COMBINED_ROUTINE)
        normalized,count=re.subn(rb'(?m)^R498_COMBINED_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'R498_COMBINED_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
        require(count==1 and sha(normalized)==R498_COMBINED_ROUTINE_NORMALIZED_SHA256,
                "R498 combined routine code identity differs")
    return frozenset(code_paths)


R498_553_BASE = "12086b6ec83617fffda901115c972b65147ef736"
R498_553_BASE_RUN = 51778698224
R498_553_BASE_ARTIFACTS = {"tree":(17845297972,"2cf019ad0e7bfd4a76b231e2d5451424d3a71c1c9ef4dffa9cac6b87392c13ef"),"report":(17845669488,"920bf05ea51046c817a814b762c249303d969e277d37a56a755d359467d0edf2")}
R498_553_SOURCE = "ce488f5ffdc177327808f8847d992333e54a3a43"
R498_553_AUTH = "494178f3b75ab0a90c41cafe8bce877bd7ba1c20"
R498_553_RUN = 51780785592
R498_553_CAPSULE_SHA = "453f330c9bcf95fda502174af4aac11e3f434a2b4430fb385ed20ec4fe8bfb54"
R498_553_AUTH_SHA = "7b40bef80101640090439d58380de87e80cc908096bdde1c26bbfc0ac50d0336"
R498_553_RECEIPT_SHA = "7828e1f0ba99b9e1653e9515a50669609582a189b39808d2e7aef7d052d30655"
R498_553_RECEIPT_ARTIFACT = (17846179089,"bbc2b9669d3cc36f9ca2357d251dceb464e1d99247321bfa1d93010c00823140",2692)
R498_553_FULL_DELTA = {
    ("M", ".release/cannainsider-capsule-authorization.json"): ("8e9759dcac34775e703c810dd3e729daa0cee26b", "1644b05e8d1f6c77807dad949b70ac2e3a12b6b3"),
    ("M", ".release/cannainsider-public-capsule.json"): ("da2c326953f328d958e824e40f4aec9aa816ad9b", "1e8cc09ff7f12071ba1fd690d9d6890509e21c40"),
    ("M", ".release/cannainsider-web-source/explorer/app.mjs"): ("20cec54a29fc0e014c0b1c85783ebf8b59fa6878", "f5fc169aeab2d0a888fb8e2f914440449a1c72fe"),
    ("M", ".release/cannainsider-web-source/explorer/document-evidence.mjs"): ("3631b97d389d7afbda1ccce0abae835bf0af7ae8", "b7880fbcb6055c41223cbee4848ae114d0e4e953"),
    ("M", ".release/cannainsider-web-source/explorer/registry.mjs"): ("b401ec59513cf7b0062c7bbd265793c9c0d62ab4", "8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac"),
    ("M", ".release/cannainsider-web-successor.json"): ("a632edb816034f9721af40396d42581cad66d3df", "3de40bbacbb6fa977846bcad1a3e60bdad924a16"),
    ("M", "ops/release-pipeline/r8.1-authored/app.classification-v1.mjs"): ("0cddb33edaf6728fab3e77b7c08016ab402020d9", "1cfbd2675c3f23ebbb78638bb68600173068beca"),
    ("M", "ops/release-pipeline/r8.1-authored/document-evidence.mjs"): ("03c258224ddc83ec1c97edf1a7509d6399aad304", "9398c6b5406e5d7c1ceba96dfb14602b653427f3"),
    ("M", "ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs"): ("b6eb8288d9ca615b15aa1198a8c80a2a6c5a17e6", "97a11b2b7ba2c46ed11504efadd1f3a243dcf971"),
    ("M", "test/spisovna-thematic.test.mjs"): ("e00e92468816e1ee19764d525bb19ecbd2fb199b", "d26f7bc6486804a904d04c9772bda72f7480c7c0"),
    ("M", "web/explorer/app.mjs"): ("20cec54a29fc0e014c0b1c85783ebf8b59fa6878", "f5fc169aeab2d0a888fb8e2f914440449a1c72fe"),
    ("M", "web/explorer/document-evidence.mjs"): ("3631b97d389d7afbda1ccce0abae835bf0af7ae8", "b7880fbcb6055c41223cbee4848ae114d0e4e953"),
    ("M", "web/explorer/registry.mjs"): ("b401ec59513cf7b0062c7bbd265793c9c0d62ab4", "8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac"),
}
R498_553_AUTH_DELTA = {k:v for k,v in R498_553_FULL_DELTA.items() if k[1] in (PUBLISHER_AUTH,PUBLISHER_CAPSULE)}
R498_553_SOURCE_DELTA = {k:v for k,v in R498_553_FULL_DELTA.items() if k not in R498_553_AUTH_DELTA}
R498_553_WEB_PATHS = frozenset(rel for _,rel in R498_553_SOURCE_DELTA if rel.startswith("web/"))
R498_553_ASSET_SHA = {
    "explorer/app.mjs":"5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50",
    "explorer/document-evidence.mjs":"96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d",
    "explorer/registry.mjs":"1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83",
}
R498_553_ROUTINE = "scripts/routine_publication.py"
R498_553_TEST = "ops/whole-tree-reuse/test_routine_publication.py"
R498_553_OLD_ROUTINE = "a6a52a696dfdd51278d045d6a115a9ed4f37de91"
R498_553_OLD_TEST = "bf8178fde7c315d7fbbfec7c3f2c7eca4781a7a9"
R498_553_NEW_TEST = "1f479d7e9add92502bf932e1a5afa359104ed988"
R498_553_ROUTINE_NORMALIZED_SHA256 = "f61b61a967414837205d670591f2f4781888e093bd6358fff9ab2e7e4f6c6082"


def verify_r498_553_receipt(sync, raw_capsule, raw_auth):
    """Exact typed handoff; use the existing protected persisted-receipt verifier.

    receipt_for authenticates the protected #551 producer/ZIP, prior #544 receipt,
    owner capsule, protected #553 prepare/switch/final jobs and prepared state,
    immutable public revision, canonical manifest and exact receipt evidence.
    No provider token or publication authorization is created by this routine.
    """
    require(sha(raw_capsule)==R498_553_CAPSULE_SHA and sha(raw_auth)==R498_553_AUTH_SHA,
            "#553 exact capsule or owner authorization differs")
    listing=sync.api(f"actions/runs/{R498_553_RUN}/artifacts?per_page=100")
    items=listing["artifacts"];matches=[a for a in items if a.get("name")=="cannainsider-production-receipt" and a.get("expired") is False]
    require(listing["total_count"]==len(items)<=100 and len(matches)==1
            and (matches[0]["id"],matches[0]["digest"],matches[0]["size_in_bytes"])==
                (R498_553_RECEIPT_ARTIFACT[0],"sha256:"+R498_553_RECEIPT_ARTIFACT[1],R498_553_RECEIPT_ARTIFACT[2]),
            "#553 receipt artifact identity differs")
    receipt=sync.receipt_for(R498_553_RUN,evidence=True)
    require(receipt.run_id==R498_553_RUN and receipt.identity==(".github/workflows/cannainsider-publish.yml",R498_553_AUTH,1,"workflow_dispatch")
            and sha(receipt.raw)==R498_553_RECEIPT_SHA,"#553 authenticated persisted receipt differs")
    final=json.loads(receipt.raw);cap=json.loads(raw_capsule);meta=cap["metadata_delta"]
    require(cap["scope"]=="r498_p1_worker_first_v1" and cap["source_sha"]==R498_553_SOURCE and cap["documents"]==[]
            and final["mode"]==cap["scope"] and final["status"]=="live_readback_verified"
            and final["authorization_sha"]==R498_553_AUTH and final["source_sha"]==R498_553_SOURCE
            and final["capsule_sha256"]==R498_553_CAPSULE_SHA and final["editorial_overlay"]==meta["editorial_overlay"]
            and final["protected_review_run"]==cap["combined_proof_run_id"]==51779852410
            and final["protected_review_sha256"]==cap["combined_proof_sha256"]
            and final["manifest_sha256"]==meta["target_manifest_sha256"]
            and final["canonical_sha256"]==meta["target_canonical_sha256"]
            and final["runtime_snapshot_sha256"]==meta["target_snapshot_sha256"]
            and final["runtime_module_sha256"]==meta["target_runtime_module_sha256"]
            and final["target_sha"]==final["runtime_revision"]=="d06aca0062670c8fe593d0126a955d18dc5ab8ce"
            and final["runtime_version"]=="df1651f6-b9fd-4a7a-8772-b9d3429b5158"
            and final["changed_documents"]==final["downloaded_pdfs"]==final["r2_writes"]==final["pdf_writes"]==0
            and final["changed_metadata_records"]==169
            and final["hosts"]==[{"host":h,"registry_count":498,"verified_documents":0} for h in sync.HOSTS],
            "#553 exact production and overlay scope differs")
    return final


def reviewed_r498_553_paths(base,head,full_delta,run_id,artifacts):
    """Only #417 -> #419 source -> #553 owner authorization -> this exact code fix."""
    require(base==R498_553_BASE and run_id==R498_553_BASE_RUN and artifacts==R498_553_BASE_ARTIFACTS and SHA.fullmatch(head),
            "#553 exact ordinary baseline identity differs")
    audit_paths={("M",R498_553_ROUTINE),("M",R498_553_TEST)}
    expected=set(R498_553_FULL_DELTA)|audit_paths
    require(len(full_delta)==len(expected) and set(full_delta)==expected and
            exact_reviewed_delta(base,head,full_delta,R498_553_FULL_DELTA),"#553 exact complete source/auth/repair scope differs")
    for start,end,pins in ((base,R498_553_SOURCE,R498_553_SOURCE_DELTA),(R498_553_SOURCE,R498_553_AUTH,R498_553_AUTH_DELTA)):
        delta=changes_between(start,end)
        require(git("rev-list","--parents","-n","1",end).decode().split()==[end,start]
                and len(delta)==len(pins) and set(delta)==set(pins) and exact_reviewed_delta(start,end,delta,pins),
                "#553 exact immutable source/auth history differs")
    parents=git("rev-list","--parents","-n","1",head).decode().split()
    if parents==[head,R498_553_AUTH]:
        reviewed=head
    else:
        require(len(parents)==3 and parents[:2]==[head,R498_553_AUTH] and SHA.fullmatch(parents[2]),
                "#553 audit repair merge ancestry differs")
        reviewed=parents[2]
        require(git("rev-list","--parents","-n","1",reviewed).decode().split()==[reviewed,R498_553_AUTH] and
                not changes_between(reviewed,head),"#553 audit repair merge differs from reviewed branch")
    delta=changes_between(R498_553_AUTH,reviewed)
    require(len(delta)==2 and set(delta)==audit_paths,"#553 audit repair must be exact two-file code only")
    for rev in (base,R498_553_SOURCE,R498_553_AUTH):
        for path,blob in ((R498_553_ROUTINE,R498_553_OLD_ROUTINE),(R498_553_TEST,R498_553_OLD_TEST)):
            require(git("ls-tree",rev,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                    "#553 historical audit code identity differs")
    for rev in {reviewed,head}:
        require(git("ls-tree",rev,"--",R498_553_TEST)==f"100644 blob {R498_553_NEW_TEST}\t{R498_553_TEST}\n".encode()
                and re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(R498_553_ROUTINE.encode())+rb"\n",
                    git("ls-tree",rev,"--",R498_553_ROUTINE)),"#553 audit repair mode or test identity differs")
        raw=git("show",rev+":"+R498_553_ROUTINE)
        normalized,count=re.subn(rb'(?m)^R498_553_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'R498_553_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
        require(count==1 and sha(normalized)==R498_553_ROUTINE_NORMALIZED_SHA256,"#553 audit repair code identity differs")
    sync=import_at("exact_553_historical_receipt_reader",ROOT/"cannainsider3/sync-public-mirrors.py")
    receipt=verify_r498_553_receipt(sync,git("show",R498_553_AUTH+":"+PUBLISHER_CAPSULE),
                                      git("show",R498_553_AUTH+":"+PUBLISHER_AUTH))
    overlay=receipt["editorial_overlay"]["files"]
    for path,digest in R498_553_ASSET_SHA.items():
        raw=git("show",R498_553_SOURCE+":web/"+path)
        require(sha(raw)==digest and raw==git("show",R498_553_SOURCE+":.release/cannainsider-web-source/"+path)
                and overlay[path]["sha256"]==digest and overlay[path]["size"]==len(raw),
                "#553 exact retained asset identity differs")
    return frozenset(rel for _,rel in R498_553_FULL_DELTA)


# Finite reviewed, read-only code/ledger transitions. The caller must pin a
# successful ordinary audit pair and exact path/blob endpoints; no path-prefix
# permission and no source, public tree or publication authorization mutation.
R498_P2_420_BASE = "60d71f3008fcfe8a9c816a7261b2a348c14a310a"
R498_P2_420_RUN = 51783366000
R498_P2_420_ARTIFACTS = {"tree":(17846729979,"c0bffb1dd784fa0af6fcb786018d83a8743910a6e1cf195f1c4340d9329ff73d"),"report":(17846889446,"34982ab556cd1083cf13099d1bac4f3ae6ac33a62bb4b17dd34941f82d1575af")}
R498_P2_608_BRANCH = "892c90fe522c3ce164e7a6da236956f5215ea6ed"
R498_P2_608_MERGE = "6c2ae1eac0eec3dd124f6193eb63a9f590bc45e2"
R498_P2_LEDGER_CHILD = "b589458096a91194bbe9cae665cdd96e404750cf"
R498_P2_CODE_DELTA = {
    ("M",".github/workflows/cannainsider-publish.yml"):("bbd5ffa16f01c8419ee972d9eb4b0f0ea87c42b9","29c0933744bbf624c9d50cb62e28e17f9cef687e"),
    ("A","cannainsider3/r498-protected-citations-review.py"):(None,"a7a8acdb449d865fbd3d04241f32a3e7989ba7f7"),
    ("A","ops/release-pipeline/publisher_r498_citations_review.py"):(None,"ab67dee1c13da0a1df2d7bcded1f4601d31ccde7"),
    ("A","ops/release-pipeline/test_publisher_r498_citations_review.py"):(None,"df40e6fc31486cdd204543a90732c2069ce2a5b2"),
}
R498_P2_LEDGER = ".release/cannainsider-source/r498-citation438-review.json"
R498_P2_LEDGER_DELTA = {("A",R498_P2_LEDGER):(None,"0a9bbde58bcf84b8ab01538964f07c12569706c7")}
R498_P2_LEDGER_SHA = "3bdded8c0cdf13e488c099330f4ed1e5afcfc156a6c23360a33b6b7dfb8af888"
R498_P2_ROUTE_SCOPE = frozenset(rel for _,rel in R498_P2_CODE_DELTA)|{R498_P2_LEDGER}
R498_P2_ROUTINE = "scripts/routine_publication.py"
R498_P2_TEST = "ops/whole-tree-reuse/test_routine_publication.py"
R498_P2_OLD_ROUTINE = "50907907060bbd742c7b7eca2880307c5a633ae1"
R498_P2_OLD_TEST = "1f479d7e9add92502bf932e1a5afa359104ed988"
R498_P2_NEW_TEST = "7595e67342d4c14b9bbc8f227f3ea5e24f3266b9"
R498_P2_ROUTINE_NORMALIZED_SHA256 = "780d4d3d6a3fb88e4a5e0141ddd5f9c184c409a4da32d64470e27aba8afe4eac"


def exact_readonly_review_transition(base,head,pins,reviewed_paths,*,branch=None):
    """Reusable structural verifier for finite reviewed no-projection path sets.

    No caller can authorize web, project-memory, privacy, policy, PDF, capsule
    or authorization changes through this helper. It admits only the explicit
    immutable blob manifest supplied by a separately reviewed contract.
    """
    require(SHA.fullmatch(base) and SHA.fullmatch(head) and base!=head and
            {rel for _,rel in pins}==set(reviewed_paths) and
            len(pins)==len(reviewed_paths) and pins,"incomplete reviewed code/ledger manifest")
    forbidden={PUBLISHER_AUTH,PUBLISHER_CAPSULE,"scripts/publication_redaction.py"}
    for (status,rel),(prior,target) in pins.items():
        require(status in ("A","M") and ((status=="A" and prior is None) or (status=="M" and SHA.fullmatch(prior or "")))
                and SHA.fullmatch(target) and rel not in forbidden
                and not PurePosixPath(rel).is_absolute() and ".." not in PurePosixPath(rel).parts
                and PurePosixPath(rel).as_posix()==rel
                and not rel.startswith(("web/","project-memory/","public/","release-site/"))
                and not PurePosixPath(rel).suffix.lower()==".pdf"
                and not re.search(r"(?i)(?:^|[/._-])(policy|privacy|authorization)(?:[/._-]|$)",rel),
                "review-only transition touches protected input or invalid regular path")
    delta=changes_between(base,head)
    require(len(delta)==len(pins) and set(delta)==set(pins) and exact_reviewed_delta(base,head,delta,pins),
            "review-only path/blob/mode scope differs")
    if branch is None:
        require(git("rev-list","--parents","-n","1",head).decode().split()==[head,base],
                "review-only change is not immediate child")
    else:
        require(SHA.fullmatch(branch) and git("rev-list","--parents","-n","1",head).decode().split()==[head,base,branch]
                and git("rev-list","--parents","-n","1",branch).decode().split()==[branch,base]
                and not changes_between(branch,head),"review-only merge differs from immutable reviewed branch")
        delta=changes_between(base,branch)
        require(len(delta)==len(pins) and set(delta)==set(pins) and exact_reviewed_delta(base,branch,delta,pins),
                "review-only immutable branch path/blob/mode scope differs")
    return frozenset(reviewed_paths)


def reviewed_r498_p2_420_paths(base,head,full_delta,run_id,artifacts):
    require(base==R498_P2_420_BASE and run_id==R498_P2_420_RUN and artifacts==R498_P2_420_ARTIFACTS and SHA.fullmatch(head),
            "P2 review-only exact ordinary baseline differs")
    scope=R498_P2_CODE_DELTA|R498_P2_LEDGER_DELTA
    audit={("M",R498_P2_ROUTINE),("M",R498_P2_TEST)}
    expected=set(scope)|audit
    require(len(full_delta)==len(expected) and set(full_delta)==expected and
            exact_reviewed_delta(base,head,full_delta,scope),"P2 review-only full path/blob scope differs")
    code=exact_readonly_review_transition(base,R498_P2_608_MERGE,R498_P2_CODE_DELTA,
            frozenset(rel for _,rel in R498_P2_CODE_DELTA),branch=R498_P2_608_BRANCH)
    ledger=exact_readonly_review_transition(R498_P2_608_MERGE,R498_P2_LEDGER_CHILD,R498_P2_LEDGER_DELTA,
            {R498_P2_LEDGER})
    raw=git("show",R498_P2_LEDGER_CHILD+":"+R498_P2_LEDGER)
    require(sha(raw)==R498_P2_LEDGER_SHA and len(raw)==332114,"P2 exact documentary review ledger differs")
    review=json.loads(raw)
    require(review.get("schema")=="cannainsider_r498_relation_review_v1" and review.get("authority")=="NONE_REVIEW_ONLY"
            and review.get("stage")=="P2_DOCUMENTARY_CITATION_REVIEW_ONLY" and review.get("prior_run")==51769016622
            and review.get("document_count")==498 and review.get("typed_annotations")==0 and review.get("changed_rows")==154
            and review.get("retained_changed_rows")==44 and len(review.get("endpoints",[]))==229 and len(review.get("edges",[]))==438,
            "P2 reviewed ledger is not document-citation only")
    parents=git("rev-list","--parents","-n","1",head).decode().split()
    if parents==[head,R498_P2_LEDGER_CHILD]:
        reviewed=head
    else:
        require(len(parents)==3 and parents[:2]==[head,R498_P2_LEDGER_CHILD] and SHA.fullmatch(parents[2]),
                "P2 audit repair merge ancestry differs")
        reviewed=parents[2]
        require(git("rev-list","--parents","-n","1",reviewed).decode().split()==[reviewed,R498_P2_LEDGER_CHILD]
                and not changes_between(reviewed,head),"P2 audit repair merge differs from reviewed branch")
    delta=changes_between(R498_P2_LEDGER_CHILD,reviewed)
    require(len(delta)==2 and set(delta)==audit,"P2 audit repair must be two exact code files")
    for rev in (base,R498_P2_608_BRANCH,R498_P2_608_MERGE,R498_P2_LEDGER_CHILD):
        for path,blob in ((R498_P2_ROUTINE,R498_P2_OLD_ROUTINE),(R498_P2_TEST,R498_P2_OLD_TEST)):
            require(git("ls-tree",rev,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                    "P2 historical audit code identity differs")
    for rev in {reviewed,head}:
        require(git("ls-tree",rev,"--",R498_P2_TEST)==f"100644 blob {R498_P2_NEW_TEST}\t{R498_P2_TEST}\n".encode()
                and re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(R498_P2_ROUTINE.encode())+rb"\n",
                    git("ls-tree",rev,"--",R498_P2_ROUTINE)),"P2 audit repair mode or test blob differs")
        raw=git("show",rev+":"+R498_P2_ROUTINE)
        normalized,count=re.subn(rb'(?m)^R498_P2_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'R498_P2_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
        require(count==1 and sha(normalized)==R498_P2_ROUTINE_NORMALIZED_SHA256,"P2 audit repair code identity differs")
    require(code|ledger==R498_P2_ROUTE_SCOPE,"P2 exact review-only scope differs")
    return code|ledger


# Next P2 protected UI + combined/apply admission, only after the actual
# successful ordinary audit of the preceding exact main. Unsealed constants
# are deliberately fail-closed; all paths are the reviewed immutable blobs.
R498_P2_COMBINED_BASE = "9a1cefa9d1512b49a21559b1f0527b9467380e9f"
R498_P2_COMBINED_BASE_RUN = 51785211356
R498_P2_COMBINED_BASE_ARTIFACTS = {'tree': (17848906144, '6e8ee62a6d67d81309f864273b900de8eaa2cc85a143aadcd66b76cbaacaa476'), 'report': (17848368738, '699e8afc683718b407652a82353851ce3686fd0a0bd6a6414904decc522a9ed1')}
R498_P2_COMBINED_CODE_DELTA = {
    ('A', 'cannainsider3/editorial-r498-p2-ui-contract.py'): (None, 'f047d2b2f7182a90d6f5e57b9797e451d1c1b34a'),
    ('A', 'cannainsider3/r498-protected-p2-apply.py'): (None, '34e0dc4d225847cbc51b6d5ac1b3bc93f200cb43'),
    ('A', 'cannainsider3/r498-protected-p2-combined.py'): (None, 'fcf0e9af53c2d0f33dbe09494cce37d8a51ba3b9'),
    ('A', 'cannainsider3/test_editorial_r498_p2_ui_contract.py'): (None, '5374d8ef1d5e21faef67c7777c52a2396f17cb19'),
    ('A', 'ops/release-pipeline/publisher_r498_p2_combined.py'): (None, 'f389f8343ccc869ea43a27f7d0cb89bb80c4e7b0'),
    ('A', 'ops/release-pipeline/test_publisher_r498_p2_combined.py'): (None, '12f33073ced8b473b469b98f18e9e690a2ae64ed'),
    ('M', '.github/workflows/cannainsider-publish.yml'): ('29c0933744bbf624c9d50cb62e28e17f9cef687e', 'd4b44599be2d8aacaa8af8cc33bf5439fcf91a3b'),
    ('M', '.github/workflows/trusted-pdf-shard-diagnostic.yml'): ('b4b9cb1913b8d7a46c48f6c8513d1ca645cc837b', 'cf7c59de6f344bbc2b0dbdadb630b9aeb9464d04'),
    ('M', 'cannainsider3/editorial-retained-successor.py'): ('b2fe47c4dd5a9e9a39184d13a6c36b08ab1f8921', '590b4b68fc0a4342fb2f82f0ce6cbf12de216e26'),
    ('M', 'cannainsider3/prepare-retained-editorial-audit.py'): ('e2764e385964f612afcfac2834ca282a813ace48', 'bac015cfc874c9059f7984f61cf0049df281f15c'),
    ('M', 'cannainsider3/sync-public-mirrors.py'): ('477f009e6e79cf4d302bf33c91ca4f077aa28a9f', '0c041a7985a4e57cf6f3919cf250a3f66e1cbe4d'),
}
R498_P2_COMBINED_SCOPE = frozenset(rel for _,rel in R498_P2_COMBINED_CODE_DELTA)
R498_P2_COMBINED_ROUTINE = "scripts/routine_publication.py"
R498_P2_COMBINED_TEST = "ops/whole-tree-reuse/test_routine_publication.py"
R498_P2_COMBINED_OLD_ROUTINE = "7c38e8268dd39e1ffff90fc6fac0d712e6f75852"
R498_P2_COMBINED_OLD_TEST = "7595e67342d4c14b9bbc8f227f3ea5e24f3266b9"
R498_P2_COMBINED_NEW_TEST = "1ba0838f24030e3fafce8fe85c3fea921f58fe00"
R498_P2_COMBINED_ROUTINE_NORMALIZED_SHA256 = "80a648430a0416fa6597de745a6c6f6f6bfbf0eeb600cf246ded9c43950ba75b"


def verify_p2_trusted_workflow_splice(before,after):
    """Only a parent-blob loader leaf + two new existing test invocations.

    This is not a trusted-audit routing waiver. The ordinary audit job must
    be byte-identical; the new leaf is optional on immutable parent trees.
    """
    old=b'for leaf in ("editorial-final-search-contract.py","editorial-r498-ui-contract.py"):'
    new=b'for leaf in ("editorial-final-search-contract.py","editorial-r498-ui-contract.py","editorial-r498-p2-ui-contract.py"):'
    old_test=b' test_editorial_r498_ui_contract)\n'
    new_test=b' test_editorial_r498_ui_contract test_editorial_r498_p2_ui_contract)\n'
    require(before.count(old)==1 and before.count(old_test)==2 and after.count(new)==1 and after.count(new_test)==2
            and before.count(b"\n  audit:\n")==after.count(b"\n  audit:\n")==1
            and before.split(b"\n  audit:\n",1)[1]==after.split(b"\n  audit:\n",1)[1]
            and after==before.replace(old,new,1).replace(old_test,new_test),
            "P2 trusted workflow is not exact read-only loader/test extension")
    return True


def reviewed_r498_p2_combined_code_paths(base,head,full_delta,run_id,artifacts):
    if base!=R498_P2_COMBINED_BASE or not any(rel in R498_P2_COMBINED_SCOPE for _,rel in full_delta):
        return frozenset()
    require(run_id==R498_P2_COMBINED_BASE_RUN and bool(R498_P2_COMBINED_BASE_ARTIFACTS)
            and artifacts==R498_P2_COMBINED_BASE_ARTIFACTS and SHA.fullmatch(head),
            "P2 combined exact ordinary audit baseline differs")
    audit_paths={("M",R498_P2_COMBINED_ROUTINE),("M",R498_P2_COMBINED_TEST)}
    expected=set(R498_P2_COMBINED_CODE_DELTA)|audit_paths
    require(len(full_delta)==len(expected) and set(full_delta)==expected
            and exact_reviewed_delta(base,head,full_delta,R498_P2_COMBINED_CODE_DELTA),
            "P2 combined exact code paths/blobs differ")
    parents=git("rev-list","--parents","-n","1",head).decode().split()
    if parents==[head,base]:
        reviewed=head
    else:
        require(len(parents)==3 and parents[:2]==[head,base] and SHA.fullmatch(parents[2]),
                "P2 combined reviewed code merge parent differs")
        reviewed=parents[2]
        require(git("rev-list","--parents","-n","1",reviewed).decode().split()==[reviewed,base] and
                not changes_between(reviewed,head),"P2 combined merge differs from immutable reviewed branch")
    delta=changes_between(base,reviewed)
    require(len(delta)==len(expected) and set(delta)==expected
            and exact_reviewed_delta(base,reviewed,delta,R498_P2_COMBINED_CODE_DELTA),
            "P2 combined reviewed branch scope or blobs differ")
    # The exact review manifest contains only these finite code paths. The
    # trusted workflow is independently reconstructed instead of relaxing any
    # ordinary lane gate. No source ledger, authorization, PDF or web asset.
    require(len(R498_P2_COMBINED_SCOPE)==11 and all(rel not in (PUBLISHER_AUTH,PUBLISHER_CAPSULE)
            and not rel.startswith(("web/","project-memory/",".release/","public/","release-site/"))
            and not PurePosixPath(rel).suffix.lower()==".pdf" for rel in R498_P2_COMBINED_SCOPE),
            "P2 combined is not reviewed code-only path scope")
    for path,blob in ((R498_P2_COMBINED_ROUTINE,R498_P2_COMBINED_OLD_ROUTINE),(R498_P2_COMBINED_TEST,R498_P2_COMBINED_OLD_TEST)):
        require(git("ls-tree",base,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                "P2 combined base audit code differs")
    trusted_before=git("show",base+":"+TRUSTED_WORKFLOW)
    for rev in {reviewed,head}:
        require(git("ls-tree",rev,"--",R498_P2_COMBINED_TEST)==f"100644 blob {R498_P2_COMBINED_NEW_TEST}\t{R498_P2_COMBINED_TEST}\n".encode()
                and re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(R498_P2_COMBINED_ROUTINE.encode())+rb"\n",
                        git("ls-tree",rev,"--",R498_P2_COMBINED_ROUTINE)),
                "P2 combined routine/test mode or test blob differs")
        raw=git("show",rev+":"+R498_P2_COMBINED_ROUTINE)
        normalized,count=re.subn(rb'(?m)^R498_P2_COMBINED_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'R498_P2_COMBINED_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
        require(count==1 and sha(normalized)==R498_P2_COMBINED_ROUTINE_NORMALIZED_SHA256,
                "P2 combined audit code identity differs")
        verify_p2_trusted_workflow_splice(trusted_before,git("show",rev+":"+TRUSTED_WORKFLOW))
    return R498_P2_COMBINED_SCOPE


# #426 ordinary audit recovery: owner withdrew P2 publication authority.
# Retain the immutable UI review commit in Git, restore its 17 source paths
# byte-for-byte to the authenticated #423 source, and retain the three exact
# semantic-stop code changes from #611. This is not a P2 projection.
R498_P2_426_BASE = "7b452454baab973a0b7de7763d54cd898a067e14"
R498_P2_426_BASE_RUN = 51785921172
R498_P2_426_BASE_ARTIFACTS = {
    "tree": (17847944574, "c043a05862d09c8afa3d8a1b19cdde9b951e5f2d648d83ff9a73bb36bf5715a7"),
    "report": (17848419834, "bb1d5dd71fac7aaf19673124306418264cafb31032c4a48d8a3200225d3eb026"),
}
R498_P2_426_REVIEW_SOURCE = "238eb9f807335693db7a505d2fc8a6e6ed356e2d"
R498_P2_426_STOP_BRANCH = "3d18b2c4138a93cace289099d91ddeff6dc2009f"
R498_P2_426_STOP_MERGE = "5f355f54132cb5d2a1c3e628cbd73609233d3f69"
R498_P2_426_UI_DELTA = {
    ('M', '.release/cannainsider-web-source/en.html'): ('50fee3bc4140d1bd43d76ffe8c9b920b48c37add', 'a4e61e0dd622895d15d9b111b06ee20c2088c29e'),
    ('M', '.release/cannainsider-web-source/explorer/app.mjs'): ('f5fc169aeab2d0a888fb8e2f914440449a1c72fe', 'cd9ea559b3186be8f82847681b01283f5ad6a142'),
    ('M', '.release/cannainsider-web-source/explorer/document-evidence.mjs'): ('b7880fbcb6055c41223cbee4848ae114d0e4e953', '490078f719c0d46b0a2242a99de77490a8b3380f'),
    ('M', '.release/cannainsider-web-source/explorer/index.html'): ('973d034c55555eec4bd3bc0116ca6ef9b1d74bd5', '1b57d59b05090848a147e422165adf6ade460a84'),
    ('M', '.release/cannainsider-web-source/explorer/registry.mjs'): ('8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac', 'fcafeb559fa0f1ab89e13dd97d12d2cc8365d952'),
    ('M', '.release/cannainsider-web-source/index.html'): ('b5fda6772fcc485bbbd19b441d073f9eaac8d9a0', 'efe5668ce12a67645d851fc272c5328519da0245'),
    ('M', '.release/cannainsider-web-successor.json'): ('3de40bbacbb6fa977846bcad1a3e60bdad924a16', 'ceb7e49d1895b0f21e6113a9fce303d5d39c23d5'),
    ('M', 'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs'): ('1cfbd2675c3f23ebbb78638bb68600173068beca', 'e144a561af19ba411f6be2ea160c2b990f869bd0'),
    ('M', 'ops/release-pipeline/r8.1-authored/document-evidence.mjs'): ('9398c6b5406e5d7c1ceba96dfb14602b653427f3', '4ba103d66d9d81806257c934c2ef5c9f3b09b139'),
    ('M', 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs'): ('97a11b2b7ba2c46ed11504efadd1f3a243dcf971', '4a37981f20a8e8cf42010f8e6e8dc619f83cfb96'),
    ('M', 'test/spisovna-thematic.test.mjs'): ('d26f7bc6486804a904d04c9772bda72f7480c7c0', '0c88d1d0e251892faad51f0c03081032fcb7fbd0'),
    ('M', 'web/en.html'): ('a6748b94e9387883e4357a6e5c35d6ea8afce8fa', '7423d01f9a4762c93f6a0e6a419d883874de0000'),
    ('M', 'web/explorer/app.mjs'): ('f5fc169aeab2d0a888fb8e2f914440449a1c72fe', 'cd9ea559b3186be8f82847681b01283f5ad6a142'),
    ('M', 'web/explorer/document-evidence.mjs'): ('b7880fbcb6055c41223cbee4848ae114d0e4e953', '490078f719c0d46b0a2242a99de77490a8b3380f'),
    ('M', 'web/explorer/index.html'): ('973d034c55555eec4bd3bc0116ca6ef9b1d74bd5', '1b57d59b05090848a147e422165adf6ade460a84'),
    ('M', 'web/explorer/registry.mjs'): ('8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac', 'fcafeb559fa0f1ab89e13dd97d12d2cc8365d952'),
    ('M', 'web/index.html'): ('b76dd9363a88dd8b6e4b17c57b8a8cfc470f277c', '11a3380113085742ef8eeadb05a70c8b727bbc63'),
}
R498_P2_426_STOP_DELTA = {
    ('M', 'ops/release-pipeline/publisher_r498_p2_combined.py'): ('f389f8343ccc869ea43a27f7d0cb89bb80c4e7b0', '83e03db3b2892ef99fe485456272e5bfee426337'),
    ('M', 'ops/release-pipeline/publisher_r498_review.py'): ('f475a017d449fb53413f15a7f1413571334039e2', '970a8d6f7d9ed86b368b2dd4c5fe7fdac9dbefba'),
    ('M', 'ops/release-pipeline/test_publisher_r498_p2_combined.py'): ('12f33073ced8b473b469b98f18e9e690a2ae64ed', 'aa36a35a3c4593366e20a7ce083315220efc0efe'),
}
R498_P2_426_SCOPE = frozenset(rel for _,rel in R498_P2_426_STOP_DELTA)
R498_P2_426_ROUTINE = "scripts/routine_publication.py"
R498_P2_426_TEST = "ops/whole-tree-reuse/test_routine_publication.py"
R498_P2_426_OLD_ROUTINE = "85bb8b37f8f7ed57b2e23299dc93fb7899e73294"
R498_P2_426_OLD_TEST = "1ba0838f24030e3fafce8fe85c3fea921f58fe00"
R498_P2_426_NEW_TEST = "fb605c900dcc194bf89778d0258f6896bd1db25d"
R498_P2_426_ROUTINE_NORMALIZED_SHA256 = "2fa423be20d399613609cc6708f7014b7bcf8a46af1276e8ec5f4da36ef2c1af"

def reviewed_r498_p2_426_restore_paths(base,head,full_delta,run_id,artifacts):
    if base!=R498_P2_426_BASE or not any(rel in R498_P2_426_SCOPE for _,rel in full_delta):
        return frozenset()
    require(run_id==R498_P2_426_BASE_RUN and artifacts==R498_P2_426_BASE_ARTIFACTS
            and SHA.fullmatch(head),"#426 exact ordinary audit baseline differs")
    audit={("M",R498_P2_426_ROUTINE),("M",R498_P2_426_TEST)}
    # All 17 source paths must be restored. Only semantic stop and this audit
    # guard/test may differ from #423. No publication overlay, ledger or PDF.
    expected=set(R498_P2_426_STOP_DELTA)|audit
    require(len(full_delta)==len(expected) and set(full_delta)==expected
            and exact_reviewed_delta(base,head,full_delta,R498_P2_426_STOP_DELTA),
            "#426 source-only candidate must be restored; exact stop/audit paths differ")
    source,branch,merged=R498_P2_426_REVIEW_SOURCE,R498_P2_426_STOP_BRANCH,R498_P2_426_STOP_MERGE
    def exact_step(old,new,pins):
        delta=changes_between(old,new)
        require(len(delta)==len(pins) and set(delta)==set(pins)
                and exact_reviewed_delta(old,new,delta,pins),"#426 exact historical path/blob/mode scope differs")
    require(git("rev-list","--parents","-n","1",source).decode().split()==[source,base]
            and git("rev-list","--parents","-n","1",branch).decode().split()==[branch,source]
            and git("rev-list","--parents","-n","1",merged).decode().split()==[merged,source,branch]
            and not changes_between(branch,merged),"#426 immutable source/stop ancestry differs")
    exact_step(base,source,R498_P2_426_UI_DELTA)
    exact_step(source,branch,R498_P2_426_STOP_DELTA)
    exact_step(source,merged,R498_P2_426_STOP_DELTA)
    intent=git_json(source,".release/cannainsider-web-successor.json")
    require(intent.get("production_authority") is False
            and intent.get("schema")=="retained-editorial-r498-p2-ui-v1"
            and intent.get("r498_target_canonical_sha256")=="abcd603180b639ca01a66005e09d937fd9c57342ffaa30c59bf205954357e7c6",
            "#426 prior candidate intent is not exact revoked P2 review-only source")
    parents=git("rev-list","--parents","-n","1",head).decode().split()
    if parents==[head,merged]:
        reviewed=head
    else:
        require(len(parents)==3 and parents[:2]==[head,merged] and SHA.fullmatch(parents[2]),
                "#426 restoration ancestry differs")
        reviewed=parents[2]
        require(git("rev-list","--parents","-n","1",reviewed).decode().split()==[reviewed,merged]
                and not changes_between(reviewed,head),"#426 restoration merge differs from exact reviewed branch")
    restore={key:(new,old) for key,(old,new) in R498_P2_426_UI_DELTA.items()}
    for rev in {reviewed,head}:
        delta=changes_between(merged,rev)
        require(len(delta)==len(restore)+len(audit) and set(delta)==set(restore)|audit
                and exact_reviewed_delta(merged,rev,delta,restore),"#426 exact 17-path restoration differs")
        for (_,path),(old,_) in R498_P2_426_UI_DELTA.items():
            require(git("ls-tree",rev,"--",path)==f"100644 blob {old}\t{path}\n".encode(),
                    "#426 candidate source still present in ordinary tree")
        require(git("ls-tree",rev,"--",R498_P2_426_TEST)==f"100644 blob {R498_P2_426_NEW_TEST}\t{R498_P2_426_TEST}\n".encode()
                and re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(R498_P2_426_ROUTINE.encode())+rb"\n",
                    git("ls-tree",rev,"--",R498_P2_426_ROUTINE)),"#426 audit restore code or mode differs")
        raw=git("show",rev+":"+R498_P2_426_ROUTINE)
        normalized,count=re.subn(rb'(?m)^R498_P2_426_ROUTINE_NORMALIZED_SHA256 = "[a-f0-9]{64}"$',
                        b'R498_P2_426_ROUTINE_NORMALIZED_SHA256 = "'+b'0'*64+b'"',raw)
        require(count==1 and sha(normalized)==R498_P2_426_ROUTINE_NORMALIZED_SHA256,
                "#426 exact audit guard identity differs")
    for rev in (base,source,branch,merged):
        for path,blob in ((R498_P2_426_ROUTINE,R498_P2_426_OLD_ROUTINE),(R498_P2_426_TEST,R498_P2_426_OLD_TEST)):
            require(git("ls-tree",rev,"--",path)==f"100644 blob {blob}\t{path}\n".encode(),
                    "#426 historical audit guard identity differs")
    # Keep prior trusted tree, projection assets and PDF inventory unchanged.
    return R498_P2_426_SCOPE

def verified_publisher_handoff(base,head,changes):
    """Return only paths proven by the existing Publisher capsule contract.

    Every commit touching Publisher source/capsule paths in the comparison range
    must be either one isolated source handoff or its immediate two-file
    authorization child. This is transaction validation, not a .release bypass.
    """
    relevant={rel for _,rel in changes if rel in (PUBLISHER_AUTH,PUBLISHER_CAPSULE) or rel.startswith(PUBLISHER_SOURCE)}
    if not relevant:
        return frozenset()
    # Dispatch to the exact #409 lineage only for its immutable baseline.
    # The historic isolated archive-restoration verifier remains independent.
    if base=="aa2542d1900872f745317ebb98b03f90355300b2":
        known_html19=reviewed_html19_540_handoff(base,head,changes)
        if known_html19:
            require(known_html19==relevant,"HTML19 exact historical handoff scope differs")
            return known_html19
    capsule_contract=import_at("publisher_capsule_contract",ROOT/"ops/release-pipeline/publisher_capsule.py")
    commits=git("rev-list","--reverse","--topo-order",base+".."+head,"--",PUBLISHER_AUTH,PUBLISHER_CAPSULE,PUBLISHER_SOURCE).decode().splitlines()
    require(commits,"Publisher paths changed without a transaction")
    covered=set();sources=set();a10_sources=set();snow_seen=[]
    for commit in commits:
        parents=git("rev-list","--parents","-n","1",commit).decode().split()
        require(len(parents)==2,"Publisher transaction commit must have one parent")
        parent=parents[1];delta=changes_between(parent,commit);paths={rel for _,rel in delta}
        if paths=={PUBLISHER_AUTH,PUBLISHER_CAPSULE}:
            raw_capsule=git("show",commit+":"+PUBLISHER_CAPSULE)
            raw_auth=git("show",commit+":"+PUBLISHER_AUTH)
            typed=capsule_contract.parse(raw_capsule)
            if "a11_combined_metadata_v1" in typed:
                if base==A11_LINEAGE_BASE and commit==A11_LINEAGE_INITIAL_AUTH:
                    # Do not admit anything for the failed initial attempt.
                    # Its exact parent, two blobs and final endpoints are
                    # authenticated ONLY by the corrected complete chain.
                    continue
                admitted=verified_a11_handoff(base,head,changes,commit,parent,raw_capsule,raw_auth,capsule_contract)
                covered.update(admitted)
                relevant.update(admitted)
                continue
            if "public_copy_sha_reconciliation_worker_20_v1" in typed:
                require(parent==typed.get("source_sha"),"A10 Worker authorization is not immediate source child")
                source_parents=git("rev-list","--parents","-n","1",parent).decode().split()
                require(len(source_parents)==2,"A10 Worker source is not single-parent")
                builder=source_parents[1]
                transport,ledger,inventory,manifest,builder,proof=exact_a10_worker_source(parent,builder,changes_between(builder,parent))
                for path in (PUBLISHER_CAPSULE,PUBLISHER_AUTH):
                    require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+rb"\n",
                        git("ls-tree",commit,"--",path)),"A10 Worker authorization path not regular Git blob")
                transport.verify_capsule(raw_capsule,raw_auth,ledger,inventory,manifest,builder,proof)
                covered.update(paths)
                continue
            if "public_copy_sha_reconciliation_20_v1" in typed:
                # Exact typed D1-only metadata handoff is neither ordinary PDF
                # append nor a legacy publication authorization. Authenticate
                # only its source/capsule paths using the same Publisher parser.
                a10=import_at("publisher_a10_exact",ROOT/"cannainsider3/a10-same-worker-transaction.py")
                require(parent==typed.get("source_sha") and parent in a10_sources,
                        "A10 authorization is not immediate child of its verified source")
                for path in (PUBLISHER_CAPSULE,PUBLISHER_AUTH):
                    require(re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(path.encode())+rb"\n",
                        git("ls-tree",commit,"--",path)),"A10 authorization path is not a regular Git blob")
                a10.verify_capsule(raw_capsule,raw_auth,git("show",parent+":"+a10.LEDGER_PATH),
                                  git("show",parent+":"+a10.INVENTORY_PATH))
                covered.update(paths)
                continue
            cap=capsule_contract.verify_capsule(raw_capsule,raw_auth)
            source=cap["source_sha"]
            if "archive_restoration_v1" in cap:
                require(archive_restore_authorization_delta(parent,commit,delta),"invalid exact archive restoration authorization delta")
                covered.update(paths)
                continue
            if "web_assets" in cap and cap["documents"]==[]:
                verified_snow_handoff(base,head,commit,parent,cap,raw_capsule,snow_seen)
                covered.update(paths)
                continue
            require(parent==source and source in sources,"authorization is not immediate child of a verified source handoff")
            registry=json.loads(git("show",source+":"+PUBLISHER_SOURCE+"data/documents-2026.json"))
            rows=capsule_contract.by_id(registry)
            require(set(rows)=={d["id"] for d in cap["documents"]},"source registry differs from authorized batch")
            expected={PUBLISHER_SOURCE+"data/documents-2026.json"}
            for d in cap["documents"]:
                require(capsule_contract.public_identity(rows[d["id"]])==d,"source registry identity differs from capsule")
                path=PUBLISHER_SOURCE+d["pdf"];expected.add(path)
                pdf=git("show",source+":"+path)
                capsule_contract.verify_pdf(d,pdf,pdf)
            tree=set(git("ls-tree","-r","--name-only",source,"--",PUBLISHER_SOURCE).decode().splitlines())
            require(tree==expected,"source handoff tree contains unrelated or missing objects")
            covered.update(paths)
        else:
            require(paths and all(rel.startswith(PUBLISHER_SOURCE) for rel in paths),"Publisher transaction changes unrelated paths")
            require(all(status in ("A","M","D") for status,_ in delta),"invalid Publisher source status")
            a10_worker_path=PUBLISHER_SOURCE+"a10-worker-ready20.json"
            if any(path==a10_worker_path for _,path in delta):
                exact_a10_worker_source(commit,parent,delta)
                covered.update(paths)
                continue
            a10_path=PUBLISHER_SOURCE+"a10-ready20.json"
            if any(path==a10_path and status in ("A","M") for status,path in delta):
                a10=import_at("publisher_a10_exact",ROOT/"cannainsider3/a10-same-worker-transaction.py")
                require(paths=={a10.INVENTORY_PATH} and len(delta)==1 and
                    re.fullmatch(rb"100644 blob [a-f0-9]{40}\t"+re.escape(a10_path.encode())+rb"\n",
                        git("ls-tree",commit,"--",a10_path)),"A10 source handoff is not an isolated regular inventory")
                inventory=capsule_contract.parse(git("show",commit+":"+a10_path))
                expected={"schema_version":1,a10.KIND:a10.reviewed_inventory(git("show",commit+":"+a10.LEDGER_PATH))}
                require(inventory==expected and type(inventory["schema_version"]) is int,"A10 source inventory differs")
                a10_sources.add(commit)
            else:sources.add(commit)
            covered.update(paths)
    if snow_seen:
        require(len(snow_seen)==len(SNOW_CHAIN),"incomplete retained web authorization sequence")
        covered.update(SNOW_PATHS)
        relevant.update(rel for _,rel in changes if rel in SNOW_PATHS)
    require(relevant<=covered,"unverified Publisher path in comparison delta")
    return frozenset(relevant)

# Exact reviewed capsule/test changes, independent of the document transaction.
CAPSULE_REVIEWED_BLOBS = {
    "ops/release-pipeline/publisher_capsule.py": (
        {"1394d28aa4abb4eb78d42367cbc075c80155bfb7"}, "465624ed8421516eb5bef01f00fe48719fc30e39"),
    "ops/release-pipeline/test_publisher_capsule.py": (
        {"453ba6b02ef85fa88d8652358e6cba40d88b9823", "814a2091e2d59d58d151bbfbd51847f2e28263bf"}, "73e8010ea858858a917bff4a70f496b44f94dc81"),
}

# Reviewed technical Publisher transitions do not alter PDF audit identities.
PUBLISHER_TECHNICAL_DELTA = {
    ("M", ".github/workflows/cannainsider-publish.yml"): ("340becbac4dc949499e5d31f73771d22fa20c957", "d7eda4a67e29f6c7df5440e400ddc36049297d75"),
    ("M", "cannainsider3/sync-public-mirrors.py"): ("2638e6530e3e3928dfc0fa2383e092e9db2d16f6", "58e7940b3277f5003ea24d81e7dad952a681d5d7"),
    ("M", "cannainsider3/test_activate_public_mirror.py"): ("d6f1c846f3258744ac23a0267487c639e1e6fe5a", "d4564a2f1d373aa8ae3c1be1aa61d60c06d25caf"),
    ("A", "cannainsider3/wrangler.d1.json"): (None, "86b5b0d87499637c287fd43fedf0b6045b8b5c78"),
}

# Exact paired read-only verifier and regression adjustment for web-only.
WEB_ONLY_READBACK_DELTA = {
    ("M","scripts/verify-cannainsider-production.mjs"): ("22f97754cf7f4a8730f66054ceb23b32af50da71","24b5236898fe8fce22e9f1220d06aa540f4223c7"),
    ("M","test/verify-cannainsider-production.test.mjs"): ("1f76f1a8312d0e89cfcf2c282d3ab9c800973fc2","26e470544d6b613963d456510c77beefa85dfaa7"),
}


# Exact code-only A10/A11 successor from the authenticated successful
# trusted audit #392 (51600186852). This does not authorize publication.
A10_A11_SHARED_TECHNICAL_BASE = "fab7e2dec1d5f97f8d711db0f14f79a6fb9c64b6"
A10_A11_SHARED_TECHNICAL_DELTA = {
    ('A', 'cannainsider3/a10-transport-contract.py'): (None, 'ef1010ce86e16af946c371f2369368ea242afa41'),
    ('A', 'cannainsider3/a10-worker-protected-transaction.py'): (None, 'f96949a69bed5261f202a9b48bc0f1e9493bf9e6'),
    ('A', 'cannainsider3/a11-protected-transaction.py'): (None, 'dbb3b23c48a22710a7eedd2a55e9adc949a22fd5'),
    ('A', 'cannainsider3/runtime-a10-transport-reconciliation.mjs'): (None, '3718a5456b8f27d0847a1985b2dfce39582c3e98'),
    ('A', 'cannainsider3/runtime-a10-transport-reconciliation.test.mjs'): (None, '2d5c771940fc550422cc0142a1ebc84911d6803c'),
    ('A', 'cannainsider3/test_a10_transport_contract.py'): (None, '267a7d19608a8c2200e557939251e19925d42ecc'),
    ('A', 'cannainsider3/test_a10_worker_protected_transaction.py'): (None, '070dd9564357be3e4c3589b3223ff859240b056d'),
    ('A', 'cannainsider3/test_a11_protected_transaction.py'): (None, '9846304987fb242c6de0b9c094d18d90258f6f2d'),
    ('M', '.github/workflows/cannainsider-publish.yml'): ('2972fbec627b5c7be63a22458cc0b6b76f1b3297', '61968a666ce41e88692ec2d412ddf8032322762b'),
    ('M', 'cannainsider3/a10-same-worker-transaction.py'): ('47b012ad4dd40b86c24407bbc4079cd7fb8380a3', '3813ee673a0669e83e633fe7cc3d6346b05f7a8a'),
    ('M', 'cannainsider3/activate-public-mirror.py'): ('a794c5b194554211af95976c7a75f08d5616ef1f', '621884bdcb06c0fa2f940811356673b297e53ef5'),
    ('M', 'cannainsider3/editorial-retained-successor.py'): ('18a5e2749aecbb93b86293fa7ed8662444b5cbc2', '14b0d1e62fe731901d9ed22f328bb1e6a9a72508'),
    ('M', 'cannainsider3/recipient-metadata-transaction.py'): ('ec40cbc2b808b26fc246c82533a1db0b518eee10', '7a57674178a92fb0a562806b1d8a7c2afbae3f7d'),
    ('M', 'cannainsider3/sync-public-mirrors.py'): ('c391544adc7f7b4750718d6dc9db72f08b9d8359', '8d198eab0bdcf2601c53a2b6175db2ceefa00266'),
    ('M', 'ops/release-pipeline/publisher_capsule.py'): ('f13339cdf230ac2dcc4d42eebc4f48e5c95c7f89', '58fa8f27ead387a54ed6ebd1895a406e14f2f7d5'),
    ('M', 'ops/release-pipeline/publisher_relation_correction.py'): ('1cbbc2b84b5910bfb221dffe201e06cd697b202a', '0503ac0e2c0a476268c5efc1ffacacffecb826c1'),
}
A10_A11_SHARED_AUDIT_FILES = frozenset({("M","scripts/routine_publication.py"),
    ("M","ops/whole-tree-reuse/test_routine_publication.py")})

# Cumulative #504 source/auth transaction after the verified #392 audit.
# These precise public source endpoints do not themselves authorize writing;
# the normal exact Publisher handoff verifier must authenticate all eleven.
A10_A11_SHARED_504_SOURCE_DELTA = {
    ("M", ".release/cannainsider-capsule-authorization.json"): ("f6984f1ae46048c217d10bc47c96b764e61bff8f", "329459be32d9082b1c0bc52309fea63fdce99d1a"),
    ("M", ".release/cannainsider-public-capsule.json"): ("b4c0b22c1e5e9c64e1cc91e94decbe72f3544b0b", "c96dcf94ed153c5c119c4daebf917cfdceb8d45a"),
    ("D", ".release/cannainsider-source/a10-ready20.json"): ("31a8625f66798e21eece095241b6f7316eca5243", None),
    ("M", ".release/cannainsider-source/data/documents-2026.json"): ("ec55d28e00e126b86c87191c22087dddd092dd94", "232437ccb7abbe9b70866c384a12332e865552a6"),
    ("A", ".release/cannainsider-source/documents/2026-11-27/mk-74550-2026-priloha-mk-26464-2015-oc-verna-kopie.pdf"): (None, "bd82abb5a9b69855bc718eb787c942e360a8c289"),
    ("A", ".release/cannainsider-source/documents/2026-11-27/mk-74550-2026-priloha-mk-34460-2013-oc.pdf"): (None, "112f73fd33fa990c25ac4bf37a5210f176547a58"),
    ("A", ".release/cannainsider-source/documents/2026-11-27/mk-74550-2026-priloha-mk-34571-2026-socns-verna-kopie.pdf"): (None, "5a7bfd6b9307f6235e74de36b9c5fada235dbcbf"),
    ("D", ".release/cannainsider-source/documents/2026-11-27/mk-74550-2026-priloha-mk-69581-2024-socns.pdf"): ("4e7ab8655a26c1a6bb28811452b167285071f784", None),
    ("A", ".release/cannainsider-source/documents/2026-11-27/mk-74550-2026-priloha-mk-73197-2015-oc.pdf"): (None, "cecbb0d99f7d214a48c84a0786887bd3553acc41"),
    ("A", ".release/cannainsider-source/documents/2026-11-27/mk-74550-2026-priloha-mk-81797-2025-socns-verna-kopie.pdf"): (None, "1d22b593ef50ac0583f532d09f7ee322a23449a7"),
    ("A", ".release/cannainsider-source/documents/report-04082026-010/120-mv-127234-6-obp-2026-2026-10-12.pdf"): (None, "79795e4806ff7947087d9a076906b2f61b2e331f"),
}

def reviewed_a10_a11_joint_paths(base,head,changes,verified_handoff=frozenset()):
    """Exact 16 code + 2 audit files + the verified #504 11-path handoff."""
    expected=set(A10_A11_SHARED_TECHNICAL_DELTA)|A10_A11_SHARED_AUDIT_FILES|set(A10_A11_SHARED_504_SOURCE_DELTA)
    source_paths=frozenset(rel for _,rel in A10_A11_SHARED_504_SOURCE_DELTA)
    if (base!=A10_A11_SHARED_TECHNICAL_BASE or not SHA.fullmatch(head)
            or len(changes)!=len(expected) or set(changes)!=expected
            or source_paths!=verified_handoff):
        return frozenset()
    if not exact_reviewed_delta(base,head,changes,A10_A11_SHARED_TECHNICAL_DELTA|A10_A11_SHARED_504_SOURCE_DELTA):
        return frozenset()
    return frozenset(rel for _,rel in A10_A11_SHARED_TECHNICAL_DELTA)


def reviewed_publisher_technical_paths(base,head,changes):
    reviewed = PUBLISHER_TECHNICAL_DELTA | AUTHORITY_REGRESSION_DELTA
    paths=frozenset(rel for status,rel in changes
                     if (status,rel) in reviewed
                     and exact_reviewed_delta(base,head,changes,{(status,rel):reviewed[(status,rel)]}))
    if exact_reviewed_delta(base,head,changes,WEB_ONLY_READBACK_DELTA):
        paths|=frozenset(rel for _,rel in WEB_ONLY_READBACK_DELTA)
    # Both immutable-parent loader and its regression must be the exact
    # reviewed pair; ordinary scanner/finalizer gates still run.
    if base in (HTML19_540_AUDIT_BASE,HTML19_540_AUTH) and exact_reviewed_delta(base,head,changes,FINAL_SEARCH_540_ROUTE_DELTA):
        paths|=frozenset(rel for _,rel in FINAL_SEARCH_540_ROUTE_DELTA)
    return paths


# Exact reviewed A10 read-only code/ledger blobs. No PDF, source capsule,
# private policy contract, public registry or production authorization path.
# An independent normal audit still runs; this is only ancestor compatibility.
A10_READONLY_DELTA = {
    ('M', '.github/workflows/cannainsider-publish.yml'): ('8f4169ba0c6e802ebee9b54fa6642ce10b189c4e', '9b77b9c6fe9c89e912daa764ef6bba7df18c3e59'),
    ('M', '.github/workflows/trusted-pdf-shard-diagnostic.yml'): ('385588d60b9a053ace8f3ae01051a601badf1792', '64314f299b5d42813bfcae7e9b020481b595a4e8'),
    ('M', 'ops/pdf-runtime/run-offline-fragment.sh'): ('6c019588f306e99fc343ee7c94aa483e0b6391ee', 'e4efe4d5263e1ee228a84aebc5f9d4c3ae2b65ff'),
    ('M', 'cannainsider3/recipient-metadata-transaction.py'): ('483a77d6f2409f17dffcb59bdd381580473607e0', 'ec40cbc2b808b26fc246c82533a1db0b518eee10'),
    ('M', 'ops/release-pipeline/publisher_capsule.py'): ('ec534ca0f7537151a2cf88504895dc9ec7002468', '0e8efb6bb92c472ff1ea60869b331cd7d7b5b280'),
    ('A', 'ops/release-pipeline/publisher_public_copy_sha_reconciliation.py'): (None, 'e63ae305a39622b065f6b371860660f71efd4d50'),
    ('A', 'ops/release-pipeline/test_publisher_public_copy_sha_reconciliation.py'): (None, 'a7da9f4264bc5c362147a47d365f97c9fe84923a'),
    ('A', 'ops/release-pipeline/test_public_copy_sha_review_integration.py'): (None, 'fd5c96b4fd7a8fd230de08224cbf11c4731aacd3'),
    ('A', 'cannainsider3/public-copy-sha-readonly-proof.py'): (None, 'f16715505c2b4508a0785f61c7eafa4f20a64c8e'),
    ('A', 'cannainsider3/test_public_copy_sha_readonly_proof.py'): (None, '69fab44a2c421db3d8f18d02c242969563563748'),
    ('A', 'ops/release-pipeline/a10-review-ledger.json'): (None, '3074958483b156b025a6bc8af804688508d21d47'),
    ('A', 'scripts/a10-policy-readonly.py'): (None, '1b87abef4e0e63b1feca07c26c29b08b98a027c2'),
    ('A', 'scripts/test_a10_policy_readonly.py'): (None, 'c389afd7c814c44712ade872d62ff15f57cf74ef'),
    ('M', 'ops/release-pipeline/select_release.py'): ('5f3e03da37d63036a071b309d34336292567c58e', '847ff70d02f37a48053a875aa0f50f833be22a3a'),
    ('M', 'ops/release-pipeline/test_completion_identity.py'): ('f66568472833d90072dd3f2487592a3e20d44a45', 'e22dd94d4e0d1c2955ca38db8c832f4baf9114b8'),
    ('M', 'ops/whole-tree-reuse/test_routine_publication.py'): ('da1d0c83e5e615616d92b730c88ada8c2d09fc58', '6ff453e6469bb519b550230502661a0abf9bc1f1'),
}

A10_EXECUTABLE_WRAPPER = "ops/pdf-runtime/run-offline-fragment.sh"

def reviewed_a10_readonly_paths(base,head,changes):
    # The existing generic matcher is intentionally 100644-only. Preserve
    # the single historical executable wrapper as 100755 on BOTH endpoints;
    # never accept a lost executable bit or broaden the rule to other files.
    paths={rel for _,rel in A10_READONLY_DELTA}
    actual={x for x in changes if x[1] in paths}
    if actual!=set(A10_READONLY_DELTA):
        return frozenset()
    executable=("M",A10_EXECUTABLE_WRAPPER)
    regular={k:v for k,v in A10_READONLY_DELTA.items() if k!=executable}
    if not exact_reviewed_delta(base,head,changes,regular):
        return frozenset()
    before,after=A10_READONLY_DELTA[executable]
    for commit,digest in ((base,before),(head,after)):
        if git("ls-tree",commit,"--",A10_EXECUTABLE_WRAPPER)!=f"100755 blob {digest}\t{A10_EXECUTABLE_WRAPPER}\n".encode():
            return frozenset()
    return frozenset(paths)

# Exact successor of the already verified d21140a9 normal audit. Only
# the read-only policy preparation transport, diagnostics and two regressions.
# Existing normal audit and private policy/scanner/auth gates remain mandatory.
A10_POLICY_PREPARE_DELTA = {
    ('M', 'scripts/a10-policy-readonly.py'): ('1b87abef4e0e63b1feca07c26c29b08b98a027c2', 'c6656d804682b817626c7bc3b8587b1319249c46'),
    ('M', 'scripts/test_a10_policy_readonly.py'): ('c389afd7c814c44712ade872d62ff15f57cf74ef', '73921c0c6d4a6facf4dc843775990948fc7e6c48'),
    ('M', 'ops/whole-tree-reuse/test_routine_publication.py'): ('6ff453e6469bb519b550230502661a0abf9bc1f1', '53e60ab51ce16db2175d668edd1fa826b81c9802'),
}

def reviewed_a10_policy_prepare_paths(base,head,changes):
    if not exact_reviewed_delta(base,head,changes,A10_POLICY_PREPARE_DELTA):
        return frozenset()
    return frozenset(rel for _,rel in A10_POLICY_PREPARE_DELTA)

# Exact, already reviewed MK69581 runtime/policy successor. This admits only
# six exact changed code/contract/test identities for the proven predecessor.
# Normal incremental audit and all private policy/authorization gates remain.
MK69581_REVIEW_BASE = "97ab2c0195e0d051450a7134d3cb6fc442b33c86"
MK69581_REVIEW_DELTA = {
    ('M', 'ops/release-pipeline/private-pdf-policy-publisher-bound.json'): ('f5f860de7b01a45c97d57a30977417e8ae303913', 'c1167c88b456894efb9a9900133eaeda6251a778'),
    ('M', 'ops/release-pipeline/private_pdf_preflight.py'): ('5962e8bbc82c9e0e245ccdcdd869ae6667f4c100', 'c69522f3338d63746566f67d133d07754a481212'),
    ('M', 'ops/release-pipeline/verify_bound_preflight.py'): ('4b589f20313e2ce81d147c612d67faa89fc8d704', '9f21933f1ee26df11879b768db91cdf4a96f05d3'),
    ('M', 'project-memory/cannainsider-cloud-intake-contract.json'): ('373e723895d328b62044dd371df5c5430388be82', '19ad8bf0be23481991bd1e3a226b2b13c30cd664'),
    ('M', 'test/test_private_pdf_preflight.py'): ('7fe5102a115865956ef468c49911af98d5454c26', '0f9a00f40acddbd7aca44fe277e6e42dcd41b2fa'),
    ('M', 'test/test_publisher_runtime_binding.py'): ('81806c77d7a6ce368a7004969bc550318293831d', 'c6b9586b5dc6e64334d13f45ef63c30e66dd36ca'),
}

def reviewed_mk69581_paths(base,head,changes):
    if base != MK69581_REVIEW_BASE or not exact_reviewed_delta(base,head,changes,MK69581_REVIEW_DELTA):
        return frozenset()
    return frozenset(rel for _,rel in MK69581_REVIEW_DELTA)

# Exact new cloud-only A10 module and synthetic tests; never a wildcard for
# metadata/registry changes. A normal incremental audit remains mandatory.
A10_SAME_WORKER_CODE_DELTA = {
    ("A","cannainsider3/a10-same-worker-transaction.py"): (None,"94c5da97267618c04a76c0aa466e7b33845284eb"),
    ("A","cannainsider3/test_a10_same_worker_transaction.py"): (None,"df4d9a2554727e6016aad1eeb74c1440c9245b6b"),
}

# Exact #494 diagnostic successor of the already reviewed A10 module. Both
# endpoints must be one of these three complete, pinned two-file transitions;
# neither unrelated files nor a mix of old/new blobs receives admission.
A10_SAME_WORKER_DIAGNOSTIC_DELTA = {
    ("A","cannainsider3/a10-same-worker-transaction.py"): (None,"47b012ad4dd40b86c24407bbc4079cd7fb8380a3"),
    ("A","cannainsider3/test_a10_same_worker_transaction.py"): (None,"ec69848a42097513591761d24c548ba1167866c2"),
}
A10_SAME_WORKER_DIAGNOSTIC_SUCCESSOR_DELTA = {
    ("M",rel):(A10_SAME_WORKER_CODE_DELTA[("A",rel)][1],after)
    for (_,rel),(_,after) in A10_SAME_WORKER_DIAGNOSTIC_DELTA.items()
}

# Exact generated-fixture diagnosis after completed #509; only test fixture
# preparation and its regression source, bound to the verified #590 audit.
A10_GENERATED_FIXTURE_BASE = "4dccbbe918df7ff7be7d38cb356ce7c47bc49559"
A10_GENERATED_FIXTURE_DELTA = {
    ("M","cannainsider3/a10-transport-contract.py"): ("ef1010ce86e16af946c371f2369368ea242afa41","bbcff3d39bc0732da1190c4f6ff526da635760ba"),
    ("M","cannainsider3/test_a10_transport_contract.py"): ("267a7d19608a8c2200e557939251e19925d42ecc","28d9bc4a9012f89dd6fc7f0363ac72298bf39ab1"),
}
A10_GENERATED_FIXTURE_AUDIT_FILES = frozenset({("M","scripts/routine_publication.py"),
    ("M","ops/whole-tree-reuse/test_routine_publication.py")})

def reviewed_a10_generated_fixture_paths(base,head,changes):
    expected=set(A10_GENERATED_FIXTURE_DELTA)|A10_GENERATED_FIXTURE_AUDIT_FILES
    if (base!=A10_GENERATED_FIXTURE_BASE or not SHA.fullmatch(head)
            or len(changes)!=len(expected) or set(changes)!=expected
            or not exact_reviewed_delta(base,head,changes,A10_GENERATED_FIXTURE_DELTA)):
        return frozenset()
    return frozenset(rel for _,rel in A10_GENERATED_FIXTURE_DELTA)

def reviewed_a10_same_worker_paths(base,head,changes):
    for delta in (A10_SAME_WORKER_CODE_DELTA,A10_SAME_WORKER_DIAGNOSTIC_DELTA,
                  A10_SAME_WORKER_DIAGNOSTIC_SUCCESSOR_DELTA):
        if exact_reviewed_delta(base,head,changes,delta):
            return frozenset(rel for _,rel in delta)
    return frozenset()

# Exact successor of reviewed A10 main. Only six jointly reviewed MK
# annexe and exact MV144
# profile regular blobs are admitted;
# no document, source manifest, redaction policy, or publication authorization
# can inherit this narrow code-only classification. Normal audit still runs.
MK_ANNEX_MV144_REVIEW_BASES = frozenset({"4d69c18258b87bc95c5d27a961d60ab865e2bb54"})
MK_ANNEX_MV144_REVIEW_DELTA = {
    ('M', 'ops/release-pipeline/private-pdf-policy-publisher-bound.json'): ('c1167c88b456894efb9a9900133eaeda6251a778', '62a35e2834a40a5150b62ba9f3122e93ff0b9ac0'),
    ('M', 'ops/release-pipeline/private_pdf_preflight.py'): ('c69522f3338d63746566f67d133d07754a481212', '6f5664e5fc1c97f7ccb23ebe1cacae22733be11f'),
    ('M', 'ops/release-pipeline/verify_bound_preflight.py'): ('9f21933f1ee26df11879b768db91cdf4a96f05d3', '5f579ea5e621a28298c12e14e5890a2c5a49caec'),
    ('M', 'project-memory/cannainsider-cloud-intake-contract.json'): ('19ad8bf0be23481991bd1e3a226b2b13c30cd664', '4b6f4edfa3339158e062de7759c63bbfd4c8f9c9'),
    ('M', 'test/test_private_pdf_preflight.py'): ('0f9a00f40acddbd7aca44fe277e6e42dcd41b2fa', '16201a46fc3f00648ad8c89797dbc2e45688e223'),
    ('M', 'test/test_publisher_runtime_binding.py'): ('c6b9586b5dc6e64334d13f45ef63c30e66dd36ca', '3965f0602eb5dabcf843624ebffe1fcf98e9cbeb'),
}


# The latest successful ordinary trusted audit (#389) predates the exact A10
# reauthorization, whose inventory remained byte-identical across its reset
# and re-add. Permit this single observed predecessor only with both precise
# authorization/capsule endpoints and that unchanged inventory. The existing
# verified_publisher_handoff still validates every source/authorization commit;
# these pins classify six CODE paths, not the A10 source/authorization itself.
MK_ANNEX_MV144_RETAINED_A10_BASE = "8470b0cd07e744d1cf4edde7cad235c85b83e9a2"
MK_ANNEX_MV144_RETAINED_A10_AUTH_DELTA = {
    ("M",PUBLISHER_AUTH): ("ca898467784aa072fd603908570bdd07a4ef2df5","f6984f1ae46048c217d10bc47c96b764e61bff8f"),
    ("M",PUBLISHER_CAPSULE): ("28b1b952108b8d7d8eb753f6f2d2cd1ace4012ad","b4c0b22c1e5e9c64e1cc91e94decbe72f3544b0b"),
}
MK_ANNEX_MV144_RETAINED_A10_INVENTORY = "31a8625f66798e21eece095241b6f7316eca5243"


def reviewed_mk_annex_mv144_paths(base,head,changes):
    if base == MK_ANNEX_MV144_RETAINED_A10_BASE:
        inventory=PUBLISHER_SOURCE+"a10-ready20.json"
        expected=f"100644 blob {MK_ANNEX_MV144_RETAINED_A10_INVENTORY}\t{inventory}\n".encode()
        if (any(rel==inventory for _,rel in changes)
                or not exact_reviewed_delta(base,head,changes,MK_ANNEX_MV144_RETAINED_A10_AUTH_DELTA)
                or any(git("ls-tree",revision,"--",inventory)!=expected for revision in (base,head))):
            return frozenset()
    elif base not in MK_ANNEX_MV144_REVIEW_BASES:
        return frozenset()
    if not exact_reviewed_delta(base,head,changes,MK_ANNEX_MV144_REVIEW_DELTA):
        return frozenset()
    return frozenset(rel for _,rel in MK_ANNEX_MV144_REVIEW_DELTA)


# Exact #584 P1 transition, whose six changed paths are regular code/tests.
# Retain the already verified #389 tree or an exact #588 successor; require
# all six endpoints as a group, including those independently excluded from
# legacy document scope by the existing cloud-only route. No stage, source
# manifest, policy, PDF, or authorization can inherit this classification.
P1_EXACT_REVIEW_BASES = frozenset({MK_ANNEX_MV144_RETAINED_A10_BASE,
                                  "e45d188c49e3f2b6643446a54974c703889c6487"})
P1_EXACT_REVIEW_DELTA = {
    ("M",".github/workflows/cannainsider-publish.yml"): ("5e45f7cfb7a5d80ab21ba466af728bd8f4544552","2972fbec627b5c7be63a22458cc0b6b76f1b3297"),
    ("M",".github/workflows/immutable-pdf-runtime.yml"): ("580f7d87a77709f0a1826a413be371e3ec8f8f0d","21097ccf4fd782905ae5c88d27feb4ed84ca2630"),
    ("M","cannainsider3/sync-public-mirrors.py"): ("2af627efab7e49df0c18abc689177d1103e2b682","c391544adc7f7b4750718d6dc9db72f08b9d8359"),
    ("A","cannainsider3/test_same_run_immutable_blob_cache.py"): (None,"78363b3441a1184f572cf16c06f1c6bed0c165da"),
    ("M","ops/release-pipeline/verified_runtime_reuse.py"): ("5b44442c08f8110de2a568b1ae833df75af31970","764027a25126d95813f6e37f13dfc2831a4a1b45"),
    ("M","test/test_verified_runtime_reuse.py"): ("a99d3e5f92dbefb777db6ba9497e732f6178da0d","ea995d369cafa8ba218e37a68706a1d9a282bf76"),
}


def reviewed_p1_exact_paths(base,head,changes):
    if base not in P1_EXACT_REVIEW_BASES or not exact_reviewed_delta(base,head,changes,P1_EXACT_REVIEW_DELTA):
        return frozenset()
    return frozenset(rel for _,rel in P1_EXACT_REVIEW_DELTA)


# Exact #591 stage-two producer reuse after the verified #509 fixture audit.
# The separate A10 Worker source/authorization must first be authenticated by
# verified_publisher_handoff; only the three technical paths are admitted here.
P1_STAGE2_BASE = "3c0d4611fe935e1e495d3e12c3ad28b03c112bb4"
P1_STAGE2_CODE_DELTA = {
    ("M",".github/workflows/immutable-pdf-runtime.yml"): ("21097ccf4fd782905ae5c88d27feb4ed84ca2630","bde6ac9fb8bd4d64e12b6be895413ed1b2521c57"),
    ("M","ops/release-pipeline/verified_runtime_reuse.py"): ("764027a25126d95813f6e37f13dfc2831a4a1b45","424de5438a645f90ad1aa5316ac9053dfe82282e"),
    ("M","test/test_verified_runtime_reuse.py"): ("ea995d369cafa8ba218e37a68706a1d9a282bf76","a47c194a40a1449d20dff43448eaaf40a17663fd"),
}
P1_STAGE2_A10_SOURCE_DELTA = {
    ("M",".release/cannainsider-capsule-authorization.json"): ("329459be32d9082b1c0bc52309fea63fdce99d1a","e78127c6cc447026f8bc84e9d9ecc20e65d18966"),
    ("M",".release/cannainsider-public-capsule.json"): ("c96dcf94ed153c5c119c4daebf917cfdceb8d45a","9abc8c95c72a2f9c06bd0ab49ce48ab0ad6aa719"),
    ("A",".release/cannainsider-source/a10-worker-ready20.json"): (None,"3b5f9804c18e05f970a849a29c4475e042d4d5c8"),
}
P1_STAGE2_AUDIT_FILES = frozenset({("M","scripts/routine_publication.py"),
    ("M","ops/whole-tree-reuse/test_routine_publication.py")})

def reviewed_p1_stage2_paths(base,head,changes,verified_handoff=frozenset()):
    pins=P1_STAGE2_CODE_DELTA|P1_STAGE2_A10_SOURCE_DELTA
    expected=set(pins)|P1_STAGE2_AUDIT_FILES
    source_paths=frozenset(rel for _,rel in P1_STAGE2_A10_SOURCE_DELTA)
    if (base!=P1_STAGE2_BASE or not SHA.fullmatch(head)
            or len(changes)!=len(expected) or set(changes)!=expected
            or verified_handoff!=source_paths
            or not exact_reviewed_delta(base,head,changes,pins)):
        return frozenset()
    return frozenset(rel for _,rel in P1_STAGE2_CODE_DELTA)


def reviewed_capsule_paths(base,head,changes):
    verified=set()
    for status,rel in changes:
        if status!="M" or rel not in CAPSULE_REVIEWED_BLOBS:
            continue
        before,after=CAPSULE_REVIEWED_BLOBS[rel]
        if any(exact_reviewed_delta(base,head,changes,{(status,rel):(old,after)}) for old in before):
            verified.add(rel)
    return frozenset(verified)

def is_reviewed_presentation(base,head,changes):
    return exact_reviewed_delta(base,head,changes,PRESENTATION_DELTA)


def is_repair_build_migration(before,after):
    a=b"prepared.scope !== 'trusted-append-only-web-v1'"
    b=b"!['trusted-append-only-web-v1','trusted-archive-repair-web-v1'].includes(prepared.scope)"
    c=b"await run('scripts/verify-approved-december-batch.mjs');"
    d=c+b"\nawait timedChild('python3', 'scripts/publication_repair.py', ['--verify-active']);"
    e=b"if (!shadow && !incremental) {\nawait run('scripts/materialize-binary-sources.mjs');"
    f=b"if (!shadow && !incremental) {\nawait timedChild('python3', 'scripts/publication_repair.py', ['--verify-recovery-safe']);\nawait run('scripts/materialize-binary-sources.mjs');"
    return all(before.count(x)==1 for x in (a,c,e)) and before.replace(a,b,1).replace(c,d,1).replace(e,f,1)==after

def is_repair_reconciliation_migration(before,after):
    a=b"  return status.includes('publication_policy_hardened')"
    b=b"  return (status.includes('verified_byte_identical_original') &&\n      doc.public.sha256 === doc.public.source_original_sha256 &&\n      /^[a-f0-9]{64}$/.test(doc.public.sha256 || ''))\n    || status.includes('publication_policy_hardened')"
    return before.count(a)==1 and before.replace(a,b,1)==after

def classify_delta(changes, *, verified_publisher_paths=frozenset(), reviewed_web_only_infra=False, experimental_cleanup=False, reviewed_presentation=False, reviewed_current_nav_repair=False, repair_build_migration=False, repair_reconciliation_migration=False, reviewed_cache_preflight=False, reviewed_attachment_dates=False, reviewed_signed_original_audit=False, reviewed_projection_release=False, reviewed_publish_summary=False, reviewed_multi_context_cache=False, reviewed_cumulative_multi_context_cache=False, reviewed_production_readback=False, reviewed_cumulative_production_readback=False, reviewed_private_intake=False, reviewed_bounded_cache_recovery=False, reviewed_cloud_cache_discovery=False, reviewed_owner_manual_cache_seed=False, reviewed_596_code_paths=frozenset(), reviewed_html19_paths=frozenset(), reviewed_rum19_paths=frozenset(), reviewed_a10_readonly_paths=frozenset(), reviewed_a10_policy_prepare_paths=frozenset(), reviewed_mk69581_paths=frozenset(), reviewed_mk_annex_mv144_paths=frozenset(), reviewed_p1_exact_paths=frozenset()):
    supplements,pdfs,modified=set(),set(),set()
    seen=set()
    for status,rel in changes:
        require(rel not in seen,"duplicate delta path")
        seen.add(rel)
        if rel in verified_publisher_paths:
            modified.add(rel)
        elif rel in reviewed_a10_readonly_paths and (status,rel) in A10_READONLY_DELTA:
            modified.add(rel)
        elif rel in reviewed_a10_policy_prepare_paths and (status,rel) in A10_POLICY_PREPARE_DELTA:
            modified.add(rel)
        elif rel in reviewed_mk69581_paths and (status,rel) in MK69581_REVIEW_DELTA:
            modified.add(rel)
        elif rel in reviewed_mk_annex_mv144_paths and (status,rel) in MK_ANNEX_MV144_REVIEW_DELTA:
            modified.add(rel)
        elif rel in reviewed_p1_exact_paths and (status,rel) in P1_EXACT_REVIEW_DELTA:
            modified.add(rel)
        elif (status,rel) in WEB_ONLY_INFRA_DELTA and reviewed_web_only_infra:
            modified.add(rel)
        elif status=="A" and SUPPLEMENT.fullmatch(rel):
            supplements.add(rel)
        elif status=="A" and PDF_PATH.fullmatch(rel):
            pdfs.add(rel)
        elif status=="M" and rel==TRUSTED_WORKFLOW and experimental_cleanup:
            modified.add(rel)
        elif (status,rel) in PRESENTATION_DELTA and reviewed_presentation:
            modified.add(rel)
        elif (status,rel) in CURRENT_NAV_REPAIR_DELTA and reviewed_current_nav_repair:
            modified.add(rel)
        elif (status,rel) in ATTACHMENT_DATE_DELTA and reviewed_attachment_dates:
            modified.add(rel)
        elif (status,rel) in CACHE_PREFLIGHT_DELTA and reviewed_cache_preflight:
            modified.add(rel)
        elif status=="M" and rel=="scripts/build-site.mjs" and repair_build_migration:
            modified.add(rel)
        elif status=="M" and rel=="scripts/reconcile-public-pdfs.mjs" and repair_reconciliation_migration:
            modified.add(rel)
        elif (status,rel) in SIGNED_ORIGINAL_AUDIT_DELTA and reviewed_signed_original_audit:
            modified.add(rel)
        elif (status,rel) in PROJECTION_RELEASE_DELTA and reviewed_projection_release:
            modified.add(rel)
        elif (status,rel) in PUBLISH_SUMMARY_DELTA and reviewed_publish_summary:
            modified.add(rel)
        elif (status,rel) in MULTI_CONTEXT_CACHE_DELTA and reviewed_multi_context_cache:
            modified.add(rel)
        elif (status,rel) in CUMULATIVE_MULTI_CONTEXT_CACHE_DELTA and reviewed_cumulative_multi_context_cache:
            modified.add(rel)
        elif (status,rel) in PRODUCTION_READBACK_DELTA and reviewed_production_readback:
            modified.add(rel)
        elif (status,rel) in CUMULATIVE_PRODUCTION_READBACK_DELTA and reviewed_cumulative_production_readback:
            modified.add(rel)
        elif (status,rel) in PRIVATE_INTAKE_DELTA and reviewed_private_intake:
            modified.add(rel)
        elif (status,rel) in BOUNDED_CACHE_RECOVERY_DELTA and reviewed_bounded_cache_recovery:
            modified.add(rel)
        elif (status,rel) in CLOUD_CACHE_DISCOVERY_DELTA and reviewed_cloud_cache_discovery:
            modified.add(rel)
        elif (status,rel) in OWNER_MANUAL_CACHE_SEED_DELTA and reviewed_owner_manual_cache_seed:
            modified.add(rel)
        elif rel in reviewed_596_code_paths and (status,rel) in CODE596_DELTA:
            modified.add(rel)
        elif rel in reviewed_html19_paths and (status,rel) in HTML19_CODE:
            modified.add(rel)
        elif rel in reviewed_rum19_paths and (status,rel) in RUM19_CODE:
            modified.add(rel)
        elif (status,rel) in AUDIT_ONLY_DELTA:
            modified.add(rel)
        elif status=="M" and rel in OPERATIONAL|{MANIFEST,TRANSLATIONS,DECEMBER}:
            modified.add(rel)
        else:
            raise ValueError("non-append source change")
    require(bool(supplements)==bool(pdfs)==(MANIFEST in modified)==(TRANSLATIONS in modified),
            "append needs PDFs, supplement, manifest and English metadata")
    require(DECEMBER not in modified or bool(supplements),"held batch cannot be enabled alone")
    return supplements,pdfs,modified

def route_delta(changes, **options):
    require(len({rel for _,rel in changes})==len(changes),"duplicate delta path")
    batches={rel for status,rel in changes if status=="A" and repair.BATCH.fullmatch(rel)}
    if not batches:
        require(not any(repair.BATCH.fullmatch(rel) for _,rel in changes),"retained repair receipt is immutable")
        return "new",classify_delta(changes,**options)
    require(len(batches)==1,"one independent repair batch per release")
    pdfs={rel for status,rel in changes if status=="M" and rel.startswith("web/") and repair.PATH.fullmatch(rel[4:])}
    require(pdfs and ("M",MANIFEST) in changes,"repair requires exact replacements and bound supplement")
    residual=[(status,rel) for status,rel in changes if rel not in batches|pdfs|{MANIFEST}]
    require(not any(repair.BATCH.fullmatch(rel) for _,rel in residual),"retained repair receipt is immutable")
    other=classify_delta(residual,**options)
    require(not other[0] and not other[1] and TRANSLATIONS not in other[2] and DECEMBER not in other[2],
            "new and repair queues must release separately")
    return "repair",(batches,pdfs,other[2]|{MANIFEST})

def source_paths(manifest):
    rows=manifest.get("sources")
    require(manifest.get("status")=="binding" and isinstance(rows,list) and rows,"invalid manifest")
    paths=[r["path"] for r in rows]
    require(len(paths)==len(set(paths)),"duplicate manifest path")
    return paths

def appended_sources(old,new,expected):
    a,b=old["sources"],new["sources"]
    require({k:v for k,v in old.items() if k!="sources"}==
            {k:v for k,v in new.items() if k!="sources"} and b[:len(a)]==a,"historical manifest changed")
    source_paths(old)
    source_paths(new)
    extra=b[len(a):]
    require({r["path"] for r in extra}==expected and all(r.get("role")=="batch" for r in extra),
            "unbound supplement")
    return extra

def verify_translations(old,new,ids):
    require({k:v for k,v in old.items() if k!="documents"}==
            {k:v for k,v in new.items() if k!="documents"},"historical translations changed")
    a,b=old["documents"],new["documents"]
    require(all(b.get(k)==v for k,v in a.items()) and set(b)-set(a)==ids and all(b[k] for k in ids),
            "English translations must be exact additions")

def by_id(registry):
    rows=registry.get("documents")
    require(isinstance(rows,list),"invalid registry")
    out={}
    for row in rows:
        key=row.get("id")
        require(isinstance(key,str) and key and key not in out,"duplicate or missing ID")
        out[key]=row
    return out

def candidate_identity(doc):
    p=doc.get("public") or {}
    rel="web/"+str(p.get("pdf") or "")
    digest=p.get("sha256")
    size=p.get("source_public_size_bytes")
    pages=p.get("source_public_page_count",p.get("source_original_page_count"))
    require(doc.get("release_excluded") is not True and PDF_PATH.fullmatch(rel)
            and isinstance(digest,str) and HEX.fullmatch(digest)
            and isinstance(p.get("source_original_sha256"),str) and HEX.fullmatch(p["source_original_sha256"])
            and type(size) is int and 0<size<=64*1024*1024 and type(pages) is int and 0<pages<=10000
            and isinstance(p.get("approval_receipt"),str) and p["approval_receipt"].strip(),
            "new PDF lacks exact-copy metadata or approval reference")
    return rel,digest,size,pages

def verify_history(before,after,ids):
    a,b=by_id(before),by_id(after)
    require(set(b)==set(a)|ids and not set(a)&ids,"unexpected registry membership")
    require(all(b[k]==v for k,v in a.items()),"historical registry record changed")

def pdf_inventory(root):
    require(root.is_dir() and not root.is_symlink(),"invalid public tree")
    rows={}
    for p in root.rglob("*"):
        require(not p.is_symlink() and (p.is_dir() or p.is_file()),"nonregular public entry")
        if p.is_file():
            with p.open("rb") as f:
                prefix=f.read(1024)
            if p.suffix.lower()==".pdf" or b"%PDF-" in prefix:
                rows[p.relative_to(root).as_posix()]=file_sha(p)
    return rows

def import_at(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def successful_audit_runs(api, *, push_only=False):
    """Bounded pagination over successful legacy runs, including route-only runs.

    No artifact is trusted by this listing. The consumers still verify exact
    run identity, ancestry, artifact names/digests and authenticated contents.
    GitHub filtered run listings are capped at 1000 results.
    """
    query = "actions/workflows/trusted-pdf-shard-diagnostic.yml/runs?branch=main&status=success"
    if push_only:
        query += "&event=push"
    seen = set()
    for page in range(1,11):
        listing = api(query + f"&per_page=100&page={page}")
        rows = listing.get("workflow_runs", [])
        if not isinstance(rows, list) or len(rows) > 100:
            raise ValueError("invalid workflow run listing")
        for run in rows:
            if not isinstance(run, dict):
                raise ValueError("invalid workflow run entry")
            rid = run.get("id")
            if type(rid) is int and rid > 0 and rid not in seen:
                seen.add(rid)
                yield run
        if len(rows) < 100:
            return


def find_baseline(root,current):
    helper=import_at("routine_artifact_fetch",ROOT/"scripts/fetch-benchmark-release.py")
    for run in successful_audit_runs(helper.api):
        source,rid=run.get("head_sha",""),run.get("id")
        if (type(rid) is not int or rid<=0 or rid==current["run_id"] or not SHA.fullmatch(source)
                or run.get("run_attempt")!=1 or run.get("event") not in ("push","workflow_dispatch")):
            continue
        listing=helper.api(f"actions/runs/{rid}/artifacts?per_page=100")
        artifacts={}
        for kind,prefix in (("tree","trusted-public-tree-"),("report","evidence-lab-pdf-shard-diagnostic-")):
            matches=[a for a in listing.get("artifacts",[]) if a.get("name")==prefix+source and a.get("expired") is False]
            if len(matches)==1:
                a=matches[0]
                value=a.get("digest","")
                if type(a.get("id")) is int and a["id"]>0 and isinstance(value,str) and re.fullmatch(r"sha256:[0-9a-f]{64}",value):
                    artifacts[kind]=(a["id"],value[7:])
        if len(artifacts)!=2:
            continue
        if subprocess.run(["git","-C",str(ROOT),"merge-base","--is-ancestor",source,current["source_commit"]],
                          stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=30).returncode:
            continue
        try:
            base=comparison_base(source,current["source_commit"])
            full_delta=changes_between(base,current["source_commit"])
            a10_readonly_paths=reviewed_a10_readonly_paths(base,current["source_commit"],full_delta)
            a10_policy_prepare_paths=reviewed_a10_policy_prepare_paths(base,current["source_commit"],full_delta)
            mk69581_paths=reviewed_mk69581_paths(base,current["source_commit"],full_delta)
            mk_annex_mv144_paths=reviewed_mk_annex_mv144_paths(base,current["source_commit"],full_delta)
            p1_exact_paths=reviewed_p1_exact_paths(base,current["source_commit"],full_delta)
            delta=legacy_source_delta(base,current["source_commit"],full_delta)
            cleanup=False
            if ("M",TRUSTED_WORKFLOW) in delta:
                cleanup=is_experimental_cleanup(git("show",base+":"+TRUSTED_WORKFLOW),
                    git("show",current["source_commit"]+":"+TRUSTED_WORKFLOW))
            build_migration=False
            if ("M","scripts/build-site.mjs") in delta:
                build_migration=is_repair_build_migration(git("show",base+":scripts/build-site.mjs"),
                    git("show",current["source_commit"]+":scripts/build-site.mjs"))
            reconciliation_migration=False
            if ("M","scripts/reconcile-public-pdfs.mjs") in delta:
                rel="scripts/reconcile-public-pdfs.mjs"
                reconciliation_migration=is_repair_reconciliation_migration(
                    git("show",base+":"+rel),git("show",current["source_commit"]+":"+rel))
            verified_final_search_paths=frozenset()
            verified_r498_paths=frozenset()
            if base==FINAL_SEARCH_544_BASE and any(rel==PUBLISHER_AUTH for _,rel in full_delta):
                verified_handoff=reviewed_final_search_544_paths(base,current["source_commit"],full_delta,rid,artifacts)
                verified_final_search_paths=FINAL_SEARCH_544_WEB_PATHS
            elif base==R498_553_BASE and any(rel==PUBLISHER_AUTH for _,rel in full_delta):
                verified_handoff=reviewed_r498_553_paths(base,current["source_commit"],full_delta,rid,artifacts)
                verified_r498_paths=R498_553_WEB_PATHS
            elif base==R498_P2_420_BASE and any(rel in R498_P2_ROUTE_SCOPE for _,rel in full_delta):
                verified_handoff=reviewed_r498_p2_420_paths(base,current["source_commit"],full_delta,rid,artifacts)
            else:
                verified_handoff=verified_publisher_handoff(base,current["source_commit"],delta)
            r498_combined_paths=reviewed_r498_combined_code_paths(base,current["source_commit"],full_delta,rid,artifacts)
            p2_combined_paths=reviewed_r498_p2_combined_code_paths(base,current["source_commit"],full_delta,rid,artifacts)
            p2_426_restore_paths=reviewed_r498_p2_426_restore_paths(base,current["source_commit"],full_delta,rid,artifacts)
            a10_a11_joint_paths=reviewed_a10_a11_joint_paths(base,current["source_commit"],full_delta,verified_handoff)
            verified_snow_paths=(frozenset(SNOW_PATHS) if base==SNOW_BASE and
                                 frozenset(SNOW_PATHS)<=verified_handoff else frozenset())
            verified_a11_paths=(A11_LINEAGE_PATHS if base==A11_LINEAGE_BASE and
                                A11_LINEAGE_PATHS<=verified_handoff else frozenset())
            plan=route_delta(delta,verified_publisher_paths=verified_handoff|r498_combined_paths|p2_combined_paths|p2_426_restore_paths|a10_a11_joint_paths|reviewed_capsule_paths(base,current["source_commit"],delta)|reviewed_publisher_technical_paths(base,current["source_commit"],delta)|reviewed_charta_paths(base,current["source_commit"],delta)|reviewed_a10_same_worker_paths(base,current["source_commit"],delta)|reviewed_a10_generated_fixture_paths(base,current["source_commit"],full_delta)|reviewed_p1_stage2_paths(base,current["source_commit"],full_delta,verified_handoff),reviewed_web_only_infra=exact_reviewed_delta(base,current["source_commit"],delta,WEB_ONLY_INFRA_DELTA),experimental_cleanup=cleanup,
                reviewed_presentation=is_reviewed_presentation(base,current["source_commit"],delta),
                reviewed_current_nav_repair=exact_reviewed_delta(base,current["source_commit"],delta,CURRENT_NAV_REPAIR_DELTA),
                reviewed_attachment_dates=exact_reviewed_delta(base,current["source_commit"],delta,ATTACHMENT_DATE_DELTA),
                repair_build_migration=build_migration,repair_reconciliation_migration=reconciliation_migration,
                reviewed_cache_preflight=exact_reviewed_delta(base,current["source_commit"],delta,CACHE_PREFLIGHT_DELTA),
                reviewed_signed_original_audit=exact_reviewed_delta(base,current["source_commit"],delta,SIGNED_ORIGINAL_AUDIT_DELTA),
                reviewed_projection_release=exact_reviewed_delta(base,current["source_commit"],delta,PROJECTION_RELEASE_DELTA),
                reviewed_publish_summary=exact_reviewed_delta(base,current["source_commit"],delta,PUBLISH_SUMMARY_DELTA),
                reviewed_multi_context_cache=exact_reviewed_delta(base,current["source_commit"],delta,MULTI_CONTEXT_CACHE_DELTA),
                reviewed_cumulative_multi_context_cache=exact_reviewed_delta(base,current["source_commit"],delta,CUMULATIVE_MULTI_CONTEXT_CACHE_DELTA),
                reviewed_production_readback=exact_reviewed_delta(base,current["source_commit"],delta,PRODUCTION_READBACK_DELTA),
                reviewed_cumulative_production_readback=exact_reviewed_delta(base,current["source_commit"],delta,CUMULATIVE_PRODUCTION_READBACK_DELTA),
                reviewed_private_intake=exact_reviewed_delta(base,current["source_commit"],delta,PRIVATE_INTAKE_DELTA),
                reviewed_bounded_cache_recovery=exact_reviewed_delta(base,current["source_commit"],delta,BOUNDED_CACHE_RECOVERY_DELTA),
                reviewed_cloud_cache_discovery=exact_reviewed_delta(base,current["source_commit"],delta,CLOUD_CACHE_DISCOVERY_DELTA),
                reviewed_owner_manual_cache_seed=exact_owner_manual_cache_seed(base,current["source_commit"],delta),
                reviewed_596_code_paths=reviewed_596_code_paths(base,current["source_commit"],full_delta),
                reviewed_html19_paths=reviewed_html19_paths(base,current["source_commit"],full_delta),
                reviewed_rum19_paths=reviewed_rum19_paths(base,current["source_commit"],full_delta),
                reviewed_a10_readonly_paths=a10_readonly_paths,
                reviewed_a10_policy_prepare_paths=a10_policy_prepare_paths, reviewed_mk69581_paths=mk69581_paths, reviewed_mk_annex_mv144_paths=mk_annex_mv144_paths, reviewed_p1_exact_paths=p1_exact_paths)
        except ValueError as exc:
            # Safe CI diagnostics: expose only the candidate run/source and the
            # fixed validation reason. Never emit scanner matches or private values.
            print(json.dumps({"event":"prior-tree-candidate-rejected","run_id":rid,
                              "source_sha":source,"reason":str(exc)}),flush=True)
            continue
        helper.fetch(root,"prior",rid,source,artifacts,allowed_events=("push","workflow_dispatch"))
        return root/"prior",source,base,plan,verified_snow_paths,verified_a11_paths,verified_final_search_paths,verified_r498_paths
    raise ValueError("no compatible verified ancestor tree; explicit recovery required")

def verify_baseline(prior,source):
    tree=prior/"tree"
    report=load(prior/"report/release-evidence-audit.json")
    final,_=audit_index(report,source,file_sha(ROOT/"scripts/publication_redaction.py"),
                        verified_private_policy_identity())
    expected={p:r["sha256"] for p,r in final.items()}
    roots={p:h for p,h in expected.items() if not p.startswith("web/")}
    require(roots and expected==(roots|{"web/"+p:h for p,h in roots.items()}),"prior mirror coverage mismatch")
    require(pdf_inventory(tree/"web")==roots and pdf_inventory(tree/"release-site")==expected,
            "prior audited PDF inventory or bytes differ")
    for rel in (".source-commit","web/.source-commit"):
        require((tree/"release-site"/rel).read_text().strip()==source,"prior source mismatch")
    registry=(tree/REGISTRY).read_bytes()
    require(all((tree/p).read_bytes()==registry for p in ("web/data/documents-2026.json",
                "release-site/data/documents-2026.json","release-site/web/data/documents-2026.json")),
            "prior canonical registry differs")
    hard=load(tree/HARDENING)
    require(hard==report["privacy_hardening"],"prior hardening differs")
    registry_data=json.loads(registry)
    exceptional=[row for row in final.values() if row["checks"].get("pdf_signed_original_revisions_verified") is True]
    if exceptional:
        import signed_original_revisions as signed_original
        require({row["published_path"] for row in exceptional}==
                {signed_original.PATH,"web/"+signed_original.PATH},
                "incomplete signed original baseline aliases")
        matches=[row for row in registry_data["documents"] if row.get("id")==signed_original.ID]
        require(len(matches)==1 and signed_original.exact_candidate(matches[0],signed_original.SHA),
                "signed original baseline registry mismatch")
        history=matches[0]["public"].get("repair_history")
        require(isinstance(history,list) and bool(history),"missing signed repair history")
        receipt=repair.validate_receipt(history[-1])
        require((receipt["id"],receipt["path"],receipt["new_sha256"],receipt["fidelity"])==
                (signed_original.ID,signed_original.PATH,signed_original.SHA,"byte_identical"),
                "signed repair history mismatch")
    return tree,registry_data,hard,roots

def candidate_metadata_acceptable(item,result,actual_sha):
    """Preserve inspected XMP only on a byte-identical source document.

    No change to derivative requirements. A matching original SHA is a
    provenance condition, not privacy clearance. The caller still requires
    every authenticated scanner, structural and release condition.
    """
    if result.get("xmp_present") is False:
        return True
    if result.get("xmp_present") is not True:
        return False
    public=item.get("public") or {}
    status=" ".join(str(public.get(k) or "") for k in
                    ("verification_status","public_copy_note","pdf")).lower()
    return bool(HEX.fullmatch(str(actual_sha)) and
                public.get("sha256")==actual_sha and
                public.get("source_original_sha256")==actual_sha and
                public.get("verification_status")=="verified_byte_identical_original" and
                not re.search(r"(?i)(verejna|veřejná|textova|textová|redigovan|public[-_ ]?copy|generated|public_copy|text_copy|redacted|not_byte_identical)",status) and
                result.get("reasons")==[] and
                result.get("metadata_private_hits")==[] and
                result.get("raw_private_hits")==[] and
                result.get("decoded_private_hits")==[] and
                result.get("visible_private_hits")==[] and
                result.get("text_scan_ok") is True and
                result.get("decoded_scan_ok") is True and
                result.get("qpdf_structurally_valid") is True and
                result.get("pdf_revision_markers_bound") is True and
                result.get("pdf_single_revision_only") is True and
                result.get("embedded_file_count")==0)


def exact_inspector():
    scanner=import_at("routine_new_scan",ROOT/"scripts/harden-public-pdf-privacy.py")
    from publication_redaction import sealed_v2_pdf_snapshot,prepared_private_byte_matchers
    matchers=prepared_private_byte_matchers()
    identity=verified_private_policy_identity()
    def inspect(data,digest,pages,row):
        import signed_original_revisions as signed_original
        if digest==signed_original.SHA:
            require(signed_original.exact_candidate(row,digest) and pages==signed_original.PAGES,
                    "signed original identity mismatch")
            audit=import_at("signed_original_candidate_audit",ROOT/"scripts/audit-release-evidence-2026-11-13.py")
            facts=signed_original.scan(data,audit._pdf_facts_uncached)
            require(facts.get("pdf_signed_original_revisions_verified") is True
                    and verified_private_policy_identity()==identity,
                    "signed original requires authenticated historical revision scan")
            return
        with sealed_v2_pdf_snapshot(data,digest) as snapshot:
            result=scanner.inspect_pdf_deep(snapshot,matchers)
        require(result.get("source_sha256")==digest and result.get("page_count")==pages
                and result.get("reasons")==[] and result.get("text_scan_ok") is True
                and result.get("decoded_scan_ok") is True and result.get("qpdf_structurally_valid") is True
                and result.get("pdf_revision_markers_bound") is True and result.get("pdf_single_revision_only") is True
                and result.get("embedded_file_count")==0 and candidate_metadata_acceptable(row,result,digest)
                and verified_private_policy_identity()==identity,"new PDF requires private remediation")
    return inspect

def read_additions(base,plan,before):
    supplements,pdfs,modified=plan
    old_manifest,new_manifest=git_json(base,MANIFEST),load(ROOT/MANIFEST)
    extra=appended_sources(old_manifest,new_manifest,supplements)
    require(before.get("canonical_sources")==source_paths(old_manifest),"prior source manifest differs")
    raw={}
    for item in extra:
        rel=item["path"]
        require(git("ls-tree","HEAD","--",rel).startswith(b"100644 blob "),"nonregular supplement")
        for key,row in by_id(load(ROOT/rel)).items():
            require(key not in raw,"duplicate new ID")
            raw[key]=row
    ids=set(raw)
    require(not ids&set(by_id(before)),"existing document cannot be replaced")
    for rel in source_paths(old_manifest):
        require(not ids&{r["id"] for r in git_json(base,rel)["documents"]},"new ID aliases historical or held source")
    if ids:
        verify_translations(git_json(base,TRANSLATIONS),load(ROOT/TRANSLATIONS),ids)
    require({candidate_identity(d)[0] for d in raw.values()}==pdfs and len(raw)==len(pdfs),"new PDF ownership mismatch")
    if DECEMBER in modified:
        old,new=git_json(base,DECEMBER),load(ROOT/DECEMBER)
        require(old.get("stage_approved_copies") is False and new==(old|{"stage_approved_copies":True}),
                "unexpected December receipt change")
        pins={r["id"]:("web/"+r["path"],r["sha"],r["size"],r["pages"]) for r in new["rows"]}
        require(set(pins)<=ids and all(candidate_identity(raw[k])==v for k,v in pins.items()),"December exact batch mismatch")
    if not ids:
        return [],{},new_manifest
    # Canonical normalization for new IDs only. Historical public provenance
    # comes from the authenticated audited baseline, not a second raw rebuild.
    source=ROOT/REGISTRY
    saved=source.read_bytes()
    try:
        subprocess.run(["node","scripts/normalize-canonical-data.mjs"],cwd=ROOT,check=True,timeout=60)
        normalized=by_id(load(source))
    finally:
        source.write_bytes(saved)
    rows,payloads=[],{}
    inspect_exact=exact_inspector()
    for key in sorted(ids):
        row=normalized[key]
        rel,digest,size,pages=candidate_identity(row)
        require(candidate_identity(raw[key])==(rel,digest,size,pages),"normalization changed exact candidate")
        p=ROOT/rel
        require(not p.is_symlink() and p.is_file() and git("ls-tree","HEAD","--",rel).startswith(b"100644 blob "),
                "new PDF is not a regular committed source")
        data=p.read_bytes()
        require(len(data)==size and sha(data)==digest,"new candidate byte identity mismatch")
        inspect_exact(data,digest,pages,row)
        payloads[rel[4:]]=data
        rows.append(row)
    return rows,payloads,new_manifest

def read_repairs(base,plan,before,hard,historic,report):
    batches,pdfs,_=plan
    old_manifest,new_manifest=git_json(base,MANIFEST),load(ROOT/MANIFEST)
    appended_sources(old_manifest,new_manifest,batches)
    require(before.get("canonical_sources")==source_paths(old_manifest),"prior repair manifest differs")
    path=next(iter(batches))
    require(git("ls-tree","HEAD","--",path).startswith(b"100644 blob "),"nonregular repair receipt")
    data=load(ROOT/path)
    from historical_validation_metadata import PINS
    protected={row[1] for row in PINS}
    protected|={str(x.get("output","")).removeprefix("web/") for x in report.get("generated_public_derivatives",[])}
    protected|={x.get("id") for x in report.get("okte_originals",{}).get("annexes",[])}
    for key in ("id68_source_public_fidelity","redacted_okte_analysis"):
        protected.add(report.get(key,{}).get("id"))
    protected|={r["id"] for r in load(ROOT/DECEMBER)["rows"]}
    protected.add("doc-cz-dd-2026-11-23-os-praha4-10-c-69-2026-ct-doplneni")
    replacements=repair.validate_batch(data,before,historic,protected)
    require({"web/"+r["path"] for r in data["repairs"]}==pdfs,"unbound replacement path")
    payloads={}
    helper=import_at("repair_review_fetch",ROOT/"scripts/fetch-benchmark-release.py")
    inspect_exact=exact_inspector()
    for r in data["repairs"]:
        repair.verify_reviews(r,helper.api)
        rel="web/"+r["path"]
        p=ROOT/rel
        require(p.is_file() and not p.is_symlink() and
                all(git("ls-tree",c,"--",rel).startswith(b"100644 blob ") for c in (base,"HEAD")),
                "repair requires a regular existing committed PDF")
        raw=p.read_bytes()
        require(len(raw)==r["size"] and sha(raw)==r["new_sha256"],"replacement byte identity mismatch")
        inspect_exact(raw,r["new_sha256"],r["pages"],replacements[r["id"]])
        payloads[r["path"]]=raw
    result=json.loads(json.dumps(before))
    result["documents"]=[replacements.get(r["id"],r) for r in result["documents"]]
    result["canonical_sources"]=source_paths(new_manifest)
    n=result["normalization"]
    n["source_count"]=len(new_manifest["sources"])
    n["discovered_supplement_count"]=sum(bool(SUPPLEMENT.fullmatch(x)) for x in result["canonical_sources"])
    n["source_documents_before_deduplication"]+=len(replacements)
    n["merged_document_count"]=len(result["documents"])
    new_hard=repair.update_hardening(hard,data["repairs"])
    new_hard["incremental_repair"]={"new_exact_copies_inspected":len(replacements),
                                     "historical_pdfs_rebuilt":0}
    return result,payloads,new_hard

def merge_registry(before,rows,manifest):
    result=json.loads(json.dumps(before))
    result["documents"].extend(rows)
    result["canonical_sources"]=source_paths(manifest)
    if rows:
        from datetime import datetime,timezone
        n=result["normalization"]
        n["source_count"]=len(manifest["sources"])
        n["discovered_supplement_count"]=sum(bool(SUPPLEMENT.fullmatch(x)) for x in result["canonical_sources"])
        n["source_documents_before_deduplication"]+=len(rows)
        n["merged_document_count"]=len(result["documents"])
        n["filled_user_titles_from_existing_title"]+=sum(x.get("user_title_basis")=="deterministic_copy_from_existing_title" for x in rows)
        for side in ("incoming_from_state_or_public_institution","outgoing_from_user_or_alliance"):
            n[side]=sum(x.get("submission_side")==side for x in result["documents"])
        n["unclassified"]=len(result["documents"])-n["incoming_from_state_or_public_institution"]-n["outgoing_from_user_or_alliance"]
        n["updated_at"]=datetime.now(timezone.utc).isoformat()
    verify_history(before,result,{r["id"] for r in rows})
    return result

def main():
    current=trusted_origin(os.environ)
    require(git("rev-parse","HEAD").decode().strip()==current["source_commit"]
            and not git("status","--porcelain","--untracked-files=no"),"not a clean exact trusted checkout")
    temp=Path(os.environ["RUNNER_TEMP"]).resolve(strict=True)
    require(not temp.is_relative_to(ROOT),"unsafe runner directory")
    with tempfile.TemporaryDirectory(prefix="routine-publication-",dir=temp) as work:
        prior,source,base,plan,verified_snow_paths,verified_a11_paths,verified_final_search_paths,verified_r498_paths=find_baseline(Path(work),current)
        tree,before,hard,historic=verify_baseline(prior,source)
        lane,delta=plan
        rows=[]
        if lane=="repair":
            registry,payloads,new_hard=read_repairs(base,delta,before,hard,historic,
                load(prior/"report/release-evidence-audit.json"))
        else:
            rows,payloads,manifest=read_additions(base,delta,before)
            require(not set(payloads)&set(historic),"historical PDF overwrite forbidden")
            registry=merge_registry(before,rows,manifest)
        asset_paths=projection_assets(delta[2],verified_snow_paths=verified_snow_paths,verified_a11_paths=verified_a11_paths,verified_final_search_paths=verified_final_search_paths,verified_r498_paths=verified_r498_paths)
        templates={rel:(ROOT/"web"/rel).read_bytes() for rel in (*TEMPLATES,*asset_paths)}
        for rel in asset_paths:
            require((ROOT/"web"/rel).is_file() and not (ROOT/"web"/rel).is_symlink(),
                    "nonregular reviewed projection asset")
        old_reconciliation=(tree/"web/data/pdf-reconciliation-report.json").read_bytes()
        import_at("routine_restore",ROOT/"ops/whole-tree-reuse/prepared_tree.py").restore(tree)
        for rel,data in templates.items():
            (ROOT/"web"/rel).write_bytes(data)
        for rel,data in payloads.items():
            target=ROOT/"web"/rel
            target.parent.mkdir(parents=True,exist_ok=True)
            if lane=="repair":
                require(target.is_file() and not target.is_symlink() and
                        file_sha(target)==historic[rel],"stale restored replacement target")
                target.write_bytes(data)
            else:
                with target.open("xb") as f:
                    f.write(data)
        dump(ROOT/REGISTRY,registry)
        restored=restore_historical_validation_metadata(ROOT,before,hard,historic)
        print(json.dumps({"event":"historical-validation-receipts-restored","count":restored}),flush=True)
        if lane=="repair":
            dump(ROOT/HARDENING,new_hard)
            (ROOT/RECONCILIATION).write_bytes(old_reconciliation)
        elif rows:
            hard["physical_pdf_count"]=len(historic)+len(payloads)
            hard["incremental_append"]={"prior_source":source,"new_exact_copies_inspected":len(rows),
                                        "historical_pdfs_rebuilt":0}
            dump(ROOT/HARDENING,hard)
            subprocess.run(["node","scripts/reconcile-public-pdfs.mjs"],cwd=ROOT,check=True,timeout=180)
        else:
            (ROOT/RECONCILIATION).write_bytes(old_reconciliation)
        ids={r["id"] for r in rows}
        expected=historic|{rel:sha(data) for rel,data in payloads.items()}
        def verify_current(*,built=False):
            now=load(ROOT/REGISTRY)
            if lane=="repair":
                require(by_id(now)==by_id(registry),"repair changed unrelated record or metadata")
                repair.verify_active(ROOT)
            else:
                verify_history(before,now,ids)
            current_docs=by_id(now)
            require(all(candidate_identity(current_docs[r["id"]])==candidate_identity(r) for r in rows),"new exact record changed")
            require(pdf_inventory(ROOT/"web")==expected,"surface update changed PDF bytes or inventory")
            verify_projection_assets(ROOT/"web",templates,asset_paths,built=built,verified_final_search_paths=verified_final_search_paths,verified_r498_paths=verified_r498_paths)
        verify_current()
        shutil.copyfile(ROOT/RECONCILIATION,ROOT/"web/data/pdf-reconciliation-report.json")
        for script in ("apply-justice-slalom-2026-10-12-case-links.mjs","prepare-md-english-build.mjs"):
            subprocess.run(["node","scripts/"+script],cwd=ROOT,check=True,timeout=60)
        with (temp/"routine-publication-prepared.json").open("x",encoding="utf-8") as f:
            json.dump({"scope":"trusted-archive-repair-web-v1" if lane=="repair" else "trusted-append-only-web-v1",
                       "source_sha":current["source_commit"],"prior_source":source,
                       "new_pdf_count":len(rows),"repair_pdf_count":len(payloads) if lane=="repair" else 0},f)
        subprocess.run(["node","scripts/build-site.mjs","--trusted-incremental-surfaces"],cwd=ROOT,check=True,timeout=600)
        verify_current(built=True)
        print(json.dumps({"event":"trusted-incremental-public-tree","prior_source":source,
                          "retained_pdf_count":len(historic)-(len(payloads) if lane=="repair" else 0),"new_pdf_count":len(rows),
                          "repair_pdf_count":len(payloads) if lane=="repair" else 0,"lane":lane,
                          "historical_pdfs_materialized":0,"publication_authorized":False}),flush=True)

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        # Never log private scanner values or invoke a full-build fallback.
        code = {
            "non-append source change": "AUDIT-E001",
            "no compatible verified ancestor tree; explicit recovery required": "AUDIT-E002",
            "complete integrated migration missing": "AUDIT-E003",
        }.get(str(exc), "AUDIT-E999") if type(exc) is ValueError else "AUDIT-E999"
        # Emit only numeric line locations in this module, never traceback text or locals.
        locations = []
        tb = exc.__traceback__
        while tb is not None:
            if tb.tb_frame.f_code.co_filename == __file__:
                locations.append(str(tb.tb_lineno))
            tb = tb.tb_next
        location = ",".join(locations) or "unknown"
        raise SystemExit("Routine publication blocked: "+code+" "+type(exc).__name__+" lines="+location+
                         ". Check reviewed append inputs and retained audit; explicit recovery only.") from None
