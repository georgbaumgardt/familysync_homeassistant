"""Je Kalender der gewählten Bereiche eine Kalender-Entität, nur lesen (docs/HOME-ASSISTANT.md 6).

Serien löst der Server auf (`GET /v0/haus/termine`, Abschnitt 28). Ganztägig ist `end` der Tag
nach dem letzten, wie DTEND in iCalendar und wie Home Assistant es erwartet.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import heute
from .api import Abgemeldet, FamilySyncFehler, NichtErreichbar
from .const import FARBEN
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .entity import FamilySyncEntity
from .fehler import fehler

PARALLEL_UPDATES = 0

# So lange gilt eine Antwort des Servers, solange sich kein Termin ändert: Mehrere Tabletts fragen
# nach einer Änderung im selben Augenblick dasselbe.
MERKEN_SEKUNDEN = 60
MERKEN_MAX = 8


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilySyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    koordinator = entry.runtime_data
    bekannt: set[str] = set()

    @callback
    def neue() -> None:
        dazu = []
        for k in koordinator.data.kalender:
            schluessel = f"{k['space']}/{k['id']}"
            if schluessel not in bekannt:
                bekannt.add(schluessel)
                dazu.append(FamilySyncKalender(koordinator, schluessel))
        if dazu:
            async_add_entities(dazu)

    neue()
    entry.async_on_unload(koordinator.async_add_listener(neue))


def termin(t: dict[str, Any]) -> CalendarEvent | None:
    """Eine Folge aus `GET /v0/haus/termine` als Termin für Home Assistant."""
    try:
        if t.get("allDay"):
            start: date | datetime = date.fromisoformat(t["start"][:10])
            end: date | datetime = date.fromisoformat(t["end"][:10])
            if end <= start:
                end = start + timedelta(days=1)
        else:
            start = dt_util.as_local(datetime.fromisoformat(t["from"]))
            end = dt_util.as_local(datetime.fromisoformat(t["to"]))
            if end <= start:
                end = start + timedelta(minutes=1)
    except (KeyError, TypeError, ValueError):
        return None
    titel = t.get("title") or "Ohne Titel"
    if t.get("status") == "tentative":
        titel += " (vorläufig)"
    return CalendarEvent(
        start=start,
        end=end,
        summary=titel,
        description=t.get("notes") or None,
        location=t.get("place") or None,
        uid=t.get("id"),
        recurrence_id=t.get("occurrence") or None,
    )


class FamilySyncKalender(FamilySyncEntity, CalendarEntity):
    """Ein Kalender aus Family Sync."""

    # Für die Karte (docs/HOME-ASSISTANT.md 12.2), nicht für den Verlauf.
    _unrecorded_attributes = frozenset({"farbe", "essen", "stand"})

    def __init__(self, koordinator: FamilySyncKoordinator, schluessel: str) -> None:
        super().__init__(koordinator)
        self._schluessel = schluessel
        entry = koordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}|kalender|{schluessel}"
        info = self._info() or {}
        self._attr_initial_color = FARBEN.get(info.get("color") or "")
        self._gemerkt: dict[tuple[Any, ...], tuple[float, list[CalendarEvent]]] = {}
        self._holen = asyncio.Lock()

    def _info(self) -> dict[str, Any] | None:
        return next(
            (k for k in self.coordinator.data.kalender if f"{k['space']}/{k['id']}" == self._schluessel),
            None,
        )

    @property
    def available(self) -> bool:
        return super().available and self._info() is not None

    @property
    def name(self) -> str:
        info = self._info() or {}
        name = info.get("name") or "Kalender"
        # Zwei Kalender gleichen Namens: die Sichtbarkeit dahinter (docs/HOME-ASSISTANT.md 6.2).
        gleich = [k for k in self.coordinator.data.kalender if k.get("name") == info.get("name")]
        if len(gleich) > 1 and info.get("spaceName"):
            return f"{name} ({info['spaceName']})"
        return name

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Farbe und Art für die Karte, dazu eine Marke, die sich mit jeder Änderung an Terminen
        ändert. Dann liest die Karte neu."""
        info = self._info() or {}
        stand = hashlib.sha256((self.coordinator.kalender_stand or "").encode()).hexdigest()[:12]
        return {"farbe": FARBEN.get(info.get("color") or ""), "essen": heute.ist_essen(info), "stand": stand}

    @property
    def event(self) -> CalendarEvent | None:
        """Der laufende oder nächste Termin aus dem Fenster des Koordinators."""
        jetzt = dt_util.now()
        termine = [
            e
            for t in self.coordinator.naechste
            if t.get("kalender") == self._schluessel
            for e in [termin(t)]
            if e is not None
        ]
        termine.sort(key=lambda e: e.start_datetime_local)
        return next((e for e in termine if e.end_datetime_local > jetzt), None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        schluessel = (self.coordinator.kalender_stand, start_date, end_date, str(hass.config.time_zone))
        async with self._holen:
            jetzt = time.monotonic()
            gemerkt = self._gemerkt.get(schluessel)
            if gemerkt and jetzt - gemerkt[0] < MERKEN_SEKUNDEN:
                return list(gemerkt[1])
            ergebnis = await self._termine_holen(hass, start_date, end_date)
            self._gemerkt[schluessel] = (jetzt, ergebnis)
            while len(self._gemerkt) > MERKEN_MAX:
                self._gemerkt.pop(next(iter(self._gemerkt)))
            return list(ergebnis)

    async def _termine_holen(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        zone = str(hass.config.time_zone)
        ergebnis: list[CalendarEvent] = []
        von = start_date
        try:
            # Der Server nimmt höchstens 400 Tage auf einmal.
            while von < end_date:
                bis = min(end_date, von + timedelta(days=400))
                antwort = await self.coordinator.api.termine(von, bis, zone, self._schluessel)
                ergebnis += [e for t in antwort.get("termine", []) for e in [termin(t)] if e]
                von = bis
        except Abgemeldet as err:
            self.coordinator.config_entry.async_start_reauth(hass)
            raise fehler("abgemeldet") from err
        except (NichtErreichbar, FamilySyncFehler) as err:
            raise fehler("termine_nicht_lesbar", grund=str(err)) from err
        return ergebnis
