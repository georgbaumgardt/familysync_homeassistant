"""Der Ping-Dienst des Hauskontos gegen einen Server, der prüft wie der echte, und Menschen, die
mit dem Kern lesen (ping/docs/PING-PROTOKOLL.md Abschnitt 12). Ohne Home Assistant."""

from __future__ import annotations

import base64

import pytest

from custom_components.family_sync import ping_kern as pk
from custom_components.family_sync.api import NichtErreichbar
from custom_components.family_sync.ping_dienst import JE_STUNDE, TAG_MS, PingDienst, PingFehler

from .ping_fake import FAMILIE, HAUS, Mensch, PingServer, SpeicherImSpeicher


class Uhr:
    def __init__(self) -> None:
        self.t = 1_800_000_000_000

    def __call__(self) -> int:
        return self.t


async def dienst(server: PingServer, speicher: SpeicherImSpeicher | None = None, uhr: Uhr | None = None) -> PingDienst:
    d = PingDienst(server.als(HAUS), speicher or SpeicherImSpeicher(), HAUS, FAMILIE, uhr or Uhr())
    await d.start()
    return d


@pytest.fixture
async def welt():
    s = PingServer()
    anna, ben = Mensch(s, "anna"), Mensch(s, "ben")
    await anna.einrichten()
    await ben.einrichten()
    return s, anna, ben


def texte(m: Mensch, conv: str) -> list[str]:
    return [x["text"] for x in m.lesen(conv) if x["t"] == "text"]


async def test_einrichten_und_an_eine_person(welt) -> None:
    s, anna, _ = welt
    d = await dienst(s)
    assert d.bereit and d.generation == 0
    assert len(s.karten[HAUS]) == 1
    await d.senden_an_person("anna", "Die Waschmaschine ist fertig.")
    conv = pk.kennung_zu_zweit(FAMILIE, HAUS, "anna").hex()
    assert texte(anna, conv) == ["Die Waschmaschine ist fertig."]
    # Zweite Nachricht in dieselbe Unterhaltung, Zähler steigt.
    await d.senden_an_person("anna", "Und der Trockner.")
    assert texte(anna, conv)[-1] == "Und der Trockner."
    assert list(s.convs) == [conv]


async def test_ohne_ping_aus(welt) -> None:
    s, _, _ = welt
    s.ping_an = False
    d = await dienst(s)
    assert d.zustand == "aus"
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("anna", "x")
    assert e.value.grund == "aus"


async def test_person_ohne_ping(welt) -> None:
    s, _, _ = welt
    d = await dienst(s)
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("carla", "x")
    assert (e.value.grund, e.value.konto) == ("karteFehlt", "carla")


async def test_neue_einrichtung_ist_neuanfang_mit_neuer_unterhaltung(welt) -> None:
    s, anna, _ = welt
    alt = await dienst(s)
    await alt.senden_an_person("anna", "vorher")
    neu = await dienst(s)  # leerer Speicher: neue Einrichtung
    assert neu.generation == 1 and len(s.karten[HAUS]) == 2
    await neu.senden_an_person("anna", "nachher")
    c0 = pk.kennung_zu_zweit(FAMILIE, HAUS, "anna").hex()
    c1 = pk.kennung_zu_zweit(FAMILIE, HAUS, "anna", 1).hex()
    assert c0 != c1
    assert texte(anna, c0) == ["vorher"] and texte(anna, c1) == ["nachher"]
    # Die alte Einrichtung macht keinen eigenen Neuanfang, sie hört auf zu senden.
    await alt.eigene_karte_pruefen()
    assert alt.zustand == "abgeloest"
    with pytest.raises(PingFehler) as e:
        await alt.senden_an_person("anna", "x")
    assert e.value.grund == "abgeloest"
    assert len(s.karten[HAUS]) == 2


async def test_zurueckgespielte_sicherung_sendet_nicht(welt) -> None:
    s, _, _ = welt
    sp = SpeicherImSpeicher()
    await dienst(s, sp)
    sicherung = await sp.laden()
    await dienst(s)  # eine zweite Einrichtung macht einen Neuanfang
    zurueck = SpeicherImSpeicher()
    zurueck.daten = sicherung
    d = await dienst(s, zurueck)
    assert d.zustand == "abgeloest"
    assert len(s.karten[HAUS]) == 2


