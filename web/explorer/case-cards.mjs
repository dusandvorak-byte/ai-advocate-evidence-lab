import {jointFilingId} from './document-evidence.mjs';
// Reviewed navigation metadata for the two pilot cards; the registry supplies
// every visible source, date and PDF. This module is not a registry or a ruling.
const court = 'case-cz-ms-praha-18a23-2026';
const order = 'doc-cz-pcr-krpt-2026-08-20-rr-ku-54-2021';
const reply = 'doc-cz-pcr-krpt-2026-08-20-krpt-203594-7-cj-2026-0700kr';
export const cards = [
  {
    key:'18-a-23-2026', reference:'18 A 23/2026', type:'Soudní řízení',
    title:'Žaloba proti postupu Ministerstva spravedlnosti',
    about:'Případ se týká zásahové žaloby proti postupu ministerstva. Žaloba obsahovala také návrh pro případ, že soud věc posoudí jako nečinnost.',
    authority:'Městský soud v Praze; kasační stížnost směřuje k Nejvyššímu správnímu soudu.',
    unknown:'V listinách vybraných pro tuto kartu není doloženo, jak Nejvyšší správní soud o kasační stížnosti rozhodl. Výzva k vrácení soudního poplatku o výsledku stížnosti nic neříká.',
    exactCaseId:court, graphId:'doc-cz-ms-pha-2026-10-12-18-a-23-2026-209',
    groups:[{title:'Hlavní kroky', steps:[
      ['doc-cz-ms-pha-2026-09-23-18-a-23-2026-182','Výzva soudu','Soud předal vyjádření ministerstva k případné replice.'],
      [jointFilingId,'Důkazní doplnění','Společné důkazní doplnění bylo určeno pro dvě řízení.'],
      ['doc-cz-ms-pha-2026-10-12-18-a-23-2026-209','Rozhodnutí','Městský soud žalobu odmítl.'],
      ['doc-cz-dd-2026-10-30-kasacni-msp-18a23','Kasační stížnost','Stížnost napadá odmítnutí žaloby.'],
      ['doc-cz-2026-11-29-selected-ms-18a23-304','Výzva soudu','Soud znovu požádal o číslo účtu pro vrácení poplatku. Nejde o rozhodnutí o kasační stížnosti.'],
    ]}],
  },{
    key:'18-a-17-2026', reference:'18 A 17/2026', type:'Soudní řízení · vybraný úsek',
    title:'18 A 17/2026: vybraný postup řízení od 1. května 2026',
    about:'Zdrojově ověřená osa tohoto výřezu začíná 1. května 2026. Níže uvedené říjnové listiny jsou jen částí osy; jedno doplnění se týká i 18 A 23/2026.',
    authority:'Městský soud v Praze.',
    unknown:'Nejde o úplný spis. Na této kartě není doložen výsledek řízení ani jeho aktuální stav.',
    exactCaseId:'case-cz-ms-praha-18a17-2026', graphId:jointFilingId,
    groups:[{title:'Vybrané kroky z října 2026', steps:[
      ['doc-cz-ms-pha-2026-10-02-18-a-17-2026-191','Přípis soudu','Soud ponechal lhůtu k vyjádření k podání NCOZ.'],
      ['doc-cz-dd-2026-10-04-ncoz-ms-pha-18-a-17-reakce','Vyjádření','Reakce na přípis soudu byla zaslána NCOZ, soudu na vědomí.'],
      [jointFilingId,'Důkazní doplnění','Stejná listina je v registru přiřazená i k 18 A 23/2026.'],
    ]}],
  },{
    key:'54-2021', reference:'54/2021', type:'Rozkaz a přílohy',
    title:'Rozkaz Kriminalistického ústavu a metodické přílohy',
    about:'Karta soustředí veřejné listiny k rozkazu č. 54/2021 a souvisejícím metodikám. Nejde o soudní řízení.',
    authority:'Kriminalistický ústav; kontext vydání veřejných kopií dokládají odpovědi Policie ČR uvedené v registru.',
    unknown:'Data v ose patří k záznamům v registru a nemusí být daty vydání rozkazu či metodik. Samotné přílohy neukazují, zda byla konkrétní metodika použita v jednotlivé kauze.',
    graphId:order,
    groups:[
      {title:'Rozkaz a průvodní listina', steps:[
        [reply,'Odpověď instituce','Průvodní listina, ke které je rozkaz podle registru připojen.'],
        [order,'Rozkaz','Veřejně přístupná listina vedená v registru jako rozkaz č. 54/2021.'],
      ]},
      {title:'Metodické přílohy', steps:[
        [order+'-priloha-1','Příloha 1','Odběr reprezentativního vzorku. Registr tuto přílohu váže k průvodní listině.'],
        ['doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-2','Příloha 2','Profilování kanabinoidů.'],
        ['doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-3','Příloha 3','Kvantitativní stanovení THC.'],
        ['doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-4','Příloha 4','Interpretace výsledků analýzy.'],
        ['doc-cz-pcr-ku-2026-11-04-rr-ku-54-2021-priloha-5','Příloha 5','Další metodika podle názvu záznamu.'],
      ]},
    ],
  },
];

export const articles = [{
  title:'Charta 77 – 50 let poté | Cesta ke svobodě nekončí',
  href:'https://cannainsider.eu/zpravy/15122026-014.html',
  text:'Autorský článek k výročí Charty 77. Vedle textu na webu lze otevřít samostatně vedenou veřejnou kopii podkladu.',
  sources:['doc-cz-dd-charta-77-50-let-pote'],
}];

export function projectCard(card,docs){
  const indexed=new Map(docs.map(doc=>[doc.id,doc]));
  const referenced=new Set();
  const byDate=(x,y)=>(x.doc.date??'9999-99-99').localeCompare(y.doc.date??'9999-99-99');
  const groups=card.groups.map(({title,steps})=>({title,steps:steps.flatMap(([id,kind,note])=>{
    referenced.add(id);
    return indexed.has(id)?[{doc:indexed.get(id),kind,note}]:[];
  }).sort(byDate)})).filter(group=>group.steps.length);
  const all=groups.flatMap(g=>g.steps);
  const max=all.filter(x=>x.doc.date).sort(byDate).at(-1)?.doc.date??null;
  const latest=max?all.filter(x=>x.doc.date===max):[];
  const more=card.exactCaseId?docs.filter(d=>d.caseIds?.includes(card.exactCaseId)&&!referenced.has(d.id)).sort((a,b)=>byDate({doc:a},{doc:b})):[];
  return {groups,latest,more,missing:referenced.size-all.length,graphId:indexed.has(card.graphId)?card.graphId:null};
}
