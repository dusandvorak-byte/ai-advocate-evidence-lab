import {readFile} from 'node:fs/promises';
import {collectRecentRecordMetadata} from './finalize-state-attachment-surfaces.mjs';
// Called against the normalized source registry, before PDFs are generated/hardened.
// This is an early metadata check only; final byte-level verification is unchanged.
const {documents}=JSON.parse(await readFile('project-memory/documents-2026.json','utf8'));
const translations=JSON.parse(await readFile('project-memory/english-godot-translations.json','utf8'));
const records=collectRecentRecordMetadata(documents,translations,{requireDigest:false});
console.log('RECENT_METADATA_PREFLIGHT_OK: '+records.length+' recent records');
