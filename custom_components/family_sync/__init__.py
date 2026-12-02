"""Family Sync für Home Assistant: Kalender und Einkaufslisten der Familie.

Home Assistant meldet sich mit einem Gerätecode als Hauskonto der Familie an und sieht nur die
Bereiche, die der Admin dabei wählt (docs/HOME-ASSISTANT.md, Protokoll Abschnitt 49).
"""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import einkauf
from .api import FamilySyncApi, FamilySyncFehler, NichtErreichbar
from .const import CONF_SERVER, CONF_TOKEN
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator

PLATFORMS = [Platform.CALENDAR, Platform.TODO]


async def async_setup_entry(hass: HomeAssistant, entry: FamilySyncConfigEntry) -> bool:
    # Die Regeln für Einkauf lesen eine Datei: einmal vorab, nicht im Event-Loop.
    await hass.async_add_executor_job(einkauf.daten)
    api = FamilySyncApi(async_get_clientsession(hass), entry.data[CONF_SERVER], entry.data[CONF_TOKEN])
    koordinator = FamilySyncKoordinator(hass, entry, api)
    await koordinator.async_config_entry_first_refresh()
    entry.runtime_data = koordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(hass, koordinator.warten(), "family_sync_warten")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FamilySyncConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FamilySyncConfigEntry) -> None:
    """Beim Entfernen das Gerät am Server abmelden, damit kein Token zurückbleibt."""
    api = FamilySyncApi(async_get_clientsession(hass), entry.data[CONF_SERVER], entry.data[CONF_TOKEN])
    try:
        await api.abmelden()
    except (FamilySyncFehler, NichtErreichbar):
        pass
