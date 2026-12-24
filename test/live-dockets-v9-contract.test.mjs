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

import {mkdtemp, mkdir, writeFile, readFile, copyFile, rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {spawnSync} from 'node:child_process';
const baseFinalizer = new URL('../scripts/finalize-public-labels-base.mjs',import.meta.url);
const finalizer = new URL('../scripts/finalize-public-labels.mjs',import.meta.url);
const helper = new URL('../scripts/validate-v9-home-dockets.mjs',import.meta.url);
const title = 'Godot online – rozhodnutí státních a veřejných institucí od 1. května 2026. Přijde Státu lásky čas?';
test('both ordered finalizers call audited V9 gate, preserving historical article title check',async()=>{
  for (const script of [baseFinalizer,finalizer]) {
    const text=await readFile(script,'utf8');
    assert.match(text,/import \{ validateV9HomeDockets \} from '\.\/validate-v9-home-dockets\.mjs'/);
    assert.equal(text.match(/validateV9HomeDockets\(liveDockets\)/g)?.length,1);
    assert.doesNotMatch(text,/liveDockets\.includes\(label\)/);
  }
  assert.match(await readFile(baseFinalizer,'utf8'),/if \(!article.includes\(correctTitle\)\)/);
  assert.match(await readFile(finalizer,'utf8'),/if \(!home.includes\('<script src="live-dockets.js" defer><\/script>'\)\)/);
});
for (const [label,script,article,expect] of [
  ['actual V9 generator, verified article and derivative label',source,`<h1>${title}</h1><table id="chronologie-seznam"></table><a href="x-verejna-kopie.pdf">originál PDF</a>`,true],
  ['missing Godot target',source.replace('target:L},{key:"slalom"','target:N},{key:"slalom"'),`<h1>${title}</h1><table id="chronologie-seznam"></table>`,false],
  ['obsolete control',source+'\n// Předžalobní řízení on-line od 1. května 2026',`<h1>${title}</h1><table id="chronologie-seznam"></table>`,false],
  ['incorrect historical article title',source,'<h1>Incorrect</h1><table id="chronologie-seznam"></table>',false],
  ['missing chronology',source,`<h1>${title}</h1>`,false],
]) test('ordered base finalizer: '+label,async t=>{
  const dir=await mkdtemp(join(tmpdir(),'v9-finalizer-'));t.after(()=>rm(dir,{recursive:true,force:true}));
  for(const name of ['scripts','web/zpravy','web/listiny'])await mkdir(join(dir,name),{recursive:true});
  await copyFile(baseFinalizer,join(dir,'scripts/finalize-public-labels-base.mjs'));
  await copyFile(helper,join(dir,'scripts/validate-v9-home-dockets.mjs'));
  await copyFile(new URL('../web/index.html',import.meta.url),join(dir,'web/index.html'));
  await writeFile(join(dir,'web/live-dockets.js'),script);
  await writeFile(join(dir,'web/document-chronology.js'),'// isolated fixture');
  await writeFile(join(dir,'web/zpravy/04082026-010.html'),article);
  await writeFile(join(dir,'web/listiny/fixture.html'),'<a href="x-verejna-kopie.pdf">Otevřít originální listinu v PDF</a>');
  const run=spawnSync(process.execPath,['scripts/finalize-public-labels-base.mjs'],{cwd:dir,encoding:'utf8'});
  assert.equal(run.status,expect?0:1,run.stderr);
  if(expect){
    assert.equal(await readFile(join(dir,'web/live-dockets.js'),'utf8'),source,'V9 generator must remain byte-identical');
    assert.equal(await readFile(join(dir,'web/index.html'),'utf8'),await readFile(new URL('../web/index.html',import.meta.url),'utf8'),'real home source unchanged');
    assert.match(await readFile(join(dir,'web/zpravy/04082026-010.html'),'utf8'),/>ověřená veřejná kopie PDF<\/a>/);
    assert.match(await readFile(join(dir,'web/listiny/fixture.html'),'utf8'),/>Otevřít ověřenou veřejnou kopii PDF<\/a>/);
  }
});
