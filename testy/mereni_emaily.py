"""Kontrolní sada 300+ případů (překlepy a skutečné domény firem, škol a úřadů) pro měření přesnosti."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from unittest import mock

# 155 překlepů se správnou cílovou adresou (vstup -> očekávaná oprava nebo návrh)
PREKLEPY: list[tuple[str, str]] = [
    # České schránky
    ("jan@seznma.cz", "jan@seznam.cz"),
    ("jan@sezanm.cz", "jan@seznam.cz"),
    ("jan@szenam.cz", "jan@seznam.cz"),
    ("jan@seznamm.cz", "jan@seznam.cz"),
    ("jan@seznm.cz", "jan@seznam.cz"),
    ("jan@seznam.com", "jan@seznam.cz"),
    ("jan@seznam.sk", "jan@seznam.cz"),
    ("jan@seznma.com", "jan@seznam.cz"),
    ("jan@seznam.cx", "jan@seznam.cz"),
    ("jan@seznam.cy", "jan@seznam.cz"),
    ("jan@seznam.cv", "jan@seznam.cz"),
    ("jan@seznam.czz", "jan@seznam.cz"),
    ("jan@seznam.cz.", "jan@seznam.cz"),
    ("jan@seznam.cz,", "jan@seznam.cz"),
    ("jan@seznamcz", "jan@seznam.cz"),
    ("jan@seznam,cz", "jan@seznam.cz"),
    ("jan@seznam..cz", "jan@seznam.cz"),
    ("jan@@seznam.cz", "jan@seznam.cz"),
    ("jan@www.seznam.cz", "jan@seznam.cz"),
    ("mailto:jan@seznam.cz", "jan@seznam.cz"),
    ("jan@seznám.cz", "jan@seznam.cz"),
    ("jan@emial.cz", "jan@email.cz"),
    ("jan@eamil.cz", "jan@email.cz"),
    ("jan@emaill.cz", "jan@email.cz"),
    ("jan@emal.cz", "jan@email.cz"),
    ("jan@email.cx", "jan@email.cz"),
    ("jan@emailcz", "jan@email.cz"),
    ("jan@emáil.cz", "jan@email.cz"),
    ("jan@psot.cz", "jan@post.cz"),
    ("jan@post.cy", "jan@post.cz"),
    ("jan@post.cx", "jan@post.cz"),
    ("jan@centum.cz", "jan@centrum.cz"),
    ("jan@centrm.cz", "jan@centrum.cz"),
    ("jan@cetrum.cz", "jan@centrum.cz"),
    ("jan@centurm.cz", "jan@centrum.cz"),
    ("jan@centrumm.cz", "jan@centrum.cz"),
    ("jan@centrum.com", "jan@centrum.cz"),
    ("jan@centrum.cx", "jan@centrum.cz"),
    ("jan@centrumcz", "jan@centrum.cz"),
    ("jan@čentrum.cz", "jan@centrum.cz"),
    ("jan@voln.cz", "jan@volny.cz"),
    ("jan@volyn.cz", "jan@volny.cz"),
    ("jan@volnny.cz", "jan@volny.cz"),
    ("jan@volny.com", "jan@volny.cz"),
    ("jan@volný.cz", "jan@volny.cz"),
    ("jan@atls.cz", "jan@atlas.cz"),
    ("jan@altas.cz", "jan@atlas.cz"),
    ("jan@atlass.cz", "jan@atlas.cz"),
    ("jan@tiscal.cz", "jan@tiscali.cz"),
    ("jan@tisacli.cz", "jan@tiscali.cz"),
    ("jan@tiscalii.cz", "jan@tiscali.cz"),
    ("jan@tiscali.com", "jan@tiscali.cz"),
    ("jan@quik.cz", "jan@quick.cz"),
    ("jan@o2actve.cz", "jan@o2active.cz"),
    ("jan@spoluzci.cz", "jan@spoluzaci.cz"),
    ("jan@worldonlne.cz", "jan@worldonline.cz"),
    # Slovenské schránky
    ("jan@azte.sk", "jan@azet.sk"),
    ("jan@azet.cz", "jan@azet.sk"),
    ("jan@azetsk", "jan@azet.sk"),
    ("jan@zozanm.sk", "jan@zoznam.sk"),
    ("jan@zoznma.sk", "jan@zoznam.sk"),
    ("jan@zoznam.cz", "jan@zoznam.sk"),
    ("jan@zoznamsk", "jan@zoznam.sk"),
    ("jan@centum.sk", "jan@centrum.sk"),
    ("jan@pobx.sk", "jan@pobox.sk"),
    ("jan@stonlne.sk", "jan@stonline.sk"),
    # Gmail / Google
    ("jan@gmial.com", "jan@gmail.com"),
    ("jan@gamil.com", "jan@gmail.com"),
    ("jan@gamil.cz", "jan@gmail.com"),
    ("jan@gmai.com", "jan@gmail.com"),
    ("jan@gmal.com", "jan@gmail.com"),
    ("jan@gmaill.com", "jan@gmail.com"),
    ("jan@gnail.com", "jan@gmail.com"),
    ("jan@gmail.cz", "jan@gmail.com"),
    ("jan@gmail.sk", "jan@gmail.com"),
    ("jan@gmail.con", "jan@gmail.com"),
    ("jan@gmail.cmo", "jan@gmail.com"),
    ("jan@gmail.ocm", "jan@gmail.com"),
    ("jan@gmail.vom", "jan@gmail.com"),
    ("jan@gmail.xom", "jan@gmail.com"),
    ("jan@gmail.comm", "jan@gmail.com"),
    ("jan@gmail.c0m", "jan@gmail.com"),
    ("jan@gmail.co", "jan@gmail.com"),
    ("jan@gmail.cm", "jan@gmail.com"),
    ("jan@gmail.om", "jan@gmail.com"),
    ("jan@gmailcom", "jan@gmail.com"),
    ("jan@gmail,com", "jan@gmail.com"),
    ("jan@gmáil.com", "jan@gmail.com"),
    ("jan@googlemial.com", "jan@googlemail.com"),
    # Outlook / Hotmail / Live / iCloud / Yahoo / Proton
    ("jan@outlok.com", "jan@outlook.com"),
    ("jan@outllok.com", "jan@outlook.com"),
    ("jan@otulook.com", "jan@outlook.com"),
    ("jan@outlook.co", "jan@outlook.com"),
    ("jan@outlook.con", "jan@outlook.com"),
    ("jan@outlok.cz", "jan@outlook.cz"),
    ("jan@outlok.de", "jan@outlook.de"),
    ("jan@hotmial.com", "jan@hotmail.com"),
    ("jan@hotmal.com", "jan@hotmail.com"),
    ("jan@hotamil.com", "jan@hotmail.com"),
    ("jan@hotmaill.com", "jan@hotmail.com"),
    ("jan@hotmail.co", "jan@hotmail.com"),
    ("jan@hotmail.con", "jan@hotmail.com"),
    ("jan@hotmial.co.uk", "jan@hotmail.co.uk"),
    ("jan@hotmial.fr", "jan@hotmail.fr"),
    ("jan@hotmial.de", "jan@hotmail.de"),
    ("jan@lvie.com", "jan@live.com"),
    ("jan@lvie.nl", "jan@live.nl"),
    ("jan@iclod.com", "jan@icloud.com"),
    ("jan@icoud.com", "jan@icloud.com"),
    ("jan@icluod.com", "jan@icloud.com"),
    ("jan@icloud.cz", "jan@icloud.com"),
    ("jan@icloud.co", "jan@icloud.com"),
    ("jan@yaho.com", "jan@yahoo.com"),
    ("jan@yahooo.com", "jan@yahoo.com"),
    ("jan@yhaoo.com", "jan@yahoo.com"),
    ("jan@yahho.com", "jan@yahoo.com"),
    ("jan@yahoo.co", "jan@yahoo.com"),
    ("jan@yahoo.cm", "jan@yahoo.com"),
    ("jan@yaho.co.uk", "jan@yahoo.co.uk"),
    ("jan@yaho.de", "jan@yahoo.de"),
    ("jan@yaho.fr", "jan@yahoo.fr"),
    ("jan@protomail.com", "jan@protonmail.com"),
    ("jan@protonmial.com", "jan@protonmail.com"),
    ("jan@protn.me", "jan@proton.me"),
    # Světoví poskytovatelé (Evropa, Asie, Amerika)
    ("jan@t-onlne.de", "jan@t-online.de"),
    ("jan@frenet.de", "jan@freenet.de"),
    ("jan@ornage.fr", "jan@orange.fr"),
    ("jan@wanado.fr", "jan@wanadoo.fr"),
    ("jan@lapost.net", "jan@laposte.net"),
    ("jan@libreo.it", "jan@libero.it"),
    ("jan@virglio.it", "jan@virgilio.it"),
    ("jan@yandx.ru", "jan@yandex.ru"),
    ("jan@yande.ru", "jan@yandex.ru"),
    ("jan@ramblre.ru", "jan@rambler.ru"),
    ("jan@redifmail.com", "jan@rediffmail.com"),
    ("jan@navre.com", "jan@naver.com"),
    ("jan@hanmial.net", "jan@hanmail.net"),
    ("jan@comcat.net", "jan@comcast.net"),
    ("jan@comcast.ne", "jan@comcast.net"),
    ("jan@verizno.net", "jan@verizon.net"),
    ("jan@sbcglobla.net", "jan@sbcglobal.net"),
    ("jan@btinternt.com", "jan@btinternet.com"),
    ("jan@virginmeda.com", "jan@virginmedia.com"),
    ("jan@interai.pl", "jan@interia.pl"),
    ("jan@oent.pl", "jan@onet.pl"),
    ("jan@bluewn.ch", "jan@bluewin.ch"),
    ("jan@kpnmal.nl", "jan@kpnmail.nl"),
    ("jan@telent.be", "jan@telenet.be"),
    ("jan@fremail.hu", "jan@freemail.hu"),
    ("jan@tutantoa.com", "jan@tutanota.com"),
    ("jan@fastmial.com", "jan@fastmail.com"),
    ("jan@zohomal.com", "jan@zohomail.com"),
    # Jednoznačné opravy neexistujících koncovek na firemní doméně
    ("jan@firma.con", "jan@firma.com"),
    ("jan@firma.ner", "jan@firma.net"),
    ("jan@firma.nte", "jan@firma.net"),
    ("jan@firma.rog", "jan@firma.org"),
    ("jan@firma.czz", "jan@firma.cz"),
]

# 160 skutečných domén (poskytovatelé, české firmy, školy, úřady, nemocnice, města), které se NESMÍ opravit
SKUTECNE_DOMENY: list[str] = [
    # Podobné skutečné poštovní domény (nesmí se opravit na jinou)
    "mail.com", "email.com", "mail.cz", "gmx.net", "gmx.de", "gmx.at", "gmx.ch", "ymail.com",
    "live.com", "live.co.uk", "live.nl", "live.fr", "me.com", "mac.com", "aol.com", "yahoo.co.uk",
    "yahoo.de", "yahoo.fr", "hotmail.co.uk", "hotmail.fr", "hotmail.de", "hotmail.cz", "outlook.sk",
    "outlook.de", "pm.me", "protonmail.ch", "googlemail.com", "tuta.com", "tuta.io", "zoho.com",
    "qq.com", "163.com", "126.com", "wp.pl", "o2.pl", "ukr.net", "abv.bg", "sapo.pt", "web.de",
    "t-online.de", "orange.fr", "libero.it", "mail.ru", "yandex.ru", "uol.com.br", "rediffmail.com",
    "naver.com", "daum.net", "comcast.net", "sky.com", "hey.com", "pobox.sk", "atlas.sk", "post.sk",
    # České firmy a záludné blízké názvy
    "alza.cz", "rohlik.cz", "mall.cz", "czc.cz", "heureka.cz", "notino.cz", "datart.cz", "sportisimo.cz",
    "pilulka.cz", "benu.cz", "csas.cz", "csob.cz", "kb.cz", "rb.cz", "moneta.cz", "fio.cz",
    "airbank.cz", "mbank.cz", "cez.cz", "skoda-auto.cz", "o2.cz", "t-mobile.cz", "vodafone.cz", "orange.sk",
    "cd.cz", "dpp.cz", "ceskaposta.cz", "cpost.cz", "zasilkovna.cz", "ppl.cz", "dpd.cz", "idnes.cz",
    "novinky.cz", "aktualne.cz", "ihned.cz", "denik.cz", "ctk.cz", "ceskatelevize.cz", "rozhlas.cz", "avast.com",
    "jetbrains.com", "kiwi.com", "shoptet.cz", "wedos.cz", "forpsi.com", "active24.cz", "ignum.cz", "zoner.cz",
    "nic.cz", "cesnet.cz", "seznamka.cz", "host.cz", "post.at", "post.de", "me.cz", "live.cz",
    "internet.cz", "planet.cz", "free.cz", "home.cz", "meta.cz", "alice.cz", "mailbox.cz", "freenet.cz",
    "spectrum.cz", "volby.cz", "emaily.cz", "firma.cz", "firma.co", "firma.cm", "firma.om", "firma.cy",
    "firma.cx", "firma.cv", "firma.ne", "firma.kz", "post.kz",
    # Školy a univerzity
    "cvut.cz", "cuni.cz", "muni.cz", "vse.cz", "vut.cz", "czu.cz", "mendelu.cz", "upol.cz",
    "osu.cz", "zcu.cz", "ujep.cz", "uhk.cz", "tul.cz", "utb.cz", "jcu.cz", "upce.cz",
    "vscht.cz", "amu.cz", "umprum.cz", "avu.cz", "jamu.cz", "slu.cz", "fit.cvut.cz", "fsv.cuni.cz",
    "fi.muni.cz", "fel.cvut.cz", "gymnazium.cz", "zs-praha.cz", "sps-prosek.cz", "oa-kubelikova.cz",
    # Úřady, ministerstva, soudy, města a nemocnice
    "mvcr.cz", "mfcr.cz", "msmt.cz", "mzcr.cz", "mpsv.cz", "mpo.cz", "mze.cz", "mzp.cz",
    "mdcr.cz", "mzv.cz", "mkcr.cz", "mmr.cz", "justice.cz", "vlada.cz", "psp.cz", "senat.cz",
    "hrad.cz", "policie.cz", "cssz.cz", "vzp.cz", "cnb.cz", "cuzk.cz", "czso.cz", "financnisprava.cz",
    "celnisprava.cz", "uradprace.cz", "praha.eu", "brno.cz", "ostrava.cz", "plzen.eu", "liberec.cz", "olomouc.eu",
    "pardubice.eu", "zlin.eu", "jihlava.cz", "fnmotol.cz", "vfn.cz", "fnbrno.cz", "fnol.cz", "ikem.cz",
]


def zmer(modul) -> dict:
    with mock.patch.object(modul, "prijima_postu", return_value=None):
        ok_preklepy = 0
        chyby_preklepy = []
        for vstup, ceka in PREKLEPY:
            r = modul.kontrola_emailu(vstup)
            vysl = r.get("oprava") or r.get("navrh")
            if vysl == ceka:
                ok_preklepy += 1
            else:
                chyby_preklepy.append((vstup, ceka, r))
        falesne = []
        for dom in SKUTECNE_DOMENY:
            r = modul.kontrola_emailu("jan@" + dom)
            if r.get("navrh") or r.get("oprava") or not r.get("ok"):
                falesne.append((dom, r))
    return {
        "preklepy_celkem": len(PREKLEPY),
        "preklepy_ok": ok_preklepy,
        "preklepy_chyby": chyby_preklepy,
        "skutecne_celkem": len(SKUTECNE_DOMENY),
        "falesne_opravy": falesne,
    }


def _nacti_modul(cesta: Path, jmeno: str):
    spec = importlib.util.spec_from_file_location(jmeno, cesta)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


if __name__ == "__main__":
    novy_cesta = Path(__file__).resolve().parent.parent / "emaily.py"
    cile: list[tuple[str, Path, str]] = []
    if len(sys.argv) > 1:
        cile.append(("PŘED", Path(sys.argv[1]), "emaily_stary"))
    cile.append(("PO", novy_cesta, "emaily_novy"))
    for popisek, cesta, jmeno in cile:
        if not cesta.is_file():
            continue
        m = _nacti_modul(cesta, jmeno)
        v = zmer(m)
        p_pct = 100.0 * v["preklepy_ok"] / v["preklepy_celkem"]
        f_pct = 100.0 * len(v["falesne_opravy"]) / v["skutecne_celkem"]
        print(f"=== {popisek} ===")
        print(f"Překlepy: {v['preklepy_ok']}/{v['preklepy_celkem']} ({p_pct:.1f} %)")
        print(f"Falešné opravy na skutečných doménách: {len(v['falesne_opravy'])}/{v['skutecne_celkem']} ({f_pct:.1f} %)")
        if v["falesne_opravy"]:
            print("  Falešné:", v["falesne_opravy"][:10])
        if jmeno == "emaily_novy" and v["preklepy_chyby"]:
            print("  Neopravené překlepy:", v["preklepy_chyby"])
