# CannaInsider Publisher — provozní předání pro Dušana, Amy a vývojáře
Datum: 14. 12. 2026. **Dokumentační předání; není to povolení k vydání nové listiny ani ke změně produkce.**

## Původní zadání a chronologie
- 20. 7. 2026 vznikl Evidence Lab (viz hlavní README). Původním cílem bylo zveřejňovat ověřené listiny, jejich chronologii a související zprávy v CZ/EN.
- 23. 11. 2026 je zadání explicitně zaznamenáno v [issue #293](https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/issues/293): **rychlá rutinní publikace schválených PDF musí fungovat nezávisle na vývoji**. To neznamená vypnutí soukromí ani kontroly integrity.
- V listopadu a prosinci se prolínaly vývojové PR, historické audity, release brány a vlastní vydávání. Rozlišovat příčinu každého neúspěšného pokusu; nelze všechny blokace přičítat starým auditům.
- Dne 13. 12. vlastník v #293 požádal o zjednodušení (bez placených skenerů, duplicitních databází a samostatného provozního operátora; preferovat validní reuse). Současně navrhl změnit některé lidské/izolované kontrolní podmínky. **Požadavek není totéž co schválená, implementovaná a otestovaná změna platných bran.**

## Aktuální ověřený stav ke 14. 12., přibližně 15:00 CET
- GitHub `main`: `283c7e57742008a7140003a3dfff625de2e9b048`.
- Veřejná větev `gh-pages`: `b0063618a8d6501308ea4c5f33f48663d5988b98`.
- GitHub Pages deployment run [49290225843](https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/actions/runs/49290225843): SUCCESS.
- Produkční dokumentový readback run [49294328193](https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/actions/runs/49294328193): SUCCESS. Předchozí pokus 49290392939 selhal; pozdější zelené ověření má přednost při posuzování tohoto přesného vydání.
- Z lokální historie Desktop Commander na počítači VONS: stažený receipt u 49294328193 hlásil `live_readback_verified`, cíl `b0063618...`; provozní evidence hovoří o 409 záznamech. **Tento receipt nepotvrzuje publikaci libovolných dalších čekajících dokumentů.**
- Notebook `vons` byl online. Připravené soukromé dávky na VONS jsou pod `C:\Users\dusan\Documents\EvidenceLab-PUBLICATION-QUEUES\`; nekopírovat tyto originály ani privátní JSON do veřejného repozitáře.
- V lokální dávce `private-third-december-batch-20261214/PRIVATE-MSP-FIVE-PUBLISHER-HANDOFF.json` má pět položek `publication_authorized: false`. Blokery z evidence: odpovídající autentizovaný owner-preserving scope + kontextová kontrola, u dvou i podklady k přesnému podepsanému originálu. Připravenost souboru, ownerovo obecné „schvaluji“ a technický hash **nejsou samy o sobě splněním podmínek konkrétní kopie**.
- Samostatná lokální dávka `private-next-institution-batch-20261214` obsahuje kandidáty ČAK/NSS, podklady k owner-preserving kontrole a schválení. Zkontrolovat přesné navázání schválení ke konkrétním bajtům a platnému kontraktu dříve, než se prohlásí za vydané.
- Otevřené vývojové návrhy nejsou produkce: [PR #445](https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/pull/445) je DRAFT migrace owner-preserving scope; [PR #448](https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/pull/448) je kandidát synchronizace Slalomu; [PR #421](https://github.com/dusandvorak-byte/ai-advocate-evidence-lab/pull/421) zatím implementuje jen dílčí archive repair. Nemergovat plošně kvůli urychlení vydání.

## Důležité rozlišení: jsou tu DVĚ různé dvojice větví
1. **Organizační/provozní:** (A) vydávání schválených nových listin, (B) oddělený vývoj architektury. Tato dvojice se nemá vzájemně blokovat nesouvisejícími vývojovými změnami.
2. **Uvnitř publikace:** (A1) append-only nové listiny, (A2) opravy již zveřejněných archivních kopií. Podrobnosti viz [docs/two-publication-lanes.md](two-publication-lanes.md). A1 a A2 nejsou dva nezávislé deployery; běžné produkční vydání má jednoho zapisujícího operátora/lock a sdílené ověření.

## Co znamená hotovo
1. Identifikovat konkrétní listinu, verzi a SHA originálu a případné veřejné kopie; zaznamenat metadata, datum vydání a případně datum doručení (nedoložené datum doručení ponechat `null`; nepoužívat je jako automatický blocker).
2. Použít platné přesné schválení a odpovídající kontrolu obsahu, soukromí, struktury PDF a integrity. Zachovat vlastní identifikační údaje vlastníka, pokud jsou schváleny; třetí osoby chránit podle konkrétního kontextu.
3. Provést pouze oprávněnou změnu publikovaných dat přes hlavní publikační mechanismus. Historické nezměněné podklady znovu skenovat jen tehdy, když chybí důvěryhodný přesně kompatibilní výsledek nebo to vyžaduje globální brána; žádná náhrada kontrol neautentizovanou cache.
4. Po transportu vyčkat na běžnou synchronizaci Cloudflare a **spustit/získat úspěšný produkční readback** dle [docs/authoritative-production-readback.md](authoritative-production-readback.md). Ověřit oba hosty, obě jazykové chronologie, konkrétní URL, byte length a SHA-256 nových/změněných PDF.
5. Teprve poté označit jednotlivé ID „publikováno“. Zelený PR, zelené testy a úspěšný transport do gh-pages nejsou totéž co publikace na CannaInsider.eu.

## Co dělat nejdřív
**P0 – rutinní vydávání:** přesně porovnat aktuální veřejný 409-record baseline s privátními kandidáty a doložit, které konkrétní ID chybí. Pro každou novou kopii vytvořit malý přehled: ID, soubor, SHA, owner approval, obsahová/soukromá kontrola, stav, konkrétní blocker. První nejbližší bezpečnou a plně autorizovanou kopii vydat stávajícím mechanismem bez přestavby architektury. Nelze-li, uvést jediný skutečný blokující důvod, nikoli abstraktní seznam budoucího vývoje.

**P1 – vývoj odděleně:** dopracovat a samostatně revidovat schválený single-owner publikační kontrakt, propojení pluginu s readback gate, oprávněnou reuse cache a inkrementální publikaci. Zachovat rollback a auditní stopu. Žádné automatické sloučení rozpracovaných PR do main.

**P2 – prezentace:** sjednotit Justiční slalom a chronologii na webu až po stabilizaci P0. Rozpracovaný PR #448 vyžaduje vlastní revizi, nesmí se zaměnit za nové vydání PDF.

## Koordinační pravidlo pro Amy, Dušana a TechAgent
- **Jeden zdroj pravdy pro produkční stav:** ověřený live readback + exact target, nikoli jednotlivá tvrzení v chatech.
- **Jeden writer na produkci:** nedovolit konkurenční release z Amy/pluginu/ručního lokálního skriptu. Všechny pokusy zaznamenat na konkrétní ID a SHA; synchronizace může běžet odděleně, ale nemá vydávat neschválený obsah.
- **Dokumentace a vývoj mimo main.** Dílčí vývojová změna nesmí pozastavit rutinní publikaci nesouvisející listiny.
- Názvy osob ani domněnky o vině nenahrazují diagnostiku. Problém řešit jako proces a jako konkrétní soubor ověřitelných bran.

## Otevřené otázky k dalšímu ověření
- Zda je aktuální externí CannaInsider Publisher skutečně propojen s automatickým spuštěním produkčního readback workflow (dokumentace uvádí, že externí wiring zatím nemusí být dokončen).
- U kterých přesných pěti a následujících kandidátů již nyní existuje platné originální podepsané podání a jeho obsahový review receipt.
- Zda nové navržené pravidlo single-owner publikace prošlo nezávislou technickou revizí, implementací a produkční aktivací. Do té doby nelze tvrdit, že přestaly platit existující brány.
