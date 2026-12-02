"""Uhr, Sortierschlüssel und die Schreibvorgänge für Einkauf, ohne Home Assistant."""

import re

import pytest

from custom_components.family_sync import abgleich
from custom_components.family_sync.abgleich import Bereich


def ch(table, ident, feld, wert, ts):
    return {"table": table, "id": ident, "field": feld, "value": wert, "ts": f"{ts:015d}-00000-aaaaaaaa"}


def bereich(*changes):
    b = Bereich()
    b.anwenden(list(changes))
    return b


def als_felder(aenderungen):
    aus = {}
    for t, i, f, v in aenderungen:
        aus.setdefault((t, i), {})[f] = v
    return aus


# Werte aus sync/server/webapp/kern/ordnung.js (zwischen).
@pytest.mark.parametrize(
    ("unten", "oben", "erwartet"),
    [
        (None, None, "V"),
        ("U", None, "k"),
        ("z", None, "zV"),
        ("zz", None, "zzV"),
        ("A", "B", "AV"),
        ("A", "A1", "A0V"),
        ("0", None, "V"),
        ("V0", None, "k"),
    ],
)
def test_zwischen_wie_javascript(unten, oben, erwartet):
    assert abgleich.zwischen(unten, oben) == erwartet


def test_uhr_format_und_reihenfolge():
    u = abgleich.Uhr("abcdefgh12345678")
    a, b = u.stempel(), u.stempel()
    assert re.fullmatch(r"\d{15}-\d{5}-abcdefgh12345678", a)
    assert b > a
    u.empfange("999999999999999-00007-zzzzzzzz")
    c = u.stempel()
    assert c > "999999999999999-00007-zzzzzzzz"


def test_uhr_geht_nach_409_zurueck():
    u = abgleich.Uhr("abcdefgh12345678")
    u.abstand = 10 * 60 * 1000  # Uhr geht zehn Minuten vor
    vor = u.stempel()
    u.empfange("000000000001000-00003-zzzzzzzz")
    server = abgleich.jetzt_ms()
    u.nach_server(server)
    neu = u.stempel()
    assert neu < vor
    assert int(neu.split("-")[0]) - server < 5000


def test_uhr_nach_409_nicht_vor_gesehenes():
    u = abgleich.Uhr("abcdefgh12345678")
    spaeter = abgleich.jetzt_ms() + 120_000
    u.empfange(f"{spaeter:015d}-00004-zzzzzzzz")
    u.nach_server(abgleich.jetzt_ms())
    assert u.stempel() > f"{spaeter:015d}-00004-zzzzzzzz"


def test_knoten():
    k = abgleich.neuer_knoten()
    assert re.fullmatch(r"[a-z0-9]{16}", k)
    assert k != abgleich.SERVER_KNOTEN


def test_bereich_groesserer_zeitstempel_gewinnt():
    b = bereich(ch("shopitem", "i", "name", "neu", 2), ch("shopitem", "i", "name", "alt", 1))
    assert b.datensatz("shopitem", "i")["name"] == "neu"


def test_listen_ohne_vorlagen_und_geloeschte():
    b = bereich(
        ch("shoplist", "l1", "name", "Wocheneinkauf", 1),
        ch("shoplist", "l2", "name", "Vorlage", 1),
        ch("shoplist", "l2", "template", True, 1),
        ch("shoplist", "l3", "name", "Alt", 1),
        ch("shoplist", "l3", "deleted", True, 2),
    )
    assert list(abgleich.listen(b)) == ["l1"]


def test_artikel_gekauft_nur_24_stunden():
    jetzt = abgleich.jetzt_ms()
    b = bereich(
        ch("shopitem", "a", "list", "l", 1),
        ch("shopitem", "a", "name", "Milch", 1),
        ch("shopitem", "b", "list", "l", 1),
        ch("shopitem", "b", "name", "Brot", 1),
        ch("shopitem", "b", "bought", jetzt - abgleich.TAG_MS - 1, 1),
        ch("shopitem", "c", "list", "l", 1),
        ch("shopitem", "c", "name", "Käse", 1),
        ch("shopitem", "c", "bought", jetzt - 1000, 1),
    )
    assert sorted(abgleich.artikel(b, "l", jetzt)) == ["a", "c"]


def test_eintragen_neu_mit_kategorie_und_produkt():
    aus, namen = abgleich.eintragen(Bereich(), "l", "2 l Milch und Toastbrot", "haus1")
    assert namen == ["Milch", "Toastbrot"]
    f = als_felder(aus)
    items = [v for (t, _), v in f.items() if t == "shopitem"]
    milch = next(v for v in items if v["name"] == "Milch")
    assert milch["amount"] == 2 and milch["unit"] == "l" and milch["category"] == "milch-kaese"
    assert milch["list"] == "l" and milch["addedBy"] == "haus1" and milch["checked"] is False
    assert milch["product"].startswith("produkt-")
    produkt = f[("shopproduct", milch["product"])]
    assert produkt == {"name": "Milch", "category": "milch-kaese", "unit": "l", "amount": 2}
    toast = next(v for v in items if v["name"] == "Toastbrot")
    assert toast["order"] > milch["order"]


