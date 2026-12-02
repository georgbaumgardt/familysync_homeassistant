"""Je Einkaufsliste eine To-do-Liste (docs/HOME-ASSISTANT.md 7).

- Offen: weder im Wagen noch gekauft. Erledigt: im Wagen oder in den letzten 24 Stunden gekauft.
- Abhaken heißt gekauft, Zurücknehmen macht den Artikel wieder offen.
- Eintragen teilt und zerlegt wie die Apps und legt gleiche offene Artikel zusammen.
- „Erledigte entfernen“ setzt `bought` an allem im Wagen und blendet es aus, gelöscht wird nichts.
- Eine Liste mit „Nur ich ändere“ (`editors`) lässt nur Abhaken und Zurücknehmen zu. Ohne
  Schreibrecht oder bei Einkauf `lesen` ist die Liste nur lesbar.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import abgleich, einkauf
from .coordinator import FamilySyncConfigEntry, FamilySyncKoordinator
from .entity import FamilySyncEntity

PARALLEL_UPDATES = 0

VOLL = (
    TodoListEntityFeature.CREATE_TODO_ITEM
    | TodoListEntityFeature.UPDATE_TODO_ITEM
    | TodoListEntityFeature.DELETE_TODO_ITEM
    | TodoListEntityFeature.SET_DESCRIPTION_ON_ITEM
    | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM
)
NUR_ABHAKEN = TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.DELETE_TODO_ITEM


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FamilySyncConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    koordinator = entry.runtime_data
    bekannt: set[str] = set()

    @callback
    def neue() -> None:
        dazu = []
        for ident in koordinator.data.listen:
            if ident not in bekannt:
                bekannt.add(ident)
                dazu.append(FamilySyncEinkaufsliste(koordinator, ident))
        if dazu:
            async_add_entities(dazu)

    neue()
    entry.async_on_unload(koordinator.async_add_listener(neue))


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


class FamilySyncEinkaufsliste(FamilySyncEntity, TodoListEntity):
    """Eine Einkaufsliste aus Family Sync."""

    def __init__(self, koordinator: FamilySyncKoordinator, ident: str) -> None:
        super().__init__(koordinator)
        self._ident = ident
        self._attr_unique_id = f"{koordinator.config_entry.unique_id}|einkauf|{ident}"
        self._ausgeblendet: set[str] = set()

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

    def _nur_abhaken(self, liste: dict[str, Any]) -> bool:
        """„Nur ich ändere“: Home Assistant ist weder Besitzer noch Admin."""
        return liste.get("editors") == "owner" and liste.get("owner") != self.coordinator.konto

    @property
    def supported_features(self) -> TodoListEntityFeature:
        eintrag = self._liste()
        if not eintrag or not self.coordinator.darf_schreiben(eintrag[0]):
            return TodoListEntityFeature(0)
        return NUR_ABHAKEN if self._nur_abhaken(eintrag[1]) else VOLL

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
            if i not in self._ausgeblendet or a.get("bought") is None
        }

    @property
    def todo_items(self) -> list[TodoItem]:
        artikel = sorted(self._artikel().items(), key=lambda p: _reihenfolge(p[1]))
        return [
            TodoItem(
                uid=i,
                summary=abgleich.zeile(a),
                status=TodoItemStatus.COMPLETED if abgleich.erledigt(a) else TodoItemStatus.NEEDS_ACTION,
                description=a.get("note") or None,
                due=_tag(a.get("due")),
                completed=_zeit(a.get("bought")) or _zeit(a.get("checkedAt")) if abgleich.erledigt(a) else None,
            )
            for i, a in artikel
        ]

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
            raise HomeAssistantError("Diese Liste gibt es nicht mehr.")
        space, liste = eintrag
        return space, liste, self.coordinator.bereiche.setdefault(space, abgleich.Bereich())

    async def async_create_todo_item(self, item: TodoItem) -> None:
        space, liste, b = self._bereich()
        if self._nur_abhaken(liste):
            raise HomeAssistantError("In dieser Liste ändert nur, wer sie angelegt hat.")
        aenderungen, namen = abgleich.eintragen(
            b,
            self._ident,
            item.summary or "",
            self.coordinator.konto,
            item.description,
            item.due.isoformat() if isinstance(item.due, date) else None,
        )
        if not namen:
            raise HomeAssistantError("Kein Artikel im Text.")
        await self.coordinator.schreiben(space, aenderungen)

    async def async_update_todo_item(self, item: TodoItem) -> None:
        space, liste, b = self._bereich()
        if not item.uid:
            raise HomeAssistantError("Artikel ohne Kennung.")
        a = b.datensatz("shopitem", item.uid)
        if not a or not abgleich.lebt(a):
            raise HomeAssistantError("Diesen Artikel gibt es nicht mehr.")
        aenderungen: list[abgleich.Aenderung] = []
        war_erledigt = abgleich.erledigt(a)
        if item.status == TodoItemStatus.COMPLETED and not war_erledigt:
            aenderungen += abgleich.gekauft(b, item.uid, self.coordinator.konto, abgleich.jetzt_ms())
        elif item.status == TodoItemStatus.NEEDS_ACTION and war_erledigt:
            aenderungen += abgleich.zuruecknehmen(item.uid)
            self._ausgeblendet.discard(item.uid)
        inhalt: list[abgleich.Aenderung] = []
        if item.summary is not None and item.summary != abgleich.zeile(a):
            inhalt += abgleich.umbenennen(item.uid, item.summary)
        if item.description != (a.get("note") or None):
            inhalt = [x for x in inhalt if x[2] != "note"]
            inhalt.append(("shopitem", item.uid, "note", item.description or ""))
        due = item.due.isoformat() if isinstance(item.due, date) else None
        if due != a.get("due"):
            inhalt.append(("shopitem", item.uid, "due", due))
        if inhalt and self._nur_abhaken(liste):
            raise HomeAssistantError("In dieser Liste ändert nur, wer sie angelegt hat. Abhaken geht.")
        await self.coordinator.schreiben(space, aenderungen + inhalt)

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
                self._ausgeblendet.add(uid)
            elif self._nur_abhaken(liste):
                raise HomeAssistantError("In dieser Liste entfernt nur, wer sie angelegt hat.")
            else:
                aenderungen += abgleich.entfernen(uid)
        if aenderungen:
            await self.coordinator.schreiben(space, aenderungen)
        else:
            self.async_write_ha_state()
