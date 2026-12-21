"""Familiengerichte in Home Assistant (docs/GERICHTE.md 3.7, Protokoll Abschnitt 49,
„Familiengerichte“, Ping-Protokoll Abschnitt 12).

- Regeln wie in Ping: Woche als ihr Montag, `naechsteWoche`, die Wochen zur Wahl, die feste
  Kennung im Topf (`rezepte-plan.json`) und die Karte (`karte` in `familiengerichte.json`).
- `vorschlagen` prüft alles vorab, legt den Wunsch in den Topf der Woche und schickt wahlweise die
  Karte über Ping. Das Hauskonto plant nie selbst ein und schreibt nie `day`.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import intent
from homeassistant.util import dt as dt_util

from . import abgleich, einkauf, ping
from .api import FamilySyncFehler
from .fehler import eingabe, text, uebersetzen

if TYPE_CHECKING:
    from .coordinator import FamilySyncKoordinator

TITEL_MAX = 200
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


# Regeln


def montag(tag: date) -> date:
    return tag - timedelta(days=tag.weekday())


def naechste_woche(heute: date) -> date:
    """Der Montag nach heute, an einem Montag der nächste (`naechsteWoche`)."""
    return montag(heute) + timedelta(days=7)


def wochen_zur_wahl(heute: date) -> list[date]:
    """Die laufende, die nächste und die übernächste Woche, wie in Ping."""
    n = naechste_woche(heute)
    return [n - timedelta(days=7), n, n + timedelta(days=7)]


def topf_kennung(woche: str, note: str) -> str:
    """`topf-` und 24 Zeichen SHA-256 in Hex über `<woche>/<note>` (`topfKennung`)."""
    return "topf-" + hashlib.sha256(f"{woche}/{note}".encode()).hexdigest()[:24]


def karte(note: str, titel: str, woche: str, bereich: str) -> dict[str, Any]:
    """Der Inhalt der Karte eines Familiengerichts: `verweis`, `art` `note`, ohne `gericht`."""
    return {"t": "verweis", "art": "note", "id": note, "titel": titel[:TITEL_MAX],
            "essen": {"woche": woche, "bereich": bereich}}


def wochen_text(woche: date, sprache: str = "de") -> str:
    if sprache.split("-")[0] == "de":
        return f"{woche.day}. {MONATE[woche.month - 1]}"
    return f"{MONTHS[woche.month - 1]} {woche.day}"


def auswahl(gerichte: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Lieblingsgerichte zuerst, je nach Titel ohne Groß und Klein."""
    def schluessel(g: dict[str, Any]) -> tuple[bool, str, str]:
        return (not g.get("favorite"), str(g.get("title", "")).casefold(), str(g.get("id", "")))
    return sorted(gerichte, key=schluessel)


def finden(gerichte: list[dict[str, Any]], wer: str) -> dict[str, Any]:
    """Ein Gericht nach Kennung oder nach Namen ohne Groß und Klein. Eine Kennung geht vor."""
    wer = wer.strip()
    for g in gerichte:
        if g.get("id") == wer:
            return g
    name = einkauf.normalisiere(wer)
    treffer = [g for g in gerichte if einkauf.normalisiere(str(g.get("title", ""))) == name]
    if len(treffer) == 1:
        return treffer[0]
    if treffer:
        raise eingabe("gericht_mehrmals", gericht=wer)
    raise eingabe("gericht_unbekannt", gericht=wer)


# Aktion


@dataclass
class Ergebnis:
    titel: str
    woche: date
    neu: bool  # neu im Topf, sonst lag es schon dort


def liste(k: FamilySyncKoordinator) -> dict[str, Any]:
    fg = k.familiengerichte
    if fg is None:
        raise eingabe("gerichte_aus")
    return fg


async def vorschlagen(
    k: FamilySyncKoordinator,
    wer: str,
    woche: date | None = None,
    an: list[str] | None = None,
    gruppe: str | None = None,
    von: str | None = None,
) -> Ergebnis:
    """Legt ein Familiengericht als Wunsch in den Topf der Woche und schickt wahlweise die Karte.
    Erst wird alles geprüft, dann geschrieben, dann gesendet. `von` nennt die Person der Familie,
    die sich das Gericht wünscht, etwa am Tablett in der Küche (docs/HOME-ASSISTANT.md 12.1, L11).
    Sie steht dann in `by`, sonst das Hauskonto. Nie eine vertraute Person."""
    fg = liste(k)
    space: str = fg["space"]
    g = finden(fg["gerichte"], wer)
    heute = dt_util.now().date()
    w = montag(woche) if woche else naechste_woche(heute)
    if w not in wochen_zur_wahl(heute):
        raise eingabe("woche_ausserhalb")
    if k.einkauf_stand != "frei":
        raise eingabe("topf_nur_lesen")
    if not k.darf_schreiben(space):
        raise eingabe("topf_ohne_schreiben")
    if an or gruppe:
        _empfaenger_pruefen(k, an or [], gruppe)
    if von is not None and von != k.konto:
        mitglieder_familie = familie(k)
        if mitglieder_familie is None:
            raise eingabe("karte_server_alt")
        if von not in mitglieder_familie:
            raise eingabe("wunsch_nicht_familie", name=k.name_von(von) or von)

    woche_text = w.isoformat()
    note: str = g["id"]
    titel = (str(g.get("title") or "").strip() or "Ohne Titel")[:TITEL_MAX]
    ident = topf_kennung(woche_text, note)
    b = k.bereiche.get(space)
    da = b.datensatz("mealpot", ident) if b else {}
    if da and not abgleich.lebt(da):
        raise eingabe("topf_entfernt", gericht=titel)
    neu = not da
    if neu:
        try:
            await k.schreiben(space, [
                ("mealpot", ident, "week", woche_text),
                ("mealpot", ident, "note", note),
                ("mealpot", ident, "title", titel),
                ("mealpot", ident, "by", von or k.konto),
                ("mealpot", ident, "likes", 0),
                ("mealpot", ident, "deleted", False),
            ])
        except HomeAssistantError as err:
            # Jemand war schneller (`403 chef`, der Eintrag gehört jetzt einer Person): neu lesen.
            # Lebt er, liegt der Wunsch schon im Topf, und die Karte geht trotzdem.
            ursache = err.__cause__
            if not (isinstance(ursache, FamilySyncFehler) and ursache.fehler == "chef"):
                raise
            await k.async_refresh()
            b = k.bereiche.get(space)
            if not (b and abgleich.lebt(b.datensatz("mealpot", ident)) and b.datensatz("mealpot", ident)):
                raise
            neu = False
    if an or gruppe:
        await ping.senden(k, an, gruppe, karte(note, titel, woche_text, space), gericht=titel, nur=familie(k))
    return Ergebnis(titel=titel, woche=w, neu=neu)


