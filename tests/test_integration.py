"""Einrichtung, Kalender und Einkaufslisten mit Home Assistant gegen den Server im Speicher."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant import config_entries
from homeassistant.components.todo import DOMAIN as TODO_DOMAIN
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from custom_components.family_sync.const import CONF_SERVER, CONF_TOKEN, DOMAIN

from .conftest import FakeServer, SERVER, SPACE, fehlt


async def einrichten(hass: HomeAssistant, entry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def liste_mit_artikeln(server: FakeServer) -> None:
    server.change("shoplist", "l1", "name", "Wocheneinkauf")
    server.change("shoplist", "l1", "owner", "anna")
    server.change("shopitem", "i1", "list", "l1")
    server.change("shopitem", "i1", "name", "Milch")
    server.change("shopitem", "i1", "amount", 2)
    server.change("shopitem", "i1", "unit", "l")
    server.change("shopitem", "i1", "category", "milch-kaese")


async def weiter(hass: HomeAssistant, r):
    """Läuft das Abholen im Test sofort durch, geht der Ablauf selbst weiter."""
    await hass.async_block_till_done()
    if r["type"] is FlowResultType.SHOW_PROGRESS:
        r = await hass.config_entries.flow.async_configure(r["flow_id"])
    return r


def eintraege(hass: HomeAssistant, entity: str):
    return hass.services.async_call(
        TODO_DOMAIN, "get_items", {}, target={"entity_id": entity}, blocking=True, return_response=True
    )


# Einrichtung


async def test_einrichten_mit_geraetecode(hass: HomeAssistant, server: FakeServer) -> None:
    server.token_antworten = [(428, {"error": "pending"}), (200, {"token": "neu" * 10, "user": "haus1", "now": 1})]
    frei = asyncio.Event()

    async def schlafen(_):
        await frei.wait()

    with patch("custom_components.family_sync.config_flow.asyncio.sleep", new=schlafen):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        assert r["type"] is FlowResultType.FORM
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER + "/"})
        assert r["type"] is FlowResultType.SHOW_PROGRESS
        assert r["description_placeholders"] == {"code": "K7Q-4MX", "link": f"{SERVER}/app/#haus=K7Q4MX"}
        frei.set()
        await hass.async_block_till_done()
    r = await hass.config_entries.flow.async_configure(r["flow_id"])
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert r["title"] == "Musterfamilie"
    assert r["data"][CONF_SERVER] == SERVER and r["data"][CONF_TOKEN] == "neu" * 10
    assert r["result"].unique_id == f"{SERVER}|fam1"


async def test_adresse_ohne_tls(hass: HomeAssistant) -> None:
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: "http://fs.example"})
    assert r["type"] is FlowResultType.FORM and r["errors"] == {CONF_SERVER: "adresse"}


async def test_alter_server_wird_wieder_abgemeldet(hass: HomeAssistant, server: FakeServer, schnell) -> None:
    del server.me["art"]
    server.token_antworten = [(200, {"token": "neu" * 10, "user": "haus1", "now": 1})]
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER}))
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "user" and r["errors"] == {"base": "zu_alt"}
    assert server.abgemeldet == 1


async def test_code_abgelaufen(hass: HomeAssistant, server: FakeServer, schnell) -> None:
    server.token_antworten = [(401, {"error": "unauthorized"})]
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER}))
    # Zurück zum Formular, die Adresse bleibt, ein neuer Versuch holt einen neuen Code.
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "user" and r["errors"] == {"base": "abgelaufen"}
    server.token_antworten = [(200, {"token": "neu" * 10, "user": "haus1", "now": 1})]
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER}))
    assert r["type"] is FlowResultType.CREATE_ENTRY
    assert server.abgemeldet == 0


async def test_server_nicht_erreichbar_fuehrt_zum_formular(hass: HomeAssistant, aioclient_mock, schnell) -> None:
    import aiohttp

    aioclient_mock.post(f"{SERVER}/v0/devicecode", exc=aiohttp.ClientError())
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER})
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "user" and r["errors"] == {"base": "nicht_erreichbar"}


async def test_fehler_nach_dem_token_meldet_ab(hass: HomeAssistant, server: FakeServer, schnell) -> None:
    # Das Token ist da, aber /v0/me scheitert: Das Gerät darf nicht verwaisen.
    server.status_me = 500
    server.token_antworten = [(200, {"token": "neu" * 10, "user": "haus1", "now": 1})]
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER}))
    assert r["type"] is FlowResultType.FORM and r["errors"] == {"base": "unbekannt"}
    assert server.abgemeldet == 1


async def test_geschlossen_nach_dem_token_meldet_ab(hass: HomeAssistant, server: FakeServer, schnell) -> None:
    # Das Token ist da, /v0/me hängt noch, und jemand schließt den Dialog.
    server.token_antworten = [(200, {"token": "neu" * 10, "user": "haus1", "now": 1})]
    nie = asyncio.Event()

    async def haengt(self):
        await nie.wait()

    with patch("custom_components.family_sync.config_flow.FamilySyncApi.me", new=haengt):
        r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        r = await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER})
        for _ in range(5):
            await asyncio.sleep(0)
        hass.config_entries.flow.async_abort(r["flow_id"])
        await hass.async_block_till_done()
    assert server.abgemeldet == 1


async def test_schon_verbunden_meldet_neues_geraet_ab(hass: HomeAssistant, server: FakeServer, entry, schnell) -> None:
    entry.add_to_hass(hass)
    server.token_antworten = [(200, {"token": "neu" * 10, "user": "haus1", "now": 1})]
    r = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {CONF_SERVER: SERVER}))
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "already_configured"
    assert server.abgemeldet == 1


async def test_401_startet_neue_anmeldung(hass: HomeAssistant, server: FakeServer, entry) -> None:
    server.status_me = 401
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == [config_entries.SOURCE_REAUTH]


async def test_neue_anmeldung_ersetzt_token(hass: HomeAssistant, server: FakeServer, entry, schnell) -> None:
    await einrichten(hass, entry)
    server.token_antworten = [(200, {"token": "frisch" * 5, "user": "haus1", "now": 1})]
    r = await entry.start_reauth_flow(hass)
    assert r["step_id"] == "reauth_confirm"
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {}))
    assert r["type"] is FlowResultType.ABORT and r["reason"] == "reauth_successful"
    assert entry.data[CONF_TOKEN] == "frisch" * 5


async def test_neue_anmeldung_andere_familie_meldet_ab(hass: HomeAssistant, server: FakeServer, entry, schnell) -> None:
    await einrichten(hass, entry)
    r = await entry.start_reauth_flow(hass)
    server.me["family"] = "fam2"
    server.token_antworten = [(200, {"token": "fremd" * 6, "user": "haus1", "now": 1})]
    r = await weiter(hass, await hass.config_entries.flow.async_configure(r["flow_id"], {}))
    assert r["type"] is FlowResultType.FORM and r["step_id"] == "reauth_confirm"
    assert r["errors"] == {"base": "andere_familie"}
    assert server.abgemeldet == 1
    assert entry.data[CONF_TOKEN] == "t" * 40


async def test_entfernen_meldet_ab(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    await hass.config_entries.async_remove(entry.entry_id)
    assert server.abgemeldet == 1


# Kalender


async def test_kalender_und_termine(hass: HomeAssistant, server: FakeServer, entry) -> None:
    jetzt = dt_util.utcnow().replace(microsecond=0)
    heute = dt_util.now().date()
    server.termine = [
        {
            "kalender": f"{SPACE}/k1", "id": "e1", "occurrence": "20261201T100000", "exception": None,
            "title": "Elternabend", "allDay": False, "start": "", "end": "",
            "from": (jetzt + timedelta(hours=1)).isoformat(), "to": (jetzt + timedelta(hours=2)).isoformat(),
            "zone": "Europe/Berlin", "place": "Schule", "notes": None, "status": "confirmed",
        },
        {
            "kalender": f"{SPACE}/k1", "id": "e2", "occurrence": "", "exception": None,
            "title": "Ferien", "allDay": True, "start": (heute + timedelta(days=2)).isoformat(),
            "end": (heute + timedelta(days=4)).isoformat(), "from": "", "to": "",
            "zone": None, "place": None, "notes": None, "status": "tentative",
        },
    ]
    await einrichten(hass, entry)
    state = hass.states.get("calendar.family_sync_musterfamilie_familie")
    assert state is not None
    assert state.attributes["message"] == "Elternabend"
    assert state.attributes["location"] == "Schule"

    antwort = await hass.services.async_call(
        "calendar", "get_events",
        {"start_date_time": dt_util.now(), "end_date_time": dt_util.now() + timedelta(days=7)},
        target={"entity_id": "calendar.family_sync_musterfamilie_familie"},
        blocking=True, return_response=True,
    )
    events = antwort["calendar.family_sync_musterfamilie_familie"]["events"]
    assert [e["summary"] for e in events] == ["Elternabend", "Ferien (vorläufig)"]
    assert events[1]["start"] == (heute + timedelta(days=2)).isoformat()
    assert events[1]["end"] == (heute + timedelta(days=4)).isoformat()


async def test_neuer_kalender_erscheint(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    server.kalender.append({"space": SPACE, "spaceName": "Familie", "id": "k2", "name": "Schule", "color": "rot"})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get("calendar.family_sync_musterfamilie_schule") is not None


# Einkauf


async def test_liste_zeigt_artikel(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    state = hass.states.get("todo.family_sync_musterfamilie_wocheneinkauf")
    assert state.state == "1"
    r = await eintraege(hass, "todo.family_sync_musterfamilie_wocheneinkauf")
    assert [i["summary"] for i in r["todo.family_sync_musterfamilie_wocheneinkauf"]["items"]] == ["2 l Milch"]


async def test_eintragen_legt_zusammen_und_neu_an(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    await hass.services.async_call(
        TODO_DOMAIN, "add_item", {"item": "1 l Milch und Toastbrot"},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    gesendet = {(c["table"], c["id"], c["field"]): c["value"] for c in server.pushes[-1]}
    assert gesendet[("shopitem", "i1", "amount")] == 3
    neu = [i for (t, i, f), v in gesendet.items() if t == "shopitem" and f == "name" and v == "Toastbrot"]
    assert len(neu) == 1
    assert gesendet[("shopitem", neu[0], "addedBy")] == "haus1"
    assert gesendet[("shopitem", neu[0], "category")] == "brot-backwaren"
    assert all(c["ts"].endswith("-testknoten123456") for c in server.pushes[-1])
    r = await eintraege(hass, "todo.family_sync_musterfamilie_wocheneinkauf")
    assert sorted(i["summary"] for i in r["todo.family_sync_musterfamilie_wocheneinkauf"]["items"]) == ["3 l Milch", "Toastbrot"]


async def test_abhaken_heisst_gekauft(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    await hass.services.async_call(
        TODO_DOMAIN, "update_item", {"item": "i1", "status": "completed"},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    gesendet = {(c["table"], c["id"], c["field"]): c["value"] for c in server.pushes[-1]}
    assert gesendet[("shopitem", "i1", "checked")] is True
    assert gesendet[("shopitem", "i1", "checkedBy")] == "haus1"
    assert isinstance(gesendet[("shopitem", "i1", "bought")], int)
    assert hass.states.get("todo.family_sync_musterfamilie_wocheneinkauf").state == "0"

    await hass.services.async_call(
        TODO_DOMAIN, "update_item", {"item": "i1", "status": "needs_action"},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    gesendet = {(c["table"], c["id"], c["field"]): c["value"] for c in server.pushes[-1]}
    assert gesendet[("shopitem", "i1", "bought")] is None
    assert hass.states.get("todo.family_sync_musterfamilie_wocheneinkauf").state == "1"


async def test_erledigte_entfernen_loescht_nicht(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    server.change("shopitem", "i1", "checked", True)
    await einrichten(hass, entry)
    await hass.services.async_call(
        TODO_DOMAIN, "remove_completed_items", {},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    gesendet = {(c["table"], c["id"], c["field"]): c["value"] for c in server.pushes[-1]}
    assert ("shopitem", "i1", "deleted") not in gesendet
    assert isinstance(gesendet[("shopitem", "i1", "bought")], int)
    r = await eintraege(hass, "todo.family_sync_musterfamilie_wocheneinkauf")
    assert r["todo.family_sync_musterfamilie_wocheneinkauf"]["items"] == []


async def test_offenen_artikel_entfernen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    await hass.services.async_call(
        TODO_DOMAIN, "remove_item", {"item": "i1"},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    assert [(c["field"], c["value"]) for c in server.pushes[-1]] == [("deleted", True)]


async def test_nur_ich_aendere_erlaubt_nur_abhaken(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    server.change("shoplist", "l1", "editors", "owner")
    await einrichten(hass, entry)
    with pytest.raises(HomeAssistantError):
        await hass.services.async_call(
            TODO_DOMAIN, "add_item", {"item": "Brot"},
            target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
        )
    await hass.services.async_call(
        TODO_DOMAIN, "update_item", {"item": "i1", "status": "completed"},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    assert server.pushes


async def test_nur_lesen_ohne_faehigkeiten(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    server.me["einkaufStand"] = "lesen"
    await einrichten(hass, entry)
    state = hass.states.get("todo.family_sync_musterfamilie_wocheneinkauf")
    assert state.attributes["supported_features"] == 0


async def test_einkauf_aus_ohne_listen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    server.me["einkaufStand"] = "aus"
    server.me["einkauf"] = False
    await einrichten(hass, entry)
    assert hass.states.get("todo.family_sync_musterfamilie_wocheneinkauf") is None
    assert hass.states.get("calendar.family_sync_musterfamilie_familie") is not None


async def test_uhr_wird_nach_409_gestellt(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    # Die Uhr von Home Assistant geht einen Tag vor: der erste push scheitert mit 409, der zweite
    # ist nach der Serverzeit gestempelt und geht durch.
    entry.runtime_data.uhr.abstand += 24 * 60 * 60 * 1000
    await hass.services.async_call(
        TODO_DOMAIN, "remove_item", {"item": "i1"},
        target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
    )
    assert server.uhr_abgelehnt == 1
    assert len(server.pushes) == 1
    assert int(server.pushes[0][0]["ts"].split("-")[0]) <= server.me["now"] + 60_000


async def test_abgelehnter_push_meldet_fehler(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await liste_mit_artikeln(server)
    await einrichten(hass, entry)
    server.push_fehler = [(403, {"error": "readonly", "index": 0})]
    with fehlt("nur_lesen"):
        await hass.services.async_call(
            TODO_DOMAIN, "remove_item", {"item": "i1"},
            target={"entity_id": "todo.family_sync_musterfamilie_wocheneinkauf"}, blocking=True,
        )


async def test_diagnose_ohne_token_und_namen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    from custom_components.family_sync.diagnostics import async_get_config_entry_diagnostics

    # Die Datei hängt an öffentlichen Issues: weder Familienname noch frei gewählte Namen.
    server.me["familyName"] = "Nachname-Geheim"
    server.me["access"][0]["name"] = "Vorname-Geheim"
    await einrichten(hass, entry)
    assert entry.runtime_data.me["familyName"] == "Nachname-Geheim"
    assert entry.runtime_data.me["access"][0]["name"] == "Vorname-Geheim"
    d = await async_get_config_entry_diagnostics(hass, entry)
    assert "t" * 40 not in str(d)
    assert "Geheim" not in str(d)
    assert d["bereiche"] == [{"kind": "family", "mode": "write"}]
    assert d["kalender"] == 1 and d["einkauf"] == "frei"
