"""Fehler für Nutzer in ihrer Sprache: Schlüssel unter `exceptions` in den Übersetzungen.

Home Assistant zeigt eine Ausnahme mit `translation_key` in der Sprache dessen, der vor dem
Bildschirm sitzt. `str(err)` ist immer Englisch, für das Protokoll. Wo ein Text in einen anderen
Text oder in eine gesprochene Antwort geht, holt `text` ihn in der gewünschten Sprache.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN


def fehler(schluessel: str, **platzhalter: Any) -> HomeAssistantError:
    """Ein Fehler zur Laufzeit, etwa der Server lehnt ab."""
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=schluessel,
        translation_placeholders={k: str(v) for k, v in platzhalter.items()} or None,
    )


def eingabe(schluessel: str, **platzhalter: Any) -> ServiceValidationError:
    """Ein Fehler in der Eingabe einer Aktion, etwa eine unbekannte Person."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=schluessel,
        translation_placeholders={k: str(v) for k, v in platzhalter.items()} or None,
    )


async def uebersetzen(
    hass: HomeAssistant, sprache: str | None, schluessel: str, platzhalter: dict[str, str] | None = None
) -> str:
    """Der Text eines Schlüssels in einer Sprache, sonst Englisch, sonst der Schlüssel."""
    for lang in dict.fromkeys((sprache or hass.config.language or "en", "en")):
        t = await async_get_translations(hass, lang, "exceptions", [DOMAIN])
        if text := t.get(f"component.{DOMAIN}.exceptions.{schluessel}.message"):
            try:
                return text.format(**(platzhalter or {}))
            except (KeyError, IndexError):
                return text
    return schluessel


async def text(hass: HomeAssistant, err: Exception, sprache: str | None = None) -> str:
    """Der Text eines Fehlers in einer Sprache, Vorgabe die Sprache von Home Assistant."""
    if isinstance(err, HomeAssistantError) and err.translation_domain == DOMAIN and err.translation_key:
        return await uebersetzen(hass, sprache, err.translation_key, err.translation_placeholders)
    return str(err)
