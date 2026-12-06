"""Je Person mit Ping und je Gruppe von Zuhause eine Benachrichtigung (docs/HOME-ASSISTANT.md 8.6).

Die Unterhaltung entsteht beim ersten Senden. Titel und Text gehen als eine Nachricht `text`.
"""

from __future__ import annotations

from homeassistant.components.notify import NotifyEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ping
from .const import CONF_GRUPPEN
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .entity import FamilySyncEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilySyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    koordinator = entry.runtime_data
    bekannt: set[str] = set()
    async_add_entities(
        PingAnGruppe(koordinator, schluessel, name)
        for schluessel, name in entry.options.get(CONF_GRUPPEN, {}).items()
    )

    @callback
    def neue() -> None:
        if koordinator.ping is None:
            return
        dazu = []
        for konto in koordinator.ping.dienst.personen:
            if konto not in bekannt:
                bekannt.add(konto)
                dazu.append(PingAnPerson(koordinator, konto))
        if dazu:
            async_add_entities(dazu)

    neue()
    entry.async_on_unload(koordinator.async_add_listener(neue))


def uid_person(entry: FamilySyncConfigEntry, konto: str) -> str:
    return f"{entry.unique_id or entry.entry_id}/ping/person/{konto}"


def uid_gruppe(entry: FamilySyncConfigEntry, schluessel: str) -> str:
    return f"{entry.unique_id or entry.entry_id}/ping/gruppe/{schluessel}"


class PingEntitaet(FamilySyncEntity, NotifyEntity):
    @property
    def available(self) -> bool:
        p = self.coordinator.ping
        return super().available and p is not None and p.dienst.bereit


class PingAnPerson(PingEntitaet):
    """Zuhause an eine Person, in der Unterhaltung zu zweit."""

    _attr_translation_key = "person"

    def __init__(self, koordinator: FamilySyncKoordinator, konto: str) -> None:
        super().__init__(koordinator)
        self.konto = konto
        self._attr_unique_id = uid_person(koordinator.config_entry, konto)
        self._attr_translation_placeholders = {"name": koordinator.name_von(konto) or konto}

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await ping.senden(self.coordinator, [self.konto], None, ping.nachricht(message, title))


class PingAnGruppe(PingEntitaet):
    """Zuhause an eine Gruppe aus den Optionen."""

    _attr_translation_key = "gruppe"

    def __init__(self, koordinator: FamilySyncKoordinator, schluessel: str, name: str) -> None:
        super().__init__(koordinator)
        self.schluessel = schluessel
        self._attr_unique_id = uid_gruppe(koordinator.config_entry, schluessel)
        self._attr_translation_placeholders = {"name": name}

    @property
    def extra_state_attributes(self) -> dict[str, list[str]]:
        p = self.coordinator.ping
        konten = p.dienst.gruppe_mitglieder(self.schluessel) if p else []
        return {"personen": [self.coordinator.name_von(k) or k for k in konten]}

    async def async_send_message(self, message: str, title: str | None = None) -> None:
        await ping.senden(self.coordinator, None, self.schluessel, ping.nachricht(message, title))
