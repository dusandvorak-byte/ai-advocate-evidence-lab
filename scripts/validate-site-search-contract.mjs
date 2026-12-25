import { createHash } from 'node:crypto';
import { runInNewContext } from 'node:vm';

// Exact #544 reviewed source. An unknown unified-search implementation must
// receive its own reviewed contract; it cannot pass using an obsolete literal.
const UNIFIED_SEARCH_SHA = '57175b1f6ebb2452dee84fa06945e706e1451c04f43829ed4088f7707599e4c9';
const UNIFIED_SEARCH_MARKER = 'ci-global-search';
const LEGACY_REQUIRED = 'English search requires hrefEn for every published report';
const sha = value => createHash('sha256').update(value, 'utf8').digest('hex');
const require = (condition,message) => { if (!condition) throw new Error(message); };

function publishedReports(feed) {
  // Read only literal report identity/paths in the current canonical feed;
  // do not execute the feed, DOM code, or English/Czech article text.
  const arrays=[...feed.matchAll(/(?:^|\n)const cannaNews = \[\n([\s\S]*?)\n\];/g)];
  require(arrays.length===1,'Unified search: canonical news feed is not a single literal report array');
  const body=arrays[0][1];
  require(body.startsWith('  {\n') && body.endsWith('\n  }'),'Unified search: news rows are not complete');
  const blocks=body.slice(4,-4).split(/\n  \},\n  \{\n/);
  const rows=blocks.map(block=>{
    const value=(key)=>{
      const matches=[...block.matchAll(new RegExp("^    "+key+": '([^'\\n]*)',?$", "gm"))];
      require(matches.length===1,'Unified search: report is missing or duplicates '+key);
      return matches[0][1];
    };
    const id=value('id'),href=value('href'),hrefEn=value('hrefEn');
    require(/^\d{8}-\d{3}$/.test(id) && href==='zpravy/'+id+'.html' && hrefEn==='news/'+id+'.html',
            'Unified search: published report does not have exact CZ and EN paths');
    return {id,href,hrefEn};
  });
  require(rows.length>0 && new Set(rows.map(r=>r.id)).size===rows.length,
          'Unified search: duplicate or missing report IDs');
  return rows;
}

// Minimal deterministic DOM and navigation observer for the exact pinned
// public script. No network, HTML parsing, arbitrary eval, or browser needed.
function searchablePreview(script,lang,rows) {
  const elements=[],origin='https://cannainsider.example';
  let destination=null;
  class Element {
    constructor(tag){this.tagName=tag;this.children=[];this.dataset={};this.events={};this.value='';elements.push(this);}
    append(...children){this.children.push(...children);}
    insertAdjacentElement(_where,child){this.append(child);}
    setAttribute(name,value){this[name]=value;}
    getAttribute(name){return this[name]??null;}
    addEventListener(name,fn){this.events[name]=fn;}
    replaceChildren(...children){this.children=children;}
    focus(){}
    querySelector(selector){
      const name=selector.match(/\[name="([^"]+)"\]/)?.[1];
      const visit=node=>node.tagName==='input'&&node.name===name?node:node.children.map(visit).find(Boolean);
      return visit(this)||null;
    }
  }
  const nav=new Element('nav');
  const document={documentElement:{lang},querySelectorAll:()=>[],getElementById:()=>null,
                  querySelector:q=>q==='.nav'?nav:null,createElement:t=>new Element(t)};
  const location={origin,assign:url=>{ destination=url; }};
  const window={cannaNews:rows,setTimeout:fn=>fn()};
  runInNewContext(script,{document,location,window,URL},{timeout:1000,contextCodeGeneration:{strings:false,wasm:false}});
  const form=elements.find(e=>e.tagName==='form'),input=elements.find(e=>e.tagName==='input'&&e.name==='q');
  const result=elements.find(e=>e.className==='site-search-results');
  require(form&&input&&result&&input.events.input&&form.events.submit,'Unified search: preview/navigation unavailable');
  return {
    query(value){input.value=value;input.events.input();
      return result.children.filter(e=>e.tagName==='article').flatMap(a=>a.children.filter(e=>e.tagName==='h2'))
        .flatMap(h=>h.children.filter(e=>e.tagName==='a')).map(a=>a.href);
    },
    submit(value){input.value=value;destination=null;form.events.submit({preventDefault:()=>{}});return destination;},
  };
}

export function validateEnglishSiteSearch(siteSearch,newsFeed) {
  require(!siteSearch.includes('item.hrefEn || item.href'),'Anglické vyhledávání stále dovoluje tichý návrat na český článek');
  if (sha(siteSearch)!==UNIFIED_SEARCH_SHA) {
    require(!siteSearch.includes(UNIFIED_SEARCH_MARKER)&&siteSearch.includes(LEGACY_REQUIRED),
            'Anglické vyhledávání nemá přesně schválenou jednotnou nebo stávající legacy kontrolu odkazů');
    return [];
  }
  const rows=publishedReports(newsFeed);
  // Real news IDs are searchable keywords in the pinned script, so this
  // checks every current report, not only the ten older hard-coded IDs.
  for (const [lang,field] of [['cs','href'],['en','hrefEn']]) {
    const preview=searchablePreview(siteSearch,lang,rows);
    for(const row of rows) {
      const expected='https://cannainsider.example/'+row[field];
      const links=preview.query(row.id);
      require(links.length===1&&links[0]===expected,'Unified search: incorrect localized preview path');
    }
    const route=new URL(preview.submit('54/2021'));
    require(route.origin==='https://cannainsider.example'&&route.pathname==='/explorer/'
            &&route.searchParams.size===3&&route.searchParams.get('lang')===lang
            &&route.searchParams.get('view')==='casefiles'&&route.searchParams.get('q')==='54/2021',
            'Unified search: full-register route or language differs');
  }
  // Missing or off-origin/invalid EN href is deliberately omitted rather
  // than silently substituting the Czech href.
  const invalid=searchablePreview(siteSearch,'en',[
    {id:'missing-en',href:'zpravy/20072026-001.html'},
    {id:'foreign-en',href:'zpravy/20072026-001.html',hrefEn:'https://elsewhere.example/news/x.html'},
    {id:'invalid-en',href:'zpravy/20072026-001.html',hrefEn:'documents/x.pdf'},
  ]);
  for(const id of ['missing-en','foreign-en','invalid-en'])
    require(invalid.query(id).length===0,'Unified search: missing/invalid EN source did not fail closed');
  return rows.map(r=>r.hrefEn);
}
