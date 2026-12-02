"""Reparaturen für Ping: Der Admin bestätigt einen geänderten Schlüssel (ping/docs/PING-PROTOKOLL.md
Abschnitt 12). Bis dahin schickt Home Assistant dieser Person nichts."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.repairs import RepairsFlow
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult


class SchluesselBestaetigen(RepairsFlow):
    def __init__(self, entry_id: str, konto: str) -> None:
        self.entry_id = entry_id
        self.konto = konto

    async def async_step_init(self, user_input: dict[str, str] | None = None) -> FlowResult:
        return await self.async_step_confirm()

    async def async_step_confirm(self, user_input: dict[str, str] | None = None) -> FlowResult:
        entry = self.hass.config_entries.async_get_entry(self.entry_id)
        if entry is None or entry.state is not ConfigEntryState.LOADED or entry.runtime_data.ping is None:
            return self.async_abort(reason="nicht_geladen")
        pflege = entry.runtime_data.ping
        if user_input is not None:
            await pflege.bestaetigen(self.konto)
            return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            description_placeholders={"name": entry.runtime_data.name_von(self.konto) or self.konto},
        )


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    data = data or {}
    return SchluesselBestaetigen(str(data.get("entry_id", "")), str(data.get("konto", "")))
