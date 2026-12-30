"""Abgleich mit Einkauf (docs/SYNC-PROTOKOLL.md Abschnitte 3, 4 und 45), ohne Home Assistant.

- Uhr: hybride logische Uhr nach Abschnitt 3, ein eigener Knoten je Einrichtung.
- zwischen: Sortierschlüssel wie KladdeCore/Order.swift und webapp/kern/ordnung.js.
- Bereich: der Stand eines Bereichs aus pull, je Feld der Wert mit dem größeren Zeitstempel.
- Die Funktionen unten rechnen aus einer Handlung in Home Assistant die Felder, die zu schreiben
  sind, wie die Uhr und die Apps (Abschnitt 45, „Eingabe“, „Kategorien“, Abschließen).
"""

from __future__ import annotations

import secrets
import string
import time
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from . import einkauf

TAG_MS = 24 * 60 * 60 * 1000
ZAEHLER_MAX = 99999
SERVER_KNOTEN = "einkaufserver"
SONSTIGES = "sonstiges"


def neuer_knoten() -> str:
    """Ein Knoten für die Uhr: 16 Zeichen aus a-z0-9 (Abschnitt 3 erlaubt 8 bis 32)."""
    zeichen = string.ascii_lowercase + string.digits
    return "".join(secrets.choice(zeichen) for _ in range(16))


def jetzt_ms() -> int:
    return int(time.time() * 1000)


class Uhr:
    """Hybride logische Uhr: `<ms, 15 Stellen>-<Zähler, 5 Stellen>-<Knoten>`."""

    def __init__(self, knoten: str) -> None:
        self.knoten = knoten
        self.zeit = 0
        self.zaehler = 0
        self.abstand = 0  # Serverzeit minus Geräteuhr, wenn sie mehr als 30 Sekunden abweicht
        self.gesehen = (0, 0)  # der größte empfangene Zeitstempel, ohne die eigenen

    def wand(self) -> int:
        return jetzt_ms() + self.abstand

    def stempel(self) -> str:
        """Ein neuer Zeitstempel für ein lokales Ereignis."""
        w = self.wand()
        if w > self.zeit:
            self.zeit, self.zaehler = w, 0
        else:
            self.zaehler += 1
            if self.zaehler > ZAEHLER_MAX:
                self.zeit, self.zaehler = self.zeit + 1, 0
        return f"{self.zeit:015d}-{self.zaehler:05d}-{self.knoten}"

    def empfange(self, ts: str) -> None:
        """Die Uhr springt mindestens auf einen gesehenen Zeitstempel."""
        try:
            ms, zaehler, _ = ts.split("-", 2)
            t, z = int(ms), int(zaehler)
        except ValueError:
            return
        self.gesehen = max(self.gesehen, (t, z))
        if (t, z) > (self.zeit, self.zaehler):
            self.zeit, self.zaehler = t, z

    def nach_server(self, now: Any) -> None:
        """Nach `409 clock` (Abschnitt 4): auf die Serverzeit stellen, aber vor nichts zurück,
        was schon von anderen gesehen ist. Die eigenen Stempel aus der Zukunft gelten nicht mehr."""
        if not isinstance(now, int):
            return
        self.abstand = now - jetzt_ms()
        self.zeit, self.zaehler = max((now, 0), self.gesehen)

    def server_zeit(self, now: int | None) -> None:
        """Jede Antwort trägt `now`. Weicht die Uhr um mehr als 30 Sekunden ab, gilt der Server."""
        if not isinstance(now, int):
            return
        abweichung = now - jetzt_ms()
        self.abstand = abweichung if abs(abweichung) > 30_000 else 0


ZIFFERN = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"


