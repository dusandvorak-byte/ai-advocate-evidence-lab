import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {validateV9HomeDockets,validateV9CourtReader} from '../scripts/validate-v9-home-dockets.mjs';
const source = readFileSync(new URL('../web/live-dockets.js', import.meta.url), 'utf8');
test('approved V9 generator meets both audited contracts',()=> {
  assert.doesNotThrow(()=>validateV9HomeDockets(source));
  assert.doesNotThrow(()=>validateV9CourtReader(source));
});
const cases = [
  ['wrong court claims','Soudní a předžalobní řízení · ověřený archiv','Aktivní soudní řízení od 1. května 2026'],
  ['wrong Godot claims','Godot online – listiny státu a veřejných institucí od 1. května 2026','Godot online – rozhodnutí státních a veřejných institucí od 1. května 2026'],
  ['wrong EN label','Courts and pre-litigation proceedings · verified archive','Active court proceedings'],
  ['wrong Slalom target','target:V}]','target:L}]'],
  ['missing Godot target','target:L},{key:"slalom"','target:N},{key:"slalom"'],
  ['missing case link','Y.append(ae("courts"))','Y.append(ae("godot"))'],
  ['not real accordion','c||(n.target.open=!0)','c||(n.target.open=!1)'],
  ['missing collapse','K.forEach(n=>{n.target.open=!1,n.target.addEventListener("toggle",te)})','K.forEach(n=>{n.target.open=!0,n.target.addEventListener("toggle",te)})'],
  ['missing accessibility','t.setAttribute("aria-controls",n.target.id)','t.setAttribute("aria-controls","wrong")'],
  ['missing home placement','x.append(Z,X),F&&x.append(F),he&&x.append(he)','x.append(Z,X)'],
  ['wrong source','import("/explorer/thematic.mjs")','import("/demo/thematic.mjs")'],
  ['wrong route','O=n=>"/explorer/?view="+n+"&lang="+j','O=n=>"/demo/?view="+n+"&lang="+j'],
  ['missing authoritative court metadata','if(!c.archivalEdition||!c.courtTableContract||!c.nszProvenance)','if(!c.archivalEdition)'],
  ['missing NSZ groups','for(const A of g.groups||[])','for(const A of [])'],
  ['fifth column wrong','J.append(a),a.addEventListener("click",()=>ye(a,s,','ne.append(a),a.addEventListener("click",()=>ye(a,s,'],
  ['reader missing','B.append(z,r)','B.append(z)'],
  ['invented legal relationship','Historický kontext; právní vazba nedoložena','Prokázaná právní vazba'],
  ['generic source link','i.href=$.external_archive_url','i.href="https://www.konopijelek.cz/"'],
  ['misleading verified failure','Archiv se nyní nepodařilo ověřit. Použijte Spisovnu; úplnost není potvrzena.','Archiv úplný.'],
];
for(const [label,old,bad] of cases) test('reject '+label,()=>{
  assert.equal(source.split(old).length,2,label+' fixture must be unique');
  assert.throws(()=>validateV9CourtReader(source.replace(old,bad)),/V9-HOME-DOCKETS/);
});
test('reject obsolete or link-only control even with all present labels',()=>{
  for(const token of ['Předžalobní řízení on-line od 1. května 2026','Státní láska online od 1. května 2026','home-rollup-link godot']) {
    assert.throws(()=>validateV9HomeDockets(source+'\n// '+token),/V9-HOME-DOCKETS/);
  }
});