async def test_karte_nach_absturz_noch_einmal_ablegen(welt) -> None:
    s, anna, _ = welt
    sp = SpeicherImSpeicher()
    s.netz_weg = 1  # GET card klappt nicht
    with pytest.raises(NichtErreichbar):
        await dienst(s, sp)
    assert sp.daten is None  # vor dem Lesen der Karten wird nichts angelegt
    # Gespeichert, aber PUT verloren:
    d = PingDienst(s.als(HAUS), sp, HAUS, FAMILIE, Uhr())
    orig = d.api.ping_karte_ablegen

    async def weg(body):
        raise NichtErreichbar("weg")

    d.api.ping_karte_ablegen = weg
    with pytest.raises(NichtErreichbar):
        await d.start()
    assert sp.daten and sp.daten["A"] and HAUS not in s.karten
    d.api.ping_karte_ablegen = orig
    d2 = await dienst(s, sp)
    assert d2.bereit and len(s.karten[HAUS]) == 1
    assert d2.d["A"] == sp.daten["A"]
    await d2.senden_an_person("anna", "da")
    assert texte(anna, d2.kennung_zu_zweit("anna")) == ["da"]


async def test_erster_kontakt_nimmt_neueste_karte(welt) -> None:
    s, _, _ = welt
    # Anna hat vor der Einrichtung von Home Assistant einen Neuanfang gemacht.
    anna2 = Mensch(s, "anna")
    await anna2.einrichten(neuanfang=True)
    d = await dienst(s)
    await d.senden_an_person("anna", "hallo")
    assert d.geaenderte() == []
    assert texte(anna2, d.kennung_zu_zweit("anna")) == ["hallo"]


async def test_geaenderter_schluessel_wartet_auf_bestaetigung(welt) -> None:
    s, anna, _ = welt
    d = await dienst(s)
    await d.senden_an_person("anna", "eins")
    anna2 = Mensch(s, "anna")
    await anna2.einrichten(neuanfang=True)
    await d.karten_abgleichen()
    assert d.geaenderte() == ["anna"]
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("anna", "zwei")
    assert (e.value.grund, e.value.konto) == ("karteGeaendert", "anna")
    conv = d.kennung_zu_zweit("anna")
    assert len(s.convs[conv].epochen) == 1 and len(s.convs[conv].msgs) == 1
    await d.geaendert_annehmen("anna")
    await d.senden_an_person("anna", "drei")
    assert len(s.convs[conv].epochen) == 2  # neue Epoche mit der neuen Karte
    assert texte(anna2, conv) == ["drei"]
    assert texte(anna, conv) == ["eins"]


async def test_verbundene_neue_karte_ohne_rueckfrage(welt) -> None:
    s, anna, _ = welt
    d = await dienst(s)
    await d.senden_an_person("anna", "eins")
    neu = pk.konto_aus(pk.zufall(32))
    alt = s.karten["anna"][-1]
    karte = pk.karte_bytes(pk.Karte("anna", 1, neu.sig_pub, neu.dh_pub, 2, pk.fingerabdruck(base64.b64decode(alt["karte"]))))
    body = {"karte": base64.b64encode(karte).decode(), "sig": base64.b64encode(pk.ed25519_sign(neu.sig_seed, karte)).decode(),
            "vorSig": base64.b64encode(pk.ed25519_sign(anna.k.sig_seed, karte)).decode(), "tresor": "eA==", "ahnen": "eA=="}
    await anna.api.ping_karte_ablegen(body)
    anna_neu = Mensch(s, "anna", neu.A)
    d._karten_geholt = float("-inf")  # eine Minute später
    await d.senden_an_person("anna", "zwei")
    assert d.geaenderte() == []
    assert texte(anna_neu, d.kennung_zu_zweit("anna")) == ["zwei"]


async def test_gruppe_anlegen_und_verlassen(welt) -> None:
    s, anna, ben = welt
    d = await dienst(s)
    await d.gruppe_setzen("eltern", "Zuhause: Eltern", ["anna", "ben"])
    conv = d.d["gruppen"]["eltern"]
    assert d.gruppe_mitglieder("eltern") == ["anna", "ben"]
    await d.senden_an_gruppe("eltern", "Die Haustür ist offen.")
    inhalt = ben.lesen(conv)
    assert inhalt[0] == {"von": HAUS, "epoche": 0, "t": "gruppe", "name": "Zuhause: Eltern", "familie": False}
    assert texte(anna, conv) == ["Die Haustür ist offen."]
    await ben.schreiben(conv, {"t": "verlassen"})
    await d.abgleichen()
    assert d.gruppe_mitglieder("eltern") == ["anna"]
    assert len(s.convs[conv].epochen) == 2
    await d.senden_an_gruppe("eltern", "Danke.")
    assert texte(anna, conv)[-1] == "Danke."
    # Der Admin wählt Ben wieder: eine neue Epoche mit ihm.
    await d.gruppe_setzen("eltern", "Zuhause: Eltern", ["anna", "ben"])
    assert d.gruppe_mitglieder("eltern") == ["anna", "ben"]
    # Umbenennen schickt eine Nachricht gruppe.
    await d.gruppe_setzen("eltern", "Eltern", ["anna", "ben"])
    assert [x["name"] for x in anna.lesen(conv) if x["t"] == "gruppe"][-1] == "Eltern"


