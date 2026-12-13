// Read-only live verification of the known independently audited Advent release.
import assert from 'node:assert/strict';
import {createProductionReadback} from './production-readback.mjs';
const d={id:'doc-cz-ucc-2026-12-03-ms-praha-spravni-zaloba-mk-66428',url_path:'/documents/2026-12-03/ucc-zaloba-2026-12-03-verejna-kopie.pdf',sha256:'73f24feb719541b2ef466e72b37debe3cfbf7f427dc1c690af8fe008133cc548',byte_length:302364,timeline_date:'2026-12-03',title_cs:'Správní žaloba přípravného výboru Universal Church of Cannabis proti rozhodnutí ministra kultury MK 66428/2026 OLP',title_en:'Judicial review application by the Universal Church of Cannabis preparatory committee challenging Minister of Culture decision MK 66428/2026 OLP',approval_ref:'owner-reviewed-selection-1:PR375:PR377:trusted-audit-48983008978:591b134066cf99114b00070debc5cc7069dec5e1b3c4ec8e5ae37e2e91202473'};
const reference='MK 66428/2026 OLP; MK 53547/2026 SOCNS; MK-S 6893/2026 SOCNS';
const m={submission_side:'outgoing_from_user_or_alliance',document_type:'user_submission',institution_id:'CZ-DD',reference,issue_date:'2026-12-03',received_date:null,archive_number:166,recipients:[{recipient_id:'CZ-MS-PHA',recipient_order:0,recipient_cs:'Městský soud v Praze',recipient_en:'Prague Municipal Court',role:'primary',reference}]};
assert.equal(process.argv.length,3,'Expected exact deployed Worker UUID');
console.log(JSON.stringify(await createProductionReadback()(d,m,{expectedVersion:process.argv[2]})));
