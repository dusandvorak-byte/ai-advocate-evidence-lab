import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { validateEnglishSiteSearch } from '../scripts/validate-site-search-contract.mjs';

const search=await readFile(new URL('../web/site-search.js',import.meta.url),'utf8');
const feed=await readFile(new URL('../web/news-feed.js',import.meta.url),'utf8');
test('exact #544 actual CZ/EN preview and full register routing, no Czech fallback',()=>{
  const paths=validateEnglishSiteSearch(search,feed);
  assert.ok(paths.length>=12);
  assert.ok(paths.includes('news/15122026-014.html'));
  assert.ok(paths.every(path=>/^news\/\d{8}-\d{3}\.html$/.test(path)));
});
test('unified code changes cannot be disguised with the old string',()=>{
  assert.throws(()=>validateEnglishSiteSearch(search+'\n// unreviewed extension',feed));
  assert.throws(()=>validateEnglishSiteSearch(search+'\n// English search requires hrefEn for every published report',feed));
});
test('canonical English report paths must be present, unique, correct and same-language',()=>{
  const key="hrefEn: 'news/15122026-014.html'";
  for(const bad of [
    feed.replace(key,"hrefEn: 'zpravy/15122026-014.html'"),
    feed.replace(key,"hrefEn: 'https://elsewhere.example/news/15122026-014.html'"),
    feed.replace(key,"hrefEn: 'news/11092026-013.html'"),
    feed.replace(key,"hrefX: 'news/15122026-014.html'"),
    feed.replace(key,key+",\n    "+key),
    feed.replace("id: '11092026-013'","id: '15122026-014'"),
  ]) assert.throws(()=>validateEnglishSiteSearch(search,bad));
});
test('legacy mode keeps original complete-English guard and rejects Czech fallback',()=>{
  const legacy="if (english && news.some(item => !item.hrefEn)) throw new Error('English search requires hrefEn for every published report');";
  assert.deepEqual(validateEnglishSiteSearch(legacy,feed),[]);
  assert.throws(()=>validateEnglishSiteSearch(legacy+'\n item.hrefEn || item.href;',feed));
  assert.throws(()=>validateEnglishSiteSearch('legacy without check',feed));
});
