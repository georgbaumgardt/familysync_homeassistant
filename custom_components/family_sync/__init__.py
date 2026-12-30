"""Family Sync für Home Assistant: Kalender und Einkaufslisten der Familie, Ping als Kanal.

Home Assistant meldet sich mit einem Gerätecode als Hauskonto der Familie an und sieht nur die
Sichtbarkeiten, die der Admin dabei wählt (docs/HOME-ASSISTANT.md, Protokoll Abschnitt 49). Mit Ping
schreibt es als „Zuhause“ an Personen und Gruppen (ping/docs/PING-PROTOKOLL.md Abschnitt 12).
"""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import intent
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from . import einkauf, gerichte, karten, ping
from .api import FamilySyncApi, FamilySyncFehler, NichtErreichbar
from .const import CONF_GRUPPEN, CONF_SERVER, CONF_TOKEN, DOMAIN
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .fehler import eingabe
from .notify import uid_gruppe, uid_person

PLATFORMS = [Platform.BUTTON, Platform.CALENDAR, Platform.NOTIFY, Platform.SELECT, Platform.SENSOR, Platform.TODO]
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

# Die Form mit englischen Feldern (Entscheidung Georg, 04.12.2026, docs/UX-UEBERARBEITUNG.md 10,
# Frage 16). `to` nimmt Benachrichtigungen der Integration (Personen und Gruppen) oder Namen.
AKTION_SEND = "send_ping"
SCHEMA_SEND = vol.Schema(
    {
        vol.Optional("config_entry_id"): cv.string,
        vol.Required("to"): vol.All(cv.ensure_list, [vol.All(cv.string, vol.Length(min=1))], vol.Length(min=1)),
        vol.Required("message"): cv.string,
        vol.Optional("title"): cv.string,
    }
)

AKTION_GERICHT = "gericht_vorschlagen"
SCHEMA_GERICHT = vol.Schema(
    {
        vol.Optional("config_entry_id"): cv.string,
        vol.Required("gericht"): vol.All(cv.string, vol.Length(min=1, max=200)),
        vol.Optional("woche"): cv.date,
        vol.Exclusive("an", "ziel"): vol.All(cv.ensure_list, [cv.string]),
        vol.Exclusive("gruppe", "ziel"): cv.string,
        vol.Optional("von"): cv.string,
    }
)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    async def senden(call: ServiceCall) -> None:
        k = _koordinator(hass, call.data.get("config_entry_id"))
        an = [_person(k, x) for x in call.data.get("an", [])] or None
        gruppe = _gruppe(k, call.data["gruppe"]) if "gruppe" in call.data else None
        await ping.senden(k, an, gruppe, ping.nachricht(call.data["text"], call.data.get("titel")))

    async def send(call: ServiceCall) -> None:
        ziele = _ziele(hass, call.data["to"], call.data.get("config_entry_id"))
        text = ping.nachricht(call.data["message"], call.data.get("title"))
        for k, konten, gruppen in ziele:
            if konten:
                await ping.senden(k, konten, None, text)
            for gruppe in gruppen:
                await ping.senden(k, None, gruppe, text)

    async def gericht(call: ServiceCall) -> ServiceResponse:
        k = _koordinator(hass, call.data.get("config_entry_id"))
        an = [_person(k, x) for x in call.data.get("an", [])] or None
        gruppe = _gruppe(k, call.data["gruppe"]) if "gruppe" in call.data else None
        von = _person(k, call.data["von"]) if "von" in call.data else None
        e = await gerichte.vorschlagen(k, call.data["gericht"], call.data.get("woche"), an, gruppe, von)
        return {"gericht": e.titel, "woche": e.woche.isoformat(), "neu": e.neu}

    hass.services.async_register(DOMAIN, AKTION_SENDEN, senden, schema=SCHEMA_SENDEN)
    hass.services.async_register(DOMAIN, AKTION_SEND, send, schema=SCHEMA_SEND)
    hass.services.async_register(
        DOMAIN, AKTION_GERICHT, gericht, schema=SCHEMA_GERICHT, supports_response=SupportsResponse.OPTIONAL
    )
    intent.async_register(hass, gerichte.GerichtIntent())
    await karten.ausliefern(hass)
    return True


def _koordinator(hass: HomeAssistant, entry_id: str | None) -> FamilySyncKoordinator:
    geladen = [
        e for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED and (entry_id is None or e.entry_id == entry_id)
    ]
    if len(geladen) != 1:
        raise eingabe("einrichtung_waehlen" if geladen else "keine_einrichtung")
    return geladen[0].runtime_data


def _person(k: FamilySyncKoordinator, wer: str) -> str:
    """Kontoname oder Anzeigename, Groß und Klein egal."""
    if wer in k.personen:
        return wer
    treffer = [konto for konto, anzeige in k.personen.items() if anzeige.casefold() == wer.strip().casefold()]
    if len(treffer) > 1:
        # Nie still die erste: Ping ginge an die falsche Person, ein Wunsch stünde bei ihr.
        raise eingabe("person_mehrmals", name=wer)
    if treffer:
        return treffer[0]
    raise eingabe("person_unbekannt", name=wer)


