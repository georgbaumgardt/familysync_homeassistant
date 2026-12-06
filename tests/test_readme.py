"""Die Automationen aus der README laufen, wie sie dort stehen (docs/UX-UEBERARBEITUNG.md 7.2, UX13:
„jemand ohne Vorwissen hat nach zehn Minuten eine laufende Automation“).

Die deutschen Beispiele nennen die Familie „Musterfamilie“, den Kalender „Familie“ und die Liste
„Wocheneinkauf“, wie der Server im Speicher. Darum laufen sie hier unverändert.
"""

from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest
import yaml
from homeassistant.components.automation.config import async_validate_config_item
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.script import Script
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.family_sync import SCHEMA_SEND

from .conftest import FakeServer
from .test_integration import einrichten, liste_mit_artikeln
from .test_ping_ha import mit_ping, texte, zu_zweit  # noqa: F401 - mit_ping ist eine Fixture
from .test_send_ping import gruppe_anlegen

README = (Path(__file__).parent.parent / "README.md").read_text("utf-8")


def automationen() -> list[dict]:
    return [yaml.safe_load(b) for b in re.findall(r"```yaml\n(alias:.*?)```", README, re.DOTALL)]


def test_drei_je_sprache() -> None:
    a = automationen()
    assert len(a) == 6
    deutsch, englisch = README.split("\n## English\n")
    assert deutsch.count("```yaml\nalias:") == 3 and englisch.count("```yaml\nalias:") == 3


@pytest.mark.parametrize("nummer", range(6))
async def test_gueltig(hass: HomeAssistant, nummer: int) -> None:
    for komponente in ("calendar", "zone", "todo"):
        assert await async_setup_component(hass, komponente, {})
    a = automationen()[nummer]
    assert await async_validate_config_item(hass, "x", a)
    for schritt in a["actions"]:
        assert schritt["action"] == "family_sync.send_ping"
        SCHEMA_SEND(schritt["data"])


async def automation(hass: HomeAssistant, nummer: int) -> None:
    assert await async_setup_component(hass, "automation", {"automation": [automationen()[nummer]]})
    await hass.async_block_till_done()


async def test_waschmaschine(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, _ = mit_ping
    await einrichten(hass, entry)
    hass.states.async_set("sensor.waschmaschine_leistung", "1800")
    await automation(hass, 0)
    hass.states.async_set("sensor.waschmaschine_leistung", "2")
    await hass.async_block_till_done()
    assert texte_oder_leer(anna, zu_zweit("anna")) == []
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert texte(anna, zu_zweit("anna")) == ["Waschmaschine\nDie Wäsche ist fertig."]


async def test_termin(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, ben = mit_ping
    await einrichten(hass, entry)
    schluessel = await gruppe_anlegen(hass, entry, "Eltern", ["anna", "ben"])
    a = await async_validate_config_item(hass, "x", automationen()[1])
    start = dt_util.now().replace(hour=17, minute=30, second=0, microsecond=0)
    termin = {"summary": "Elternabend", "start": start.isoformat(), "location": "Schule", "all_day": False}
    from homeassistant.helpers import condition

    pruefe = await condition.async_conditions_from_config(hass, a["conditions"], None, "x")
    assert pruefe({"trigger": {"calendar_event": termin}})
    assert not pruefe({"trigger": {"calendar_event": {**termin, "all_day": True}}})
    await Script(hass, a["actions"], "Termin", "family_sync").async_run(
        {"trigger": {"calendar_event": termin}}, Context()
    )
    conv = entry.runtime_data.ping.dienst.d["gruppen"][schluessel]
    assert texte(ben, conv) == ["In 30 Minuten: Elternabend\nBeginn 17:30, Schule"]


async def test_supermarkt(hass: HomeAssistant, server: FakeServer, entry, mit_ping) -> None:
    anna, _ = mit_ping
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    assert hass.states.get("todo.family_sync_musterfamilie_wocheneinkauf").state == "1"
    assert await async_setup_component(hass, "zone", {"zone": [
        {"name": "Supermarkt", "latitude": 52.52, "longitude": 13.40, "radius": 100}
    ]})
    hass.states.async_set("person.anna", "not_home", {"latitude": 52.0, "longitude": 13.0, "gps_accuracy": 10})
    await automation(hass, 2)
    hass.states.async_set("person.anna", "Supermarkt", {"latitude": 52.52, "longitude": 13.40, "gps_accuracy": 10})
    await hass.async_block_till_done()
    assert texte(anna, zu_zweit("anna")) == ["Einkaufsliste\nOffen auf dem Wocheneinkauf: 1"]


def texte_oder_leer(m, conv: str) -> list[str]:
    try:
        return texte(m, conv)
    except KeyError:
        return []
