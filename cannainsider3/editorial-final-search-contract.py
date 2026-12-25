"""One reviewed 19-to-20 retained successor. No I/O except protected callback reads.
No external authority, write, arbitrary path or metadata delta is accepted."""
import hashlib,re,json
SCHEMA="retained-editorial-final-search-v1"
PATH="site-search.js"
PIN=".release/cannainsider-web-source/"
INTENT=".release/cannainsider-web-successor.json"
BASE_A11="02a259c54c8a6e4c5fdf748cc6e03a2d43fb28e3"
RECEIPT_RUN=51694040563
RECEIPT_SHA="127e089fb3bb7dbb210967e9e3f10898c4954775d31a23fd4aab9804c4fdfbd4"
VERSION="b1ad35fe-6b99-490b-a155-97a5d026af1b"
REVISION="8e8c7e4a38e73673e080b8f3de4013a3761595af"
WORKER_SHA="c2d78381895d6b5a6a5e15822dd1d2578bffc41566aba81fc0168c33090788fb"
WRAPPER_SHA="3889fcbacf1db257d4a56ed13c83f5ed3819e01e91bf17fb72c18fbc36f4fc39"
SOURCE_PINS={'.release/cannainsider-web-source/en.html': {'after_git_blob': '50fee3bc4140d1bd43d76ffe8c9b920b48c37add',
                                              'after_sha256': '73c138ca84a498f075ff1470d5f9352f028a34372c3f5cec32346d968d16a657',
                                              'after_size': 840894,
                                              'before_git_blob': 'ae1b2e5a52a92a57543815cbe8b2325b790ad33b',
                                              'before_sha256': '918dcaf261e8d0d369efc8d9407ff8368a0a6466be9f3f415652d7d1f957475e',
                                              'before_size': 847826},
 '.release/cannainsider-web-source/explorer/app.mjs': {'after_git_blob': '20cec54a29fc0e014c0b1c85783ebf8b59fa6878',
                                                       'after_sha256': 'fb5f72bfe2e98477d82cda802e28764a771c653c90458cb2a062ced4468700d7',
                                                       'after_size': 67264,
                                                       'before_git_blob': '1910c108944a0c64d8eb35ac74df856709f4dbbc',
                                                       'before_sha256': 'c4a7ed24f78466dab8dc643cd4ab48b77b41fa651122cde25e3d453937db2e95',
                                                       'before_size': 66796},
 '.release/cannainsider-web-source/explorer/index.html': {'after_git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                                                          'after_sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                                                          'after_size': 21964,
                                                          'before_git_blob': '92667fb27bf701faa6eeb2c60536d6ec56b36935',
                                                          'before_sha256': '4fdba49e41536c3909c0a1c5866ac503086dfa334040262e428ebf26950fab3a',
                                                          'before_size': 21970},
 '.release/cannainsider-web-source/explorer/registry.mjs': {'after_git_blob': 'b401ec59513cf7b0062c7bbd265793c9c0d62ab4',
                                                            'after_sha256': '5c375ec73e2535bc645b321db5da06358cb30aa391c47fb2ed466421bc95df22',
                                                            'after_size': 20880,
                                                            'before_git_blob': '376ed25722fb28bbca32c2220e29ed79bb9738b9',
                                                            'before_sha256': '385d27d24b6e445f7df4c52aad1a7ed1ccd1021158ebc8109e128f041a75fc05',
                                                            'before_size': 16717},
 '.release/cannainsider-web-source/explorer/thematic.mjs': {'after_git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                                                            'after_sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                                                            'after_size': 82904,
                                                            'before_git_blob': '5052ef8041b8945de3bf308626a2790d4872aff5',
                                                            'before_sha256': '41a6c1e5797c46db1ec58f55b749756f625993915aa03a54bcf125ab4506fc03',
                                                            'before_size': 77469},
 '.release/cannainsider-web-source/index.html': {'after_git_blob': 'b5fda6772fcc485bbbd19b441d073f9eaac8d9a0',
                                                 'after_sha256': 'df592fd9b59396eee2603695b80ee2d164168c474f419e83556478edbd7c5bd7',
                                                 'after_size': 753943,
                                                 'before_git_blob': 'ec1591476d0dd890d6ae4f24116be3805c7af5c4',
                                                 'before_sha256': '0b20b04d13679a7d2484c7ef4e218f203927cd097d0816f4a456e56cdc85b7c3',
                                                 'before_size': 760919},
 '.release/cannainsider-web-source/news/index.html': {'after_git_blob': 'e50057adea8a5b500c946a8ccf368353a7cf5668',
                                                      'after_sha256': '425fe920c968a96ed1c9f10f8f840dd3b21565dd62cdcf2edcc057a1b5f6eada',
                                                      'after_size': 26607,
                                                      'before_git_blob': '020886c62d2e400210b4645b5cdb3d6c423129f9',
                                                      'before_sha256': '45bebd49fd1c0a46ca2c476577d6fc3b8678dc7a14a9ecd3fdb43fd416838239',
                                                      'before_size': 26390},
 '.release/cannainsider-web-source/site-search.js': {'after_git_blob': '8a0c906162c4355f4403685a92fb4c70eac4fbb2',
                                                     'after_sha256': '57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9',
                                                     'after_size': 3959,
                                                     'before_git_blob': None,
                                                     'before_sha256': None,
                                                     'before_size': None},
 '.release/cannainsider-web-source/zpravy/index.html': {'after_git_blob': '4aadb459c8ad58801e0477af5f272b652249c6e1',
                                                        'after_sha256': '175b105c21c4d7ef2ca279560a2000456a8fb88e06f2b34e932eebc224ad67e0',
                                                        'after_size': 26971,
                                                        'before_git_blob': '948326a8dbe7f4c5d9091016626242a57a005094',
                                                        'before_sha256': '6a457234b8ce44f40b3d91b8a358fc9c5d896bde55742d5e693715aeecccb850',
                                                        'before_size': 26971},
 'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs': {'after_git_blob': '0cddb33edaf6728fab3e77b7c08016ab402020d9',
                                                                  'after_sha256': '2185c0c43b4481b057d1815b92b7f34ce321dee04c402078862b458d0dc48ece',
                                                                  'after_size': 82543,
                                                                  'before_git_blob': 'af6c13863bce89169bf1812f153c20fb64fb3f92',
                                                                  'before_sha256': '97f2185961f89da815b771ae12e26231ec62b0daafe80a2d75d0869234f7d03c',
                                                                  'before_size': 81964},
 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs': {'after_git_blob': 'b6eb8288d9ca615b15aa1198a8c80a2a6c5a17e6',
                                                                       'after_sha256': '03ac03a8917b109bbd5d5fc7051ecba2b4154a9ba504c7e95b86e73479b4e674',
                                                                       'after_size': 28894,
                                                                       'before_git_blob': '2da60f6a45a2d7c4deff4a7cadfe8ddb0120be3c',
                                                                       'before_sha256': 'ced2c6774a086bdf6e7e7f51d0b259c282be6d6c99c22d46ed0877d42c25755c',
                                                                       'before_size': 23803},
 'ops/release-pipeline/r8.1-authored/site-search.js': {'after_git_blob': '219539d329539dbee52a900e74a366f5ad474a6b',
                                                       'after_sha256': '9f9af08ff5b8ff3bd1ee9344b7f7cd3ade57e0f1b360f6ed708e44a04683fbfc',
                                                       'after_size': 5164,
                                                       'before_git_blob': None,
                                                       'before_sha256': None,
                                                       'before_size': None},
 'ops/release-pipeline/r8.1-authored/thematic.r81-04.mjs': {'after_git_blob': '2ef173d59c02f9c08354dd71e9756f2248b56602',
                                                            'after_sha256': '361e80b1fe1c32c9dad3929627baf97debca66ac57704ef4a1178b09294e2954',
                                                            'after_size': 98443,
                                                            'before_git_blob': '5df6df16adb0908e50188735560500d2b579b6ea',
                                                            'before_sha256': '19c64ea0d739adabacdaff2f2edee88ec8ae020ab144a6b1b25f6cda5bab18ff',
                                                            'before_size': 92441},
 'test/spisovna-thematic.test.mjs': {'after_git_blob': 'e00e92468816e1ee19764d525bb19ecbd2fb199b',
                                     'after_sha256': '846699c6e6290c366da5614d5afaacad7c0387dda7c9686810b6317b0f91bf01',
                                     'after_size': 73967,
                                     'before_git_blob': 'b141ae96ac22d5f4e21a48e0d0f5f1cb25e7f310',
                                     'before_sha256': 'a46f90333e11b5cd09c6dad350d7fb062dd836e31edf821ca23c57aa2ba36669',
                                     'before_size': 64255},
 'web/en.html': {'after_git_blob': 'a6748b94e9387883e4357a6e5c35d6ea8afce8fa',
                 'after_sha256': '06e1bb6a306ba578449a9cf07d6f49f52e00d47f9dd103860ba10f55c859bf5e',
                 'after_size': 83512,
                 'before_git_blob': 'b548f96fa44948300bd02d796cc8f12092c33055',
                 'before_sha256': 'f45a52d17b2b2c25279e90655e6254f3fe2ac36f5ef60bb06f8e40b540cd5410',
                 'before_size': 83532},
 'web/explorer/app.mjs': {'after_git_blob': '20cec54a29fc0e014c0b1c85783ebf8b59fa6878',
                          'after_sha256': 'fb5f72bfe2e98477d82cda802e28764a771c653c90458cb2a062ced4468700d7',
                          'after_size': 67264,
                          'before_git_blob': '1910c108944a0c64d8eb35ac74df856709f4dbbc',
                          'before_sha256': 'c4a7ed24f78466dab8dc643cd4ab48b77b41fa651122cde25e3d453937db2e95',
                          'before_size': 66796},
 'web/explorer/index.html': {'after_git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                             'after_sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                             'after_size': 21964,
                             'before_git_blob': '92667fb27bf701faa6eeb2c60536d6ec56b36935',
                             'before_sha256': '4fdba49e41536c3909c0a1c5866ac503086dfa334040262e428ebf26950fab3a',
                             'before_size': 21970},
 'web/explorer/registry.mjs': {'after_git_blob': 'b401ec59513cf7b0062c7bbd265793c9c0d62ab4',
                               'after_sha256': '5c375ec73e2535bc645b321db5da06358cb30aa391c47fb2ed466421bc95df22',
                               'after_size': 20880,
                               'before_git_blob': '376ed25722fb28bbca32c2220e29ed79bb9738b9',
                               'before_sha256': '385d27d24b6e445f7df4c52aad1a7ed1ccd1021158ebc8109e128f041a75fc05',
                               'before_size': 16717},
 'web/explorer/thematic.mjs': {'after_git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                               'after_sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                               'after_size': 82904,
                               'before_git_blob': '5052ef8041b8945de3bf308626a2790d4872aff5',
                               'before_sha256': '41a6c1e5797c46db1ec58f55b749756f625993915aa03a54bcf125ab4506fc03',
                               'before_size': 77469},
 'web/index.html': {'after_git_blob': 'b76dd9363a88dd8b6e4b17c57b8a8cfc470f277c',
                    'after_sha256': 'e4eff50d42ec7e9ce5d9531543e5ea2d2477d85b6ddf50d95ea868b71f3eb58c',
                    'after_size': 96624,
                    'before_git_blob': '0d7b787d2cc59131232c3333e2952211564db980',
                    'before_sha256': '9c4882be89bc9ed84c38f7947f6df28b5d4924ced4852561a6b58fede8a8626c',
                    'before_size': 96652},
 'web/news/index.html': {'after_git_blob': '6b9b8e3972da82e35bcb83b501c669c5019b6526',
                         'after_sha256': 'da52a6e5db64cdea3f7b12d0c1565202d1197c1e4ea86a8dea48494ced4eb8da',
                         'after_size': 26572,
                         'before_git_blob': '4297156d94d8019fe5533cbde4298b66df812dd8',
                         'before_sha256': 'b59a65a19af4e734d8d222fac17d5a8c2b3550aec68dfb93e0629d3bd480af35',
                         'before_size': 25896},
 'web/site-search.js': {'after_git_blob': '8a0c906162c4355f4403685a92fb4c70eac4fbb2',
                        'after_sha256': '57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9',
                        'after_size': 3959,
                        'before_git_blob': 'a85208d2b5c81518977688404c89cf6ba9120914',
                        'before_sha256': 'a1b5c56e531bd93e9a85de5849e30e4908e40c405436e00c9cf457a6fd380394',
                        'before_size': 4278},
 'web/zpravy/index.html': {'after_git_blob': '400f2d57a68ffa9c05f8862ecf1620eaa9f2ce94',
                           'after_sha256': '373dcd544697b28f4cecdd914c0c890d44fb008e64a41c0490f8a7fa486a7e50',
                           'after_size': 26935,
                           'before_git_blob': '1238149e6718ee23fcf26ee6458fc0c5447f3529',
                           'before_sha256': '8328671dbc04c82a9b1e14fb4e3288ccf10ad9a37e3f97e234e55f1dd14deb0b',
                           'before_size': 26447}}
