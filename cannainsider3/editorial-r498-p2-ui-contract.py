"""R498 P2 exact retained UI successor, read-only. No authority or provider mutation."""
import hashlib,html.parser,json,re,subprocess,tempfile
from pathlib import Path
SCHEMA="retained-editorial-r498-p2-ui-v1"
INTENT=".release/cannainsider-web-successor.json"
PIN=".release/cannainsider-web-source/"
PRIOR_RUN=51780785592
PRIOR_RECEIPT_SHA="7828e1f0ba99b9e1653e9515a50669609582a189b39808d2e7aef7d052d30655"
PRIOR_AUTH="494178f3b75ab0a90c41cafe8bce877bd7ba1c20"
PRIOR_SOURCE="ce488f5ffdc177327808f8847d992333e54a3a43"
PRIOR_VERSION="df1651f6-b9fd-4a7a-8772-b9d3429b5158"
PRIOR_RELEASE="d06aca0062670c8fe593d0126a955d18dc5ab8ce"
PRIOR_MODULE="95966f374c461744e2d0bb37a2a445cb8f03abc3358ce529144913881d0ad9fd"
PRIOR_MANIFEST="e97448173abfb3032120eebfadeb4f63918accf16f0ce43ed520f4570ae8a37e"
PRIOR_SNAPSHOT="b87bfeb90198c3fb29c817d1fb81a23dff1d085f671e2db6b208cc4e0a8f8089"
TARGET_CANONICAL="abcd603180b639ca01a66005e09d937fd9c57342ffaa30c59bf205954357e7c6"
TARGET_MANIFEST="4bf9df2baf81ff31a00c2a99dae298ba88052a6d4e287d7af8a8029bfe04440f"
HOSTS=("https://cannainsider.eu","https://www.cannainsider.eu")
PUBLIC_PATHS={"canonical":"/data/documents-2026.json","registry":"/api/registry","slalom":"/data/justice-slalom.json","institutions":"/data/institutions.json","release":"/api/release"}
PUBLIC_HASHES={"canonical":"093140dcc7a13f038ea4964eece89ba5434bdf082b1c78813f4b42e5e340b4af","registry":"386deb6340e3f0cab28f59656f6c722b69e8ad64ae14d9c30ff1a24bb75bbbed","slalom":"20ef01d9e3a4065e4c1b9e39012b858952e713f4e98a6503a8d37c9dd451ce23","institutions":"041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65","release":"2602fd314469f0a097959d3423fa33efb5b66a9e2fef2649ba4900c83877b23c"}
COMMIT=re.compile(r"[a-f0-9]{40}\Z");HEX=re.compile(r"[a-f0-9]{64}\Z")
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
TARGET={'assets/editorial/charta-77-redakcni-ilustrace.webp': {'git_blob': 'ddb948886dbf2c65b22daf2f774206dc471de3bd',
                                                        'sha256': '5a58ce8ed5ef306bce8dd45fa54d40b69f2f06e42d2eb7cfd89e8c266d7c39fa',
                                                        'size': 527204},
 'auto-translate.js': {'git_blob': 'd916850116e6b810db511539c09e9d035a5a10ff',
                       'sha256': '9ea7b29900b204275e1082964e953f29ad5d619c7cad51e46474b9e2c569ebbd',
                       'size': 2812},
 'data/institutions.json': {'git_blob': '5155b496c3c220fef7055231ff0ee1fe998505d6',
                            'sha256': '041b6bf4e68ee8126c7aa8dd765dd1aebcd62a5d2e72c7d5ef36ee18d5828d65',
                            'size': 13899},
 'en.html': {'git_blob': 'a4e61e0dd622895d15d9b111b06ee20c2088c29e',
             'sha256': 'a693c91aac5dc15599e2a96bc627dd4d4ee8b6a31ad756617d3a9636d4cdf3b2',
             'size': 839768},
 'explorer/app.mjs': {'git_blob': 'cd9ea559b3186be8f82847681b01283f5ad6a142',
                      'sha256': 'ac09e1f29b453d4da38bb08175561dde176b68f8db25f4596fd3c1f662cb70a2',
                      'size': 68295},
 'explorer/case-cards.mjs': {'git_blob': 'ab90c8aa3932699945f0c13578ea73d56498eb4e',
                             'sha256': '74b162df12fbd668d3deda4720eb10855f51b9e98e151e5a340c9fa5654a8f3f',
                             'size': 4783},
 'explorer/curated-labels.mjs': {'git_blob': 'bb7b700b715ca270de475795140949129cd458e9',
                                 'sha256': '5066ef340110a00e5de8c37f1040c3c8f837c44d2e154d6e38421e41c3fe815b',
                                 'size': 3988},
 'explorer/document-evidence.mjs': {'git_blob': '490078f719c0d46b0a2242a99de77490a8b3380f',
                                    'sha256': 'add87a014bb68d51593310cb405b2dd2ed1fb16e9ba71dae805328a75a3ebc0b',
                                    'size': 9615},
 'explorer/index.html': {'git_blob': '1b57d59b05090848a147e422165adf6ade460a84',
                         'sha256': '1cebb5e83733703e444a82e740c17af1b2f65b48b69f5aac889a57c3bc293543',
                         'size': 22494},
 'explorer/registry.mjs': {'git_blob': 'fcafeb559fa0f1ab89e13dd97d12d2cc8365d952',
                           'sha256': '97e413a65bbc35f9c3e3b2d184c89c371fc5c3583551160036918c631bcac299',
                           'size': 23092},
 'explorer/spisovna.css': {'git_blob': '185c12ba0c0507434b07bf59e24998a79d77889d',
                           'sha256': '0789fd6872bc08c6365c98bc28d6f68f334e36ae166a6ac7ca0f1e7cd2830029',
                           'size': 23447},
 'explorer/thematic.mjs': {'git_blob': '297a95c92c449c3e3c4e16b5f3d1d40483648c2b',
                           'sha256': 'eb2d05fb1ac19936e906584da2be50f7e6d1cd51f21b9dd66c40326b22bf113b',
                           'size': 82904},
 'home-layout.css': {'git_blob': 'fcb8a6fbdb91253b90ccade765f7bf528e795a9b',
                     'sha256': '5741450478cc1bc2961f1584e2d663a59df4b9725986abcc13c010fb8160ba74',
                     'size': 30206},
 'index.html': {'git_blob': 'efe5668ce12a67645d851fc272c5328519da0245',
                'sha256': '7c405ca33ad74d67e6aa634de1dcf3b91dc44d607d3cdd8a5abb1d250c9c6d44',
                'size': 752817},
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
SOURCE_PINS={'.release/cannainsider-web-source/en.html': {'after': {'git_blob': 'a4e61e0dd622895d15d9b111b06ee20c2088c29e',
                                                        'sha256': 'a693c91aac5dc15599e2a96bc627dd4d4ee8b6a31ad756617d3a9636d4cdf3b2',
                                                        'size': 839768},
                                              'before': {'git_blob': '50fee3bc4140d1bd43d76ffe8c9b920b48c37add',
                                                         'sha256': '73c138ca84a498f075ff1470d5f9352f028a34372c3f5cec32346d968d16a657',
                                                         'size': 840894}},
 '.release/cannainsider-web-source/explorer/app.mjs': {'after': {'git_blob': 'cd9ea559b3186be8f82847681b01283f5ad6a142',
                                                                 'sha256': 'ac09e1f29b453d4da38bb08175561dde176b68f8db25f4596fd3c1f662cb70a2',
                                                                 'size': 68295},
                                                       'before': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                                                                  'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                                                                  'size': 67817}},
 '.release/cannainsider-web-source/explorer/document-evidence.mjs': {'after': {'git_blob': '490078f719c0d46b0a2242a99de77490a8b3380f',
                                                                               'sha256': 'add87a014bb68d51593310cb405b2dd2ed1fb16e9ba71dae805328a75a3ebc0b',
                                                                               'size': 9615},
                                                                     'before': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                                                                'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                                                                'size': 8320}},
 '.release/cannainsider-web-source/explorer/index.html': {'after': {'git_blob': '1b57d59b05090848a147e422165adf6ade460a84',
                                                                    'sha256': '1cebb5e83733703e444a82e740c17af1b2f65b48b69f5aac889a57c3bc293543',
                                                                    'size': 22494},
                                                          'before': {'git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                                                                     'sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                                                                     'size': 21964}},
 '.release/cannainsider-web-source/explorer/registry.mjs': {'after': {'git_blob': 'fcafeb559fa0f1ab89e13dd97d12d2cc8365d952',
                                                                      'sha256': '97e413a65bbc35f9c3e3b2d184c89c371fc5c3583551160036918c631bcac299',
                                                                      'size': 23092},
                                                            'before': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                                                                       'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                                                                       'size': 22917}},
 '.release/cannainsider-web-source/index.html': {'after': {'git_blob': 'efe5668ce12a67645d851fc272c5328519da0245',
                                                           'sha256': '7c405ca33ad74d67e6aa634de1dcf3b91dc44d607d3cdd8a5abb1d250c9c6d44',
                                                           'size': 752817},
                                                 'before': {'git_blob': 'b5fda6772fcc485bbbd19b441d073f9eaac8d9a0',
                                                            'sha256': 'df592fd9b59396eee2603695b80ee2d164168c474f419e83556478edbd7c5bd7',
                                                            'size': 753943}},
 'ops/release-pipeline/r8.1-authored/app.classification-v1.mjs': {'after': {'git_blob': 'e144a561af19ba411f6be2ea160c2b990f869bd0',
                                                                            'sha256': '50216985fddb97c469f2d992208ce3a013ce29fa35deddbe9df23acdb3f3b589',
                                                                            'size': 83751},
                                                                  'before': {'git_blob': '1cfbd2675c3f23ebbb78638bb68600173068beca',
                                                                             'sha256': 'cd1e1c67550f8114cc3e2080739597520c8bb4ad50c953a21f552f4d05db771e',
                                                                             'size': 83188}},
 'ops/release-pipeline/r8.1-authored/document-evidence.mjs': {'after': {'git_blob': '4ba103d66d9d81806257c934c2ef5c9f3b09b139',
                                                                        'sha256': '97dc78d2fc7200d1f5f20cca908d8ed5734ba9b299c478f16dd6571a150516c7',
                                                                        'size': 12294},
                                                              'before': {'git_blob': '9398c6b5406e5d7c1ceba96dfb14602b653427f3',
                                                                         'sha256': 'b652ed1ff45d4cf28c7b4b7b45150ca72f58b05591518a5daadc7f2a21a46732',
                                                                         'size': 10603}},
 'ops/release-pipeline/r8.1-authored/registry.classification-v1.mjs': {'after': {'git_blob': '4a37981f20a8e8cf42010f8e6e8dc619f83cfb96',
                                                                                 'sha256': 'b077565536a5866a920cfdcdd3a5cfbd9873c42c58189298194faa375e05a667',
                                                                                 'size': 31617},
                                                                       'before': {'git_blob': '97a11b2b7ba2c46ed11504efadd1f3a243dcf971',
                                                                                  'sha256': 'cac2b838c1b9771171a878271bd87eea208d3b34f9ea276d6baa889ece4f0c8a',
                                                                                  'size': 31315}},
 'test/spisovna-thematic.test.mjs': {'after': {'git_blob': '0c88d1d0e251892faad51f0c03081032fcb7fbd0',
                                               'sha256': '6323ff472ba4dfce6598066aed261efe2308278e82d01d03160ff329a5165446',
                                               'size': 79090},
                                     'before': {'git_blob': 'd26f7bc6486804a904d04c9772bda72f7480c7c0',
                                                'sha256': 'be83e721a9984991d6b76c5a604034c1d6f1e97dee44d2461c66de4f94186414',
                                                'size': 76720}},
 'web/en.html': {'after': {'git_blob': '7423d01f9a4762c93f6a0e6a419d883874de0000',
                           'sha256': '1177d8852c5b1b5557eb36f5e36d01371b08b517cbc9611b1218a4f1595677d6',
                           'size': 83504},
                 'before': {'git_blob': 'a6748b94e9387883e4357a6e5c35d6ea8afce8fa',
                            'sha256': '06e1bb6a306ba578449a9cf07d6f49f52e00d47f9dd103860ba10f55c859bf5e',
                            'size': 83512}},
 'web/explorer/app.mjs': {'after': {'git_blob': 'cd9ea559b3186be8f82847681b01283f5ad6a142',
                                    'sha256': 'ac09e1f29b453d4da38bb08175561dde176b68f8db25f4596fd3c1f662cb70a2',
                                    'size': 68295},
                          'before': {'git_blob': 'f5fc169aeab2d0a888fb8e2f914440449a1c72fe',
                                     'sha256': '5ea8e5b4a9ee4acd5c00e45a57f56e112219d7d4405c3294a2359348e310dd50',
                                     'size': 67817}},
 'web/explorer/document-evidence.mjs': {'after': {'git_blob': '490078f719c0d46b0a2242a99de77490a8b3380f',
                                                  'sha256': 'add87a014bb68d51593310cb405b2dd2ed1fb16e9ba71dae805328a75a3ebc0b',
                                                  'size': 9615},
                                        'before': {'git_blob': 'b7880fbcb6055c41223cbee4848ae114d0e4e953',
                                                   'sha256': '96ca0c37bfb1bc4aafaf38cfec335f8bbeb9d3db180661db71397ced0b5b193d',
                                                   'size': 8320}},
 'web/explorer/index.html': {'after': {'git_blob': '1b57d59b05090848a147e422165adf6ade460a84',
                                       'sha256': '1cebb5e83733703e444a82e740c17af1b2f65b48b69f5aac889a57c3bc293543',
                                       'size': 22494},
                             'before': {'git_blob': '973d034c55555eec4bd3bc0116ca6ef9b1d74bd5',
                                        'sha256': '2fa3c0b4d8c18b1d4329a7e34f5156c67241490a6dacb0c920dd4e8cabbe7c63',
                                        'size': 21964}},
 'web/explorer/registry.mjs': {'after': {'git_blob': 'fcafeb559fa0f1ab89e13dd97d12d2cc8365d952',
                                         'sha256': '97e413a65bbc35f9c3e3b2d184c89c371fc5c3583551160036918c631bcac299',
                                         'size': 23092},
                               'before': {'git_blob': '8fd9790c5d3b3f1c9c24f49c5ef19671f3d675ac',
                                          'sha256': '1c9f1f650816d58abdbe2066b2aae7827396525bb6f75d7279303195c6c49e83',
                                          'size': 22917}},
 'web/index.html': {'after': {'git_blob': '11a3380113085742ef8eeadb05a70c8b727bbc63',
                              'sha256': 'bc84c4008ecbdbbf0a95038cbcc76535f46511260c5587ed7070f7ad0936f071',
                              'size': 96616},
                    'before': {'git_blob': 'b76dd9363a88dd8b6e4b17c57b8a8cfc470f277c',
                               'sha256': 'e4eff50d42ec7e9ce5d9531543e5ea2d2477d85b6ddf50d95ea868b71f3eb58c',
                               'size': 96624}}}
HYDRATION_FIXTURES={'hydration-fixture/cannainsider3/runtime-godot.mjs': {'git_blob': '58618e955f51b89cfe40fa350a5805f3f815d40a',
                                                       'sha256': 'c29f729fd157d97e9691c2131b98766bdaf95d44d0104e4fdd844bdb3e1ad4a8',
                                                       'size': 22330},
 'hydration-fixture/cannainsider3/runtime-registry-contract.mjs': {'git_blob': '62b8a789d6e8c6440deb706fa65b705fad2a43c7',
                                                                   'sha256': '95295ee2426b25de07120776ad643fb92809ea17b877b805c6d83dd0b7ca52ae',
                                                                   'size': 4484},
 'hydration-fixture/scripts/attachment-record-date.mjs': {'git_blob': '7d23b77b18e138ef0c98a7dbae1236363f22ce12',
                                                          'sha256': 'ef991fbe0db37cd2908c9f132f792f67479a0c34831ac448ad77dd47de580373',
                                                          'size': 786},
 'hydration-fixture/scripts/render-latest-records.mjs': {'git_blob': '3551f5c2c481d51d52ebf4fe96aa2b75d81e33a2',
                                                         'sha256': '8cfce45d7e997eae6d2a9cee1c6f900f00a72e7eef3709628f5867798a177cf7',
                                                         'size': 11339}}
HOMES={"index.html","en.html"}
CHANGED={p for p in PRIOR if PRIOR[p]!=TARGET[p]}
PAIR=((b'<p class="kicker">',b'<p class=kicker>'),(b'<div class="latest-record-grid">',b'<div class=latest-record-grid>'))
FIELDS={"schema","base_sha","prior_receipt_run","prior_receipt_sha256","prior_worker_version","prior_release_sha","public_transport","r498_target_canonical_sha256","r498_target_manifest_sha256","production_authority"}
def require(ok,msg):
    if not ok:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def git_blob(b):return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def match(rx,x):return isinstance(x,str) and bool(rx.fullmatch(x))
def exact_transport(x):
    require(isinstance(x,dict) and set(x)=={"run_id","run_attempt","source_sha","artifact_id","artifact_zip_sha256","proof_sha256"} and all(type(x[k]) is int and x[k]>0 for k in ("run_id","run_attempt","artifact_id")) and match(COMMIT,x["source_sha"]) and all(match(HEX,x[k]) for k in ("artifact_zip_sha256","proof_sha256")),"P2 public transport identity")
    return x
def exact_intent(base,public_transport):
    require(match(COMMIT,base),"P2 exact source base")
    return {"schema":SCHEMA,"base_sha":base,"prior_receipt_run":PRIOR_RUN,"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"prior_worker_version":PRIOR_VERSION,"prior_release_sha":PRIOR_RELEASE,"public_transport":exact_transport(public_transport),"r498_target_canonical_sha256":TARGET_CANONICAL,"r498_target_manifest_sha256":TARGET_MANIFEST,"production_authority":False}
def intent_check(intent,before=None):
    require(isinstance(intent,dict) and set(intent)==FIELDS and intent==exact_intent(intent.get("base_sha"),intent.get("public_transport")) and intent["production_authority"] is False and type(intent["prior_receipt_run"]) is int,"P2 exact review-only intent differs")
    require(before is None or before==intent["base_sha"],"P2 source base differs")
    return intent
def asset(raw,pin,path):
    require(isinstance(raw,bytes) and len(raw)==pin["size"] and digest(raw)==pin["sha256"] and git_blob(raw)==pin["git_blob"],"P2 exact asset identity differs "+path)
def verify_source(repo,before,after,intent,git,read_blob,verify_first_parent):
    intent_check(intent,before);verify_first_parent(repo,before,after)
    changed=git(repo,"diff","--name-only","--no-renames","-z",before,after).split(b"\0")[:-1]
    require(len(changed)==len(SOURCE_PINS)+1 and set(changed)=={p.encode() for p in (*SOURCE_PINS,INTENT)},"P2 source changes unapproved paths")
    for p,v in SOURCE_PINS.items():
        asset(read_blob(repo,before,p),v["before"],p);asset(read_blob(repo,after,p),v["after"],p)
    for p in PRIOR:asset(read_blob(repo,before,PIN+p),PRIOR[p],p);asset(read_blob(repo,after,PIN+p),TARGET[p],p)
    for p in HOMES:
        compact_pair(read_blob(repo,before,"web/"+p),read_blob(repo,after,"web/"+p),(3,1))
        compact_pair(read_blob(repo,before,PIN+p),read_blob(repo,after,PIN+p),(409,154))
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
    require(len(anchors)==1,"P2 latest-records anchor mismatch")
    i=anchors[0].start();depth=0;j=None
    for token in re.finditer(rb'<section\b[^>]*>|</section\s*>',old[i:]):
        depth+=-1 if token.group().startswith(b"</") else 1
        if depth==0:j=i+token.end();break
    require(j is not None,"P2 latest-records unclosed")
    part=old[i:j];comp=part
    require(tuple(part.count(a) for a,b in PAIR)==counts,"P2 exact compact attribute counts differ")
    for a,b in PAIR:
        require(b not in part,"P2 preexisting compact spelling");comp=comp.replace(a,b)
    rev=comp
    for a,b in PAIR:rev=rev.replace(b,a)
    require(rev==part and old[:i]+comp+old[j:]==new and parse(old)==parse(new),"P2 reversible parsed-token compaction differs")
    return new
def receipt_anchor(intent,receipt,receipt_bytes,*,authenticated_run):
    intent_check(intent)
    require(type(authenticated_run) is int and authenticated_run==PRIOR_RUN and digest(receipt_bytes)==PRIOR_RECEIPT_SHA and json.loads(receipt_bytes)==receipt,"P2 exact #553 receipt")
    common={"status":"live_readback_verified","mode":"r498_p1_worker_first_v1","authorization_sha":PRIOR_AUTH,"runtime_version":PRIOR_VERSION,"target_sha":PRIOR_RELEASE,"runtime_module_sha256":PRIOR_MODULE,"manifest_sha256":PRIOR_MANIFEST,"runtime_snapshot_sha256":PRIOR_SNAPSHOT,"changed_documents":0,"downloaded_pdfs":0,"pdf_writes":0,"r2_writes":0}
    require(all(receipt.get(k)==v for k,v in common.items()) and receipt.get("hosts")==[{"host":h,"registry_count":498,"verified_documents":0} for h in HOSTS],"P2 #553 prior receipt differs")
    desc=receipt.get("editorial_overlay") or {}
    require(desc.get("payload_source_sha")==PRIOR_SOURCE and desc.get("files")==PRIOR,"P2 #553 exact prior 20 retained assets")
    return {"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"prior_snapshot_sha256":PRIOR_SNAPSHOT,"prior_public_hashes":PUBLIC_HASHES,"r498_p2_public_transport":intent["public_transport"],"r498_target_canonical_sha256":TARGET_CANONICAL,"r498_target_manifest_sha256":TARGET_MANIFEST}
def verify_public(anchor,host_bodies):
    require(set(host_bodies)==set(HOSTS),"P2 both prior public hosts required")
    for body in host_bodies.values():
        require(set(body)==set(PUBLIC_HASHES) and all(digest(body[k])==PUBLIC_HASHES[k] for k in PUBLIC_HASHES),"P2 prior public bytes differ")
        require(len(json.loads(body["canonical"])["documents"])==len(json.loads(body["registry"])["documents"])==498,"P2 prior record count differs")
def verify_release(anchor,release,intent):
    require(release=={"version":PRIOR_VERSION,"runtime_revision":PRIOR_RELEASE,"runtime_snapshot_sha256":PRIOR_SNAPSHOT,"scope":"d1-authoritative"},"P2 prior live pointer differs")
def project(paths,intent,prior_receipt,receipt_bytes,read_prior,read_pinned,read_source,immutable_reader,read_base_source,*,authenticated_run):
    receipt_anchor(intent,prior_receipt,receipt_bytes,authenticated_run=authenticated_run)
    require(len(paths)==20 and set(paths)==set(PRIOR)==set(TARGET) and len(CHANGED)==6,"P2 exact retained inventory")
    result={}
    for p in paths:
        old=read_prior(p);asset(old,PRIOR[p],p)
        require(old==immutable_reader(PIN+p,PRIOR_SOURCE,PRIOR[p]["git_blob"]),"P2 immutable prior differs "+p)
        new=read_pinned(p);asset(new,TARGET[p],p)
        if p in HOMES:
            before,after=read_base_source(p),read_source(p)
            asset(before,SOURCE_PINS["web/"+p]["before"],p);asset(after,SOURCE_PINS["web/"+p]["after"],p)
            compact_pair(before,after,(3,1));compact_pair(old,new,(409,154))
        elif p in CHANGED:
            require(old==read_base_source(p) and new==read_source(p),"P2 changed source vs pin differs "+p)
        else:require(new==old,"P2 unrelated retained asset changed "+p)
        result[p]=new
    text=sum(len(b) for p,b in result.items() if not p.endswith(".webp") and p!="data/institutions.json")
    require(text==2095031 and text<=2097152,"P2 exact text capacity differs")
    return result
def verify_audit_proof(proof,source,payload_sha,public_transport):
    require(match(COMMIT,source) and match(HEX,payload_sha),"P2 audit identity")
    expected={"source_sha":source,"prior_worker_version":PRIOR_VERSION,"prior_release_sha":PRIOR_RELEASE,"prior_receipt_run":PRIOR_RUN,"payload_sha256":payload_sha,"prior_receipt_sha256":PRIOR_RECEIPT_SHA,"prior_snapshot_sha256":PRIOR_SNAPSHOT,"prior_public_hashes":PUBLIC_HASHES,"r498_p2_public_transport":exact_transport(public_transport),"r498_target_canonical_sha256":TARGET_CANONICAL,"r498_target_manifest_sha256":TARGET_MANIFEST,"hydration_replay_count":8,"text_bytes":2095031}
    require(isinstance(proof,dict) and proof==expected and type(proof["prior_receipt_run"]) is int and type(proof["hydration_replay_count"]) is int and type(proof["text_bytes"]) is int,"P2 exact audit proof differs")
    return proof
# Materialize only exact immutable #553 renderer modules into a private
# temporary directory. Reconstruct both canonical inputs from verified public
# bytes and the separately authenticated ledger; no raw D1 or HTML output is retained.
HYDRATION_READER={
    "hydration-fixture/scripts/render-latest-records.mjs":"scripts/render-latest-records.mjs",
    "hydration-fixture/scripts/attachment-record-date.mjs":"scripts/attachment-record-date.mjs",
    "hydration-fixture/cannainsider3/runtime-godot.mjs":"cannainsider3/final-search-variants/runtime-godot.mjs",
    "hydration-fixture/cannainsider3/runtime-registry-contract.mjs":"cannainsider3/runtime-registry-contract.mjs",
}
HYDRATION_JS=r"""
import {renderLatestRecords} from './scripts/render-latest-records.mjs';
import {readFileSync as rd} from 'node:fs';
import assert from 'node:assert/strict';
const x=JSON.parse(rd(0,'utf8'));let count=0;
for(const canonical of [x.before,x.after])for(const [lang,p] of [['cs','index.html'],['en','en.html']])for(const kind of ['source','payload']){
 const opts={institutions:x.institutions.institutions,publicRows:x.registry.documents,prefix:'/',chronologyHref:'/chronology/?lang='+lang};
 const [old,next]=x.homes[p][kind];
 assert.equal(renderLatestRecords(old,canonical.documents,lang,opts),renderLatestRecords(next,canonical.documents,lang,opts));
 count++;
}
console.log(count);
"""
def hydration_replay(*,canonical,target,registry,institutions,homes,immutable_reader):
    require(digest(canonical)==PUBLIC_HASHES["canonical"] and digest(target)==TARGET_CANONICAL and digest(registry)==PUBLIC_HASHES["registry"] and digest(institutions)==PUBLIC_HASHES["institutions"],"P2 exact hydration inputs")
    require(set(homes)==HOMES,"P2 hydration homes")
    serial={}
    for p,sides in homes.items():
        require(set(sides)=={"source","payload"},"P2 hydration source/payload")
        serial[p]={}
        for kind,pins,counts in (("source",SOURCE_PINS["web/"+p],(3,1)),("payload",SOURCE_PINS[PIN+p],(409,154))):
            a,b=sides[kind];asset(a,pins["before"],p);asset(b,pins["after"],p);compact_pair(a,b,counts)
            serial[p][kind]=[a.decode(),b.decode()]
    with tempfile.TemporaryDirectory(prefix="cannainsider-p2-hydration-") as directory:
        root=Path(directory)
        for k,path in HYDRATION_READER.items():
            pin=HYDRATION_FIXTURES[k];raw=immutable_reader(path,PRIOR_AUTH,pin["git_blob"]);asset(raw,pin,path)
            out=root/k.removeprefix("hydration-fixture/");out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(raw)
        script=root/"verify.mjs";script.write_text(HYDRATION_JS)
        data={"before":json.loads(canonical),"after":json.loads(target),"registry":json.loads(registry),"institutions":json.loads(institutions),"homes":serial}
        result=subprocess.run(["node",str(script)],input=json.dumps(data,ensure_ascii=False).encode(),capture_output=True,timeout=60,check=True)
        require(result.stdout==b"8\n","P2 actual renderer hydration did not pass all eight")
    return 8
