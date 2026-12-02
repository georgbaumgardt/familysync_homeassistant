"""Der Kern von Ping gegen die Vektoren aus ping/vektoren (Kopie in tests/vektoren/ping), wie
ping/js/test/vektoren.test.js. Ohne Home Assistant."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest

from custom_components.family_sync import ping_kern as pk
from custom_components.family_sync.ping_kern import KryptoFehler

VEKTOREN = Path(__file__).parent / "vektoren" / "ping"


def lade(name: str):
    return json.loads((VEKTOREN / name).read_text("utf-8"))


def v(s: str | None) -> bytes | None:
    return None if s is None else base64.b64decode(s, validate=True)


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def lehnt_ab(grund: str, f, *args):
    with pytest.raises(KryptoFehler) as e:
        f(*args)
    assert e.value.grund == grund


def test_hpke_rfc9180():
    x = lade("hpke.json")
    h = bytes.fromhex
    enc, ct = pk.hpke_versiegeln(h(x["pkRm"]), h(x["info"]), h(x["aad"]), h(x["pt"]), h(x["skEm"]))
    assert enc.hex() == x["pkEm"]
    assert ct.hex() == x["ct"]
    assert pk.hpke_oeffnen(h(x["skRm"]), h(x["pkEm"]), h(x["info"]), h(x["aad"]), h(x["ct"])).hex() == x["pt"]
    for u in x["ungueltig"]:
        lehnt_ab(u["grund"], pk.hpke_oeffnen, h(x["skRm"]), h(x["pkEm"]), h(x["info"]), h(u.get("aad", x["aad"])), h(u.get("ct", x["ct"])))


def test_konten_karten():
    x = lade("schluessel.json")
    for k in [*x["konten"], x["nachfolger"]]:
        konto = pk.konto_aus(v(k["A"]))
        assert b64(konto.sig_pub) == k["sigPub"]
        assert b64(konto.dh_pub) == k["dhPub"]
        assert b64(konto.tresor) == k["tresor"]
        karte = pk.karte_gueltig(v(k["karte"]), v(k["sig"]))
        assert karte.konto == k["konto"]
        assert b64(pk.fingerabdruck(v(k["karte"]))) == k["fingerabdruck"]

    # Neuanfang byte-gleich nachgebaut: so legt eine neue Einrichtung ihre Karte an (Abschnitt 12).
    na = x["neuanfang"]
    karte, sig = pk.karte_erstellen(pk.konto_aus(v(na["A"])), na["konto"], na["generation"], na["erstellt"], neuanfang=True)
    assert b64(karte) == na["karte"]
    assert b64(sig) == na["sig"]
    assert pk.lese_karte(karte).vorgaenger == bytes(32)
    with pytest.raises(ValueError):
        pk.karte_erstellen(pk.konto_aus(v(na["A"])), na["konto"], 0, na["erstellt"], neuanfang=True)
    with pytest.raises(ValueError):
        pk.karte_erstellen(pk.konto_aus(v(na["A"])), na["konto"], 2, na["erstellt"])

    n = x["nachfolger"]
    assert pk.nachfolger_gueltig(v(n["bekannt"]), v(n["karte"]), v(n["sig"]), v(n["vorSig"]))
    for u in x["ungueltigeNachfolger"]:
        assert pk.nachfolger_gueltig(v(u["bekannt"]), v(u["karte"]), v(u["sig"]), v(u["vorSig"])) == u["erwartet"]
    for u in x["ungueltigeKarten"]:
        lehnt_ab(u["grund"], pk.karte_gueltig, v(u["karte"]), v(u["sig"]))


def test_erste_karte_und_tresorbrief():
    k0 = lade("schluessel.json")["konten"][0]
    karte, sig = pk.karte_erstellen(pk.konto_aus(v(k0["A"])), k0["konto"], 0, pk.lese_karte(v(k0["karte"])).erstellt)
    assert b64(karte) == k0["karte"]
    assert b64(sig) == k0["sig"]

    w = lade("schluessel.json")["wiederherstellung"]
    assert b64(pk.tresorbrief_auf(v(w["R"]), v(w["brief"]), w["konto"], w["generation"])) == w["A"]
    lehnt_ab("aead", pk.tresorbrief_auf, v(w["R"]), v(w["brief"]), w["konto"], w["generation"] + 1)
    # Eigener Brief mit festem Nonce lässt sich wieder öffnen.
    brief = pk.tresorbrief_zu(v(w["R"]), v(w["A"]), w["konto"], w["generation"], nonce=v(w["brief"])[:12])
    assert b64(brief) == w["brief"]


def _kontext(f, x, karten: dict[str, bytes]) -> pk.Kontext:
    nachfolger = {(n["alt"], n["neu"]) for n in x["nachfolger"]}
    voriges = None
    if f.get("voriges"):
        voriges = (v(f["voriges"]["hash"]), pk.lese_blatt(v(f["voriges"]["bytes"])))
    return pk.Kontext(
        karte_von=lambda fa: karten.get(b64(fa)),
        ist_nachfolger=lambda alt, neu: (b64(alt), b64(neu)) in nachfolger,
        voriges=voriges,
        ich=f.get("ich", ""),
        eigene=[(v(e["fingerabdruck"]), v(e["dhSecret"])) for e in f.get("eigene", [])],
    )


def test_epochen():
    x = lade("epoche.json")
    karten = {b64(pk.fingerabdruck(v(k))): v(k) for k in x["karten"]}
    for f in x["gueltig"]:
        K, _, h = pk.epoche_oeffnen(v(f["blatt"]), v(f["sig"]), v(f["brief"]["enc"]), v(f["brief"]["ct"]), _kontext(f, x, karten))
        assert b64(K) == f["K"], f["name"]
        assert b64(h) == f["hash"], f["name"]
    for f in x["ungueltig"]:
        lehnt_ab(f["grund"], pk.epoche_oeffnen, v(f["blatt"]), v(f["sig"]), v(f["brief"]["enc"]), v(f["brief"]["ct"]), _kontext(f, x, karten))
    for f in x["kaputt"]:
        lehnt_ab(f["grund"], pk.lese_blatt, v(f["blatt"]))
    for f in x["ohneBrief"]["gueltig"]:
        _, h = pk.blatt_pruefen(v(f["blatt"]), v(f["sig"]), _kontext({"voriges": f.get("voriges")}, x, karten))
        assert b64(h) == f["hash"], f["name"]
    for f in x["ohneBrief"]["ungueltig"]:
        lehnt_ab(f["grund"], pk.blatt_pruefen, v(f["blatt"]), v(f["sig"]), _kontext({"voriges": f.get("voriges")}, x, karten))


def test_epoche_hin_und_zurueck():
    """Was Python anlegt, öffnet Python wieder, für jedes Mitglied."""
    konten = {n: pk.konto_aus(bytes([i]) * 32) for i, n in enumerate(["haus", "anna", "ben"], 1)}
    karten = {}
    for n, k in konten.items():
        karte, _ = pk.karte_erstellen(k, n, 0, 1)
        karten[n] = karte
    conv = bytes(range(16))
    e = pk.epoche_anlegen(
        conv, 0, bytes(32), "haus", pk.fingerabdruck(karten["haus"]), konten["haus"].sig_seed, 5,
        [pk.Empfaenger(n, pk.fingerabdruck(karten[n]), konten[n].dh_pub) for n in konten],
    )
    nach_fa = {pk.fingerabdruck(b): b for b in karten.values()}
    for konto, enc, ct in e.briefe:
        k = pk.Kontext(nach_fa.get, lambda a, b: False, None, konto, [(pk.fingerabdruck(karten[konto]), konten[konto].dh_secret)])
        K, blatt, h = pk.epoche_oeffnen(e.bytes, e.sig, enc, ct, k)
        assert K == e.K and h == e.hash and [m.konto for m in blatt.mitglieder] == ["anna", "ben", "haus"]


def test_nachrichten():
    x = lade("nachricht.json")
    for a in x["auffuellen"]:
        assert pk.zielgroesse(a["laenge"] + 1) == a["groesse"]
        p = pk.auffuellen(bytes([7]) * a["laenge"])
        assert len(p) == a["groesse"]
        assert len(pk.entfuellen(p)) == a["laenge"]

    def erw(f):
        return (v(f["K"]), v(f["sigPub"]), v(f["unterhaltung"]), f["epoche"], f["absender"])

    for f in x["gueltig"]:
        kopf, inhalt = pk.oeffnen(v(f["kopf"]), v(f["geheim"]), v(f["sig"]), *erw(f))
        assert inhalt == f["inhalt"], f["name"]
        for feld, wert in (f.get("kopfFelder") or {}).items():
            ist = getattr(kopf, {"laeuftAb": "laeuft_ab"}.get(feld, feld))
            assert (b64(ist) if isinstance(ist, bytes) else ist) == wert, feld
        if f.get("aufbewahrung"):
            assert pk.lese_aufbewahrung(kopf.ziel) == f["aufbewahrung"]
    for f in x["ungueltig"]:
        lehnt_ab(f["grund"], pk.oeffnen, v(f["kopf"]), v(f["geheim"]), v(f["sig"]), *erw(f))
    for f in x["kaputt"]:
        lehnt_ab(f["grund"], pk.lese_kopf, v(f["kopf"]))
    g = x["grabstein"]
    pk.grabstein_pruefen(v(g["kopf"]), v(g["geheimHash"]), v(g["sig"]), v(g["sigPub"]))
    lehnt_ab("signatur", pk.grabstein_pruefen, v(g["kopf"]), bytes(32), v(g["sig"]), v(g["sigPub"]))


def test_nachricht_hin_und_zurueck():
    s = lade("schluessel.json")["konten"][0]
    K, U = bytes([3]) * 32, bytes([9]) * 16
    n = pk.versiegeln(U, 2, s["konto"], bytes(16), 5, 1, {"t": "text", "text": "ä"}, K, v(s["sigSeed"]))
    _, inhalt = pk.oeffnen(n.kopf, n.geheim, n.sig, K, v(s["sigPub"]), U, 2, s["konto"])
    assert inhalt == {"t": "text", "text": "ä"}


def test_kennungen():
    # Zu zweit ist symmetrisch, die Generation hängt nur nach einem Neuanfang an.
    assert pk.kennung_zu_zweit("f", "haus", "anna") == pk.kennung_zu_zweit("f", "anna", "haus")
    assert pk.kennung_zu_zweit("f", "haus", "anna", 0) == pk.kennung_zu_zweit("f", "haus", "anna")
    assert pk.kennung_zu_zweit("f", "haus", "anna", 1) != pk.kennung_zu_zweit("f", "haus", "anna")
    assert pk.kennung_familiengruppe("f") != pk.kennung_erweitert("f")
    assert len(pk.kennung_familiengruppe("f")) == 16


def test_nachricht_byte_gleich_versiegeln():
    """Was Home Assistant sendet, prüft der Server nur am Kopf. Darum hier gegen JavaScript:
    dieselben Bytes aus Kopf, Inhalt, K und Schlüssel des Absenders (Abschnitt 10, Punkt 3)."""
    seeds = {k["sigPub"]: v(k["sigSeed"]) for k in lade("schluessel.json")["konten"]}
    gebaut = 0
    for f in lade("nachricht.json")["gueltig"]:
        kopf = pk.lese_kopf(v(f["kopf"]))
        if f["sigPub"] not in seeds or kopf.laeuft_ab or kopf.art != pk.ART_INHALT:
            continue
        n = pk.versiegeln(kopf.unterhaltung, kopf.epoche, kopf.absender, kopf.geraet, kopf.zaehler, kopf.gesendet,
                          f["inhalt"], v(f["K"]), seeds[f["sigPub"]], nachricht=kopf.nachricht, nonce=kopf.nonce)
        assert (b64(n.kopf), b64(n.geheim), b64(n.sig)) == (f["kopf"], f["geheim"], f["sig"]), f["name"]
        gebaut += 1
    assert gebaut >= 2
