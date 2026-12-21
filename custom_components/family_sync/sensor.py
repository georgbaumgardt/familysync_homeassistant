"""Sensoren.

- „Familiengerichte“ (docs/GERICHTE.md 3.7): Zahl der Familiengerichte, die Namen als Attribut,
  Lieblingsgerichte zuerst. Es gibt ihn nur, wenn Home Assistant die Familiengerichte sieht
  (`FamilySyncKoordinator.familiengerichte`). Kommen sie später, legt der Koordinator ihn nach.
- „Termine heute“ und „Termine morgen“ (docs/HOME-ASSISTANT.md 12.1, L2): Zahl der Termine, die
  Liste mit Uhrzeit, Titel und Kalender als Attribut, aus den Kalendern, die die Optionen wählen.
- „Essen heute“ und „Essen diese Woche“ (L4): aus den Kalendern „Essen“, dazu der Topf der Woche.
  Es gibt sie, sobald Home Assistant einen Kalender „Essen“ sieht.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import gerichte, heute
from .const import CONF_TERMIN_KALENDER
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .entity import FamilySyncEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilySyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    koordinator = entry.runtime_data
    angelegt = False
    essen = False
    async_add_entities([TermineSensor(koordinator, 0), TermineSensor(koordinator, 1)])

    @callback
    def neu() -> None:
        nonlocal angelegt, essen
        if not angelegt and koordinator.familiengerichte is not None:
            angelegt = True
            async_add_entities([FamiliengerichteSensor(koordinator)])
        if not essen and any(heute.ist_essen(k) for k in koordinator.data.kalender):
            essen = True
            async_add_entities([EssenHeuteSensor(koordinator), EssenWocheSensor(koordinator)])

    neu()
    entry.async_on_unload(koordinator.async_add_listener(neu))


class FamiliengerichteSensor(FamilySyncEntity, SensorEntity):
    _attr_translation_key = "familiengerichte"
    _attr_icon = "mdi:silverware-fork-knife"
    # Bis zu 2000 Namen: zu groß für den Verlauf (16 kB je Zustand).
    _unrecorded_attributes = frozenset({"gerichte", "lieblinge"})

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|familiengerichte"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.familiengerichte is not None

    @property
    def native_value(self) -> int | None:
        fg = self.coordinator.familiengerichte
        return len(fg["gerichte"]) if fg else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        fg = self.coordinator.familiengerichte
        liste = gerichte.auswahl(fg["gerichte"]) if fg else []
        return {
            "gerichte": [g.get("title", "") for g in liste],
            "lieblinge": [g.get("title", "") for g in liste if g.get("favorite")],
        }


def topf_der_woche(k: FamilySyncKoordinator, woche: Any) -> list[dict[str, Any]]:
    """Der Topf einer Woche aus den Bereichen der Familie (`kind` `family`), die Home Assistant sieht."""
    aus: list[dict[str, Any]] = []
    for a in k.me.get("access", []):
        b = k.bereiche.get(a.get("id")) if a.get("kind") == "family" else None
        if b is not None:
            aus += heute.topf(b.datensaetze("mealpot"), woche, k.personen)
    return aus


class Tageswechsel(FamilySyncEntity, SensorEntity):
    """Schreibt den Zustand kurz nach Mitternacht neu, sonst zeigte „heute“ bis zum nächsten Lauf
    des Koordinators noch gestern."""

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()

        @callback
        def neu(_jetzt: Any) -> None:
            self.async_write_ha_state()

        self.async_on_remove(async_track_time_change(self.hass, neu, hour=0, minute=0, second=1))


class TermineSensor(Tageswechsel):
    """Termine eines Tages, `tag` 0 heute, 1 morgen. Nur Uhrzeit, Titel und Kalender."""

    _attr_icon = "mdi:calendar-today"
    _unrecorded_attributes = frozenset({"termine"})

    def __init__(self, koordinator: FamilySyncKoordinator, tag: int) -> None:
        super().__init__(koordinator)
        self._tag = tag
        self._attr_translation_key = "termine_heute" if tag == 0 else "termine_morgen"
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|{self._attr_translation_key}"

    def _termine(self) -> list[dict[str, Any]]:
        k = self.coordinator
        auswahl = k.config_entry.options.get(CONF_TERMIN_KALENDER)
        tag = dt_util.now().date() + timedelta(days=self._tag)
        return heute.termine_am(k.naechste, k.data.kalender, tag, dt_util.get_default_time_zone(), auswahl)

    @property
    def native_value(self) -> int:
        return len(self._termine())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        tag = dt_util.now().date() + timedelta(days=self._tag)
        return {"datum": tag.isoformat(), "termine": self._termine()}


class EssenHeuteSensor(Tageswechsel):
    """Was es heute gibt: die Gerichte aus den Kalendern „Essen“, als Text und als Liste."""

    _attr_translation_key = "essen_heute"
    _attr_icon = "mdi:silverware-fork-knife"
    _unrecorded_attributes = frozenset({"gerichte"})

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|essen_heute"

    def _gerichte(self) -> list[str]:
        k = self.coordinator
        return heute.essen_am(k.naechste, k.data.kalender, dt_util.now().date(), dt_util.get_default_time_zone())

    @property
    def native_value(self) -> str | None:
        g = self._gerichte()
        if not g:
            return None
        text = ", ".join(g)
        return text if len(text) <= 255 else text[:254] + "…"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"gerichte": self._gerichte()}


class EssenWocheSensor(Tageswechsel):
    """Die laufende Woche: je Tag die Gerichte, dazu was im Topf liegt und noch keinen Tag hat,
    für diese und die nächste Woche (dorthin legt „In den Topf“). Der Zustand ist die Zahl der
    Tage mit einem Gericht."""

    _attr_translation_key = "essen_woche"
    _attr_icon = "mdi:calendar-week"
    _unrecorded_attributes = frozenset({"tage", "topf", "topf_naechste"})

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|essen_woche"

    def _woche(self) -> dict[str, list[str]]:
        k = self.coordinator
        return heute.woche(k.naechste, k.data.kalender, dt_util.now().date(), dt_util.get_default_time_zone())

    @property
    def native_value(self) -> int:
        return sum(1 for g in self._woche().values() if g)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        montag = heute.montag(dt_util.now().date())
        return {
            "woche": montag.isoformat(),
            "tage": self._woche(),
            "topf": topf_der_woche(self.coordinator, montag),
            "topf_naechste": topf_der_woche(self.coordinator, montag + timedelta(days=7)),
        }
