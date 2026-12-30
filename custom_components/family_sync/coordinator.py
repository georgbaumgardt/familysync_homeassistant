"""Ein Koordinator je Einrichtung: liest Konto, Kalender und Einkauf, wartet auf Änderungen
mit `GET /v0/wait`, schreibt Einkauf mit `push` (docs/HOME-ASSISTANT.md 6 und 7) und pflegt
Ping (8)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryError,
    HomeAssistantError,
)
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import abgleich
from .abgleich import Aenderung, Bereich, Uhr
from .api import Abgemeldet, FamilySyncApi, FamilySyncFehler, NichtErreichbar
from .const import (
    CONF_ANTWORTEN,
    CONF_GRUPPEN,
    CONF_JE_STUNDE,
    CONF_KNOTEN,
    DOMAIN,
    EREIGNIS_ANTWORT,
    JE_STUNDE_VORGABE,
    LOGGER,
    NAECHSTE_TAGE,
)

AUSWAHL_SEKUNDEN = 300
from .fehler import fehler
from .ping import HausSpeicher, PingPflege
from .ping_dienst import PingDienst

type FamilySyncConfigEntry = ConfigEntry[FamilySyncKoordinator]


@dataclass
class Stand:
    """Was die Entitäten lesen. Die Daten selbst hält der Koordinator."""

    kalender: list[dict[str, Any]]
    listen: dict[str, tuple[str, dict[str, Any]]]  # Kennung der Liste -> (Bereich, Liste)


class FamilySyncKoordinator(DataUpdateCoordinator[Stand]):
    """Liest nach jedem Wecken, spätestens alle 15 Minuten."""

    config_entry: FamilySyncConfigEntry

    def __init__(self, hass: HomeAssistant, entry: FamilySyncConfigEntry, api: FamilySyncApi) -> None:
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=15),
        )
        self.api = api
        self.uhr = Uhr(entry.data[CONF_KNOTEN])
        self.me: dict[str, Any] = {}
        self.personen: dict[str, str] = {}
        self.kalender_stand: str | None = None
        self._kalender: list[dict[str, Any]] = []
        self.naechste: list[dict[str, Any]] = []
        self.naechste_bis: Any = None
        self.bereiche: dict[str, Bereich] = {}
        self._schreiben = asyncio.Lock()
        # Mit „Erledigte entfernen“ ausgeblendet, für die Listen und „Alle Einkäufe“ gemeinsam.
        self.ausgeblendet: set[str] = set()
        self.ping: PingPflege | None = None
        # Antwort von GET /v0/familiengerichte, nur wenn es sie für Home Assistant gibt.
        self.familiengerichte: dict[str, Any] | None = None
        # Die Wahl am Tablett für „In den Topf“ (select.py, button.py), nur im Speicher.
        self.auswahl_gericht: str | None = None
        self.auswahl_von: str | None = None
        self._auswahl_ende: Callable[[], None] | None = None
        entry.async_on_unload(self._auswahl_abbrechen)

    # Konto und Rechte

    @property
    def konto(self) -> str:
        return self.me.get("user", "")

    @property
    def einkauf_stand(self) -> str:
        """`frei`, `lesen` oder `aus` (Abschnitt 45). Ohne Einkauf am Server `aus`."""
        if not self.me.get("einkauf"):
            return "aus"
        return self.me.get("einkaufStand") or "frei"

    def zugriff(self, space: str) -> dict[str, Any] | None:
        return next((a for a in self.me.get("access", []) if a.get("id") == space), None)

    def darf_schreiben(self, space: str) -> bool:
        a = self.zugriff(space)
        return bool(a and (a.get("write") or a.get("mode") == "write")) and self.einkauf_stand == "frei"

    def nur_abhaken(self, liste: dict[str, Any]) -> bool:
        """„Nur ich ändere“: Home Assistant ist weder Besitzer noch Admin."""
        return liste.get("editors") == "owner" and liste.get("owner") != self.konto

    def darf_eintragen(self, space: str, liste: dict[str, Any]) -> bool:
        return self.darf_schreiben(space) and not self.nur_abhaken(liste)

    def name_von(self, konto: str | None) -> str | None:
        if not konto:
            return None
        return self.personen.get(konto, konto)

    # Lesen

    async def _async_update_data(self) -> Stand:
        try:
            await self._lesen()
            await self._ping_pflegen()
        except Abgemeldet as err:
            raise ConfigEntryAuthFailed(translation_domain=DOMAIN, translation_key="abgemeldet") from err
        except NichtErreichbar as err:
            raise UpdateFailed(translation_domain=DOMAIN, translation_key="nicht_erreichbar") from err
        except FamilySyncFehler as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="server_fehler", translation_placeholders={"grund": str(err)}
            ) from err
        return self._stand()

    async def _lesen(self) -> None:
        me = await self.api.me()
        if me.get("art") != "haus":
            raise ConfigEntryError(translation_domain=DOMAIN, translation_key="zu_alt")
        self.me = me
        self.uhr.server_zeit(me.get("now"))
        self.personen = await self.api.personen()

        kal = await self.api.kalender()
        self._kalender = kal.get("kalender", [])
        jetzt = dt_util.utcnow()
        if kal.get("stand") != self.kalender_stand or self.naechste_bis is None or self.naechste_bis < jetzt + timedelta(days=1):
            # Ab gestern, mindestens ab Montag dieser Woche: Der Sensor „Essen diese Woche“ zeigt
            # die ganze Woche (docs/HOME-ASSISTANT.md 12.1, L4).
            heute = dt_util.now().date()
            montag = dt_util.start_of_local_day(heute - timedelta(days=heute.weekday()))
            von = min(jetzt - timedelta(days=1), dt_util.as_utc(montag))
            bis = jetzt + timedelta(days=NAECHSTE_TAGE)
            t = await self.api.termine(von, bis, str(self.hass.config.time_zone))
            self.naechste = t.get("termine", [])
            self.naechste_bis = bis
            self.kalender_stand = kal.get("stand")

        if self.einkauf_stand == "aus":
            self.bereiche = {}
            self.familiengerichte = None
            return
        await self._familiengerichte_lesen()
        spaces = [a["id"] for a in me.get("access", []) if a.get("id")]
        for space in list(self.bereiche):
            if space not in spaces:
                del self.bereiche[space]
        for space in spaces:
            await self._pull(space)

    async def _familiengerichte_lesen(self) -> None:
        """Die Namen der Familiengerichte (docs/GERICHTE.md 3.7). Es gibt sie nur mit dem Schalter
        in `/v0/me`, aktiv und im Bereich der Familie, den Home Assistant sieht. Sonst None."""
        if not self.me.get("familiengerichte"):
            self.familiengerichte = None
            return
        try:
            fg = await self.api.familiengerichte(dt_util.now().date().isoformat())
        except Abgemeldet:
            raise
        except FamilySyncFehler as err:
            if err.status in (403, 404):
                self.familiengerichte = None  # Bereich der Familie nicht freigegeben oder Server ohne
            else:
                # Wie Ping: Kalender und Einkauf laufen weiter, die Liste bleibt, wie sie war.
                LOGGER.warning("Familiengerichte: Lesen gescheitert: %s", err)
            return
        except NichtErreichbar as err:
            LOGGER.warning("Familiengerichte: Lesen gescheitert: %s", err)
            return
        space = fg.get("space") if isinstance(fg, dict) else None
        ok = bool(space and fg.get("aktiv") and self.zugriff(space) and isinstance(fg.get("gerichte"), list))
        self.familiengerichte = fg if ok else None

    async def _pull(self, space: str) -> None:
        b = self.bereiche.setdefault(space, Bereich())
        while True:
            try:
                r = await self.api.einkauf_pull(space, b.seq)
            except FamilySyncFehler as err:
                if err.status in (403, 404):  # Bereich weg oder Einkauf am Server aus
                    self.bereiche.pop(space, None)
                    return
                raise
            if b.epoch is not None and r.get("epoch") != b.epoch:
                # Neuer Datenbestand (Abschnitt 5): neu lesen.
                b = self.bereiche[space] = Bereich()
                continue
            b.epoch = r.get("epoch")
            changes = r.get("changes", [])
            for c in changes:
                self.uhr.empfange(c.get("ts", ""))
            b.anwenden(changes)
            b.seq = r.get("seq", b.seq)
            if not r.get("more"):
                return

    async def _ping_pflegen(self) -> None:
        """Ping, sobald das Konto eine Familie hat. Scheitert Ping, lesen Kalender und Einkauf weiter."""
        familie = self.me.get("family")
        if self.ping is None and familie and self.konto:
            entry_id = self.config_entry.entry_id
            je_stunde = int(self.config_entry.options.get(CONF_JE_STUNDE, JE_STUNDE_VORGABE))
            dienst = PingDienst(self.api, HausSpeicher(self.hass, entry_id), self.konto, familie, je_stunde=je_stunde)
            dienst.bei_text = self._antwort
            dienst.melden = self.config_entry.options.get(CONF_ANTWORTEN, "aus")
            self.ping = PingPflege(self, dienst)
        if self.ping is not None:
            await self.ping.pflegen()

    @callback
    def auswahl_merken(self) -> None:
        """Nach einer Wahl am Tablett: Nach fünf Minuten ohne „In den Topf“ ist sie vergessen,
        damit der Nächste nicht im Namen der Person davor wünscht."""
        self._auswahl_abbrechen()
        self._auswahl_ende = async_call_later(self.hass, AUSWAHL_SEKUNDEN, self._auswahl_vergessen)
        self.async_update_listeners()

    @callback
    def auswahl_vergessen(self) -> None:
        self._auswahl_abbrechen()
        self.auswahl_gericht = None
        self.auswahl_von = None
        self.async_update_listeners()

    @callback
    def _auswahl_vergessen(self, _jetzt: Any) -> None:
        self._auswahl_ende = None
        self.auswahl_vergessen()

    @callback
    def _auswahl_abbrechen(self) -> None:
        if self._auswahl_ende is not None:
            self._auswahl_ende()
            self._auswahl_ende = None

    @callback
    def _antwort(self, n: dict[str, Any]) -> None:
        """Eine Antwort in Ping als Ereignis (docs/HOME-ASSISTANT.md 12.1, L6). Der Text geht nur
        auf den Bus, nur wenn in den Optionen eingeschaltet. Die Integration hält ihn nicht fest,
        der Rekorder schon, siehe README."""
        gruppen = self.config_entry.options.get(CONF_GRUPPEN, {})
        self.hass.bus.async_fire(EREIGNIS_ANTWORT, {
            "config_entry_id": self.config_entry.entry_id,
            "konto": n["konto"],
            "name": self.name_von(n["konto"]),
            "text": n["text"],
            "gruppe": gruppen.get(n["gruppe"]) if n.get("gruppe") else None,
            "gesendet": dt_util.utc_from_timestamp(n["gesendet"] / 1000).isoformat(),
        })

    def _stand(self) -> Stand:
        listen: dict[str, tuple[str, dict[str, Any]]] = {}
        for space, b in self.bereiche.items():
            for ident, liste in abgleich.listen(b).items():
                listen[ident] = (space, liste)
        listen = dict(sorted(listen.items(), key=lambda p: abgleich.listenfolge(p[0], p[1][1])))
        return Stand(kalender=list(self._kalender), listen=listen)

    # Warten

    async def warten(self) -> None:
        """Hält `GET /v0/wait` offen und liest nach, sobald sich etwas ändert."""
        seq: str | None = None
        einkauf: str | None = None
        ping: str | None = None
        pause = 5
        while True:
            try:
                r = await self.api.warten(seq, einkauf, ping)
                pause = 5
            except Abgemeldet:
                self.config_entry.async_start_reauth(self.hass)
                return
            except (NichtErreichbar, FamilySyncFehler) as err:
                LOGGER.debug("Warten gescheitert: %s, nächster Versuch in %s s", err, pause)
                await asyncio.sleep(pause)
                pause = min(pause * 2, 300)
                seq = einkauf = ping = None
                continue
            neu_seq, neu_einkauf, neu_ping = r.get("seq"), r.get("einkauf"), r.get("ping")
            if seq is not None and (neu_seq != seq or neu_einkauf != einkauf):
                await self.async_refresh()
                await asyncio.sleep(1)  # höchstens einmal je Sekunde (docs/HOME-ASSISTANT.md 11)
            elif seq is not None and neu_ping != ping and self.ping is not None:
                # Nur Ping, etwa nach dem eigenen Senden: nur die Unterhaltungen.
                try:
                    await self.ping.pflegen(nur_unterhaltungen=True)
                except Abgemeldet:
                    self.config_entry.async_start_reauth(self.hass)
                    return
                await asyncio.sleep(1)
            seq, einkauf, ping = neu_seq, neu_einkauf, neu_ping

    # Schreiben

    async def schreiben(self, space: str, aenderungen: list[Aenderung]) -> None:
        """Stempelt die Änderungen, sendet sie und übernimmt sie in den eigenen Stand."""
        if not aenderungen:
            return
        if not self.darf_schreiben(space):
            raise fehler("liste_ohne_schreiben")
        async with self._schreiben:
            for versuch in range(2):
                changes = [
                    {"table": t, "id": i, "field": f, "value": v, "ts": self.uhr.stempel()}
                    for t, i, f, v in aenderungen
                ]
                try:
                    r = await self.api.einkauf_push(space, changes)
                    break
                except Abgemeldet as err:
                    self.config_entry.async_start_reauth(self.hass)
                    raise fehler("abgemeldet") from err
                except NichtErreichbar as err:
                    raise fehler("nicht_erreichbar") from err
                except FamilySyncFehler as err:
                    if err.status == 409 and err.fehler == "clock" and versuch == 0:
                        # Uhr nach dem Server stellen und neu stempeln (Abschnitt 4).
                        self.uhr.nach_server(err.daten.get("now"))
                        continue
                    await self.async_request_refresh()
                    raise _fehler(err) from err
            self.uhr.server_zeit(r.get("now"))
            self.bereiche.setdefault(space, Bereich()).anwenden(changes)
        self.async_set_updated_data(self._stand())


def _fehler(err: FamilySyncFehler) -> HomeAssistantError:
    schluessel = {
        "readonly": "nur_lesen",
        "chef": "nur_kuechenchef",
        "einkauf": "einkauf_nur_lesen",
        "owner": "nur_besitzer_oder_admin",
    }.get(err.fehler or "")
    if schluessel:
        return fehler(schluessel)
    if err.status == 404:
        return fehler("einkauf_aus")
    return fehler("aenderung_abgelehnt", grund=str(err))
