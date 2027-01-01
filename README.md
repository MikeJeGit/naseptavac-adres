![Našeptávač adres: 5 000 Kč ročně? stáhni si to zadarmo](docs/hlavicka.png)

# Našeptávač adres

<!-- HVEZDY odznak cs naseptavac-adres -->
<!-- /HVEZDY -->

**Otevřená alternativa k Foxentry: na vlastním serveru, bez plateb za dotazy a navíc s kontrolou čísla účtu a IBAN.**

Napovídá české a slovenské adresy a hlídá překlepy ve formulářích. Běží na vlastním serveru.

[English](README.en.md)

## Příběh

**Co mě sralo.** Platit každý rok za to, že formulář napoví adresu. Nejlevnější tarif [Foxentry](https://foxentry.com/cs/) stojí podle [veřejného ceníku](https://foxentry.com/cs/cenik/) asi 5 000 Kč ročně: 349 Kč měsíčně při platbě na rok je 4 188 Kč bez DPH a 5 067 Kč s DPH (ověřeno 31. 12. 2026).

**Co jsem s tím udělal.** Napsal jsem si to sám.

**Co z toho máte vy.** Stáhnete si to zadarmo. Vložíte jeden řádek do stránky, nezakládáte účet a za dotazy neplatíte. Vyzkoušíte si to [hned a bez instalace](#vyzkoušejte-hned-bez-instalace), na ostrý provoz potřebujete vlastní server.

Jestli nechcete provozovat vlastní server nebo potřebujete adresy i z jiných zemí než z Česka a Slovenska, hotová služba vám poslouží líp.

![Do políčka Adresa se píše „vaclavske nam“, formulář nabídne adresy, po výběru doplní město a PSČ. U e-mailu jan@gamil.cz nabídne opravu na jan@gmail.com.](docs/ukazka.gif)

![Formulář našeptává adresy z Václavského náměstí i přes překlep](docs/snimek.png)

## Co umí

- **Adresy** z RÚIAN, přes 3 miliony, a ze slovenského Registra adries, 1,7 milionu ze všech krajů. Snese chybějící háčky, překlepy i zkratky (`Vaclvske nam`, `ul. Vodickova 10`, na Slovensku třeba `Hodzvoo namestie 1`), větší města řadí výš.
- **E-mail a doména:** našeptává 370 ověřených poštovních domén, české a slovenské napřed. Opraví překlep v doméně i koncovku, která neexistuje (`.con` na `.com`, s odkazem Vrátit), pozná zrušené i jednorázové schránky a v DNS zjistí, jestli doména existuje a bere poštu.
- **Telefon** podle číslovacího plánu: pozná neexistující číslo, mobil, pevnou i placenou linku. U slovenských formulářů rozumí i zápisu s nulou (`0905 123 456`).
- **Číslo účtu a IBAN:** kontrolní součet domácího účtu i IBAN (přes 80 zemí), převod českého/slovenského účtu na IBAN a číselník bank ČR (ČNB) a SR (NBS) včetně BIC/SWIFT.
- **Firmy a DIČ:** české firmy podle IČO nebo názvu z registru ARES, slovenské z Registra právnických osôb (RPO, DIČ neuvádí). U DIČ ze zemí EU zkontroluje tvar a firemní ověří přímo v EU VIES, což jde vypnout. České DIČ živnostníka o 9 nebo 10 číslicích obsahuje rodné číslo, proto zůstane v prohlížeči a nikam se neposílá.
- **Jména:** zná přes 20 tisíc křestních jmen a příjmení, napovídá je při psaní, srovná velká písmena a tituly a navrhne háčky (`tomas dvorak` na `Tomáš Dvořák`). Nepřechýlená a cizí jména nechá být.
- **Země světa:** 249 zemí a území česky i slovensky s ISO kódy a telefonními předvolbami. Rozumí i tomu, jak se jim běžně říká: Holandsko, Anglie, Amerika.
- **Datové schránky OVM:** kontrola ID a našeptávání téměř 18 tisíc schránek českých úřadů, soudů, obcí a škol z otevřeného seznamu ISDS a přes 11 tisíc elektronických schránek slovenských úřadů a škol (bez fyzických osob).
- **Obory CZ-NACE 2025 a SK NACE:** kontrola a našeptávání přes 1 760 českých a přes 1 040 slovenských oborů ekonomické činnosti.
- **Slovenské hlášky** ve formuláři i v API.

## Vyzkoušejte hned, bez instalace

Vložte do stránky s formulářem jeden řádek a políčko s adresou začne napovídat. Běží to u nás, nic nestahujete ani nezakládáte:

```html
<script src="https://naseptavac.mikeo.cz/naseptavac.js" defer></script>
```

Políčko pozná podle jména `adresa`, `ulice` nebo `address`, jinak mu dejte `data-naseptavac="adresa"`. Obec a PSČ se doplní do políček `data-naseptavac="mesto"` a `data-naseptavac="psc"`. Bez webu si to zkusíte v terminálu:

```sh
curl "https://naseptavac.mikeo.cz/api/adresy?q=vaclavske+nam"
```

Co od toho čekat:

- Je to na zkoušku a pro malé weby. Umí jen české adresy. Slovenské adresy, e-maily, telefony, účty, firmy a zbytek máte na vlastním serveru.
- Limity: 30 dotazů za minutu a 300 denně na jednu IP adresu (lidé v jedné firmě ji mívají společnou), 1 000 denně na jeden web a na jednu síť IPv6 (/48), 20 000 denně pro všechny dohromady. Na vyplnění jedné adresy padne obvykle kolem šesti dotazů. Když limit dojde, políčko zůstane obyčejným políčkem a formulář jde dál odeslat.
- Bez záruky. Služba může vypadnout, změnit se nebo ji můžeme vypnout.
- Co člověk do políčka s adresou píše, posílá se na náš server a cestou jde přes Cloudflare. Dotazy neukládáme ani nelogujeme, IP adresu a jméno webu držíme jen v paměti, abychom spočítali limit. Napište to návštěvníkům do zásad ochrany soukromí.
- U adres uveďte zdroj ČÚZK.

Na ostrý provoz si spusťte vlastní server, je to [jeden příkaz](#spuštění).

## Srovnání s Foxentry

| | Našeptávač adres | Foxentry |
|---|---|---|
| Navíc u nás | Kontrola zadaného čísla účtu a IBAN, našeptávání datových schránek úřadů | [Přehled API](https://developers.foxentry.com/) uvádí pět skupin: firmy, e-maily, adresy, jména a telefony |
| Navíc u nás | Otevřený kód (MIT) na vlastním serveru, za dotazy se neplatí | [Placená služba](https://foxentry.com/cs/cenik/), nejlevnější tarif 436 Kč měsíčně bez DPH (349 Kč při platbě na rok), v ceně třeba 15 000 našeptání adres měsíčně |
| Stejné | České a slovenské adresy a firmy, překlepy v e-mailu, telefony, jména | [Totéž](https://foxentry.com/cs/) |
| Tady zatím zaostáváme | Adresy a firmy jen z Česka a Slovenska | [Adresy ve více než 40 zemích](https://foxentry.com/cs/adresy/), [firmy i z Polska, Rakouska a Maďarska](https://foxentry.com/cs/naseptavani-firem/) |
| Tady zatím zaostáváme | E-mail kontroluje jen po doménu, telefon jen podle číslovacího plánu | Ověří, že [schránka](https://foxentry.com/cs/validace-a-oprava-emailu/) i [telefonní číslo](https://foxentry.com/cs/validace-cisel/) opravdu existují |
| Tady zatím zaostáváme | Server si provozujete sami, hotové doplňky pro e-shopy chybí | [Hotová napojení](https://foxentry.com/cs/instalace/) třeba na Shoptet a WordPress, podpora, [čištění starých databází](https://foxentry.com/cs/zpetna-oprava-dat/) a [údaje o rizikovosti firem](https://foxentry.com/cs/naseptavani-firem/) |

Kde za Foxentry zaostáváme, to se dá změnit: kód je tady na GitHubu. Chybí vám další země, ověření schránky nebo doplněk pro e-shop? Napište do [Issues](https://github.com/MikeJeGit/naseptavac-adres/issues), nebo rovnou pošlete úpravu.

Údaje o Foxentry jsou z jejich webu, ověřené 31. 12. 2026. Přesnost ani rychlost jsem proti sobě neměřil. S Foxentry nemáme nic společného. Zmiňujeme je jen kvůli srovnání.

## Spuštění

S Dockerem:

```sh
docker compose up
```

Bez něj, stačí Python 3.11 a novější:

```sh
./spustit.sh
```

Při prvním spuštění se stáhnou adresy z ČÚZK (asi 63 MB) a sestaví databáze, trvá to zhruba minutu. Pak otevřete <http://127.0.0.1:3070>.

### Slovenské adresy

Stahují se zvlášť (asi 160 MB, hotová databáze má 50 MB), aby je nemusel tahat ten, kdo je nepotřebuje. V Dockeru nastavte v `compose.yaml` proměnnou `STAHNI_SK` na `"1"`, bez Dockeru spusťte:

```sh
./spustit.sh --stahni-sk
```

Slovenské firmy, telefony, účty a hlášky fungují i bez téhle databáze.

## Vložení do webu

```html
<script src="https://vas-server.example/naseptavac.js" defer></script>
```

Když formulář běží na jiné doméně než našeptávač, povolte ji v proměnné `CORS_DOMENY` (viz [Nastavení](#nastavení)), jinak prohlížeč odpovědi zahodí.

Políčka se jménem, e-mailem, telefonem a adresou si skript najde sám. Ostatní označte:

```html
<input name="ico"     data-naseptavac="ico">
<input name="firma"   data-naseptavac="firma">
<input name="dic"     data-naseptavac="dic">
<input name="ucet"    data-naseptavac="ucet">
<input name="iban"    data-naseptavac="iban">
<input name="zeme"    data-naseptavac="zeme">
<input name="datovka" data-naseptavac="datovka">
<input name="nace"    data-naseptavac="nace">
<input name="web"     data-naseptavac="domena">
<input name="heslo"   data-naseptavac="off">
```

Po výběru adresy nebo firmy se ve stejném formuláři vyplní i políčka označená `data-naseptavac="ulice"`, `"mesto"`, `"psc"` a `"dic"`. Kdo chce data po částech, poslouchá události `naseptavac:adresa`, `naseptavac:firma`, `naseptavac:jmeno`, `naseptavac:zeme`, `naseptavac:datovka` a `naseptavac:nace`.

Formulář je český, dokud neřeknete jinak. Slovensko nebo obě země zapnete na skriptu, na formuláři nebo na jednom políčku. U návrhů adres je vidět vlaječka země, i ta jde vypnout:

```html
<form data-naseptavac-zeme="SK">                              <!-- slovenské údaje i hlášky -->
<form data-naseptavac-zeme="CZ,SK" data-naseptavac-jazyk="sk"> <!-- obě země, hlášky slovensky -->
<form data-naseptavac-vlajky="off">                           <!-- návrhy adres bez vlajek -->
```

Skript člověku při vyplňování pomáhá, ale odeslání formuláře sám nezastaví. Data proto vždy zkontrolujte i na svém serveru, klidně stejným API.

## API

| Dotaz | Odpověď |
|---|---|
| `GET /api/adresy?q=dlouha 5 praha` | `{"adresy": [{"text", "ulice", "cp", "co", "obec", "psc", "kod", "zeme", …}]}` |
| `GET /api/firmy?q=00006947` | `{"firmy": [{"nazev", "ico", "dic", "aktivni", "adresa", …}]}` |
| `GET /api/jmena?q=nov&typ=prijmeni` | `{"jmena": [{"text", "typ", "pohlavi"}]}` |
| `GET /api/emaily` | `{"domeny": ["gmail.com", "seznam.cz", …]}` |
| `GET /api/banky?q=fio` | `{"banky": [{"zeme", "kod", "nazev", "bic"}]}` |
| `GET /api/iban?ucet=19-2000145399/0800&zeme=CZ` | převod účtu ČR/SR na IBAN včetně banky a BIC |
| `GET /api/zeme?q=holandsko` | `{"zeme": [{"kod", "kod3", "nazev", "predvolba", "eu", …}]}` |
| `GET /api/datovky?q=soud brno` | `{"datovky": [{"id", "ico", "nazev", "obec", "psc"}]}` |
| `GET /api/nace?q=programovani` | `{"nace": [{"kod", "kod_cisty", "nazev", "uroven"}]}` |
| `GET /api/kontrola?email=&domena=&tel=&ucet=&iban=&jmeno=&zeme=&dic=&datovka=&nace=` | za každý údaj `ok` a podle potřeby `chyba`, `navrh`, `oprava`, `varovani`, `format` (pro živé ověření DIČ přidejte `&vies=1`) |
| `GET /health` | jestli služba běží, z kdy má data a jestli vyšla nová verze (`nova_verze`) |

Pole `kod` je u českých adres číslo, u slovenských text.

Bez dalšího nastavení se hledá v českých datech. Za Slovensko přidejte `&zeme=SK`, za obě země `&zeme=CZ,SK`, slovenské hlášky zapne `&jazyk=sk`. U `/api/kontrola` se země volí přes `&krajina=SK`, protože `zeme` tam znamená kontrolovaný název státu. Převod účtu na IBAN bere jen jednu zemi.

Příklad z terminálu:

```sh
curl "http://127.0.0.1:3070/api/adresy?q=vaclavske+nam"
curl "http://127.0.0.1:3070/api/adresy?q=hodzovo+namestie+1&zeme=SK"
curl "http://127.0.0.1:3070/api/kontrola?email=jan@gamil.cz&ucet=19-2000145399/0800"
```

Slovenské adresy vrací až po stažení slovenské databáze (`python3 sk_adresy_import.py data/ra_sk.sqlite`), do té doby přijde prázdný seznam.

## MCP pro AI asistenty

Claude, Cursor, Codex a další asistenti, kteří umí [MCP](https://modelcontextprotocol.io/), můžou stejná data a kontroly používat přímo v konverzaci. Server běží u vás na počítači, asistent si ho spouští sám a služba na portu 3070 k tomu běžet nemusí.

### Instalace

**1. Nainstalujte [uv](https://docs.astral.sh/uv/getting-started/installation/).** Python ani git nepotřebujete, Python si uv stáhne samo.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh                                            # Mac a Linux
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"         # Windows
```

**2. V novém okně terminálu stáhněte server a české adresy** (asi 63 MB, zhruba minuta). Na konci se vypíše, kam se uložily:

```sh
uvx --from https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip naseptavac-adres-mcp --stahni
```

**3. Přidejte ho do svého asistenta:**

- **Claude Code**

  ```sh
  claude mcp add -s user naseptavac-adres -- uvx --from https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip naseptavac-adres-mcp --stahni
  ```

- **Codex**

  ```sh
  codex mcp add naseptavac-adres -- uvx --from https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip naseptavac-adres-mcp --stahni
  ```

- **Cursor:** [přidat jedním kliknutím](https://cursor.com/en/install-mcp?name=naseptavac-adres&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJodHRwczovL2dpdGh1Yi5jb20vTWlrZUplR2l0L25hc2VwdGF2YWMtYWRyZXMvYXJjaGl2ZS9yZWZzL2hlYWRzL21haW4uemlwIiwibmFzZXB0YXZhYy1hZHJlcy1tY3AiLCItLXN0YWhuaSJdfQ%3D%3D), nebo vložte nastavení níže do `~/.cursor/mcp.json`.

- **Claude Desktop:** z [vydání](https://github.com/MikeJeGit/naseptavac-adres/releases/latest) 0.2.0 a novějšího stáhněte `naseptavac-adres.mcpb` a otevřete ho. Kroky 1 a 2 k tomu nepotřebujete, adresy se stáhnou samy při prvním spuštění. Druhá cesta je vložit nastavení níže do `claude_desktop_config.json` (Settings, Developer, Edit Config).

- **Ostatní programy** mívají nastavení v JSON:

  ```json
  {
    "mcpServers": {
      "naseptavac-adres": {
        "command": "uvx",
        "args": ["--from", "https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip", "naseptavac-adres-mcp", "--stahni"]
      }
    }
  }
  ```

Když program `uvx` nenajde, napište místo něj celou cestu, vypíše ji `which uvx` (na Windows `where uvx`).

Pak asistentovi napište třeba: „Ověř adresu Vodičkova 10 Praha a zkontroluj e-mail jan@gamil.cz.“ Měl by vrátit Vodičkovu 677/10 se PSČ 110 00 a navrhnout jan@gmail.com.

Slovenské adresy přidá přepínač `--stahni-sk` za `--stahni` (v krocích 2 i 3, dalších asi 160 MB). Novou verzi serveru stáhne krok 2 s `uvx --refresh`. Adresy vycházejí jednou měsíčně: smažte soubor `ruian.sqlite` a krok 2 zopakujte, Claude Desktop stačí restartovat. Soubor je ve složce `naseptavac-adres`, na Macu v `~/Library/Application Support`, na Linuxu v `~/.local/share`, na Windows v `%LOCALAPPDATA%`.

Máte repo naklonované? Po `./spustit.sh` stačí `claude mcp add naseptavac-adres -- /cesta/naseptavac-adres/.venv/bin/python /cesta/naseptavac-adres/mcp_server.py`, cesty musí být celé.

### Nástroje

| Nástroj | Co dělá |
|---|---|
| `najdi_adresu` | Najde českou nebo slovenskou adresu i přes překlepy. Když zadání sedí na jedinou skutečnou adresu, vrátí ji v poli `jista`. Jinak řekne, co doplnit, a dá návrhy na výběr. |
| `najdi_firmu` | Firmy podle IČO nebo názvu z ARES a RPO, u českých i DIČ |
| `zkontroluj_udaje` | Adresa, e-mail, doména, telefon, účet, IBAN, jméno, stát, DIČ, datová schránka a NACE. Jednotlivě, nebo přes `radky` až 50 záznamů najednou se souhrnem, které mají chybu. |
| `ucet_na_iban` | Převod českého nebo slovenského účtu na IBAN |
| `hledej_v_ciselniku` | Banky (i celý seznam), země, datové schránky úřadů, obory NACE, křestní jména, příjmení a doplnění rozepsaného e-mailu |

Pozor na soukromí: co asistentovi napíšete a co mu nástroje vrátí, zpracuje i jeho poskytovatel. Samotné rodné číslo server odmítne a do žádného registru ho nepošle. Když ho ale napíšete do konverzace sami, server tomu zabránit nemůže. DIČ živnostníka s předponou CZ je veřejný údaj, ve výsledcích firem proto zůstává a server u něj zkontroluje tvar, do EU VIES ho neposílá. Ostatní DIČ se ve VIES ověří, jen když si o to asistent řekne.

## Nastavení

Proměnné prostředí:

| Proměnná | Výchozí | Význam |
|---|---|---|
| `HOST`, `PORT` | `127.0.0.1`, `3070` | kde služba poslouchá |
| `CORS_DOMENY` | prázdné | weby, které smí API volat, např. `example.cz, http://localhost:8080` |
| `ZA_PROXY` | `0` | `1`, když je služba za nginxem, který posílá `X-Real-IP` |
| `LIMIT_ZA_MINUTU` | `240` | dotazů za minutu z jedné IP |
| `RUIAN_DB` | `data/ruian.sqlite` | cesta k databázi českých adres |
| `SK_DB` | `data/ra_sk.sqlite` | cesta k databázi slovenských adres |
| `STAHNI_SK` | `0` | `1` při startu stáhne slovenské adresy, když ještě chybí |
| `ARES`, `ARES_ZA_MINUTU` | `1`, `120` | hledání firem a jeho strop ven |
| `RPO`, `RPO_ZA_MINUTU` | `1`, `60` | hledání slovenských firem a jeho strop ven |
| `VIES`, `VIES_TIMEOUT` | `1`, `6` | živé ověření firemního DIČ v EU VIES a jeho časový limit v sekundách |
| `DNS_KONTROLA`, `DNS_LIMIT_ZA_MINUTU` | `1`, `60` | ověřování domén v DNS a strop dotazů na IP |
| `KONTROLA_VERZE` | `1` | `0` vypne kontrolu nových verzí na GitHubu |
| `UVODNI_TEXT` | prázdné | text na úvodní stránce místo ukázky |

Nové české adresy vycházejí jednou měsíčně: `python3 ruian_import.py data/ruian.sqlite` a restart služby. Slovenské vycházejí čtvrtletně: `python3 sk_adresy_import.py data/ra_sk.sqlite`. Ukázka pro nginx a systemd je v [docs/provoz.md](docs/provoz.md).

## Co Mike plánuje, až bude čas (nebo jej předběhněte)

- **Adresy a firmy z dalších zemí.** Dnes umí Česko a Slovensko, každá další země potřebuje svůj otevřený registr a import.
- **DIČ a IČ DPH slovenských firem.** Dnes je u slovenské firmy nenajde, protože je veřejný registr RPO neuvádí, a hledá se jiný zdroj.
- **Ověření, že e-mailová schránka opravdu existuje.** Dnes pozná překlep, jednorázovou adresu a doménu, která nebere poštu, ale na samotnou schránku se neptá.
- **Podrobnější kontrola zahraničních telefonů.** Dnes je API hlídá podle číslovacího plánu (bez knihovny `phonenumberslite` jen podle délky) a políčko ve formuláři má na výběr jen předvolby +420 a +421.
- **Měsíční obnova adres bez restartu.** Dnes nová data stáhnete jedním příkazem a službu restartujete.
- **Balíčky pro React a WooCommerce.** Dnes se do stránky vkládá jeden řádek, hotový doplněk chybí.
- **Hromadná kontrola CSV.** Dnes zvládne tabulku po 50 řádcích AI asistent přes [MCP](#mcp-pro-ai-asistenty), samostatný příkaz na celý soubor chybí.

Celý seznam je v [PLAN.md](PLAN.md). Chcete něco z toho dřív? Pošlete úpravu, nebo napište do [Issues](https://github.com/MikeJeGit/naseptavac-adres/issues).

## Soukromí

Dotazy se nikam nezapisují ani nelogují, jen odpovědi registrů firem a DNS si server nejvýš den drží v paměti, ať se neptá dvakrát. Ven ze serveru jde jen samotná doména e-mailu nebo webu do DNS, hledaná firma do ARES nebo u slovenských formulářů do RPO a firemní DIČ do EU VIES. Widget ho tam ověřuje sám, vypnete to na políčku atributem `data-naseptavac-vies="off"` nebo na serveru proměnnou `VIES=0`. Vypnout jde i všechno ostatní. České DIČ živnostníka o 9 nebo 10 číslicích (rodné číslo) neopouští prohlížeč, na server ani do VIES se neposílá. Jinak je to, když data používá AI asistent, viz [MCP](#mcp-pro-ai-asistenty).

Po spuštění se server ještě zeptá GitHubu, jestli nevyšla novější verze, nejvýš jednou za 24 hodin. Volá `https://api.github.com/repos/MikeJeGit/naseptavac-adres/releases/latest` a prozradí mu jen svoje číslo verze (`User-Agent: naseptavac-adres/<verze>`), žádný token. Když nová verze je, napíše to do logu a v `/health` se objeví `nova_verze`, nic dalšího. Z prohlížečů vašich návštěvníků se GitHub nevolá nikdy. Vypnete to proměnnou `KONTROLA_VERZE=0`.

## Testy

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s testy
```

Běží bez internetu na malém smyšleném výřezu dat. Testy widgetu v prohlížeči potřebují navíc Playwright (`.venv/bin/pip install playwright && .venv/bin/playwright install chromium`), jinak se přeskočí.

## Jak přispět

Chybu nebo nápad napište do [Issues](https://github.com/MikeJeGit/naseptavac-adres/issues). Nejvíc pomůže příklad: co jste napsali do políčka, co se stalo a co jste čekali. Berte vymyšlené údaje, Issues čte každý.

Úpravu pošlete jako pull request: repo si forkněte, udělejte větev, přidejte test na to, co měníte, a pusťte testy podle návodu výš.

Beru opravy, nové funkce i další země. Nový zdroj dat musí být oficiální nebo ověřitelný, s licencí, která dovoluje data šířit, a zapsaný v [DATA_SOURCES.md](DATA_SOURCES.md). Neověřené seznamy, data stažená z cizích webů bez svolení a osobní údaje skutečných lidí neberu.

## Dejte hvězdičku

Jestli vám to ušetřilo čas nebo nervy, dejte tomu hvězdičku, tlačítko Star je nahoře na stránce. Poznám podle ní, že to někdo používá, a ostatní projekt snáz najdou.

<!-- HVEZDY graf cs naseptavac-adres -->
<!-- /HVEZDY -->

## Licence a zdroje

Kód je pod licencí [MIT](LICENSE). Přehled všech datových zdrojů, URL a licencí (bez ShareAlike) je v [DATA_SOURCES.md](DATA_SOURCES.md), texty převzatých licencí v [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md):

- Adresy: RÚIAN, Český úřad zeměměřický a katastrální, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Když adresy zobrazujete, uveďte zdroj ČÚZK.
- Slovenské adresy: [Register adries](https://data.gov.sk/set/b27f57f1-7e76-45e0-8968-631f9176b2e9), Ministerstvo vnútra SR, CC0 1.0.
- Slovenské firmy: [Register právnických osôb](https://data.gov.sk/set/b2325a3a-e702-47d0-8fa1-13739f3d2370), Štatistický úrad SR, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Když je zobrazujete, uveďte zdroj ŠÚ SR.
- Firmy a DIČ: [ARES](https://ares.gov.cz/) (Ministerstvo financí ČR) a [EU VIES](https://ec.europa.eu/taxation_customs/vies/) (Evropská komise). Údaje jsou informativní.
- Banky a IBAN: číselník [ČNB](https://www.cnb.cz/cs/platebni-styk/ucty-kody-bank/) a [NBS](https://nbs.sk/platby/vseobecne-informacie/ciselniky-a-registre/prevodnik-sk/).
- Jména, země a obory CZ-NACE 2025: [ČSÚ](https://csu.gov.cz/) (CC BY 4.0, upravené a odvozené údaje), [Wikidata](https://www.wikidata.org/wiki/Wikidata:Copyright) (CC0 1.0) a [Unicode CLDR](https://github.com/unicode-org/cldr-json) (Unicode License v3).
- Datové schránky OVM: otevřený seznam [ISDS (DIA)](https://www.datovka.gov.cz/) a [seznam elektronických schránek OVM](https://data.gov.sk/set/89d2eb46-0b1f-49d1-925a-986c9c2b8e07) (NASES, CC BY 4.0, upravený), oba bez fyzických osob.
- Obory SK NACE: slovenské znění NACE Rev. 2.1, [EU Vocabularies](https://op.europa.eu/en/web/eu-vocabularies) (Evropská unie, CC BY 4.0).
- E-maily a domény: [IANA TLD](https://data.iana.org/TLD/tlds-alpha-by-domain.txt) (Public Domain), [free-email-domains](https://github.com/microlinkhq/free-email-domains) (MIT), [disposable-email-domains](https://github.com/disposable-email-domains/disposable-email-domains) (CC0).
- Knihovny: [phonenumberslite](https://github.com/daviddrysdale/python-phonenumbers) (Apache 2.0) a [dnspython](https://www.dnspython.org/) (ISC). Služba běží i bez nich, jen kontroluje méně.
