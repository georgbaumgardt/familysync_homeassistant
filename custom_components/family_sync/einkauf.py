"""Regeln für Einkauf (docs/SYNC-PROTOKOLL.md Abschnitt 45), wie die Apps sie rechnen.

Übernommen aus sync/vektoren/einkauf_orakel.py: Zeile zerlegen, Text aufteilen, Anzeige,
zusammenlegen, Kennung des shopproduct und Kategorie. Die Daten (Einheiten, Leerraum,
Verzeichnis) stehen in daten.json, erzeugt von werkzeug/daten.py. Die Tests prüfen alles gegen
die Testvektoren. Nur Standardbibliothek, ohne Home Assistant.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from functools import cache
from pathlib import Path
from collections.abc import Iterable
from typing import Any

NAME_MAX = 200
NOTIZ_MAX = 500
MENGE_MAX = Decimal("99999")
ZIFFERN = "0123456789"
ZAHL = r"[0-9]{1,5}(?:[.,][0-9]{1,3})?"
KEINE_MENGE_DAHINTER = ZIFFERN + ".,%-/:"
ZEILEN = "\n\r  "
MARKEN = ["[ ] ", "[x] ", "[X] ", "- ", "* ", "• "]
AUFTEILEN_MAX = 100


@cache
def daten() -> dict[str, Any]:
    """Die Daten der Regeln aus daten.json, einmal gelesen."""
    roh = json.loads((Path(__file__).parent / "daten.json").read_text("utf-8"))
    roh["leerraum_zeichen"] = frozenset(chr(int(c[2:], 16)) for c in roh["leerraum"])
    roh["lange"] = sorted(
        (w for w in roh["verzeichnis"] if len(w) >= 4 and " " not in w),
        key=lambda w: (-len(w), w),
    )
    return roh


def saeubere(text: str) -> str:
    """Leerraum zu Leerzeichen, am Rand weg, mehrere zu einem."""
    leer = daten()["leerraum_zeichen"]
    t = "".join(" " if c in leer else c for c in text)
    return " ".join(teil for teil in t.split(" ") if teil)


def normalisiere(text: str) -> str:
    """NFC, Kleinbuchstaben ohne Sprache, ς zu σ, NFC, dann säubern."""
    t = unicodedata.normalize("NFC", text)
    t = unicodedata.normalize("NFC", t.lower().replace("ς", "σ"))
    return saeubere(t)


def produkt_kennung(name: str) -> str | None:
    """Die feste Kennung des shopproduct zu einem Namen, None für einen leeren Namen."""
    n = normalisiere(name)
    if not n:
        return None
    return "produkt-" + hashlib.sha256(n.encode("utf-8")).hexdigest()[:24]


def _einheit_zu(wort: str) -> dict[str, Any] | None:
    w = normalisiere(wort)
    if w.endswith("."):
        w = w[:-1]
    for e in daten()["einheiten"]:
        if w in e["woerter"]:
            return e
    return None


def _zahl(text: str) -> Decimal | None:
    d = Decimal(text.replace(",", "."))
    if d <= 0 or d > MENGE_MAX:
        return None
    return d


def als_json(d: Decimal | None) -> int | float | None:
    """Eine Menge als JSON-Zahl, ganze Zahlen ohne Nachkommastellen."""
    if d is None:
        return None
    d = d.normalize()
    if d == d.to_integral_value():
        return int(d)
    return float(d)


def _kuerze(text: str, grenze: int) -> str:
    return text if len(text) <= grenze else text[:grenze]


def _verbinde(a: str | None, b: str | None) -> str | None:
    teile = [t for t in (a, b) if t]
    return ", ".join(teile) if teile else None


def ist_bekannt(n: str, bekannt: Iterable[str]) -> bool:
    """Ob der normalisierte Text ein bekannter Artikel ist oder an einer Wortgrenze mit einem
    beginnt: „7 up“, „7 up light“ (Protokoll Abschnitt 45, Eingabe, Schritt 5)."""
    return any(n == b or n.startswith(b + " ") for b in [*daten()["zahlnamen"], *bekannt])


def zerlege(eingabe: str, bekannt: Iterable[str] = ()) -> dict[str, Any] | None:
    """Eine Zeile in name, amount, unit und note. None, wenn nichts bleibt. bekannt: die
    normalisierten Namen der Produkte des Bereichs, für Namen wie „7 Up“."""
    t = saeubere(unicodedata.normalize("NFC", eingabe))
    if not t:
        return None
    ganz = t
    notiz: str | None = None

    m = re.fullmatch(r"(.*?\S) ?\(([^()]*)\)", t)
    if m:
        t = m.group(1)
        notiz = saeubere(m.group(2)) or None

    for i, c in enumerate(t):
        if c != ",":
            continue
        if 0 < i < len(t) - 1 and t[i - 1] in ZIFFERN and t[i + 1] in ZIFFERN:
            continue
        notiz = _verbinde(saeubere(t[i + 1 :]), notiz)
        t = saeubere(t[:i])
        break

    if not t:
        return {"name": _kuerze(ganz, NAME_MAX), "amount": None, "unit": None, "note": None}

    klein = normalisiere(t)
    for w in daten()["ungefaehr"]:
        if klein.startswith(w + " "):
            notiz = _verbinde(t[: len(w)], notiz)
            t = saeubere(t[len(w) :])
            break

    vorher = t
    menge: Decimal | None = None
    einheit: str | None = None

    m = re.match(ZAHL, t)
    if m and (m.end() == len(t) or t[m.end()] not in KEINE_MENGE_DAHINTER):
        d = _zahl(m.group(0))
        rest = t[m.end() :].lstrip(" ")
        if d is not None:
            mx = re.match(r"[x×](?: |$)", rest)
            mw = re.match(r"([^ 0-9]+)(?: |$)", rest)
            e = _einheit_zu(mw.group(1)) if mw else None
            if mx:
                menge, t = d, saeubere(rest[mx.end() :])
            elif e and mw:
                menge, einheit, t = d, e["unit"], saeubere(rest[mw.end() :])
            elif rest and t[m.end()] == " " and not ist_bekannt(normalisiere(t), bekannt):
                # Nur mit Leerzeichen davor und wenn die Zeile kein bekannter Artikel ist: „7 Up“.
                menge, t = d, rest

    if menge is None:
        m = re.fullmatch(r"(.*\S) (?:[x×]([0-9]{1,4})|([0-9]{1,4})[x×])", t)
        if m:
            d = _zahl(m.group(2) or m.group(3))
            if d is not None:
                menge, t = d, m.group(1)

    if not t:
        t, menge, einheit = vorher, None, None

    return {
        "name": _kuerze(t, NAME_MAX),
        "amount": als_json(menge),
        "unit": einheit,
        "note": _kuerze(notiz, NOTIZ_MAX) if notiz else None,
    }


def aufteilen(text: str, diktat: bool, komma: bool = True) -> list[str]:
    """Text in Zeilen für zerlege, beim Diktat auch an „und“ und, mit komma, an Kommas.
    Home Assistant teilt ohne Komma (Protokoll Abschnitt 49, „Einkauf“)."""
    teile: list[str] = []
    zeile = ""
    for c in unicodedata.normalize("NFC", text):
        if c in ZEILEN:
            teile.append(zeile)
            zeile = ""
        else:
            zeile += c
    teile.append(zeile)
    ergebnis: list[str] = []
    for z in teile:
        z = saeubere(z)
        for marke in MARKEN:
            if z.startswith(marke):
                z = saeubere(z[len(marke) :])
                break
        stuecke = [z]
        if diktat:
            stuecke = []
            anfang = 0
            for i, c in enumerate(z):
                if komma and c == "," and not (
                    0 < i < len(z) - 1 and z[i - 1] in ZIFFERN and z[i + 1] in ZIFFERN
                ):
                    stuecke.append(z[anfang:i])
                    anfang = i + 1
            stuecke.append(z[anfang:])
            stuecke = [
                u for s in stuecke for u in re.split(r" [uU][nN][dD] ", " " + saeubere(s) + " ")
            ]
        for s in stuecke:
            s = saeubere(s)
            if s and len(ergebnis) < AUFTEILEN_MAX:
                ergebnis.append(s)
    return ergebnis


def zahl_text(menge: float | int) -> str:
    """Eine Menge mit Komma, höchstens drei Nachkommastellen, ohne Nullen am Ende."""
    d = Decimal(str(menge)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    s = format(d, "f").rstrip("0").rstrip(".")
    return s.replace(".", ",")


def anzeige(menge: float | int | None, einheit: str | None, name: str) -> str:
    """Die Zeile, wie die Apps sie zeigen: „Milch“, „3 × Milch“, „2 Packungen Butter“."""
    if menge is None:
        return name
    z = zahl_text(menge)
    if not einheit:
        return z + " × " + name
    e = next((x for x in daten()["einheiten"] if x["unit"] == einheit), None)
    if e and Decimal(str(menge)) != 1:
        return z + " " + e["mehrzahl"] + " " + name
    return z + " " + einheit + " " + name


def zusammenlegen(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any] | None:
    """Zwei offene Artikel derselben Liste, None wenn Name oder Einheit verschieden sind."""
    if normalisiere(a["name"]) != normalisiere(b["name"]):
        return None
    if (a.get("unit") or None) != (b.get("unit") or None):
        return None
    einheit = a.get("unit") or None
    ma, mb = a.get("amount"), b.get("amount")
    if einheit and (ma is None or mb is None):
        return None
    da = Decimal(str(ma)) if ma is not None else Decimal(1)
    db = Decimal(str(mb)) if mb is not None else Decimal(1)
    summe = (da + db).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    if summe > MENGE_MAX:
        return None
    notizen: list[str] = []
    for n in (a.get("note"), b.get("note")):
        if n and n not in notizen:
            notizen.append(n)
    return {"amount": als_json(summe), "unit": einheit, "note": ", ".join(notizen) or None}


def kategorie(name: str) -> str:
    """Kategorie aus dem Verzeichnis: ganzer Name, dann Wörter von hinten, sonst sonstiges."""
    vz = daten()["verzeichnis"]
    n = normalisiere(name)
    if n in vz:
        return vz[n]
    for wort in reversed(n.split(" ")):
        if wort in vz:
            return vz[wort]
        for w in daten()["lange"]:
            if wort.endswith(w):
                return vz[w]
    return "sonstiges"


def kategorie_name(schluessel: str, eigene: dict[str, str] | None = None) -> str:
    """Der Name einer Kategorie: eigene oder umbenannte zuerst, dann die Grundliste."""
    if eigene and schluessel in eigene:
        return eigene[schluessel]
    for k in daten()["grundliste"]:
        if k["key"] == schluessel:
            return k["name"]
    return "Sonstiges"
