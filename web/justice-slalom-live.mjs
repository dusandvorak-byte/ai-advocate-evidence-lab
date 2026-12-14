import { projectSlalom } from './justice-slalom-projection.mjs';

// Enhancement of the already-rendered public view only. Nothing here writes
// to the canonical registry, publisher, PDF storage or release state.
export function installSlalomProjection(base) {
  const panel=document.querySelector('details[data-justice-slalom]');
  if(!panel)return;
  let completed=false, running=false;
  const en=document.documentElement.lang.toLowerCase().startsWith('en');
  const t=(cs,eng)=>en?eng:cs;
  const mk=(tag,text)=>{const node=document.createElement(tag);if(text!=null)node.textContent=text;return node;};
  const knownRole={copy:t('Na vědomí','Copy'),simultaneous:t('Současně','Also addressed'),through:t('Prostřednictvím','Via')};
  function newRow(row,anchor) {
    const tr=mk('tr');
    if(anchor)tr.id=row.document_id;
    Object.assign(tr.dataset,{slalomId:row.id,rowNumber:String(row.number),documentId:row.document_id,recipientId:row.recipient_id,filingDate:row.date});
    const number=mk('td',row.number);number.className='slalom-number';
    const date=mk('td'),time=mk('time',new Intl.DateTimeFormat(en?'en-GB':'cs-CZ',{day:'numeric',month:en?'long':'numeric',year:'numeric',timeZone:'UTC'}).format(new Date(row.date+'T12:00:00Z')));
    time.dateTime=row.date;date.append(time);
    const recipient=mk('td',en?row.recipient_en:row.recipient_cs);
    if(knownRole[row.role]){const role=mk('small',knownRole[row.role]);role.className='slalom-role';recipient.append(role);}
    const reference=mk('td',row.reference||t('Bez ověřeného č. j.','No verified reference'));
    const subject=mk('td');
    const label=en?row.subject_en||row.subject_cs:row.subject_cs;
    const title=mk('span',label);
    if(en&&!row.subject_en){title.lang='cs';title.append(mk('small',' (Czech original title)'));}
    const link=mk('a',row.pdf_kind==='original'?t('Původní PDF','Original PDF'):t('Veřejná kopie PDF','Public PDF copy'));
    link.href=new URL(row.pdf,base).href;link.target='_blank';link.rel='noopener';
    subject.append(title,document.createTextNode(' '),link);
    tr.append(number,date,recipient,reference,subject);
    return tr;
  }
  async function refresh() {
    if(running||completed||!panel.open)return;
    running=true;
    const abort=new AbortController(),timer=setTimeout(()=>abort.abort(),6000);
    try {
      const read=async p=>{const response=await fetch(new URL('data/'+p,base),{cache:'no-cache',signal:abort.signal,credentials:'same-origin'});if(!response.ok)throw Error('HTTP '+response.status);return response.json();};
      const snapshots=await Promise.all(['documents-2026.json','justice-slalom.json','build-manifest.json','institutions.json'].map(read));
      const projected=projectSlalom(...snapshots);
      const body=panel.querySelector('tbody'),intro=panel.querySelector('.justice-slalom-intro');
      if(!body||!intro)throw Error('Missing slalom surface');
      const current=new Map([...body.rows].map(tr=>[tr.dataset.slalomId,tr]));
      if(current.size!==body.rows.length||current.size!==snapshots[1].rows.length||snapshots[1].rows.some(r=>!current.has(r.id)||current.get(r.id).dataset.documentId!==r.document_id))throw Error('HTML and public snapshot differ');
      if(!projected.added.length){completed=true;return;}
      const anchored=new Set([...body.rows].filter(tr=>tr.id).map(tr=>tr.dataset.documentId));
      const output=projected.rows.map(row=>{
        if(current.has(row.id))return {row,tr:current.get(row.id)};
        const anchor=!anchored.has(row.document_id)&&!document.getElementById(row.document_id);
        if(anchor)anchored.add(row.document_id);
        return {row,tr:newRow(row,anchor)};
      });
      if(output.some(({tr})=>!tr.querySelector('.slalom-number')))throw Error('Malformed row');
      for(const {row,tr} of output){tr.dataset.rowNumber=String(row.number);tr.querySelector('.slalom-number').textContent=String(row.number);}
      body.replaceChildren(...output.map(x=>x.tr));
      intro.textContent=t(
        projected.filings+' podání · '+projected.rows.length+' číslovaných řádků podle adresáta · od 1. července 2026. V každém řádku je jeden odkaz na PDF; veřejné kopie jsou označeny. Datum listiny není samo o sobě dokladem odeslání nebo doručení.',
        projected.filings+' filings · '+projected.rows.length+' numbered addressee entries · since 1 July 2026. Each row has one PDF link; public copies are labeled. The document date alone does not establish dispatch or delivery.'
      );
      completed=true;
    } catch(error) {
      // The server-rendered table is the last known good view. No publication
      // callback, no retry loop, and no blocking of the rest of the site.
      console.warn('JUSTICE_SLALOM_READONLY_FALLBACK',error.message);
    } finally {clearTimeout(timer);running=false;}
  }
  panel.addEventListener('toggle',refresh);
  if(panel.open)void refresh();
}
