# Zdroje dat a licence

Přehled všech datových zdrojů v repozitáři, jejich URL, licencí a data ověření. Texty licencí, které se mají šířit spolu s daty, jsou v [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Repozitář používá pouze zdroje dovolující komerční užití a další šíření bez podmínky ShareAlike (CC0, CC BY, Public Domain, MIT, Apache 2.0, Unicode License v3 nebo veřejné číselníky státních orgánů s uvedením zdroje). Neobsahuje osobní ani zákaznické údaje.

## 1. Adresy a firmy (původní zdroje)

- **RÚIAN (ČÚZK):** `https://services.cuzk.gov.cz/`, CC BY 4.0 (`https://creativecommons.org/licenses/by/4.0/`).
- **ARES (Ministerstvo financí ČR):** `https://ares.gov.cz/`, veřejná služba dle podmínek provozu (`https://mf.gov.cz/cs/ministerstvo/informacni-systemy/ares`).
- **Kódy bank ČR (`banky.json`):** ČNB (`https://www.cnb.cz/cs/platebni-styk/ucty-kody-bank/`).
- **Jednorázové e-mailové domény (`jednorazove.txt`):** `https://github.com/disposable-email-domains/disposable-email-domains`, CC0 1.0 (`https://creativecommons.org/publicdomain/zero/1.0/`).
- **Telefonní čísla (`phonenumberslite`):** Google libphonenumber, Apache License 2.0 (`https://github.com/google/libphonenumber/blob/master/LICENSE`).
- **Vlajky zemí ve widgetu (`static/naseptavac.js`, tabulka `VLAJKY`):** vlastní geometrické SVG kresby (`CZ`, `SK`) přímo v kódu widgetu pod licencí MIT (součást repozitáře, bez cizích obrázků a bez emoji).

## 2. E-maily, poštovní servery a domény (`postovni_servery.json`, `tld.txt`)

| Soubor | Zdroj | URL | Licence | Ověřeno |
|---|---|---|---|---|
| `tld.txt` | IANA Root Zone TLD list | https://data.iana.org/TLD/tlds-alpha-by-domain.txt | Public Domain (administrativní seznam IANA/ICANN) | 2026-12-24 |
| `postovni_servery.json` | Microlink Free Email Domains | https://github.com/microlinkhq/free-email-domains | MIT | 2026-12-24 |
| `postovni_servery.json` | Mailcheck (výchozí domény) | https://github.com/mailcheck/mailcheck | MIT | 2026-12-24 |
| `postovni_servery.json` | Živé ověření MX záznamů v DNS | skript `postovni_servery_overeni.py` | Vlastní ověření (MIT) | 2026-12-24 |
| `jednorazove.txt` | Disposable Email Domains | https://github.com/disposable-email-domains/disposable-email-domains | CC0 1.0 | 2026-12-22 |

Pořadí v `postovni_servery.json` kombinuje více otevřených zdrojů s předností českého a slovenského prostředí (`cz_poradi`). Každá doména byla k datu ověření zkontrolována živým DNS dotazem na MX záznam; domény bez platného MX nebo s nulovým MX (RFC 7505) jsou vyřazeny nebo vedeny v `zrusene`.

Kontrola existence domény přes DNS (u e-mailů i přes `GET /api/kontrola?domena=`):
- **NXDOMAIN** znamená, že doména není v provozu (nemá aktivní zónu v DNS), ne nutně že není registrovaná.
- **Existuje, ale nepřijímá poštu**: doména v DNS existuje, ale má nulový MX (RFC 7505) nebo nemá MX ani A/AAAA.
- **Nepodařilo se ověřit**: při výpadku DNS nebo vypršení limitu služba doménu neoznačí za chybnou a formulář neblokuje.
- Ven ze serveru odchází pouze samotná doména (nikdy celý e-mail ani cesta URL) a dotazy se nelogují. Vnitřní a neveřejné názvy (`localhost`, `.local`, `.internal`, IP adresy) se do DNS neposílají.

Obnova dat:
```sh
python3 tld_import.py                  # stáhne aktuální seznam koncovek z IANA do tld.txt
python3 postovni_servery_overeni.py    # ověří MX záznamy všech domén v postovni_servery.json
```

## 3. Křestní jména a příjmení (`jmena.tsv`, `jmena_import.py`)

Rozsah souboru `jmena.tsv`: **20 922 záznamů** (3 107 křestních jmen a 17 815 příjmení; z toho 20 042 sloučených záznamů z českého korpusu ČSÚ + Wikidata a 880 cizích jmen z Wikidat pro ukrajinskou, vietnamskou, polskou, německou a slovenskou komunitu).

### 3.1 Český statistický úřad (ČSÚ): Nejoblíbenější dětská jména
- **URL dat:** https://csu.gov.cz/nejoblibenejsi_detska_jmena
- **URL podmínek užití:** https://csu.gov.cz/podminky_pro_vyuzivani_a_dalsi_zverejnovani_statistickych_udaju_csu
- **Licence:** Creative Commons Attribution 4.0 International (**CC BY 4.0**)
- **Ověřeno:** `2026-12-24`
- **Povinná citace (CZ):** Zdroj části seznamu křestních jmen a jejich novorozeneckých četností: Český statistický úřad (https://csu.gov.cz/nejoblibenejsi_detska_jmena), licence CC BY 4.0 (https://csu.gov.cz/podminky_pro_vyuzivani_a_dalsi_zverejnovani_statistickych_udaju_csu). Údaje jsou upravené a odvozené (sloučené přes více ročníků a kombinované s dalšími zdroji pro potřeby našeptávání a návrhu diakritiky) a nepředstavují nezměněnou oficiální statistiku ČSÚ.
- **Required Attribution (EN):** Source of part of the given-name list and newborn frequencies: Czech Statistical Office (https://csu.gov.cz/nejoblibenejsi_detska_jmena), licensed under CC BY 4.0 (https://csu.gov.cz/podminky_pro_vyuzivani_a_dalsi_zverejnovani_statistickych_udaju_csu). The data is modified and derived (merged across multiple years and combined with additional sources for autocomplete and diacritic suggestions) and does not represent unmodified official statistics of the Czech Statistical Office.

### 3.2 Wikidata: strukturovaná data hlavního jmenného prostoru
- **URL rozhraní:** https://query.wikidata.org/sparql a https://www.wikidata.org/w/api.php
- **URL podmínek užití:** https://www.wikidata.org/wiki/Wikidata:Copyright
- **Licence:** Creative Commons **CC0 1.0 Universal** (Public Domain Dedication)
- **Ověřeno:** `2026-12-24`
- **Rozsah:** Výhradně strukturovaná data z hlavního jmenného prostoru (položky `Q*`, štítky a vlastnosti `P27`, `P31`, `P407`, `P734`, `P735`, `P1705`) pro občanství ČR, ČSR, Ukrajiny, Vietnamu, Polska, Německa a Slovenska. Číselná četnost vyjadřuje počet osobností na Wikidatech, nikoli oficiální počet obyvatel ČR.

### 3.3 Prověřené a nepoužité zdroje jmen
- **MV ČR (`mv.gov.cz`, `opendata.mv.gov.cz`):** publikování ukončeno v roce 2018, archiv má „všechna práva vyhrazena“, v `opendata.mv.gov.cz` sada není.
- **NKOD (`data.gov.cz`):** neobsahuje datovou sadu četností jmen ani příjmení.
- **ŠÚ SR (`statistics.sk`):** celostátní otevřená sada četností příjmení s ověřenou licencí není k dispozici.
- **MorfFlex CZ / MorphoDiTa:** CC BY-NC-SA 4.0 (nekomerční, ShareAlike) - nepoužito.
- **Wikipedie / Wikislovník / Faker (`cs_CZ`):** CC BY-SA 4.0 (ShareAlike) - nepoužito.

## 4. Další datové moduly

### 4.1 Banky ČR a SR s BIC/SWIFT a IBAN (`banky_czsk.json`, `banky_czsk_import.py`, `iban.py`)
- **Česká národní banka (ČNB), Číselník kódů platebního styku v ČR (ČKPS)**
  - Data URL: `https://www.cnb.cz/cs/platebni-styk/.galleries/ucty_kody_bank/download/kody_bank_CR.csv`
  - Přehled: `https://www.cnb.cz/cs/platebni-styk/ucty-kody-bank/`
  - Licence / podmínky: Právní ujednání ČNB (`https://www.cnb.cz/cs/ochrana-osobnich-udaju-a-pravni-ujednani/podminky-uzivani-internetovych-stranek-cnb/`), dovoluje informace ukládat, předávat dál a rozmnožovat s uvedením zdroje (Zdroj: ČNB) a žádá, aby se soubor obsahově neměnil. Z číselníku se přebírá kód banky, název, BIC a účast v systému CERTIS beze změny údajů, mění se jen formát (CSV na JSON).
  - Ověřeno: `2026-12-24` (48 kódů bank).
- **Národná banka Slovenska (NBS), Prevodník identifikačných kódov pre tuzemský platobný styk SR (AP0001)**
  - Stránka s CSV odkazem: `https://nbs.sk/platby/vseobecne-informacie/ciselniky-a-registre/prevodnik-sk/`
  - Licence / podmínky: Podmienky používania NBS (`https://nbs.sk/disclaimer-sk/`), dovoluje ukládání, rozmnožování a další užití bez souhlasu NBS s uvedením zdroje (Národná banka Slovenska) a žádá, aby se soubor obsahově neměnil. Přebírá se kód banky, název, BIC a účast v systému SIPS beze změny údajů, mění se jen formát (CSV na JSON).
  - Ověřeno: `2026-12-24` (38 kódů bank).
- **IBAN algoritmus (ISO 13616 mod 97):** veřejný mezinárodní standard bez autorskoprávního omezení.

### 4.2 Země světa česky s ISO kódy a telefonními předvolbami (`zeme.json`, `zeme_import.py`, `zeme.py`)
- **Český statistický úřad (ČSÚ), Číselník zemí (CZEM, kodcis 86)**
  - Data URL: `https://apl.czso.cz/iSMS/do_cis_export?kodcis=86&typdat=0&cisjaz=203&format=2`
  - Licence: CC BY 4.0 (`https://csu.gov.cz/podminky_pro_vyuzivani_a_dalsi_zverejnovani_statistickych_udaju_csu`, `https://creativecommons.org/licenses/by/4.0/`).
  - Ověřeno: `2026-12-24`.
- **Unicode CLDR JSON (`codeMappings.json`, `cs/territories.json`)**
  - Data URL: `https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-core/supplemental/codeMappings.json` a `https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/cs/territories.json`
  - Licence: Unicode License v3 (`https://github.com/unicode-org/cldr-json/blob/main/LICENSE`).
  - Ověřeno: `2026-12-24`.
- **Google libphonenumber (`PhoneNumberMetadata.xml`, ITU-T E.164 předvolby)**
  - Data URL: `https://raw.githubusercontent.com/google/libphonenumber/master/resources/PhoneNumberMetadata.xml`
  - Licence: Apache License 2.0 (`https://github.com/google/libphonenumber/blob/master/LICENSE`).
  - Ověřeno: `2026-12-24` (celkem 249 jedinečných zemí ISO 3166-1, 242 s předvolbou E.164).

### 4.3 DIČ a ověření přes EU VIES (`dic_staty.json`, `dic_import.py`, `dic.py`)
- **Evropská komise, VIES on-the-Web REST API**
  - Seznam států (obnova): `https://ec.europa.eu/taxation_customs/vies/rest-api/check-status`
  - Ověření DIČ (živý dotaz): `https://ec.europa.eu/taxation_customs/vies/rest-api/check-vat-number`
  - Licence / podmínky: Veřejná služba Evropské komise dle nařízení Rady (EU) č. 904/2010 (`https://ec.europa.eu/taxation_customs/vies/#/disclaimer`). Určeno pro přímé ověřování obchodních partnerů, bez hromadného ukládání. České DIČ o 9 nebo 10 číslicích (rodné číslo živnostníka) se ověřuje pouze v prohlížeči a nikdy neopouští zařízení uživatele.
  - Ověřeno: `2026-12-24` (28 kódů států EU a Severního Irska `XI`).

### 4.4 Datové schránky orgánů veřejné moci (`datovky_ovm.json`, `datovky_import.py`, `datovky.py`)
- **Digitální a informační agentura (DIA), ISDS Seznam držitelů datových schránek OVM**
  - Data URL: `https://www.datovka.gov.cz/sds/datafile?format=xml&service=seznam_ds_ovm_gov`
  - Schéma XSD: `https://www.datovka.gov.cz/sds/datafile?format=xsd&service=seznam_ds`
  - Licence / podmínky: Veřejný seznam dle § 14b zákona č. 300/2008 Sb., úřední dílo bez autorskoprávní ochrany dle § 3 písm. a) zákona č. 121/2000 Sb. Importér vyřazuje podtyp `15`, všechny záznamy s křestním jménem nebo příjmením a schránky, které mají jméno člověka jen v názvu (zástupci exekutorů, hostující insolvenční správci), takže soubor obsahuje pouze veřejné instituce bez osobních údajů fyzických osob.
  - Ověřeno: `2026-12-24` (17 930 datových schránek OVM, 1,59 MB).

### 4.5 Obory činnosti CZ-NACE 2025 a SK NACE Rev. 2.1 (`nace.json`, `nace_sk.json`, `nace_import.py`, `nace_sk_import.py`, `nace.py`)
- **Český statistický úřad (ČSÚ), Klasifikace ekonomických činností CZ-NACE 2025**
  - Data URL: `https://vdb.czso.cz/opendata/ciselniky/polozky?kod=CZ_NACE_RES2025`
  - Licence: CC BY 4.0 (`https://csu.gov.cz/podminky_pro_vyuzivani_a_dalsi_zverejnovani_statistickych_udaju_csu`, `https://creativecommons.org/licenses/by/4.0/`).
  - Ověřeno: `2026-12-24` (1 765 položek).
- **Slovenská klasifikace ekonomických činností SK NACE Rev. 2.1 (`nace_sk.json`)**
  - Data URL: Úřad pro publikace EU SPARQL (`https://publications.europa.eu/webapi/rdf/sparql`, schéma `http://data.europa.eu/ux2/nace2.1/nace2.1`, jazyk `sk`, odpovídá Delegovanému nařízení Komise (EU) 2023/137 a číselníku ŠÚ SR `CL010579` v MetaIS).
  - Licence: CC BY 4.0 (Rozhodnutí Komise 2011/833/EU, EU Vocabularies).
  - Ověřeno: `2026-12-25` (1 047 položek ve všech 4 úrovních: 22 sekcí, 87 oddílů, 287 skupin, 651 tříd).

## 5. Slovenské otevřené zdroje

### 5.1 Slovenské adresy: Register adries MV SR (`sk_adresy_import.py`)
- **Národný katalóg otvorených dát (data.gov.sk / data.slovensko.sk):** dataset `Adresy podľa krajov (csv)` (`https://data.gov.sk/set/b27f57f1-7e76-45e0-8968-631f9176b2e9`).
- **Správce:** Ministerstvo vnútra SR (MV SR).
- **Licence:** Creative Commons **CC0 1.0 Universal** (Public Domain Dedication, bez omezení komerčního užití a dalšího šíření; v katalogu výslovně `Neobsahuje osobné údaje`).
- **Aktualizace a obsah:** čtvrtletně, UTF-8 CSV (cca 155,5 MB pro celé Slovensko, 1 746 412 platných adres ve všech 8 krajích a 2 927 obcích). Součástí zdroje MV SR jsou přímo i PSČ (vyplněno u 99,97 % adres; u 449 adres PSČ v registru chybí).
- **Ověřeno:** `2026-12-25`.

### 5.2 Slovenské firmy: Register právnických osôb (RPO, `firmy.py`)
- **API URL:** `https://api.statistics.sk/rpo/v1/search` (katalog: `https://data.gov.sk/set/b2325a3a-e702-47d0-8fa1-13739f3d2370`).
- **Správce:** Štatistický úrad SR (ŠÚ SR).
- **Licence:** Creative Commons **CC BY 4.0** (bez API klíče a registrace, průběžně aktualizováno). Podmínky vrací samo API v poli `license`.
- **Poznámka:** veřejný endpoint RPO vrací IČO, obchodní jméno, sídlo a stav (aktivní/zaniklá), neobsahuje DIČ/IČ DPH. Jsou v něm i živnostníci pod svým jménem. Odpovědi se drží jen den v paměti a nikam se neukládají.
- **Ověřeno:** `2026-12-25`.

### 5.3 Elektronické schránky slovenských OVM (`ovm_sk.json`, `ovm_sk_import.py`, `datovky.py`)
- **Data URL:** `https://slovensko.sk/static/zoznam-ovm/zoznam-ovm.csv` (katalog: `https://data.gov.sk/set/89d2eb46-0b1f-49d1-925a-986c9c2b8e07`, Zoznam všetkých elektronických schránok OVM).
- **Správce:** Národná agentúra pre sieťové a elektronické služby (NASES).
- **Licence:** Creative Commons **CC BY 4.0**.
- **Zpracování:** v katalogu je sice `Neobsahuje osobné údaje`, seznam ale vede jménem notáře, exekutory a správce konkurzní podstaty. Importér je vyřazuje, stejně jako záznamy označené slovem test a schránky, do kterých se podle názvu nemá nic posílat (`NEDORUČOVAŤ`, `nezasielať`). Zkušební záznamy, které NASES vede bez takového označení, v souboru zůstávají.
- **Ověřeno:** `2026-12-27` (11 326 z 13 446 schránek OVM ve formátu `ico://sk/...`).

### 5.4 Slovenské názvy zemí (`zeme.json`, `zeme_import.py`)
- **Unicode CLDR JSON (`sk/territories.json`):** `https://raw.githubusercontent.com/unicode-org/cldr-json/main/cldr-json/cldr-localenames-full/main/sk/territories.json`, licence Unicode License v3. Ověřeno `2026-12-25`.

### 5.5 Slovenská křestní jména a příjmení (`jmena.tsv`, `jmena_import.py`)
- **Wikidata (CC0 1.0 Universal):** rozšířený výběr slovenských křestních jmen a příjmení (`wdt:P27 wd:Q214`, 477 křestních jmen a 702 příjmení s původem `sk` nebo `jen-sk` z celkem 20 922 záznamů v `jmena.tsv`, pouze četnosti jmen, ne konkrétní lidé). Původ `jen-sk` mají jména, která se nabízejí jen ve slovenském režimu.
- **Prověřené a nepoužité zdroje:** celostátní otevřená statistika četností slovenských příjmení od ŠÚ SR ani MV SR v `data.gov.sk` neexistuje; dílčí obecní datasety (Zvolen, Trnava, Levice, Žilina) pokrývají jen jednotlivá města a při četnosti 1 mohou identifikovat konkrétní obyvatele, proto se nepoužívají.
