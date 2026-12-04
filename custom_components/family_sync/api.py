"""Die Schnittstelle des Servers für Home Assistant (docs/SYNC-PROTOKOLL.md Abschnitt 49).

Nur die Pfade, die ein Token der Art `haus` darf: Gerätecode, `GET /v0/me`, `POST /v0/logout`,
`GET /v0/wait`, `GET /v0/people`, `GET /v0/haus/kalender`, `GET /v0/haus/termine`,
`pull`/`push` unter `/v0/einkauf/`, `GET /v0/familiengerichte` und seit H3 die Pfade von Ping
für Karten, Unterhaltungen, Epochen und Nachrichten (ping/docs/PING-PROTOKOLL.md Abschnitte 8
und 12).
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any
from urllib.parse import quote, urlsplit

import aiohttp

from .const import GERAET

WARTEN_S = 25


class FamilySyncFehler(Exception):
    """Ein Fehler des Servers mit Status und Fehlerkennung."""

    def __init__(self, status: int, fehler: str | None = None, daten: dict[str, Any] | None = None) -> None:
        super().__init__(f"{status} {fehler or ''}".strip())
        self.status = status
        self.fehler = fehler
        self.daten = daten or {}


class Abgemeldet(FamilySyncFehler):
    """401: Token ungültig, Gerät entfernt oder abgelaufen."""


class NichtErreichbar(Exception):
    """Keine Verbindung zum Server."""


def pruefe_adresse(adresse: str) -> str | None:
    """Die Adresse des Servers ohne Schrägstrich am Ende, None wenn sie nicht taugt. Ohne TLS
    nur für localhost (Abschnitt 14)."""
    a = adresse.strip().rstrip("/")
    try:
        teile = urlsplit(a)
    except ValueError:
        return None
    if not teile.hostname or teile.query or teile.fragment:
        return None
    if teile.scheme == "https":
        return a
    if teile.scheme == "http" and teile.hostname in ("localhost", "127.0.0.1", "::1"):
        return a
    return None


def rfc3339(zeit: datetime) -> str:
    """Ein Zeitpunkt in Weltzeit nach RFC 3339, wie `von` und `bis` ihn brauchen."""
    return zeit.astimezone().isoformat(timespec="seconds")


class FamilySyncApi:
    """Ein Client für einen Server und, nach der Anmeldung, ein Token."""

    def __init__(self, session: aiohttp.ClientSession, server: str, token: str | None = None) -> None:
        self.session = session
        self.server = server
        self.token = token

    async def _anfrage(
        self,
        methode: str,
        pfad: str,
        body: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        zeit: float = 30,
        erlaubt: tuple[int, ...] = (),
    ) -> tuple[int, Any]:
        kopf = {"Accept": "application/json"}
        if self.token:
            kopf["Authorization"] = "Bearer " + self.token
        try:
            async with self.session.request(
                methode,
                self.server + pfad,
                json=body,
                params=params,
                headers=kopf,
                timeout=aiohttp.ClientTimeout(total=zeit),
            ) as antwort:
                try:
                    daten = await antwort.json(content_type=None)
                except (ValueError, aiohttp.ContentTypeError):
                    daten = None
                status = antwort.status
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise NichtErreichbar(str(err)) from err
        if 200 <= status < 300 or status in erlaubt:
            return status, daten
        fehler = daten.get("error") if isinstance(daten, dict) else None
        if status == 401:
            raise Abgemeldet(status, fehler)
        raise FamilySyncFehler(status, fehler, daten if isinstance(daten, dict) else None)

    # Gerätecode (Abschnitte 27 und 49)

    async def geraetecode(self) -> dict[str, Any]:
        """Startet einen Gerätecode der Art `haus`: `user_code`, `poll`, `expires`, `interval`."""
        _, daten = await self._anfrage("POST", "/v0/devicecode", {"device": GERAET, "art": "haus"})
        return daten

    async def abholen(self, poll: str) -> dict[str, Any] | None:
        """Fragt nach dem Token. None, solange niemand bestätigt hat (428)."""
        status, daten = await self._anfrage(
            "POST", "/v0/devicecode/token", {"poll": poll}, erlaubt=(428,)
        )
        return None if status == 428 else daten

    # Konto

    async def me(self) -> dict[str, Any]:
        _, daten = await self._anfrage("GET", "/v0/me")
        return daten

    async def abmelden(self) -> None:
        await self._anfrage("POST", "/v0/logout", erlaubt=(401,))

    async def personen(self) -> dict[str, str]:
        _, daten = await self._anfrage("GET", "/v0/people")
        return {p["user"]: p.get("display") or p["user"] for p in daten.get("people", [])}

    async def warten(self, seq: str | None, einkauf: str | None, ping: str | None = None) -> dict[str, Any]:
        """Wartet bis zu 25 Sekunden auf eine Änderung (Abschnitt 21)."""
        params: dict[str, str] = {}
        if seq is not None:
            params["seq"] = seq
            params["timeout"] = str(WARTEN_S)
        if einkauf is not None:
            params["einkauf"] = einkauf
        if ping is not None:
            params["ping"] = ping
        _, daten = await self._anfrage("GET", "/v0/wait", params=params, zeit=WARTEN_S + 15)
        return daten

    # Kalender

    async def kalender(self) -> dict[str, Any]:
        _, daten = await self._anfrage("GET", "/v0/haus/kalender")
        return daten

    async def termine(
        self, von: datetime, bis: datetime, zone: str, kalender: str | None = None
    ) -> dict[str, Any]:
        params = {"von": rfc3339(von), "bis": rfc3339(bis), "zone": zone}
        if kalender:
            params["kalender"] = kalender
        _, daten = await self._anfrage("GET", "/v0/haus/termine", params=params)
        return daten

    # Einkauf (Abschnitt 45)

    async def einkauf_pull(self, space: str, after: int) -> dict[str, Any]:
        _, daten = await self._anfrage(
            "GET",
            f"/v0/einkauf/{quote(space, safe='')}/pull",
            params={"after": str(after), "limit": "1000"},
        )
        return daten

    async def einkauf_push(self, space: str, changes: list[dict[str, Any]]) -> dict[str, Any]:
        _, daten = await self._anfrage(
            "POST", f"/v0/einkauf/{quote(space, safe='')}/push", {"changes": changes}
        )
        return daten

    # Familiengerichte (Abschnitt 45 und 49, „Familiengerichte“)

    async def familiengerichte(self, heute: str) -> dict[str, Any]:
        """`{space, aktiv, gerichte: [{id, title, favorite, last}]}` für die Familie des Hauskontos."""
        _, daten = await self._anfrage("GET", "/v0/familiengerichte", params={"heute": heute})
        return daten

    # Ping (ping/docs/PING-PROTOKOLL.md Abschnitt 8)

    async def ping_karte(self) -> dict[str, Any]:
        """Die eigenen Karten. `404 karte` ohne Karte, `404 not-found` ohne Ping."""
        _, daten = await self._anfrage("GET", "/v0/ping/card")
        return daten

    async def ping_karte_ablegen(self, body: dict[str, Any]) -> None:
        await self._anfrage("PUT", "/v0/ping/card", body)

    async def ping_karten(self, familie: str) -> list[dict[str, Any]]:
        _, daten = await self._anfrage("GET", "/v0/ping/cards", params={"family": familie})
        return daten.get("konten", [])

    async def ping_unterhaltungen(self) -> list[dict[str, Any]]:
        _, daten = await self._anfrage("GET", "/v0/ping/conv")
        return daten.get("unterhaltungen", [])

    async def ping_anlegen(self, body: dict[str, Any]) -> None:
        await self._anfrage("POST", "/v0/ping/conv", body)

    async def ping_epoche(self, conv: str, body: dict[str, Any]) -> None:
        await self._anfrage("POST", f"/v0/ping/conv/{conv}/epoch", body)

    async def ping_epochen(self, conv: str, ab: int) -> list[dict[str, Any]]:
        _, daten = await self._anfrage("GET", f"/v0/ping/conv/{conv}/epochs", params={"from": str(ab)})
        return daten.get("epochen", [])

    async def ping_conv_karten(self, conv: str) -> list[dict[str, Any]]:
        _, daten = await self._anfrage("GET", f"/v0/ping/conv/{conv}/cards")
        return daten.get("karten", [])

    async def ping_senden(self, conv: str, body: dict[str, Any]) -> dict[str, Any]:
        _, daten = await self._anfrage("POST", f"/v0/ping/conv/{conv}/msg", body)
        return daten or {}

    async def ping_nachrichten(self, conv: str, nach: int) -> dict[str, Any]:
        _, daten = await self._anfrage(
            "GET", f"/v0/ping/conv/{conv}/msg", params={"after": str(nach), "limit": "200"}
        )
        return daten
