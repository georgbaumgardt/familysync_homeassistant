"""„Alle Einkäufe“: eine To-do-Liste über alle Listen (docs/HOME-ASSISTANT.md 12.2)."""

from __future__ import annotations

from homeassistant.components.homeassistant.exposed_entities import (
    async_expose_entity,
    async_should_expose,
)
from homeassistant.components.todo import DOMAIN as TODO_DOMAIN
from homeassistant.components.todo import TodoListEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
import pytest

from custom_components.family_sync.const import CONF_ZIELLISTE, DOMAIN

from .conftest import SPACE, FakeServer, fehlt
from .test_gerichte import sagen
from .test_integration import eintraege, einrichten

WOCHE = "todo.family_sync_musterfamilie_wocheneinkauf"
DM = "todo.family_sync_musterfamilie_drogerie"


def liste(server: FakeServer, ident: str, name: str, order: str, space: str = SPACE, **mehr) -> None:
    for feld, wert in {"name": name, "owner": "anna", "order": order, **mehr}.items():
        server.change("shoplist", ident, feld, wert, space)


def artikel(server: FakeServer, ident: str, wo: str, name: str, kat: str, space: str = SPACE, **mehr) -> None:
    for feld, wert in {"list": wo, "name": name, "category": kat, "order": ident, **mehr}.items():
        server.change("shopitem", ident, feld, wert, space)


@pytest.fixture
def voll(server: FakeServer) -> FakeServer:
    """Zwei Listen der Familie, eine mit „Nur ich ändere“, eine nur lesbare in einem zweiten Bereich."""
    server.me["access"].append({"id": "sp2", "name": "Eltern", "kind": "group", "family": "fam1", "mode": "read"})
    server.weitere["sp2"] = []
    liste(server, "l2", "Drogerie", "b")
    liste(server, "l1", "Wocheneinkauf", "a")
    liste(server, "l3", "Annas Liste", "c", editors="owner")
    liste(server, "l4", "Baumarkt", "a", "sp2")
    liste(server, "l9", "Vorlage", "a", template=True)
    server.change("shopcategory", "k-garten", "name", "Garten")
    server.change("shopcategory", "k-garten", "order", "m")
    artikel(server, "i1", "l1", "Milch", "milch-kaese", amount=2, unit="l")
    artikel(server, "i2", "l2", "Shampoo", "drogerie", note="ohne Duft")
    artikel(server, "i3", "l3", "Butter", "milch-kaese", urgent=True)
    artikel(server, "i4", "l4", "Kohle", "k-garten", "sp2")
    artikel(server, "i5", "l1", "xyz", "gibt-es-nicht")
    artikel(server, "i9", "l9", "Salz", "sonstiges")
    return server


def alle(hass: HomeAssistant, entry) -> str:
    return er.async_get(hass).async_get_entity_id("todo", DOMAIN, f"{entry.unique_id}|einkaufssicht|alle")


async def tu(hass: HomeAssistant, dienst: str, daten: dict, entity: str) -> None:
    await hass.services.async_call(TODO_DOMAIN, dienst, daten, target={"entity_id": entity}, blocking=True)


def gesendet(server: FakeServer) -> dict:
    return {(c["table"], c["id"], c["field"]): c["value"] for c in server.pushes[-1]}