def zwischen(unten: str | None, oben: str | None) -> str:
    """Ein Sortierschlüssel zwischen unten und oben, None heißt offenes Ende."""
    a = unten or ""
    if oben is not None and not a < oben:
        raise ValueError("unten muss vor oben liegen")
    ergebnis = ""
    i = 0
    while True:
        tief = ZIFFERN.index(a[i]) if i < len(a) else 0
        hoch = ZIFFERN.index(oben[i]) if oben is not None and i < len(oben) else len(ZIFFERN)
        if hoch - tief > 1:
            return ergebnis + ZIFFERN[(tief + hoch) // 2]
        ergebnis += ZIFFERN[tief]
        i += 1
        if hoch - tief == 1:
            while True:
                stelle = ZIFFERN.index(a[i]) if i < len(a) else 0
                if len(ZIFFERN) - stelle > 1:
                    return ergebnis + ZIFFERN[(stelle + len(ZIFFERN)) // 2]
                ergebnis += ZIFFERN[stelle]
                i += 1


@dataclass
class Bereich:
    """Der Stand von Einkauf in einem Bereich: je Datensatz und Feld Wert und Zeitstempel."""

    seq: int = 0
    epoch: str | None = None
    felder: dict[tuple[str, str], dict[str, tuple[Any, str]]] = field(default_factory=dict)

    def anwenden(self, changes: list[dict[str, Any]]) -> None:
        for c in changes:
            schluessel = (c["table"], c["id"])
            alt = self.felder.setdefault(schluessel, {}).get(c["field"])
            if alt is None or c["ts"] > alt[1]:
                self.felder[schluessel][c["field"]] = (c.get("value"), c["ts"])

    def datensatz(self, table: str, ident: str) -> dict[str, Any]:
        return {k: v for k, (v, _) in self.felder.get((table, ident), {}).items()}

    def datensaetze(self, table: str) -> dict[str, dict[str, Any]]:
        return {
            ident: {k: v for k, (v, _) in f.items()}
            for (t, ident), f in self.felder.items()
            if t == table
        }


def lebt(d: dict[str, Any]) -> bool:
    return not d.get("deleted") and not d.get("purged")


def listen(b: Bereich) -> dict[str, dict[str, Any]]:
    """Die Listen eines Bereichs ohne Vorlagen, gelöschte und halbe."""
    return {
        i: d
        for i, d in b.datensaetze("shoplist").items()
        if lebt(d) and not d.get("template") and isinstance(d.get("name"), str)
    }


def listenfolge(ident: str, liste: dict[str, Any]) -> tuple[str, str, str]:
    """Die Folge der Listen in der Übersicht der Apps: Sortierschlüssel, dann Name."""
    return (liste.get("order") or "", einkauf.normalisiere(liste.get("name") or ""), ident)


def kategorien(bereiche: list[Bereich]) -> dict[str, str]:
    """Schlüssel und Namen aller Kategorien in Folge: Grundliste, dann die eigenen aller Bereiche
    (docs/EINKAUF.md 6.5). Eine umbenannte der Grundliste behält ihren Platz."""
    eigene: dict[str, dict[str, Any]] = {}
    for b in bereiche:
        for ident, k in b.datensaetze("shopcategory").items():
            if lebt(k) and isinstance(k.get("name"), str) and k["name"]:
                eigene.setdefault(ident, k)
    aus = {k["key"]: (eigene.get(k["key"]) or k)["name"] for k in einkauf.daten()["grundliste"]}
    for ident, k in sorted(eigene.items(), key=lambda p: (p[1].get("order") or "", p[0])):
        aus.setdefault(ident, k["name"])
    return aus


def alle_artikel(
    bereiche: dict[str, Bereich], listen: dict[str, tuple[str, dict[str, Any]]], folge: list[str], jetzt: int
) -> list[tuple[str, str, str, dict[str, Any]]]:
    """Alles einzukaufen (docs/EINKAUF.md 6.5): Kennung, Liste, Kategorie, Artikel. Erst Offenes,
    dann nach Kategorie, Liste (in der Folge von `listen`), dringend, Sortierschlüssel, Kennung."""
    rang = {ident: n for n, ident in enumerate(listen)}
    stelle = {key: n for n, key in enumerate(folge)}
    aus = []
    for space, b in bereiche.items():
        for i, a in b.datensaetze("shopitem").items():
            liste = a.get("list")
            if liste not in listen or listen[liste][0] != space or not sichtbar(a, jetzt):
                continue
            kat = a.get("category")
            aus.append((i, liste, kat if kat in stelle else SONSTIGES, a))
    aus.sort(key=lambda z: (erledigt(z[3]), stelle.get(z[2], len(stelle)), rang[z[1]], not z[3].get("urgent"), z[3].get("order") or "", z[0]))
    return aus


def sichtbar(a: dict[str, Any], jetzt: int) -> bool:
    """Offen, im Wagen oder in den letzten 24 Stunden gekauft, wie in den Apps."""
    if not lebt(a) or not isinstance(a.get("name"), str):
        return False
    bought = a.get("bought")
    return bought is None or (isinstance(bought, (int, float)) and jetzt - bought <= TAG_MS)


def artikel(b: Bereich, liste: str, jetzt: int) -> dict[str, dict[str, Any]]:
    """Die Artikel einer Liste, die Home Assistant zeigt."""
    return {
        i: a
        for i, a in b.datensaetze("shopitem").items()
        if a.get("list") == liste and sichtbar(a, jetzt)
    }


def erledigt(a: dict[str, Any]) -> bool:
    """Erledigt in Home Assistant heißt im Wagen oder gekauft."""
    return bool(a.get("checked")) or a.get("bought") is not None


def offen(a: dict[str, Any]) -> bool:
    return not erledigt(a)


def zeile(a: dict[str, Any]) -> str:
    return einkauf.anzeige(a.get("amount"), a.get("unit"), a["name"])


Aenderung = tuple[str, str, str, Any]  # Tabelle, Kennung, Feld, Wert


def bekannte(b: Bereich) -> set[str]:
    """Die normalisierten Namen der Produkte des Bereichs, für Namen wie „7 Up“."""
    return {einkauf.normalisiere(p["name"]) for p in b.datensaetze("shopproduct").values()
            if isinstance(p.get("name"), str) and not p.get("deleted")}


def eintragen(
    b: Bereich, liste: str, text: str, konto: str, notiz: str | None = None, due: str | None = None
) -> tuple[list[Aenderung], list[str]]:
    """Text auf eine Liste: teilen an Zeilen und „und“, nicht am Komma (Protokoll Abschnitt 49),
    zerlegen, mit gleichen offenen zusammenlegen, sonst neuer Artikel mit Kategorie und Produkt.
    Gibt die Änderungen und die Namen zurück."""
    jetzt = jetzt_ms()
    bekannt = bekannte(b)
    zeilen = [z for z in (einkauf.zerlege(t, bekannt) for t in einkauf.aufteilen(text, True, komma=False)) if z]
    notiz = einkauf.saeubere(notiz or "")
    if notiz and len(zeilen) == 1 and notiz != zeilen[0]["note"]:
        zeilen[0]["note"] = ", ".join(n for n in (zeilen[0]["note"], notiz) if n)[: einkauf.NOTIZ_MAX]
    vorhanden = {i: dict(a) for i, a in artikel(b, liste, jetzt).items()}
    produkte = b.datensaetze("shopproduct")
    aus: list[Aenderung] = []
    namen: list[str] = []
    for z in zeilen:
        pid = einkauf.produkt_kennung(z["name"])
        ziel = next(
            (
                (i, neu)
                for i, a in vorhanden.items()
                if not a.get("checked") and a.get("bought") is None
                for neu in [einkauf.zusammenlegen(a, z)]
                if neu is not None
            ),
            None,
        )
        if ziel:
            i, neu = ziel
            aus += [
                ("shopitem", i, "amount", neu["amount"]),
                ("shopitem", i, "unit", neu["unit"]),
                ("shopitem", i, "note", neu["note"] or ""),
            ]
            vorhanden[i].update(neu)
            namen.append(z["name"])
            continue
        kategorie = (produkte.get(pid) or {}).get("category") if pid else None
        if not isinstance(kategorie, str) or not kategorie:
            kategorie = einkauf.kategorie(z["name"])
        ident = str(uuid.uuid4())
        letzte = max((a.get("order") or "" for a in vorhanden.values()), default="") or None
        felder: dict[str, Any] = {
            "list": liste,
            "name": z["name"],
            "category": kategorie,
            "addedBy": konto,
            "order": zwischen(letzte, None),
            "checked": False,
        }
        if z["amount"] is not None:
            felder["amount"] = z["amount"]
        if z["unit"] is not None:
            felder["unit"] = z["unit"]
        if z["note"] is not None:
            felder["note"] = z["note"]
        if due:
            felder["due"] = due
        if pid:
            felder["product"] = pid
        aus += [("shopitem", ident, k, v) for k, v in felder.items()]
        if pid:
            aus += [
                ("shopproduct", pid, "name", z["name"]),
                ("shopproduct", pid, "category", kategorie),
                ("shopproduct", pid, "unit", z["unit"]),
                ("shopproduct", pid, "amount", z["amount"]),
            ]
        vorhanden[ident] = felder
        namen.append(z["name"])
    return aus, namen


def gekauft(b: Bereich, ident: str, konto: str, jetzt: int) -> list[Aenderung]:
    """Abhaken heißt gekauft (Entscheidung Georg, 02.12.2026). Ein Stammartikel bleibt offen
    und wird nur gezählt, wie beim Abschließen in einer App."""
    a = b.datensatz("shopitem", ident)
    aus: list[Aenderung] = []
    if a.get("staple"):
        aus += [
            ("shopitem", ident, "checked", False),
            ("shopitem", ident, "checkedAt", None),
            ("shopitem", ident, "checkedBy", None),
            ("shopitem", ident, "missing", None),
        ]
    else:
        if not a.get("checked"):
            aus += [
                ("shopitem", ident, "checked", True),
                ("shopitem", ident, "checkedAt", jetzt),
                ("shopitem", ident, "checkedBy", konto),
            ]
        aus.append(("shopitem", ident, "bought", jetzt))
    pid = a.get("product") or einkauf.produkt_kennung(a.get("name") or "")
    if pid:
        p = b.datensatz("shopproduct", pid)
        anzahl = p.get("count") if isinstance(p.get("count"), (int, float)) else 0
        aus += [
            ("shopproduct", pid, "name", a.get("name")),
            ("shopproduct", pid, "count", min(int(anzahl) + 1, 1_000_000)),
            ("shopproduct", pid, "last", jetzt),
        ]
    return aus


def zuruecknehmen(ident: str) -> list[Aenderung]:
    """Wieder offen. Die Zählung im shopproduct bleibt."""
    return [
        ("shopitem", ident, "bought", None),
        ("shopitem", ident, "checked", False),
        ("shopitem", ident, "checkedAt", None),
        ("shopitem", ident, "checkedBy", None),
    ]


def umbenennen(ident: str, text: str, bekannt: Iterable[str] = ()) -> list[Aenderung]:
    """Neuer Text: neu zerlegen, Name, Menge und Einheit schreiben. Die Notiz nur, wenn der Text
    eine mitbringt, sonst bliebe von einer vorhandenen nichts."""
    z = einkauf.zerlege(text, bekannt)
    if not z:
        return []
    aus: list[Aenderung] = [
        ("shopitem", ident, "name", z["name"]),
        ("shopitem", ident, "amount", z["amount"]),
        ("shopitem", ident, "unit", z["unit"]),
    ]
    if z["note"]:
        aus.append(("shopitem", ident, "note", z["note"]))
    return aus


def entfernen(ident: str) -> list[Aenderung]:
    return [("shopitem", ident, "deleted", True)]
