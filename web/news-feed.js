/*
 * Jeden společný zdroj novinek pro hlavní web i Konopnou církev.
 * Nová schválená zpráva se přidává pouze sem a na vlastní stránku článku.
 */
const cannaNews = [
  {
    "id": "15122026-014",
    "dateCs": "15. 12. 2026",
    "dateEn": "15 December 2026",
    "score": "—",
    "titleCs": "CHARTA 77 – 50 LET POTÉ: Cesta ke svobodě nekončí",
    "titleEn": "CHARTER 77 – 50 YEARS ON: The road to freedom continues",
    "summaryCs": "Dopis signatářům Charty 77 k setkání 6. ledna 2027: návrh na založení VONS, dobročinnou sbírku Cesta ke svobodě a konopnou amnestii, s jedenácti důkazními poznámkami.",
    "summaryEn": "Letter to Charter 77 signatories ahead of 6 January 2027: a proposal to establish VONS, a charitable Road to Freedom collection and cannabis amnesty, with eleven documentary notes in the Czech edition.",
    "keywordsCs": "Charta 77 Hydepark77 VONS Jindřich Štreit Cesta ke svobodě konopná amnestie THC THCA znalecký dohled",
    "keywordsEn": "Charter 77 Hydepark77 VONS Jindřich Štreit Road to Freedom cannabis amnesty THC THCA forensic oversight",
    "href": "zpravy/15122026-014.html",
    "hrefEn": "news/15122026-014.html"
  },
  {
    id: '11092026-013',
    dateCs: '11. 9. 2026',
    dateEn: '11 September 2026',
    score: '9/9',
    titleCs: 'Zakázat legální konopí a legalizovat trestnou činnost policie?',
    titleEn: 'Ban legal cannabis and legalise unlawful police practice?',
    summaryCs: 'Autorský komentář k návrhu novely zákona o návykových látkách, CBD, THCA a dlouhodobě namítané policejní praxi při určování obsahu THC v konopí.',
    summaryEn: 'Authorial commentary on the proposed amendment to the Czech Addictive Substances Act, CBD, THCA and the long-contested police practice for determining THC content in cannabis.',
    keywordsCs: 'novela zákona o návykových látkách CBD THCA THC Policie ČR znalecké ústavy metodika měření',
    keywordsEn: 'Addictive Substances Act CBD THCA THC Czech Police forensic institutes measurement methodology',
    href: 'zpravy/11092026-013.html',
    hrefEn: 'news/11092026-013.html'
  },
  {
    id: '15082026-012',
    dateCs: '15. 8. 2026',
    dateEn: '15 August 2026',
    score: '9/9',
    titleCs: 'Desatero pastýřských listů z Evropy u Ospělova',
    titleEn: 'Ten pastoral letters from Europe near Ospělov',
    summaryCs: 'Deset pastýřských listů gubernátorům protektorátu k oslavě Nanebevzetí dne 15. srpna 2026, pražské soudní termíny ve věci 45 T 1/2024 a pozvánka na Noc básníků.',
    summaryEn: 'Ten pastoral letters celebrating the Assumption on 15 August 2026, hearing dates in case 45 T 1/2024 and an invitation to the Night of Poets.',
    keywordsCs: 'Konopná církev pastýřské listy Nanebevzetí Panny Marie Ospělov Noc básníků 45 T 1/2024',
    keywordsEn: 'Church of Cannabis pastoral letters Assumption Ospelov Night of Poets 45 T 1/2024',
    href: 'zpravy/15082026-012.html',
    hrefEn: 'news/15082026-012.html'
  },
  {
    id: '07082026-011',
    dateCs: '7. 8. 2026',
    dateEn: '7 August 2026',
    score: '9/9',
    titleCs: 'Lorraine Nolan s láskou. Výzva k polibku z gubernie protektorátu Böhmen und Groß Cannabis Mähren',
    titleEn: 'To Lorraine Nolan, with love. A call to act from Böhmen und Groß Cannabis Mähren',
    summaryCs: 'EUDA byla vyzvána podle čl. 265 SFEU, aby vymezila stanovisko ke srovnatelnosti analytických metod stanovení THC a THC/THCA v členských státech EU.',
    summaryEn: 'EUDA was formally called upon under Article 265 TFEU to define its position on the comparability of THC and THC/THCA analytical methods across EU Member States.',
    keywordsCs: 'EUDA Lorraine Nolan článek 265 SFEU THC THCA analytické metody harmonizace srovnatelnost Evropská unie',
    keywordsEn: 'EUDA Lorraine Nolan Article 265 TFEU THC THCA analytical methods harmonisation comparability European Union',
    href: 'zpravy/07082026-011.html',
    hrefEn: 'news/07082026-011.html'
  },
  {
    id: '04082026-010',
    dateCs: '4. 8. 2026',
    dateEn: '4 August 2026',
    score: '9/9',
    titleCs: 'Státu lásky čas',
    titleEn: 'A time for the state to love',
    summaryCs: 'Živá chronologická mapa veřejných listin sbírky Godot on-line od května 2026; aktuální počet se odvozuje z kanonického registru.',
    summaryEn: 'A living chronological map of public records in the Godot online collection since May 2026; the current count is derived from the canonical registry.',
    keywordsCs: 'Státu lásky čas Godot chronologie dokumenty KPR NSZ NCOZ soudy státní zastupitelství 2026',
    keywordsEn: 'Godot chronology documents KPR public prosecution courts 2026',
    href: 'zpravy/04082026-010.html',
    hrefEn: 'news/04082026-010.html'
  },
  {
    id: '28072026-009',
    dateCs: '28. 7. 2026',
    dateEn: '28 July 2026',
    score: '9/9',
    titleCs: 'Lence Bradáčové s láskou on-line',
    titleEn: 'To Lenka Bradáčová, with love — online',
    summaryCs: 'Pět podání, cesta Praha–Brno–Praha a dohled nad spisem bez podstatných listin: autorský on-line důkazní deník.',
    summaryEn: 'Five filings, the Prague–Brno–Prague route and supervision of a file missing material records: an authorial online evidence diary.',
    keywordsCs: 'Lenka Bradáčová NSZ MSZ Praha MSZ Brno VSZ Praha 6 NZN 1737/2026 1 VZN 1678/2026 on-line důkazní deník',
    keywordsEn: 'Lenka Bradáčová Supreme Public Prosecutor Prague Brno 6 NZN 1737/2026 1 VZN 1678/2026 online evidence diary',
    href: 'zpravy/28072026-009.html',
    hrefEn: 'news/28072026-009.html'
  },
  {
    id: '25072026-007',
    dateCs: '25. 7. 2026',
    dateEn: '25 July 2026',
    score: '9/9',
    titleCs: 'Lence Bradáčové s láskou',
    titleEn: 'To Lenka Bradáčová, with love',
    summaryCs: 'Kytici nahradila evidenční mapa: podnět žádá přezkoumat dohled vykonaný nad neúplným spisem a přesně spojit rozdělené větve řízení.',
    summaryEn: 'An evidence map replaces the flowers: the filing asks for review of supervision conducted on an incomplete file and for an exact map of the divided proceedings.',
    keywordsCs: 'Nejvyšší státní zastupitelství NSZ 6 NZN 1737/2026 Lenka Bradáčová dohled přezkum evidenční mapa',
    keywordsEn: 'Supreme Public Prosecutor NSZ 6 NZN 1737/2026 Lenka Bradáčová supervision review evidence map',
    href: 'zpravy/25072026-007.html',
    hrefEn: 'news/25072026-007.html'
  },
  {
    id: '24072026-006',
    dateCs: '24. 7. 2026',
    dateEn: '24 July 2026',
    score: '8/9',
    titleCs: 'Konopná církev nechce zázrak. Chce rozhodnutí',
    titleEn: 'The Cannabis Church is not asking for a miracle. It wants a decision',
    summaryCs: 'Ministerstvo kultury uvedlo, že podání velmi pečlivě posuzuje a zjištěné skutečnosti i další postup sdělí do 31. srpna 2026.',
    summaryEn: 'The Ministry of Culture says it is examining the filing very carefully and will report its findings and next step by 31 August 2026.',
    keywordsCs: 'Ministerstvo kultury Konopná církev rozhodnutí 31. srpna 2026 termín žádost',
    keywordsEn: 'Ministry of Culture Cannabis Church decision 31 August 2026 date application',
    href: 'zpravy/24072026-006.html',
    hrefEn: 'news/24072026-006.html'
  },
  {
    id: '24072026-005',
    dateCs: '24. 7. 2026',
    dateEn: '24 July 2026',
    score: '7/9',
    titleCs: 'Tady někdo neumí počítat. Tři rostliny konopí nejsou šest ani sedm',
    titleEn: 'Someone cannot count. Three cannabis plants are not six or seven',
    summaryCs: 'Stížnost G. F. a J. K. namítá rozpor v počtu rostlin.',
    summaryEn: 'A complaint by G. F. and J. K. alleges a contradiction in the plant count.',
    keywordsCs: 'Okresní soud Ostrava 15 T 11/2025 rostliny konopí počet stížnost anonymizováno',
    keywordsEn: 'Ostrava District Court 15 T 11/2025 cannabis plants count complaint anonymised',
    href: 'zpravy/24072026-005.html',
    hrefEn: 'news/24072026-005.html'
  },
  {
    id: '23072026-004',
    dateCs: '23. 7. 2026',
    dateEn: '23 July 2026',
    score: '9/9',
    titleCs: 'Ministerstvo: Nemůžeme být nápomocni. Kompetenční ping-pong míří k soudu',
    titleEn: 'Ministry: We cannot assist. The jurisdictional ping-pong is heading to court',
    summaryCs: 'Zásahová žaloba napadá souhrnné vyřízení dvou obsahově odlišných stížností.',
    summaryEn: 'An intervention action challenges the combined handling of two distinct complaints.',
    keywordsCs: 'Ministerstvo vnitra zásahová žaloba Městský soud Praha kompetence stížnosti 2026',
    keywordsEn: 'Ministry of the Interior intervention action Prague Municipal Court jurisdiction complaints 2026',
    href: 'zpravy/23072026-004.html',
    hrefEn: 'news/23072026-004.html'
  },
  {
    id: '22072026-002',
    dateCs: '22. 7. 2026',
    dateEn: '22 July 2026',
    score: '9/9',
    titleCs: 'U každé konopné stopy ukažte vzorek, metodu i nejistotu měření',
    titleEn: 'Show the sample, method and measurement uncertainty for every cannabis trace',
    summaryCs: 'Podnět aliance žádá v řízení 45 T 1/2024 přesně doložit vzorek, metodu a nejistotu měření.',
    summaryEn: 'An alliance filing asks case 45 T 1/2024 to document the sample, method and measurement uncertainty.',
    keywordsCs: 'Městský soud Praha 45 T 1/2024 THC THCA měření vzorek metoda nejistota',
    keywordsEn: 'Prague Municipal Court 45 T 1/2024 THC THCA measurement sample method uncertainty',
    href: 'zpravy/22072026-002.html',
    hrefEn: 'news/22072026-002.html'
  },
  {
    id: '20072026-001',
    dateCs: '20. 7. 2026',
    dateEn: '20 July 2026',
    score: '9/9',
    titleCs: 'Policie výzvu uložila. Jinými slovy: šuplík se opět zavřel',
    titleEn: 'The Police filed the demand. In other words: the drawer closed again',
    summaryCs: 'Policie potvrdila přijetí a uložení podání bez dalšího opatření; věcná odpověď nepřišla.',
    summaryEn: 'The Police confirmed receipt and filing without further action; no substantive reply arrived.',
    keywordsCs: 'Policie Olomoucký kraj KRPM-100092-2/ČJ-2026-1412UO předžalobní výzva preventivní podání',
    keywordsEn: 'Police Olomouc Region KRPM-100092-2/ČJ-2026-1412UO pre-action demand preventive filing',
    href: 'zpravy/20072026-001.html',
    hrefEn: 'news/20072026-001.html'
  }
];

