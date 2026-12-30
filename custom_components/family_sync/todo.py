"""Je Einkaufsliste eine To-do-Liste (docs/HOME-ASSISTANT.md 7).

- Offen: weder im Wagen noch gekauft. Erledigt: im Wagen oder in den letzten 24 Stunden gekauft.
- Abhaken heißt gekauft, Zurücknehmen macht den Artikel wieder offen.
- Eintragen teilt und zerlegt wie die Apps und legt gleiche offene Artikel zusammen.
- „Erledigte entfernen“ setzt `bought` an allem im Wagen und blendet es aus, gelöscht wird nichts.
- Eine Liste mit „Nur ich ändere“ (`editors`) lässt nur Abhaken und Zurücknehmen zu. Ohne
  Schreibrecht oder bei Einkauf `lesen` ist die Liste nur lesbar.
- „Alle Einkäufe“ zeigt die Artikel aller Listen und schreibt in die Liste des Artikels (12.2).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.homeassistant.const import DATA_EXPOSED_ENTITIES
from homeassistant.components.homeassistant.exposed_entities import async_expose_entity
from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import abgleich, einkauf
from .const import CONF_ZIELLISTE, DOMAIN
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .entity import FamilySyncEntity
from .fehler import fehler

PARALLEL_UPDATES = 0

VOLL = (
    TodoListEntityFeature.CREATE_TODO_ITEM
    | TodoListEntityFeature.UPDATE_TODO_ITEM
    | TodoListEntityFeature.DELETE_TODO_ITEM
    | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
)
NUR_ABHAKEN = TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM
# Ohne Beschreibung: Sie nennt in „Alle Einkäufe“ die Liste und ist dort nicht zu ändern.
ALLE_VOLL = NUR_ABHAKEN | TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM


def uid_liste(entry: FamilySyncConfigEntry, ident: str) -> str:
    return f"{entry.unique_id}|einkauf|{ident}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilySyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    koordinator = entry.runtime_data
    bekannt: set[str] = set()

    @callback
    def neue() -> None:
        dazu: list[TodoListEntity] = []
        for ident in koordinator.data.listen:
            if ident not in bekannt:
                bekannt.add(ident)
                dazu.append(FamilySyncEinkaufsliste(koordinator, ident))
        if koordinator.data.listen:
            _zielliste_merken(hass, koordinator)
            if ALLE not in bekannt:
                bekannt.add(ALLE)
                dazu.append(FamilySyncAlleEinkaeufe(koordinator))
        if dazu:
            async_add_entities(dazu)

    neue()
    entry.async_on_unload(koordinator.async_add_listener(neue))


ALLE = "|alle"


@callback
def _zielliste_merken(hass: HomeAssistant, koordinator: FamilySyncKoordinator) -> None:
    """Die Vorgabe, einmal festgehalten: die erste Liste der Übersicht, in die Home Assistant
    eintragen darf. Rechnete sie jedes Mal neu, landete nach dem Umsortieren der Listen in einer
    App alles still woanders."""
    entry = koordinator.config_entry
    if CONF_ZIELLISTE in entry.options:
        return
    for ident, (space, liste) in koordinator.data.listen.items():
        if koordinator.darf_eintragen(space, liste):
            hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_ZIELLISTE: ident})
            return


def _zeit(ms: Any) -> datetime | None:
    if isinstance(ms, (int, float)):
        return dt_util.utc_from_timestamp(ms / 1000)
    return None


def _tag(text: Any) -> date | None:
    if isinstance(text, str):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None
    return None


def _reihenfolge(a: dict[str, Any]) -> tuple[Any, ...]:
    """Erst Offenes, dann nach Kategorie der Grundliste, dann nach Sortierschlüssel."""
    grund = [k["key"] for k in einkauf.daten()["grundliste"]]
    kat = a.get("category")
    stelle = grund.index(kat) if kat in grund else len(grund)
    return (abgleich.erledigt(a), stelle, a.get("order") or "", einkauf.normalisiere(a.get("name") or ""))


def _eintrag(i: str, a: dict[str, Any], beschreibung: str | None) -> TodoItem:
    fertig = abgleich.erledigt(a)
    return TodoItem(
        uid=i,
        summary=abgleich.zeile(a),
        status=TodoItemStatus.COMPLETED if fertig else TodoItemStatus.NEEDS_ACTION,
        description=beschreibung,
        due=_tag(a.get("due")),
        completed=(_zeit(a.get("bought")) or _zeit(a.get("checkedAt"))) if fertig else None,
    )


def _aenderungen(
    k: FamilySyncKoordinator, liste: dict[str, Any], b: abgleich.Bereich, item: TodoItem, mit_notiz: bool
) -> list[abgleich.Aenderung]:
    """Was eine Änderung in Home Assistant an einem Artikel schreibt, nach den Rechten seiner Liste."""
    if not item.uid:
        raise fehler("artikel_ohne_kennung")
    a = b.datensatz("shopitem", item.uid)
    if not a or not abgleich.lebt(a):
        raise fehler("artikel_weg")
    aenderungen: list[abgleich.Aenderung] = []
    war_erledigt = abgleich.erledigt(a)
    if item.status == TodoItemStatus.COMPLETED and not war_erledigt:
        aenderungen += abgleich.gekauft(b, item.uid, k.konto, abgleich.jetzt_ms())
    elif item.status == TodoItemStatus.NEEDS_ACTION and war_erledigt:
        aenderungen += abgleich.zuruecknehmen(item.uid)
        k.ausgeblendet.discard(item.uid)
    inhalt: list[abgleich.Aenderung] = []
    if item.summary is not None and item.summary != abgleich.zeile(a):
        inhalt += abgleich.umbenennen(item.uid, item.summary, abgleich.bekannte(b))
    if mit_notiz and item.description != (a.get("note") or None):
        inhalt = [x for x in inhalt if x[2] != "note"]
        inhalt.append(("shopitem", item.uid, "note", item.description or ""))
    due = item.due.isoformat() if isinstance(item.due, date) else None
    if due != a.get("due"):
        inhalt.append(("shopitem", item.uid, "due", due))
    if inhalt and k.nur_abhaken(liste):
        raise fehler("liste_nur_abhaken")
    return aenderungen + inhalt


class FamilySyncEinkaufsliste(FamilySyncEntity, TodoListEntity):
    """Eine Einkaufsliste aus Family Sync."""

    def __init__(self, koordinator: FamilySyncKoordinator, ident: str) -> None:
        super().__init__(koordinator)
        self._ident = ident
        self._attr_unique_id = uid_liste(koordinator.config_entry, ident)

    def _liste(self) -> tuple[str, dict[str, Any]] | None:
        return self.coordinator.data.listen.get(self._ident)

    @property
    def available(self) -> bool:
        return super().available and self._liste() is not None

    @property
    def name(self) -> str:
        eintrag = self._liste()
        return eintrag[1].get("name", "Einkauf") if eintrag else "Einkauf"

    @property
    def icon(self) -> str:
        return "mdi:cart-outline"

    @property
    def supported_features(self) -> TodoListEntityFeature:
        eintrag = self._liste()
        if not eintrag or not self.coordinator.darf_schreiben(eintrag[0]):
            return TodoListEntityFeature(0)
        return NUR_ABHAKEN if self.coordinator.nur_abhaken(eintrag[1]) else VOLL

    def _artikel(self) -> dict[str, dict[str, Any]]:
        eintrag = self._liste()
        if not eintrag:
            return {}
        b = self.coordinator.bereiche.get(eintrag[0])
        if not b:
            return {}
        return {
            i: a
            for i, a in abgleich.artikel(b, self._ident, abgleich.jetzt_ms()).items()
            if i not in self.coordinator.ausgeblendet or a.get("bought") is None
        }

    @property
    def todo_items(self) -> list[TodoItem]:
        artikel = sorted(self._artikel().items(), key=lambda p: _reihenfolge(p[1]))
        return [_eintrag(i, a, a.get("note") or None) for i, a in artikel]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        eintrag = self._liste()
        if not eintrag:
            return {}
        liste = eintrag[1]
        einkaufend = liste.get("shopping") if isinstance(liste.get("shopping"), dict) else None
        return {
            "bereich": (self.coordinator.zugriff(eintrag[0]) or {}).get("name"),
            "kauft_gerade_ein": self.coordinator.name_von(einkaufend.get("by")) if einkaufend else None,
            "kauft_meist_ein": self.coordinator.name_von(liste.get("shopper")),
            "nur_lesen": not self.coordinator.darf_schreiben(eintrag[0]),
        }

    # Schreiben

    def _bereich(self) -> tuple[str, dict[str, Any], abgleich.Bereich]:
        eintrag = self._liste()
        if not eintrag:
            raise fehler("liste_weg")
        space, liste = eintrag
        return space, liste, self.coordinator.bereiche.setdefault(space, abgleich.Bereich())

    async def async_create_todo_item(self, item: TodoItem) -> None:
        space, liste, b = self._bereich()
        if self.coordinator.nur_abhaken(liste):
            raise fehler("liste_nur_besitzer")
        aenderungen, namen = abgleich.eintragen(
            b,
            self._ident,
            item.summary or "",
            self.coordinator.konto,
            item.description,
            item.due.isoformat() if isinstance(item.due, date) else None,
        )
        if not namen:
            raise fehler("kein_artikel")
        await self.coordinator.schreiben(space, aenderungen)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        space, liste, b = self._bereich()
        await self.coordinator.schreiben(space, _aenderungen(self.coordinator, liste, b, item, True))

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        space, liste, b = self._bereich()
        jetzt = abgleich.jetzt_ms()
        aenderungen: list[abgleich.Aenderung] = []
        for uid in uids:
            a = b.datensatz("shopitem", uid)
            if not a or not abgleich.lebt(a):
                continue
            if abgleich.erledigt(a):
                # „Erledigte entfernen“: was im Wagen liegt, ist gekauft, und es verschwindet
                # aus Home Assistant. Gelöscht wird nichts (docs/HOME-ASSISTANT.md 7.2).
                if a.get("bought") is None:
                    aenderungen += abgleich.gekauft(b, uid, self.coordinator.konto, jetzt)
                self.coordinator.ausgeblendet.add(uid)
            elif self.coordinator.nur_abhaken(liste):
                raise fehler("liste_nur_besitzer_entfernt")
            else:
                aenderungen += abgleich.entfernen(uid)
        if aenderungen:
            await self.coordinator.schreiben(space, aenderungen)
        else:
            self.coordinator.async_update_listeners()  # „Alle Einkäufe“ blendet mit aus


class FamilySyncAlleEinkaeufe(FamilySyncEntity, TodoListEntity):
    """„Alle Einkäufe“: die Artikel aller Listen, die Home Assistant sieht (12.2)."""

    _attr_translation_key = "alle_einkaeufe"
    _attr_icon = "mdi:cart-variant"
    # Für die Karte. Der Rekorder speicherte sonst bei jeder Änderung alle Artikel.
    _unrecorded_attributes = frozenset({"alle_einkaeufe", "artikel", "kategorien", "listen", "zielliste"})

    def __init__(self, koordinator: FamilySyncKoordinator) -> None:
        super().__init__(koordinator)
        # Eigener Namensraum, nie gleich der Kennung einer Liste.
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|einkaufssicht|alle"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._vor_assist_verbergen()

        @callback
        def register(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
            # Eine Liste kam dazu, heißt anders oder ist ausgeschaltet: Die Karte braucht ihre Entität.
            if event.data["entity_id"].startswith("todo.") and event.data["entity_id"] != self.entity_id:
                self.async_write_ha_state()

        self.async_on_remove(self.hass.bus.async_listen(er.EVENT_ENTITY_REGISTRY_UPDATED, register))

    @callback
    def _vor_assist_verbergen(self) -> None:
        """Home Assistant gibt To-do-Listen von selbst für Sprache frei. Diese hier stünde neben den
        echten Listen. Sie nimmt sich beim ersten Anlegen aus, wer sie freigibt, behält das."""
        eintrag = er.async_get(self.hass).async_get(self.entity_id)
        if eintrag is None or DATA_EXPOSED_ENTITIES not in self.hass.data:
            return
        if "should_expose" not in eintrag.options.get("conversation", {}):
            async_expose_entity(self.hass, "conversation", self.entity_id, False)

    @property
    def available(self) -> bool:
        return super().available and bool(self.coordinator.data.listen)

    @property
    def supported_features(self) -> TodoListEntityFeature:
        """Die Vereinigung über alle Listen. Was an einem Artikel nicht geht, lehnt erst die Änderung ab."""
        k = self.coordinator
        listen = k.data.listen.values()
        if any(k.darf_eintragen(space, liste) for space, liste in listen):
            return ALLE_VOLL
        return NUR_ABHAKEN if any(k.darf_schreiben(space) for space, _ in listen) else TodoListEntityFeature(0)

    def _alle(self) -> tuple[dict[str, str], list[tuple[str, str, str, dict[str, Any]]]]:
        k = self.coordinator
        kategorien = abgleich.kategorien(list(k.bereiche.values()))
        zeilen = abgleich.alle_artikel(k.bereiche, k.data.listen, list(kategorien), abgleich.jetzt_ms())
        return kategorien, [z for z in zeilen if z[0] not in k.ausgeblendet or z[3].get("bought") is None]

    @property
    def todo_items(self) -> list[TodoItem]:
        listen = self.coordinator.data.listen
        return [
            _eintrag(i, a, " · ".join(t for t in (listen[liste][1]["name"], a.get("note")) if t))
            for i, liste, _, a in self._alle()[1]
        ]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        k = self.coordinator
        register = er.async_get(self.hass)
        listen = []
        for ident, (space, liste) in k.data.listen.items():
            entity_id = register.async_get_entity_id("todo", DOMAIN, uid_liste(k.config_entry, ident))
            eintrag = register.async_get(entity_id) if entity_id else None
            listen.append({
                "id": ident,
                "name": liste["name"],
                "entity_id": entity_id if eintrag and not eintrag.disabled_by else None,
                "schreiben": k.darf_schreiben(space),
                "eintragen": k.darf_eintragen(space, liste),
            })
        kategorien, zeilen = self._alle()
        return {
            "alle_einkaeufe": True,
            "listen": listen,
            "kategorien": [{"key": key, "name": name} for key, name in kategorien.items()],
            "artikel": [
                {
                    "uid": i,
                    "text": abgleich.zeile(a),
                    "notiz": a.get("note") or None,
                    "liste": liste,
                    "kategorie": kat,
                    "erledigt": abgleich.erledigt(a),
                    "stamm": bool(a.get("staple")),
                    "dringend": bool(a.get("urgent")),
                }
                for i, liste, kat, a in zeilen
            ],
            "zielliste": k.config_entry.options.get(CONF_ZIELLISTE),
        }

    # Schreiben

    def _wo(self, uid: str | None) -> tuple[str, dict[str, Any], abgleich.Bereich] | None:
        """Der Bereich und die Liste eines Artikels."""
        k = self.coordinator
        for space, b in k.bereiche.items():
            a = b.datensatz("shopitem", uid) if uid else None
            eintrag = k.data.listen.get(a.get("list") or "") if a else None
            if eintrag and eintrag[0] == space:
                return space, eintrag[1], b
        return None

    async def async_create_todo_item(self, item: TodoItem) -> None:
        k = self.coordinator
        ident = k.config_entry.options.get(CONF_ZIELLISTE)
        eintrag = k.data.listen.get(ident) if ident else None
        if not ident or not eintrag:
            raise fehler("zielliste_fehlt")
        space, liste = eintrag
        if not k.darf_eintragen(space, liste):
            raise fehler("zielliste_gesperrt")  # ohne Namen, die Meldung steht im Protokoll
        aenderungen, namen = abgleich.eintragen(
            k.bereiche[space], ident, item.summary or "", k.konto, None,
            item.due.isoformat() if isinstance(item.due, date) else None,
        )
        if not namen:
            raise fehler("kein_artikel")
        await k.schreiben(space, aenderungen)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        wo = self._wo(item.uid)
        if not wo:
            raise fehler("artikel_weg" if item.uid else "artikel_ohne_kennung")
        space, liste, b = wo
        # Home Assistant reicht beim Abhaken die Beschreibung mit zurück. Sie nennt hier die Liste
        # und wird nie zur Notiz.
        await self.coordinator.schreiben(space, _aenderungen(self.coordinator, liste, b, item, False))

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Erst alles prüfen, dann je Bereich schreiben. „Erledigte entfernen“ kommt in einem Aufruf
        über alle Listen: Was in einer nur lesbaren Liste im Wagen liegt, bleibt dabei stehen."""
        k = self.coordinator
        jetzt = abgleich.jetzt_ms()
        je: dict[str, list[abgleich.Aenderung]] = {}
        weg: set[str] = set()
        gesperrt = False
        for uid in uids:
            wo = self._wo(uid)
            if not wo:
                continue
            space, liste, b = wo
            a = b.datensatz("shopitem", uid)
            if not abgleich.lebt(a):
                continue
            if abgleich.erledigt(a):
                if a.get("bought") is None:
                    if not k.darf_schreiben(space):
                        gesperrt = True
                        continue
                    je.setdefault(space, []).extend(abgleich.gekauft(b, uid, k.konto, jetzt))
                weg.add(uid)
            elif not k.darf_schreiben(space):
                raise fehler("liste_ohne_schreiben")
            elif k.nur_abhaken(liste):
                raise fehler("liste_nur_besitzer_entfernt")
            else:
                je.setdefault(space, []).extend(abgleich.entfernen(uid))
        if gesperrt and not je and not weg:
            raise fehler("liste_ohne_schreiben")
        k.ausgeblendet |= weg
        for space, aenderungen in je.items():
            await k.schreiben(space, aenderungen)
        if not je:
            k.async_update_listeners()
