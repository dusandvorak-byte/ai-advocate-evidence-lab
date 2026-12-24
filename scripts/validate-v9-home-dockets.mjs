// Reviewed V9 home accordion: validate real controls, same-origin sources,
// route bindings and evidence reader placement, not superseded display claims.
// This is a fail-closed source seam check for the current bundled generator.
function requireTokens(script, checks) {
  for (const [label, token] of checks) {
    if (!script.includes(token)) throw new Error('V9-HOME-DOCKETS: '+label);
  }
}
export function validateV9HomeDockets(script) {
  requireTokens(script, [
    ['court label, CS', 'Soudní a předžalobní řízení · ověřený archiv'],
    ['court label, EN', 'Courts and pre-litigation proceedings · verified archive'],
    ['Godot label, CS', 'Godot online – listiny státu a veřejných institucí od 1. května 2026'],
    ['Godot label, EN', 'Godot online – records from state and public institutions since 1 May 2026'],
    ['Slalom label, CS', 'Justiční slalom · podání podle adresátů od 1. července 2026'],
    ['Slalom label, EN', 'Justice Slalom · filings by recipient since 1 July 2026'],
    ['primary home section', 'x.id="live-dockets"'],
    ['real court disclosure', 'N.id="active-court-proceedings"'],
    ['real Godot disclosure', 'F=document.querySelector(".state-love-shell"),L=F?.querySelector(".state-love-panel")'],
    ['real Slalom disclosure', 'V=document.getElementById("justicni-slalom")'],
    ['exact three controls and associated disclosure targets', 'K=[{key:"courts",title:se,target:N},{key:"godot",title:pe,target:L},{key:"slalom",title:e?"Justice Slalom · filings by recipient since 1 July 2026":"Justiční slalom · podání podle adresátů od 1. července 2026",target:V}]'],
    ['real navigation controls', 'Z.className="docket-bar-stack",Z.setAttribute("role","navigation")'],
    ['interactive accessible controls', 't.dataset.docketTarget=n.key,t.setAttribute("aria-expanded","false"),n.target.id||(n.target.id="evidence-home-"+n.key),t.setAttribute("aria-controls",n.target.id)'],
    ['accordion opens one actual target', 'K.forEach(d=>{d.target.open=!1}),c||(n.target.open=!0)'],
    ['collapsed initially and updates on toggle', 'K.forEach(n=>{n.target.open=!1,n.target.addEventListener("toggle",te)})'],
    ['stack includes actual three sections', 'x.append(Z,X),F&&x.append(F),he&&x.append(he)'],
    ['home placement', 'be.insertAdjacentElement("afterend",x)'],
    ['same-origin, language-aware Explorer route', 'O=n=>"/explorer/?view="+n+"&lang="+j'],
    ['court Explorer link', 'Y.append(ae("courts"))'],
    ['Godot and Slalom Explorer links', 'for(const[n,t]of[["godot",L],["slalom",V]])'],
    ['evidence link attached to the control body', 'c.append(ae(n),document.createTextNode('],
    ['canonical register acquired through existing Explorer', 'Promise.all([import("/explorer/registry.mjs"),import("/explorer/thematic.mjs")]).then(async([n,t])=>({docs:await n.acquire(),thematic:t}))'],
    ['verified court thematic data', 'await t.acquireThematic("courts",n)'],
    ['fails closed missing court source metadata', 'if(!c.archivalEdition||!c.courtTableContract||!c.nszProvenance)throw Error("Missing verified court metadata")'],
    ['all-date Godot/Slalom catalogue source', 'E=y.archiveDocs(n,z).length;if(!E)throw Error("Missing canonical archive")'],
  ]);
  for (const obsolete of ['Předžalobní řízení on-line od 1. května 2026','Státní láska online od 1. května 2026','home-rollup-link godot']) {
    if (script.includes(obsolete)) throw new Error('V9-HOME-DOCKETS: obsolete or link-only control: '+obsolete);
  }
}

export function validateV9CourtReader(script) {
  validateV9HomeDockets(script);
  requireTokens(script, [
    ['court table layout', 'y.className="active-courts-table"'],
    ['source-backed branch associations', 'U=new Map(c.branches.map(o=>[o.id,{groups:o.groups,external_archive_url:o.archive'],
    ['canonical court branches', 'const d={rows:c.branches,table_contract:c.courtTableContract}'],
    ['canonical NSZ groups provenance', 'g={groups:c.nszGroups,counts:{total:c.nszGroups.reduce((o,s)=>o+s.items.length,0)},provenance_note_en:c.nszProvenance.en,provenance_note_cs:c.nszProvenance.cs}'],
    ['NSZ grouped chronology', 'for(const A of g.groups||[])'],
    ['NSZ panel', 'a.className="active-nsz-timeline"'],
    ['NSZ panel opens in full-width evidence reader', 's=a,a.open=!0,m.hidden=!0'],
    ['selected evidence reader identity', 'r.className="active-court-selected-documents",r.id="court-archive-evidence"'],
    ['evidence reader inside courts, not extra parent table rows', 'y.append(ge),z.append(y),B.append(z,r)'],
    ['NSZ evidence button in fifth column', 'J.append(a),a.addEventListener("click",()=>ye(a,s,'],
    ['other evidence button in fifth column', 'J.append(p),p.addEventListener("click",()=>ye(p,a,'],
    ['exact five court columns only', 'u.append(l,xe,ze,ne,J),ge.append(u)'],
    ['case publication groups', 'A.className="active-case-publication-groups"'],
    ['case publication selection', 'U.get(o.id)'],
    ['individual case archive, not generic home', 'i.href=$.external_archive_url'],
    ['source institution and reference', 'b.textContent=`${f.date} · ${f.institution} · ${f.reference}`'],
    ['relationship is explicit or clearly qualified', 'Výslovná značka kauzy v registru'],
    ['context not falsely asserted as legal link', 'Historický kontext; právní vazba nedoložena'],
    ['no archive completeness claim on failure', 'Archiv se nyní nepodařilo ověřit. Použijte Spisovnu; úplnost není potvrzena.'],
  ]);
  if (/\.href\s*=\s*["']https:\/\/www\.konopijelek\.cz\/?["']/.test(script)) {
    throw new Error('V9-HOME-DOCKETS: generic homepage link is not case evidence');
  }
  if (script.includes("const extendedRow = document.createElement('tr')") || script.includes('tbody.append(extendedRow)')) {
    throw new Error('V9-HOME-DOCKETS: publication rows leak into parent court table');
  }
}
