/** One global search entry point. The public register and the article index
 * belong to Explorer. The optional local news preview is not a registry. */
(()=>{
 const en=document.documentElement.lang==='en',lang=en?'en':'cs',id=en?'search':'vyhledat',t=(cs,enText)=>en?enText:cs;
 const label=t('Vyhledat kauzy, listiny a články','Search cases, records and articles');
 const all=[...document.querySelectorAll('form.ci-global-search')];
 if(all.length>1)return;
 let form=all[0],input;
 if(form){
  input=form.querySelector('input[type="search"][name="q"]');
  if(form.id!==id||form.getAttribute('action')!=='/explorer/'||form.method.toLowerCase()!=='get'||!input||form.querySelector('input[name="lang"]')?.value!==lang)return;
 }else{
  // Existing native home search is preferred. Pages that have never had
  // a global form may add exactly one fallback, anchored in existing nav.
  if(document.getElementById(id))return;
  const anchor=document.querySelector('.news-lead, .lead-grid')||document.querySelector('.nav');
  if(!anchor)return;
  form=document.createElement('form');form.className='ci-global-search';form.id=id;form.action='/explorer/';form.method='get';form.setAttribute('role','search');form.setAttribute('aria-label',label);
  const hidden=document.createElement('input');hidden.type='hidden';hidden.name='lang';hidden.value=lang;
  const l=document.createElement('label');l.textContent=label;
  input=document.createElement('input');input.type='search';input.name='q';input.placeholder=t('Spisová značka, téma, instituce nebo název','Case number, topic, institution or title');l.append(input);
  const button=document.createElement('button');button.type='submit';button.textContent=t('Vyhledat','Search');form.append(hidden,l,button);anchor.insertAdjacentElement('afterend',form);
 }
 // Also protects against an accidentally repeated script load.
 if(form.dataset.ciSearchReady==='1')return;form.dataset.ciSearchReady='1';
 input.required=true;input.minLength=2;input.maxLength=200;
 const view=form.querySelector('input[name="view"]');
 if(!view){const h=document.createElement('input');h.type='hidden';h.name='view';h.value='casefiles';form.append(h);}
 form.addEventListener('submit',event=>{
  event.preventDefault();const q=input.value.trim().slice(0,200);if(q.length<2)return;
  const url=new URL('/explorer/',location.origin);url.searchParams.set('lang',lang);url.searchParams.set('view','casefiles');url.searchParams.set('q',q);location.assign(url.href);
 });
 const normalise=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
 const news=Array.isArray(window.cannaNews)?window.cannaNews:[];
 const entries=news.flatMap(item=>{
  try{const href=new URL(en?item.hrefEn:item.href,location.origin);
   if(href.origin!==location.origin||!/^\/(?:ai-advocate-evidence-lab\/)?(?:zpravy|news)\/[a-zA-Z0-9._-]+\.html$/.test(href.pathname))return [];
   return [{href:href.href,date:en?item.dateEn:item.dateCs,score:item.score,title:en?item.titleEn:item.titleCs,summary:en?item.summaryEn:item.summaryCs,keywords:[item.id,item.dateCs,item.dateEn,item.score,en?item.keywordsEn:item.keywordsCs].join(' ')}];
  }catch{return [];}
 });
 const feedback=document.createElement('section');feedback.className='site-search';feedback.hidden=true;feedback.setAttribute('aria-label',t('Rychlý náhled pouze zpráv','Quick news-only preview'));
 const count=document.createElement('p');count.className='site-search-count';count.setAttribute('role','status');
 const results=document.createElement('div');results.className='site-search-results';feedback.append(count,results);form.insertAdjacentElement('afterend',feedback);
 const render=()=>{
  const q=normalise(input.value).trim();results.replaceChildren();feedback.hidden=q.length<2;if(feedback.hidden)return;
  const words=q.split(/\s+/).filter(Boolean);
  const matches=entries.filter(item=>words.every(w=>normalise([item.title,item.summary,item.keywords].join(' ')).includes(w)));
  count.textContent=t('Rychlý náhled zpráv: '+matches.length+' · Celý registr prohledáte tlačítkem Vyhledat.','Quick news preview: '+matches.length+' · Use Search for the full register.');
  if(!matches.length){const p=document.createElement('p');p.className='site-search-empty';p.textContent=t('V rychlém náhledu zpráv není shoda; nejde o výsledek úplného vyhledávání.','No quick news match; this is not a full-register search result.');results.append(p);return;}
  for(const item of matches.slice(0,8)){
   const article=document.createElement('article'),meta=document.createElement('p'),heading=document.createElement('h2'),a=document.createElement('a'),summary=document.createElement('p');
   meta.className='kicker';meta.textContent=[item.date,item.score].filter(Boolean).join(' · ');a.href=item.href;a.textContent=item.title||'';heading.append(a);summary.textContent=item.summary||'';article.append(meta,heading,summary);results.append(article);
  }
 };
 input.addEventListener('input',render);
 for(const link of document.querySelectorAll('.nav a[href="#'+id+'"]'))link.addEventListener('click',()=>window.setTimeout(()=>input.focus(),0));
 render();
})();
