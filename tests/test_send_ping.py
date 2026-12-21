"""Die Aktion `send_ping` mit englischen Feldern und Auswahl (docs/UX-UEBERARBEITUNG.md 7.2, UX13,
Entscheidung 16), die Optionen ohne Ping und die übersetzten Fehler."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import voluptuous as vol
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError

from custom_components.family_sync.const import DOMAIN

from .conftest import FakeServer, fehlt
from .test_integration import einrichten
from .test_ping_ha import entitaet, mit_ping, texte, zu_zweit  # noqa: F401 - mit_ping ist eine Fixture

KOMPONENTE = Path(__file__).parent.parent / "custom_components" / DOMAIN


async def gruppe_anlegen(hass: HomeAssistant, entry, name: str, personen: list[str]) -> str:
    r = await hass.config_entries.options.async_init(entry.entry_id)
    if r["type"] is FlowResultType.MENU:
        r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "neu"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"name": name, "personen": personen})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return next(k for k, n in entry.options["gruppen"].items() if n == name)


def bekommen(m, conv: str) -> list[str]:
    """Die Texte einer Unterhaltung, leer, solange es sie nicht gibt."""
    try:
        return texte(m, conv)
    except KeyError:
        return []


def send(hass: HomeAssistant, **daten):
    return hass.services.async_call(DOMAIN, "send_ping", daten, blocking=True)


async def test_an_personen_aus_der_auswahl(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, ben = mit_ping
    await einrichten(hass, entry)
    eid_anna = entitaet(hass, entry, "person", "anna")
    eid_ben = entitaet(hass, entry, "person", "ben")
    assert eid_anna == "notify.family_sync_musterfamilie_ping_to_anna"
    await send(hass, to=[eid_anna, eid_ben, eid_anna], title="Waschmaschine", message="ist fertig")
    # Doppelte Ziele gehen nur einmal.
    assert texte(anna, zu_zweit("anna")) == ["Waschmaschine\nist fertig"]
    assert texte(ben, zu_zweit("ben")) == ["Waschmaschine\nist fertig"]


async def test_an_gruppe_und_mit_namen(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, ben = mit_ping
    await einrichten(hass, entry)
    schluessel = await gruppe_anlegen(hass, entry, "Eltern", ["anna", "ben"])
    conv = entry.runtime_data.ping.dienst.d["gruppen"][schluessel]
    await send(hass, to=entitaet(hass, entry, "gruppe", schluessel), message="Tür offen")
    assert texte(ben, conv) == ["Tür offen"]
    # In YAML gehen Namen: Anzeigename, Kontoname, Name der Gruppe, Groß und Klein egal.
    await send(hass, to=["eltern", "Anna"], message="per Name")
    assert texte(anna, conv) == ["Tür offen", "per Name"]
    assert texte(anna, zu_zweit("anna")) == ["per Name"]


async def test_unbekannt_oder_mehrdeutig_sendet_nichts(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, _ = mit_ping
    await einrichten(hass, entry)
    with fehlt("ziel_unbekannt", ServiceValidationError, name="Carla"):
        await send(hass, to=["Anna", "Carla"], message="x")
    # Erst alles auflösen, dann senden: Anna hat nichts bekommen.
    assert bekommen(anna, zu_zweit("anna")) == []
    await gruppe_anlegen(hass, entry, "Anna", ["anna", "ben"])
    with fehlt("ziel_mehrdeutig", ServiceValidationError, name="anna"):
        await send(hass, to="anna", message="x")
    assert bekommen(anna, zu_zweit("anna")) == []


async def test_fremde_entitaet(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    await einrichten(hass, entry)
    with fehlt("entitaet_fremd", ServiceValidationError, entity="notify.persistent_notification"):
        await send(hass, to="notify.persistent_notification", message="x")
    # Auch eine Entität der Integration, die kein Ping-Ziel ist.
    with fehlt("entitaet_fremd", ServiceValidationError):
        await send(hass, to="notify.family_sync_irgendwas", message="x")


async def test_ohne_ziel_oder_text(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    await einrichten(hass, entry)
    with pytest.raises(vol.Invalid):
        await send(hass, message="ohne Ziel")
    with pytest.raises(vol.Invalid):
        await send(hass, to=[], message="leer")
    with pytest.raises(vol.Invalid):
        await send(hass, to="Anna")


async def test_ohne_ping(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    with fehlt("ping_aus"):
        await send(hass, to="Anna", message="x")


async def test_ping_senden_gilt_weiter(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, _ = mit_ping
    await einrichten(hass, entry)
    await hass.services.async_call(DOMAIN, "ping_senden", {"an": "Anna", "text": "alt", "titel": "T"}, blocking=True)
    assert texte(anna, zu_zweit("anna")) == ["T\nalt"]


# Optionen ohne Ping


async def test_optionen_ohne_ping_sagen_warum(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU and r["menu_options"] == ["neu", "termine", "grenze", "antworten"]
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "neu"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "ping_aus"


async def test_optionen_abgeloest(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    await einrichten(hass, entry)
    entry.runtime_data.ping.dienst.zustand = "abgeloest"
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "neu"})
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "ping_abgeloest"


async def test_optionen_nicht_geladen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    server.status_me = 500
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "nicht_geladen"


# Texte


def flach(d: dict, vorne: str = "") -> dict[str, str]:
    aus: dict[str, str] = {}
    for k, v in d.items():
        if isinstance(v, dict):
            aus |= flach(v, f"{vorne}{k}.")
        else:
            aus[f"{vorne}{k}"] = v
    return aus


def platzhalter(text: str) -> set[str]:
    import string

    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


def test_uebersetzungen_passen_zusammen() -> None:
    """strings.json ist die englische Fassung. en und de haben dieselben Schlüssel und je Text
    dieselben Platzhalter. Jeder Schlüssel aus dem Code steht unter `exceptions`."""
    strings = flach(json.loads((KOMPONENTE / "strings.json").read_text("utf-8")))
    en = flach(json.loads((KOMPONENTE / "translations" / "en.json").read_text("utf-8")))
    de = flach(json.loads((KOMPONENTE / "translations" / "de.json").read_text("utf-8")))
    assert strings == en
    assert set(en) == set(de)
    for k in en:
        assert platzhalter(en[k]) == platzhalter(de[k]), k

    import re

    code = "\n".join(p.read_text("utf-8") for p in KOMPONENTE.glob("*.py"))
    benutzt = set(re.findall(r'(?:fehler|eingabe)\("([a-z_]+)"', code))
    benutzt |= set(re.findall(r'translation_key="([a-z_]+)"', code))
    benutzt |= set(re.findall(r'"(assist_[a-z_]+)"', code))
    benutzt |= set(re.findall(r': "(ping_[a-z_]+)",\n', code))
    benutzt |= {"assist_im_topf", "assist_schon_im_topf", "nur_lesen", "nur_kuechenchef", "einkauf_nur_lesen",
                "nur_besitzer_oder_admin"}
    benutzt.discard("ping_schluessel")  # eine Reparatur unter `issues`, kein Fehler
    benutzt.discard("antworten")  # eine Auswahl unter `selector`, kein Fehler
    vorhanden = {k.split(".")[1] for k in en if k.startswith("exceptions.")}
    assert benutzt <= vorhanden, benutzt - vorhanden


def test_aktionen_haben_texte() -> None:
    import yaml

    aktionen = yaml.safe_load((KOMPONENTE / "services.yaml").read_text("utf-8"))
    for datei in ("strings.json", "translations/en.json", "translations/de.json"):
        d = json.loads((KOMPONENTE / datei).read_text("utf-8"))["services"]
        for name, inhalt in aktionen.items():
            assert d[name]["name"] and d[name]["description"], (datei, name)
            assert set(d[name]["fields"]) == set(inhalt["fields"]), (datei, name)
