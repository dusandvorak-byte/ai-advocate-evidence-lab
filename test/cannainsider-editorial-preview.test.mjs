import {readFileSync as read} from 'node:fs';
import test from 'node:test';import assert from 'node:assert/strict';
const file=p=>read(new URL('../'+p,import.meta.url),'utf8');
for(const lang of ['index','en'])test(`CannaInsider ${lang} homepage preserves legacy fallback after editorial entry`,()=>{
 const s=file(`web/${lang}.html`);const nav=s.indexOf('</nav>'),start=s.indexOf('<!-- CI-EDITORIAL-BEGIN -->'),story=s.indexOf('class="ci-story"',start),entry=s.indexOf('id="ci-editorial-entry"',story),end=s.indexOf('<!-- CI-EDITORIAL-END -->',entry);
 assert.ok(nav>=0&&nav<start&&start<story&&story<entry&&entry<end);assert.equal(s.match(/id="ci-editorial-entry"/g)?.length,1);assert.match(s.slice(end),/live-dockets/);assert.match(s,/class="shared-news-feed"/);assert.match(s.slice(story,entry),/67-krpt-priloha-rr-ku-54-2021\.pdf/);assert.match(s.slice(story,entry),/06-ku-4139-5-2026-2305km-2026-06-25\.pdf#page=2/);assert.match(s.slice(entry,end),/href="\/explorer\/"/);
});
test('placement is scoped to the new marker, other sites and old fallback remain untouched',()=>{
 const s=file('scripts/build-justice-slalom.mjs');assert.match(s,/file === 'web\/index\.html' \|\| file === 'web\/en\.html'/);assert.match(s,/CI-EDITORIAL-END/);const d=file('web/live-dockets.js');assert.match(d,/document\.querySelector\('#ci-editorial-entry'\)/);assert.match(d,/wrapper\.append\(controls, courtShell\)/);assert.match(d,/wrapper\.append\(stateLoveShell\)/);assert.match(d,/wrapper\.append\(slalomShell\)/);
});
