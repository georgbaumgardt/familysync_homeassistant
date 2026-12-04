"""Familiengerichte in Home Assistant (docs/GERICHTE.md 3.7): Regeln gegen die Vektoren, Sensor,
Aktion `gericht_vorschlagen` mit Topf und Karte in Ping, Intent für Assist."""

from __future__ import annotations

import copy
import json
import re
from datetime import date
from pathlib import Path

import pytest
from homeassistant.components import conversation
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.family_sync import gerichte
from custom_components.family_sync.const import DOMAIN

from .conftest import SPACE, FakeServer
from .ping_fake import HAUS, Mensch
from .test_integration import einrichten
from .test_ping_ha import zu_zweit

VEKTOREN = Path(__file__).parent / "vektoren"
PLAN = json.loads((VEKTOREN / "rezepte-plan.json").read_text("utf-8"))
FG = json.loads((VEKTOREN / "familiengerichte.json").read_text("utf-8"))

# Mittwoch: nächste Woche ab Montag, 7. Dezember.
HEUTE = "2026-12-02 10:00:00+01:00"


# Regeln


@pytest.mark.parametrize("fall", PLAN["naechsteWoche"], ids=lambda f: f["name"])
def test_naechste_woche(fall):
    assert gerichte.naechste_woche(date.fromisoformat(fall["heute"])).isoformat() == fall["erwartet"]


@pytest.mark.parametrize("fall", PLAN["topfKennung"], ids=lambda f: f["name"])
def test_topf_kennung(fall):
    assert gerichte.topf_kennung(fall["woche"], fall["note"]) == fall["erwartet"]


@pytest.mark.parametrize("fall", FG["karte"], ids=lambda f: f["name"])
def test_karte(fall):
    e = fall["erwartet"]
    k = gerichte.karte(fall["gericht"], "Titel", fall["woche"], fall["familienbereich"])
    assert {x: k[x] for x in ("art", "id", "essen")} == {x: e[x] for x in ("art", "id", "essen")}
    assert "gericht" not in k["essen"] and k["t"] == "verweis"
    assert gerichte.topf_kennung(fall["woche"], fall["gericht"]) == e["topf"]


def test_wochen_zur_wahl():
    assert [w.isoformat() for w in gerichte.wochen_zur_wahl(date(2026, 12, 7))] == ["2026-12-07", "2026-12-14", "2026-12-21"]
    assert [w.isoformat() for w in gerichte.wochen_zur_wahl(date(2026, 12, 2))] == ["2026-11-30", "2026-12-07", "2026-12-14"]


def test_finden():
    liste = [{"id": "a", "title": "Lasagne"}, {"id": "b", "title": "Suppe"}, {"id": "c", "title": "suppe "}]
    assert gerichte.finden(liste, "  LASAGNE")["id"] == "a"
    assert gerichte.finden(liste, "c")["id"] == "c"
    with pytest.raises(ServiceValidationError, match="mehrmals"):
        gerichte.finden(liste, "Suppe")
    with pytest.raises(ServiceValidationError, match="kein Familiengericht"):
        gerichte.finden(liste, "Pizza")


# Mit Home Assistant


@pytest.fixture
def an(server: FakeServer, freezer):
    freezer.move_to(HEUTE)
    server.me["familiengerichte"] = True
    return server


def topf(server: FakeServer) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in server.changes:
        if c["table"] == "mealpot":
            out.setdefault(c["id"], {})[c["field"]] = c["value"]
    return out


def sensor(hass: HomeAssistant, entry) -> str | None:
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.unique_id}|familiengerichte")


async def vorschlagen(hass: HomeAssistant, **daten):
    return await hass.services.async_call(DOMAIN, "gericht_vorschlagen", daten, blocking=True, return_response=True)