RUNTIME_PINS={'global-scroll.mjs': {'after_git_blob': 'a047fdb5c9578d789509d903c92ae4a876c8fcd4',
                       'after_sha256': 'ebf3c6071d46858106815773bd4942448aef4a109728a7e425cc3a28fec6cf27',
                       'after_size': 9780,
                       'before_git_blob': 'c71068ece1e8e1591a0a550a182d81025eed09ff',
                       'before_sha256': '1cf2ef881d29fd99be48caab168b762655b8d83ec0182f447ab22d23b57260bf',
                       'before_size': 7609},
 'global-scroll.test.mjs': {'after_git_blob': '0c5d252e17de550f4c383919156f82404e46ae35',
                            'after_sha256': '30405457e08c8fec91921a22b76aaa151861bb800ae066d64bb891f17ca941ac',
                            'after_size': 6056,
                            'before_git_blob': 'f496aa468718a210706e5453a41443fd69b49577',
                            'before_sha256': '9b33148815e9b930fabd5b532c7e74c17ed7db76bfcc57c91e1383bb15872d03',
                            'before_size': 4361},
 'runtime-godot.mjs': {'after_git_blob': '58618e955f51b89cfe40fa350a5805f3f815d40a',
                       'after_sha256': 'c29f729fd157d97e9691c2131b98766bdaf95d44d0104e4fdd844bdb3e1ad4a8',
                       'after_size': 22330,
                       'before_git_blob': '2b7d0967da36fcdd0d6ccdcfc627bbf6a4058552',
                       'before_sha256': 'eef3fdfc489ccaef2d93dbac7128bfb2979a2a32c75ea9d9ab550d2fbbfd7c76',
                       'before_size': 22392},
 'runtime-thematic.test.mjs': {'after_git_blob': 'b98140129424234f8011b0e10d1b69529d8a80dc',
                               'after_sha256': '156b9fc65ed3a25e3b123fc9a588802de68730a25f8540c9163777b9e5255cb5',
                               'after_size': 16254,
                               'before_git_blob': 'd180ee7bcdf969ee684c83ba41677458eed48a5f',
                               'before_sha256': 'f522aec86916a1b4614b90faa907f11b1b6e629f135598b6654542b437c12e58',
                               'before_size': 15039}}
