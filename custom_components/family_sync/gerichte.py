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
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import intent
from homeassistant.util import dt as dt_util

from . import abgleich, einkauf, ping
from .api import FamilySyncFehler

if TYPE_CHECKING:
    from .coordinator import FamilySyncKoordinator

TITEL_MAX = 200
MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
          "Oktober", "November", "Dezember"]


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


def wochen_text(woche: date) -> str:
    return f"{woche.day}. {MONATE[woche.month - 1]}"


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
        raise ServiceValidationError(f"„{wer}“ gibt es mehrmals unter den Familiengerichten. Wähle es mit seiner Kennung.")
    raise ServiceValidationError(f"„{wer}“ ist kein Familiengericht.")


# Aktion


@dataclass
class Ergebnis:
    titel: str
    woche: date
    neu: bool  # neu im Topf, sonst lag es schon dort


def liste(k: FamilySyncKoordinator) -> dict[str, Any]:
    fg = k.familiengerichte
    if fg is None:
        raise ServiceValidationError(
            "Familiengerichte gibt es für Home Assistant nicht: Sie sind aus, oder Home Assistant sieht den Bereich der Familie nicht."
        )
    return fg


async def vorschlagen(
    k: FamilySyncKoordinator,
    wer: str,
    woche: date | None = None,
    an: list[str] | None = None,
    gruppe: str | None = None,
) -> Ergebnis:
    """Legt ein Familiengericht als Wunsch in den Topf der Woche und schickt wahlweise die Karte.
    Erst wird alles geprüft, dann geschrieben, dann gesendet."""
    fg = liste(k)
    space: str = fg["space"]
    g = finden(fg["gerichte"], wer)
    heute = dt_util.now().date()
    w = montag(woche) if woche else naechste_woche(heute)
    if w not in wochen_zur_wahl(heute):
        raise ServiceValidationError("Vorschlagen geht für diese, die nächste und die übernächste Woche.")
    if k.einkauf_stand != "frei":
        raise ServiceValidationError("Einkauf ist für die Familie gerade nur zum Lesen. Der Wunsch kommt nicht in den Topf.")
    if not k.darf_schreiben(space):
        raise ServiceValidationError("Home Assistant darf im Bereich der Familie nicht schreiben.")
    if an or gruppe:
        _empfaenger_pruefen(k, an or [], gruppe)

    woche_text = w.isoformat()
    note: str = g["id"]
    titel = (str(g.get("title") or "").strip() or "Ohne Titel")[:TITEL_MAX]
    ident = topf_kennung(woche_text, note)
    b = k.bereiche.get(space)
    da = b.datensatz("mealpot", ident) if b else {}
    if da and not abgleich.lebt(da):
        raise ServiceValidationError(f"{titel} war für diese Woche schon im Topf und ist dort entfernt.")
    neu = not da
    if neu:
        try:
            await k.schreiben(space, [
                ("mealpot", ident, "week", woche_text),
                ("mealpot", ident, "note", note),
                ("mealpot", ident, "title", titel),
                ("mealpot", ident, "by", k.konto),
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
        vorne = f"{titel} liegt im Topf, die Nachricht in Ping ging aber nicht: "
        await ping.senden(k, an, gruppe, karte(note, titel, woche_text, space), vorne=vorne, nur=familie(k))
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
        raise HomeAssistantError(ping.fehlertext(ping.PingFehler("aus")))
    mitglieder_familie = familie(k)
    if mitglieder_familie is None:
        raise ServiceValidationError("Der Server ist zu alt für Karten von Familiengerichten in Ping. Der Wunsch kommt nicht in den Topf.")
    for konto in an:
        if konto not in mitglieder_familie:
            raise ServiceValidationError(f"{k.name_von(konto)} gehört nicht zur Familie. Die Karte eines Familiengerichts geht nur an die Familie.")
    if gruppe is not None:
        mitglieder = pflege.dienst.gruppe_mitglieder(gruppe)
        if not mitglieder:
            raise HomeAssistantError(ping.fehlertext(ping.PingFehler("keineEpoche")))
        fremd = [m for m in mitglieder if m != k.konto and m not in mitglieder_familie]
        if fremd:
            raise ServiceValidationError(
                "In dieser Gruppe von Zuhause stehen Personen außerhalb der Familie. Die Karte eines Familiengerichts geht nur an die Familie."
            )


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

        slots = self.async_validate_slots(intent_obj.slots)
        wer = slots["gericht"]["value"]
        antwort = intent_obj.create_response()
        woche: date | None = None
        if "woche" in slots:
            abstand = WOCHEN_WORTE.get(str(slots["woche"]["value"]).strip().casefold())
            if abstand is None:
                antwort.async_set_error(intent.IntentResponseErrorCode.FAILED_TO_HANDLE,
                                        "Diese Woche kenne ich nicht. Sag diese, nächste oder übernächste Woche.")
                return antwort
            woche = naechste_woche(dt_util.now().date()) + timedelta(days=7 * abstand)
        # Assist spricht bei IntentHandleError nur seinen allgemeinen Satz, darum die Antwort selbst.
        try:
            e = await vorschlagen(_koordinator(intent_obj.hass, None), wer, woche)
        except HomeAssistantError as err:
            antwort.async_set_error(intent.IntentResponseErrorCode.FAILED_TO_HANDLE, str(err))
            return antwort
        if e.neu:
            antwort.async_set_speech(f"{e.titel} liegt für die Woche ab {wochen_text(e.woche)} im Topf.")
        else:
            antwort.async_set_speech(f"{e.titel} war für die Woche ab {wochen_text(e.woche)} schon im Topf.")
        return antwort
