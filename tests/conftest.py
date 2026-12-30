"""Ein kleiner Server im Speicher, der die Pfade aus Abschnitt 49 nachbildet, so weit die Tests
sie brauchen. Das Warten ist in den Tests aus, sie lesen mit async_refresh nach."""

from __future__ import annotations

import json
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMocker,
    AiohttpClientMockResponse,
)

from custom_components.family_sync.api import FamilySyncFehler
from custom_components.family_sync.const import CONF_KNOTEN, CONF_SERVER, CONF_TOKEN, DOMAIN

from .ping_fake import PingServer

SERVER = "https://fs.example"
FAMILIE = "fam1"
SPACE = "sp1"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


class FakeServer:
    def __init__(self) -> None:
        self.me: dict[str, Any] = {
            "user": "haus1",
            "display": "Zuhause",
            "art": "haus",
            "family": FAMILIE,
            "familyName": "Musterfamilie",
            "access": [
                {"id": SPACE, "name": "Familie", "kind": "family", "family": FAMILIE, "mode": "write", "write": True}
            ],
            "einkauf": True,
            "einkaufStand": "frei",
            "members": ["anna", "ben"],
            "device": 7,
            "now": 1_800_000_000_000,
        }
        self.kalender: list[dict[str, Any]] = [
            {"space": SPACE, "spaceName": "Familie", "id": "k1", "name": "Familie", "color": "blau"}
        ]
        self.termine: list[dict[str, Any]] = []
        self.changes: list[dict[str, Any]] = []
        # Einkauf weiterer Bereiche, je Kennung die Änderungen.
        self.weitere: dict[str, list[dict[str, Any]]] = {}
        self.pushes: list[list[dict[str, Any]]] = []
        self.push_fehler: list[tuple[int, dict[str, Any]]] = []
        self.status_me = 200
        self.token_antworten: list[tuple[int, dict[str, Any]]] = []
        self.abgemeldet = 0
        self.uhr_abgelehnt = 0
        # Ping ist aus, bis ein Test es einschaltet (ping_fake.PingServer, Konto haus1).
        self.ping = PingServer()
        self.ping.ping_an = False
        # Familiengerichte: aus, bis ein Test `me["familiengerichte"]` setzt.
        self.fg: dict[str, Any] = {"space": SPACE, "aktiv": True, "gerichte": [
            {"id": "n-lasagne", "title": "Lasagne", "favorite": False, "last": None},
            {"id": "n-chili", "title": "Chili", "favorite": True, "last": "2026-11-20"},
            {"id": "n-suppe", "title": "Suppe", "favorite": False, "last": None},
        ]}
        self.fg_status = 200
        # Weitere Personen in GET /v0/people, etwa Vertraute.
        self.personen_extra: list[dict[str, str]] = []
        self.fg_heute: list[str] = []

    def change(self, table: str, ident: str, feld: str, wert: Any, space: str = SPACE) -> None:
        changes = self.changes if space == SPACE else self.weitere.setdefault(space, [])
        ts = f"{1_700_000_000_000 + len(changes):015d}-00000-aaaaaaaa"
        changes.append({"table": table, "id": ident, "field": feld, "value": wert, "ts": ts})

    def antwort(self, method, url, status, daten):
        return AiohttpClientMockResponse(method, url, status=status, json=daten)

    async def __call__(self, method, url, data):
        pfad = url.path
        q = url.query
        if pfad == "/v0/devicecode":
            return self.antwort(method, url, 200, {"user_code": "K7Q4MX", "poll": "p" * 30, "expires": 9_999_999_999_999, "interval": 5})
        if pfad == "/v0/devicecode/token":
            status, daten = self.token_antworten.pop(0) if self.token_antworten else (428, {"error": "pending"})
            return self.antwort(method, url, status, daten)
        if pfad == "/v0/me":
            return self.antwort(method, url, self.status_me, self.me if self.status_me == 200 else {"error": "unauthorized"})
        if pfad == "/v0/logout":
            self.abgemeldet += 1
            return self.antwort(method, url, 204, None)
        if pfad == "/v0/people":
            return self.antwort(method, url, 200, {"people": [
                {"user": "haus1", "display": "Zuhause"}, {"user": "anna", "display": "Anna"}, {"user": "ben", "display": "Ben"},
                *self.personen_extra,
            ]})
        if pfad.startswith("/v0/ping/"):
            try:
                status, daten = await self._ping(method.upper(), pfad, q, data)
            except FamilySyncFehler as err:
                status, daten = err.status, {"error": err.fehler}
            return self.antwort(method, url, status, daten)
        if pfad == "/v0/familiengerichte":
            self.fg_heute.append(q.get("heute", ""))
            if self.fg_status != 200:
                return self.antwort(method, url, self.fg_status, {"error": "forbidden"})
            return self.antwort(method, url, 200, self.fg)
        if pfad == "/v0/haus/kalender":
            return self.antwort(method, url, 200, {"kalender": self.kalender, "stand": json.dumps([self.kalender, self.termine])})
        if pfad == "/v0/haus/termine":
            k = q.get("kalender")
            return self.antwort(method, url, 200, {"termine": [t for t in self.termine if not k or t["kalender"] == k], "stand": "s"})
        space = pfad.split("/")[3] if pfad.startswith("/v0/einkauf/") else ""
        changes = self.changes if space == SPACE else self.weitere.get(space)
        if pfad == f"/v0/einkauf/{space}/pull" and changes is not None:
            after = int(q.get("after", "0"))
            neu = changes[after:]
            return self.antwort(method, url, 200, {"changes": neu, "seq": len(changes), "more": False, "now": self.me["now"], "epoch": "e1"})
        if pfad == f"/v0/einkauf/{space}/push" and changes is not None:
            if self.push_fehler:
                status, daten = self.push_fehler.pop(0)
                return self.antwort(method, url, status, daten)
            # Uhr wie Abschnitt 4: mehr als 60 Sekunden voraus heißt 409, nichts gespeichert.
            if any(int(c["ts"].split("-")[0]) > self.me["now"] + 60_000 for c in data["changes"]):
                self.uhr_abgelehnt += 1
                return self.antwort(method, url, 409, {"error": "clock", "now": self.me["now"]})
            self.pushes.append(data["changes"])
            changes += data["changes"]
            return self.antwort(method, url, 200, {"seq": len(changes), "now": self.me["now"], "epoch": "e1"})
        raise AssertionError(f"unerwartet: {method} {url}")

    async def _ping(self, methode: str, pfad: str, q, body) -> tuple[int, Any]:
        """Die Pfade von Ping auf den prüfenden PingServer, angemeldet als Hauskonto."""
        c = self.ping.als("haus1")
        teile = pfad.removeprefix("/v0/ping/").split("/")
        match methode, teile:
            case "GET", ["card"]:
                return 200, await c.ping_karte()
            case "PUT", ["card"]:
                await c.ping_karte_ablegen(body)
                return 204, None
            case "GET", ["cards"]:
                return 200, {"konten": await c.ping_karten(q["family"])}
            case "GET", ["conv"]:
                return 200, {"unterhaltungen": await c.ping_unterhaltungen()}
            case "POST", ["conv"]:
                await c.ping_anlegen(body)
                return 201, {"seq": "0"}
            case "POST", ["conv", conv, "epoch"]:
                await c.ping_epoche(conv, body)
                return 201, {}
            case "GET", ["conv", conv, "epochs"]:
                return 200, {"epochen": await c.ping_epochen(conv, int(q.get("from", "0")))}
            case "GET", ["conv", conv, "cards"]:
                return 200, {"karten": await c.ping_conv_karten(conv)}
            case "POST", ["conv", conv, "msg"]:
                return 201, await c.ping_senden(conv, body)
            case "GET", ["conv", conv, "msg"]:
                return 200, await c.ping_nachrichten(conv, int(q.get("after", "0")))
        raise AssertionError(f"unerwartet: {methode} {pfad}")