async def test_wer_die_familie_verlaesst_faellt_heraus(welt) -> None:
    s, anna, _ = welt
    d = await dienst(s)
    await d.gruppe_setzen("alle", "Alle", ["anna", "ben"])
    s.familie_mitglieder.discard("ben")
    await d.senden_an_gruppe("alle", "ohne Ben")
    conv = d.d["gruppen"]["alle"]
    assert d.gruppe_mitglieder("alle") == ["anna"]
    assert texte(anna, conv) == ["ohne Ben"]


async def test_verlorene_antwort_sendet_dieselben_bytes(welt, monkeypatch) -> None:
    s, anna, _ = welt
    monkeypatch.setattr("asyncio.sleep", _sofort)
    d = await dienst(s)
    s.angenommen_ohne_antwort = 1
    await d.senden_an_person("anna", "einmal")
    assert texte(anna, d.kennung_zu_zweit("anna")) == ["einmal"]


async def test_zaehler_nach_verlorenem_stand(welt) -> None:
    s, anna, _ = welt
    sp = SpeicherImSpeicher()
    d = await dienst(s, sp)
    await d.senden_an_person("anna", "eins")
    await d.senden_an_person("anna", "zwei")
    # Ein älterer Stand des Speichers mit kleinerem Zähler.
    conv = d.kennung_zu_zweit("anna")
    sp.daten["unterh"][conv]["zaehler"] = 1
    d2 = await dienst(s, sp)
    await d2.senden_an_person("anna", "drei")
    assert texte(anna, conv) == ["eins", "zwei", "drei"]


async def test_neue_epoche_nach_30_tagen(welt) -> None:
    s, anna, _ = welt
    uhr = Uhr()
    d = await dienst(s, uhr=uhr)
    await d.senden_an_person("anna", "eins")
    uhr.t += 31 * TAG_MS
    await d.senden_an_person("anna", "zwei")
    conv = d.kennung_zu_zweit("anna")
    assert len(s.convs[conv].epochen) == 2
    assert texte(anna, conv) == ["eins", "zwei"]


async def test_epoche_eines_menschen_wird_uebernommen(welt) -> None:
    s, anna, _ = welt
    d = await dienst(s)
    await d.senden_an_person("anna", "eins")
    conv = d.kennung_zu_zweit("anna")
    # Anna legt eine neue Epoche an (etwa nach 30 Tagen auf ihrem Gerät).
    c = s.convs[conv]
    voriges = c.epochen[-1]["blatt"]
    haus_fa = pk.lese_blatt(voriges).fingerabdruck_von(HAUS)
    haus_karte = next(x for x in s.karten[HAUS] if pk.fingerabdruck(base64.b64decode(x["karte"])) == haus_fa)
    e = pk.epoche_anlegen(bytes.fromhex(conv), 1, pk.sha256(voriges), "anna", anna.fa(), anna.k.sig_seed, 1_800_000_000_000, [
        pk.Empfaenger("anna", anna.fa(), anna.k.dh_pub),
        pk.Empfaenger(HAUS, haus_fa, pk.lese_karte(base64.b64decode(haus_karte["karte"])).dh_pub),
    ])
    await anna.api.ping_epoche(conv, {"blatt": base64.b64encode(e.bytes).decode(), "sig": base64.b64encode(e.sig).decode(),
                                      "briefe": [{"konto": k, "enc": base64.b64encode(x).decode(), "ct": base64.b64encode(y).decode()} for k, x, y in e.briefe]})
    await d.senden_an_person("anna", "zwei")
    assert [x["epoche"] for x in anna.lesen(conv)] == [0, 1]


async def test_hoechstens_30_je_stunde(welt) -> None:
    s, _, _ = welt
    d = await dienst(s)
    for i in range(JE_STUNDE):
        await d.senden_an_person("anna", str(i))
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("anna", "zu viel")
    assert e.value.grund == "zuViele"
    await d.senden_an_person("ben", "ben geht noch")


async def test_kein_klartext_im_speicher(welt) -> None:
    s, anna, _ = welt
    sp = SpeicherImSpeicher()
    d = await dienst(s, sp)
    await d.senden_an_person("anna", "geheim123")
    conv = d.kennung_zu_zweit("anna")
    await anna.schreiben(conv, {"t": "text", "text": "antwort456"})
    await d.abgleichen()
    roh = repr(sp.daten)
    assert "geheim123" not in roh and "antwort456" not in roh
    assert sp.daten["unterh"][conv]["seq"] == 2


