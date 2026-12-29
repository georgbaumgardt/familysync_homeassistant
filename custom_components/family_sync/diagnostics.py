"""Diagnose ohne Geheimnisse und ohne Namen: Adresse, Art der Bereiche, Zahlen, nie das Token.

Die Datei hängt an öffentlichen Issues. Der Familienname und die frei gewählten Namen der Bereiche
fehlen deshalb ganz.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .const import CONF_SERVER
from .coordinator import FamilySyncConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FamilySyncConfigEntry
) -> dict[str, Any]:
    k = entry.runtime_data
    return {
        "server": entry.data[CONF_SERVER],
        "art": k.me.get("art"),
        "einkauf": k.einkauf_stand,
        "bereiche": [
            {"kind": a.get("kind"), "mode": a.get("mode")} for a in k.me.get("access", [])
        ],
        "kalender": len(k.data.kalender) if k.data else 0,
        "listen": len(k.data.listen) if k.data else 0,
        "termine_im_fenster": len(k.naechste),
        # Ping ohne Schlüssel, Epochen und Kennungen: nur Zustand und Zahlen.
        "ping": None if k.ping is None else {
            "zustand": k.ping.dienst.zustand,
            "generation": k.ping.dienst.generation,
            "personen_mit_ping": len(k.ping.dienst.personen),
            "unterhaltungen": len(k.ping.dienst.d.get("unterh", {})),
            "gruppen": len(k.ping.dienst.d.get("gruppen", {})),
            "geaenderte_schluessel": len(k.ping.dienst.geaenderte()),
        },
    }
