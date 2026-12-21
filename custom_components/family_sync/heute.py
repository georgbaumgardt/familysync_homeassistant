"""Was heute und morgen ansteht und was es zu essen gibt (docs/HOME-ASSISTANT.md 12.1, L2 und L4).

Aus dem Fenster des Koordinators (`GET /v0/haus/termine`, gestern bis in 14 Tagen) und dem Topf
der Woche (`mealpot`). Nur Uhrzeit, Titel und Kalender, nie Notiz oder Ort: Ein Tablett in der
Küche lesen auch Gäste. Ohne Home Assistant, damit es sich prüfen lässt.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from . import abgleich
from .const import FARBEN

ROLLE_ESSEN = "meals"


def schluessel(k: dict[str, Any]) -> str:
    return f"{k.get('space')}/{k.get('id')}"


def ist_essen(k: dict[str, Any]) -> bool:
    return k.get("role") == ROLLE_ESSEN


def vorgabe(kalender: list[dict[str, Any]]) -> list[str]:
    """Welche Kalender die Termine zeigen, wenn nichts gewählt ist: alle außer „Essen“."""
    return [schluessel(k) for k in kalender if not ist_essen(k)]


def _tage(t: dict[str, Any], zone: tzinfo) -> tuple[datetime, datetime, bool] | None:
    """Beginn und Ende eines Termins in der Zone von Home Assistant, ganztägig ab Mitternacht."""
    try:
        if t.get("allDay"):
            von = date.fromisoformat(str(t["start"])[:10])
            bis = date.fromisoformat(str(t["end"])[:10])
            if bis <= von:
                bis = von + timedelta(days=1)
            return (datetime.combine(von, datetime.min.time(), zone),
                    datetime.combine(bis, datetime.min.time(), zone), True)
        a = datetime.fromisoformat(str(t["from"])).astimezone(zone)
        e = datetime.fromisoformat(str(t["to"])).astimezone(zone)
        return a, max(e, a + timedelta(minutes=1)), False
    except (KeyError, TypeError, ValueError):
        return None


def _am_tag(termine: list[dict[str, Any]], tag: date, zone: tzinfo, kalender: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    beginn = datetime.combine(tag, datetime.min.time(), zone)
    ende = beginn + timedelta(days=1)
    gesehen: set[tuple[str, str]] = set()
    zeilen: list[tuple[tuple[int, str, str], dict[str, Any]]] = []
    for t in termine:
        k = kalender.get(str(t.get("kalender")))
        if k is None:
            continue
        zeit = _tage(t, zone)
        if zeit is None:
            continue
        von, bis, ganz = zeit
        if not (von < ende and bis > beginn):
            continue
        kennung = (str(t.get("id")), str(t.get("occurrence") or ""))
        if kennung in gesehen:
            continue
        gesehen.add(kennung)
        titel = (str(t.get("title") or "").strip() or "Ohne Titel")
        if t.get("status") == "tentative":
            titel += " (vorläufig)"
        uhr = "" if ganz else (von.strftime("%H:%M") if von >= beginn else "")
        zeile = {
            "zeit": uhr,
            "ganztaegig": ganz or von < beginn,
            "titel": titel,
            "kalender": k.get("name") or "",
            "farbe": FARBEN.get(k.get("color") or ""),
        }
        zeilen.append(((0 if zeile["ganztaegig"] else 1, uhr, titel.casefold()), zeile))
    zeilen.sort(key=lambda z: z[0])
    return [z for _, z in zeilen]


def termine_am(
    termine: list[dict[str, Any]], kalender: list[dict[str, Any]], tag: date, zone: tzinfo, auswahl: list[str] | None
) -> list[dict[str, Any]]:
    """Die Termine eines Tages aus den gewählten Kalendern, ohne „Essen“. Ganztägige und
    schon laufende zuerst, dann nach Uhrzeit. Eine Serie, die der Server doppelt liefert, zählt einmal."""
    erlaubt = set(auswahl if auswahl is not None else vorgabe(kalender))
    gewaehlt = {schluessel(k): k for k in kalender if schluessel(k) in erlaubt and not ist_essen(k)}
    return _am_tag(termine, tag, zone, gewaehlt)


def essen_am(termine: list[dict[str, Any]], kalender: list[dict[str, Any]], tag: date, zone: tzinfo) -> list[str]:
    """Die Gerichte eines Tages aus den Kalendern „Essen“, ohne Doppel, in der Reihenfolge der Termine."""
    essen = {schluessel(k): k for k in kalender if ist_essen(k)}
    titel: list[str] = []
    for z in _am_tag(termine, tag, zone, essen):
        if z["titel"] not in titel:
            titel.append(z["titel"])
    return titel


def montag(tag: date) -> date:
    return tag - timedelta(days=tag.weekday())


def topf(eintraege: dict[str, dict[str, Any]], woche: date, namen: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """Was in der Woche im Topf liegt und noch keinen Tag hat, mit Wunsch von wem.
    `eintraege` sind die Datensätze von `mealpot` eines Bereichs."""
    namen = namen or {}
    w = woche.isoformat()
    aus: list[dict[str, Any]] = []
    for e in eintraege.values():
        if not abgleich.lebt(e) or e.get("week") != w or e.get("day"):
            continue
        titel = str(e.get("title") or "").strip()
        if not titel:
            continue
        von = e.get("by")
        aus.append({"titel": titel, "von": namen.get(von, von) if isinstance(von, str) else None,
                    "likes": e.get("likes") if isinstance(e.get("likes"), int) else 0})
    aus.sort(key=lambda x: (-x["likes"], x["titel"].casefold()))
    return aus


def woche(
    termine: list[dict[str, Any]], kalender: list[dict[str, Any]], heute: date, zone: tzinfo
) -> dict[str, list[str]]:
    """Montag bis Sonntag der laufenden Woche: je Tag die Gerichte aus „Essen“."""
    m = montag(heute)
    return {(m + timedelta(days=i)).isoformat(): essen_am(termine, kalender, m + timedelta(days=i), zone) for i in range(7)}
