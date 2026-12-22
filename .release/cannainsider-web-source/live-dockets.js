// Only these three previously verified canonical registry IDs have broken
// historical Godot article fragments; point to their live registry detail.
// The public Explorer still validates its complete canonical registry before
// opening a document. Other links, chronology, and source URLs stay intact.
function repairKnownGodotFallbackLinks(root, origin) {
  const ids = new Set([
    'doc-cz-dd-2026-08-15-zadost-soucinnost-osz-prostejov',
    'doc-cz-dd-2026-08-15-seste-doplneni-predzalobni-vyzvy-nsz',
    'doc-cz-dd-2026-08-15-doplneni-dohledu-vsz-praha-olomouc'
  ]);
  const articlePath = '/zpravy/04082026-010.html';
  for (const link of root.querySelectorAll('a[href]')) {
    let url;
    try { url = new URL(link.getAttribute('href'), origin + '/'); }
    catch { continue; }
    if (url.origin !== origin || url.pathname !== articlePath || url.search) continue;
    const id = url.hash.slice(1);
    if (ids.has(id)) link.setAttribute('href', '/explorer/?view=all#' + id);
  }
}

(async () => {
  // Repair before any network fetch; archived views can be unavailable.
  repairKnownGodotFallbackLinks(document, location.origin);
  // The retained offline shell has 197 historical rows, not today's intake.
  // Never label every recorded document as a decision or count an absent view.
  for (const counter of document.querySelectorAll('[data-state-document-count]')) {
    const label=counter.parentElement?.querySelector('span');
    if (!label) continue;
    if (counter.textContent.trim()==='197') {
      label.textContent=document.documentElement.lang==='en'
        ? 'Historical fallback chronology (197 rows), not the current register.'
        : 'Historický záložní přehled (197 řádků), nikoli počet listin v živém registru.';
    } else {
      label.textContent=document.documentElement.lang==='en'
        ? 'Records in the displayed Godot chronology, not a count of decisions.'
        : 'Listiny ve zobrazené chronologii Godot, nikoli počet rozhodnutí.';
    }
  }

  const isEnglish = document.documentElement.lang === 'en';
  const ensureStylesheet = href => {
    if (document.querySelector(`link[href="${href}"]`)) return;
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = href;
    document.head.append(link);
  };
  const cssHref = 'home-rollups.css';
  const liveDocketsCssHref = 'live-dockets.css';
  ensureStylesheet(`/ai-advocate-evidence-lab/${cssHref}`);
  ensureStylesheet(`/ai-advocate-evidence-lab/${liveDocketsCssHref}`);

  const brandSubtitle = document.querySelector('.masthead .brand span');
  if (brandSubtitle) {
    brandSubtitle.textContent = isEnglish
      ? 'Evidence reporter on state conduct, corruption and cannabis policy'
      : 'Reportér důkazů kartelu, korupce a zločinů státu ve věci konopí';
  }

  // These are the exact same public modules as Spisovna: no second dataset.
  const language = isEnglish ? 'en' : 'cs';
  const explorer = key => '/explorer/?view='+key+'&lang='+language;
  let authoritative;
  const sharedSources = () => authoritative ??= Promise.all([
    import('/explorer/registry.mjs'), import('/explorer/thematic.mjs')
  ]).then(async ([registry, thematic]) => ({docs: await registry.acquire(), thematic})).catch(error => {
    authoritative = undefined;
    throw error;
  });
  const readerLink = key => {
    const link = document.createElement('a');
    link.href=explorer(key);
    link.textContent=isEnglish?'Open the matching view in the Evidence Explorer →':'Otevřít stejný pohled ve Spisovně →';
    return link;
  };
  const courtTitle = isEnglish
    ? 'Courts and pre-litigation proceedings · verified archive'
    : 'Soudní a předžalobní řízení · ověřený archiv';

  const fallbackDockets = document.getElementById('live-dockets');
  document.querySelector('.nav .nav-courts')?.remove();
  document.querySelector('.godot-rollup')?.remove();
  document.querySelector('.godot-rollup-link')?.remove();

  const leadSection = document.querySelector('.news-lead');
  const legacyLeadRollup = document.querySelector('.lead-rollup');
  const embeddedLeadCard = legacyLeadRollup?.querySelector('.lead-card');
  if (leadSection && embeddedLeadCard) leadSection.replaceChildren(embeddedLeadCard.cloneNode(true));
  else legacyLeadRollup?.remove();
  document.querySelector('.lead-rollup-link')?.remove();
  document.querySelector('.newsroom-alert')?.remove();

  const summaryMarkup = title =>
    `<span class="rollup-title">${title}</span><span class="rollup-prompt">${isEnglish ? 'read as an investigation with love' : 'číst jako investigativu s láskou'}</span><span class="rollup-heart" aria-hidden="true">❤️</span><b class="rollup-action">${isEnglish ? 'Expand ↓' : 'Rozbalit ↓'}</b>`;

  const wrapper = document.createElement('section');
  wrapper.id = 'live-dockets';
  wrapper.className = 'live-dockets home-rollup-stack home-rollup-stack-primary has-docket-controls';
  wrapper.setAttribute('aria-label', isEnglish ? 'Primary evidence entries' : 'Hlavní důkazní vstupy');

  const courtShell = document.createElement('section');
  courtShell.className = 'justice-slalom-shell court-docket-shell';
  const courtDetails = document.createElement('details');
  courtDetails.id = 'active-court-proceedings';
  courtDetails.className = 'home-rollup justice-slalom court-docket-panel docket-controlled';
  const courtSummary = document.createElement('summary');
  courtSummary.innerHTML = summaryMarkup(courtTitle);
  courtDetails.append(courtSummary);

  const courtBody = document.createElement('div');
  courtBody.className = 'justice-slalom-body active-courts-body';
  const intro = document.createElement('p');
  intro.className = 'justice-slalom-intro';
  intro.append(readerLink('courts'));
  const scope = document.createElement('p');
  scope.className = 'justice-slalom-intro';
  scope.setAttribute('role','status');
  scope.textContent = isEnglish?'Open to load the independently verified archive.':'Rozbalením načtete archiv ověřený proti veřejnému registru.';
  courtBody.append(intro,scope);
  courtDetails.append(courtBody);
  courtShell.append(courtDetails);
  let courtRendered=false, courtLoading=false;
  async function renderVerifiedCourts() {
    if(courtRendered||courtLoading)return;
    courtLoading=true;
    scope.textContent=isEnglish?'Verifying archive…':'Ověřuji archiv…';
    try {
      const {docs,thematic}=await sharedSources();
      const verified=await thematic.acquireThematic('courts',docs);
      if(!verified.archivalEdition||!verified.courtTableContract||!verified.nszProvenance)throw Error('Missing verified court metadata');
      const courtRegistry={rows:verified.branches,table_contract:verified.courtTableContract};
      const nszTimeline={groups:verified.nszGroups,counts:{total:verified.nszGroups.reduce((total,x)=>total+x.items.length,0)},
        provenance_note_en:verified.nszProvenance.en,provenance_note_cs:verified.nszProvenance.cs};
      const publicationRows=new Map(verified.branches.map(x=>[x.id,{groups:x.groups,external_archive_url:x.archive,
        counts:{total:x.groups.reduce((total,g)=>total+g.items.length,0)}}]));
      const archivedCount=verified.branches.reduce((n,x)=>n+x.groups.reduce((total,g)=>total+g.items.length,0),0);
      scope.textContent=isEnglish
        ? `${verified.branches.length} archived branches · ${archivedCount} listed associations, not a census of active proceedings or of distinct records. Only an explicit canonical case ID establishes the registry relationship; all other records are shown as context. NSZ: ${nszTimeline.counts.total} entries including archival references.`
        : `${verified.branches.length} archivních větví · ${archivedCount} přiřazení, nikoli soupis všech aktivních řízení ani počet různých listin. Vazbu dokládá výslovná značka kauzy v registru; ostatní záznamy jsou zde jako kontext. NSZ: ${nszTimeline.counts.total} položek včetně archivních odkazů.`;
  const scroll = document.createElement('div');
  scroll.className = 'justice-slalom-scroll active-courts-scroll';
  const table = document.createElement('table');
  table.id = isEnglish ? 'active-courts-table-en' : 'active-courts-table';
  table.className = 'active-courts-table';
  const headers = [...(isEnglish ? courtRegistry.table_contract.columns_en : courtRegistry.table_contract.columns_cs)];
  headers[0]=isEnglish?'Archived proceeding and recorded status':'Archivované řízení a doložený stav';
  headers[headers.length-1]=isEnglish?'Archived sources and context':'Archivované zdroje a kontext';
  const thead = document.createElement('thead');
  const headerRow = document.createElement('tr');
  headers.forEach(label => {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = label;
    headerRow.append(th);
  });
  thead.append(headerRow);
  table.append(thead);
  const tbody = document.createElement('tbody');
  // One full-width document reader below the table, inside Active Courts.
  // Evidence buttons remain in each court's final column.
  const selectedDocuments = document.createElement('section');
  selectedDocuments.className = 'active-court-selected-documents';
  selectedDocuments.id='court-archive-evidence';
  selectedDocuments.hidden = true;
  let activeEvidenceButton = null;
  const showEvidence = (button, content, title) => {
    if (activeEvidenceButton === button && !selectedDocuments.hidden) {
      selectedDocuments.hidden = true;
      selectedDocuments.replaceChildren();
      button.setAttribute('aria-expanded', 'false');
      activeEvidenceButton = null;
      return;
    }
    if (activeEvidenceButton) activeEvidenceButton.setAttribute('aria-expanded', 'false');
    const heading = document.createElement('h3');
    heading.className = 'active-court-evidence-heading';
    heading.textContent = title;
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'active-court-evidence-close';
    close.textContent = isEnglish ? 'Close document lists ↑' : 'Zavřít seznamy listin ↑';
    close.addEventListener('click', () => {
      selectedDocuments.hidden = true;
      selectedDocuments.replaceChildren();
      button.setAttribute('aria-expanded', 'false');
      activeEvidenceButton = null;
      button.focus({preventScroll:true});
    });
    selectedDocuments.replaceChildren(heading, close, content);
    selectedDocuments.hidden = false;
    activeEvidenceButton = button;
    button.setAttribute('aria-expanded', 'true');
    close.focus({preventScroll:true});
    selectedDocuments.scrollIntoView({block:'nearest',behavior:'instant'});
  };

  const appendLinks = (cell, links, extraClass = '') => {
    if (!Array.isArray(links) || !links.length) return;
    const box = document.createElement('div');
    box.className = `active-court-links ${extraClass}`.trim();
    links.forEach(item => {
      const a = document.createElement('a');
      a.href = item.href;
      a.textContent = isEnglish ? item.label_en : item.label_cs;
      if (/^https:\/\//i.test(item.href)) {
        a.target = '_blank';
        a.rel = 'noopener';
      }
      box.append(a);
    });
    cell.append(box);
  };

  courtRegistry.rows.forEach(row => {
    let nszDetail = null;
    const mediaLinks=row.media_links?.length??0;
    const tr = document.createElement('tr');
    tr.dataset.courtDocketId = row.id;

    const merit = document.createElement('td');
    const heading = document.createElement('strong');
    heading.className = 'active-court-heading';
    heading.textContent = `${isEnglish ? row.court_en : row.court_cs} · ${row.reference}`;
    const annotation = document.createElement('p');
    annotation.textContent = isEnglish ? row.merit_en : row.merit_cs;
    merit.append(heading, annotation);

    if (row.timeline_asset) {
      const disclosure = document.createElement('details');
      disclosure.className = 'active-nsz-timeline';
      const summary = document.createElement('summary');
      const count = nszTimeline?.counts?.total;
      summary.textContent = isEnglish
        ? `Show recorded NSZ documents, my filings and archival references${Number.isInteger(count) ? ` (${count})` : ''} ↓`
        : `Rozbalit listiny NSZ, moje podání a archivní záznamy${Number.isInteger(count) ? ` (${count})` : ''} ↓`;
      disclosure.append(summary);
      if (nszTimeline.groups.length) {
        for (const group of nszTimeline.groups || []) {
          const section = document.createElement('section');
          section.className = 'active-nsz-group';
          const heading = document.createElement('h4');
          heading.textContent = `${isEnglish ? group.title_en : group.title_cs} · ${group.items.length}`;
          section.append(heading);
          const list = document.createElement('ol');
          for (const item of group.items) {
            const li = document.createElement('li');
            const stamp = document.createElement('strong');
            stamp.textContent = `${item.date} · ${item.reference || '–'} · `;
            li.append(stamp);
            const title = isEnglish ? (item.description_en || item.title_cs) : item.title_cs;
            if (item.href) {
              const link = document.createElement('a');
              link.href = item.href;
              link.textContent = title;
              li.append(link);
              const format = document.createElement('small');
              format.textContent = item.link_kind === 'pdf'
                ? (isEnglish ? ' · PDF document' : ' · Dokument v PDF')
                : item.link_kind === 'archive'
                  ? (isEnglish ? ' · Archive report (not a standalone filing PDF)' : ' · Archivní článek (nikoli samostatné PDF podání)')
                  : (isEnglish ? ' · Evidence page' : ' · Evidenční stránka');
              li.append(format);
            } else {
              li.append(document.createTextNode(title));
              const missing = document.createElement('small');
              missing.textContent = isEnglish ? ' · No public file on record' : ' · Veřejný soubor není doložen';
              li.append(missing);
            }
            list.append(li);
          }
          section.append(list);
          disclosure.append(section);
        }
        const provenance = document.createElement('p');
        provenance.className = 'active-nsz-provenance';
        provenance.textContent = isEnglish ? nszTimeline.provenance_note_en : nszTimeline.provenance_note_cs;
        disclosure.append(provenance);
      } else {
        const missing = document.createElement('p');
        missing.textContent = isEnglish
          ? 'The document chronology could not be loaded; use the NSZ case archive link.'
          : 'Chronologii se nepodařilo načíst; použijte odkaz na archiv kauzy NSZ.';
        disclosure.append(missing);
      }
      nszDetail = disclosure;
      // The exact independently verified NSZ edition, including archival context.
      disclosure.open = true;
      summary.hidden = true;
    }

    const remedy = document.createElement('td');
    remedy.textContent = isEnglish ? row.remedy_en : row.remedy_cs;

    const supreme = document.createElement('td');
    supreme.textContent = isEnglish ? row.supreme_en : row.supreme_cs;

    const media = document.createElement('td');
    const mediaText = document.createElement('p');
    mediaText.textContent = isEnglish ? row.media_en : row.media_cs;
    media.append(mediaText);
    appendLinks(media, mediaLinks?row.links.slice(-mediaLinks):[], 'active-court-media-links');

    const published = document.createElement('td');
    appendLinks(published, mediaLinks?row.links.slice(0,-mediaLinks):row.links);
    if (nszDetail) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'active-case-publications-toggle';
      const count = nszTimeline?.counts?.total;
      button.textContent = isEnglish
        ? `NSZ documents, submissions and archive (${count}) ↓`
        : `Listiny NSZ, podání a archiv (${count}) ↓`;
      button.setAttribute('aria-expanded','false');
      button.setAttribute('aria-controls',selectedDocuments.id);
      published.append(button);
      button.addEventListener('click', () => showEvidence(
        button, nszDetail,
        isEnglish ? `NSZ: ${count} archive entries` : `NSZ: ${count} archivních položek`
      ));
    }

    const publication = publicationRows.get(row.id);
    if (publication && !nszDetail) {
      // Lists are opened in the full-width reader, never extra table rows.
      // itself inside the existing Active Courts top-level roll-up.  Never
      // create additional table rows for a long list of submissions.
      const details = document.createElement('details');
      details.className = 'active-case-publications';
      const summary = document.createElement('summary');
      summary.className = 'active-case-publications-toggle';
      summary.hidden = true;
      summary.textContent = isEnglish
        ? `Archived sources and context (${publication.counts.total}) ↓`
        : `Archivní zdroje a kontext (${publication.counts.total}) ↓`;
      details.append(summary);

      const panel = document.createElement('div');
      panel.className = 'active-case-publications-panel';
      const externalLabel = document.createElement('p');
      externalLabel.className = 'active-case-external-source';
      externalLabel.append(document.createTextNode(isEnglish
        ? 'External case archive on Konopí je lék.cz (Cannabis is The Cure.cz): '
        : 'Externí archiv kauzy na Konopí je lék.cz (Cannabis is The Cure.cz): '));
      if (publication.external_archive_url) {
        const external = document.createElement('a');
        external.href = publication.external_archive_url;
        external.textContent = 'Konopí je lék.cz ↗';
        external.target = '_blank';
        external.rel = 'noopener';
        externalLabel.append(external);
      }
      panel.append(externalLabel);

      const groups = document.createElement('div');
      groups.className = 'active-case-publication-groups';
      for (const group of publication.groups || []) {
        const section = document.createElement('section');
        const heading = document.createElement('h4');
        heading.textContent = `${isEnglish ? group.label_en : group.label_cs} (${group.items.length})`;
        section.append(heading);
        const list = document.createElement('ol');
        for (const item of group.items || []) {
          const li = document.createElement('li');
          const link = document.createElement('a');
          link.href = item.href;
          link.textContent = `${item.date} · ${item.institution} · ${item.reference}`;
          if (/^https:\/\//i.test(item.href)) {
            link.target = '_blank';
            link.rel = 'noopener';
          }
          const scope = document.createElement('small');
          const direct=item.doc?.caseIds?.some(id=>row.case_ids.includes(id));
          scope.textContent=direct
            ? (isEnglish?' · Explicit registry case ID':' · Výslovná značka kauzy v registru')
            : (isEnglish?' · Historical context; legal link not established':' · Historický kontext; právní vazba nedoložena');
          li.append(link,scope);
          list.append(li);
        }
        if (!group.items?.length) {
          const empty = document.createElement('p');
          empty.textContent = isEnglish
            ? 'No directly published documents are recorded.'
            : 'Nejsou evidovány přímo zveřejněné dokumenty.';
          section.append(empty);
        }
        section.append(list);
        groups.append(section);
      }
      panel.append(groups);
      details.append(panel);
      details.open = true;
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'active-case-publications-toggle';
      button.textContent = isEnglish
        ? `Document lists (${publication.counts.total}) ↓`
        : `Seznamy listin (${publication.counts.total}) ↓`;
      button.setAttribute('aria-expanded', 'false');
      button.setAttribute('aria-controls',selectedDocuments.id);
      published.append(button);
      button.addEventListener('click', () => showEvidence(
        button, details,
        `${isEnglish ? row.court_en : row.court_cs} · ${row.reference}`
      ));
    }
    tr.append(merit, remedy, supreme, media, published);
    tbody.append(tr);
  });
  table.append(tbody);
  scroll.append(table);
  courtBody.append(scroll, selectedDocuments);
      courtRendered=true;
    } catch (error) {
      scope.textContent=isEnglish?'The archive could not be verified now. Use the Evidence Explorer; completeness is not established.'
        :'Archiv se nyní nepodařilo ověřit. Použijte Spisovnu; úplnost není potvrzena.';
      console.warn('COURT_ARCHIVE_UNVERIFIED',error?.name||'Error');
    } finally {courtLoading=false;}
  }
  courtDetails.addEventListener('toggle',()=>{if(courtDetails.open)renderVerifiedCourts();});

  const godotTitle = isEnglish
    ? "Godot online – records from state and public institutions since 1 May 2026"
    : 'Godot online – listiny státu a veřejných institucí od 1. května 2026';
  const stateLoveShell = document.querySelector('.state-love-shell');
  const stateLove = stateLoveShell?.querySelector('.state-love-panel');
  if (stateLove) {
    stateLove.classList.add('docket-controlled');
    const title = stateLove.querySelector('.rollup-title');
    const prompt = stateLove.querySelector('.rollup-prompt');
    const action = stateLove.querySelector('.rollup-action');
    if (title) title.textContent = godotTitle;
    if (prompt) prompt.textContent = isEnglish ? 'read as an investigation with love' : 'číst jako investigativu s láskou';
    if (action) action.textContent = isEnglish ? 'Expand ↓' : 'Rozbalit ↓';
    stateLoveShell.setAttribute('aria-label', isEnglish ? 'Godot online – State Love Time' : 'Godot online – Státu lásky čas');
  }

  const slalom = document.getElementById('justicni-slalom');
  const slalomShell = slalom?.closest('.justice-slalom-shell');
  if (slalom) slalom.classList.add('docket-controlled');

  const controls = document.createElement('div');
  controls.className = 'docket-bar-stack';
  controls.setAttribute('role', 'navigation');
  controls.setAttribute('aria-label', isEnglish ? 'Evidence sections' : 'Důkazní sekce');

  const specs = [
    {
      key: 'courts',
      title: courtTitle,
      target: courtDetails
    },
    {
      key: 'godot',
      title: godotTitle,
      target: stateLove
    },
    {
      key: 'slalom',
      title: isEnglish ? 'Justice Slalom · filings by recipient since 1 July 2026' : 'Justiční slalom · podání podle adresátů od 1. července 2026',
      target: slalom
    }
  ].filter(spec => spec.target);

  const controlsByKey = new Map();
  specs.forEach(spec => {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'docket-control';
    button.dataset.docketTarget = spec.key;
    button.setAttribute('aria-expanded', 'false');
    if(!spec.target.id)spec.target.id='evidence-home-'+spec.key;
    button.setAttribute('aria-controls',spec.target.id);
    button.innerHTML = summaryMarkup(spec.title);
    controls.append(button);
    controlsByKey.set(spec.key, button);
    button.addEventListener('click', () => {
      const wasOpen = spec.target.open;
      specs.forEach(other => { other.target.open = false; });
      if (!wasOpen) spec.target.open = true;
      syncControls();
      if (!wasOpen) wrapper.scrollIntoView({block:'start',behavior:document.body.dataset.ciHomeMotion==='on'&&!matchMedia('(prefers-reduced-motion: reduce)').matches?'smooth':'instant'});
    });
  });

  const syncControls = () => {
    specs.forEach(spec => {
      const button = controlsByKey.get(spec.key);
      if (!button) return;
      const open = Boolean(spec.target.open);
      button.setAttribute('aria-expanded', String(open));
      button.classList.toggle('is-open', open);
      const action = button.querySelector('.rollup-action');
      if (action) action.textContent = open
        ? (isEnglish ? 'Close ↑' : 'Zavřít ↑')
        : (isEnglish ? 'Expand ↓' : 'Rozbalit ↓');
    });
  };
  specs.forEach(spec => {
    spec.target.open = false;
    spec.target.addEventListener('toggle', syncControls);
  });
  syncControls();
  // The rendered date-limited projections remain intact; link to the live
  // all-date catalogue separately so the two populations are not confused.
  for(const [key,panel] of [['godot',stateLove],['slalom',slalom]]){
    if(!panel)continue;
    if(key==='godot'){
      // Stop only this enhanced panel from matching the existing legacy
      // operations-state rewrite. Leave its other crosslinks and the church intact.
      panel.querySelector(':scope > summary .rollup-title')?.classList.replace('rollup-title','home-evidence-native-title');
      const legacyIntro=panel.querySelector(':scope > .justice-slalom-intro');
      const liveIntro=panel.querySelector(':scope > .justice-slalom-body > .justice-slalom-intro');
      const rows=panel.querySelectorAll('table.state-love-table tbody > tr').length;
      if(liveIntro&&rows){
        // Only a duplicate generated fallback is superseded; never hide a lone intro.
        legacyIntro?.remove();liveIntro.classList.replace('justice-slalom-intro','home-evidence-summary');
        const showActualRows=()=>{
          const n=panel.querySelectorAll('table.state-love-table tbody tr').length;
          if(!n)return;
          liveIntro.textContent=isEnglish
            ? `${n} records in this Godot table from 1 May 2026, newest first. This is not a count of decisions.`
            : `${n} listin v této tabulce Godotu od 1. května 2026, nejnovější nahoře. Nejde o počet rozhodnutí.`;
        };
        showActualRows();
        panel.addEventListener('toggle',()=>{if(panel.open)showActualRows();});
      }
    }
    const hint=document.createElement('p');hint.className='home-evidence-summary';
    hint.append(readerLink(key),document.createTextNode(isEnglish
      ? ' The table below has the stated time and evidence limits. The Explorer also shows the full catalogue, including unconfirmed dates or recipients.'
      : ' Tabulka níže má uvedené období a omezení. Spisovna ukazuje také úplný katalog, včetně listin bez potvrzeného data nebo adresáta.'));
    const count=document.createElement('span');count.setAttribute('role','status');
    hint.append(document.createElement('br'),count);
    const attachHint=()=>{
      if(hint.parentElement===panel)return;
      const summary=panel.querySelector(':scope > summary');
      panel.insertBefore(hint,summary?.nextSibling??panel.firstChild);
    };
    attachHint();
    let checked=false,checking=false;
    panel.addEventListener('toggle',async()=>{
      if(!panel.open)return;
      attachHint();
      if(checked||checking)return;
      checking=true;
      try{
        const {docs,thematic}=await sharedSources();
        const all=thematic.archiveDocs(key,docs).length;
        if(!all)throw Error('Missing canonical archive');
        count.textContent=isEnglish?`Verified register, all dates: ${all} records; the table below is filtered.`
          :`Ověřený registr bez omezení data: ${all} listin; tabulka níže je filtrovaná.`;
        checked=true;
      }catch{count.textContent=isEnglish?'The all-date total could not be verified now.':'Celkový počet bez omezení data se nepodařilo ověřit.';}
      finally{checking=false;}
    });
  }

  wrapper.append(controls, courtShell);
  if (stateLoveShell) wrapper.append(stateLoveShell);
  if (slalomShell) wrapper.append(slalomShell);

  const editionBar = document.querySelector('.edition-bar');
  const editorialAnchor = document.querySelector('#ci-editorial-entry');
  const placementAnchor = document.querySelector('.ci-ed-news') || editorialAnchor?.closest('.ci-v9-workbench') || editorialAnchor || document.querySelector('.nav');
  if (!placementAnchor) return;
  editionBar?.remove();
  placementAnchor.insertAdjacentElement('afterend', wrapper);
  fallbackDockets?.remove();
  if (window.location.hash === '#live-dockets') wrapper.scrollIntoView({block:'start'});
})().catch(error => console.error('ACTIVE_COURTS_RENDER_FAILED',error));
