/* Našeptávač pro české formuláře. Stačí jeden řádek ve stránce:
 *
 *   <script src="https://vas-server/naseptavac.js" defer></script>
 *
 * API volá na stejném serveru, ze kterého se načetl. Sám najde políčka:
 *   - jméno: velká písmena a tituly, u běžných jmen nabídne háčky a čárky,
 *   - e-mail: překlep v doméně (gmial.com), doména bez pošty, jednorázová schránka,
 *   - telefon: předvolba +420 nebo +421, čísla po trojicích, neexistující číslo,
 *   - adresa: našeptává z RÚIAN.
 * Jen na vyžádání, atributem data-naseptavac:
 *   - "ucet" kontrola čísla účtu, "iban" kontrola IBAN (včetně banky ČR/SR a BIC),
 *   - "zeme" našeptávání a kontrola zemí světa česky,
 *   - "dic" kontrola DIČ (české DIČ s rodným číslem jen v prohlížeči, jinak volitelně VIES na pozadí),
 *   - "datovka" našeptávání a kontrola datových schránek úřadů (OVM),
 *   - "nace" našeptávání a kontrola oborů CZ-NACE 2025,
 *   - "ico" a "firma" najde firmu v ARES a vyplní ve stejném formuláři políčka "firma", "ico", "dic" a adresu,
 *   - "ulice", "mesto", "psc" se vyplní po výběru adresy.
 * Vypnutí pro políčko nebo celý formulář: data-naseptavac="off". Vynucení typu: data-naseptavac="jmeno|email|tel|adresa".
 */
