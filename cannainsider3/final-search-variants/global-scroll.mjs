/** R8.1: one public presentation adapter, not a Publisher or asset store.
 * Only final, successful live HTML is enhanced. Exact history remains untouched.
 */
const SCRIPT='/explorer/back-to-top.js',STYLE='/explorer/back-to-top.css';
const JS="(()=>{\n 'use strict';\n const d=document,w=window,html=d.documentElement,body=d.body;\n if(!body||d.querySelector('[data-ci-back-top]'))return;\n const sharedStyle=d.querySelector('link[data-ci-scroll-style]');\n if(sharedStyle&&!sharedStyle.sheet)return;\n const selectors=['[data-ci-top-target]','#site-menu','.ci-chron-mast','.masthead','.main .topline','.topline','header nav','.article-header','body > nav','main > header','body > header','header'];\n const menu=selectors.map(s=>d.querySelector(s)).find(Boolean);\n if(!menu)return;\n const reduced=w.matchMedia('(prefers-reduced-motion: reduce)');\n const b=d.createElement('button');b.type='button';b.hidden=true;b.setAttribute('data-ci-back-top','');b.textContent='↑';\n const label=()=>{const text=/^en(?:-|$)/i.test(html.lang)?'Back to menu':'Zpět k menu';b.setAttribute('aria-label',text);b.title=text;};\n label();body.append(b);\n const motionOff=()=>reduced.matches||!!d.querySelector('button.explorer-motion[aria-pressed=\"false\"]')||[html,body].some(el=>el.classList.contains('ci-v7-motion-off')||el.dataset.motion==='off'||el.dataset.ciHomeMotion==='off'||el.dataset.explorerMotion==='off');\n const obstacles='dialog[open],[role=\"dialog\"][aria-modal=\"true\"],#drawer.open,[data-ci-scroll-obstacle],[data-cookie-banner],#cookie-banner,.cookie-banner,.machine-language-floating[open]';\n const focusMenu=()=>{if(!menu.hasAttribute('tabindex'))menu.setAttribute('tabindex','-1');menu.focus({preventScroll:true});};\n let frame=0,threshold=250,returning=false;\n const measure=()=>{let start=0;for(let n=menu;n;n=n.offsetParent)start+=n.offsetTop;threshold=Math.max(250,start+menu.offsetHeight);};\n const sync=()=>{\n  frame=0;const top=w.scrollY;\n  if(top<=threshold)returning=false;\n  const wide=html.clientWidth,tall=html.clientHeight;\n  let shift=0,block=false;\n  for(const node of d.querySelectorAll(obstacles)){\n   const box=node.getBoundingClientRect();const style=w.getComputedStyle(node);\n   if(node.hidden||node.getAttribute('aria-hidden')==='true'||!box.width||!box.height||style.visibility==='hidden'||style.display==='none'||box.right<=0||box.left>=wide||box.bottom<=0||box.top>=tall)continue;\n   if(node.matches('dialog[open],[role=\"dialog\"][aria-modal=\"true\"],#drawer.open')){block=true;break;}\n   if(box.right>wide-84&&box.left<wide-8&&box.top<tall-8&&box.bottom>tall-92)shift=Math.max(shift,tall-box.top);\n  }\n  block=block||shift>tall/2;\n  const hidden=top<=threshold||returning||block;\n  if(hidden&&d.activeElement===b&&!block)focusMenu();\n  b.hidden=hidden;b.toggleAttribute('data-ci-no-motion',motionOff());b.style.setProperty('--ci-top-obstacle',`${shift}px`);\n };\n const queue=()=>{if(!frame)frame=w.requestAnimationFrame(sync);};\n const resize=()=>{measure();queue();};\n b.addEventListener('click',()=>{\n  focusMenu();returning=true;sync();\n  w.scrollTo({top:0,behavior:motionOff()?'instant':'smooth'});\n  // A user interruption must not hide the control forever.\n  w.setTimeout(()=>{returning=false;queue();},900);\n });\n w.addEventListener('scroll',queue,{passive:true});w.addEventListener('resize',resize,{passive:true});\n reduced.addEventListener('change',queue);\n if(typeof ResizeObserver==='function')new ResizeObserver(resize).observe(menu);\n const watch=new MutationObserver(()=>{label();queue();});\n watch.observe(html,{attributes:true,attributeFilter:['lang','class','data-motion','data-ci-home-motion','data-explorer-motion']});\n watch.observe(body,{attributes:true,attributeFilter:['class','data-motion','data-ci-home-motion','data-explorer-motion']});\n new MutationObserver(records=>{\n  if(records.some(r=>r.type==='attributes'?r.target.matches(obstacles)||r.target.matches('dialog,[aria-modal],#drawer,button.explorer-motion'):[...r.addedNodes,...r.removedNodes].some(n=>n.nodeType===1&&(n.matches(obstacles)||n.querySelector(obstacles)))))queue();\n }).observe(body,{subtree:true,childList:true,attributes:true,attributeFilter:['open','hidden','aria-hidden','aria-modal','class','aria-pressed']});\n measure();sync();\n})();\n",CSS="[data-ci-back-top][hidden]{display:none!important}\n[data-ci-back-top]{position:fixed;z-index:90;inset:auto max(14px,env(safe-area-inset-right)) calc(14px + env(safe-area-inset-bottom) + var(--ci-top-obstacle,0px)) auto;box-sizing:border-box;display:grid;place-items:center;width:50px;height:50px;margin:0;padding:0;border:1px solid #abb8a7;border-radius:50%;background:#243c2b;color:#fff;box-shadow:0 5px 18px #17231b40;font:700 26px/1 system-ui,sans-serif;cursor:pointer;transition:background-color .2s ease}\n[data-ci-back-top]:hover{background:#39563f}\n[data-ci-back-top]:focus-visible{outline:3px solid #a34a15;outline-offset:3px}\n[data-ci-back-top][data-ci-no-motion]{transition:none}\n@media (prefers-reduced-motion:reduce){[data-ci-back-top]{transition:none}}\n";
const uiPaths=new Map([[SCRIPT,['application/javascript; charset=utf-8',JS]],[STYLE,['text/css; charset=utf-8',CSS]]]);
const encoder=new TextEncoder();
export function scrollAsset(request){
 const u=new URL(request.url);
 if(!['GET','HEAD'].includes(request.method)||u.search||!uiPaths.has(u.pathname))return null;
 const [type,body]=uiPaths.get(u.pathname);
 return new Response(request.method==='HEAD'?null:body,{headers:{
  'Content-Type':type,'Content-Length':String(encoder.encode(body).length),
  'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'
 }});
}
export function scrollPage(request,response){
 if(request.method!=='GET'||response.status!==200||!/^text\/html\b/i.test(response.headers.get('content-type')||'')||
    response.headers.has('content-range')||/\battachment\b/i.test(response.headers.get('content-disposition')||''))return false;
 let path=new URL(request.url).pathname;
 if(/[%\\]|\/\//.test(path))return false;
 if(path.startsWith('/ai-advocate-evidence-lab/'))path=path.slice('/ai-advocate-evidence-lab'.length);
 if(path.startsWith('/web/'))path=path.slice('/web'.length);
 if(/^\/(?:snapshot|api|documents|private|intake|admin|assets|data)(?:\/|$)/i.test(path))return false;
 return path==='/'||/\.html$/i.test(path)||!path.split('/').filter(Boolean).at(-1)?.includes('.');
}
const articleNavPaths=new Set(["/news/04082026-010.html","/news/07082026-011.html","/news/11092026-013.html","/news/15082026-012.html","/news/20072026-001.html","/news/22072026-002.html","/news/23072026-004.html","/news/24072026-005.html","/news/24072026-006.html","/news/25072026-007.html","/news/28072026-009.html","/zpravy/04082026-010.html","/zpravy/07082026-011.html","/zpravy/11092026-013.html","/zpravy/15082026-012.html","/zpravy/20072026-001.html","/zpravy/22072026-002.html","/zpravy/23072026-004.html","/zpravy/24072026-005.html","/zpravy/24072026-006.html","/zpravy/25072026-007.html","/zpravy/28072026-009.html"]);
function articleNavLanguage(request){
 let path=new URL(request.url).pathname;
 if(path.startsWith('/ai-advocate-evidence-lab/'))path=path.slice('/ai-advocate-evidence-lab'.length);
 if(path.startsWith('/web/'))path=path.slice('/web'.length);
 return articleNavPaths.has(path)?(path.startsWith('/news/')?'en':'cs'):null;
}
export function attachGlobalScroll(rewriter,request,response){
 if(!scrollPage(request,response))return rewriter;
 let hasScript=false,hasStyle=false,withBody=false,withHtml=false,emitted=false;
 const language=articleNavLanguage(request), navLinks=new Set(), origin=new URL(request.url).origin;
 let articleBase=new URL(request.url),hasBase=false;
 if(language){
  rewriter.on('base[href]',{element(el){if(!hasBase){hasBase=true;try{articleBase=new URL(el.getAttribute('href'),request.url);}catch{}}}});
  rewriter.on('a[href]',{element(el){try{const u=new URL(el.getAttribute('href'),articleBase);if(u.origin!==origin)return;let p=u.pathname.replace(/\/index\.html$/,'/');
   if(p.startsWith('/ai-advocate-evidence-lab/'))p=p.slice('/ai-advocate-evidence-lab'.length);
   if(p.startsWith('/web/'))p=p.slice('/web'.length);
   if((p==='/explorer/'||p==='/chronology/')&&(!u.searchParams.has('lang')||u.searchParams.get('lang')===language))navLinks.add(p);}catch{}}});
 }
 const exactSrc=(v,w)=>v===w; // same-origin absolute path, not untrusted URLs
 rewriter.on('script[src]',{element(el){if(exactSrc(el.getAttribute('src'),SCRIPT))hasScript=true;}});
 rewriter.on('link[href]',{element(el){if(exactSrc(el.getAttribute('href'),STYLE))hasStyle=true;}});
 const markup=()=>{if(emitted)return '';emitted=true;
 const missing=language&&[['/explorer/',language==='cs'?'Spisovna':'Case explorer'],['/chronology/',language==='cs'?'Chronologie':'Chronology']].filter(([p])=>!navLinks.has(p));
 const nav=missing?.length?'<nav class="nav" data-ci-evidence-nav="r8.1" aria-label="'+(language==='cs'?'Doklady a souvislosti':'Evidence and context')+'">'+missing.map(([p,label])=>'<a href="'+p+'?lang='+language+'">'+label+'</a>').join(' · ')+'</nav>':'';
 return nav+(hasStyle?'':'<link rel="stylesheet" href="'+STYLE+'" data-ci-scroll-style="r8.1">')+(hasScript?'':'<script src="'+SCRIPT+'" defer data-ci-scroll-runtime="r8.1"></script>');};
 rewriter.on('html',{element(){withHtml=true;}});
 rewriter.on('body',{element(el){withBody=true;el.onEndTag(end=>{const value=markup();if(value)end.before(value,{html:true});});}});
 // Some historical pages omit an explicit </body>; Chromium parses trailing
 // link/script tags in the body. Never inject into fragments without a body.
 rewriter.onDocument({end(end){if(withBody||withHtml){const value=markup();if(value)end.append(value,{html:true});}}});
 return rewriter;
}
