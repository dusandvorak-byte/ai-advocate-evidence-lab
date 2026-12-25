"""OUT01 exact retained editor-only successor. No provider writes.
Exact R500 source review anchor; protected review requires authenticated prior
receipt, actual bilateral bytes and exact immutable source deltas.
"""
import hashlib,html.parser,json,re,subprocess,tempfile
from pathlib import Path
SCHEMA="retained-editorial-out01-v1"
INTENT=".release/cannainsider-web-successor.json"
PIN=".release/cannainsider-web-source/"
BOUND=True  # Finite R500 review admission only; never production authorization.
PINS={'headroom': 1920,
 'logical_rows': 495,
 'prior_docs': 500,
 'prior_public_hashes': {'canonical': '9a8df4b150f632fcc9c6702bea652d500471074e2166eb2b25ffd4eee87533e1',
                         'institutions': '1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55',
                         'registry': '96fc133d8752e0f274ce9c6f0e2675eedb9eecec29030202c7b2e32fb3188376',
                         'release': '2c121faaa49b90ae2ae4f38ecea4e4e0f129a458f2d67351564b7c0b41009b86',
                         'slalom': 'e115b5d753451791765a2199e7610af655d48e5e5ce7a8a2df6d766296c70eb7'},
 'prior_receipt': {'authorization_sha': '3dc41e653d3c33432d2c5e0eddb3687f109b8803',
                   'baseline_sha': 'd18b2eee808cfb3be9f5cdf7190cd4a7130b0535',
                   'capsule_sha256': '77680e4175744275a1ec762dcc0f48d1492d1f7b09ec9c87e6aa0bf3049555f4',
                   'changed_documents': 1,
                   'code_commit': '0cc6a6b56df70d70a0f21c39a02911bedf6917fd',
                   'downloaded_pdfs': 1,
                   'editorial_overlay': {'artifact_sha256': 'b9156b9564fa2cf706005597cbb503212d66628dbf002a2e2786bf35158acd3f',
                                         'audit_run': 51827371871,
                                         'design_source_sha': '5c75420854825514a7d36c0c07c54f182e233ed0',
                                         'files': {'assets/editorial/charta-77-redakcni-ilustrace.webp': {'git_blob': 'ddb948886dbf2c65b22daf2f774206dc471de3bd',
                                                                                                          'sha256': '5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa',
                                                                                                          'size': 527204},
                                                   'auto-translate.js': {'git_blob': 'd916850116e6b810db511539c09e9d035a5a10ff',
                                                                         'sha256': '9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd',
                                                                         'size': 2812},
                                                   'data/institutions.json': {'git_blob': 'a68d49396e9efba1a61d68d7bbcffaaee1fada9f',
                                                                              'sha256': '1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55',
                                                                              'size': 14123},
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
                                                                         'size': 26971}},
                                         'payload_source_sha': '5c75420854825514a7d36c0c07c54f182e233ed0'},
                   'hosts': [{'host': 'https://cannainsider.eu',
                              'registry_count': 500,
                              'verified_documents': 1},
                             {'host': 'https://www.cannainsider.eu',
                              'registry_count': 500,
                              'verified_documents': 1}],
                   'manifest_sha256': '5c0761825b28d281821d910b245e1524b06074bbb6161ce5ddd34cadab086d87',
                   'runtime_module_sha256': '0403fdca5b1ed0ad7821b63aef4afc82bb2004964c2e29041a31ae0935c52e2d',
                   'runtime_version': '863ed5c7-e45f-4e59-86de-f045ab13b2b2',
                   'source_sha': 'e7579a074e13f4fd4da7b88b8339b145f25e6589',
                   'status': 'live_readback_verified',
                   'target_sha': 'abb8b85cce992f04d970609c47ab2640c67a7b2b',
                   'verified_at': '2026-12-25T18:37:44.014Z'},
 'prior_receipt_sha256': '16dfe90e9efb31a3f5b84fd3e00b8ca3538574532993840e5138588e607bbf5e',
 'prior_run': 51829810614,
 'prior_snapshot_sha256': '3e7f81953f8f4cf3ab7f6c592c32fc66cfccccaaf9d3dc85bf684d775c8b701c',
 'production_authority': False,
 'review_ci_head': '0ca48fef67cc4c7dc65dd75b7cc95b2cd2fa1c4b',
 'review_ci_job': 160249608261,
 'review_ci_run': 51834150065,
 'schema': 'review_only_out01_retained_admission_pins_r500',
 'source_pins': {'.release/cannainsider-web-source/en.html': {'after': {'git_blob': '4f90d4cfa2705bb9256817fc4e5b1120d107e3d8',
                                                                        'sha256': '1e5c5991c6d0f3c76e496e9b32c4fd8bf0dbcafcf672483d7a38eadd9a894842',
                                                                        'size': 839060},
                                                              'before': {'git_blob': '50fee3bc4140d1bd43d76ffe8c9b920b48c37add',
                                                                         'sha256': '73c138ca84a498f075ff1470d5f9352f028a34372c3f5cec32346d968d16a657',
                                                                         'size': 840894}},
                 '.release/cannainsider-web-source/explorer/app.mjs': {'after': {'git_blob': '056063b77c33c52d4c60849e61e7fee67e970748',
                                                                                 'sha256': '4dbf4ef815b828a140a3c835dc62e971b34281e30b93b6ab651fd46feed83080',
                                                                                 'size': 68606},
                                                                       'before': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                                                                                  'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                                                                                  'size': 67817}},
                 '.release/cannainsider-web-source/explorer/document-evidence.mjs': {'after': {'git_blob': '8c32c2ec0851ef16caf5730ed090bb1df3c9ed0a',
                                                                                               'sha256': '114b718720775432a0ab6f43b144759612873bc9a5bc99dd71b69caea1901d09',
                                                                                               'size': 9525},
                                                                                     'before': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                                                                                'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                                                                                'size': 8320}},
                 '.release/cannainsider-web-source/explorer/registry.mjs': {'after': {'git_blob': '5abc3d3e7b89859488214854f3ecee040baaf7cd',
                                                                                      'sha256': '685fbc66dca7b01fc7b8531d175483378ada504a8d8f583cafb5e20517e12f7a',
                                                                                      'size': 24795},
                                                                            'before': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                                                                                       'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                                                                                       'size': 22917}},
                 '.release/cannainsider-web-source/explorer/thematic.mjs': {'after': {'git_blob': '17c30160cdac69d4bc96984de8a9fa2dc5345149',
                                                                                      'sha256': 'cd42a4b0eedef5d19f198ceb190eb4ab53b6a425be24e3d4e5e6b31553e81207',
                                                                                      'size': 83127},
                                                                            'before': {'git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                                                                                       'sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                                                                                       'size': 82904}},
                 '.release/cannainsider-web-source/index.html': {'after': {'git_blob': 'd5768a9138899eb875c3478ce7c803a50f84388f',
                                                                           'sha256': '6994824dbf318b94c14180915b4d219cc867d93571372edc27e6d9d59046d0d0',
                                                                           'size': 752109},
                                                                 'before': {'git_blob': 'b5fda6772fcc485bbbd19b441d073f9eaac8d9a0',
                                                                            'sha256': 'df592fd9b59396eee2603695b80ee2d164168c474f419e83556478edbd7c5bd7',
                                                                            'size': 753943}},
                 'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs': {'after': {'git_blob': 'a71278549dc31fa2848339c4a03fb483e805f1be',
                                                                                            'sha256': 'e3fa4f2f5ad7556e53a8e495b3e36014eb341d9beaff6d93ecaf73f2471d06e9',
                                                                                            'size': 84190},
                                                                                  'before': {'git_blob': '1cfbd2675c3f23ebbb78638bb68600173068beca',
                                                                                             'sha256': 'cd1e1c67550f8114cc3e2080739597520c8bb4ad50c953a21f552f4d05db771e',
                                                                                             'size': 83188}},
                 'ops/release-pipeline/r8.1-authored/document-evidence.mjs': {'after': {'git_blob': '4a9180524898cf815bb6973f0e0b9bde13de6aa6',
                                                                                        'sha256': 'c705eee48eb9796ed561e6602b9c05c067cd1446b5b3805fff47684652da5266',
                                                                                        'size': 12019},
                                                                              'before': {'git_blob': '9398c6b5406e5d7c1ceba96dfb14602b653427f3',
                                                                                         'sha256': 'b652ed1ff45d4cf28c7b4b7b45150ca72f58b05591518a5daadc7f2a21a46732',
                                                                                         'size': 10603}},
                 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs': {'after': {'git_blob': 'dcc82d6afc2a5f03348b93f5d66a32b009e6751a',
                                                                                                 'sha256': '225ac1b238684a2f88ff24e24073043d7724bbeff5764dd45b0813cbea0c10cc',
                                                                                                 'size': 33633},
                                                                                       'before': {'git_blob': '97a11b2b7ba2c46ed11504efadd1f3a243dcf971',
                                                                                                  'sha256': 'cac2b838c1b9771171a878271bd87eea208d3b34f9ea276d6baa889ece4f0c8a',
                                                                                                  'size': 31315}},
                 'ops/release-pipeline/r8.1-authored/thematic.r81-04.mjs': {'after': {'git_blob': '3e1ef3b4561f7bc0d377b6f3aa096936c1e27e70',
                                                                                      'sha256': '65d806ea50324d6468222d29bc47c2c77631fba2b04177b5e89716d273898fea',
                                                                                      'size': 98718},
                                                                            'before': {'git_blob': '2ef173d59c02f9c08354dd71e9756f2248b56602',
                                                                                       'sha256': '361e80b1fe1c32c9dad3929627baf97debca66ac57704ef4a1178b09294e2954',
                                                                                       'size': 98443}},
                 'test/out01-browser-acceptance.py': {'after': {'git_blob': 'a05e1e41e1270ed49bb7a144e105dae0dd0bf76b',
                                                                'sha256': '36e39d2c18f58a0f00476b8f107af704cbb54ddf1acf240d97fb146ec1fa701e',
                                                                'size': 15723},
                                                      'before': None},
                 'test/spisovna-thematic.test.mjs': {'after': {'git_blob': '3b26cd8f2eb2f6bde08199dd922402e2f1544f4a',
                                                               'sha256': '311f792c5a4c9e6d5c92611955ecde99fc7623031acc2eb65556dd014d1424c8',
                                                               'size': 76720},
                                                     'before': {'git_blob': 'd26f7bc6486804a904d04c9772bda72f7480c7c0',
                                                                'sha256': 'be83e721a9984991d6b76c5a604034c1d6f1e97dee44d2461c66de4f94186414',
                                                                'size': 76720}},
                 'web/en.html': {'after': {'git_blob': '6a4729b18e0d94fb0b2dc5d88aede94295889bb6',
                                           'sha256': '6332f5ba570f46e41ed1adc34597a1944325dc2235e5f23886c559edddc94683',
                                           'size': 83560},
                                 'before': {'git_blob': 'a6748b94e9387883e4357a6e5c35d6ea8afce8fa',
                                            'sha256': '06e1bb6a306ba578449a9cf07d6f49f52e00d47f9dd103860ba10f55c859bf5e',
                                            'size': 83512}},
                 'web/explorer/app.mjs': {'after': {'git_blob': '056063b77c33c52d4c60849e61e7fee67e970748',
                                                    'sha256': '4dbf4ef815b828a140a3c835dc62e971b34281e30b93b6ab651fd46feed83080',
                                                    'size': 68606},
                                          'before': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                                                     'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                                                     'size': 67817}},
                 'web/explorer/document-evidence.mjs': {'after': {'git_blob': '8c32c2ec0851ef16caf5730ed090bb1df3c9ed0a',
                                                                  'sha256': '114b718720775432a0ab6f43b144759612873bc9a5bc99dd71b69caea1901d09',
                                                                  'size': 9525},
                                                        'before': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                                                   'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                                                   'size': 8320}},
                 'web/explorer/registry.mjs': {'after': {'git_blob': '5abc3d3e7b89859488214854f3ecee040baaf7cd',
                                                         'sha256': '685fbc66dca7b01fc7b8531d175483378ada504a8d8f583cafb5e20517e12f7a',
                                                         'size': 24795},
                                               'before': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                                                          'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                                                          'size': 22917}},
                 'web/explorer/thematic.mjs': {'after': {'git_blob': '17c30160cdac69d4bc96984de8a9fa2dc5345149',
                                                         'sha256': 'cd42a4b0eedef5d19f198ceb190eb4ab53b6a425be24e3d4e5e6b31553e81207',
                                                         'size': 83127},
                                               'before': {'git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                                                          'sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                                                          'size': 82904}},
                 'web/index.html': {'after': {'git_blob': 'abe7b9de2b420191d88ca2dd104fd7c23b3cad5b',
                                              'sha256': 'c898c65a07875ee2e23f4760cc7c401c061ffc51cacfb1b727885d3c94e9929e',
                                              'size': 96672},
                                    'before': {'git_blob': 'b76dd9363a88dd8b6e4b17c57b8a8cfc470f277c',
                                               'sha256': 'e4eff50d42ec7e9ce5d9531543e5ea2d2477d85b6ddf50d95ea868b71f3eb58c',
                                               'size': 96624}}},
 'target': {'assets/editorial/charta-77-redakcni-ilustrace.webp': {'git_blob': 'ddb948886dbf2c65b22daf2f774206dc471de3bd',
                                                                   'sha256': '5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa',
                                                                   'size': 527204},
            'auto-translate.js': {'git_blob': 'd916850116e6b810db511539c09e9d035a5a10ff',
                                  'sha256': '9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd',
                                  'size': 2812},
            'data/institutions.json': {'git_blob': 'a68d49396e9efba1a61d68d7bbcffaaee1fada9f',
                                       'sha256': '1011f9817fc043ffbe30baa565d9ab19c27ae4d4efc8dcaff0d190df084bce55',
                                       'size': 14123},
            'en.html': {'git_blob': '4f90d4cfa2705bb9256817fc4e5b1120d107e3d8',
                        'sha256': '1e5c5991c6d0f3c76e496e9b32c4fd8bf0dbcafcf672483d7a38eadd9a894842',
                        'size': 839060},
            'explorer/app.mjs': {'git_blob': '056063b77c33c52d4c60849e61e7fee67e970748',
                                 'sha256': '4dbf4ef815b828a140a3c835dc62e971b34281e30b93b6ab651fd46feed83080',
                                 'size': 68606},
            'explorer/case-cards.mjs': {'git_blob': 'ab90c8aa3932699945f0c13578ea73d56498eb4e',
                                        'sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                                        'size': 4783},
            'explorer/curated-labels.mjs': {'git_blob': 'bb7b700b715ca270de475795140949129cd458e9',
                                            'sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                            'size': 3988},
            'explorer/document-evidence.mjs': {'git_blob': '8c32c2ec0851ef16caf5730ed090bb1df3c9ed0a',
                                               'sha256': '114b718720775432a0ab6f43b144759612873bc9a5bc99dd71b69caea1901d09',
                                               'size': 9525},
            'explorer/index.html': {'git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                                    'sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                                    'size': 21964},
            'explorer/registry.mjs': {'git_blob': '5abc3d3e7b89859488214854f3ecee040baaf7cd',
                                      'sha256': '685fbc66dca7b01fc7b8531d175483378ada504a8d8f583cafb5e20517e12f7a',
                                      'size': 24795},
            'explorer/spisovna.css': {'git_blob': '185c12ba0c0507434b07bf59e24998a79d77889d',
                                      'sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                                      'size': 23447},
            'explorer/thematic.mjs': {'git_blob': '17c30160cdac69d4bc96984de8a9fa2dc5345149',
                                      'sha256': 'cd42a4b0eedef5d19f198ceb190eb4ab53b6a425be24e3d4e5e6b31553e81207',
                                      'size': 83127},
            'home-layout.css': {'git_blob': 'fcb8a6fbdb91253b90ccade765f7bf528e795a9b',
                                'sha256': '5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74',
                                'size': 30206},
            'index.html': {'git_blob': 'd5768a9138899eb875c3478ce7c803a50f84388f',
                           'sha256': '6994824dbf318b94c14180915b4d219cc867d93571372edc27e6d9d59046d0d0',
                           'size': 752109},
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
                                  'size': 26971}},
 'text_bytes': 2095232,
 'worker_generator_review_after': {'git_blob': '44d707f7cb7ba536118bc13db09bc44a84eef16a',
                                   'sha256': 'f4572d27269859b16fcd356e13a505ab70070e159e42bab82c121464db552b3b',
                                   'size': 414159}}
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
PUBLIC_PATHS={"canonical":"/data/documents-2026.json","registry":"/api/registry","slalom":"/data/justice-slalom.json","institutions":"/data/institutions.json","release":"/api/release"}
HOMES=("index.html","en.html")
CHANGED=frozenset(HOMES+("explorer/app.mjs","explorer/registry.mjs","explorer/thematic.mjs","explorer/document-evidence.mjs"))
PRIOR=PINS["prior_receipt"]["editorial_overlay"]["files"]
TARGET=PINS["target"]
SOURCE_PINS=PINS["source_pins"]
COMMIT=re.compile(r"[a-f0-9]{40}\Z");HEX=re.compile(r"[a-f0-9]{64}\Z")
MARKER=b'<meta name="ci-chronology-technical-parts" content="out01-v1">'
PAIRS=((b'<p class="kicker">',b'<p class=kicker>'),(b'<div class="latest-record-grid">',b'<div class=latest-record-grid>'),(b'<a class="latest-record-pdf" ',b'<a class=latest-record-pdf '))
PARENT="doc-cz-2026-12-15-ks-brno-29a93-spolecne-doplneni"
ORIGINAL_HASH="33e5db7f0c5e21b74d8220343abe50b74293513f0ddd5ee281ebd4fb05abead4"
PARTS=[("d0dc0e3352bc59959e43feb750965e2c9a430ce97b2d34a5a69c08cd99dd836b",1,21),("7a56277f04c027867fc6e7fb0b45ca62068f8d946d62f9cc46fa868ceaf4dd0a",22,48),("b05fbba2cd61452077dc0967fe7addbee4127d47f3ad8a3aade6a206967dfcd9",49,63),("a4ac9b8563bb8f51ff36e1852926cfe253b5cf51dfd004691efce8a89447e463",64,78),("4e358291e796bbc686100ffe96a84174fc50ab95761ad43bec6b95cbcfd66349",79,93),("0b1c9d9c440c36353bdb6fa8e927c2b24639a96b58399295037af4e3fcc3365d",94,107)]
def require(ok,why):
    if not ok:raise ValueError(why)
def digest(b):return hashlib.sha256(b).hexdigest()
def git_blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def match(p,v):return isinstance(v,str) and p.fullmatch(v) is not None
def asset(raw,pin,path):
    require(type(raw) is bytes and {"size":len(raw),"sha256":digest(raw),"git_blob":git_blob(raw)}==pin,"OUT01 exact asset identity differs "+path)

def exact_intent(base):
    require(match(COMMIT,base),"OUT01 exact source parent")
    a=PINS["prior_receipt"]
    return {"schema":SCHEMA,"base_sha":base,"prior_receipt_run":PINS["prior_run"],"prior_receipt_sha256":PINS["prior_receipt_sha256"],"prior_worker_version":a["runtime_version"],"prior_release_sha":a["target_sha"],"prior_snapshot_sha256":PINS["prior_snapshot_sha256"],"prior_manifest_sha256":a["manifest_sha256"],"prior_worker_module_sha256":a["runtime_module_sha256"],"source_pin_digest":digest(json.dumps(SOURCE_PINS,sort_keys=True,separators=(",",":")).encode()),"production_authority":False}
def intent_check(intent,before=None):
    require(type(intent)==dict and intent==exact_intent(intent.get("base_sha")) and type(intent["prior_receipt_run"]) is int and intent["production_authority"] is False,"OUT01 exact review intent differs")
    require(before is None or before==intent["base_sha"],"OUT01 source parent differs")
    return intent
def require_protected_bound():
    require(BOUND is True,"OUT01 exact R500 protected review admission disabled")
def verify_source(repo,before,after,intent,git,read_blob,verify_first_parent):
    intent_check(intent,before);verify_first_parent(repo,before,after)
    changed=git(repo,"diff","--name-only","--no-renames","-z",before,after).split(b"\0")[:-1]
    require(len(changed)==len(SOURCE_PINS)+1 and set(changed)=={p.encode() for p in (*SOURCE_PINS,INTENT)},"OUT01 exact source-only scope differs")
    # Generator is part of the preceding code-only revision, never this intent.
    for ref in (before,after):asset(read_blob(repo,ref,"cannainsider3/activate-public-mirror.py"),PINS["worker_generator_review_after"],"Worker generator")
    for p,row in SOURCE_PINS.items():
        if row["before"] is None:
            require(read_blob(repo,before,p,optional=True) is None,"unexpected prior OUT01 browser harness")
        else:asset(read_blob(repo,before,p),row["before"],p)
        asset(read_blob(repo,after,p),row["after"],p)
    for p in PRIOR:
        asset(read_blob(repo,before,PIN+p),PRIOR[p],p);asset(read_blob(repo,after,PIN+p),TARGET[p],p)
    for p in HOMES:
        compact_pair(read_blob(repo,before,"web/"+p),read_blob(repo,after,"web/"+p),(3,1,3))
        compact_pair(read_blob(repo,before,PIN+p),read_blob(repo,after,PIN+p),(409,154,385))
    return intent
class Parser(html.parser.HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=False);self.events=[]
    def handle_starttag(self,t,a):self.events.append(("start",t,a))
    def handle_endtag(self,t):self.events.append(("end",t))
    def handle_startendtag(self,t,a):self.events.append(("empty",t,a))
    def handle_data(self,d):self.events.append(("data",d))
    def handle_comment(self,d):self.events.append(("comment",d))
    def handle_entityref(self,d):self.events.append(("entity",d))
    def handle_charref(self,d):self.events.append(("char",d))
    def handle_decl(self,d):self.events.append(("decl",d))
    def unknown_decl(self,d):self.events.append(("unknown",d))
    def handle_pi(self,d):self.events.append(("pi",d))
def parse(raw):
    a=Parser();a.feed(raw.decode());a.close();return a.events
def compact_pair(old,new,counts):
    anchors=list(re.finditer(rb'<section\b[^>]*\bid="latest-records"[^>]*>',old))
    require(len(anchors)==1,"OUT01 latest-records anchor mismatch")
    i=anchors[0].start();depth=0;j=None
    for token in re.finditer(rb'<section\b[^>]*>|</section\s*>',old[i:]):
        depth+=-1 if token.group().startswith(b"</") else 1
        if depth==0:j=i+token.end();break
    require(j is not None,"OUT01 latest-records unclosed")
    part=old[i:j];comp=part
    require(tuple(part.count(a) for a,b in PAIRS)==counts,"OUT01 exact compact attribute counts differ")
    for a,b in PAIRS:
        require(b not in part,"OUT01 preexisting compact spelling");comp=comp.replace(a,b)
    rev=comp
    for a,b in PAIRS:rev=rev.replace(b,a)
    core=old[:i]+comp+old[j:]
    require(rev==part and parse(old)==parse(core) and MARKER not in old and core.count(b"</head>")==1,"OUT01 reversible parsed-token compaction differs")
    require(new==core.replace(b"</head>",MARKER+b"</head>",1) and new.count(MARKER)==1,"OUT01 paired marker or compact result differs")
    return new
def receipt_anchor(intent,receipt,receipt_bytes,*,authenticated_run):
    intent_check(intent)
    require(type(authenticated_run) is int and authenticated_run==PINS["prior_run"] and digest(receipt_bytes)==PINS["prior_receipt_sha256"] and json.loads(receipt_bytes)==receipt,"OUT01 exact authenticated prior receipt differs")
    require(all(receipt.get(k)==v for k,v in PINS["prior_receipt"].items()),"OUT01 prior protected anchor fields differ")
    require(receipt==PINS["prior_receipt"] and receipt.get("changed_documents")==receipt.get("downloaded_pdfs")==1 and all(h.get("registry_count")==PINS["prior_docs"] for h in receipt["hosts"]),"OUT01 exact prior A06 release receipt differs")
    require(len(PRIOR)==20 and set(PRIOR)==set(TARGET) and {p for p in PRIOR if PRIOR[p]!=TARGET[p]}==CHANGED,"OUT01 exact retained target differs")
    return {"prior_receipt_sha256":PINS["prior_receipt_sha256"],"prior_snapshot_sha256":PINS["prior_snapshot_sha256"],"prior_public_hashes":PINS["prior_public_hashes"],"prior_manifest_sha256":receipt["manifest_sha256"],"prior_worker_module_sha256":receipt["runtime_module_sha256"]}
def verify_release(anchor,release,intent):
    intent_check(intent);r=PINS["prior_receipt"]
    require(release=={"version":r["runtime_version"],"runtime_revision":r["target_sha"],"runtime_snapshot_sha256":PINS["prior_snapshot_sha256"],"scope":"d1-authoritative"},"OUT01 prior D1 pointer differs")
def verify_parts(canonical,registry,slalom):
    def index(rows):
        require(type(rows)==list and len(rows)==len({r["id"] for r in rows})==PINS["prior_docs"],"OUT01 registry identity count differs")
        return {r["id"]:r for r in rows}
    c,u=index(canonical["documents"]),index(registry["documents"])
    require(set(c)==set(u),"OUT01 registry ID coverage differs")
    ids=[PARENT]+[PARENT+"-part-0"+str(i) for i in range(2,7)]
    require({d["id"] for d in c.values() if (d.get("public") or {}).get("source_original_sha256")==ORIGINAL_HASH}==set(ids),"OUT01 exact source group differs")
    for i,(ident,(h,first,last)) in enumerate(zip(ids,PARTS),1):
        row=c[ident];api=u[ident];pub=row["public"]
        pdf="documents/2026-12-15/"+PARENT[7:]+"-part-0"+str(i)+".pdf"
        require(pub["sha256"]==api["sha256"]==h and pub["pdf"]==api["pdf"].lstrip("/")==pdf and pub["source_public_page_count"]==last-first+1 and row["issue_date"]=="2026-12-15" and row["reference"]=="29 A 93/2026","OUT01 exact part identity differs")
        require("Six consecutive parts represent one source document. Part "+str(i)+"/6, source pages "+str(first)+"–"+str(last)+" of 107; not an independent filing or newly appended court annex." in pub["approval_receipt"],"OUT01 exact part provenance differs")
        if i>1:require(row.get("parent_document_id")==PARENT and row["annex_index"]==i-1 and row["document_type"]=="user_submission_attachment" and not row.get("justice_slalom",{}).get("recipients") and row["relations"].count({"target_id":PARENT,"type":"priloha_k"})==1,"OUT01 continuation differs")
        else:require(row["document_type"]=="alliance_submission" and not row.get("parent_document_id"),"OUT01 main filing differs")
    require([(r["document_id"],r["recipient_id"]) for r in slalom["rows"] if r["document_id"] in ids]==[(PARENT,"CZ-KS-BRN"),(PARENT,"CZ-NSZ")],"OUT01 two exact Slalom roles differ")
    return True
def verify_public(anchor,host_bodies):
    require(set(host_bodies)==set(HOSTS),"OUT01 both hosts required")
    for body in host_bodies.values():
        require(set(body)==set(PINS["prior_public_hashes"]) and all(digest(body[k])==PINS["prior_public_hashes"][k] for k in body),"OUT01 exact public anchor bytes differ")
        verify_parts(*(json.loads(body[k]) for k in ("canonical","registry","slalom")))
        catalog=json.loads(body["institutions"])["institutions"]
        require(len(catalog)==len({x["id"] for x in catalog})==77 and any(x["id"]=="CZ-DIA" for x in catalog),"OUT01 exact DIA 77 catalog differs")
    require(host_bodies[HOSTS[0]]==host_bodies[HOSTS[1]],"OUT01 bilateral bodies differ")
def project(paths,intent,receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,*,authenticated_run):
    receipt_anchor(intent,receipt,receipt_bytes,authenticated_run=authenticated_run)
    require(len(paths)==20 and set(paths)==set(PRIOR)==set(TARGET),"OUT01 exact retained inventory differs")
    result={}
    for p in paths:
        old=read_prior(p);asset(old,PRIOR[p],p)
        require(old==immutable_reader(PIN+p,receipt["editorial_overlay"]["payload_source_sha"],PRIOR[p]["git_blob"]),"OUT01 immutable prior payload differs "+p)
        new=read_pinned(p);asset(new,TARGET[p],p)
        if p in HOMES:
            before,after=read_base_source(p),read_source(p)
            asset(before,SOURCE_PINS["web/"+p]["before"],p);asset(after,SOURCE_PINS["web/"+p]["after"],p)
            compact_pair(before,after,(3,1,3));compact_pair(old,new,(409,154,385))
        elif p in CHANGED:require(old==read_base_source(p) and new==read_source(p),"OUT01 changed source/pin differs "+p)
        else:require(new==old,"OUT01 unrelated retained asset changed "+p)
        result[p]=new
    text=sum(len(b) for p,b in result.items() if not p.endswith(".webp") and p!="data/institutions.json")
    require(text==PINS["text_bytes"]==2095232 and text<=2097152,"OUT01 exact text capacity differs")
    return result
def verify_audit_proof(proof,source,payload_sha,anchor):
    require(match(COMMIT,source) and match(HEX,payload_sha),"OUT01 audit proof identity")
    r=PINS["prior_receipt"]
    expected_anchor={"prior_receipt_sha256":PINS["prior_receipt_sha256"],"prior_snapshot_sha256":PINS["prior_snapshot_sha256"],"prior_public_hashes":PINS["prior_public_hashes"],"prior_manifest_sha256":r["manifest_sha256"],"prior_worker_module_sha256":r["runtime_module_sha256"]}
    require(anchor==expected_anchor,"OUT01 proof anchor differs")
    expected={"source_sha":source,"prior_worker_version":r["runtime_version"],"prior_release_sha":r["target_sha"],"prior_receipt_run":PINS["prior_run"],"payload_sha256":payload_sha,**anchor,"out01_part_count":6,"out01_logical_rows":PINS["logical_rows"],"out01_hydration_replay_count":4,"text_bytes":PINS["text_bytes"]}
    require(type(proof)==dict and proof==expected and all(type(proof[k]) is int for k in ("prior_receipt_run","out01_part_count","out01_logical_rows","out01_hydration_replay_count","text_bytes")),"OUT01 exact protected proof differs")
    return proof

HYDRATION_PINS={'hydration-fixture/cannainsider3/runtime-godot.mjs': {'git_blob': '2b7d0967da36fcdd0d6ccdcfc627bbf6a4058552',
                                                       'sha256': 'eef3fdfc489ccaef2d93dbac7128bfb2979a2a32c75ea9d9ab550d2fbbfd7c76',
                                                       'size': 22392},
 'hydration-fixture/cannainsider3/runtime-registry-contract.mjs': {'git_blob': '62b8a789d6e8c6440deb706fa65b705fad2a43c7',
                                                                   'sha256': '95295ee2426b25de07120776ad643fb92809ea17b877b805c6d83dd0b7ca52ae',
                                                                   'size': 4484},
 'hydration-fixture/scripts/attachment-record-date.mjs': {'git_blob': '7d23b77b18e138ef0c98a7dbae1236363f22ce12',
                                                          'sha256': 'ef991fbe0db37cd2908c9f132f792f67479a0c34831ac448ad77dd47de580373',
                                                          'size': 786},
 'hydration-fixture/scripts/render-latest-records.mjs': {'git_blob': '3551f5c2c481d51d52ebf4fe96aa2b75d81e33a2',
                                                         'sha256': '8cfce45d7e997eae6d2a9cee1c6f900f00a72e7eef3709628f5867798a177cf7',
                                                         'size': 11339}}
HYDRATION_READER={'hydration-fixture/scripts/render-latest-records.mjs': 'scripts/render-latest-records.mjs', 'hydration-fixture/scripts/attachment-record-date.mjs': 'scripts/attachment-record-date.mjs', 'hydration-fixture/cannainsider3/runtime-godot.mjs': 'cannainsider3/final-search-variants/runtime-godot.mjs', 'hydration-fixture/cannainsider3/runtime-registry-contract.mjs': 'cannainsider3/runtime-registry-contract.mjs'}
HYDRATION_JS=r"""
import {renderLatestRecords} from './scripts/render-latest-records.mjs';
import {readFileSync as rd} from 'node:fs';
import assert from 'node:assert/strict';
const x=JSON.parse(rd(0,'utf8'));let count=0;
for(const [lang,p] of [['cs','index.html'],['en','en.html']])for(const kind of ['source','payload']){
 const opts={institutions:x.institutions.institutions,publicRows:x.registry.documents,prefix:'/',chronologyHref:'/chronology/?lang='+lang};
 const [old,next]=x.homes[p][kind];
 const a=renderLatestRecords(old,x.canonical.documents,lang,opts),b=renderLatestRecords(next,x.canonical.documents,lang,opts);
 assert.equal(b.split(x.marker).length,2);assert.equal(a,b.replace(x.marker,''));
 count++;
}
console.log(count);
"""
def hydration_replay(*,canonical,registry,institutions,homes,immutable_reader):
    require(all(digest(raw)==PINS["prior_public_hashes"][kind] for kind,raw in (("canonical",canonical),("registry",registry),("institutions",institutions))),"OUT01 exact hydration input differs")
    require(set(homes)==set(HOMES),"OUT01 hydration homes")
    serial={}
    for p,sides in homes.items():
        require(set(sides)=={"source","payload"},"OUT01 hydration source/payload")
        serial[p]={}
        for kind,pins,counts in (("source",SOURCE_PINS["web/"+p],(3,1,3)),("payload",SOURCE_PINS[PIN+p],(409,154,385))):
            a,b=sides[kind];asset(a,pins["before"],p);asset(b,pins["after"],p);compact_pair(a,b,counts)
            serial[p][kind]=[a.decode(),b.decode()]
    with tempfile.TemporaryDirectory(prefix="cannainsider-out01-hydration-") as directory:
        root=Path(directory)
        for k,path in HYDRATION_READER.items():
            pin=HYDRATION_PINS[k];raw=immutable_reader(path,PINS["prior_receipt"]["authorization_sha"],pin["git_blob"]);asset(raw,pin,path)
            out=root/k.removeprefix("hydration-fixture/");out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
        script=root/"verify.mjs";script.write_text(HYDRATION_JS)
        data={"canonical":json.loads(canonical),"registry":json.loads(registry),"institutions":json.loads(institutions),"homes":serial,"marker":MARKER.decode()}
        result=subprocess.run(["node",str(script)],input=json.dumps(data,ensure_ascii=False).encode(),capture_output=True,timeout=60,check=True)
        require(result.stdout==b"4\n","OUT01 actual renderer hydration did not pass all four")
    return 4

# Direct A06 protected production run, authenticated receipt, provider artifact identity,
# and actual successful production/final-readback jobs. Its checkout was github.sha.
PRIOR_BUILDER_SHA='3dc41e653d3c33432d2c5e0eddb3687f109b8803'
PRIOR_PRODUCER_ARTIFACTS={
    'cannainsider-production-receipt':(17865677778,'sha256:13fab24ba04a4fd061f4f65cbe1f0e4b1c7803d82bc166d224c07c81135f3c0b'),
    'cannainsider-public-mirror-manifest':(17866235832,'sha256:c1b46a8f7f2dabb3936fbb2c22b6c6c15352ca062b14c342e83cf8ee0aceecca'),
}
PRIOR_PRODUCER_JOBS={
    'production':(160236254737,('Activate prepared version and verify production, or roll back','Persist final production receipt')),
    'final-readback':(160237767929,('Confirm exact receipt still matches both production hosts',)),
}
def verify_prior_builder(receipt,run,jobs,artifacts,*,authenticated_run):
    require(receipt==PINS['prior_receipt'] and authenticated_run==PINS['prior_run'] and type(authenticated_run) is int,"OUT01 prior direct receipt differs")
    require(run.get('id')==authenticated_run and run.get('head_sha')==receipt['authorization_sha']==PRIOR_BUILDER_SHA
            and run.get('run_attempt')==1 and run.get('head_branch')=='main' and run.get('event')=='push'
            and run.get('path')=='.github/workflows/cannainsider-publish.yml' and run.get('status')=='completed' and run.get('conclusion')=='success'
            and all(run.get(k,{}).get('full_name')=='dusandvorak-byte/ai-advocate-evidence-lab' for k in ('repository','head_repository')),"OUT01 exact prior producer run differs")
    for name,(ident,steps) in PRIOR_PRODUCER_JOBS.items():
        rows=[j for j in jobs if j.get('name')==name];require(len(rows)==1 and rows[0].get('id')==ident and rows[0].get('conclusion')=='success',"OUT01 prior actual producer job differs")
        for step in steps:require(sum(x.get('name')==step and x.get('conclusion')=='success' for x in rows[0].get('steps',[]))==1,"OUT01 prior actual producer step differs")
    for name,(ident,sha) in PRIOR_PRODUCER_ARTIFACTS.items():
        rows=[a for a in artifacts if a.get('name')==name];require(len(rows)==1 and rows[0].get('id')==ident and rows[0].get('digest')==sha and rows[0].get('expired') is False
            and rows[0].get('workflow_run',{}).get('id')==authenticated_run and rows[0].get('workflow_run',{}).get('head_sha')==PRIOR_BUILDER_SHA,"OUT01 prior authenticated producer artifact differs")
    return PRIOR_BUILDER_SHA
def authenticate_prior_builder(sync,evidence,receipt):
    require(evidence.run_id==PINS['prior_run'] and sync.reuse_checked_receipt(evidence.run_id,evidence)==receipt,"OUT01 direct prior receipt reuse differs")
    run=sync.run_checked(evidence.run_id,sync.DIRECT_PUBLISH)
    jobs=sync.api('actions/runs/'+str(evidence.run_id)+'/jobs?per_page=100')
    artifacts=sync.api('actions/runs/'+str(evidence.run_id)+'/artifacts?per_page=100')
    require(jobs.get('total_count')==len(jobs.get('jobs',[]))<=100 and artifacts.get('total_count')==len(artifacts.get('artifacts',[]))<=100,"OUT01 prior producer enumeration incomplete")
    verify_prior_builder(receipt,run,jobs['jobs'],artifacts['artifacts'],authenticated_run=evidence.run_id)
    # Return exact provider objects within phase only; never serialize as an owner approval.
    return run,jobs['jobs'],artifacts['artifacts']
def rebuild_prior(*,intent,receipt,receipt_bytes,authenticated_run,producer,prior_manifest,old_overlay,guard,active,latest,details,rebuild,verify_provider):
    """Call only from existing protected web-only prepare before any POST.
    Inputs are the authenticated prior receipt/manifest and exact prior retained
    overlay returned by existing retain_overlay_from_verified_receipt.
    Rebuild callback must be existing build_original_worker with immutable prior
    builder, not new generator or restored assets checkout.
    """
    require_protected_bound()
    receipt_anchor(intent,receipt,receipt_bytes,authenticated_run=authenticated_run)
    builder=verify_prior_builder(receipt,*producer,authenticated_run=authenticated_run)
    anchor=receipt["runtime_version"];expected=receipt["runtime_module_sha256"]
    require(type(prior_manifest) is bytes and digest(prior_manifest)==receipt["manifest_sha256"] and type(old_overlay) is bytes and old_overlay,"OUT01 prior manifest/overlay differs")
    guard();require(active()==latest()==anchor,"OUT01 prior not sole active/latest")
    old_details=details(anchor)
    bundle=rebuild(builder,prior_manifest,old_overlay)
    require(type(bundle) is bytes and digest(bundle)==expected,"OUT01 immutable prior Worker rebuild differs")
    verify_provider(old_details,anchor,expected,expected_bundle=bundle)
    guard();require(active()==latest()==anchor,"OUT01 prior moved during rebuild")
    return expected
