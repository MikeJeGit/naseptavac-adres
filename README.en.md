![Address autocomplete: CZK 5,000 a year? get this one for free](docs/hlavicka-en.png)

# Našeptávač adres (Czech address autocomplete)

<!-- HVEZDY odznak en naseptavac-adres -->
<!-- /HVEZDY -->

**An open alternative to Foxentry: on your own server, no price per request, and it also checks bank accounts and IBANs.**

Suggests Czech and Slovak addresses and catches typos in forms. Runs on your own server.

[Česky](README.md)

## The story

**What pissed me off.** Paying every year so that a form can suggest an address. The cheapest [Foxentry](https://foxentry.com/) plan costs about CZK 5,000 a year according to their [public price list](https://foxentry.com/cs/cenik/): CZK 349 a month when paid yearly makes CZK 4,188 without VAT and CZK 5,067 with Czech VAT (checked on 31 December 2026).

**What I did about it.** I wrote my own.

**What you get.** You download it for free. One line in your page, no account, no price per request. You can try it [right now without installing anything](#try-it-now-nothing-to-install); for real use you need your own server.

If you don't want to run a server or need addresses outside Czechia and Slovakia, a ready-made service will suit you better.

![Typing "vaclavske nam" without accents brings up matching Czech addresses; picking one fills in the city and postcode. For the e-mail jan@gamil.cz the form suggests jan@gmail.com.](docs/ukazka-en.gif)

The form in the pictures is my own example in English. The suggestions are real Czech addresses and the widget's messages are in Czech or Slovak only.

![The form offers Wenceslas Square addresses despite a typo, suggests a fix for the e-mail and rejects an impossible account number; English labels explain the Czech messages](docs/snimek-en.png)

## What it does

- **Addresses** from RÚIAN, the Czech state register (over 3 million), and from the Slovak address register (1.7 million, all regions). Handles missing diacritics, typos and abbreviations (`Vaclvske nam`, `ul. Vodickova 10`) and lists bigger towns first.
- **E-mail and domains:** autocompletes 370 DNS-verified mail domains (Czech/Slovak first), fixes domain typos and endings that don't exist (`.con` to `.com`, with an Undo link), spots retired and disposable inboxes, and checks in DNS whether the domain exists and takes mail.
- **Phone numbers** checked against the numbering plan: non-existent numbers, mobile, landline, premium lines. Slovak forms also accept numbers with a leading zero (`0905 123 456`).
- **Bank accounts and IBAN:** domestic Czech/Slovak checksums, ISO 13616 IBAN validation (80+ countries), domestic-to-IBAN conversion, and CNB/NBS bank directories with BIC/SWIFT.
- **Companies and VAT IDs:** lookup by registration number (IČO) or name, Czech ones from ARES and Slovak ones from RPO (which has no VAT IDs), a format check for EU VAT IDs, and a live check of company VAT IDs in EU VIES, which you can turn off. A 9- or 10-digit VAT ID of a Czech sole trader contains their birth number, so it stays in the browser and is never sent anywhere.
- **Names:** knows over 20,000 given names and surnames, suggests them as you type, fixes capital letters and titles, and offers missing accents (`tomas dvorak` becomes `Tomáš Dvořák`). Foreign surnames and women's surnames without -ová are left alone.
- **Countries in Czech and Slovak:** 249 countries and territories (including common names like Holandsko, Anglie, Amerika, Kosovo) with ISO codes and E.164 calling codes.
- **Czech public authority data boxes (ISDS):** ID validation and autocomplete for nearly 18,000 ministries, courts, municipalities, and schools, plus over 11,000 Slovak ones (no natural persons).
- **Economic activities:** code validation and autocomplete for 1,760+ Czech (CZ-NACE 2025) and 1,040+ Slovak (SK NACE) classifications.

Messages shown to users are in Czech or Slovak.

## Try it now, nothing to install

Add one line to a page with a form and the address field starts suggesting. It runs on our server, so there is nothing to download and no account:

```html
<script src="https://naseptavac.mikeo.cz/naseptavac.js" defer></script>
```

It finds the field by its name, `address`, `adresa` or `ulice`; otherwise add `data-naseptavac="adresa"` to it. The town and postcode go to fields marked `data-naseptavac="mesto"` and `data-naseptavac="psc"`. No website at hand? Try it in a terminal:

```sh
curl "https://naseptavac.mikeo.cz/api/adresy?q=vaclavske+nam"
```

What to expect:

- It is for trying things out and for small websites. It knows Czech addresses only. Slovak addresses, e-mails, phone numbers, bank accounts, companies and the rest come with your own server.
- Limits: 30 requests a minute and 300 a day per IP address (people in one office often share one), 1,000 a day per website and per IPv6 network (/48), 20,000 a day for everybody together. Filling in one address usually takes about six requests. When a limit runs out, the field becomes an ordinary field again and the form can still be sent.
- No guarantees. The service can go down, change, or we may switch it off.
- What people type into the address field is sent to our server and passes through Cloudflare on the way. We don't store or log the queries; the IP address and the name of the website stay in memory only, to count the limits. Tell your visitors in your privacy policy.
- Credit ČÚZK as the source of the addresses.

For real use run your own server, it takes [one command](#run-it).

## Compared with Foxentry

| | This project | Foxentry |
|---|---|---|
| Extra here | Checks bank account numbers and IBANs, suggests data boxes of public authorities | The [API overview](https://developers.foxentry.com/) lists five groups: company, e-mail, location, name and phone |
| Extra here | Open source (MIT) on your own server, no price per request | [Paid service](https://foxentry.com/cs/cenik/), cheapest plan CZK 436 a month without VAT (CZK 349 if paid yearly), including for example 15,000 address suggestions a month |
| Same | Czech and Slovak addresses and companies, e-mail typos, phone numbers, names | [The same](https://foxentry.com/) |
| Where we still lag behind | Czech and Slovak addresses and companies only | [Addresses in more than 40 countries](https://foxentry.com/cs/adresy/), [companies from Poland, Austria and Hungary too](https://foxentry.com/cs/naseptavani-firem/) |
| Where we still lag behind | Checks an e-mail only down to its domain and a phone number only against the numbering plan | Verifies that the [mailbox](https://foxentry.com/cs/validace-a-oprava-emailu/) and the [phone number](https://foxentry.com/cs/validace-cisel/) really exist |
| Where we still lag behind | You run the server yourself, there are no ready-made e-shop plugins | [Ready-made integrations](https://foxentry.com/cs/instalace/) such as Shoptet and WordPress, support, [cleaning of old databases](https://foxentry.com/cs/zpetna-oprava-dat/) and [company risk data](https://foxentry.com/cs/naseptavani-firem/) |

Where we lag behind Foxentry can be changed: the code is right here on GitHub. Missing another country, a mailbox check or an e-shop plugin? Write to [Issues](https://github.com/MikeJeGit/naseptavac-adres/issues), or just send a change.

The facts about Foxentry come from their website, checked on 31 December 2026. I have not measured accuracy or speed side by side. We have nothing to do with Foxentry. We only mention them for comparison.

## Run it

```sh
docker compose up
```

or without Docker, with Python 3.11 or newer:

```sh
./spustit.sh
```

The first start downloads the address data (about 63 MB) and builds a SQLite database, which takes about a minute. Then open <http://127.0.0.1:3070>.

Slovak addresses are a separate download (about 160 MB, the finished database has 50 MB). Set `STAHNI_SK` to `"1"` in `compose.yaml`, or run `./spustit.sh --stahni-sk`. Slovak companies, phone numbers, bank accounts and messages work without it.

## Add it to a page

```html
<script src="https://your-server.example/naseptavac.js" defer></script>
```

Name, e-mail, phone and address fields are detected automatically. Mark the others with `data-naseptavac="ico"`, `"firma"` (company name), `"dic"` (VAT number), `"ucet"` (bank account), `"iban"`, `"zeme"` (country), `"datovka"` (Czech data box), `"nace"` (CZ-NACE code), `"domena"` (website domain), `"ulice"` (street), `"mesto"` (town), `"psc"` (postcode), or turn a field off with `"off"`. The events `naseptavac:adresa`, `naseptavac:firma`, `naseptavac:jmeno`, `naseptavac:zeme`, `naseptavac:datovka` and `naseptavac:nace` carry the structured data.

Forms are Czech by default. Add `data-naseptavac-zeme="SK"` (or `"CZ,SK"` for both countries) to the script, the form or a single field; `data-naseptavac-jazyk="sk"` switches the messages to Slovak. Address suggestions show a small flag of the country; turn it off with `data-naseptavac-vlajky="off"` on the script, form or field.

The script helps people fill the form in, but it does not stop the form from being sent. Always check the data on your server too, the same API will do.

## API

- `GET /api/adresy?q=dlouha 5 praha` returns up to 7 addresses
- `GET /api/firmy?q=00006947` returns companies by number or name
- `GET /api/jmena?q=nov&typ=prijmeni` returns up to 7 given names or surnames
- `GET /api/emaily` returns known mail domains for autocomplete
- `GET /api/banky?q=fio` searches Czech and Slovak banks by code, BIC or name
- `GET /api/iban?ucet=19-2000145399/0800&zeme=CZ` converts a CZ/SK bank account to IBAN
- `GET /api/zeme?q=holandsko` searches countries in Czech with ISO and calling codes
- `GET /api/datovky?q=soud brno` searches Czech public authority data boxes (OVM)
- `GET /api/nace?q=programovani` searches CZ-NACE 2025 economic activities
- `GET /api/kontrola?email=&domena=&tel=&ucet=&iban=&jmeno=&zeme=&dic=&datovka=&nace=` validates fields (add `&vies=1` for live VIES VAT lookup)
- `GET /health` tells you whether the service runs, how old its data is and whether a new version is out (`nova_verze`)

Unless you say otherwise, everything is Czech. Add `&zeme=SK` for Slovakia, `&zeme=CZ,SK` for both and `&jazyk=sk` for Slovak messages. On `/api/kontrola` the country is chosen with `&krajina=SK`, because `zeme` there is the country name being checked.

Quick curl example:

```sh
curl "http://127.0.0.1:3070/api/adresy?q=vaclavske+nam"
curl "http://127.0.0.1:3070/api/kontrola?email=jan@gamil.cz&ucet=19-2000145399/0800"
```

Settings are environment variables, listed in the [Czech README](README.md#nastavení). To call the API from another site, set `CORS_DOMENY=example.cz`. Behind a reverse proxy that sends `X-Real-IP`, set `ZA_PROXY=1`.

## MCP for AI assistants

Claude, Cursor, Codex and other assistants that speak [MCP](https://modelcontextprotocol.io/) can use the same data and checks in a conversation. The server runs on your computer, the assistant starts it on its own, and the HTTP service does not have to run.

### Install

**1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).** You need neither Python nor git; uv downloads Python itself.

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh                                            # Mac and Linux
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"         # Windows
```

**2. In a new terminal window, download the server and the Czech addresses** (about 63 MB, roughly a minute). When it finishes, it prints where they are:

```sh
uvx --from https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip naseptavac-adres-mcp --stahni
```

**3. Add it to your assistant:**

- **Claude Code**

  ```sh
  claude mcp add -s user naseptavac-adres -- uvx --from https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip naseptavac-adres-mcp --stahni
  ```

- **Codex**

  ```sh
  codex mcp add naseptavac-adres -- uvx --from https://github.com/MikeJeGit/naseptavac-adres/archive/refs/heads/main.zip naseptavac-adres-mcp --stahni
  ```

- **Cursor:** [add it with one click](https://cursor.com/en/install-mcp?name=naseptavac-adres&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyItLWZyb20iLCJodHRwczovL2dpdGh1Yi5jb20vTWlrZUplR2l0L25hc2VwdGF2YWMtYWRyZXMvYXJjaGl2ZS9yZWZzL2hlYWRzL21haW4uemlwIiwibmFzZXB0YXZhYy1hZHJlcy1tY3AiLCItLXN0YWhuaSJdfQ%3D%3D), or paste the settings below into `~/.cursor/mcp.json`.

- **Claude Desktop:** download `naseptavac-adres.mcpb` from [release](https://github.com/MikeJeGit/naseptavac-adres/releases/latest) 0.2.0 or newer and open it. You can skip steps 1 and 2; the addresses download on the first start. Or paste the settings below into `claude_desktop_config.json` (Settings, Developer, Edit Config).

- **Other programs** usually take JSON settings:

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

If a program cannot find `uvx`, use its full path, which `which uvx` prints (`where uvx` on Windows).

Then ask, for example: "Verify the address Vodičkova 10 Praha and check the e-mail jan@gamil.cz." You should get Vodičkova 677/10, postcode 110 00, and the suggestion jan@gmail.com.

For Slovak addresses add `--stahni-sk` after `--stahni` (in steps 2 and 3, about 160 MB more). To get a new server version, run step 2 with `uvx --refresh`. Addresses come out monthly: delete the file `ruian.sqlite` and repeat step 2, or just restart Claude Desktop. The file is in the `naseptavac-adres` folder under `~/Library/Application Support` on Mac, `~/.local/share` on Linux and `%LOCALAPPDATA%` on Windows.

Have you cloned the repo? After `./spustit.sh`, this is enough (use full paths): `claude mcp add naseptavac-adres -- /path/naseptavac-adres/.venv/bin/python /path/naseptavac-adres/mcp_server.py`.

### Tools

Tool names and messages are in Czech, assistants handle that fine.

| Tool | What it does |
|---|---|
| `najdi_adresu` | Finds a Czech or Slovak address despite typos. When the input fits exactly one real address, it is in the `jista` field. Otherwise the tool says what to add and offers suggestions. |
| `najdi_firmu` | Companies by ID (IČO) or name from ARES and RPO, Czech ones with their VAT ID |
| `zkontroluj_udaje` | Checks an address, e-mail, domain, phone, bank account, IBAN, name, country, VAT ID, data box and NACE code. One at a time, or up to 50 records at once through `radky`, with a summary of which ones are wrong. |
| `ucet_na_iban` | Converts a Czech or Slovak bank account to IBAN |
| `hledej_v_ciselniku` | Banks (or the full list), countries, public authority data boxes, NACE codes, first names, surnames, and completing a half-typed e-mail |

Whatever you tell the assistant and whatever the tools return is also processed by the assistant's provider. The server refuses a bare Czech birth number and never sends it to any register, but it cannot stop you from typing one into the conversation. The VAT ID of a sole proprietor with the CZ prefix is public, so it stays in company results; the server checks its format only and does not send it to EU VIES. Other VAT IDs are checked in VIES only when the assistant asks for it.

## What Mike plans when he finds the time (or beat him to it)

- **Addresses and companies from more countries.** Today it covers Czechia and Slovakia; every other country needs its own open register and import.
- **VAT IDs of Slovak companies.** Today you won't find them, because the public RPO register doesn't list them, and another source is being sought.
- **Checking that a mailbox really exists.** Today it catches a typo, a disposable address and a domain that takes no mail, but it doesn't ask about the mailbox itself.
- **A closer check of foreign phone numbers.** Today the API checks them against the numbering plan (without the `phonenumberslite` library only by length) and the form field offers just the +420 and +421 prefixes.
- **Monthly address updates without a restart.** Today you download new data with one command and restart the service.
- **React and WooCommerce packages.** Today you add one line to the page; there is no ready-made plugin.
- **Bulk CSV check.** Today an AI assistant can check a table 50 rows at a time through [MCP](#mcp-for-ai-assistants); a separate command for a whole file is missing.

The full list is in [PLAN.md](PLAN.md) (in Czech). Want something sooner? Send a change, or write to [Issues](https://github.com/MikeJeGit/naseptavac-adres/issues).

## Privacy

Queries are neither written to disk nor logged; only answers from the company registers and DNS stay in memory for up to a day, so the server does not ask twice. Only the e-mail or website domain (DNS), the company you search for (ARES, or RPO on Slovak forms), and company VAT IDs (EU VIES) leave your server. The widget checks them in VIES on its own; turn it off with `data-naseptavac-vies="off"` on the field or `VIES=0` on the server. The rest can be turned off too. Czech 9- or 10-digit sole-proprietor VAT IDs (birth numbers) never leave the browser and are never sent to the server or VIES. AI assistants are a different case, see [MCP](#mcp-for-ai-assistants).

After it starts, the server also asks GitHub whether a newer version is out, at most once every 24 hours. It calls `https://api.github.com/repos/MikeJeGit/naseptavac-adres/releases/latest` and tells it nothing but its own version (`User-Agent: naseptavac-adres/<version>`), no token. If there is a new version, it says so in the log and sets `nova_verze` in `/health`, nothing more. Your visitors' browsers never contact GitHub. Turn it off with `KONTROLA_VERZE=0`.

## Tests and contributing

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s testy
```

Tests run offline on a small synthetic dataset (browser widget tests need Playwright: `.venv/bin/pip install playwright && .venv/bin/playwright install chromium`; without it they are skipped).

Found a bug or have an idea? Write to [Issues](https://github.com/MikeJeGit/naseptavac-adres/issues). An example helps most: what you typed, what happened and what you expected. Use made-up details, anyone can read Issues.

Send a change as a pull request: fork the repo, make a branch, add a test for what you change and run the tests above.

I take fixes, new features and more countries. A new data source has to be official or verifiable, with a licence that allows sharing the data, and listed in [DATA_SOURCES.md](DATA_SOURCES.md). I don't take unverified lists, data scraped from other websites without permission, or personal data of real people.

## Give it a star

If this saved you some time or nerves, give it a star, the button is at the top of the page. It tells me somebody uses it, and it helps others find the project.

<!-- HVEZDY graf en naseptavac-adres -->
<!-- /HVEZDY -->

## Licence

Code: [MIT](LICENSE). Full data sources, URLs and licences are listed in [DATA_SOURCES.md](DATA_SOURCES.md), third-party licence texts in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). Addresses: RÚIAN (ČÚZK, CC BY 4.0, attribution required) and the Slovak Register adries (Ministry of Interior of the Slovak Republic, CC0 1.0). Slovak companies: RPO (Statistical Office of the Slovak Republic, CC BY 4.0, attribution required). Companies and VAT: ARES (Czech Ministry of Finance) and EU VIES (European Commission). Bank codes: CNB and NBS. Names, countries and CZ-NACE 2025: Czech Statistical Office (CC BY 4.0, modified and derived data), Wikidata (CC0 1.0), Unicode CLDR (Unicode License v3). Public authority data boxes: ISDS (DIA) and the Slovak list by NASES (CC BY 4.0, modified), natural persons excluded. SK NACE: Slovak version of NACE Rev. 2.1, EU Vocabularies (European Union, CC BY 4.0). E-mail and domain lists: IANA TLD (Public Domain), free-email-domains (MIT), disposable-email-domains (CC0). Libraries: phonenumberslite (Apache 2.0), dnspython (ISC).
