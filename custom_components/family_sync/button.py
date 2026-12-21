"""Knopf „In den Topf“ (docs/HOME-ASSISTANT.md 12.1, L3): legt das gewählte Familiengericht als
Wunsch in den Topf der nächsten Woche, mit „Wunsch von“, und leert danach die Wahl von Gericht und Person.
"""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import gerichte
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .entity import FamilySyncEntity
from .fehler import eingabe

PARALLEL_UPDATES = 1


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
            async_add_entities([InDenTopf(koordinator)])

    neu()
    entry.async_on_unload(koordinator.async_add_listener(neu))


class InDenTopf(FamilySyncEntity, ButtonEntity):
    _attr_translation_key = "in_den_topf"
    _attr_icon = "mdi:pot-steam"

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|in_den_topf"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.familiengerichte is not None

    async def async_press(self) -> None:
        k = self.coordinator
        if not k.auswahl_gericht:
            raise eingabe("kein_gericht")
        von = k.auswahl_von if k.auswahl_von and k.auswahl_von != k.konto else None
        await gerichte.vorschlagen(k, k.auswahl_gericht, von=von)
        # Beides zurück, damit der nächste Wunsch nicht still im Namen derselben Person geht.
        k.auswahl_vergessen()
