"""Ping in Home Assistant: Benachrichtigungen, Aktion, Reparaturen, Gruppen in den Optionen, gegen
den prüfenden Ping-Server im Speicher (docs/HOME-ASSISTANT.md 8)."""

from __future__ import annotations

import pytest
from homeassistant.components.repairs import DOMAIN as REPAIRS_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from custom_components.family_sync import ping_kern as pk
from custom_components.family_sync.const import DOMAIN

from .conftest import FAMILIE, FakeServer, fehlt
from .ping_fake import HAUS, Mensch
from .test_integration import einrichten


@pytest.fixture
async def mit_ping(server: FakeServer):
    server.ping.ping_an = True
    anna, ben = Mensch(server.ping, "anna"), Mensch(server.ping, "ben")
    await anna.einrichten()
    await ben.einrichten()
    return anna, ben


def entitaet(hass: HomeAssistant, entry, art: str, wer: str) -> str:
    uid = f"{entry.unique_id}/ping/{art}/{wer}"
    eid = er.async_get(hass).async_get_entity_id("notify", DOMAIN, uid)
    assert eid, uid
    return eid


def texte(m: Mensch, conv: str) -> list[str]:
    return [x["text"] for x in m.lesen(conv) if x["t"] == "text"]


def zu_zweit(konto: str, g: int = 0) -> str:
    return pk.kennung_zu_zweit(FAMILIE, HAUS, konto, g).hex()


async def test_ohne_ping_keine_benachrichtigungen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert not [e for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id) if e.domain == "notify"]
    with fehlt("ping_aus"):
        await hass.services.async_call(DOMAIN, "ping_senden", {"an": "anna", "text": "x"}, blocking=True)