PRIOR={'assets/editorial/charta-77-redakcni-ilustrace.webp': {'git_blob': 'ddb948886dbf2c65b22daf2f774206dc471de3bd',
                                                        'sha256': '5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa',
                                                        'size': 527204},
 'auto-translate.js': {'git_blob': 'd916850116e6b810db511539c09e9d035a5a10ff',
                       'sha256': '9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd',
                       'size': 2812},
 'data/institutions.json': {'git_blob': '5155b496c3c220fef7055231ff0ee1fe998505d6',
                            'sha256': '041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',
                            'size': 13899},
 'en.html': {'git_blob': 'ae1b2e5a52a92a57543815cbe8b2325b790ad33b',
             'sha256': '918dcaf261e8d0d369efc8d9407ff8368a0a6466be9f3f415652d7d1f957475e',
             'size': 847826},
 'explorer/app.mjs': {'git_blob': '1910c108944a0c64d8eb35ac74df856709f4dbbc',
                      'sha256': 'c4a7ed24f78466dab8dc643cd4ab48b77b41fa651122cde25e3d453937db2e95',
                      'size': 66796},
 'explorer/case-cards.mjs': {'git_blob': 'ab90c8aa3932699945f0c13578ea73d56498eb4e',
                             'sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                             'size': 4783},
 'explorer/curated-labels.mjs': {'git_blob': 'bb7b700b715ca270de475795140949129cd458e9',
                                 'sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                 'size': 3988},
 'explorer/document-evidence.mjs': {'git_blob': '3631b97d389d7afbda1ccce0abae835bf0af7ae8',
                                    'sha256': '1fa4c0657846caa178f0692b06717d41c53312a7c8e96bc70e9729c97d64f494',
                                    'size': 8267},
 'explorer/index.html': {'git_blob': '92667fb27bf701faa6eeb2c60536d6ec56b36935',
                         'sha256': '4fdba49e41536c3909c0a1c5866ac503086dfa334040262e428ebf26950fab3a',
                         'size': 21970},
 'explorer/registry.mjs': {'git_blob': '376ed25722fb28bbca32c2220e29ed79bb9738b9',
                           'sha256': '385d27d24b6e445f7df4c52aad1a7ed1ccd1021158ebc8109e128f041a75fc05',
                           'size': 16717},
 'explorer/spisovna.css': {'git_blob': '185c12ba0c0507434b07bf59e24998a79d77889d',
                           'sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                           'size': 23447},
 'explorer/thematic.mjs': {'git_blob': '5052ef8041b8945de3bf308626a2790d4872aff5',
                           'sha256': '41a6c1e5797c46db1ec58f55b749756f625993915aa03a54bcf125ab4506fc03',
                           'size': 77469},
 'home-layout.css': {'git_blob': 'fcb8a6fbdb91253b90ccade765f7bf528e795a9b',
                     'sha256': '5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74',
                     'size': 30206},
 'index.html': {'git_blob': 'ec1591476d0dd890d6ae4f24116be3805c7af5c4',
                'sha256': '0b20b04d13679a7d2484c7ef4e218f203927cd097d0816f4a456e56cdc85b7c3',
                'size': 760919},
 'live-dockets.js': {'git_blob': 'fc08959488917afcaf98c26b90eeafefcef753cd',
                     'sha256': '7cadcb88d297c626af90c75b4e0930bb5347bb05f25dce5030a774638a71fd4f',
                     'size': 17858},
 'news/15122026-014.html': {'git_blob': '540a038a1b0871354f250d115537723caa1eda6c',
                            'sha256': '0c74d33d5704a798b1c9854df36b82bdfb9de89e5997f1e5a79a0a9541b4148c',
                            'size': 79019},
 'news/index.html': {'git_blob': '020886c62d2e400210b4645b5cdb3d6c423129f9',
                     'sha256': '45bebd49fd1c0a46ca2c476577d6fc3b8678dc7a14a9ecd3fdb43fd416838239',
                     'size': 26390},
 'zpravy/15122026-014.html': {'git_blob': '9cf7fe7ebc041b3673a285e6f0460996da665a0d',
                              'sha256': 'b1e84e109fbf2da48a1423a6821c5850325f0b5d34b2569e88258949b4a15027',
                              'size': 76396},
 'zpravy/index.html': {'git_blob': '948326a8dbe7f4c5d9091016626242a57a005094',
                       'sha256': '6a457234b8ce44f40b3d91b8a358fc9c5d896bde55742d5e693715aeecccb850',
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
COMPACTION={'payload/en.html': {'after_bytes': 840894,
                     'after_sha256': '73c138ca84a498f075ff1470d5f9352f028a34372c3f5cec32346d968d16a657',
                     'before_bytes': 847826,
                     'before_sha256': '918dcaf261e8d0d369efc8d9407ff8368a0a6466be9f3f415652d7d1f957475e',
                     'counts': {'anchor_target_rel': 919,
                                'p:latest-record-dates': 201,
                                'p:latest-record-reference': 409,
                                'small:slalom-role': 104,
                                'span:latest-record-pending': 24,
                                'span:state-love-empty': 322,
                                'span:state-love-related': 88,
                                'time_datetime': 480},
                     'saved': 6932},
 'payload/index.html': {'after_bytes': 753943,
                        'after_sha256': 'df592fd9b59396eee2603695b80ee2d164168c474f419e83556478edbd7c5bd7',
                        'before_bytes': 760919,
                        'before_sha256': '0b20b04d13679a7d2484c7ef4e218f203927cd097d0816f4a456e56cdc85b7c3',
                        'counts': {'anchor_target_rel': 930,
                                   'p:latest-record-dates': 201,
                                   'p:latest-record-reference': 409,
                                   'small:slalom-role': 104,
                                   'span:latest-record-pending': 24,
                                   'span:state-love-empty': 322,
                                   'span:state-love-related': 88,
                                   'time_datetime': 480},
                        'saved': 6976},
 'source/en.html': {'after_bytes': 83512,
                    'after_sha256': '06e1bb6a306ba578449a9cf07d6f49f52e00d47f9dd103860ba10f55c859bf5e',
                    'before_bytes': 83532,
                    'before_sha256': 'f45a52d17b2b2c25279e90655e6254f3fe2ac36f5ef60bb06f8e40b540cd5410',
                    'counts': {'anchor_target_rel': 3,
                               'p:latest-record-dates': 0,
                               'p:latest-record-reference': 3,
                               'small:slalom-role': 0,
                               'span:latest-record-pending': 0,
                               'span:state-love-empty': 0,
                               'span:state-love-related': 0,
                               'time_datetime': 1},
                    'saved': 20},
 'source/index.html': {'after_bytes': 96624,
                       'after_sha256': 'e4eff50d42ec7e9ce5d9531543e5ea2d2477d85b6ddf50d95ea868b71f3eb58c',
                       'before_bytes': 96652,
                       'before_sha256': '9c4882be89bc9ed84c38f7947f6df28b5d4924ced4852561a6b58fede8a8626c',
                       'counts': {'anchor_target_rel': 5,
                                  'p:latest-record-dates': 0,
                                  'p:latest-record-reference': 3,
                                  'small:slalom-role': 0,
                                  'span:latest-record-pending': 0,
                                  'span:state-love-empty': 0,
                                  'span:state-love-related': 0,
                                  'time_datetime': 1},
                       'saved': 28}}
PAIR=re.compile(rb'(<a\b[^<>]*?) target="_blank" rel="noopener"([^<>]*>)')
TIME=re.compile(rb'(<time datetime=)"(\d{4}-\d{2}-\d{2})"(>)')
CLASSES=(('p','latest-record-reference'),('p','latest-record-dates'),('span','latest-record-pending'),('span','state-love-empty'),('span','state-love-related'),('small','slalom-role'))
RULES=[('anchor_target_rel',PAIR,rb'\1 target=_blank rel=noopener\2', re.compile(rb'(<a\b[^<>]*?) target=_blank rel=noopener([^<>]*>)'),rb'\1 target="_blank" rel="noopener"\2'),('time_datetime',TIME,rb'\1\2\3',re.compile(rb'(<time datetime=)(\d{4}-\d{2}-\d{2})(>)'),rb'\1"\2"\3')]
for tag,cls in CLASSES:
    a=('<'+tag+' class=').encode(); v=cls.encode(); end=rb'(?=[ >])'
    RULES.append((tag+':'+cls,re.compile(re.escape(a)+b'"'+re.escape(v)+b'"'+end),a+v,re.compile(re.escape(a)+re.escape(v)+end),a+b'"'+v+b'"'))
def digest(b):return hashlib.sha256(b).hexdigest()
def compact(raw):
    final=raw; counts={}
    for key,pattern,repl,rev,old in RULES:
        if rev.search(final):raise ValueError('Compaction predecessor already unquoted '+key)
        final,n=pattern.subn(repl,final);counts[key]=n
    restore=final
    for key,p,repl,rev,old in reversed(RULES):restore,n=rev.subn(old,restore);require(n==counts[key],"irreversible compaction count")
    require(restore==raw,"irreversible compaction bytes")
    require(len(raw)-len(final)==4*counts['anchor_target_rel']+2*sum(v for k,v in counts.items() if k!='anchor_target_rel'),"compaction delta differs")
    return final,counts

def require(ok,message):
    if not ok:raise ValueError(message)
def git_blob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def pinned(raw,kind,row,where):
    if row[kind+"_sha256"] is None:
        require(raw is None,"prior path unexpectedly present "+where);return
    require(type(raw) is bytes and digest(raw)==row[kind+"_sha256"] and git_blob(raw)==row[kind+"_git_blob"] and len(raw)==row[kind+"_size"],"exact reviewed bytes differ "+where)
def asset(raw,row,where):
    require(type(raw) is bytes and digest(raw)==row["sha256"] and git_blob(raw)==row["git_blob"] and len(raw)==row["size"],"asset bytes differ "+where)
def compact_exact(before,after,variant,path):
    proof=COMPACTION[variant+"/"+path];changed,counts=compact(before)
    require(changed==after and counts==proof['counts'] and len(before)-len(after)==proof['saved'],"exact reversible home compaction differs "+variant+"/"+path)
HTML19_MODE="html_metadata_apply"
A11_MODE="a11_combined_metadata_v1"
HTML19_CANONICAL="bb0a6cb5a2385b50efc87a94a0035e7dbe8b0caad324ff4278748f7d1e52055e"
A11_CANONICAL="bfa4bb85170147874e6ad47a1df178cbe854a9f11058903d511e60d4bfd6129e"
REGISTRY="386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed"
SLALOM="20ef01d9e3a4065e4c1b9e39012b858952e713f4e98a6503a8d37c9dd451ce23"
INSTITUTIONS="041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65"
MANIFEST="6c21bf952ee0debd3fe12d3057e03806ecafe3562e882bcb2a6481f3eff5161d"
A11_SNAPSHOT="adcc5cae16c639813bd58b965fbcace2d15a8619cbc2d36146ed2f40db4b1ac7"
A11_CODE="0cc6a6b56df70d70a0f21c39a02911bedf6917fd"
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
HEX=re.compile(r"[a-f0-9]{64}\Z")
COMMIT=re.compile(r"[a-f0-9]{40}\Z")
def match(pattern,value):return isinstance(value,str) and bool(pattern.fullmatch(value))
def positive(value):return type(value) is int and value>0
def intent_check(intent,before=None):
    fields={'schema','base_sha','prior_receipt_run','prior_receipt_sha256','prior_worker_version','prior_release_sha'}
    require(type(intent) is dict and intent.get('schema')==SCHEMA and match(COMMIT,intent.get('base_sha')) and (before is None or before==intent['base_sha']) and intent.get('prior_worker_version')==VERSION,"exact final search intent differs")
    if set(intent)==fields:
        require(intent['prior_receipt_run']==RECEIPT_RUN and type(intent['prior_receipt_run']) is int and intent['prior_receipt_sha256']==RECEIPT_SHA and intent['prior_release_sha']==REVISION,"exact final search #523 intent differs")
    else:
        require(set(intent)==fields|{'prior_receipt_mode'} and intent['prior_receipt_mode']==HTML19_MODE and positive(intent['prior_receipt_run']) and intent['prior_receipt_run']!=RECEIPT_RUN and match(HEX,intent['prior_receipt_sha256']) and intent['prior_receipt_sha256']!=RECEIPT_SHA and match(COMMIT,intent['prior_release_sha']) and intent['prior_release_sha']!=REVISION,"exact typed HTML19 successor intent differs")
    return intent

def receipt_anchor(intent,receipt,receipt_bytes,*,authenticated_run):
    """Called only after the existing Publisher receipt_for(authenticated_run,evidence=True).
    It does not replace producer/owner authorization verification; both protected
    callers fetch that exact evidence themselves, never accept a proof from a user."""
    intent_check(intent);require(authenticated_run==intent['prior_receipt_run'] and type(authenticated_run) is int and digest(receipt_bytes)==intent['prior_receipt_sha256'] and json.loads(receipt_bytes)==receipt,"final search exact preceding receipt bytes/run differs")
    mode=intent.get('prior_receipt_mode',A11_MODE)
    common={'status':'live_readback_verified','mode':mode,'runtime_version':VERSION,'runtime_revision':intent['prior_release_sha'],'target_sha':intent['prior_release_sha'],'runtime_module_sha256':WORKER_SHA,'manifest_sha256':MANIFEST,'code_commit':A11_CODE,'registry_sha256':REGISTRY,'slalom_sha256':SLALOM}
    require(all(receipt.get(k)==v for k,v in common.items()) and (receipt.get('editorial_overlay') or {}).get('files')==PRIOR,"final search exact preceding receipt identity differs")
    if mode==A11_MODE:
        require(receipt.get('canonical_sha256')==A11_CANONICAL and receipt.get('runtime_snapshot_sha256')==A11_SNAPSHOT,"final search #523 exact snapshot differs")
    else:
        counts={'changed_metadata_records':19,'changed_documents':0,'downloaded_pdfs':0,'verified_existing_html_gets':38,'r2_writes':0,'worker_writes':0,'pdf_writes':0}
        require(receipt.get('baseline_sha')==REVISION and receipt.get('canonical_sha256')==HTML19_CANONICAL and match(HEX,receipt.get('runtime_snapshot_sha256')) and receipt['runtime_snapshot_sha256']!=A11_SNAPSHOT and all(type(receipt.get(k)) is int and receipt[k]==v for k,v in counts.items()) and receipt.get('hosts')==[{'host':h,'registry_count':498,'verified_documents':0} for h in HOSTS] and type(receipt.get('idempotent_noop')) is bool and match(COMMIT,receipt.get('authorization_sha')) and match(COMMIT,receipt.get('source_sha')) and match(HEX,receipt.get('capsule_sha256')) and positive(receipt.get('protected_review_run')) and receipt['protected_review_run']!=authenticated_run and match(HEX,receipt.get('protected_review_sha256')),"final search typed HTML19 exact target/counts differ")
    return {'prior_receipt_sha256':intent['prior_receipt_sha256'],'prior_receipt_mode':mode,'prior_snapshot_sha256':receipt['runtime_snapshot_sha256'],'prior_public_hashes':{'canonical':receipt['canonical_sha256'],'registry':REGISTRY,'slalom':SLALOM,'institutions':INSTITUTIONS}}

PUBLIC_PATHS={'canonical':'/data/documents-2026.json','registry':'/api/registry','slalom':'/data/justice-slalom.json','institutions':'/data/institutions.json'}
def verify_public(anchor,host_bodies):
    require(set(host_bodies)==set(HOSTS),"final search exact two-host proof absent")
    for bodies in host_bodies.values():
        require(set(bodies)==set(PUBLIC_PATHS) and all(digest(bodies[k])==anchor['prior_public_hashes'][k] for k in PUBLIC_PATHS),"final search current public bytes differ from authenticated prior")
        require(len(json.loads(bodies['canonical'])['documents'])==len(json.loads(bodies['registry'])['documents'])==498,"final search exact 498 records differ")

def verify_release(anchor,release,intent):
    require(release=={'version':VERSION,'runtime_revision':intent['prior_release_sha'],'runtime_snapshot_sha256':anchor['prior_snapshot_sha256'],'scope':'d1-authoritative'},"final search current release is not exact authorized prior")

def verify_source(repo,before,after,intent,git,read_blob,verify_first_parent):
    intent_check(intent,before);verify_first_parent(repo,before,after)
    # The code-only merge precedes the source-only review. Do not treat caller-supplied path lists as authority.
    changed=git(repo,'diff','--name-only','--no-renames','-z',before,after).split(b'\0')[:-1]
    require(len(changed)==len(SOURCE_PINS)+1 and set(changed)=={p.encode() for p in (*SOURCE_PINS,INTENT)},"final search unapproved source path")
    for path,row in SOURCE_PINS.items():
        old=read_blob(repo,before,path,optional=True);new=read_blob(repo,after,path)
        pinned(old,'before',row,path);pinned(new,'after',row,path)
        if path in ('web/index.html','web/en.html',PIN+'index.html',PIN+'en.html'):
            compact_exact(old,new,'payload' if path.startswith(PIN) else 'source',path.split('/')[-1])
    for p,row in PRIOR.items():asset(read_blob(repo,before,PIN+p),row,p)
    for p,row in TARGET.items():asset(read_blob(repo,after,PIN+p),row,p)
    wrapper="cannainsider3/site-search-assets.mjs"
    raw=read_blob(repo,before,wrapper);require(digest(raw)==WRAPPER_SHA and raw==read_blob(repo,after,wrapper),"exact reviewed wrapper changed")
    for name,row in RUNTIME_PINS.items():
        leaf='cannainsider3/final-search-variants/'+(name.replace('.test.mjs','.test.source.mjs') if name.endswith('.test.mjs') else name)
        raw=read_blob(repo,before,leaf);pinned(raw,'after',row,leaf);require(raw==read_blob(repo,after,leaf),"runtime variant changed in source-only commit")
    return intent

def project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,*,authenticated_run):
    receipt_anchor(intent,prior_receipt,receipt_bytes,authenticated_run=authenticated_run)
    desc=prior_receipt.get('editorial_overlay') or {};require(desc.get('files')==PRIOR and set(paths)==set(TARGET),"final search requires exact 19-to-20 inventory")
    result={}
    for p in paths:
        new=read_pinned(p);asset(new,TARGET[p],p);source=read_source(p)
        if p==PATH:
            pinned(read_base_source(p),'before',SOURCE_PINS['web/'+p],p);pinned(source,'after',SOURCE_PINS['web/'+p],p);require(new==source,"new script source/pin differs");result[p]=new;continue
        old=read_prior(p);asset(old,PRIOR[p],p);require(old==immutable_reader(PIN+p,desc['payload_source_sha'],PRIOR[p]['git_blob']),"final search predecessor immutable blob differs "+p)
        if PIN+p in SOURCE_PINS:
            source_old=read_base_source(p);pinned(source_old,'before',SOURCE_PINS['web/'+p],p);pinned(source,'after',SOURCE_PINS['web/'+p],p)
            if p in ('index.html','en.html'):
                compact_exact(old,new,'payload',p);compact_exact(source_old,source,'source',p)
            elif source_old==old:require(source==new,"identical source/payload diverged "+p)
            # Independently reviewed archive variants have distinct exact pins and retain their distinct authored bytes.
            else:require(p in ('news/index.html','zpravy/index.html'),"unreviewed source/payload divergence "+p)
        else:require(new==old,"unrelated retained bytes changed "+p)
        result[p]=new
    text=sum(len(b) for p,b in result.items() if p not in ('assets/editorial/charta-77-redakcni-ilustrace.webp','data/institutions.json'))
    require(text==2092162 and text<=2*1024*1024,"exact final search text budget differs")
    return result

def exact_enrollment(previous,target):
    require(previous==PRIOR and set(target)==set(TARGET) and all(target[p]['sha256']==TARGET[p]['sha256'] and target[p]['size']==TARGET[p]['size'] for p in TARGET),"final search first enrollment differs")
