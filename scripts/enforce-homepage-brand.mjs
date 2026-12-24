import { readFile, writeFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { pathToFileURL } from 'node:url';

const path = 'web/index.html';
const tagline = 'Reportér důkazů kartelu, korupce a zločinů státu ve věci konopí';
const style = '<style id="brand-tagline-layout">.masthead .brand{align-items:flex-start}.masthead .brand .brand-tagline{max-width:560px;font-size:clamp(12px,1.45vw,17px);line-height:1.18;letter-spacing:.045em;text-transform:none;font-weight:800}@media(max-width:760px){.masthead .brand .brand-tagline{max-width:100%;font-size:13px;line-height:1.25}}</style>';
const reviewedSealSHA256 = '83571e7e60a4d30b7547a635dc5343000cc8ac85e5e651c99532b9903eec1de5';

export function enforceHomepageBrand(html) {
  // V9 has a reviewed embedded seal, a separated .EU suffix, and its own
  // approved layout. Validate the actual brand anchor; do not rebuild it
  // as the former text-only masthead or alter any approved V9 bytes.
  if (/ci-brand-mark|ci-v7-brand-suffix|ci-v9-support-heart|ci-v9-workbench/.test(html)) {
    const anchors = [...html.matchAll(/<a class="brand" href="index\.html">[\s\S]*?<\/a>/g)];
    const brand = anchors[0]?.[0];
    const v9 = brand?.match(/^<a class="brand" href="index\.html"><img class="ci-brand-mark" src="data:image\/svg\+xml;base64,([A-Za-z0-9+/=]+)" alt="" aria-hidden="true" width="96" height="96"><b>CannaInsider<i class="ci-v7-brand-suffix">\.EU<\/i><\/b><span class="brand-tagline">([^<]+)<\/span><\/a>$/);
    if (anchors.length!==1 || !v9 || v9[2]!==tagline ||
        createHash('sha256').update(Buffer.from(v9[1],'base64')).digest('hex')!==reviewedSealSHA256 ||
        Buffer.from(v9[1],'base64').toString('base64')!==v9[1]) {
      throw new Error('Titulní strana nemá přesnou schválenou značku CannaInsider.EU V9');
    }
    const styles=[...html.matchAll(/<style id="brand-tagline-layout">[\s\S]*?<\/style>/g)];
    if (styles.length!==1 || styles[0][0]!==style || !html.includes('</head>')) {
      throw new Error('Titulní strana nemá schválené rozvržení značky V9');
    }
    return html;
  }

  const brandRe = /(<a class="brand" href="index\.html"><b>CannaInsider\.EU<\/b><span(?: class="brand-tagline")?>)[^<]*(<\/span><\/a>)/;
  if (!brandRe.test(html)) throw new Error('Titulní strana nemá očekávanou značku CannaInsider.EU');
  html = html.replace(brandRe, `$1${tagline}$2`).replace('<span>Reportér důkazů kartelu', '<span class="brand-tagline">Reportér důkazů kartelu');
  html = html.replace(/\s*<style id="brand-tagline-layout">[\s\S]*?<\/style>/g, '');
  if (!html.includes('</head>')) throw new Error('Titulní strana nemá </head>');
  html = html.replace('</head>', `${style}</head>`);
  if (!html.includes(tagline)) throw new Error('Nepodařilo se vynutit podtext CannaInsider.EU');
  return html;
}

export async function finalizeHomepageBrand() {
  const prior=await readFile(path, 'utf8');
  const html=enforceHomepageBrand(prior);
  if(html!==prior) await writeFile(path, html, 'utf8');
  console.log(`Titulní značka: ${tagline}`);
}
if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  await finalizeHomepageBrand();
}
