# Changelog

Všechny významné změny v tomto projektu jsou zapsané v tomto souboru.

## [0.2.0] - zatím nevydáno

- MCP server `mcp_server.py` pro AI asistenty: hledání adres a firem, kontrola údajů, převod účtu na IBAN a číselníky. Běží lokálně přes stdio. Základ napsal a poslal [smety](https://github.com/smety) v [PR 1](https://github.com/MikeJeGit/naseptavac-adres/pull/1), díky.
- MCP pozná, jestli zadání sedí na jedinou skutečnou adresu, a vrátí ji zvlášť. Jinak řekne, co doplnit.
- MCP zkontroluje až 50 záznamů najednou, vypíše celý seznam bank a doplní rozepsaný e-mail.
- MCP kontroluje DIČ živnostníka s předponou CZ (jen tvar, do VIES nejde) a ve výsledku firmy ho ukazuje. Samotné rodné číslo odmítá. U DIČ bez kódu země řekne, jak ho napsat.
- Instalace MCP bez klonování repa přes `uvx`, návod pro Claude Code, Claude Desktop, Cursor a Codex a podklady pro balíček `naseptavac-adres.mcpb`.
- Oprava: `/api/firmy` už do ARES ani RPO nepošle dotaz, ve kterém je rodné číslo. Vrátí prázdný seznam.
- V repu jsou soubory pro GitHub Actions a Dependabot. Actions jsou ale vypnuté, testy před vydáním pouštíme ručně.

## [0.1.0] - 2026-12-31

První veřejná verze.

- Našeptávač českých adres z RÚIAN (přes 3 miliony) a slovenských z Registra adries (1,7 milionu). Snese překlepy, chybějící háčky a zkratky (`ul.`, `nám.`, `tř.`, `č. p.`, `č. ev.`), hledá v Česku, na Slovensku nebo v obou zemích najednou.
- U návrhů adres je vlajka a kód země, vypnout ji jde atributem `data-naseptavac-vlajky="off"`.
- České firmy podle IČO nebo názvu z ARES, slovenské z Registra právnických osôb.
- Kontrola e-mailu, domény, telefonu, čísla účtu, IBAN, DIČ a jména, našeptávání zemí, datových schránek úřadů a oborů CZ-NACE a SK NACE.
- Hlášky česky a slovensky.
- Widget `naseptavac.js`, který se do formuláře vloží jedním řádkem, a ukázkový formulář.
- Spuštění přes Docker (`compose.yaml`) i přímo v Pythonu 3.11 a novějším (`./spustit.sh`).