(function () {
  "use strict";
  if (window.__naseptavac) return;
  window.__naseptavac = true;

  var skript = document.currentScript;
  var ZAKLAD = (skript && skript.src ? skript.src.replace(/\/naseptavac\.js(\?.*)?$/, "") : "");
  var VYCHOZI_ZEME = (skript && skript.getAttribute && skript.getAttribute("data-naseptavac-zeme")) || "CZ";
  var VYCHOZI_JAZYK = (skript && skript.getAttribute && skript.getAttribute("data-naseptavac-jazyk")) || "";
  var VYCHOZI_VLAJKY = !(skript && skript.getAttribute && skript.getAttribute("data-naseptavac-vlajky") === "off");
  var UKAZKA_TEL = "+420 608 000 000";
  var UKAZKA_TEL_SK = "+421 905 000 000";

  /* Vlajky zemí jako vlastní geometrické SVG (MIT, součást repozitáře, bez cizích serverů a bez emoji).
   * Přidání další země = jeden záznam v tabulce VLAJKY (kód ISO 3166-1 alpha-2 -> nazev + svg v viewBox 0 0 24 24). */
  var VLAJKY = {
    CZ: {
      nazev: { cs: "Česká republika", sk: "Česká republika" },
      svg: '<rect width="24" height="12" fill="#fff"/><rect y="12" width="24" height="12" fill="#d7141a"/><polygon points="0,0 12,12 0,24" fill="#11457e"/>',
    },
    SK: {
      nazev: { cs: "Slovensko", sk: "Slovensko" },
      svg: '<rect width="24" height="8" fill="#fff"/><rect y="8" width="24" height="8" fill="#0b4ea2"/><rect y="16" width="24" height="8" fill="#ee1c25"/>' +
        '<path d="M5.2 6.8h6.6v5.1c0 2.7-1.5 4.4-3.3 5.2-1.8-.8-3.3-2.5-3.3-5.2z" fill="#fff"/>' +
        '<path d="M5.9 7.5h5.2v4.3c0 2.1-1.1 3.5-2.6 4.2-1.5-.7-2.6-2.1-2.6-4.2z" fill="#ee1c25"/>' +
        '<path d="M6.2 14.1c.5-.6 1.2-.6 1.6 0 .4-.7 1-.7 1.4 0 .4-.6 1.1-.6 1.6 0-.5 1-1.3 1.6-2.3 1.9-1-.3-1.8-.9-2.3-1.9z" fill="#0b4ea2"/>' +
        '<path d="M8.1 8.2h.8v5.6h-.8zM7.1 9.4h2.8v.8H7.1zM6.7 11h3.6v.8H6.7z" fill="#fff"/>',
    },
  };

  var TEXTY = {
    cs: {
      nemysleli: "Nemysleli jste ",
      nebo: " nebo ",
      opravili_z_na: function (z, na) { return "Opravili jsme " + z + " na " + na + "."; },
      odstranili_mailto: "Odstranili jsme mailto:.",
      opravili_na: function (na) { return "Opravili jsme na " + na + "."; },
      vratit: "Vrátit",
      iban_ok: function (z) { return "IBAN " + z + " je v pořádku."; },
      dic_fo_ok: "Tvar českého DIČ fyzické osoby je v pořádku (ověřeno jen v prohlížeči).",
      dic_vies_ok: "DIČ je platné v EU VIES.",
      ico_neni: "Firma s tímto IČO v registru není, zkontrolujte ho prosím.",
      firma_zanikla: "Firma už zanikla.",
      tel_jen_czsk: "Zadejte české (+420) nebo slovenské (+421) číslo.",
      predvolba: "Předvolba",
      telefon: "Telefon",
      navrhy: "Návrhy",
      navrhy_adres: "Návrhy adres",
      navrhy_firem: "Návrhy firem",
      navrhy_zemi: "Návrhy zemí",
      navrhy_datovek: "Návrhy datových schránek",
      navrhy_nace: "Návrhy oborů CZ-NACE",
      navrhy_krestnich: "Návrhy křestních jmen",
      navrhy_prijmeni: "Návrhy příjmení",
      navrhy_emailu: "Návrhy e-mailových domén",
    },
    sk: {
      nemysleli: "Nemysleli ste ",
      nebo: " alebo ",
      opravili_z_na: function (z, na) { return "Opravili sme " + z + " na " + na + "."; },
      odstranili_mailto: "Odstránili sme mailto:.",
      opravili_na: function (na) { return "Opravili sme na " + na + "."; },
      vratit: "Vrátiť",
      iban_ok: function (z) { return "IBAN " + z + " je v poriadku."; },
      dic_fo_ok: "Tvar českého DIČ fyzickej osoby je v poriadku (overené iba v prehliadači).",
      dic_vies_ok: "IČ DPH je platné v EU VIES.",
      ico_neni: "Firma s týmto IČO v registri nie je, skontrolujte ho prosím.",
      firma_zanikla: "Firma už zanikla.",
      tel_jen_czsk: "Zadajte slovenské (+421) alebo české (+420) číslo.",
      predvolba: "Predvoľba",
      telefon: "Telefón",
      navrhy: "Návrhy",
      navrhy_adres: "Návrhy adries",
      navrhy_firem: "Návrhy firiem",
      navrhy_zemi: "Návrhy krajín",
      navrhy_datovek: "Návrhy elektronických schránok",
      navrhy_nace: "Návrhy odborov SK NACE",
      navrhy_krestnich: "Návrhy krstných mien",
      navrhy_prijmeni: "Návrhy priezvisk",
      navrhy_emailu: "Návrhy e-mailových domén",
    },
  };

  function najdiAtribut(el, nazev) {
    var cur = el;
    while (cur && cur.getAttribute) {
      var v = cur.getAttribute(nazev);
      if (v != null) return v;
      cur = cur.parentNode;
    }
    return null;
  }
  function normZeme(v) {
    var s = String(v || "").trim().toUpperCase().replace(/\s+/g, "");
    if (!s || s === "CZ") return "CZ";
    if (s === "SK") return "SK";
    if (s === "ALL" || s === "OBOJI" || s === "CZSK" || s === "SKCZ" || s === "CZ,SK" || s === "SK,CZ") return "CZ,SK";
    return "CZ";
  }
  function zemePole(el) {
    return normZeme(najdiAtribut(el, "data-naseptavac-zeme") || VYCHOZI_ZEME);
  }
  function jazykPole(el) {
    var j = (najdiAtribut(el, "data-naseptavac-jazyk") || VYCHOZI_JAZYK || "").trim().toLowerCase().slice(0, 2);
    if (j === "sk") return "sk";
    if (j === "cs" || j === "cz") return "cs";
    return zemePole(el) === "SK" ? "sk" : "cs";
  }
  function vlajkyZapnuty(el) {
    var v = najdiAtribut(el, "data-naseptavac-vlajky");
    return v != null ? v.trim().toLowerCase() !== "off" : VYCHOZI_VLAJKY;
  }
  function vlajkaZeme(kod) {
    if (typeof kod !== "string") return null;
    var k = kod.trim().toUpperCase();
    return Object.prototype.hasOwnProperty.call(VLAJKY, k) ? { kod: k, data: VLAJKY[k] } : null;
  }
  function nazevZeme(v, jazyk) {
    return (v.data.nazev && (v.data.nazev[jazyk] || v.data.nazev.cs)) || v.kod;
  }
  function formatPsc(psc) {
    return /^\d{5}$/.test(psc || "") ? psc.slice(0, 3) + " " + psc.slice(3) : (psc || "");
  }
  function txt(el, klic) {
    return TEXTY[jazykPole(el)][klic];
  }
  function parametryZeme(el, proKontrolu) {
    var z = zemePole(el), j = jazykPole(el), p = "";
    // Slovenský jazyk u českých polí: zemi poslat výslovně, server by si ji jinak odvodil z jazyka.
    if (z !== "CZ" || j === "sk") p += (proKontrolu ? "&krajina=" : "&zeme=") + encodeURIComponent(z);
    if (j !== (z === "SK" ? "sk" : "cs") || j === "sk") p += "&jazyk=" + encodeURIComponent(j);
    return p;
  }

  /* ---------- pomocníci ---------- */
  function nastavHodnotu(el, v) {
    var proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    var setter = Object.getOwnPropertyDescriptor(proto, "value").set;
    setter.call(el, v); // React i LiveView poznají změnu jen přes nativní setter + událost
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function vypnuto(el) {
    return el.closest && el.closest('[data-naseptavac="off"]');
  }
  function druhJmena(el) {
    var vynuceny = (el.getAttribute("data-naseptavac") || "").toLowerCase();
    if (vynuceny === "krestni" || vynuceny === "prijmeni") return vynuceny;
    var ac = (el.__nsAc != null ? el.__nsAc : el.getAttribute("autocomplete") || "").toLowerCase();
    var jm = (el.name || el.id || "").toLowerCase();
    if (ac === "given-name" || ac === "additional-name" || /(^|[\[_-])(first_?name|given[-_]?name|krestni|krstne([-_]?meno)?)([\]_-]|$)/.test(jm)) return "krestni";
    if (ac === "family-name" || /(^|[\[_-])(last_?name|family[-_]?name|prijmeni|priezvisko|surname)([\]_-]|$)/.test(jm)) return "prijmeni";
    return "cele";
  }
  function typPole(el) {
    if (!el || el.tagName !== "INPUT" || vypnuto(el)) return null;
    var vynuceny = el.getAttribute("data-naseptavac");
    if (vynuceny === "krestni" || vynuceny === "prijmeni") return "jmeno";
    if (vynuceny) return vynuceny;
    var t = (el.type || "text").toLowerCase();
    var ac = (el.__nsAc != null ? el.__nsAc : el.getAttribute("autocomplete") || "").toLowerCase();
    var jm = (el.name || el.id || "").toLowerCase();
    if (t === "email" || ac === "email") return "email";
    if (t === "tel" || ac === "tel") return "tel";
    if (t !== "text" && t !== "search" && t !== "") return null;
    if (/street-address|address-line1/.test(ac) || /(^|[\[_-])(adres[ay]?|address|ulic[ea])([\]_-]|$)/.test(jm)) return "adresa";
    if (/^(name|given-name|family-name|additional-name)$/.test(ac) ||
        /(^|[\[_-])(name|full_?name|first_?name|last_?name|given[-_]?name|family[-_]?name|jmeno|prijmeni|krestni|meno|priezvisko|surname)(\]|$)/.test(jm)) return "jmeno";
    return null;
  }
  function velkaPoPomlcce(v) { return v.replace(/-(\p{Ll})/gu, function (_, p) { return "-" + p.toUpperCase(); }); }
  function velkaPismena(v) {
    // „jan novák-dvořák“ → „Jan Novák-Dvořák“; zbytek slova nechá (McDonald). Tituly a částice srovná služba.
    return v.replace(/(^|[\s-])(\p{Ll})(\S*)/gu, function (cele, pred, p, zbytek) {
      return pred === " " && /^(von|van|der|den|de|da|di|del|la|z|ze)$/.test(p + zbytek) ? cele : pred + p.toUpperCase() + velkaPoPomlcce(zbytek);
    });
  }
  function formatTelefonu(v, zeme) {
    var t = v.trim().replace(/^00/, "+");
    var vychozi = zeme === "SK" ? "+421" : "+420";
    var pred = t.indexOf("+421") === 0 ? "+421" : t.indexOf("+420") === 0 ? "+420" : (t[0] === "+" ? null : vychozi);
    if (!pred) return null; // cizí předvolba: nesahat
    var c = (t.indexOf(pred) === 0 ? t.slice(4) : t).replace(/\D/g, "");
    if (t[0] !== "+" && zeme && zeme.indexOf("SK") >= 0 && c.length === 10 && c[0] === "0" && /[2345689]/.test(c[1])) {
      pred = "+421";
      c = c.slice(1);
    }
    return c.length === 9 ? pred + " " + c.slice(0, 3) + " " + c.slice(3, 6) + " " + c.slice(6) : null;
  }
  function api(cesta) {
    return fetch(ZAKLAD + cesta, { credentials: "omit" }).then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
  }

  /* ---------- hláška pod políčkem ---------- */
  var STYL = "display:block;margin:4px 0 0;font:13px/1.35 system-ui,sans-serif;";
  function hlidejHlasku(el, h) {
    // LiveView po odchodu z políčka překreslí formulář a cizí prvky z něj vyhodí. Dokud hláška platí, vrať ji zpátky.
    if (typeof MutationObserver === "undefined" || !h.parentNode) return;
    var vraceni = 0;
    var mo = new MutationObserver(function () {
      if (el.__nsHlaska !== h || !el.isConnected || vraceni >= 20) return mo.disconnect();
      if (h.isConnected) return;
      vraceni++;
      el.insertAdjacentElement("afterend", h);
    });
    mo.observe(h.parentNode, { childList: true });
  }
  function hlaska(el, html, barva) {
    var h = el.__nsHlaska;
    if (!html) { if (h) h.remove(); el.__nsHlaska = null; return null; }
    if (h && !h.isConnected) h = null; // stránka (LiveView) si hlášku mezitím smazala, založ novou
    if (!h) {
      h = document.createElement("div");
      h.className = "naseptavac-hlaska";
      h.setAttribute("role", "status");
      h.setAttribute("aria-live", "polite");
      el.__nsHlaska = h;
      el.insertAdjacentElement("afterend", h);
      hlidejHlasku(el, h);
    }
    h.setAttribute("style", STYL + "color:" + (barva || "#b45309"));
    h.innerHTML = html;
    return h;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function nabidni(el, navrh, dalsi, uvod) {
    if (typeof dalsi === "string") { uvod = dalsi; dalsi = null; }
    var seznamNavrhu = Array.isArray(dalsi) && dalsi.length > 1 ? dalsi : [navrh];
    var odkazy = seznamNavrhu.map(function (n, idx) {
      return '<a href="#" data-ns-i="' + idx + '" style="color:inherit;text-decoration:underline">' + esc(n) + "</a>";
    }).join(txt(el, "nebo"));
    var text = (uvod ? esc(uvod) + " " : "") + txt(el, "nemysleli") + odkazy + "?";
    var h = hlaska(el, text);
    Array.prototype.forEach.call(h.querySelectorAll("a"), function (a) {
      var hodnota = seznamNavrhu[Number(a.getAttribute("data-ns-i"))];
      function prijmi(ev) {
        ev.preventDefault();
        if (!h.isConnected) return;
        hlaska(el, null);
        nastavHodnotu(el, hodnota);
        el.focus(); el.blur(); // ať si to formulář (LiveView s debounce na blur) převezme
      }
      a.addEventListener("mousedown", prijmi);
      a.addEventListener("click", prijmi); // klávesnice a odečítače
    });
  }

  function drzOpravu(el, puvodni, oprava) {
    // LiveView s phx-debounce="blur" pošle změnu až při blur a mezitím může políčko přepsat zpátky na překlep.
    function zapis() {
      nastavHodnotu(el, oprava);
      if (document.activeElement === el) return;
      el.__nsTichyBlur = true; // tenhle blur je jen pro formulář, naše kontrola se kvůli němu znovu nespouští
      try { el.dispatchEvent(new Event("blur")); } finally { el.__nsTichyBlur = false; }
    }
    zapis();
    [60, 250, 700, 1500].forEach(function (ms) {
      setTimeout(function () {
        if (el.isConnected && el.value === puvodni && el.__nsVraceno !== puvodni && document.activeElement !== el) zapis();
      }, ms);
    });
  }

  function prepisSNabidkouVratit(el, puvodni, k) {
    if (el.__nsVraceno === puvodni) return hlaska(el, null); // po „Vrátit“ už podruhé nepřepisovat
    drzOpravu(el, puvodni, k.oprava);
    var popis = (k.oprava_z && k.oprava_na)
      ? txt(el, "opravili_z_na")(esc(k.oprava_z), esc(k.oprava_na))
      : (k.oprava_z === "mailto:" ? txt(el, "odstranili_mailto") : txt(el, "opravili_na")(esc(k.oprava)));
    var h = hlaska(el, popis + ' <a href="#" style="color:inherit;text-decoration:underline">' + txt(el, "vratit") + "</a>", "#15803d");
    var odkaz = h.querySelector("a");
    function vrat() {
      if (!h.isConnected) return;
      el.__nsVraceno = puvodni;
      hlaska(el, null);
      nastavHodnotu(el, puvodni);
      el.focus();
    }
    odkaz.addEventListener("mousedown", function (ev) { ev.preventDefault(); vrat(); });
    odkaz.addEventListener("click", function (ev) { ev.preventDefault(); vrat(); });
  }

  function zpracujVysledekEmailNeboDomena(el, puvodni, k) {
    if (!k || el.value !== puvodni) return; // mezitím uživatel napsal něco jiného
    if (k.oprava) return prepisSNabidkouVratit(el, puvodni, k);
    if (!k.ok) return k.navrh ? nabidni(el, k.navrh, k.chyba) : hlaska(el, esc(k.chyba));
    if (k.navrh) return nabidni(el, k.navrh);
    hlaska(el, k.varovani ? esc(k.varovani) : null);
  }

  /* ---------- ukázky (placeholder) ---------- */
  function opravUkazku(el) {
    var p = el.getAttribute("placeholder");
    var typ = typPole(el);
    var ukazka = zemePole(el) === "SK" ? UKAZKA_TEL_SK : UKAZKA_TEL;
    if (!p) {
      if (typ === "tel") el.setAttribute("placeholder", ukazka); // prázdné telefonní políčko dostane domácí ukázku
      return;
    }
    var nova = p;
    if (typ === "email" || /@example\.(com|org|net)/.test(p)) nova = p.replace(/@example\.(com|org|net)/, zemePole(el) === "SK" ? "@azet.sk" : "@email.cz");
    if (typ === "tel" && /^\s*\+44/.test(p)) nova = ukazka;
    if (nova !== p) el.setAttribute("placeholder", nova);
  }

  /* ---------- odchod z políčka ---------- */
  document.addEventListener("blur", function (e) {
    var el = e.target;
    if (el.__nsTichyBlur) return;
    var typ = typPole(el);
    if (!typ || el.readOnly || el.disabled) return;
    var v = el.value || "";
    var pz = parametryZeme(el, true);
    if (typ === "jmeno") {
      var nove = velkaPismena(v.replace(/\s+/g, " ").trim());
      if (!nove) return hlaska(el, null);
      if (el.__nsOdmitnuto === v) return; // člověk se k původnímu tvaru vrátil, nech ho
      if (nove !== v) nastavHodnotu(el, nove);
      api("/api/kontrola?jmeno=" + encodeURIComponent(v.trim()) + pz).then(function (r) {
        var k = r && r.jmeno;
        if (!k || el.value !== nove) return; // mezitím píše dál
        if (k.format && k.format !== nove) { el.__nsOdmitnuto = v; nastavHodnotu(el, k.format); }
        if (k.navrh) nabidni(el, k.navrh, k.navrhy); else hlaska(el, null);
      });
    } else if (typ === "tel") {
      var f = formatTelefonu(v, zemePole(el));
      if (f && f !== v) nastavHodnotu(el, f);
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?tel=" + encodeURIComponent(el.value) + pz).then(function (r) {
        hlaska(el, r && r.tel && !r.tel.ok ? esc(r.tel.chyba) : null);
      });
    } else if (typ === "email") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?email=" + encodeURIComponent(v) + pz).then(function (r) {
        zpracujVysledekEmailNeboDomena(el, v, r && r.email);
      });
    } else if (typ === "domena") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?domena=" + encodeURIComponent(v) + pz).then(function (r) {
        zpracujVysledekEmailNeboDomena(el, v, r && r.domena);
      });
    } else if (typ === "ucet") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?ucet=" + encodeURIComponent(v) + pz).then(function (r) {
        var k = r && r.ucet;
        if (k) hlaska(el, esc(k.ok ? k.banka : k.chyba), k.ok ? "#15803d" : null);
      });
    } else if (typ === "iban") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?iban=" + encodeURIComponent(v) + pz).then(function (r) {
        var k = r && r.iban;
        if (!k || el.value !== v) return;
        if (k.ok) {
          if (k.format && k.format !== v) nastavHodnotu(el, k.format);
          var popis = k.banka ? (k.banka + (k.bic ? " (" + k.bic + ")" : "")) : txt(el, "iban_ok")(k.zeme);
          hlaska(el, esc(popis), "#15803d");
        } else {
          hlaska(el, esc(k.chyba));
        }
      });
    } else if (typ === "zeme") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?zeme=" + encodeURIComponent(v) + pz).then(function (r) {
        var k = r && r.zeme;
        if (!k || el.value !== v) return;
        if (k.format) {
          if (k.format !== v) nastavHodnotu(el, k.format);
          hlaska(el, null);
        } else if (k.navrh) {
          nabidni(el, k.navrh, null, k.varovani);
        } else {
          hlaska(el, k.varovani ? esc(k.varovani) : null);
        }
      });
    } else if (typ === "dic") {
      var dicCisty = v.replace(/[\s.-]/g, "").toUpperCase();
      if (!dicCisty) return hlaska(el, null);
      // České DIČ o 9 nebo 10 číslicích obsahuje rodné číslo živnostníka:
      // kontroluje se výhradně v prohlížeči, na server ani do VIES se nikdy neposílá.
      if (/^CZ\d{9,10}$/.test(dicCisty)) {
        if (dicCisty !== v) nastavHodnotu(el, dicCisty);
        hlaska(el, txt(el, "dic_fo_ok"), "#15803d");
        return;
      }
      api("/api/kontrola?dic=" + encodeURIComponent(dicCisty) + pz).then(function (r) {
        var k = r && r.dic;
        if (!k || el.value.replace(/[\s.-]/g, "").toUpperCase() !== dicCisty) return;
        if (!k.ok) return hlaska(el, esc(k.chyba));
        if (k.dic && k.dic !== el.value) nastavHodnotu(el, k.dic);
        hlaska(el, null);
        if (el.getAttribute("data-naseptavac-vies") === "off") return;
        api("/api/kontrola?dic=" + encodeURIComponent(k.dic) + "&vies=1" + pz).then(function (rv) {
          var kv = rv && rv.dic;
          if (!kv || el.value.replace(/[\s.-]/g, "").toUpperCase() !== k.dic) return;
          if (kv.vies === true) hlaska(el, esc(kv.nazev ? ("VIES: " + kv.nazev) : txt(el, "dic_vies_ok")), "#15803d");
          else if (kv.vies === false) hlaska(el, esc(kv.chyba));
          else if (kv.varovani) hlaska(el, esc(kv.varovani));
        });
      });
    } else if (typ === "datovka") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?datovka=" + encodeURIComponent(v) + pz).then(function (r) {
        var k = r && r.datovka;
        if (!k || el.value !== v) return;
        if (!k.ok) return hlaska(el, esc(k.chyba));
        if (k.format && k.format !== v) nastavHodnotu(el, k.format);
        hlaska(el, k.ovm && k.nazev ? esc(k.nazev + (k.obec ? ", " + k.obec : "")) : null, "#15803d");
      });
    } else if (typ === "nace") {
      if (!v.trim()) return hlaska(el, null);
      api("/api/kontrola?nace=" + encodeURIComponent(v) + pz).then(function (r) {
        var k = r && r.nace;
        if (!k || el.value !== v) return;
        if (!k.ok) return hlaska(el, esc(k.chyba));
        if (k.kod && k.kod !== v) nastavHodnotu(el, k.kod);
        hlaska(el, k.nazev ? esc(k.nazev) : null, "#15803d");
      });
    } else if (typ === "ico") {
      if (!v.trim()) return hlaska(el, null);
      var klicIco = zemePole(el) + ":" + v;
      api("/api/firmy?q=" + encodeURIComponent(v) + parametryZeme(el, false)).then(function (r) {
        if (!r || el.value !== v || el.__nsIco === klicIco) return; // registr neodpověděl, nebo už je vyplněno a člověk to mohl upravit
        if (!r.firmy.length) return hlaska(el, txt(el, "ico_neni"));
        el.__nsIco = klicIco;
        vyplnFirmu(el, r.firmy[0]);
      });
    }
  }, true);

  /* ---------- vyplnění dalších políček ve stejném formuláři ---------- */
  function vypln(el, hodnoty) {
    var kde = el.form || document;
    Object.keys(hodnoty).forEach(function (typ) {
      var cil = kde.querySelector('input[data-naseptavac="' + typ + '"]');
      if (cil && cil !== el && hodnoty[typ]) { nastavHodnotu(cil, hodnoty[typ]); hlaska(cil, null); }
    });
  }
  function castiAdresy(a) {
    return { ulice: a.radek, mesto: a.obec, psc: (a.psc || "").replace(/^(\d{3})(\d{2})$/, "$1 $2") };
  }
  function vyplnFirmu(el, f) {
    vypln(el, { firma: f.nazev, ico: f.ico, dic: f.dic, adresa: f.adresa.text });
    vypln(el, castiAdresy(f.adresa));
    hlaska(el, f.aktivni ? null : txt(el, "firma_zanikla"));
    el.dispatchEvent(new CustomEvent("naseptavac:firma", { bubbles: true, detail: f }));
  }

  /* ---------- našeptávání adres, firem a jmen ---------- */
  var TITULY_PRED_RE = /^(ing|arch|mgr|mga|bc|bca|mudr|judr|phdr|rndr|mvdr|mddr|pharmdr|thdr|paeddr|rsdr|doc|prof|dr)\.?$/i;
  function dotazJmena(el) {
    var v = el.value || "";
    if (!v || /\s$/.test(v) || v.indexOf(",") >= 0) return null;
    var druh = druhJmena(el);
    var m = /^(.*?)([^\s-]+)$/.exec(v);
    if (!m) return null;
    var pred = m[1], cast = m[2];
    if (cast.length < 2 || /\d/.test(cast)) return null;
    var apiTyp = druh;
    if (druh === "cele") {
      if (/-$/.test(pred)) {
        apiTyp = "prijmeni";
      } else {
        var slovaPred = pred.trim() ? pred.trim().split(/\s+/) : [];
        while (slovaPred.length && TITULY_PRED_RE.test(slovaPred[0])) slovaPred.shift();
        apiTyp = slovaPred.length === 0 ? "krestni" : "prijmeni";
      }
    }
    return { pred: pred, cast: cast, druh: druh, typ: apiTyp };
  }
  var NASEPTAVANI = {
    adresa: {
      od: 3, pauza: 180, cesta: "/api/adresy?q=", klic: "adresy", popisekKlic: "navrhy_adres", druh: "adresa",
      vyber: function (el, a) {
        nastavHodnotu(el, a.text);
        vypln(el, castiAdresy(a));
        el.dispatchEvent(new CustomEvent("naseptavac:adresa", { bubbles: true, detail: a })); // rozložená adresa pro weby, které ji chtějí
      },
    },
    // ARES i RPO jsou externí registry s limitem, proto delší pauza a aspoň čtyři písmena
    firma: { od: 4, pauza: 450, cesta: "/api/firmy?q=", klic: "firmy", popisekKlic: "navrhy_firem", vyber: function (el, f) { nastavHodnotu(el, f.nazev); vyplnFirmu(el, f); } },
    zeme: {
      od: 2, pauza: 120, cesta: "/api/zeme?q=", klic: "zeme", popisekKlic: "navrhy_zemi",
      textPolozky: function (z) { return z.nazev + (z.predvolba ? " (" + z.predvolba + ")" : ""); },
      vyber: function (el, z) {
        nastavHodnotu(el, z.nazev);
        hlaska(el, null);
        el.dispatchEvent(new CustomEvent("naseptavac:zeme", { bubbles: true, detail: z }));
      },
    },
    datovka: {
      od: 2, pauza: 160, cesta: "/api/datovky?q=", klic: "datovky", popisekKlic: "navrhy_datovek",
      textPolozky: function (d) { return d.nazev + (d.obec ? ", " + d.obec : "") + " (" + d.id + ")"; },
      vyber: function (el, d) {
        nastavHodnotu(el, d.id);
        hlaska(el, esc(d.nazev + (d.obec ? ", " + d.obec : "")), "#15803d");
        el.dispatchEvent(new CustomEvent("naseptavac:datovka", { bubbles: true, detail: d }));
      },
    },
    nace: {
      od: 2, pauza: 160, cesta: "/api/nace?q=", klic: "nace", popisekKlic: "navrhy_nace",
      textPolozky: function (x) { return x.kod + " " + x.nazev; },
      vyber: function (el, x) {
        nastavHodnotu(el, x.kod);
        hlaska(el, esc(x.nazev), "#15803d");
        el.dispatchEvent(new CustomEvent("naseptavac:nace", { bubbles: true, detail: x }));
      },
    },
    jmeno: {
      od: 2, pauza: 120, klic: "jmena",
      priprav: function (el) {
        var d = dotazJmena(el);
        if (!d) return null;
        var pz = parametryZeme(el, false);
        return {
          klicDotazu: zemePole(el) + ":" + d.typ + ":" + d.cast,
          url: "/api/jmena?typ=" + encodeURIComponent(d.typ) + "&q=" + encodeURIComponent(d.cast) + pz,
          popisek: txt(el, d.typ === "krestni" ? "navrhy_krestnich" : "navrhy_prijmeni"),
          vyber: function (pole, polozka) {
            var nova = d.pred + polozka.text + (d.druh === "cele" && d.typ === "krestni" ? " " : "");
            nastavHodnotu(pole, nova);
            hlaska(pole, null);
            pole.focus();
            if (pole.setSelectionRange) pole.setSelectionRange(nova.length, nova.length);
            pole.dispatchEvent(new CustomEvent("naseptavac:jmeno", { bubbles: true, detail: polozka }));
          },
        };
      },
    },
  };
  var EMAIL_DOMENY_VYCHOZI = [
    "gmail.com", "seznam.cz", "email.cz", "post.cz", "centrum.cz", "volny.cz", "atlas.cz", "tiscali.cz",
    "outlook.com", "outlook.cz", "hotmail.com", "live.com", "icloud.com", "me.com", "yahoo.com",
    "proton.me", "protonmail.com", "azet.sk", "zoznam.sk", "post.sk", "centrum.sk", "gmx.com",
    "quick.cz", "o2active.cz", "pobox.sk", "atlas.sk", "mail.com", "email.com", "gmx.de", "web.de",
    "t-online.de", "wp.pl", "onet.pl", "ukr.net", "zoho.com", "tuta.com", "aol.com",
    "spoluzaci.cz", "stonline.sk", "szm.sk", "sky.com", "startmail.com"
  ];
  var emailDomeny = EMAIL_DOMENY_VYCHOZI;
  var emailDomenyZeme = "";
  function nactiEmailDomeny(el) {
    var z = zemePole(el) === "SK" ? "SK" : "CZ";
    if (emailDomenyZeme === z) return;
    emailDomenyZeme = z;
    api("/api/emaily" + (z === "SK" ? "?zeme=SK" : "")).then(function (r) {
      if (r && Array.isArray(r.domeny) && r.domeny.length) {
        emailDomeny = r.domeny;
        if (aktivni && typPole(aktivni) === "email" && document.activeElement === aktivni) {
          var polozky = navrhyEmailu(aktivni.value.trim());
          var stavajici = seznam ? Array.prototype.map.call(seznam.children, function (c) { return c.textContent; }).join("\n") : "";
          var nove = polozky.map(function (p) { return p.text; }).join("\n");
          if (polozky.length && nove !== stavajici) {
            zobraz(aktivni, polozky, function (pole, polozka) {
              nastavHodnotu(pole, polozka.text);
              hlaska(pole, null);
            }, txt(aktivni, "navrhy_emailu"));
          }
        }
      }
    });
  }
  function emailNaseptavaniZapnuto(el) {
    return el.getAttribute("data-naseptavac-naseptavani") !== "off" &&
      (!el.closest || !el.closest('[data-naseptavac-naseptavani="off"]'));
  }
  function navrhyEmailu(hodnota) {
    if (!hodnota || /\s/.test(hodnota)) return [];
    var cast = hodnota.split("@");
    if (cast.length !== 2 || !cast[0]) return [];
    var mistni = cast[0], zadano = cast[1].toLowerCase();
    var vysl = [];
    for (var i = 0; i < emailDomeny.length && vysl.length < 5; i++) {
      var d = emailDomeny[i];
      if (d !== zadano && d.indexOf(zadano) === 0) vysl.push({ text: mistni + "@" + d });
    }
    return vysl;
  }

  var stylSeznamu = null;
  function zajistiStylySeznamu() {
    if (stylSeznamu && stylSeznamu.isConnected) return;
    if (!document.head) return;
    stylSeznamu = document.createElement("style");
    stylSeznamu.id = "naseptavac-seznam-styl";
    stylSeznamu.textContent =
      ".naseptavac-seznam{--ns-bg:var(--naseptavac-bg,#fff);--ns-text:var(--naseptavac-text,#111827);" +
      "--ns-tlumeny:var(--naseptavac-tlumeny,#52525b);--ns-okraj:var(--naseptavac-okraj,#d4d4d8);" +
      "--ns-aktivni:var(--naseptavac-aktivni,#f1f5f9);--ns-stitek-bg:var(--naseptavac-stitek-bg,rgba(15,23,42,.07));" +
      "--ns-stitek-text:var(--naseptavac-stitek-text,#475569);--ns-vlajka-okraj:var(--naseptavac-vlajka-okraj,rgba(15,23,42,.18));" +
      "--ns-stin:var(--naseptavac-stin,0 8px 24px rgba(0,0,0,.15));" +
      "background:var(--ns-bg);color:var(--ns-text);border:1px solid var(--ns-okraj);border-radius:8px;" +
      "box-shadow:var(--ns-stin);font:14px/1.35 system-ui,sans-serif;overflow-x:hidden;overflow-y:auto;-webkit-overflow-scrolling:touch}" +
      ".naseptavac-seznam.naseptavac-tmavy{--ns-bg:var(--naseptavac-bg,#1e293b);--ns-text:var(--naseptavac-text,#f8fafc);" +
      "--ns-tlumeny:var(--naseptavac-tlumeny,#cbd5e1);--ns-okraj:var(--naseptavac-okraj,#334155);" +
      "--ns-aktivni:var(--naseptavac-aktivni,#334155);--ns-stitek-bg:var(--naseptavac-stitek-bg,rgba(255,255,255,.11));" +
      "--ns-stitek-text:var(--naseptavac-stitek-text,#e2e8f0);--ns-vlajka-okraj:var(--naseptavac-vlajka-okraj,rgba(255,255,255,.32));" +
      "--ns-stin:var(--naseptavac-stin,0 8px 24px rgba(0,0,0,.45))}" +
      ".naseptavac-polozka{padding:10px 12px;min-height:44px;display:flex;align-items:center;gap:10px;box-sizing:border-box;cursor:pointer;overflow-wrap:anywhere}" +
      ".naseptavac-polozka[aria-selected=\"true\"]{background:var(--ns-aktivni)}" +
      ".naseptavac-vlajka{width:18px;height:18px;flex:0 0 18px;border-radius:50%;overflow:hidden;display:inline-flex;align-items:center;justify-content:center;" +
      "box-shadow:0 0 0 1px var(--ns-vlajka-okraj)}" +
      ".naseptavac-adresa-obsah{display:flex;flex:1 1 auto;min-width:0;flex-wrap:wrap;align-items:baseline;justify-content:space-between;column-gap:10px;row-gap:2px}" +
      ".naseptavac-adresa-hlavni{font-weight:600;color:var(--ns-text);min-width:0;overflow-wrap:anywhere}" +
      ".naseptavac-adresa-vedlejsi{display:inline-flex;align-items:baseline;gap:6px;flex-wrap:wrap;font-size:13px;color:var(--ns-tlumeny);min-width:0;max-width:100%;overflow-wrap:anywhere}" +
      ".naseptavac-zeme-kod{font-size:11px;font-weight:600;letter-spacing:.03em;padding:1px 5px;border-radius:4px;background:var(--ns-stitek-bg);color:var(--ns-stitek-text);line-height:1.3;flex:0 0 auto}" +
      ".naseptavac-sr{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}" +
      "@media (forced-colors:active){.naseptavac-seznam{border:1px solid CanvasText}.naseptavac-polozka[aria-selected=\"true\"]{outline:2px solid Highlight}.naseptavac-zeme-kod{border:1px solid CanvasText}}";
    document.head.appendChild(stylSeznamu);
  }
  function jeTmavePozadi(el) {
    var tema = (najdiAtribut(el, "data-naseptavac-tema") || "").trim().toLowerCase();
    if (tema === "dark") return true;
    if (tema === "light") return false;
    if (typeof window.getComputedStyle === "function") {
      var cur = el;
      while (cur && cur.nodeType === 1) {
        var bg = window.getComputedStyle(cur).backgroundColor || "";
        var m = /rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([0-9.]+))?\s*\)/.exec(bg);
        if (m) {
          var alpha = m[4] === undefined ? 1 : parseFloat(m[4]);
          if (alpha > 0.1) {
            var jas = (0.299 * Number(m[1]) + 0.587 * Number(m[2]) + 0.114 * Number(m[3])) / 255;
            return jas < 0.45;
          }
        }
        cur = cur.parentNode;
      }
    }
    return typeof window.matchMedia === "function" && window.matchMedia("(prefers-color-scheme: dark)").matches;
  }
  function vykresliAdresuPolozku(p, a, el) {
    var ukazVlajky = vlajkyZapnuty(el);
    var vl = vlajkaZeme(a.zeme);
    var j = jazykPole(el);
    var jmenoZeme = vl ? nazevZeme(vl, j) : "";
    if (ukazVlajky && vl) {
      var ikona = document.createElement("span");
      ikona.className = "naseptavac-vlajka";
      ikona.setAttribute("aria-hidden", "true");
      ikona.setAttribute("title", jmenoZeme);
      ikona.innerHTML = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" focusable="false" style="display:block;width:100%;height:100%">' + vl.data.svg + "</svg>";
      p.appendChild(ikona);
    }
    var obsah = document.createElement("span");
    obsah.className = "naseptavac-adresa-obsah";
    var hlavni = document.createElement("span");
    hlavni.className = "naseptavac-adresa-hlavni";
    hlavni.textContent = a.radek || a.text || "";
    obsah.appendChild(hlavni);
    var casti = [];
    if (a.castObce) casti.push(a.castObce);
    var pscObec = [formatPsc(a.psc), a.obec].filter(Boolean).join(" ").trim();
    if (pscObec) casti.push(pscObec);
    var obecText = a.radek ? casti.join(", ") : "";
    if (obecText || (ukazVlajky && vl)) {
      var vedlejsi = document.createElement("span");
      vedlejsi.className = "naseptavac-adresa-vedlejsi";
      if (obecText) {
        var obecEl = document.createElement("span");
        obecEl.className = "naseptavac-adresa-obec";
        obecEl.textContent = obecText;
        vedlejsi.appendChild(obecEl);
      }
      if (ukazVlajky && vl) {
        var kodEl = document.createElement("span");
        kodEl.className = "naseptavac-zeme-kod";
        kodEl.setAttribute("aria-hidden", "true");
        kodEl.textContent = vl.kod;
        vedlejsi.appendChild(kodEl);
      }
      obsah.appendChild(vedlejsi);
    }
    p.appendChild(obsah);
    if (vl && jmenoZeme) {
      var sr = document.createElement("span");
      sr.className = "naseptavac-sr";
      sr.textContent = ", " + jmenoZeme;
      p.appendChild(sr);
    }
  }

  var seznam = null, aktivni = null, vybrany = -1, casovac = null, posledni = "";
  function zavri() {
    if (seznam) seznam.remove();
    seznam = null; vybrany = -1;
    if (aktivni) { aktivni.setAttribute("aria-expanded", "false"); aktivni.removeAttribute("aria-activedescendant"); }
  }
  function zobraz(el, polozky, vyberPolozku, popisek, druh) {
    zavri();
    if (!polozky.length || document.activeElement !== el) return;
    zajistiStylySeznamu();
    var r = el.getBoundingClientRect();
    var vw = window.innerWidth || 1024;
    var vh = window.innerHeight || 600;
    var maxSirka = Math.max(180, vw - 16);
    var sirka = Math.min(Math.max(r.width, 180), maxSirka);
    var vlevo = Math.max(8, Math.min(r.left, vw - sirka - 8)) + (window.scrollX || 0);
    var dole = vh - r.bottom - 8;
    var nahore = r.top - 8;
    var nahoru = dole < 160 && nahore > dole;
    var prostor = Math.floor(nahoru ? nahore : dole);
    var maxH = Math.max(48, Math.min(340, prostor));
    seznam = document.createElement("div");
    seznam.id = "naseptavac-seznam";
    seznam.className = "naseptavac-seznam" + (jeTmavePozadi(el) ? " naseptavac-tmavy" : "");
    seznam.setAttribute("role", "listbox");
    seznam.setAttribute("aria-label", popisek || "Návrhy");
    var topDole = r.bottom + (window.scrollY || 0) + 4;
    seznam.setAttribute("style", "position:absolute;z-index:2147483000;box-sizing:border-box;" +
      "max-height:" + maxH + "px;left:" + vlevo + "px;top:" + topDole + "px;width:" + sirka + "px");
    polozky.forEach(function (a, i) {
      var p = document.createElement("div");
      p.id = "naseptavac-" + i;
      p.className = "naseptavac-polozka";
      p.setAttribute("role", "option");
      p.setAttribute("aria-selected", "false");
      if (druh === "adresa") {
        vykresliAdresuPolozku(p, a, el);
      } else {
        p.textContent = a.text;
      }
      p.addEventListener("mouseenter", function () { oznac(i); });
      p.addEventListener("mousedown", function (ev) { ev.preventDefault(); vyber(i); });
      seznam.appendChild(p);
    });
    seznam.__vyber = function (i) { vyberPolozku(el, polozky[i]); };
    document.body.appendChild(seznam);
    if (nahoru) {
      var skutecnaH = seznam.offsetHeight ? Math.min(maxH, seznam.offsetHeight) : maxH;
      seznam.style.top = (Math.max(8, r.top - skutecnaH - 4) + (window.scrollY || 0)) + "px";
    }
    el.setAttribute("aria-controls", seznam.id);
    el.setAttribute("aria-expanded", "true");
  }
  function oznac(i) {
    if (!seznam) return;
    vybrany = i;
    Array.prototype.forEach.call(seznam.children, function (c, j) {
      c.style.background = j === i ? "var(--ns-aktivni,#f1f5f9)" : "";
      c.setAttribute("aria-selected", j === i ? "true" : "false");
    });
    aktivni.setAttribute("aria-activedescendant", "naseptavac-" + i);
  }
  function vyber(i) { var v = seznam.__vyber; zavri(); posledni = ""; v(i); }
  document.addEventListener("input", function (e) {
    var el = e.target, typ = typPole(el);
    if (!typ || !e.isTrusted) return;
    if (typ === "email") {
      if (!emailNaseptavaniZapnuto(el)) return;
      nactiEmailDomeny(el);
      if (aktivni !== el) zavri();
      aktivni = el;
      var polozky = navrhyEmailu(el.value.trim());
      if (!polozky.length) return zavri();
      zobraz(el, polozky, function (pole, polozka) {
        nastavHodnotu(pole, polozka.text);
        hlaska(pole, null);
      }, txt(el, "navrhy_emailu"));
      return;
    }
    var n = NASEPTAVANI[typ];
    if (!n) return;
    if (aktivni !== el) zavri();
    aktivni = el;
    clearTimeout(casovac);
    var url, klicDotazu, vyberFn, popisek;
    if (n.priprav) {
      var p = n.priprav(el);
      if (!p) return zavri();
      url = p.url; klicDotazu = p.klicDotazu; vyberFn = p.vyber; popisek = p.popisek;
    } else {
      var q = el.value.trim();
      if (q.length < n.od) return zavri();
      url = n.cesta + encodeURIComponent(q) + parametryZeme(el, false);
      klicDotazu = zemePole(el) + ":" + q; vyberFn = n.vyber; popisek = txt(el, n.popisekKlic);
    }
    posledni = klicDotazu;
    casovac = setTimeout(function () {
      api(url).then(function (r) {
        if (aktivni === el && posledni === klicDotazu) {
          var radky = (r && r[n.klic]) || [];
          if (n.textPolozky) radky = radky.map(function (x) { return Object.assign({ text: n.textPolozky(x) }, x); });
          zobraz(el, radky, vyberFn, popisek, n.druh);
        }
      });
    }, n.pauza);
  });
  document.addEventListener("keydown", function (e) {
    if (!seznam || e.target !== aktivni) return;
    var n = seznam.children.length;
    if (e.key === "ArrowDown") { e.preventDefault(); oznac((vybrany + 1) % n); }
    else if (e.key === "ArrowUp") { e.preventDefault(); oznac(vybrany < 1 ? n - 1 : vybrany - 1); }
    else if (e.key === "Enter" && vybrany >= 0) { e.preventDefault(); vyber(vybrany); }
    else if (e.key === "Escape") zavri();
  }, true);
  document.addEventListener("focusout", function (e) { if (e.target === aktivni) setTimeout(zavri, 120); });
  window.addEventListener("scroll", function (e) {
    if (!seznam) return;
    if (e.target === document || e.target === window || (aktivni && e.target && e.target.contains && e.target.contains(aktivni))) zavri();
  }, true);

  /* ---------- telefon s předvolbou: vlajka 🇨🇿 +420 (výchozí) nebo 🇸🇰 +421 a číslo zvlášť ----------
   * Původní políčko zůstane ve formuláři (skryté) a drží celé číslo „+420 777 123 456“, takže web (React, LiveView)
   * dostane hodnotu jako dřív. Vypnutí: data-naseptavac-predvolba="off". */
  var PREDVOLBY = [["+420", "🇨🇿"], ["+421", "🇸🇰"]];
  var stylSkryti = null;
  function skryj(el) {
    if (!el.id) el.id = "ns-tel-" + Math.random().toString(36).slice(2, 9);
    if (!stylSkryti) { stylSkryti = document.createElement("style"); document.head.appendChild(stylSkryti); }
    var sel = "#" + (window.CSS && CSS.escape ? CSS.escape(el.id) : el.id);
    if (stylSkryti.textContent.indexOf(sel + "{") < 0)
      stylSkryti.textContent += sel + "{position:absolute!important;width:1px!important;height:1px!important;opacity:0!important;pointer-events:none!important}";
  }
  function rozdel(v, vychozi) {
    var t = (v || "").trim().replace(/^00/, "+"), p = null;
    for (var i = 0; i < PREDVOLBY.length; i++) if (t.indexOf(PREDVOLBY[i][0]) === 0) p = PREDVOLBY[i][0];
    return { p: p || vychozi || "+420", c: (p ? t.slice(p.length) : t).trim(), cizi: !p && /^\+/.test(t) };
  }
  function trojice(c) {
    c = c.replace(/\D/g, "");
    return c.replace(/(\d{3})(?=\d)/g, "$1 ").trim();
  }
  function predvolba(el) {
    var o = el.__nsTel;
    var vychoziPred = zemePole(el) === "SK" ? "+421" : "+420";
    if (!o && rozdel(el.value, vychoziPred).cizi) return; // předvyplněné cizí číslo (+44...) nech v původním políčku
    if (o && o.obal.isConnected && o.obal.nextSibling === el) {
      if (o.vychoziPred !== vychoziPred) {
        o.vychoziPred = vychoziPred;
        o.inp.placeholder = vychoziPred === "+421" ? "905 000 000" : "608 000 000";
        o.sel.setAttribute("aria-label", txt(el, "predvolba"));
        if (!o.inp.value.trim() && !el.value.trim()) o.sel.value = vychoziPred;
      }
      if (document.activeElement !== o.inp && o.hodnota !== el.value) o.nacti();  // web hodnotu změnil sám
      return;
    }
    if (o) o.obal.remove();
    var obal = document.createElement("div");
    obal.setAttribute("data-naseptavac", "off");
    obal.style.cssText = "display:flex;gap:8px;align-items:stretch;width:100%";
    var sel = document.createElement("select");
    sel.setAttribute("aria-label", txt(el, "predvolba"));
    PREDVOLBY.forEach(function (x) { var op = document.createElement("option"); op.value = x[0]; op.textContent = x[1] + " " + x[0]; sel.appendChild(op); });
    var inp = document.createElement("input");
    inp.type = "tel"; inp.inputMode = "tel"; inp.autocomplete = "tel-national";
    inp.placeholder = vychoziPred === "+421" ? "905 000 000" : "608 000 000";
    inp.required = el.required;
    var popisek = el.getAttribute("aria-label") || (el.labels && el.labels[0] && el.labels[0].textContent.trim()) || txt(el, "telefon");
    inp.setAttribute("aria-label", popisek.replace(/\s*\*\s*$/, ""));
    sel.className = inp.className = el.className;
    sel.style.cssText = "width:auto;flex:0 0 auto;padding-right:8px";
    inp.style.cssText = "flex:1 1 auto;min-width:0;width:auto";
    obal.appendChild(sel); obal.appendChild(inp);
    el.parentNode.insertBefore(obal, el);
    skryj(el);
    o = el.__nsTel = { obal: obal, inp: inp, sel: sel, hodnota: null, vychoziPred: vychoziPred };
    function zapis() {
      var c = inp.value.replace(/\D/g, "");
      if (zemePole(el).indexOf("SK") >= 0 && c.length === 10 && c[0] === "0" && /[2345689]/.test(c[1])) {
        sel.value = "+421";
        c = c.slice(1);
        inp.value = trojice(c);
      }
      var v = c ? sel.value + " " + trojice(c) : "";
      o.hodnota = v;
      if (el.value !== v) {
        nastavHodnotu(el, v);
        el.dispatchEvent(new Event("blur"));  // LiveView phx-debounce pošle hodnotu hned, ne až za 300 ms
      }
    }
    o.nacti = function () {
      var r = rozdel(el.value, zemePole(el) === "SK" ? "+421" : "+420");
      sel.value = r.p; inp.value = trojice(r.c); o.hodnota = el.value;
    };
    // Při psaní se do původního políčka nic neposílá a události nesmí doputovat k formuláři: LiveView
    // (Phoenix) by po každém znaku překreslil formulář, náš obal zahodil a na iPhonu zavřel
    // klávesnici. Hodnota se předá při opuštění políčka, Enteru a odeslání.
    ["input", "change", "keyup"].forEach(function (t) {
      inp.addEventListener(t, function (e) { e.stopPropagation(); });
      sel.addEventListener(t, function (e) { if (t !== "change") e.stopPropagation(); });
    });
    inp.addEventListener("input", function () {
      var m = /^\s*(?:\+|00)(42[01])(.*)$/.exec(inp.value);  // vložené „+421 905...“ nebo „00420 777...“ přepne vlajku
      if (m) { sel.value = "+" + m[1]; inp.value = m[2].trim(); }
      if (/^\s*(?:\+|00)/.test(inp.value)) return hlaska(el, txt(el, "tel_jen_czsk"));
      // trojice „608 000 000“ už při psaní (jen když se píše na konci, ať neskáče kurzor)
      if (inp.selectionStart === inp.value.length) inp.value = trojice(inp.value);
    });
    inp.addEventListener("keydown", function (e) { if (e.key === "Enter") zapis(); });
    var form = el.form;
    if (form && !form.__nsTelSubmit) {
      form.__nsTelSubmit = true;
      form.addEventListener("submit", function () {
        var pole = form.querySelectorAll("input");
        for (var i = 0; i < pole.length; i++) if (pole[i].__nsTel && pole[i].__nsTel.zapis) pole[i].__nsTel.zapis();
      }, true);
    }
    inp.addEventListener("blur", function () {
      if (/^\s*(?:\+|00)/.test(inp.value)) { o.hodnota = ""; if (el.value) nastavHodnotu(el, ""); return; }
      inp.value = trojice(inp.value); zapis();
      if (!el.value) return hlaska(el, null);
      api("/api/kontrola?tel=" + encodeURIComponent(el.value) + parametryZeme(el, true)).then(function (r) {
        hlaska(el, r && r.tel && !r.tel.ok ? esc(r.tel.chyba) : null);
      });
    });
    sel.addEventListener("change", function (e) { e.stopPropagation(); zapis(); });
    o.zapis = function () { if (!/^\s*(?:\+|00)/.test(inp.value)) zapis(); };
    el.addEventListener("focus", function () { inp.focus(); });
    o.nacti();
  }

  /* ---------- napojení na políčka, i na ta, která se objeví později ---------- */
  function projdi(root) {
    var pole = root.querySelectorAll ? root.querySelectorAll("input") : [];
    for (var i = 0; i < pole.length; i++) {
      var el = pole[i], typ = typPole(el);
      if (!typ) continue;
      opravUkazku(el);
      if ((NASEPTAVANI[typ] || (typ === "email" && emailNaseptavaniZapnuto(el))) && !el.__nsNabidka) {
        el.__nsNabidka = true;
        if (el.__nsAc == null) el.__nsAc = el.getAttribute("autocomplete") || "";
        if (NASEPTAVANI[typ]) el.setAttribute("autocomplete", "off");
        el.setAttribute("role", "combobox");
        el.setAttribute("aria-autocomplete", "list");
        el.setAttribute("aria-expanded", "false");
      }
      if (typ === "tel" && el.getAttribute("data-naseptavac-predvolba") !== "off" && el.type !== "hidden" && el.parentNode) predvolba(el);
    }
  }
  function start() {
    projdi(document);
    new MutationObserver(function () { projdi(document); }).observe(document.documentElement, {
      subtree: true, childList: true, attributes: true,
      attributeFilter: ["placeholder", "name", "type", "data-naseptavac-zeme", "data-naseptavac-jazyk"],
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
