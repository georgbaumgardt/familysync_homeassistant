"""Stufe H5 (docs/HOME-ASSISTANT.md 12.1): Termine heute und morgen (L2), Essen heute und diese
Woche (L4), Auswahl und Knopf „In den Topf“ (L3), Wunsch von einer Person (L11), Antworten in Ping
als Ereignis (L6), Vertraute in den Optionen gekennzeichnet (L9), Grenze für Ping gespeichert und
einstellbar (L10)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from custom_components.family_sync import heute
from custom_components.family_sync.const import DOMAIN
from custom_components.family_sync.ping_dienst import PingDienst, PingFehler

from .conftest import SPACE, FakeServer, fehlt
from .ping_fake import FAMILIE, HAUS, Mensch, PingServer, SpeicherImSpeicher
from .test_gerichte import an, mit_ping, topf, vorschlagen  # noqa: F401 - Fixtures
from .test_integration import einrichten

BERLIN = ZoneInfo("Europe/Berlin")
KAL = [
    {"space": SPACE, "id": "k1", "name": "Familie", "color": "blau"},
    {"space": SPACE, "id": "k2", "name": "Arbeit", "color": "grau"},
    {"space": SPACE, "id": "k3", "name": "Essen", "role": "meals"},
]


def t(kal: str, titel: str, von: str = "", bis: str = "", start: str = "", ende: str = "", **mehr) -> dict:
    ganz = bool(start)
    return {"kalender": f"{SPACE}/{kal}", "id": titel, "occurrence": "", "title": titel, "allDay": ganz,
            "start": start, "end": ende, "from": von, "to": bis, "place": "Geheimort", "notes": "Geheimnotiz",
            "status": "confirmed", **mehr}


# Regeln ohne Home Assistant


def test_termine_eines_tages():
    termine = [
        t("k1", "Cello", "2026-12-10T16:15:00+01:00", "2026-12-10T17:00:00+01:00"),
        t("k1", "Markt", start="2026-12-09", ende="2026-12-12"),
        t("k1", "Nacht", "2026-12-09T23:00:00+01:00", "2026-12-10T01:00:00+01:00"),
        t("k2", "Besprechung", "2026-12-10T09:00:00+01:00", "2026-12-10T10:00:00+01:00"),
        t("k3", "Pizza", start="2026-12-10", ende="2026-12-11"),
        t("k1", "Morgen", "2026-12-11T08:00:00+01:00", "2026-12-11T09:00:00+01:00", status="tentative"),
    ]
    tag = date(2026, 12, 10)
    alle = heute.termine_am(termine, KAL, tag, BERLIN, None)
    assert [z["titel"] for z in alle] == ["Markt", "Nacht", "Besprechung", "Cello"]
    assert alle[0] == {"zeit": "", "ganztaegig": True, "titel": "Markt", "kalender": "Familie", "farbe": "#2B62B8"}
    assert alle[1]["ganztaegig"] and alle[1]["zeit"] == ""  # läuft seit gestern
    assert alle[3]["zeit"] == "16:15"
    # Nie Notiz oder Ort.
    assert "Geheim" not in repr(alle)
    # Nur gewählte Kalender, „Essen“ nie, auch wenn gewählt.
    nur = heute.termine_am(termine, KAL, tag, BERLIN, [f"{SPACE}/k1", f"{SPACE}/k3"])
    assert [z["titel"] for z in nur] == ["Markt", "Nacht", "Cello"]
    morgen = heute.termine_am(termine, KAL, tag + timedelta(days=1), BERLIN, None)
    assert [z["titel"] for z in morgen] == ["Markt", "Morgen (vorläufig)"]


def test_essen_und_woche():
    termine = [
        t("k3", "Pizza", start="2026-12-10", ende="2026-12-11"),
        t("k3", "Salat", start="2026-12-10", ende="2026-12-11"),
        {**t("k3", "Pizza", start="2026-12-10", ende="2026-12-11"), "id": "doppelt"},
        t("k3", "Suppe", start="2026-12-07", ende="2026-12-08"),
        t("k1", "Kein Essen", start="2026-12-10", ende="2026-12-11"),
    ]
    assert heute.essen_am(termine, KAL, date(2026, 12, 10), BERLIN) == ["Pizza", "Salat"]
    w = heute.woche(termine, KAL, date(2026, 12, 10), BERLIN)
    assert list(w) == [f"2026-12-{d:02d}" for d in range(7, 14)]
    assert w["2026-12-07"] == ["Suppe"] and w["2026-12-10"] == ["Pizza", "Salat"] and w["2026-12-13"] == []


def test_topf():
    eintraege = {
        "a": {"week": "2026-12-07", "title": "Lasagne", "by": "anna", "likes": 1},
        "b": {"week": "2026-12-07", "title": "Chili", "by": "haus1", "likes": 3},
        "c": {"week": "2026-12-07", "title": "Geplant", "day": "2026-12-08"},
        "d": {"week": "2026-12-14", "title": "Andere Woche"},
        "e": {"week": "2026-12-07", "title": "Weg", "deleted": True},
    }
    assert heute.topf(eintraege, date(2026, 12, 7), {"anna": "Anna", "haus1": "Zuhause"}) == [
        {"titel": "Chili", "von": "Zuhause", "likes": 3},
        {"titel": "Lasagne", "von": "Anna", "likes": 1},
    ]


# Sensoren


def eid(hass: HomeAssistant, plattform: str, entry, schluessel: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(plattform, DOMAIN, f"{entry.unique_id}|{schluessel}")


async def test_sensoren_termine_und_essen(hass: HomeAssistant, server: FakeServer, entry, freezer) -> None:
    freezer.move_to("2026-12-10 06:00:00+01:00")
    await hass.config.async_set_time_zone("Europe/Berlin")
    server.kalender = list(KAL)
    server.termine = [
        t("k1", "Cello", "2026-12-10T16:15:00+01:00", "2026-12-10T17:00:00+01:00"),
        t("k2", "Besprechung", "2026-12-10T09:00:00+01:00", "2026-12-10T10:00:00+01:00"),
        t("k1", "Klavier", "2026-12-11T15:45:00+01:00", "2026-12-11T16:30:00+01:00"),
        t("k3", "Pizza", start="2026-12-10", ende="2026-12-11"),
        t("k3", "Suppe", start="2026-12-08", ende="2026-12-09"),
    ]
    server.change("mealpot", "topf-1", "week", "2026-12-07")
    server.change("mealpot", "topf-1", "title", "Lasagne")
    server.change("mealpot", "topf-1", "by", "anna")
    await einrichten(hass, entry)

    s = hass.states.get(eid(hass, "sensor", entry, "termine_heute"))
    assert s.state == "2"
    assert [z["titel"] for z in s.attributes["termine"]] == ["Besprechung", "Cello"]
    assert s.attributes["datum"] == "2026-12-10"
    assert hass.states.get(eid(hass, "sensor", entry, "termine_morgen")).state == "1"
    assert hass.states.get(eid(hass, "sensor", entry, "essen_heute")).state == "Pizza"
    w = hass.states.get(eid(hass, "sensor", entry, "essen_woche"))
    assert w.state == "2"
    assert w.attributes["tage"]["2026-12-08"] == ["Suppe"]
    assert w.attributes["topf"] == [{"titel": "Lasagne", "von": "Anna", "likes": 0}]

    # Arbeit abwählen in den Optionen.
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU and "termine" in r["menu_options"]
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "termine"})
    werte = [o["value"] for o in r["data_schema"].schema["kalender"].config["options"]]
    assert werte == [f"{SPACE}/k1", f"{SPACE}/k2"]  # „Essen“ steht nicht zur Wahl
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"kalender": [f"{SPACE}/k1"]})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    s = hass.states.get(eid(hass, "sensor", entry, "termine_heute"))
    assert [z["titel"] for z in s.attributes["termine"]] == ["Cello"]


async def test_ohne_essen_keine_sensoren_fuer_essen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    assert eid(hass, "sensor", entry, "essen_heute") is None
    assert eid(hass, "sensor", entry, "termine_heute") is not None


# Auswahl und Knopf


async def test_in_den_topf_mit_wunsch_von(hass: HomeAssistant, an: FakeServer, entry) -> None:  # noqa: F811
    await einrichten(hass, entry)
    gericht = eid(hass, "select", entry, "auswahl_gericht")
    von = eid(hass, "select", entry, "auswahl_wunsch_von")
    knopf = eid(hass, "button", entry, "in_den_topf")
    s = hass.states.get(gericht)
    assert s.attributes["options"] == ["Chili", "Lasagne", "Suppe"]  # Lieblingsgericht zuerst
    assert s.state == "unknown"
    assert hass.states.get(von).attributes["options"] == ["Zuhause", "Anna", "Ben"]
    assert hass.states.get(von).state == "Zuhause"

    with fehlt("kein_gericht", ServiceValidationError):
        await hass.services.async_call("button", "press", {"entity_id": knopf}, blocking=True)

    await hass.services.async_call("select", "select_option", {"entity_id": gericht, "option": "Lasagne"}, blocking=True)
    await hass.services.async_call("select", "select_option", {"entity_id": von, "option": "Anna"}, blocking=True)
    await hass.services.async_call("button", "press", {"entity_id": knopf}, blocking=True)
    eintrag = next(iter(topf(an).values()))
    assert eintrag["title"] == "Lasagne" and eintrag["by"] == "anna" and eintrag["week"] == "2026-12-07"
    # Danach ist beides zurückgesetzt.
    assert hass.states.get(gericht).state == "unknown"
    assert hass.states.get(von).state == "Zuhause"


async def test_wunsch_von_nur_familie(hass: HomeAssistant, an: FakeServer, entry) -> None:  # noqa: F811
    an.personen_extra = [{"user": "vera", "display": "Vera"}]
    await einrichten(hass, entry)
    assert "Vera" not in hass.states.get(eid(hass, "select", entry, "auswahl_wunsch_von")).attributes["options"]
    with fehlt("wunsch_nicht_familie", ServiceValidationError, name="Vera"):
        await vorschlagen(hass, gericht="Chili", von="Vera")
    await vorschlagen(hass, gericht="Chili", von="Ben")
    assert next(iter(topf(an).values()))["by"] == "ben"


# Ping


class Uhr:
    def __init__(self) -> None:
        self.t = 1_800_000_000_000

    def __call__(self) -> int:
        return self.t


async def test_grenze_gespeichert_und_einstellbar() -> None:
    s = PingServer()
    await Mensch(s, "anna").einrichten()
    sp, uhr = SpeicherImSpeicher(), Uhr()
    d = PingDienst(s.als(HAUS), sp, HAUS, FAMILIE, uhr, je_stunde=2)
    await d.start()
    await d.senden_an_person("anna", "eins")
    await d.senden_an_person("anna", "zwei")
    with pytest.raises(PingFehler) as e:
        await d.senden_an_person("anna", "drei")
    assert e.value.grund == "zuViele" and e.value.grenze == 2
    # Ein Neustart setzt nicht zurück.
    neu = PingDienst(s.als(HAUS), sp, HAUS, FAMILIE, uhr, je_stunde=2)
    await neu.start()
    with pytest.raises(PingFehler):
        await neu.senden_an_person("anna", "drei")
    # Nach einer Stunde geht es wieder.
    uhr.t += 3600 * 1000 + 1
    await neu.senden_an_person("anna", "drei")


async def antworten_ein(hass: HomeAssistant, entry, wie: str) -> None:
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "antworten"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"ping_antworten": wie})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_antwort_als_ereignis(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:  # noqa: F811
    anna, _ = mit_ping
    ereignisse = []
    # Als callback in der Ereignisschleife: Ein einfacher Zuhörer liefe im Thread-Pool, ohne feste Reihenfolge.
    hass.bus.async_listen("family_sync_ping_antwort", callback(lambda e: ereignisse.append(e.data)))
    await einrichten(hass, entry)
    await hass.services.async_call(DOMAIN, "send_ping", {"to": "anna", "message": "Essen ist fertig"}, blocking=True)
    dienst = entry.runtime_data.ping.dienst
    conv = dienst.kennung_zu_zweit("anna")
    jetzt = dienst.uhr()
    # Vorgabe aus: nichts.
    await anna.schreiben(conv, {"t": "text", "text": "ohne Option"}, gesendet=jetzt)
    await entry.runtime_data.ping.pflegen()
    await hass.async_block_till_done()
    assert ereignisse == []

    await antworten_ein(hass, entry, "zu_zweit")
    dienst = entry.runtime_data.ping.dienst
    await anna.schreiben(conv, {"t": "text", "text": "zu alt"}, gesendet=jetzt - 3600 * 1000 - 1)
    await anna.schreiben(conv, {"t": "text", "text": "Komme gleich"}, gesendet=jetzt + 1)
    await anna.schreiben(conv, {"t": "antwort", "text": "Ja", "auf": "eA==", "auszug": "Essen ist fertig"}, gesendet=jetzt + 2)
    await anna.schreiben(conv, {"t": "gelesen", "bis": 1, "seq": 1}, gesendet=jetzt + 3)
    await entry.runtime_data.ping.pflegen()
    await hass.async_block_till_done()
    assert [e["text"] for e in ereignisse] == ["Komme gleich", "Ja"]
    e = ereignisse[0]
    assert e["konto"] == "anna" and e["name"] == "Anna" and e["gruppe"] is None
    assert e["config_entry_id"] == entry.entry_id
    assert "auszug" not in e
    assert datetime.fromisoformat(e["gesendet"]) == datetime.fromtimestamp((jetzt + 1) / 1000, UTC)
    # Einmal: der nächste Abgleich meldet nichts mehr.
    await entry.runtime_data.ping.pflegen()
    await hass.async_block_till_done()
    assert len(ereignisse) == 2


def test_verschwindende_nie() -> None:
    import dataclasses

    from custom_components.family_sync import ping_kern as pk

    d = PingDienst(None, SpeicherImSpeicher(), HAUS, FAMILIE, Uhr())
    d.d = {"gruppen": {}}
    d.melden = "alle"
    gemeldet = []
    d.bei_text = gemeldet.append
    kopf = pk.Kopf(b"\0" * 16, 0, "anna", b"\0" * 16, 1, b"\0" * 16, d.uhr(), 0, pk.ART_INHALT, pk.NULL16, b"\0" * 12)
    d._melden("c", dataclasses.replace(kopf, laeuft_ab=d.uhr() + 60_000), {"t": "text", "text": "weg"})
    d._melden("c", dataclasses.replace(kopf, absender=HAUS), {"t": "text", "text": "eigen"})
    d._melden("c", dataclasses.replace(kopf, gesendet=2**53), {"t": "text", "text": "Zukunft"})
    assert gemeldet == []
    d._melden("c", kopf, {"t": "text", "text": "da"})
    assert [g["text"] for g in gemeldet] == ["da"]


async def test_vertraute_in_den_optionen(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:  # noqa: F811
    an.ping.familie_mitglieder.add("vera")
    await Mensch(an.ping, "vera").einrichten()
    an.personen_extra = [{"user": "vera", "display": "Vera"}]
    hass.config.language = "de"
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "neu"})
    labels = {o["value"]: o["label"] for o in r["data_schema"].schema["personen"].config["options"]}
    assert labels == {"anna": "Anna", "ben": "Ben", "vera": "Vera (vertraute Person)"}


async def test_grenze_in_den_optionen(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:  # noqa: F811
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "grenze"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"ping_je_stunde": 3})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.ping.dienst.je_stunde == 3


async def test_antwort_in_gruppe_und_optionen_bleiben(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:  # noqa: F811
    from .test_send_ping import gruppe_anlegen

    anna, _ = mit_ping
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "grenze"})
    await hass.config_entries.options.async_configure(r["flow_id"], {"ping_je_stunde": 5})
    await hass.async_block_till_done()
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "termine"})
    await hass.config_entries.options.async_configure(r["flow_id"], {"kalender": []})
    await hass.async_block_till_done()
    schluessel = await gruppe_anlegen(hass, entry, "Eltern", ["anna", "ben"])
    await antworten_ein(hass, entry, "alle")
    # Eine neue Gruppe lässt Grenze und Kalender, wie sie waren.
    assert entry.options["ping_je_stunde"] == 5 and entry.options["termin_kalender"] == []
    assert entry.runtime_data.ping.dienst.je_stunde == 5

    ereignisse = []
    # Als callback in der Ereignisschleife: Ein einfacher Zuhörer liefe im Thread-Pool, ohne feste Reihenfolge.
    hass.bus.async_listen("family_sync_ping_antwort", callback(lambda e: ereignisse.append(e.data)))
    await hass.services.async_call(DOMAIN, "send_ping", {"to": "Eltern", "message": "Wer holt Brot?"}, blocking=True)
    dienst = entry.runtime_data.ping.dienst
    conv = dienst.d["gruppen"][schluessel]
    await anna.schreiben(conv, {"t": "text", "text": "Ich"}, gesendet=dienst.uhr())
    await entry.runtime_data.ping.pflegen()
    await hass.async_block_till_done()
    assert [(e["name"], e["text"], e["gruppe"]) for e in ereignisse] == [("Anna", "Ich", "Eltern")]


async def test_zu_viele_nennt_die_grenze(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:  # noqa: F811
    await einrichten(hass, entry)
    entry.runtime_data.ping.dienst.je_stunde = 1
    await hass.services.async_call(DOMAIN, "send_ping", {"to": "anna", "message": "eins"}, blocking=True)
    with fehlt("ping_zu_viele", grenze="1"):
        await hass.services.async_call(DOMAIN, "send_ping", {"to": "anna", "message": "zwei"}, blocking=True)


async def test_nur_zu_zweit_meldet_keine_gruppe(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:  # noqa: F811
    from .test_send_ping import gruppe_anlegen

    anna, _ = mit_ping
    await einrichten(hass, entry)
    schluessel = await gruppe_anlegen(hass, entry, "Eltern", ["anna", "ben"])
    await antworten_ein(hass, entry, "zu_zweit")
    ereignisse = []
    # Als callback in der Ereignisschleife: Ein einfacher Zuhörer liefe im Thread-Pool, ohne feste Reihenfolge.
    hass.bus.async_listen("family_sync_ping_antwort", callback(lambda e: ereignisse.append(e.data)))
    await hass.services.async_call(DOMAIN, "send_ping", {"to": "Eltern", "message": "Wer holt Brot?"}, blocking=True)
    dienst = entry.runtime_data.ping.dienst
    await anna.schreiben(dienst.d["gruppen"][schluessel], {"t": "text", "text": "Ich"}, gesendet=dienst.uhr())
    await entry.runtime_data.ping.pflegen()
    await hass.async_block_till_done()
    assert ereignisse == []


async def test_gleicher_name_zweimal(hass: HomeAssistant, an: FakeServer, entry) -> None:  # noqa: F811
    an.personen_extra = [{"user": "anna2", "display": "Anna"}]
    await einrichten(hass, entry)
    with fehlt("person_mehrmals", ServiceValidationError, name="Anna"):
        await vorschlagen(hass, gericht="Chili", von="Anna")


async def test_auswahl_verfaellt(hass: HomeAssistant, an: FakeServer, entry, freezer) -> None:  # noqa: F811
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    await einrichten(hass, entry)
    von = eid(hass, "select", entry, "auswahl_wunsch_von")
    await hass.services.async_call("select", "select_option", {"entity_id": von, "option": "Anna"}, blocking=True)
    assert hass.states.get(von).state == "Anna"
    freezer.tick(timedelta(minutes=6))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(von).state == "Zuhause"


async def test_tageswechsel_und_topf_naechste(hass: HomeAssistant, server: FakeServer, entry, freezer) -> None:
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    freezer.move_to("2026-12-10 23:59:00+01:00")
    await hass.config.async_set_time_zone("Europe/Berlin")
    server.kalender = list(KAL)
    server.termine = [t("k3", "Pizza", start="2026-12-10", ende="2026-12-11"), t("k3", "Suppe", start="2026-12-11", ende="2026-12-12")]
    server.change("mealpot", "topf-2", "week", "2026-12-14")
    server.change("mealpot", "topf-2", "title", "Chili")
    server.change("mealpot", "topf-2", "by", "haus1")
    await einrichten(hass, entry)
    essen = eid(hass, "sensor", entry, "essen_heute")
    assert hass.states.get(essen).state == "Pizza"
    assert hass.states.get(eid(hass, "sensor", entry, "essen_woche")).attributes["topf_naechste"] == [
        {"titel": "Chili", "von": "Zuhause", "likes": 0}
    ]
    freezer.move_to("2026-12-11 00:00:02+01:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(essen).state == "Suppe"
