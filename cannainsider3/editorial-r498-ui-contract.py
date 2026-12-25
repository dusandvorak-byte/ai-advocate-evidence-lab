"""Exact, read-only R498 P1 web successor; no release authority, no provider writes.
The separate combined Publisher still independently verifies production authorization,
raw D1 snapshot, approved ledger, artifact, immutable Worker and rollback.
"""
import hashlib,io,json,re,zipfile
SCHEMA="retained-editorial-r498-ui-v1"
INTENT=".release/cannainsider-web-successor.json"
PIN=".release/cannainsider-web-source/"
PRIOR_RUN=51769016622
PRIOR_RECEIPT_SHA="3ef24cf2f5a9e64c8e34f5f8e2a3d09b4ae0ce8d8569494091d1a28a78435751"
PRIOR_VERSION="e6359bcf-dc24-40ce-b877-db2375b28ca0"
PRIOR_RELEASE="161bdd9a73cfc43ffcd6f575e403f58a97647ca7"
PRIOR_SOURCE="f39746ff544bf83c1cc5fe063f37e66df2737535"
PRIOR_MODULE="e1aa7f98bf04a0f775c1282cb55066bcfb09e2640a7ce197127758961ede9832"
PRIOR_MANIFEST="5919fc3c9a5005d7c4a60bc9a39eccb8b0cee723e892fdd1994fca8f90753b00"
PRIOR_SNAPSHOT="52c4456af04034fd7b2ff2f18d417ce856a4fdb940f88ce55e6722f579b8bdeb"
REVIEW_RUN=51773551412
REVIEW_SOURCE="58d5722563d19226f47ad04a9139ae74baee8219"
REVIEW_ARTIFACT=17844195591
REVIEW_ZIP_SHA="a1a0a353486d00d8a4ec013f64ec639d065ed6bea6540cb3cf9960324a48df2f"
REVIEW_PROOF_SHA="b18364ce8ca338e1ae709ed1d2703dd3fcbfc99e67c34a5f637fe347b3fe0b2a"
CORE_SHA="2d8fc2f25102defa0eb2fbf175bd07217d0d6321f9f9c79d852398b60a23a3ea"
PURPOSE_SHA="862c5c7af7d4f3ecae04015d0b9d01f59233b6cf6db8fd57e414f9313c7c1298"
TARGET_CANONICAL="093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af"
TARGET_MANIFEST="e97448173abfb3032120eebfadeb4f63918accf16f0ce43ed520f4570ae8a37e"
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
PUBLIC_PATHS={"canonical":"/data/documents-2026.json","registry":"/api/registry","slalom":"/data/justice-slalom.json","institutions":"/data/institutions.json"}
PUBLIC_HASHES={"canonical":"bb0a6cb5a2385b50efc87a94a0035e7dbe8b0caad324ff4278748f7d1e52055e","registry":"386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed","slalom":"20ef01d9e3a4065e4c1b9e39012b858952e713f4e98a6503a8d37c9dd451ce23","institutions":"041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65"}
COMMIT=re.compile(r"[a-f0-9]{40}\Z")
HEX=re.compile(r"[a-f0-9]{64}\Z")
PRIOR={'assets/editorial/charta-77-redakcni-ilustrace.webp': {'git_blob': 'ddb948886dbf2c65b22daf2f774206dc471de3bd',
                                                        'sha256': '5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa',
                                                        'size': 527204},
 'auto-translate.js': {'git_blob': 'd916850116e6b810db511539c09e9d035a5a10ff',
                       'sha256': '9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd',
                       'size': 2812},
 'data/institutions.json': {'git_blob': '5155b496c3c220fef7055231ff0ee1fe998505d6',
                            'sha256': '041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',
                            'size': 13899},
 'en.html': {'git_blob': '50fee3bc4140d1bd43d76ffe8c9b920b48c37add',
             'sha256': '73c138ca84a498f075ff1470d5f9352f028a34372c3f5cec32346d968d16a657',
             'size': 840894},
 'explorer/app.mjs': {'git_blob': '20cec54a29fc0e014c0b1c85783ebf8b59fa6878',
                      'sha256': 'fb5f72bfe2e98477d82cda802e28764a771c653c90458cb2a062ced4468700d7',
                      'size': 67264},
 'explorer/case-cards.mjs': {'git_blob': 'ab90c8aa3932699945f0c13578ea73d56498eb4e',
                             'sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                             'size': 4783},
 'explorer/curated-labels.mjs': {'git_blob': 'bb7b700b715ca270de475795140949129cd458e9',
                                 'sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                 'size': 3988},
 'explorer/document-evidence.mjs': {'git_blob': '3631b97d389d7afbda1ccce0abae835bf0af7ae8',
                                    'sha256': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
                                    'size': 8267},
 'explorer/index.html': {'git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                         'sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                         'size': 21964},
 'explorer/registry.mjs': {'git_blob': 'b401ec59513cf7b0062c7bbd265793c9c0d62ab4',
                           'sha256': '5c375ec73e2535bc645b321db5da06358cb30aa391c47fb2ed466421bc95df22',
                           'size': 20880},
 'explorer/spisovna.css': {'git_blob': '185c12ba0c0507434b07bf59e24998a79d77889d',
                           'sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                           'size': 23447},
 'explorer/thematic.mjs': {'git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                           'sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                           'size': 82904},
 'home-layout.css': {'git_blob': 'fcb8a6fbdb91253b90ccade765f7bf528e795a9b',
                     'sha256': '5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74',
                     'size': 30206},
 'index.html': {'git_blob': 'b5fda6772fcc485bbbd19b441d073f9eaac8d9a0',
                'sha256': 'df592fd9b59396eee2603695b80ee2d164168c474f419e83556478edbd7c5bd7',
                'size': 753943},
 'live-dockets.js': {'git_blob': 'fc08959488917afcaf98c26b90eeafefcef753cd',
                     'sha256': '7cadcb88d297c626af90c75b4e0930bb5347bb05f25dce5030a774638a71fd4f',
                     'size': 17858},
 'news/15122026-014.html': {'git_blob': '540a038a1b0871354f250d115537723caa1eda6c',
                            'sha256': '0c74d33d5704a798b1c9854df36b82bdfb9de89e5997f1e5a79a0a9541b4148c',
                            'size': 79019},
 'news/index.html': {'git_blob': 'e50057adea8a5b500c946a8ccf368353a7cf5668',
                     'sha256': '425fe920c968a96ed1c9f10f8f840dd3b21565dd62cdcf2edcc057a1b5f6eada',
                     'size': 26607},
 'site-search.js': {'git_blob': '8a0c906162c4355f4403685a92fb4c70eac4fbb2',
                    'sha256': '57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9',
                    'size': 3959},
 'zpravy/15122026-014.html': {'git_blob': '9cf7fe7ebc041b3673a285e6f0460996da665a0d',
                              'sha256': 'b1e84e109fbf2da48a1423a6821c5850325f0b5d34b2569e88258949b4a15027',
                              'size': 76396},
 'zpravy/index.html': {'git_blob': '4aadb459c8ad58801e0477af5f272b652249c6e1',
                       'sha256': '175b105c21c4d7ef2ca279560a2000456a8fb88e06f2b34e932eebc224ad67e0',
                       'size': 26971}}
TARGET={'assets/editorial/charta-77-redakcni-ilustrace.webp': {'git_blob': 'ddb948886dbf2c65b22daf2f774206dc471de3bd',
                                                        'sha256': '5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa',
                                                        'size': 527204},
 'auto-translate.js': {'git_blob': 'd916850116e6b810db511539c09e9d035a5a10ff',
                       'sha256': '9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd',
                       'size': 2812},
 'data/institutions.json': {'git_blob': '5155b496c3c220fef7055231ff0ee1fe998505d6',
                            'sha256': '041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',
                            'size': 13899},
 'en.html': {'git_blob': '50fee3bc4140d1bd43d76ffe8c9b920b48c37add',
             'sha256': '73c138ca84a498f075ff1470d5f9352f028a34372c3f5cec32346d968d16a657',
             'size': 840894},
 'explorer/app.mjs': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                      'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                      'size': 67817},
 'explorer/case-cards.mjs': {'git_blob': 'ab90c8aa3932699945f0c13578ea73d56498eb4e',
                             'sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                             'size': 4783},
 'explorer/curated-labels.mjs': {'git_blob': 'bb7b700b715ca270de475795140949129cd458e9',
                                 'sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                 'size': 3988},
 'explorer/document-evidence.mjs': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                    'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                    'size': 8320},
 'explorer/index.html': {'git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                         'sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                         'size': 21964},
 'explorer/registry.mjs': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                           'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                           'size': 22917},
 'explorer/spisovna.css': {'git_blob': '185c12ba0c0507434b07bf59e24998a79d77889d',
                           'sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                           'size': 23447},
 'explorer/thematic.mjs': {'git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                           'sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                           'size': 82904},
 'home-layout.css': {'git_blob': 'fcb8a6fbdb91253b90ccade765f7bf528e795a9b',
                     'sha256': '5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74',
                     'size': 30206},
 'index.html': {'git_blob': 'b5fda6772fcc485bbbd19b441d073f9eaac8d9a0',
                'sha256': 'df592fd9b59396eee2603695b80ee2d164168c474f419e83556478edbd7c5bd7',
                'size': 753943},
 'live-dockets.js': {'git_blob': 'fc08959488917afcaf98c26b90eeafefcef753cd',
                     'sha256': '7cadcb88d297c626af90c75b4e0930bb5347bb05f25dce5030a774638a71fd4f',
                     'size': 17858},
 'news/15122026-014.html': {'git_blob': '540a038a1b0871354f250d115537723caa1eda6c',
                            'sha256': '0c74d33d5704a798b1c9854df36b82bdfb9de89e5997f1e5a79a0a9541b4148c',
                            'size': 79019},
 'news/index.html': {'git_blob': 'e50057adea8a5b500c946a8ccf368353a7cf5668',
                     'sha256': '425fe920c968a96ed1c9f10f8f840dd3b21565dd62cdcf2edcc057a1b5f6eada',
                     'size': 26607},
 'site-search.js': {'git_blob': '8a0c906162c4355f4403685a92fb4c70eac4fbb2',
                    'sha256': '57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9',
                    'size': 3959},
 'zpravy/15122026-014.html': {'git_blob': '9cf7fe7ebc041b3673a285e6f0460996da665a0d',
                              'sha256': 'b1e84e109fbf2da48a1423a6821c5850325f0b5d34b2569e88258949b4a15027',
                              'size': 76396},
 'zpravy/index.html': {'git_blob': '4aadb459c8ad58801e0477af5f272b652249c6e1',
                       'sha256': '175b105c21c4d7ef2ca279560a2000456a8fb88e06f2b34e932eebc224ad67e0',
                       'size': 26971}}
SOURCE_PINS={'.release/cannainsider-web-source/explorer/app.mjs': {'after': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                                                                 'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                                                                 'size': 67817},
                                                       'before': {'git_blob': '20cec54a29fc0e014c0b1c85783ebf8b59fa6878',
                                                                  'sha256': 'fb5f72bfe2e98477d82cda802e28764a771c653c90458cb2a062ced4468700d7',
                                                                  'size': 67264}},
 '.release/cannainsider-web-source/explorer/document-evidence.mjs': {'after': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                                                               'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                                                               'size': 8320},
                                                                     'before': {'git_blob': '3631b97d389d7afbda1ccce0abae835bf0af7ae8',
                                                                                'sha256': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
                                                                                'size': 8267}},
 '.release/cannainsider-web-source/explorer/registry.mjs': {'after': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                                                                      'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                                                                      'size': 22917},
                                                            'before': {'git_blob': 'b401ec59513cf7b0062c7bbd265793c9c0d62ab4',
                                                                       'sha256': '5c375ec73e2535bc645b321db5da06358cb30aa391c47fb2ed466421bc95df22',
                                                                       'size': 20880}},
 'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs': {'after': {'git_blob': '1cfbd2675c3f23ebbb78638bb68600173068beca',
                                                                            'sha256': 'cd1e1c67550f8114cc3e2080739597520c8bb4ad50c953a21f552f4d05db771e',
                                                                            'size': 83188},
                                                                  'before': {'git_blob': '0cddb33edaf6728fab3e77b7c08016ab402020d9',
                                                                             'sha256': '2185c0c43b4481b057d1815b92b7f34ce321dee04c402078862b458d0dc48ece',
                                                                             'size': 82543}},
 'ops/release-pipeline/r8.1-authored/document-evidence.mjs': {'after': {'git_blob': '9398c6b5406e5d7c1ceba96dfb14602b653427f3',
                                                                        'sha256': 'b652ed1ff45d4cf28c7b4b7b45150ca72f58b05591518a5daadc7f2a21a46732',
                                                                        'size': 10603},
                                                              'before': {'git_blob': '03c258224ddc83ec1c97edf1a7509d6399aad304',
                                                                         'sha256': '1b4bc4caeea74e1299bb3ddf8d411254d51523064fd77d15d63db2369ce8eb97',
                                                                         'size': 10473}},
 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs': {'after': {'git_blob': '97a11b2b7ba2c46ed11504efadd1f3a243dcf971',
                                                                                 'sha256': 'cac2b838c1b9771171a878271bd87eea208d3b34f9ea276d6baa889ece4f0c8a',
                                                                                 'size': 31315},
                                                                       'before': {'git_blob': 'b6eb8288d9ca615b15aa1198a8c80a2a6c5a17e6',
                                                                                  'sha256': '03ac03a8917b109bbd5d5fc7051ecba2b4154a9ba504c7e95b86e73479b4e674',
                                                                                  'size': 28894}},
 'test/spisovna-thematic.test.mjs': {'after': {'git_blob': 'd26f7bc6486804a904d04c9772bda72f7480c7c0',
                                               'sha256': 'be83e721a9984991d6b76c5a604034c1d6f1e97dee44d2461c66de4f94186414',
                                               'size': 76720},
                                     'before': {'git_blob': 'e00e92468816e1ee19764d525bb19ecbd2fb199b',
                                                'sha256': '846699c6e6290c366da5614d5afaacad7c0387dda7c9686810b6317b0f91bf01',
                                                'size': 73967}},
 'web/explorer/app.mjs': {'after': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                                    'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                                    'size': 67817},
                          'before': {'git_blob': '20cec54a29fc0e014c0b1c85783ebf8b59fa6878',
                                     'sha256': 'fb5f72bfe2e98477d82cda802e28764a771c653c90458cb2a062ced4468700d7',
                                     'size': 67264}},
 'web/explorer/document-evidence.mjs': {'after': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                                  'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                                  'size': 8320},
                                        'before': {'git_blob': '3631b97d389d7afbda1ccce0abae835bf0af7ae8',
                                                   'sha256': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
                                                   'size': 8267}},
 'web/explorer/registry.mjs': {'after': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                                         'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                                         'size': 22917},
                               'before': {'git_blob': 'b401ec59513cf7b0062c7bbd265793c9c0d62ab4',
                                          'sha256': '5c375ec73e2535bc645b321db5da06358cb30aa391c47fb2ed466421bc95df22',
                                          'size': 20880}}}
DATA_PROOF={'changed_records': 169,
 'core_ledger_sha256': '2d8fc2f25102defa0eb2fbf175bd07217d0d6321f9f9c79d852398b60a23a3ea',
 'd1_writes': 0,
 'document_count': 498,
 'final_ui_overlay_review_required': True,
 'godot_annotations': 36,
 'metadata_only_runtime_module_bytes': 4170900,
 'metadata_only_runtime_module_sha256': 'dcc40bc8385934b9ca3e8ff67d08855a59ddce509fcaf4e0d2d3d86048c15a1d',
 'pdf_writes': 0,
 'prior_manifest_sha256': '5919fc3c9a5005d7c4a60bc9a39eccb8b0cee723e892fdd1994fca8f90753b00',
 'prior_receipt_sha256': '3ef24cf2f5a9e64c8e34f5f8e2a3d09b4ae0ce8d8569494091d1a28a78435751',
 'prior_run': 51769016622,
 'prior_runtime_module_sha256': 'e1aa7f98bf04a0f775c1282cb55066bcfb09e2640a7ce197127758961ede9832',
 'prior_snapshot_sha256': '52c4456af04034fd7b2ff2f18d417ce856a4fdb940f88ce55e6722f579b8bdeb',
 'prior_worker_version': 'e6359bcf-dc24-40ce-b877-db2375b28ca0',
 'production_authority': False,
 'publication_capsule_issued': False,
 'purpose_components': 174,
 'purpose_ledger_sha256': '862c5c7af7d4f3ecae04015d0b9d01f59233b6cf6db8fd57e414f9313c7c1298',
 'purpose_records': 123,
 'r2_writes': 0,
 'relations': 58,
 'retained_changed_records': 30,
 'run_attempt': 1,
 'run_id': 51773551412,
 'source_sha': '58d5722563d19226f47ad04a9139ae74baee8219',
 'status': 'r498_read_only_review_verified',
 'target_canonical_sha256': '093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af',
 'target_manifest_sha256': 'e97448173abfb3032120eebfadeb4f63918accf16f0ce43ed520f4570ae8a37e',
 'target_manifest_size': 301088,
 'target_snapshot_sha256': 'b87bfeb90198c3fb29c817d1fb81a23dff1d085f671e2db6b208cc4e0a8f8089',
 'worker_first_required': True,
 'worker_writes': 0}

CHANGED=frozenset(("explorer/app.mjs","explorer/registry.mjs","explorer/document-evidence.mjs"))
FIELDS={"schema","base_sha","prior_receipt_run","prior_receipt_sha256","prior_worker_version","prior_release_sha","r498_data_review_run","r498_data_review_sha256","r498_target_canonical_sha256","r498_target_manifest_sha256","production_authority"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def git_blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def match(rx,x):return isinstance(x,str) and bool(rx.fullmatch(x))
def exact_intent(base):
    require(match(COMMIT,base),"invalid R498 UI base")
    return {"schema":SCHEMA,"base_sha":base,"prior_receipt_run":PRIOR_RUN,"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"prior_worker_version":PRIOR_VERSION,"prior_release_sha":PRIOR_RELEASE,"r498_data_review_run":REVIEW_RUN,"r498_data_review_sha256":REVIEW_PROOF_SHA,"r498_target_canonical_sha256":TARGET_CANONICAL,"r498_target_manifest_sha256":TARGET_MANIFEST,"production_authority":False}
def intent_check(intent,before=None):
    require(isinstance(intent,dict) and set(intent)==FIELDS and intent==exact_intent(intent.get("base_sha")) and intent["production_authority"] is False and type(intent["prior_receipt_run"]) is int and type(intent["r498_data_review_run"]) is int,"R498 exact read-only intent differs")
    require(before is None or before==intent["base_sha"],"R498 source base differs")
    return intent
def asset(raw,pin,path):
    require(isinstance(raw,bytes) and len(raw)==pin["size"] and digest(raw)==pin["sha256"] and git_blob(raw)==pin["git_blob"],"R498 exact asset identity differs "+path)
def verify_source(repo,before,after,intent,git,read_blob,verify_first_parent):
    intent_check(intent,before);verify_first_parent(repo,before,after)
    changed=git(repo,"diff","--name-only","--no-renames","-z",before,after).split(b"\0")[:-1]
    require(len(changed)==len(SOURCE_PINS)+1 and set(changed)=={p.encode() for p in (*SOURCE_PINS,INTENT)},"R498 UI source changes unapproved paths")
    for p,v in SOURCE_PINS.items():
        asset(read_blob(repo,before,p),v["before"],p);asset(read_blob(repo,after,p),v["after"],p)
    for p in PRIOR:asset(read_blob(repo,before,PIN+p),PRIOR[p],p);asset(read_blob(repo,after,PIN+p),TARGET[p],p)
    return intent
def data_proof(raw):
    require(isinstance(raw,bytes) and digest(raw)==REVIEW_PROOF_SHA and json.loads(raw)==DATA_PROOF,"R498 protected review proof differs")
    return DATA_PROOF
def authenticate_data_proof(sync,*,raw_result=False,base_sha=None):
    if base_sha is not None:
        require(match(COMMIT,base_sha) and sync.api("compare/"+REVIEW_SOURCE+"..."+base_sha).get("status") in ("identical","ahead"),"R498 reviewed producer is not ancestor of the protected source base")
    run=sync.run_checked(REVIEW_RUN,sync.DIRECT_PUBLISH)
    require(run.get("head_sha")==REVIEW_SOURCE and run.get("event")=="workflow_dispatch" and run.get("run_attempt")==1,"R498 protected review runner identity differs")
    result=sync.api("actions/runs/"+str(REVIEW_RUN)+"/jobs?per_page=100")
    jobs=result.get("jobs",[])
    required={"Validate exact read-only inputs; no publication or recovery options","Capture authoritative D1 relation proof (GET and fixed SELECT only)","Retain sealed read-only relation proof (no raw D1 snapshot)"}
    selected=[j for j in jobs if j.get("id")==160056562598 and j.get("name")=="relation-review" and j.get("conclusion")=="success"]
    require(len(selected)==1 and required<={s["name"] for s in selected[0].get("steps",[]) if s.get("conclusion")=="success"},"R498 protected read-only job incomplete")
    artifacts=sync.api("actions/runs/"+str(REVIEW_RUN)+"/artifacts?per_page=100")
    require(artifacts.get("total_count")==1 and len(artifacts.get("artifacts",[]))==1,"R498 protected artifact inventory differs")
    a=artifacts["artifacts"][0]
    require(a.get("id")==REVIEW_ARTIFACT and a.get("name")=="cannainsider-relation-readonly-51773551412-1" and a.get("size_in_bytes")==1006 and a.get("digest")=="sha256:"+REVIEW_ZIP_SHA and a.get("expired") is False,"R498 exact artifact descriptor differs")
    raw=sync.api("actions/artifacts/"+str(REVIEW_ARTIFACT)+"/zip",raw=True)
    require(len(raw)==1006 and digest(raw)==REVIEW_ZIP_SHA,"R498 protected review archive digest differs")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        require(z.namelist()==["relation-readonly-proof.json"] and z.getinfo("relation-readonly-proof.json").file_size==1580,"R498 exact protected proof member differs")
        body=z.read("relation-readonly-proof.json");verified=data_proof(body)
        return body if raw_result else verified
def receipt_anchor(intent,receipt,receipt_bytes,*,authenticated_run):
    intent_check(intent);require(authenticated_run==PRIOR_RUN and type(authenticated_run) is int and digest(receipt_bytes)==PRIOR_RECEIPT_SHA and json.loads(receipt_bytes)==receipt,"R498 exact #544 prior receipt bytes/run differs")
    common={"status":"live_readback_verified","runtime_version":PRIOR_VERSION,"target_sha":PRIOR_RELEASE,"runtime_module_sha256":PRIOR_MODULE,"manifest_sha256":PRIOR_MANIFEST,"changed_documents":0,"downloaded_pdfs":0}
    require(all(receipt.get(k)==v for k,v in common.items()) and receipt.get("hosts")==[{"host":h,"registry_count":498,"verified_documents":0} for h in HOSTS],"R498 #544 prior receipt differs")
    desc=receipt.get("editorial_overlay") or {}
    require(desc.get("payload_source_sha")==PRIOR_SOURCE and desc.get("files")==PRIOR,"R498 #544 prior 20 retained assets differ")
    return {"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"prior_snapshot_sha256":PRIOR_SNAPSHOT,"prior_public_hashes":PUBLIC_HASHES,"r498_data_review_run":REVIEW_RUN,"r498_data_review_sha256":REVIEW_PROOF_SHA,"r498_data_review_artifact_id":REVIEW_ARTIFACT,"r498_data_review_zip_sha256":REVIEW_ZIP_SHA,"r498_target_canonical_sha256":TARGET_CANONICAL,"r498_target_manifest_sha256":TARGET_MANIFEST}
def verify_public(anchor,host_bodies):
    require(set(host_bodies)==set(HOSTS),"R498 existing two-host prior public proof absent")
    for body in host_bodies.values():
        require(set(body)==set(PUBLIC_HASHES) and all(digest(body[k])==PUBLIC_HASHES[k] for k in PUBLIC_HASHES),"R498 prior public bytes differ")
        require(len(json.loads(body["canonical"])["documents"])==len(json.loads(body["registry"])["documents"])==498,"R498 current record count differs")
def verify_release(anchor,release,intent):
    require(release=={"version":PRIOR_VERSION,"runtime_revision":PRIOR_RELEASE,"runtime_snapshot_sha256":PRIOR_SNAPSHOT,"scope":"d1-authoritative"},"R498 prior live pointer differs")
def project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,*,authenticated_run):
    receipt_anchor(intent,prior_receipt,receipt_bytes,authenticated_run=authenticated_run)
    require(len(paths)==20 and set(paths)==set(PRIOR)==set(TARGET),"R498 exact 20 asset inventory differs")
    result={}
    for p in paths:
        old=read_prior(p);asset(old,PRIOR[p],p)
        require(old==immutable_reader(PIN+p,PRIOR_SOURCE,PRIOR[p]["git_blob"]),"R498 immutable prior payload differs "+p)
        new=read_pinned(p);asset(new,TARGET[p],p)
        if p in CHANGED:
            require(callable(read_base_source) and old==read_base_source(p) and new==read_source(p),"R498 changed source vs pin differs "+p)
        else:require(new==old,"R498 unrelated retained asset changed "+p)
        result[p]=new
    text=sum(len(b) for p,b in result.items() if not p.endswith(".webp") and p!="data/institutions.json")
    require(text==2094805 and text<=2097152,"R498 retained text capacity differs")
    return result
def verify_audit_proof(proof,source,payload_sha):
    require(match(COMMIT,source) and match(HEX,payload_sha),"invalid R498 audit source identity")
    expected={"source_sha":source,"prior_worker_version":PRIOR_VERSION,"prior_release_sha":PRIOR_RELEASE,"prior_receipt_run":PRIOR_RUN,"payload_sha256":payload_sha,"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"prior_snapshot_sha256":PRIOR_SNAPSHOT,"prior_public_hashes":PUBLIC_HASHES,"r498_data_review_run":REVIEW_RUN,"r498_data_review_sha256":REVIEW_PROOF_SHA,"r498_data_review_artifact_id":REVIEW_ARTIFACT,"r498_data_review_zip_sha256":REVIEW_ZIP_SHA,"r498_target_canonical_sha256":TARGET_CANONICAL,"r498_target_manifest_sha256":TARGET_MANIFEST}
    require(isinstance(proof,dict) and proof==expected and type(proof["prior_receipt_run"]) is int and type(proof["r498_data_review_run"]) is int and type(proof["r498_data_review_artifact_id"]) is int,"R498 exact audit proof differs")
    return proof
