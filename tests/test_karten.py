"""Ausliefern der Karten und was die Kalender ihnen mitgeben (docs/HOME-ASSISTANT.md 12.2)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from homeassistant.components.frontend import (
    DATA_EXTRA_JS_URL_ES5,
    DATA_EXTRA_MODULE_URL,
    UrlManager,
)
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.family_sync import karten
from custom_components.family_sync.const import DOMAIN

from .conftest import SPACE, FakeServer
from .test_integration import einrichten

KALENDER = "calendar.family_sync_musterfamilie_familie"
MANIFEST = json.loads((Path(karten.__file__).parent / "manifest.json").read_text("utf-8"))


async def test_datei_wird_einmal_angemeldet(hass: HomeAssistant, server: FakeServer, entry) -> None:
    assert await async_setup_component(hass, "http", {})
    hass.config.components.add("frontend")
    hass.data[DATA_EXTRA_MODULE_URL] = UrlManager(lambda *_: None, [])
    hass.data[DATA_EXTRA_JS_URL_ES5] = UrlManager(lambda *_: None, [])
    with patch.object(hass.http, "async_register_static_paths", AsyncMock()) as pfade:
        await einrichten(hass, entry)
        assert await hass.config_entries.async_reload(entry.entry_id)
    # Einmal je Lauf und genau eine Datei, nie ein Ordner.
    pfade.assert_awaited_once()
    (pfad,), _ = pfade.await_args
    assert [p.url_path for p in pfad] == ["/family_sync/family-sync-karten.js"]
    assert Path(pfad[0].path).is_file()
    adresse = f"/family_sync/family-sync-karten.js?v={MANIFEST['version']}"
    for art in (DATA_EXTRA_MODULE_URL, DATA_EXTRA_JS_URL_ES5):
        assert hass.data[art].urls == {adresse}
    await hass.config_entries.async_remove(entry.entry_id)
    for art in (DATA_EXTRA_MODULE_URL, DATA_EXTRA_JS_URL_ES5):
        assert not hass.data[art].urls


async def test_ohne_frontend(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    assert karten.ADRESSE not in hass.data
    assert hass.states.get(KALENDER) is not None


async def test_datei_kommt_ohne_anmeldung_und_nur_sie(hass: HomeAssistant, hass_client_no_auth) -> None:
    assert await async_setup_component(hass, "http", {})
    hass.config.components.add("frontend")
    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_client_no_auth()
    r = await client.get("/family_sync/family-sync-karten.js?v=1")
    assert r.status == 200 and "javascript" in r.headers["Content-Type"]
    assert (await client.get("/family_sync/daten.json")).status == 404
    assert (await client.get("/family_sync/")).status == 404


async def test_kalender_fuer_die_karte(hass: HomeAssistant, server: FakeServer, entry) -> None:
    server.kalender.append({"space": SPACE, "spaceName": "Familie", "id": "k2", "name": "Essen", "color": "gelb", "role": "meals"})
    await einrichten(hass, entry)
    a = hass.states.get(KALENDER).attributes
    assert a["farbe"] == "#2B62B8" and a["essen"] is False and len(a["stand"]) == 12
    assert hass.states.get("calendar.family_sync_musterfamilie_essen").attributes["essen"] is True
    server.termine.append({"id": "t1", "kalender": f"{SPACE}/k1", "title": "Zahnarzt", "allDay": True, "start": "2027-01-13", "end": "2027-01-14"})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(KALENDER).attributes["stand"] != a["stand"]


async def test_termine_kurz_gemerkt(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    k = hass.data["entity_components"]["calendar"].get_entity(KALENDER)
    api = entry.runtime_data.api
    rufe = AsyncMock(wraps=api.termine)
    api.termine = rufe
    von = datetime.fromisoformat("2027-01-11T00:00:00+01:00")
    bis = von + timedelta(days=7)
    assert await k.async_get_events(hass, von, bis) == []
    assert await k.async_get_events(hass, von, bis) == []
    assert rufe.await_count == 1
    server.termine.append({"id": "t1", "kalender": f"{SPACE}/k1", "title": "Zahnarzt", "allDay": True, "start": "2027-01-13", "end": "2027-01-14"})
    await entry.runtime_data.async_refresh()
    rufe.reset_mock()
    assert [e.summary for e in await k.async_get_events(hass, von, bis)] == ["Zahnarzt"]
    assert rufe.await_count == 1