@pytest.mark.parametrize(
    ("text", "namen"),
    [
        ("Hack, gemischt", ["Hack"]),
        ("Milch und Toastbrot", ["Milch", "Toastbrot"]),
        ("500 g Hack, gemischt und 2 Brötchen", ["Hack", "Brötchen"]),
        ("Milch\n- Butter", ["Milch", "Butter"]),
        ("Salz, Pfeffer", ["Salz"]),
    ],
)
def test_eintragen_teilt_an_zeilen_und_und_nicht_am_komma(text, namen):
    _, ergebnis = abgleich.eintragen(Bereich(), "l", text, "haus1")
    assert ergebnis == namen


def test_eintragen_komma_wird_notiz():
    aus, _ = abgleich.eintragen(Bereich(), "l", "Hack, gemischt", "haus1")
    item = next(v for (t, _), v in als_felder(aus).items() if t == "shopitem")
    assert item["name"] == "Hack" and item["note"] == "gemischt"


def test_eintragen_nimmt_kategorie_des_produkts():
    from custom_components.family_sync import einkauf

    pid = einkauf.produkt_kennung("Milch")
    b = bereich(ch("shopproduct", pid, "category", "getraenke", 1))
    aus, _ = abgleich.eintragen(b, "l", "Milch", "haus1")
    item = next(v for (t, _), v in als_felder(aus).items() if t == "shopitem")
    assert item["category"] == "getraenke"


def test_eintragen_legt_zusammen():
    b = bereich(
        ch("shopitem", "a", "list", "l", 1),
        ch("shopitem", "a", "name", "Milch", 1),
        ch("shopitem", "a", "amount", 1, 1),
        ch("shopitem", "a", "unit", "l", 1),
    )
    aus, namen = abgleich.eintragen(b, "l", "2 l milch", "haus1")
    assert namen == ["milch"]
    assert als_felder(aus) == {("shopitem", "a"): {"amount": 3, "unit": "l", "note": ""}}


def test_eintragen_nicht_mit_artikel_im_wagen():
    b = bereich(
        ch("shopitem", "a", "list", "l", 1),
        ch("shopitem", "a", "name", "Milch", 1),
        ch("shopitem", "a", "checked", True, 1),
    )
    aus, _ = abgleich.eintragen(b, "l", "Milch", "haus1")
    assert ("shopitem", "a") not in als_felder(aus)


def test_eintragen_mit_notiz_und_tag():
    aus, _ = abgleich.eintragen(Bereich(), "l", "Butter (Kerrygold)", "haus1", "für Sonntag", "2026-12-24")
    item = next(v for (t, _), v in als_felder(aus).items() if t == "shopitem")
    assert item["note"] == "Kerrygold, für Sonntag" and item["due"] == "2026-12-24"


def test_gekauft_zaehlt_produkt():
    b = bereich(
        ch("shopitem", "a", "list", "l", 1),
        ch("shopitem", "a", "name", "Milch", 1),
        ch("shopitem", "a", "product", "produkt-x", 1),
        ch("shopproduct", "produkt-x", "count", 4, 1),
    )
    f = als_felder(abgleich.gekauft(b, "a", "haus1", 1000))
    assert f[("shopitem", "a")] == {"checked": True, "checkedAt": 1000, "checkedBy": "haus1", "bought": 1000}
    assert f[("shopproduct", "produkt-x")] == {"name": "Milch", "count": 5, "last": 1000}


def test_gekauft_im_wagen_behaelt_wer():
    b = bereich(
        ch("shopitem", "a", "list", "l", 1),
        ch("shopitem", "a", "name", "Milch", 1),
        ch("shopitem", "a", "checked", True, 1),
        ch("shopitem", "a", "checkedBy", "anna", 1),
    )
    f = als_felder(abgleich.gekauft(b, "a", "haus1", 1000))
    assert f[("shopitem", "a")] == {"bought": 1000}


def test_stammartikel_bleibt_offen():
    b = bereich(
        ch("shopitem", "a", "list", "l", 1),
        ch("shopitem", "a", "name", "Milch", 1),
        ch("shopitem", "a", "staple", True, 1),
    )
    f = als_felder(abgleich.gekauft(b, "a", "haus1", 1000))
    assert f[("shopitem", "a")]["checked"] is False
    assert "bought" not in f[("shopitem", "a")]


def test_zuruecknehmen_umbenennen_entfernen():
    assert als_felder(abgleich.zuruecknehmen("a")) == {
        ("shopitem", "a"): {"bought": None, "checked": False, "checkedAt": None, "checkedBy": None}
    }
    assert als_felder(abgleich.umbenennen("a", "3 Dosen Mais")) == {
        ("shopitem", "a"): {"name": "Mais", "amount": 3, "unit": "Dose"}
    }
    assert als_felder(abgleich.umbenennen("a", "Mais (süß)"))[("shopitem", "a")]["note"] == "süß"
    assert abgleich.umbenennen("a", "   ") == []
    assert abgleich.entfernen("a") == [("shopitem", "a", "deleted", True)]