def familie(k: FamilySyncKoordinator) -> set[str] | None:
    """Die Mitglieder der Familie ohne Vertraute, `members` aus `GET /v0/me` (Abschnitt 49).
    `GET /v0/people` nennt auch Vertraute. None bei einem älteren Server ohne `members`."""
    m = k.me.get("members")
    return {x for x in m if isinstance(x, str) and x != k.konto} if isinstance(m, list) else None


def _empfaenger_pruefen(k: FamilySyncKoordinator, an: list[str], gruppe: str | None) -> None:
    """Die Karte geht nur an Mitglieder der Familie, nie an Vertraute (Ping-Protokoll Abschnitt 12)."""
    pflege = k.ping
    if pflege is None or not pflege.dienst.bereit:
        raise ping.fehler_von(ping.PingFehler("aus"))
    mitglieder_familie = familie(k)
    if mitglieder_familie is None:
        raise eingabe("karte_server_alt")
    for konto in an:
        if konto not in mitglieder_familie:
            raise eingabe("karte_nicht_familie", name=k.name_von(konto) or konto)
    if gruppe is not None:
        mitglieder = pflege.dienst.gruppe_mitglieder(gruppe)
        if not mitglieder:
            raise ping.fehler_von(ping.PingFehler("keineEpoche"))
        fremd = [m for m in mitglieder if m != k.konto and m not in mitglieder_familie]
        if fremd:
            raise eingabe("karte_gruppe_fremd")


# Assist


INTENT = "FamilySyncGerichtVorschlagen"
# Werte des Slots `woche` aus den eigenen Sätzen (README): Abstand zur nächsten Woche.
WOCHEN_WORTE = {"diese": -1, "dieser": -1, "laufende": -1, "this": -1,
                "nächste": 0, "nächster": 0, "next": 0,
                "übernächste": 1, "übernächster": 1, "week after next": 1}


class GerichtIntent(intent.IntentHandler):
    """„Schlag Lasagne für nächste Woche vor“: legt das Gericht in den Topf, ohne Ping. Die Sätze
    bringt eine eigene Integration nicht mit, sie stehen als Datei in der README."""

    intent_type = INTENT
    description = "Legt ein Familiengericht von Family Sync als Wunsch in den Topf einer Woche"
    slot_schema = {vol.Required("gericht"): cv.string, vol.Optional("woche"): cv.string}  # noqa: RUF012 - wie in Home Assistant

    async def async_handle(self, intent_obj: intent.Intent) -> intent.IntentResponse:
        from . import _koordinator  # hier, sonst ein Kreis beim Laden

        hass = intent_obj.hass
        sprache = intent_obj.language or hass.config.language
        slots = self.async_validate_slots(intent_obj.slots)
        wer = slots["gericht"]["value"]
        antwort = intent_obj.create_response()
        woche: date | None = None
        if "woche" in slots:
            abstand = WOCHEN_WORTE.get(str(slots["woche"]["value"]).strip().casefold())
            if abstand is None:
                antwort.async_set_error(intent.IntentResponseErrorCode.FAILED_TO_HANDLE,
                                        await uebersetzen(hass, sprache, "assist_woche_unbekannt"))
                return antwort
            woche = naechste_woche(dt_util.now().date()) + timedelta(days=7 * abstand)
        # Assist spricht bei IntentHandleError nur seinen allgemeinen Satz, darum die Antwort selbst.
        try:
            e = await vorschlagen(_koordinator(hass, None), wer, woche)
        except HomeAssistantError as err:
            antwort.async_set_error(intent.IntentResponseErrorCode.FAILED_TO_HANDLE, await text(hass, err, sprache))
            return antwort
        satz = "assist_im_topf" if e.neu else "assist_schon_im_topf"
        antwort.async_set_speech(
            await uebersetzen(hass, sprache, satz, {"gericht": e.titel, "woche": wochen_text(e.woche, sprache)})
        )
        return antwort