async def test_fremde_unterhaltungen_uebergeht_es(welt) -> None:
    s, anna, _ = welt
    alt = await dienst(s)
    await alt.senden_an_person("anna", "vorher")
    neu = await dienst(s)
    await anna.schreiben(alt.kennung_zu_zweit("anna"), {"t": "text", "text": "an die alte"})
    await neu.abgleichen()
    assert list(neu.d["unterh"]) == []


async def _sofort(_s) -> None:
    return None


async def test_alter_server_ohne_ping_fuer_das_haus(welt) -> None:
    s, anna, _ = welt
    s.haus_verboten = True
    d = await dienst(s)
    assert d.zustand == "aus" and HAUS not in s.karten


async def test_person_hat_die_familie_verlassen(welt) -> None:
    s, _, _ = welt
    d = await dienst(s)
    await d.senden_an_person("ben", "eins")
    s.familie_mitglieder.discard("ben")
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("ben", "zwei")
    assert (e.value.grund, e.value.konto) == ("weg", "ben")
    assert len(s.convs[d.kennung_zu_zweit("ben")].epochen) == 1


async def test_karten_einer_unterhaltung_als_erster_kontakt(welt) -> None:
    """Kommt eine Person nur über die Karten einer Unterhaltung, gilt auch dort ihre neueste Karte."""
    s, anna, _ = welt
    d = await dienst(s)
    await d.senden_an_person("anna", "eins")
    anna2 = Mensch(s, "anna")
    await anna2.einrichten(neuanfang=True)
    for fa in [fa for fa, c in d.d["karten"].items() if c["konto"] == "anna"]:
        del d.d["karten"][fa]  # als kennte Home Assistant Anna noch nicht
    d.d["kette"][d.kennung_zu_zweit("anna")] = []
    await d.epochen_abgleichen(d.kennung_zu_zweit("anna"))
    assert d.geaenderte() == []


async def test_wiederholte_antwort_loest_nur_einmal_aus(welt) -> None:
    """Der Server legt dieselbe Nachricht noch einmal vor: Eine Automation liefe sonst zweimal
    (Ping-Protokoll Abschnitt 7, „Empfangen“)."""
    s, anna, _ = welt
    uhr = Uhr()
    d = await dienst(s, uhr=uhr)
    gemeldet: list[str] = []
    d.bei_text, d.melden = (lambda e: gemeldet.append(e["text"])), "alle"
    await d.senden_an_person("anna", "Soll ich aufmachen?")
    conv = pk.kennung_zu_zweit(FAMILIE, HAUS, "anna").hex()
    await anna.schreiben(conv, {"t": "text", "text": "Ja, mach auf"}, gesendet=uhr.t)
    await d.abgleichen()
    s.seq += 1
    s.convs[conv].msgs.append({**s.convs[conv].msgs[-1], "seq": s.seq})
    await d.abgleichen()
    assert gemeldet == ["Ja, mach auf"]
    await anna.schreiben(conv, {"t": "text", "text": "Danke"}, gesendet=uhr.t)
    await d.abgleichen()
    assert gemeldet == ["Ja, mach auf", "Danke"]


async def test_untergeschobene_eigene_karte_gilt_nicht(welt) -> None:
    """Eine Karte mit höherer Generation für Zuhause, die nur der Server nennt, nimmt es nicht an
    (Ping-Protokoll Abschnitt 3, „Eigene Karten“)."""
    s, _, _ = welt
    sp = SpeicherImSpeicher()
    await dienst(s, sp)
    karte, sig = pk.karte_erstellen(pk.konto_aus(pk.zufall(32)), HAUS, 5, 1, neuanfang=True)
    s.karten[HAUS].append({"karte": base64.b64encode(karte).decode(), "sig": base64.b64encode(sig).decode(), "vorSig": None})
    d = await dienst(s, sp)
    assert d.zustand == "abgeloest"
    assert d._karte_von(pk.fingerabdruck(karte)) is None


async def test_zu_zweit_nur_mit_dieser_person(welt) -> None:
    """Steht in der Unterhaltung zu zweit noch jemand anderes, sendet Zuhause nichts hinein
    (Ping-Protokoll Abschnitt 6, „Zu zweit“)."""
    s, _, _ = welt
    d = await dienst(s)
    await d.senden_an_person("anna", "nur für Anna")
    conv = pk.kennung_zu_zweit(FAMILIE, HAUS, "anna").hex()
    await d._neue_epoche(conv, ["anna", "ben"])
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("anna", "geheim")
    assert e.value.grund == "fremd"
