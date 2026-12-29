"""Die Regeln für Einkauf gegen die Testvektoren aus sync/vektoren (Kopien in tests/vektoren)."""

import json
from pathlib import Path

import pytest

from custom_components.family_sync import einkauf

VEKTOREN = Path(__file__).parent / "vektoren"


def lade(name):
    return json.loads((VEKTOREN / name).read_text("utf-8"))


EINGABE = lade("einkauf-eingabe.json")
PRODUKT = lade("einkauf-produkt.json")
KATEGORIEN = lade("einkauf-kategorien.json")
ZAHLNAME = lade("einkauf-zahlname.json")


@pytest.mark.parametrize("fall", EINGABE["zerlegen"], ids=lambda f: f["name"])
def test_zerlegen(fall):
    assert einkauf.zerlege(fall["eingabe"]) == fall["erwartet"]


@pytest.mark.parametrize("fall", ZAHLNAME["zerlegen"], ids=lambda f: f["name"])
def test_zahlname(fall):
    assert einkauf.zerlege(fall["eingabe"], fall["bekannt"]) == fall["erwartet"]


def test_zahlnamen_aus_den_vektoren():
    assert einkauf.daten()["zahlnamen"] == ZAHLNAME["zahlnamen"]


@pytest.mark.parametrize("fall", EINGABE["anzeige"], ids=lambda f: f["name"])
def test_anzeige(fall):
    assert einkauf.anzeige(fall["amount"], fall["unit"], fall["artikel"]) == fall["erwartet"]


@pytest.mark.parametrize("fall", EINGABE["zusammenlegen"], ids=lambda f: f["name"])
def test_zusammenlegen(fall):
    assert einkauf.zusammenlegen(fall["a"], fall["b"]) == fall["erwartet"]


@pytest.mark.parametrize("fall", EINGABE["aufteilen"], ids=lambda f: f["name"])
def test_aufteilen(fall):
    assert einkauf.aufteilen(fall["eingabe"], fall["diktat"]) == fall["erwartet"]


@pytest.mark.parametrize("fall", PRODUKT["faelle"], ids=lambda f: f["name"])
def test_produkt(fall):
    erwartet = fall["erwartet"]
    # Ein leerer Name hat kein Produkt, die Vektoren nennen dann auch keinen normalisierten Namen.
    assert (einkauf.normalisiere(fall["eingabe"]) or None) == erwartet["normalisiert"]
    assert einkauf.produkt_kennung(fall["eingabe"]) == erwartet["kennung"]


@pytest.mark.parametrize("fall", KATEGORIEN["zuordnen"], ids=lambda f: f["name"])
def test_kategorie(fall):
    assert einkauf.kategorie(fall["artikel"]) == fall["erwartet"]


def test_daten_passen_zu_den_vektoren():
    d = einkauf.daten()
    assert d["einheiten"] == EINGABE["einheiten"]
    assert d["ungefaehr"] == EINGABE["ungefaehr"]
    assert d["leerraum"] == EINGABE["leerraum"]
    assert d["verzeichnis"] == KATEGORIEN["verzeichnis"]
    assert d["grundliste"] == KATEGORIEN["grundliste"]


def test_kategorie_name():
    assert einkauf.kategorie_name("milch-kaese") == "Milch und Käse"
    assert einkauf.kategorie_name("x1", {"x1": "Garten"}) == "Garten"
    assert einkauf.kategorie_name("unbekannt") == "Sonstiges"
