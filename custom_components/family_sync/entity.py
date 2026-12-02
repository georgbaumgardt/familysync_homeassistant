"""Gemeinsames der Entitäten: ein Gerät je Einrichtung."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_SERVER, DOMAIN
from .coordinator import FamilySyncKoordinator


class FamilySyncEntity(CoordinatorEntity[FamilySyncKoordinator]):
    _attr_has_entity_name = True

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        entry = koordinator.config_entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or entry.entry_id)},
            name=f"Family Sync {entry.title}",
            manufacturer="Family Sync",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=f"{entry.data[CONF_SERVER]}/app/",
        )
