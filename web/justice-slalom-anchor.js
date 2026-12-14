// Reveal a specific filing when an evidentiary detail page links back to it.
// Does not navigate externally or modify evidence data.
(() => {
  function revealLinkedFiling() {
    const raw = window.location.hash.slice(1);
    if (!raw) return;
    let targetId;
    try { targetId = decodeURIComponent(raw); } catch { return; }
    const target = document.getElementById(targetId);
    const disclosure = target?.closest('details[data-justice-slalom]');
    if (!disclosure) return;
    disclosure.open = true;
    target.scrollIntoView({ block: 'center' });
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', revealLinkedFiling, { once: true });
  } else {
    revealLinkedFiling();
  }
  window.addEventListener('hashchange', revealLinkedFiling);
})();

// Optional independent view; failed fetch/import leaves the static archive intact.
(() => {
  const script=document.currentScript;
  if(!script?.src)return;
  const base=new URL('.',script.src);
  const start=()=>{import(new URL('justice-slalom-live.mjs',base).href).then(m=>m.installSlalomProjection(base)).catch(error=>console.warn('JUSTICE_SLALOM_READONLY_UNAVAILABLE',error.message));};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});
  else start();
})();
