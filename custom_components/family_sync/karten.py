"""Die Karten für Dashboards (docs/HOME-ASSISTANT.md 12.2).

Eine Datei, ausgeliefert von Home Assistant selbst. Statische Pfade sind ohne Anmeldung lesbar,
darum steht hier genau diese eine Datei und nie ein Ordner. Sie enthält keine Daten der Familie.
"""

from __future__ import annotations

from pathlib import Path

from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration

from .const import DOMAIN

PFAD = "/family_sync/family-sync-karten.js"
DATEI = Path(__file__).parent / "karten" / "family-sync-karten.js"
ADRESSE = f"{DOMAIN}_karten"


async def ausliefern(hass: HomeAssistant) -> None:
    """Einmal je Lauf von Home Assistant. Ohne Frontend gibt es keine Karten, der Rest läuft."""
    if hass.http is None or "frontend" not in hass.config.components:
        return
    from homeassistant.components.http import StaticPathConfig

    await hass.http.async_register_static_paths([StaticPathConfig(PFAD, str(DATEI), True)])
    # Die Version in der Adresse, sonst hielte der Browser die Datei der alten Fassung fest.
    integration = await async_get_integration(hass, DOMAIN)
    hass.data[ADRESSE] = f"{PFAD}?v={integration.version}"


@callback
def anmelden(hass: HomeAssistant) -> None:
    """Das Frontend lädt die Datei, auch in der Fassung für ältere Browser (etwa iPadOS 17)."""
    if adresse := hass.data.get(ADRESSE):
        from homeassistant.components.frontend import add_extra_js_url

        add_extra_js_url(hass, adresse)
        add_extra_js_url(hass, adresse, es5=True)


@callback
def abmelden(hass: HomeAssistant) -> None:
    if adresse := hass.data.get(ADRESSE):
        from homeassistant.components.frontend import remove_extra_js_url

        remove_extra_js_url(hass, adresse)
        remove_extra_js_url(hass, adresse, es5=True)
