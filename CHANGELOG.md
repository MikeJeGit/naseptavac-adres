# Changelog

Všechny významné změny v tomto projektu jsou zapsané v tomto souboru.

## [Nevydáno]

- MCP server `mcp_server.py` pro AI asistenty: hledání adres a firem, kontrola údajů, převod účtu na IBAN a číselníky. Běží lokálně přes stdio a nepotřebuje další knihovny. DIČ s rodným číslem odmítá a z výsledků ho škrtá.
- GitHub Actions: testy včetně widgetu v prohlížeči, kontrola zranitelností v závislostech a CodeQL. Dependabot hlídá nové verze.

## [0.1.0] - 2026-12-31

První veřejná verze.

- Našeptávač českých adres z RÚIAN (přes 3 miliony) a slovenských z Registra adries (1,7 milionu). Snese překlepy, chybějící háčky a zkratky (`ul.`, `nám.`, `tř.`, `č. p.`, `č. ev.`), hledá v Česku, na Slovensku nebo v obou zemích najednou.
- U návrhů adres je vlajka a kód země, vypnout ji jde atributem `data-naseptavac-vlajky="off"`.
- České firmy podle IČO nebo názvu z ARES, slovenské z Registra právnických osôb.
- Kontrola e-mailu, domény, telefonu, čísla účtu, IBAN, DIČ a jména, našeptávání zemí, datových schránek úřadů a oborů CZ-NACE a SK NACE.
- Hlášky česky a slovensky.
- Widget `naseptavac.js`, který se do formuláře vloží jedním řádkem, a ukázkový formulář.
- Spuštění přes Docker (`compose.yaml`) i přímo v Pythonu 3.11 a novějším (`./spustit.sh`).
