"""Auswahl für das Vorschlagen am Tablett (docs/HOME-ASSISTANT.md 12.1, L3 und L11).

- „Familiengericht“: die Familiengerichte, Lieblingsgerichte zuerst. Nichts gewählt, bis jemand
  wählt; nach „In den Topf“ wieder leer.
- „Wunsch von“: Zuhause oder eine Person der Familie, nie eine vertraute Person.

Beide gibt es nur, wenn Home Assistant die Familiengerichte sieht. Die Wahl hält der Koordinator,
der Knopf „In den Topf“ liest sie dort.
"""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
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
            async_add_entities([GerichtAuswahl(koordinator), WunschVon(koordinator)])

    neu()
    entry.async_on_unload(koordinator.async_add_listener(neu))


def titel(k: FamilySyncKoordinator) -> list[str]:
    """Die Titel der Familiengerichte ohne Doppel, Lieblingsgerichte zuerst."""
    fg = k.familiengerichte
    return list(dict.fromkeys(str(g.get("title", "")).strip() for g in gerichte.auswahl(fg["gerichte"]) if g.get("title"))) if fg else []


def personen(k: FamilySyncKoordinator) -> dict[str, str]:
    """Anzeigename -> Konto: Zuhause, dann die Familie ohne Vertraute, nach Namen."""
    aus = {k.name_von(k.konto) or "Zuhause": k.konto}
    mitglieder = gerichte.familie(k) or set()
    for konto in sorted(mitglieder, key=lambda x: (k.name_von(x) or x).casefold()):
        name = k.name_von(konto) or konto
        aus.setdefault(name if name not in aus else f"{name} ({konto})", konto)
    return aus


class GerichtAuswahl(FamilySyncEntity, SelectEntity):
    _attr_translation_key = "gericht"
    _attr_icon = "mdi:silverware-variant"

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|auswahl_gericht"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.familiengerichte is not None

    @property
    def options(self) -> list[str]:
        return titel(self.coordinator)

    @property
    def current_option(self) -> str | None:
        wahl = self.coordinator.auswahl_gericht
        return wahl if wahl in self.options else None

    async def async_select_option(self, option: str) -> None:
        self.coordinator.auswahl_gericht = option
        self.coordinator.auswahl_merken()


class WunschVon(FamilySyncEntity, SelectEntity):
    _attr_translation_key = "wunsch_von"
    _attr_icon = "mdi:account-heart"

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|auswahl_wunsch_von"

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.familiengerichte is not None

    @property
    def options(self) -> list[str]:
        return list(personen(self.coordinator))

    @property
    def current_option(self) -> str:
        k = self.coordinator
        for name, konto in personen(k).items():
            if konto == (k.auswahl_von or k.konto):
                return name
        return self.options[0]

    async def async_select_option(self, option: str) -> None:
        k = self.coordinator
        k.auswahl_von = personen(k).get(option)
        k.auswahl_merken()