window.cannaNews = cannaNews;
window.latestPublishedReport = null;

const reportDateKey = item => {
  const id = String(item?.id || '');
  const m = id.match(/^(\d{2})(\d{2})(\d{4})-/);
  return m ? `${m[3]}-${m[2]}-${m[1]}` : '0000-00-00';
};
const latestPublishedReport = [...cannaNews].sort((a,b) =>
  reportDateKey(b).localeCompare(reportDateKey(a)) || String(b.id).localeCompare(String(a.id))
)[0];
// Navigaci „Právě teď“ nastavuje build podle skutečně nejnovějšího publikovaného
// souboru web/zpravy/DDMMYYYY-NNN.html. Klientský feed ji nesmí přepsat zpět
// na poslední položku ručně udržovaného pole cannaNews.
window.latestPublishedReport = latestPublishedReport;

const feed = document.querySelector('[data-shared-news-feed]');
if (feed) {
  const english = document.documentElement.lang === 'en';
  const excluded = new Set(
    String(feed.dataset.excludeIds || '')
      .split(/\s+/)
      .filter(Boolean)
  );
  const visibleNews = cannaNews.filter(item => !excluded.has(item.id));
  feed.innerHTML = visibleNews.map(item => `
    <article class="news-card">
      <p class="kicker">${english ? item.dateEn : item.dateCs} · REPORT ${item.id}</p>
      <h2><a href="${english ? item.hrefEn : item.href}">${english ? item.titleEn : item.titleCs}</a></h2>
      <p>${english ? item.summaryEn : item.summaryCs}</p>
      <div class="news-meta"><span>${item.score}</span></div>
    </article>
  `).join('');
}
