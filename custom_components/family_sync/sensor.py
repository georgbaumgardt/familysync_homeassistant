"""Sensor „Familiengerichte“ (docs/GERICHTE.md 3.7): Zahl der Familiengerichte, die Namen als
Attribut, Lieblingsgerichte zuerst. Es gibt ihn nur, wenn Home Assistant die Familiengerichte sieht
(`FamilySyncKoordinator.familiengerichte`). Kommen sie später, legt der Koordinator ihn nach.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import gerichte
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

    @callback
    def neu() -> None:
        nonlocal angelegt
        if not angelegt and koordinator.familiengerichte is not None:
            angelegt = True
            async_add_entities([FamiliengerichteSensor(koordinator)])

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