@pytest.fixture
def server(aioclient_mock: AiohttpClientMocker) -> FakeServer:
    s = FakeServer()
    import re

    for methode in ("get", "post", "put"):
        aioclient_mock.request(methode, re.compile(re.escape(SERVER) + r"/.*"), side_effect=s)
    return s


@pytest.fixture
def entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Musterfamilie",
        unique_id=f"{SERVER}|{FAMILIE}",
        data={CONF_SERVER: SERVER, CONF_TOKEN: "t" * 40, CONF_KNOTEN: "testknoten123456"},
    )


@pytest.fixture(autouse=True)
def kein_warten() -> Generator[None]:
    with patch(
        "custom_components.family_sync.coordinator.FamilySyncKoordinator.warten",
        new=AsyncMock(return_value=None),
    ):
        yield


@pytest.fixture
def schnell() -> Generator[None]:
    """Der Takt beim Abholen des Tokens ohne Wartezeit."""
    with patch("custom_components.family_sync.config_flow.asyncio.sleep", new=AsyncMock()):
        yield


@contextmanager
def fehlt(schluessel: str, art: type[HomeAssistantError] = HomeAssistantError, **platzhalter: str) -> Generator[Any]:
    """Erwartet einen übersetzten Fehler mit diesem Schlüssel und diesen Platzhaltern."""
    with pytest.raises(art) as info:
        yield info
    assert info.value.translation_domain == DOMAIN
    assert info.value.translation_key == schluessel, info.value.translation_key
    for k, v in platzhalter.items():
        assert (info.value.translation_placeholders or {}).get(k) == v