def _gruppe(k: FamilySyncKoordinator, welche: str) -> str:
    gruppen: dict[str, str] = k.config_entry.options.get(CONF_GRUPPEN, {})
    if welche in gruppen:
        return welche
    for schluessel, name in gruppen.items():
        if name.casefold() == welche.strip().casefold():
            return schluessel
    raise eingabe("gruppe_unbekannt", name=welche)


def _ziele(
    hass: HomeAssistant, werte: list[str], entry_id: str | None
) -> list[tuple[FamilySyncKoordinator, list[str], list[str]]]:
    """Die Ziele von `send_ping`, je Einrichtung Konten und Gruppen, in der Reihenfolge der
    Eingabe und ohne Doppel. Erst wird alles aufgelöst, dann gesendet: Ein unbekanntes Ziel
    hält die ganze Aktion an."""
    je: dict[str, tuple[FamilySyncKoordinator, list[str], list[str]]] = {}
    for wert in werte:
        k, art, ziel = _entitaet(hass, wert) if wert.startswith("notify.") else _name(hass, wert, entry_id)
        _, konten, gruppen = je.setdefault(k.config_entry.entry_id, (k, [], []))
        liste = konten if art == "person" else gruppen
        if ziel not in liste:
            liste.append(ziel)
    return list(je.values())


def _entitaet(hass: HomeAssistant, entity_id: str) -> tuple[FamilySyncKoordinator, str, str]:
    """Eine Benachrichtigung dieser Integration: Person oder Gruppe. Verglichen wird die
    unique_id mit den Personen und Gruppen, die die Einrichtung gerade kennt."""
    eintrag = er.async_get(hass).async_get(entity_id)
    if eintrag is None or eintrag.platform != DOMAIN or eintrag.domain != "notify" or not eintrag.config_entry_id:
        raise eingabe("entitaet_fremd", entity=entity_id)
    k = _koordinator(hass, eintrag.config_entry_id)
    entry = k.config_entry
    if k.ping is None:
        raise ping.fehler_von(ping.PingFehler("aus"))
    for konto in k.ping.dienst.personen:
        if eintrag.unique_id == uid_person(entry, konto):
            return k, "person", konto
    for schluessel in entry.options.get(CONF_GRUPPEN, {}):
        if eintrag.unique_id == uid_gruppe(entry, schluessel):
            return k, "gruppe", schluessel
    raise eingabe("entitaet_weg", entity=entity_id)


def _name(hass: HomeAssistant, wer: str, entry_id: str | None) -> tuple[FamilySyncKoordinator, str, str]:
    """Ein Name: Person (Kontoname oder Anzeigename) oder Gruppe von Zuhause. Passt beides, wählt
    die Aktion nicht selbst, sonst ginge die Nachricht vielleicht an die Falschen."""
    k = _koordinator(hass, entry_id)
    person = gruppe = None
    try:
        person = _person(k, wer)
    except ServiceValidationError:
        pass
    try:
        gruppe = _gruppe(k, wer)
    except ServiceValidationError:
        pass
    if person is not None and gruppe is not None:
        raise eingabe("ziel_mehrdeutig", name=wer)
    if person is not None:
        return k, "person", person
    if gruppe is not None:
        return k, "gruppe", gruppe
    raise eingabe("ziel_unbekannt", name=wer)


async def async_setup_entry(hass: HomeAssistant, entry: FamilySyncConfigEntry) -> bool:
    # Die Regeln für Einkauf lesen eine Datei: einmal vorab, nicht im Event-Loop.
    await hass.async_add_executor_job(einkauf.daten)
    api = FamilySyncApi(async_get_clientsession(hass), entry.data[CONF_SERVER], entry.data[CONF_TOKEN])
    koordinator = FamilySyncKoordinator(hass, entry, api)
    await koordinator.async_config_entry_first_refresh()
    entry.runtime_data = koordinator
    karten.anmelden(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(hass, koordinator.warten(), "family_sync_warten")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FamilySyncConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: FamilySyncConfigEntry) -> None:
    """Beim Entfernen das Gerät am Server abmelden, damit kein Token zurückbleibt, und den
    Schlüssel von Ping löschen. Eine neue Einrichtung macht einen Neuanfang."""
    await ping.speicher_loeschen(hass, entry.entry_id)
    if not hass.config_entries.async_entries(DOMAIN):
        karten.abmelden(hass)
    api = FamilySyncApi(async_get_clientsession(hass), entry.data[CONF_SERVER], entry.data[CONF_TOKEN])
    try:
        await api.abmelden()
    except (FamilySyncFehler, NichtErreichbar):
        pass