async def test_fehler_von_ping_laesst_einrichtung_laufen(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    server.ping.netz_weg = 1
    await einrichten(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    await entry.runtime_data.async_refresh()  # der nächste Abgleich holt Ping nach
    assert entry.runtime_data.ping.dienst.bereit


async def test_ping_kommt_spaeter(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    """Server vor PR 662 (403 haus): kein Ping, Kalender laufen. Nach dem Ausrollen kommt Ping
    beim nächsten Abgleich von selbst."""
    server.ping.haus_verboten = True
    await einrichten(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.ping.dienst.zustand == "aus"
    assert hass.states.get("calendar.family_sync_musterfamilie_familie") is not None
    server.ping.haus_verboten = False
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert entry.runtime_data.ping.dienst.bereit
    assert hass.states.get(entitaet(hass, entry, "person", "anna")).state != "unavailable"


async def test_kaputte_karte_laesst_kalender_laufen(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    server.ping.karten[HAUS] = [{"karte": "!!kein base64", "sig": ""}]
    await einrichten(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert not entry.runtime_data.ping.dienst.bereit
    assert hass.states.get("calendar.family_sync_musterfamilie_familie") is not None


async def test_benachrichtigung_an_person(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, _ = mit_ping
    await einrichten(hass, entry)
    eid = entitaet(hass, entry, "person", "anna")
    assert hass.states.get(eid).state != "unavailable"
    assert "anna" in eid and hass.states.get(eid).attributes["friendly_name"].endswith("Ping to Anna")
    await hass.services.async_call(
        "notify", "send_message", {"entity_id": eid, "title": "Waschmaschine", "message": "ist fertig"}, blocking=True
    )
    assert texte(anna, zu_zweit("anna")) == ["Waschmaschine\nist fertig"]
    assert len(server.ping.karten[HAUS]) == 1


async def test_aktion_mit_anzeigename(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, ben = mit_ping
    await einrichten(hass, entry)
    await hass.services.async_call(DOMAIN, "ping_senden", {"an": ["Anna", "ben"], "text": "Essen ist fertig"}, blocking=True)
    assert texte(anna, zu_zweit("anna")) == ["Essen ist fertig"]
    assert texte(ben, zu_zweit("ben")) == ["Essen ist fertig"]
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "ping_senden", {"an": "carla", "text": "x"}, blocking=True)
    with pytest.raises(Exception):
        await hass.services.async_call(DOMAIN, "ping_senden", {"text": "ohne Ziel"}, blocking=True)


async def test_geaenderter_schluessel_ist_eine_reparatur(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    await einrichten(hass, entry)
    await hass.services.async_call(DOMAIN, "ping_senden", {"an": "anna", "text": "eins"}, blocking=True)
    anna2 = Mensch(server.ping, "anna")
    await anna2.einrichten(neuanfang=True)
    k = entry.runtime_data
    k.ping._karten_zuletzt = float("-inf")
    await k.async_refresh()
    issue_id = f"ping_schluessel_{entry.entry_id}_anna"
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    with fehlt("ping_karte_geaendert", name="Anna"):
        await hass.services.async_call(DOMAIN, "ping_senden", {"an": "anna", "text": "zwei"}, blocking=True)

    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    from homeassistant.components.repairs.issue_handler import async_process_repairs_platforms

    await async_process_repairs_platforms(hass)
    from homeassistant.components.repairs import repairs_flow_manager

    manager = repairs_flow_manager(hass)
    r = await manager.async_init(DOMAIN, data={"issue_id": issue_id})
    assert r["step_id"] == "confirm"
    r = await manager.async_configure(r["flow_id"], {})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    await hass.services.async_call(DOMAIN, "ping_senden", {"an": "anna", "text": "drei"}, blocking=True)
    assert texte(anna2, zu_zweit("anna")) == ["drei"]


async def test_gruppe_in_den_optionen(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, ben = mit_ping
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "neu"})
    assert r["step_id"] == "gruppe"
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"name": "Eltern", "personen": []})
    assert r["errors"] == {"personen": "keine_personen"}
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"name": "Eltern", "personen": ["anna", "ben"]})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    (schluessel,) = entry.options["gruppen"]
    eid = entitaet(hass, entry, "gruppe", schluessel)
    assert hass.states.get(eid).attributes["personen"] == ["Anna", "Ben"]
    await hass.services.async_call("notify", "send_message", {"entity_id": eid, "message": "Tür offen"}, blocking=True)
    conv = entry.runtime_data.ping.dienst.d["gruppen"][schluessel]
    assert texte(ben, conv) == ["Tür offen"]
    await hass.services.async_call(DOMAIN, "ping_senden", {"gruppe": "eltern", "text": "per Aktion"}, blocking=True)
    assert texte(anna, conv) == ["Tür offen", "per Aktion"]

    # Ben geht, danach ist er auch in den Optionen nicht mehr gewählt.
    await ben.schreiben(conv, {"t": "verlassen"})
    await entry.runtime_data.async_refresh()
    r = await hass.config_entries.options.async_init(entry.entry_id)
    assert r["type"] is FlowResultType.MENU
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "bearbeiten"})
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"gruppe": schluessel})
    standard = {str(k): k.default() for k in r["data_schema"].schema if hasattr(k, "default") and callable(k.default)}
    assert standard["personen"] == ["anna"]
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"name": "Eltern", "personen": ["anna"], "entfernen": True})
    assert r["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.options["gruppen"] == {}


async def test_entfernen_loescht_schluessel(hass: HomeAssistant, server: FakeServer, entry, mit_ping, hass_storage) -> None:
    await einrichten(hass, entry)
    await hass.services.async_call(DOMAIN, "ping_senden", {"an": "anna", "text": "x"}, blocking=True)
    await hass.async_block_till_done()
    name = f"{DOMAIN}.ping.{entry.entry_id}"
    assert hass_storage[name]["data"]["A"]
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert name not in hass_storage


async def test_diagnose_ohne_schluessel(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    from custom_components.family_sync.diagnostics import async_get_config_entry_diagnostics

    await einrichten(hass, entry)
    await hass.services.async_call(DOMAIN, "ping_senden", {"an": "anna", "text": "x"}, blocking=True)
    d = await async_get_config_entry_diagnostics(hass, entry)
    roh = str(d)
    dienst = entry.runtime_data.ping.dienst
    assert dienst.d["A"] not in roh and zu_zweit("anna") not in roh
    assert d["ping"]["zustand"] == "bereit" and d["ping"]["unterhaltungen"] == 1
