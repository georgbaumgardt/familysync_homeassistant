"""Family Sync für Home Assistant: Kalender und Einkaufslisten der Familie, Ping als Kanal.

Home Assistant meldet sich mit einem Gerätecode als Hauskonto der Familie an und sieht nur die
Bereiche, die der Admin dabei wählt (docs/HOME-ASSISTANT.md, Protokoll Abschnitt 49). Mit Ping
schreibt es als „Zuhause“ an Personen und Gruppen (ping/docs/PING-PROTOKOLL.md Abschnitt 12).
"""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from . import einkauf, gerichte, ping
from .api import FamilySyncApi, FamilySyncFehler, NichtErreichbar
from .const import CONF_GRUPPEN, CONF_SERVER, CONF_TOKEN, DOMAIN
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator

PLATFORMS = [Platform.CALENDAR, Platform.NOTIFY, Platform.SENSOR, Platform.TODO]
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

AKTION_SENDEN = "ping_senden"
SCHEMA_SENDEN = vol.All(
    vol.Schema(
        {
            vol.Optional("config_entry_id"): cv.string,
            vol.Exclusive("an", "ziel"): vol.All(cv.ensure_list, [cv.string]),
            vol.Exclusive("gruppe", "ziel"): cv.string,
            vol.Required("text"): cv.string,
            vol.Optional("titel"): cv.string,
        }
    ),
    cv.has_at_least_one_key("an", "gruppe"),
)

AKTION_GERICHT = "gericht_vorschlagen"
SCHEMA_GERICHT = vol.Schema(
    {
        vol.Optional("config_entry_id"): cv.string,
        vol.Required("gericht"): vol.All(cv.string, vol.Length(min=1, max=200)),
        vol.Optional("woche"): cv.date,
        vol.Exclusive("an", "ziel"): vol.All(cv.ensure_list, [cv.string]),
        vol.Exclusive("gruppe", "ziel"): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def senden(call: ServiceCall) -> None:
        k = _koordinator(hass, call.data.get("config_entry_id"))
        an = [_person(k, x) for x in call.data.get("an", [])] or None
        gruppe = _gruppe(k, call.data["gruppe"]) if "gruppe" in call.data else None
        await ping.senden(k, an, gruppe, ping.nachricht(call.data["text"], call.data.get("titel")))

    async def gericht(call: ServiceCall) -> ServiceResponse:
        k = _koordinator(hass, call.data.get("config_entry_id"))
        an = [_person(k, x) for x in call.data.get("an", [])] or None
        gruppe = _gruppe(k, call.data["gruppe"]) if "gruppe" in call.data else None
        e = await gerichte.vorschlagen(k, call.data["gericht"], call.data.get("woche"), an, gruppe)
        return {"gericht": e.titel, "woche": e.woche.isoformat(), "neu": e.neu}

    hass.services.async_register(DOMAIN, AKTION_SENDEN, senden, schema=SCHEMA_SENDEN)
    hass.services.async_register(
        DOMAIN, AKTION_GERICHT, gericht, schema=SCHEMA_GERICHT, supports_response=SupportsResponse.OPTIONAL
    )
    intent.async_register(hass, gerichte.GerichtIntent())
    return True


def _koordinator(hass: HomeAssistant, entry_id: str | None) -> FamilySyncKoordinator:
    geladen = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED and (entry_id is None or e.entry_id == entry_id)
    ]
    if len(geladen) != 1:
        raise ServiceValidationError(
            "Wähle die Einrichtung von Family Sync mit config_entry_id." if geladen
            else "Keine geladene Einrichtung von Family Sync gefunden."
        )
    return geladen[0].runtime_data


def _person(k: FamilySyncKoordinator, wer: str) -> str:
    """Kontoname oder Anzeigename, Groß und Klein egal."""
    if wer in k.personen:
        return wer
    for konto, anzeige in k.personen.items():
        if anzeige.casefold() == wer.strip().casefold():
            return konto
    raise ServiceValidationError(f"Keine Person „{wer}“ in der Familie.")


def _gruppe(k: FamilySyncKoordinator, welche: str) -> str:
    gruppen: dict[str, str] = k.config_entry.options.get(CONF_GRUPPEN, {})
    if welche in gruppen:
        return welche
    for schluessel, name in gruppen.items():
        if name.casefold() == welche.strip().casefold():
            return schluessel
    raise ServiceValidationError(f"Keine Gruppe „{welche}“. Gruppen legst du in den Optionen der Integration an.")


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
    """Beim Entfernen das Gerät am Server abmelden, damit kein Token zurückbleibt, und den
    Schlüssel von Ping löschen. Eine neue Einrichtung macht einen Neuanfang."""
    await ping.speicher_loeschen(hass, entry.entry_id)
    api = FamilySyncApi(async_get_clientsession(hass), entry.data[CONF_SERVER], entry.data[CONF_TOKEN])
    try:
        await api.abmelden()
    except (FamilySyncFehler, NichtErreichbar):
        pass
