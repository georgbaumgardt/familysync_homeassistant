"""Ping in Home Assistant: Speicher, Pflege, Reparaturen und Fehlertexte um den PingDienst
(docs/HOME-ASSISTANT.md 8, ping/docs/PING-PROTOKOLL.md Abschnitt 12).

Ping darf die Einrichtung nie scheitern lassen: Fehler landen im Protokoll, nur eine Abmeldung geht
weiter. Der Schlüssel `A` liegt im Speicher von Home Assistant (`.storage`), nie in der Diagnose.
"""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.storage import Store

from .api import Abgemeldet, FamilySyncFehler, NichtErreichbar
from .const import DOMAIN, LOGGER
from .fehler import fehler
from .fehler import text as fehler_text
from .ping_dienst import PingDienst, PingFehler
from .ping_kern import KryptoFehler

if TYPE_CHECKING:
    from .coordinator import FamilySyncKoordinator

# Karten und eigene Karte höchstens so oft prüfen, Unterhaltungen bei jedem Wecken.
KARTEN_S = 300


class HausSpeicher:
    """Der Speicher von Home Assistant für den PingDienst."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.store: Store[dict[str, Any]] = Store(hass, 1, speicher_name(entry_id), private=True)

    async def laden(self) -> dict[str, Any] | None:
        return await self.store.async_load()

    async def sichern(self, daten: dict[str, Any]) -> None:
        await self.store.async_save(daten)


def speicher_name(entry_id: str) -> str:
    return f"{DOMAIN}.ping.{entry_id}"


async def speicher_loeschen(hass: HomeAssistant, entry_id: str) -> None:
    await Store(hass, 1, speicher_name(entry_id), private=True).async_remove()


class PingPflege:
    """Startet den Dienst, hält ihn aktuell und spiegelt geänderte Schlüssel als Reparaturen."""

    def __init__(self, k: FamilySyncKoordinator, dienst: PingDienst) -> None:
        self.k = k
        self.dienst = dienst
        self.gestartet = False
        self._karten_zuletzt = float("-inf")
        self._sperre = asyncio.Lock()

    @property
    def hass(self) -> HomeAssistant:
        return self.k.hass

    @property
    def entry_id(self) -> str:
        return self.k.config_entry.entry_id

    async def pflegen(self, nur_unterhaltungen: bool = False) -> None:
        """Nach jedem Lesen und jedem Wecken, nie zweimal zugleich. Nur eine Abmeldung geht weiter:
        Ping darf Kalender und Einkauf nie aufhalten."""
        async with self._sperre:
            try:
                await self._pflegen(nur_unterhaltungen)
            except Abgemeldet:
                raise
            except (FamilySyncFehler, NichtErreichbar, KryptoFehler, PingFehler) as err:
                LOGGER.warning("Ping: Abgleich gescheitert: %s", err)
            except Exception:  # noqa: BLE001 - etwa eine kaputte Antwort des Servers
                LOGGER.warning("Ping: Abgleich gescheitert", exc_info=True)
            finally:
                self.reparaturen()

    async def _pflegen(self, nur_unterhaltungen: bool) -> None:
        if not self.gestartet:
            # Ohne Ping am Server (ältere Fassung, Familie ohne Ping) bei jedem Abgleich neu
            # versuchen, sobald es kommt, richtet Home Assistant es ein.
            if nur_unterhaltungen:
                return
            await self.dienst.start()
            self.gestartet = self.dienst.zustand != "aus"
            nur_unterhaltungen = False
        if not self.dienst.bereit:
            return
        if not nur_unterhaltungen and time.monotonic() - self._karten_zuletzt > KARTEN_S:
            await self.dienst.eigene_karte_pruefen()
            if self.dienst.zustand == "aus":
                self.gestartet = False
                return
            await self.dienst.karten_abgleichen()
            self._karten_zuletzt = time.monotonic()
        await self.dienst.abgleichen()

    def reparaturen(self) -> None:
        """Je geändertem Schlüssel eine Reparatur, die der Admin bestätigt, und eine, wenn eine
        andere Einrichtung das Hauskonto übernommen hat."""
        registry = ir.async_get(self.hass)
        soll: set[str] = set()
        if self.gestartet:
            for konto in self.dienst.geaenderte():
                issue = f"ping_schluessel_{self.entry_id}_{konto}"
                soll.add(issue)
                ir.async_create_issue(
                    self.hass, DOMAIN, issue, is_fixable=True, is_persistent=False,
                    severity=ir.IssueSeverity.WARNING, translation_key="ping_schluessel",
                    translation_placeholders={"name": self.k.name_von(konto) or konto},
                    data={"entry_id": self.entry_id, "konto": konto},
                )
            if self.dienst.zustand == "abgeloest":
                issue = f"ping_abgeloest_{self.entry_id}"
                soll.add(issue)
                ir.async_create_issue(
                    self.hass, DOMAIN, issue, is_fixable=False, is_persistent=False,
                    severity=ir.IssueSeverity.ERROR, translation_key="ping_abgeloest",
                )
        for (domain, issue), _ in list(registry.issues.items()):
            if domain == DOMAIN and issue.startswith(("ping_schluessel_" + self.entry_id, "ping_abgeloest_" + self.entry_id)) and issue not in soll:
                ir.async_delete_issue(self.hass, DOMAIN, issue)

    async def bestaetigen(self, konto: str) -> None:
        await self.dienst.geaendert_annehmen(konto)
        self.reparaturen()


PING_GRUENDE = {
    "aus": "ping_aus",
    "abgeloest": "ping_abgeloest",
    "karteFehlt": "ping_karte_fehlt",
    "weg": "ping_weg",
    "karteGeaendert": "ping_karte_geaendert",
    "zuViele": "ping_zu_viele",
    "keineEpoche": "ping_keine_epoche",
    "fremd": "ping_fremd",
}


def fehler_von(err: Exception, name: str | None = None) -> HomeAssistantError:
    """Was die Aktion oder Benachrichtigung dem Nutzer sagt, als übersetzter Fehler."""
    if isinstance(err, PingFehler):
        schluessel = PING_GRUENDE.get(err.grund)
        if schluessel is None:
            return fehler("ping_unbekannt", grund=err.grund)
        if err.grund == "zuViele":
            return fehler(schluessel, grenze=str(err.grenze))
        return fehler(schluessel, name=name or err.konto or "")
    if isinstance(err, Abgemeldet):
        return fehler("abgemeldet")
    if isinstance(err, NichtErreichbar):
        return fehler("nicht_erreichbar")
    if isinstance(err, KryptoFehler):
        return fehler("ping_krypto", grund=err.grund)
    if isinstance(err, FamilySyncFehler):
        return fehler("ping_abgelehnt", grund=str(err))
    if isinstance(err, HomeAssistantError):
        return err
    return HomeAssistantError(str(err))


async def senden(
    k: FamilySyncKoordinator,
    an: list[str] | None,
    gruppe: str | None,
    text: str | dict[str, Any],
    gericht: str | None = None,
    nur: set[str] | None = None,
) -> None:
    """An Personen (je eine Unterhaltung zu zweit) oder an eine Gruppe von Zuhause. `text` ist eine
    Nachricht oder ein fertiger Inhalt (die Karte eines Familiengerichts). Mit `gericht` sagt ein
    Fehler, dass das Gericht im Topf liegt, nur die Nachricht nicht ging."""
    try:
        await _senden(k, an, gruppe, text, nur)
    except HomeAssistantError as err:
        if gericht is None:
            raise
        grund = await fehler_text(k.hass, err)
        raise fehler("topf_ping_gescheitert", gericht=gericht, grund=grund) from err


async def _senden(
    k: FamilySyncKoordinator,
    an: list[str] | None,
    gruppe: str | None,
    text: str | dict[str, Any],
    nur: set[str] | None,
) -> None:
    pflege = k.ping
    if pflege is None:
        raise fehler_von(PingFehler("aus"))
    inhalt = {"t": "text", "text": text} if isinstance(text, str) else text
    try:
        if gruppe is not None:
            await pflege.dienst.inhalt_an_gruppe(gruppe, inhalt, nur)
        for konto in an or []:
            await pflege.dienst.inhalt_an_person(konto, inhalt)
    except Abgemeldet as err:
        k.config_entry.async_start_reauth(k.hass)
        raise fehler_von(err) from err
    except (PingFehler, NichtErreichbar, KryptoFehler, FamilySyncFehler) as err:
        name = k.name_von(err.konto) if isinstance(err, PingFehler) else None
        pflege.reparaturen()
        raise fehler_von(err, name) from err


def nachricht(text: str, titel: str | None) -> str:
    """Titel und Text als eine Nachricht `text` (docs/HOME-ASSISTANT.md 8.6)."""
    return f"{titel}\n{text}" if titel else text