async def test_sensor(hass: HomeAssistant, an: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    s = hass.states.get(sensor(hass, entry))
    assert s.state == "3"
    assert s.attributes["gerichte"] == ["Chili", "Lasagne", "Suppe"]
    assert s.attributes["lieblinge"] == ["Chili"]
    assert an.fg_heute[-1] == "2026-12-02"


async def test_ohne_schalter_kein_sensor_und_keine_aktion(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    assert sensor(hass, entry) is None
    assert server.fg_heute == []
    with pytest.raises(ServiceValidationError, match="gibt es für Home Assistant nicht"):
        await vorschlagen(hass, gericht="Lasagne")


async def test_ohne_bereich_der_familie(hass: HomeAssistant, an: FakeServer, entry) -> None:
    an.fg_status = 403
    await einrichten(hass, entry)
    assert sensor(hass, entry) is None
    # Kommt der Bereich dazu, erscheint der Sensor ohne neues Laden.
    an.fg_status = 200
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(sensor(hass, entry)).state == "3"


async def test_nicht_aktiv_oder_fremder_bereich(hass: HomeAssistant, an: FakeServer, entry) -> None:
    an.fg = {**an.fg, "space": "anderer"}
    await einrichten(hass, entry)
    assert sensor(hass, entry) is None
    an.fg = {"space": SPACE, "aktiv": False, "gerichte": []}
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.familiengerichte is None


async def test_vorschlagen_in_den_topf(hass: HomeAssistant, an: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    r = await vorschlagen(hass, gericht="lasagne")
    assert r == {"gericht": "Lasagne", "woche": "2026-12-07", "neu": True}
    ident = gerichte.topf_kennung("2026-12-07", "n-lasagne")
    assert topf(an) == {ident: {"week": "2026-12-07", "note": "n-lasagne", "title": "Lasagne", "by": HAUS, "likes": 0, "deleted": False}}
    assert len(an.pushes) == 1
    assert not any(c["field"] == "day" for c in an.pushes[0])
    # Noch einmal: liegt schon im Topf, nichts Neues.
    assert (await vorschlagen(hass, gericht="n-lasagne"))["neu"] is False
    assert len(an.pushes) == 1


async def test_woche(hass: HomeAssistant, an: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    r = await vorschlagen(hass, gericht="Chili", woche="2026-12-03")
    assert r["woche"] == "2026-11-30"  # der Montag der laufenden Woche
    r = await vorschlagen(hass, gericht="Chili", woche="2026-12-20")
    assert r["woche"] == "2026-12-14"
    for w in ("2026-11-29", "2026-12-21"):
        with pytest.raises(ServiceValidationError, match="übernächste"):
            await vorschlagen(hass, gericht="Chili", woche=w)
    assert len(an.pushes) == 2


async def test_geloescht_und_unbekannt(hass: HomeAssistant, an: FakeServer, entry) -> None:
    ident = gerichte.topf_kennung("2026-12-07", "n-suppe")
    for feld, wert in (("week", "2026-12-07"), ("note", "n-suppe"), ("title", "Suppe"), ("deleted", True)):
        an.change("mealpot", ident, feld, wert)
    await einrichten(hass, entry)
    with pytest.raises(ServiceValidationError, match="entfernt"):
        await vorschlagen(hass, gericht="Suppe")
    with pytest.raises(ServiceValidationError, match="kein Familiengericht"):
        await vorschlagen(hass, gericht="Pizza")
    assert an.pushes == []


async def test_lesen_schreibt_und_sendet_nichts(hass: HomeAssistant, an: FakeServer, entry) -> None:
    an.me["einkaufStand"] = "lesen"
    await einrichten(hass, entry)
    assert hass.states.get(sensor(hass, entry)).state == "3"  # lesen zeigt die Liste
    with pytest.raises(ServiceValidationError, match="nur zum Lesen"):
        await vorschlagen(hass, gericht="Lasagne", an=["anna"])
    assert an.pushes == []


async def test_abgelehnt_vom_server(hass: HomeAssistant, an: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    an.push_fehler = [(403, {"error": "chef", "index": 0})]
    with pytest.raises(HomeAssistantError, match="Küchenchef"):
        await vorschlagen(hass, gericht="Lasagne")


async def test_jemand_war_schneller(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    """Anna legt dasselbe Gericht in den Topf, bevor Home Assistant es liest: `403 chef`. Dann
    liegt es schon im Topf, und die Karte geht trotzdem."""
    anna, _ = mit_ping
    await einrichten(hass, entry)
    ident = gerichte.topf_kennung("2026-12-07", "n-lasagne")
    for feld, wert in (("week", "2026-12-07"), ("note", "n-lasagne"), ("title", "Lasagne"), ("chef", "anna")):
        an.change("mealpot", ident, feld, wert)
    an.push_fehler = [(403, {"error": "chef", "index": 0})]
    r = await vorschlagen(hass, gericht="Lasagne", an=["anna"])
    assert r["neu"] is False
    assert [x["id"] for x in anna.lesen(zu_zweit("anna"))] == ["n-lasagne"]
    assert an.pushes == []


async def test_woche_nach_der_zeitzone(hass: HomeAssistant, an: FakeServer, entry, freezer) -> None:
    """Sonntag 23:30 in Weltzeit ist in Berlin schon Montag: die nächste Woche ist eine später."""
    await hass.config.async_set_time_zone("Europe/Berlin")
    freezer.move_to("2026-12-06 23:30:00+00:00")
    await einrichten(hass, entry)
    assert an.fg_heute[-1] == "2026-12-07"
    assert (await vorschlagen(hass, gericht="Chili"))["woche"] == "2026-12-14"
    assert (await vorschlagen(hass, gericht="Chili", woche="2026-12-07"))["woche"] == "2026-12-07"
    with pytest.raises(ServiceValidationError, match="übernächste"):
        await vorschlagen(hass, gericht="Chili", woche="2026-12-06")


async def test_liste_bleibt_bei_fehler_des_servers(hass: HomeAssistant, an: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    an.fg_status = 500
    await entry.runtime_data.async_refresh()
    assert entry.runtime_data.last_update_success
    assert hass.states.get(sensor(hass, entry)).state == "3"


# Mit Ping


@pytest.fixture
async def mit_ping(an: FakeServer):
    an.ping.ping_an = True
    anna, ben = Mensch(an.ping, "anna"), Mensch(an.ping, "ben")
    await anna.einrichten()
    await ben.einrichten()
    return anna, ben


async def test_karte_an_person(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    anna, _ = mit_ping
    await einrichten(hass, entry)
    await vorschlagen(hass, gericht="Chili", an=["Anna"])
    (karte,) = anna.lesen(zu_zweit("anna"))
    assert {k: karte[k] for k in ("t", "art", "id", "titel", "essen")} == {
        "t": "verweis", "art": "note", "id": "n-chili", "titel": "Chili",
        "essen": {"woche": "2026-12-07", "bereich": SPACE},
    }
    # Liegt es schon im Topf, geht die Karte trotzdem.
    await vorschlagen(hass, gericht="Chili", an=["anna"])
    assert len(anna.lesen(zu_zweit("anna"))) == 2
    assert len(an.pushes) == 1


async def test_nicht_an_zuhause_selbst(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    await einrichten(hass, entry)
    with pytest.raises(ServiceValidationError, match="gehört nicht zur Familie"):
        await vorschlagen(hass, gericht="Chili", an=[HAUS])
    assert an.pushes == []


async def test_vertraute_nicht_und_alter_server(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    """GET /v0/people nennt Vertraute (Vera), members aus GET /v0/me nicht."""
    an.ping.familie_mitglieder.add("vera")
    await Mensch(an.ping, "vera").einrichten()
    an.personen_extra = [{"user": "vera", "display": "Vera"}]
    await einrichten(hass, entry)
    with pytest.raises(ServiceValidationError, match="Vera gehört nicht zur Familie"):
        await vorschlagen(hass, gericht="Chili", an=["Vera"])
    del an.me["members"]
    await entry.runtime_data.async_refresh()
    with pytest.raises(ServiceValidationError, match="zu alt"):
        await vorschlagen(hass, gericht="Chili", an=["anna"])
    assert an.pushes == []


async def test_gruppe_mit_vertrauten(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    """Vera ist Vertraute mit Ping: in GET /v0/people, aber nicht in members."""
    anna, _ = mit_ping
    an.ping.familie_mitglieder.add("vera")
    await Mensch(an.ping, "vera").einrichten()
    an.personen_extra = [{"user": "vera", "display": "Vera"}]
    await einrichten(hass, entry)
    for name, personen in (("Eltern", ["anna", "ben"]), ("Mit Vera", ["anna", "vera"])):
        r = await hass.config_entries.options.async_init(entry.entry_id)
        if r["type"] is FlowResultType.MENU:
            r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "neu"})
        await hass.config_entries.options.async_configure(r["flow_id"], {"name": name, "personen": personen})
        await hass.async_block_till_done()
    with pytest.raises(ServiceValidationError, match="außerhalb der Familie"):
        await vorschlagen(hass, gericht="Lasagne", gruppe="Mit Vera")
    assert an.pushes == []
    await vorschlagen(hass, gericht="Lasagne", gruppe="Eltern")
    conv = entry.runtime_data.ping.dienst.d["gruppen"][next(k for k, v in entry.options["gruppen"].items() if v == "Eltern")]
    assert [x["id"] for x in anna.lesen(conv) if x["t"] == "verweis"] == ["n-lasagne"]


async def test_neues_blatt_mit_vertrauten(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    """Am Server liegt ein neueres Blatt von „Eltern“ mit Vera, das Home Assistant noch nicht kennt.
    Die Prüfung vorab sieht nur das alte, die beim Versiegeln das neue: keine Karte, der Wunsch liegt
    im Topf."""
    an.ping.familie_mitglieder.add("vera")
    vera = Mensch(an.ping, "vera")
    await vera.einrichten()
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(r["flow_id"], {"name": "Eltern", "personen": ["anna", "ben"]})
    await hass.async_block_till_done()
    dienst = entry.runtime_data.ping.dienst
    conv = dienst.d["gruppen"][next(iter(entry.options["gruppen"]))]
    vorher = copy.deepcopy((dienst.d["kette"][conv], dienst.d["unterh"][conv]))
    await dienst._neue_epoche(conv, ["anna", "ben", "vera"])
    dienst.d["kette"][conv], dienst.d["unterh"][conv] = vorher
    with pytest.raises(HomeAssistantError, match="liegt im Topf, die Nachricht in Ping ging aber nicht: In der Unterhaltung stehen Personen außerhalb"):
        await vorschlagen(hass, gericht="Lasagne", gruppe="Eltern")
    assert len(an.pushes) == 1
    assert not [x for x in vera.lesen(conv) if x["t"] == "verweis"]


async def test_ping_scheitert_nach_dem_topf(hass: HomeAssistant, an: FakeServer, entry, mit_ping) -> None:
    await einrichten(hass, entry)
    an.ping.netz_weg = 10
    with pytest.raises(HomeAssistantError, match="liegt im Topf, die Nachricht in Ping ging aber nicht"):
        await vorschlagen(hass, gericht="Chili", an=["anna"])
    assert len(an.pushes) == 1


async def test_ohne_ping_vorab(hass: HomeAssistant, an: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    with pytest.raises(HomeAssistantError, match="nicht eingeschaltet"):
        await vorschlagen(hass, gericht="Chili", an=["anna"])
    assert an.pushes == []


# Assist


def satzdatei(hass: HomeAssistant, ordner: Path) -> None:
    """Legt die Datei aus der README nach custom_sentences/de, wie es die Anleitung sagt."""
    readme = (Path(__file__).parent.parent / "README.md").read_text("utf-8")
    block = re.search(r"```yaml\n(language: de\n.*?)```", readme, re.DOTALL).group(1)
    (ordner / "custom_sentences" / "de").mkdir(parents=True)
    (ordner / "custom_sentences" / "de" / "family_sync.yaml").write_text(block, "utf-8")
    hass.config.config_dir = str(ordner)
    hass.config.language = "de"


async def sagen(hass: HomeAssistant, text: str) -> str:
    r = await conversation.async_converse(hass, text, None, Context(), language="de")
    return r.response.speech["plain"]["speech"]


async def test_assist(hass: HomeAssistant, an: FakeServer, entry, tmp_path) -> None:
    satzdatei(hass, tmp_path)
    await einrichten(hass, entry)
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "conversation", {})
    assert await sagen(hass, "Schlag Lasagne für nächste Woche vor") == "Lasagne liegt für die Woche ab 7. Dezember im Topf."
    assert await sagen(hass, "schlage lasagne vor") == "Lasagne war für die Woche ab 7. Dezember schon im Topf."
    assert await sagen(hass, "Schlag Chili für die übernächste Woche vor") == "Chili liegt für die Woche ab 14. Dezember im Topf."
    # Fehler sagt Assist mit dem eigenen Satz, nicht mit dem allgemeinen.
    assert await sagen(hass, "Schlag Pizza vor") == "„Pizza“ ist kein Familiengericht."
    assert len(an.pushes) == 2