async def test_zeigt_alle_listen(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    e = alle(hass, entry)
    assert hass.states.get(e).state == "5"
    items = (await eintraege(hass, e))[e]["items"]
    # Kategorie, dann Liste in der Folge der Übersicht. Unbekanntes zählt zu Sonstiges, Eigenes danach.
    assert [(i["summary"], i["description"]) for i in items] == [
        ("2 l Milch", "Wocheneinkauf"), ("Butter", "Annas Liste"), ("Shampoo", "Drogerie · ohne Duft"),
        ("xyz", "Wocheneinkauf"), ("Kohle", "Baumarkt"),
    ]


async def test_attribute_fuer_die_karte(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    a = hass.states.get(alle(hass, entry)).attributes
    assert a["alle_einkaeufe"] is True and a["zielliste"] == "l1"
    assert [(x["id"], x["schreiben"], x["eintragen"]) for x in a["listen"]] == [
        ("l4", False, False), ("l1", True, True), ("l2", True, True), ("l3", True, False),
    ]
    assert next(x for x in a["listen"] if x["id"] == "l1")["entity_id"] == WOCHE
    assert a["kategorien"][-1] == {"key": "k-garten", "name": "Garten"}
    assert a["artikel"][1] == {
        "uid": "i3", "text": "Butter", "notiz": None, "liste": "l3", "kategorie": "milch-kaese",
        "erledigt": False, "stamm": False, "dringend": True,
    }
    # Umbenannt und ausgeschaltet: Die Karte folgt.
    er.async_get(hass).async_update_entity(WOCHE, new_entity_id="todo.woche")
    await hass.async_block_till_done()
    ids = {x["id"]: x["entity_id"] for x in hass.states.get(alle(hass, entry)).attributes["listen"]}
    assert ids["l1"] == "todo.woche"
    er.async_get(hass).async_update_entity(DM, disabled_by=er.RegistryEntryDisabler.USER)
    await hass.async_block_till_done()
    ids = {x["id"]: x["entity_id"] for x in hass.states.get(alle(hass, entry)).attributes["listen"]}
    assert ids["l2"] is None


async def test_abhaken_trifft_den_artikel_und_laesst_die_notiz(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    e = alle(hass, entry)
    await tu(hass, "update_item", {"item": "i2", "status": "completed"}, e)
    g = gesendet(voll)
    assert g[("shopitem", "i2", "checked")] is True
    # Der Name der Liste wird nie zur Notiz.
    assert not [k for k in g if k[2] in ("note", "due") or (k[0] == "shopitem" and k[2] == "name")]
    assert hass.states.get(DM).state == "0"
    await tu(hass, "update_item", {"item": "i2", "status": "needs_action"}, e)
    assert gesendet(voll)[("shopitem", "i2", "bought")] is None
    assert hass.states.get(DM).state == "1"


async def test_stammartikel_bleibt_offen(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    voll.change("shopitem", "i1", "staple", True)
    await einrichten(hass, entry)
    await tu(hass, "update_item", {"item": "i1", "status": "completed"}, alle(hass, entry))
    assert ("shopitem", "i1", "bought") not in gesendet(voll)
    assert hass.states.get(alle(hass, entry)).state == "5"


async def test_rechte_je_artikel(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    e = alle(hass, entry)
    with fehlt("liste_nur_abhaken"):
        await tu(hass, "update_item", {"item": "i3", "rename": "Margarine"}, e)
    with fehlt("liste_nur_besitzer_entfernt"):
        await tu(hass, "remove_item", {"item": ["i1", "i3"]}, e)
    with fehlt("liste_ohne_schreiben"):
        await tu(hass, "update_item", {"item": "i4", "status": "completed"}, e)
    with fehlt("liste_ohne_schreiben"):
        await tu(hass, "remove_item", {"item": ["i1", "i4"]}, e)
    assert voll.pushes == []  # erst alles geprüft, nichts halb geschrieben
    with pytest.raises(HomeAssistantError):  # Die Beschreibung nennt die Liste und ist nicht zu ändern.
        await tu(hass, "update_item", {"item": "i2", "description": "neu"}, e)
    await tu(hass, "update_item", {"item": "i3", "status": "completed"}, e)
    assert len(voll.pushes) == 1
    await tu(hass, "update_item", {"item": "i1", "rename": "3 l Milch"}, e)
    assert gesendet(voll)[("shopitem", "i1", "amount")] == 3


async def test_erledigte_entfernen_ueber_alle_listen(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    for i in ("i1", "i2"):
        voll.change("shopitem", i, "checked", True)
    voll.change("shopitem", "i4", "checked", True, "sp2")
    await einrichten(hass, entry)
    e = alle(hass, entry)
    await tu(hass, "remove_completed_items", {}, e)
    assert not [c for c in voll.pushes[-1] if c["field"] == "deleted"]
    assert {i["uid"] for i in (await eintraege(hass, e))[e]["items"]} == {"i3", "i4", "i5"}
    # Auch in der einzelnen Liste ist es weg.
    assert (await eintraege(hass, DM))[DM]["items"] == []
    with fehlt("liste_ohne_schreiben"):
        await tu(hass, "remove_completed_items", {}, e)


async def test_eintragen_in_die_zielliste(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    e = alle(hass, entry)
    assert entry.options[CONF_ZIELLISTE] == "l1"  # die erste, in die Home Assistant eintragen darf
    # Umsortiert in einer App: Die Vorgabe wandert nicht mit.
    voll.change("shoplist", "l2", "order", "A")
    await entry.runtime_data.async_refresh()
    await tu(hass, "add_item", {"item": "Brot"}, e)
    neu = next(k[1] for k, v in gesendet(voll).items() if v == "Brot" and k[0] == "shopitem")
    assert gesendet(voll)[("shopitem", neu, "list")] == "l1"
    anzahl = len(voll.pushes)
    voll.change("shoplist", "l1", "editors", "owner")
    await entry.runtime_data.async_refresh()
    with fehlt("zielliste_gesperrt"):
        await tu(hass, "add_item", {"item": "Brot"}, e)
    voll.change("shoplist", "l1", "deleted", True)
    await entry.runtime_data.async_refresh()
    with fehlt("zielliste_fehlt"):
        await tu(hass, "add_item", {"item": "Brot"}, e)
    assert len(voll.pushes) == anzahl


async def test_zielliste_in_den_optionen(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    r = await hass.config_entries.options.async_init(entry.entry_id)
    r = await hass.config_entries.options.async_configure(r["flow_id"], {"next_step_id": "zielliste"})
    assert [o["label"] for o in r["data_schema"].schema["zielliste"].config["options"]] == ["Wocheneinkauf", "Drogerie"]
    await hass.config_entries.options.async_configure(r["flow_id"], {"zielliste": "l2"})
    await hass.async_block_till_done()
    assert entry.options[CONF_ZIELLISTE] == "l2"
    await tu(hass, "add_item", {"item": "Seife"}, alle(hass, entry))
    assert "l2" in [c["value"] for c in voll.pushes[-1] if c["field"] == "list"]


async def test_nur_lesen_und_ohne_listen(hass: HomeAssistant, server: FakeServer, entry) -> None:
    await einrichten(hass, entry)
    assert alle(hass, entry) is None  # ohne Liste keine Zusammenfassung
    liste(server, "l1", "Wocheneinkauf", "a")
    server.me["einkaufStand"] = "lesen"
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    s = hass.states.get(alle(hass, entry))
    assert s.attributes["supported_features"] == 0 and s.attributes["zielliste"] is None
    server.me["einkaufStand"] = "frei"
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    s = hass.states.get(alle(hass, entry))
    assert s.attributes["zielliste"] == "l1"
    assert s.attributes["supported_features"] & TodoListEntityFeature.CREATE_TODO_ITEM
    assert not s.attributes["supported_features"] & TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM


async def test_assist_trifft_die_echte_liste(hass: HomeAssistant, voll: FakeServer, entry) -> None:
    # Eine echte Liste heißt so wie die Zusammenfassung.
    liste(voll, "l5", "Alle Einkäufe", "d")
    hass.config.language = "de"
    assert await async_setup_component(hass, "homeassistant", {})
    await einrichten(hass, entry)
    assert await async_setup_component(hass, "conversation", {})
    e = alle(hass, entry)
    assert not async_should_expose(hass, "conversation", e)
    assert async_should_expose(hass, "conversation", WOCHE)
    # Assist kennt die Listen beim vollen Namen. Ausgenommen trifft er nur die echte.
    await sagen(hass, "Setze Brot auf Family Sync Musterfamilie Wocheneinkauf")
    assert "l1" in [c["value"] for c in voll.pushes[-1] if c["field"] == "list"]
    await sagen(hass, "Setze Kerzen auf Family Sync Musterfamilie Alle Einkäufe")
    assert len(voll.pushes) == 2
    assert "l5" in [c["value"] for c in voll.pushes[-1] if c["field"] == "list"]
    # Wer sie freigibt, behält das auch nach einem Neustart.
    async_expose_entity(hass, "conversation", e, True)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert async_should_expose(hass, "conversation", e)
