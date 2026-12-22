"""Ping für das Hauskonto: Karte, Karten der Familie, eigene Unterhaltungen, Senden.

Nach ping/docs/PING-PROTOKOLL.md, vor allem Abschnitt 12 (Hauskonto). Ohne Home Assistant, damit
es sich gegen einen nachgebauten Server prüfen lässt. Home Assistant gibt Schnittstelle, Speicher
und Uhr hinein (`__init__.py`, `ping.py`).

Was Home Assistant hier anders macht als die Apps:
- Kein Wiederherstellungsschlüssel, jede neue Einrichtung ist ein Neuanfang.
- Beim ersten Kontakt mit einem Konto gilt dessen neueste Karte.
- Nur eigene Unterhaltungen, kein gespeicherter Klartext, kein Ausgang über einen Neustart hinweg.
- Antworten (`text` und `antwort`) gibt es an `bei_text`, nur wenn eingeschaltet (`melden`), nur
  frische (gesendet in der letzten Stunde nach eigener Uhr), nie verschwindende. Hier wird der
  Text nicht gespeichert (docs/HOME-ASSISTANT.md 12.1, L6, ping/docs/PING-PROTOKOLL.md 12).
"""

from __future__ import annotations

import asyncio
import base64
import time
from collections.abc import Callable
from typing import Any, Protocol

from . import ping_kern as pk
from .api import FamilySyncFehler, NichtErreichbar

TAG_MS = 24 * 3600 * 1000
FASSUNG = 1
# Höchstens so viele Nachrichten je Stunde und Unterhaltung (docs/HOME-ASSISTANT.md 8.6). Die
# Vorgabe, einstellbar in den Optionen (12.1, L10). Gezählt wird gespeichert, über Neustarts hinweg.
JE_STUNDE = 30
STUNDE_MS = 3600 * 1000
# Zähler ab hier gehören zu Zuständen wie dem Live-Ort, nie zu Nachrichten (Ping-Protokoll Abschnitt 7).
ZAEHLER_GRENZE = 2**32
MELDEN_AUS, MELDEN_ZU_ZWEIT, MELDEN_ALLE = "aus", "zu_zweit", "alle"

ANGENOMMEN, GEAENDERT = "angenommen", "geaendert"


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def unb64(s: str) -> bytes:
    return base64.b64decode(s, validate=True)


def jetzt_ms() -> int:
    return int(time.time() * 1000)


def epoche_alt(erstellt: int, nun: int) -> bool:
    """Ein Blatt aus der Zukunft oder älter als 30 Tage verlangt eine neue Epoche (Abschnitt 6)."""
    return erstellt > nun + TAG_MS or nun > erstellt + 30 * TAG_MS


class PingFehler(Exception):
    """Ein Grund, warum Home Assistant nicht sendet, mit dem betroffenen Konto, wo es eines gibt.

    Gründe: `aus` (kein Ping), `abgeloest` (eine andere Einrichtung hat eine neuere Karte),
    `karteFehlt` (die Person hat Ping nicht eingerichtet), `karteGeaendert` (Schlüssel geändert,
    nicht bestätigt), `weg` (niemand außer Zuhause ist noch in der Familie), `keineEpoche`, `zuViele` (mehr als `je_stunde` je Stunde), `fremd` (jemand außerhalb von `nur` im
    Blatt), `unbekannt`.
    """

    def __init__(self, grund: str, konto: str | None = None) -> None:
        super().__init__(f"{grund} {konto or ''}".strip())
        self.grund = grund
        self.konto = konto
        self.grenze = JE_STUNDE  # nur für `zuViele`


class Speicher(Protocol):
    async def laden(self) -> dict[str, Any] | None: ...

    async def sichern(self, daten: dict[str, Any]) -> None: ...


class Schnittstelle(Protocol):
    """Die Pfade aus api.FamilySyncApi, die Ping braucht."""

    async def ping_karte(self) -> dict[str, Any]: ...
    async def ping_karte_ablegen(self, body: dict[str, Any]) -> None: ...
    async def ping_karten(self, familie: str) -> list[dict[str, Any]]: ...
    async def ping_unterhaltungen(self) -> list[dict[str, Any]]: ...
    async def ping_anlegen(self, body: dict[str, Any]) -> None: ...
    async def ping_epoche(self, conv: str, body: dict[str, Any]) -> None: ...
    async def ping_epochen(self, conv: str, ab: int) -> list[dict[str, Any]]: ...
    async def ping_conv_karten(self, conv: str) -> list[dict[str, Any]]: ...
    async def ping_senden(self, conv: str, body: dict[str, Any]) -> dict[str, Any]: ...
    async def ping_nachrichten(self, conv: str, nach: int) -> dict[str, Any]: ...


def _briefe(e: pk.NeueEpoche) -> list[dict[str, str]]:
    return [{"konto": k, "enc": b64(enc), "ct": b64(ct)} for k, enc, ct in e.briefe]


class PingDienst:
    """Ein Hauskonto in einer Familie. `start` richtet ein oder lädt, danach `senden_an_person`,
    `senden_an_gruppe`, `gruppe_setzen` und `abgleichen`."""

    def __init__(
        self,
        api: Schnittstelle,
        speicher: Speicher,
        konto: str,
        familie: str,
        uhr: Callable[[], int] = jetzt_ms,
        je_stunde: int = JE_STUNDE,
    ) -> None:
        self.api = api
        self.speicher = speicher
        self.konto = konto
        self.familie = familie
        self.uhr = uhr
        self.je_stunde = je_stunde
        # Bekommt je Antwort: konto, text, unterhaltung, gruppe (Schlüssel oder None), gesendet.
        self.bei_text: Callable[[dict[str, Any]], None] | None = None
        # Welche Antworten an `bei_text` gehen: "aus", "zu_zweit" oder "alle" (auch aus Gruppen).
        self.melden = MELDEN_AUS
        self.zustand = "aus"  # aus, bereit, abgeloest
        self.d: dict[str, Any] = {}
        self._schluessel: pk.Konto | None = None
        self._sperren: dict[str, asyncio.Lock] = {}
        # Personen der Familie mit Karte, ohne das Hauskonto (GET /v0/ping/cards?family=).
        self.personen: list[str] = []
        self._karten_geholt = float("-inf")

    # MARK: Einrichten (Abschnitt 12)

    @property
    def bereit(self) -> bool:
        return self.zustand == "bereit"

    @property
    def schluessel(self) -> pk.Konto:
        if self._schluessel is None:
            raise PingFehler("aus")
        return self._schluessel

    @property
    def generation(self) -> int:
        return int(self.d.get("eigen", {}).get("generation", 0))

    async def _sichern(self) -> None:
        await self.speicher.sichern(self.d)

    async def start(self) -> None:
        """Lädt `A` oder richtet ein. Ohne Ping am Server bleibt der Zustand `aus`."""
        d = await self.speicher.laden() or {}
        if d.get("konto") not in (None, self.konto) or d.get("familie") not in (None, self.familie):
            d = {}  # ein anderes Hauskonto, etwa nach dem Entfernen am Server: neu einrichten
        try:
            eigene = (await self.api.ping_karte()).get("karten", [])
        except FamilySyncFehler as err:
            if err.status == 404 and err.fehler == "karte":
                eigene = []
            elif err.status in (403, 404):
                self.zustand = "aus"
                return
            else:
                raise
        self.d = d
        d.setdefault("karten", {})
        d.setdefault("unterh", {})
        d.setdefault("kette", {})
        d.setdefault("gruppen", {})
        d.setdefault("gesendet", {})
        if not d.get("A"):
            await self._einrichten(eigene)
        else:
            self._schluessel = pk.konto_aus(unb64(d["A"]))
            await self._eigene_pruefen(eigene)
        for roh in eigene:
            # Nur frühere eigene: Eine neuere als die zu `A` nennt hier nur der Server (Protokoll
            # Abschnitt 3, „Eigene Karten“).
            if pk.lese_karte(unb64(roh["karte"])).generation < self.generation:
                self._karte_merken(roh, self.konto, ANGENOMMEN)
        self._karte_merken(d["eigen"], self.konto, ANGENOMMEN)
        await self._sichern()

    async def _einrichten(self, eigene: list[dict[str, Any]]) -> None:
        """Neues `A`, Karte der Generation 0 oder, wenn es schon eine gibt, ein Neuanfang."""
        gen = 1 + max((pk.lese_karte(unb64(r["karte"])).generation for r in eigene), default=-1)
        A = pk.zufall(32)
        k = pk.konto_aus(A)
        karte, sig = pk.karte_erstellen(k, self.konto, gen, self.uhr(), neuanfang=gen > 0)
        # Erst speichern, dann ablegen: Nach einem Absturz dazwischen legt start() sie noch einmal ab.
        self.d.update(
            {
                "v": FASSUNG,
                "konto": self.konto,
                "familie": self.familie,
                "A": b64(A),
                "geraet": b64(pk.zufall(16)),
                "eigen": {"karte": b64(karte), "sig": b64(sig), "generation": gen},
            }
        )
        self._schluessel = k
        await self._sichern()
        await self._ablegen()
        self.zustand = "bereit"

    async def _ablegen(self) -> None:
        e = self.d["eigen"]
        # Kein Wiederherstellungsschlüssel: R ist zufällig und wird sofort vergessen.
        tresor = pk.tresorbrief_zu(pk.zufall(16), self.schluessel.A, self.konto, e["generation"])
        body: dict[str, Any] = {"karte": e["karte"], "sig": e["sig"], "tresor": b64(tresor)}
        if e["generation"] > 0:
            body["neuanfang"] = True
        await self.api.ping_karte_ablegen(body)

    async def _eigene_pruefen(self, eigene: list[dict[str, Any]]) -> None:
        """Passt die neueste eigene Karte am Server zu `A`? Fehlt sie, ablegen. Ist sie fremd,
        sendet Home Assistant nichts mehr (Abschnitt 12)."""
        mein = self.d["eigen"]["karte"]
        if any(r["karte"] == mein for r in eigene):
            neueste = max(eigene, key=lambda r: pk.lese_karte(unb64(r["karte"])).generation)
            self.zustand = "bereit" if neueste["karte"] == mein else "abgeloest"
            return
        if all(pk.lese_karte(unb64(r["karte"])).generation < self.generation for r in eigene):
            await self._ablegen()
            self.zustand = "bereit"
            return
        self.zustand = "abgeloest"

    async def eigene_karte_pruefen(self) -> None:
        """Ob eine andere Einrichtung inzwischen eine neuere Karte abgelegt hat."""
        if self.zustand != "bereit":
            return
        try:
            eigene = (await self.api.ping_karte()).get("karten", [])
        except FamilySyncFehler as err:
            if err.status in (403, 404):
                self.zustand = "aus"
                return
            raise
        await self._eigene_pruefen(eigene)

    # MARK: Karten (Abschnitt 3 und 12)

    def _karte_merken(self, roh: dict[str, Any], konto: str, status: str | None = None) -> None:
        """Nimmt eine gültige Karte auf. Ohne Vorgabe nach Abschnitt 3: verbunden über `vorSig`
        mit dem Status der vorigen, ältere, auf die eine bekannte zeigt, angenommen, sonst geändert."""
        karte = unb64(roh["karte"])
        k = pk.karte_gueltig(karte, unb64(roh["sig"]))
        if k.konto != konto:
            return
        fa = b64(pk.fingerabdruck(karte))
        karten = self.d["karten"]
        if fa in karten:
            if status == ANGENOMMEN and konto == self.konto:
                karten[fa]["status"] = ANGENOMMEN
            return
        bekannt = [c for c in karten.values() if c["konto"] == konto]
        vor_sig = roh.get("vorSig")
        alt = next((c for c in bekannt if c["generation"] + 1 == k.generation and c["status"] != GEAENDERT), None)
        verbunden = bool(
            alt and vor_sig and pk.nachfolger_gueltig(unb64(alt["karte"]), karte, unb64(roh["sig"]), unb64(vor_sig))
        )
        if status is None:
            if not bekannt:
                status = ANGENOMMEN
            elif verbunden and alt:
                status = alt["status"]
            elif all(c["generation"] > k.generation for c in bekannt):
                zeigt = any(pk.lese_karte(unb64(c["karte"])).vorgaenger == unb64(fa) for c in bekannt)
                status = ANGENOMMEN if zeigt else GEAENDERT
            else:
                status = GEAENDERT
        karten[fa] = {
            "konto": konto,
            "generation": k.generation,
            "karte": roh["karte"],
            "sig": roh["sig"],
            "vorSig": vor_sig,
            "status": status,
            "verbunden": verbunden,
        }

    def karten_aufnehmen(self, konto: str, liste: list[dict[str, Any]]) -> None:
        """Karten eines Kontos aus einer Antwort des Servers. Beim ersten Kontakt gilt die neueste,
        alle zusammen (Abschnitt 12, „Erster Kontakt“), sonst jede nach Abschnitt 3."""
        gueltig = []
        for roh in liste:
            try:
                k = pk.karte_gueltig(unb64(roh["karte"]), unb64(roh["sig"]))
            except (pk.KryptoFehler, KeyError, ValueError):
                continue
            if k.konto == konto:
                gueltig.append((k.generation, roh))
        gueltig.sort(key=lambda x: x[0])
        erster = not any(c["konto"] == konto for c in self.d["karten"].values())
        for _, roh in gueltig:
            self._karte_merken(roh, konto, ANGENOMMEN if erster else None)

    async def karten_abgleichen(self) -> None:
        """Karten der Familie. Das Hauskonto steht nie darin (Abschnitt 12)."""
        konten = await self.api.ping_karten(self.familie)
        personen = []
        for kk in konten:
            konto = kk.get("konto")
            if not konto or konto == self.konto:
                continue
            self.karten_aufnehmen(konto, kk.get("karten", []))
            personen.append(konto)
        self.personen = sorted(personen)
        self._karten_geholt = time.monotonic()
        await self._sichern()

    async def _karten_frisch(self) -> None:
        """Neue Karten wecken das Warten nicht: vor dem Senden holen, höchstens einmal je Minute."""
        if time.monotonic() - self._karten_geholt > 60:
            await self.karten_abgleichen()

    def _neueste(self, konto: str) -> tuple[str, dict[str, Any]] | None:
        liste = [(fa, c) for fa, c in self.d["karten"].items() if c["konto"] == konto]
        return max(liste, key=lambda x: x[1]["generation"]) if liste else None

    def aktuelle_karte(self, konto: str) -> tuple[bytes, bytes]:
        """(Fingerabdruck, Karte) der neuesten angenommenen Karte eines Kontos."""
        if konto == self.konto:
            karte = unb64(self.d["eigen"]["karte"])
            return pk.fingerabdruck(karte), karte
        n = self._neueste(konto)
        if n is None:
            raise PingFehler("karteFehlt", konto)
        if n[1]["status"] == GEAENDERT:
            raise PingFehler("karteGeaendert", konto)
        return unb64(n[0]), unb64(n[1]["karte"])

    def geaenderte(self) -> list[str]:
        """Konten, deren neueste Karte geändert und nicht bestätigt ist."""
        konten = {c["konto"] for c in self.d.get("karten", {}).values() if c["konto"] != self.konto}
        return sorted(k for k in konten if (n := self._neueste(k)) and n[1]["status"] == GEAENDERT)

    async def geaendert_annehmen(self, konto: str) -> None:
        """Der Admin hat den geänderten Schlüssel in Home Assistant bestätigt."""
        for c in self.d["karten"].values():
            if c["konto"] == konto and c["status"] == GEAENDERT:
                c["status"] = ANGENOMMEN
        await self._sichern()

    def _karte_von(self, fa: bytes) -> bytes | None:
        c = self.d["karten"].get(b64(fa))
        return unb64(c["karte"]) if c and c["status"] != GEAENDERT else None

    def _ist_nachfolger(self, alt: bytes, neu: bytes) -> bool:
        aktuell = b64(neu)
        for _ in range(64):
            c = self.d["karten"].get(aktuell)
            if not c or c["status"] == GEAENDERT or not c.get("verbunden"):
                return False
            karte = pk.lese_karte(unb64(c["karte"]))
            if karte.generation == 0:
                return False
            vorg = b64(karte.vorgaenger)
            v = self.d["karten"].get(vorg)
            if not v or v["status"] == GEAENDERT:
                return False
            if vorg == b64(alt):
                return True
            aktuell = vorg
        return False

    def _eigene(self) -> list[tuple[bytes, bytes]]:
        fa, _ = self.aktuelle_karte(self.konto)
        return [(fa, self.schluessel.dh_secret)]

    # MARK: Unterhaltungen und Epochen (Abschnitt 6)

    def kennung_zu_zweit(self, person: str) -> str:
        """Feste Kennung, mit der Generation nach einem Neuanfang (Abschnitt 12)."""
        return pk.kennung_zu_zweit(self.familie, self.konto, person, self.generation).hex()

    def _kontext(self, kette: list[dict[str, Any]]) -> pk.Kontext:
        letzte = kette[-1] if kette else None
        voriges = (unb64(letzte["hash"]), pk.lese_blatt(unb64(letzte["blatt"]))) if letzte else None
        return pk.Kontext(self._karte_von, self._ist_nachfolger, voriges, self.konto, self._eigene())

    async def epochen_abgleichen(self, conv: str) -> None:
        kette: list[dict[str, Any]] = self.d["kette"].setdefault(conv, [])
        ab = kette[-1]["epoche"] + 1 if kette else 0
        roh = await self.api.ping_epochen(conv, ab)
        if not roh:
            return
        if roh[0].get("epoch") != ab:
            raise pk.KryptoFehler("vorgaenger")  # lückenlos ab der erbetenen Epoche (Abschnitt 8)
        je_konto: dict[str, list[dict[str, Any]]] = {}
        for k in await self.api.ping_conv_karten(conv):
            if k.get("konto") and k["konto"] != self.konto:
                je_konto.setdefault(k["konto"], []).append(k)
        for konto, liste in je_konto.items():
            self.karten_aufnehmen(konto, liste)  # alle Karten eines Kontos zusammen, für den ersten Kontakt
        mein_fa = self._eigene()[0][0]
        for i, e in enumerate(roh):
            if e.get("epoch") != ab + i:
                raise pk.KryptoFehler("vorgaenger")
            blatt_b, sig = unb64(e["blatt"]), unb64(e["sig"])
            mein = pk.lese_blatt(blatt_b).fingerabdruck_von(self.konto)
            brief = e.get("brief")
            if brief and mein is not None and pk.gleich(mein, mein_fa):
                K, blatt, h = pk.epoche_oeffnen(blatt_b, sig, unb64(brief["enc"]), unb64(brief["ct"]), self._kontext(kette))
                eintrag = {"epoche": e["epoch"], "K": b64(K)}
            else:
                blatt, h = pk.blatt_pruefen(blatt_b, sig, self._kontext(kette))
                eintrag = {"epoche": e["epoch"], "K": None}
            if blatt.unterhaltung.hex() != conv:
                raise pk.KryptoFehler("unterhaltung")
            kette.append({**eintrag, "blatt": e["blatt"], "hash": b64(h)})
        u = self.d["unterh"].get(conv)
        if u is not None:
            u["mitglieder"] = [m.konto for m in pk.lese_blatt(unb64(kette[-1]["blatt"])).mitglieder]
        await self._sichern()

    def _empfaenger(self, mitglieder: list[str]) -> list[pk.Empfaenger]:
        out = []
        for m in sorted(set(mitglieder) | {self.konto}, key=str.encode):
            fa, karte = self.aktuelle_karte(m)
            out.append(pk.Empfaenger(m, fa, pk.lese_karte(karte).dh_pub))
        return out

    async def _anlegen(self, conv: str, mitglieder: list[str], gruppe: str | None) -> None:
        """Epoche 0. `409 id` heißt: es gibt sie schon, etwa nach verlorener Antwort, dann übernehmen."""
        e = pk.epoche_anlegen(
            bytes.fromhex(conv), 0, pk.NULL32, self.konto, self.aktuelle_karte(self.konto)[0],
            self.schluessel.sig_seed, self.uhr(), self._empfaenger(mitglieder),
        )
        self.d["unterh"][conv] = {"seq": 0, "zaehler": 0, "mitglieder": [], "gruppe": gruppe, "gegangen": {}}
        try:
            await self.api.ping_anlegen(
                {"id": conv, "family": self.familie, "blatt": b64(e.bytes), "sig": b64(e.sig), "briefe": _briefe(e)}
            )
        except FamilySyncFehler as err:
            if err.status != 409:
                del self.d["unterh"][conv]
                raise
            self.d["kette"].pop(conv, None)
            await self.epochen_abgleichen(conv)
            await self.nachrichten_abholen(conv)
            return
        self.d["kette"][conv] = [{"epoche": 0, "K": b64(e.K), "blatt": b64(e.bytes), "hash": b64(e.hash)}]
        self.d["unterh"][conv]["mitglieder"] = [m.konto for m in pk.lese_blatt(e.bytes).mitglieder]
        await self._sichern()

    async def _neue_epoche(self, conv: str, mitglieder: list[str]) -> None:
        kette = self.d["kette"][conv]
        letzte = kette[-1]
        e = pk.epoche_anlegen(
            bytes.fromhex(conv), letzte["epoche"] + 1, unb64(letzte["hash"]), self.konto,
            self.aktuelle_karte(self.konto)[0], self.schluessel.sig_seed, self.uhr(), self._empfaenger(mitglieder),
        )
        await self.api.ping_epoche(conv, {"blatt": b64(e.bytes), "sig": b64(e.sig), "briefe": _briefe(e)})
        kette.append({"epoche": letzte["epoche"] + 1, "K": b64(e.K), "blatt": b64(e.bytes), "hash": b64(e.hash)})
        self.d["unterh"][conv]["mitglieder"] = [m.konto for m in pk.lese_blatt(e.bytes).mitglieder]
        await self._sichern()

    async def _neue_epoche_oder_nachziehen(self, conv: str, mitglieder: list[str]) -> None:
        """Wer zuerst kommt, gewinnt: Bei `409` die neue Epoche des anderen übernehmen."""
        try:
            await self._neue_epoche(conv, mitglieder)
        except FamilySyncFehler as err:
            if err.status != 409:
                raise
            await self.epochen_abgleichen(conv)

    def mitglieder(self, conv: str) -> list[str]:
        """Die Personen im letzten Blatt, ohne das Hauskonto."""
        return [m for m in self.d["unterh"].get(conv, {}).get("mitglieder", []) if m != self.konto]

    # MARK: Nachrichten holen, ohne Klartext zu speichern

    async def nachrichten_abholen(self, conv: str) -> None:
        """Rückt `seq` vor, kennt den eigenen Zähler und sieht `verlassen` und `gruppe`."""
        u = self.d["unterh"][conv]
        kette = {g["epoche"]: g for g in self.d["kette"].get(conv, [])}
        geraet = unb64(self.d["geraet"])
        # Letzter Zähler je Absender und Gerät: Was der Server wiederholt oder vertauscht, löste sonst
        # eine Automation ein zweites Mal aus (Protokoll Abschnitt 7, „Empfangen“).
        empfang: dict[str, int] = u.setdefault("empfang", {})
        while True:
            r = await self.api.ping_nachrichten(conv, u["seq"])
            for n in r.get("nachrichten", []):
                if int(n.get("seq", 0)) <= u["seq"]:
                    continue
                u["seq"] = int(n["seq"])
                try:
                    kopf = pk.lese_kopf(unb64(n["kopf"]))
                except (pk.KryptoFehler, KeyError, ValueError):
                    continue
                if kopf.absender == self.konto and pk.gleich(kopf.geraet, geraet) and kopf.zaehler < ZAEHLER_GRENZE:
                    u["zaehler"] = max(u["zaehler"], kopf.zaehler)
                e = kette.get(kopf.epoche)
                if not e or not e.get("K") or not n.get("geheim"):
                    continue
                fa = pk.lese_blatt(unb64(e["blatt"])).fingerabdruck_von(kopf.absender)
                karte = fa and self._karte_von(fa)
                if not karte:
                    continue
                try:
                    _, inhalt = pk.oeffnen(
                        unb64(n["kopf"]), unb64(n["geheim"]), unb64(n["sig"]), unb64(e["K"]),
                        pk.lese_karte(karte).sig_pub, bytes.fromhex(conv), kopf.epoche, kopf.absender,
                    )
                except (pk.KryptoFehler, KeyError, ValueError):
                    continue
                von = f"{kopf.absender}|{kopf.geraet.hex()}"
                if kopf.zaehler >= ZAEHLER_GRENZE or kopf.zaehler <= empfang.get(von, 0):
                    continue
                empfang[von] = kopf.zaehler
                if kopf.art != pk.ART_INHALT:
                    continue
                if inhalt["t"] in ("text", "antwort"):
                    self._melden(conv, kopf, inhalt)
                elif inhalt["t"] == "verlassen":
                    gegangen = u.setdefault("gegangen", {}).setdefault(str(kopf.epoche), [])
                    if kopf.absender not in gegangen:
                        gegangen.append(kopf.absender)
                elif inhalt["t"] == "gruppe" and isinstance(inhalt.get("name"), str):
                    u["titel"] = inhalt["name"]
            await self._sichern()
            if not r.get("mehr"):
                return

    def _melden(self, conv: str, kopf: pk.Kopf, inhalt: dict[str, Any]) -> None:
        """Eine Antwort einer Person, wenn eingeschaltet. Nur frische: Nach einer zurückgespielten
        Sicherung oder einer neu angelegten Unterhaltung kämen sonst alte noch einmal. Nie eine
        verschwindende, die bliebe sonst im Rekorder."""
        text = inhalt.get("text")
        if self.bei_text is None or self.melden == MELDEN_AUS or kopf.absender == self.konto:
            return
        if not isinstance(text, str) or kopf.laeuft_ab:
            return
        gruppe = next((s for s, c in self.d["gruppen"].items() if c == conv), None)
        if gruppe is not None and self.melden != MELDEN_ALLE:
            return
        if abs(self.uhr() - kopf.gesendet) > STUNDE_MS:
            return
        self.bei_text({"konto": kopf.absender, "text": text, "unterhaltung": conv, "gruppe": gruppe,
                       "gesendet": kopf.gesendet})

    def _gegangen(self, conv: str) -> set[str]:
        """Wer in der aktuellen Epoche gegangen ist und im Blatt steht (Abschnitt 6)."""
        u = self.d["unterh"][conv]
        kette = self.d["kette"].get(conv) or []
        if not kette or not u.get("gruppe"):
            return set()
        letzte = kette[-1]
        drin = {m.konto for m in pk.lese_blatt(unb64(letzte["blatt"])).mitglieder}
        return {k for k in u.get("gegangen", {}).get(str(letzte["epoche"]), []) if k in drin and k != self.konto}

    async def _verlassen_nachziehen(self, conv: str) -> None:
        gehen = self._gegangen(conv)
        if not gehen:
            return
        bleiben = [m for m in self.d["unterh"][conv]["mitglieder"] if m not in gehen]
        await self._neue_epoche_oder_nachziehen(conv, bleiben)

    # MARK: Abgleichen

    async def abgleichen(self) -> None:
        """Nach jedem Wecken mit neuem Stand von Ping und alle 15 Minuten: nur eigene Unterhaltungen."""
        if not self.bereit:
            return
        liste = {u["id"]: u for u in await self.api.ping_unterhaltungen() if u.get("id") in self.d["unterh"]}
        for conv, u in list(self.d["unterh"].items()):
            s = liste.get(conv)
            if s is None:
                continue
            async with self._sperre(conv):
                if conv not in self.d["unterh"]:
                    continue  # inzwischen vergessen
                kette = self.d["kette"].get(conv) or []
                if u["seq"] < int(s.get("seq") or 0) or (kette[-1]["epoche"] if kette else -1) < int(s.get("epoch") or 0):
                    await self.epochen_abgleichen(conv)
                    await self.nachrichten_abholen(conv)
                await self._verlassen_nachziehen(conv)

    # MARK: Senden (Abschnitt 7)

    def _zaehlen(self, conv: str) -> None:
        """Zählt gegen die Grenze je Stunde. Gespeichert wird mit dem Zähler in `_versiegeln`."""
        jetzt = self.uhr()
        alle = self.d.setdefault("gesendet", {})
        q = [x for x in alle.get(conv, []) if isinstance(x, int) and jetzt - STUNDE_MS < x <= jetzt + STUNDE_MS]
        if len(q) >= self.je_stunde:
            alle[conv] = q
            zu_viele = PingFehler("zuViele")
            zu_viele.grenze = self.je_stunde
            raise zu_viele
        q.append(jetzt)
        alle[conv] = q

    async def senden_an_person(self, person: str, text: str) -> None:
        await self.inhalt_an_person(person, {"t": "text", "text": text})

    async def senden_an_gruppe(self, schluessel: str, text: str) -> None:
        await self.inhalt_an_gruppe(schluessel, {"t": "text", "text": text})

    async def inhalt_an_person(self, person: str, inhalt: dict[str, Any]) -> None:
        """`text` oder die Karte eines Familiengerichts (Abschnitt 12) in die Unterhaltung zu zweit."""
        self._bereit_pruefen()
        conv = self.kennung_zu_zweit(person)
        async with self._sperre(conv):
            if conv not in self.d["unterh"]:
                await self._karten_frisch()
                if person not in self.personen:
                    await self.karten_abgleichen()  # vielleicht gerade erst eingerichtet
                if person not in self.personen:
                    raise PingFehler("karteFehlt", person)
                self.aktuelle_karte(person)
                await self._anlegen(conv, [person], None)
            # Zu zweit heißt: nur diese beiden im Blatt (Protokoll Abschnitt 6, „Zu zweit“).
            await self._senden(conv, inhalt, nur={person})

    async def inhalt_an_gruppe(self, schluessel: str, inhalt: dict[str, Any], nur: set[str] | None = None) -> None:
        """`nur`: Sendet nur, solange außer Zuhause niemand sonst im Blatt steht, auch nach einem
        neuen Blatt beim Senden (Karte eines Familiengerichts, nie an Vertraute)."""
        self._bereit_pruefen()
        conv = self.d["gruppen"].get(schluessel)
        if not conv:
            raise PingFehler("keineEpoche")
        async with self._sperre(conv):
            await self._senden(conv, inhalt, nur=nur)

    async def gruppe_setzen(self, schluessel: str, name: str, personen: list[str]) -> None:
        """Legt eine Gruppe von Zuhause an oder setzt Name und Personen, einmal, wenn der Admin
        sie in Home Assistant ändert. Danach gilt das letzte Blatt (Abschnitt 12)."""
        self._bereit_pruefen()
        await self.karten_abgleichen()
        for p in personen:
            if p not in self.personen:
                raise PingFehler("karteFehlt", p)
            self.aktuelle_karte(p)
        conv = self.d["gruppen"].get(schluessel)
        if conv and conv in self.d["unterh"]:
            async with self._sperre(conv):
                await self.epochen_abgleichen(conv)
                u = self.d["unterh"][conv]
                if set(self.mitglieder(conv)) != set(personen):
                    await self._neue_epoche_oder_nachziehen(conv, personen)
                if u.get("titel") != name:
                    await self._senden(conv, {"t": "gruppe", "name": name, "familie": False}, zaehlen=False)
            return
        conv = pk.zufall(16).hex()
        async with self._sperre(conv):
            await self._anlegen(conv, personen, schluessel)
            self.d["gruppen"][schluessel] = conv
            await self._sichern()
            await self._senden(conv, {"t": "gruppe", "name": name, "familie": False}, zaehlen=False)

    async def gruppe_vergessen(self, schluessel: str) -> None:
        """Home Assistant schreibt nicht mehr hinein. Die Menschen behalten die Gruppe."""
        conv = self.d["gruppen"].pop(schluessel, None)
        if conv:
            self.d["unterh"].pop(conv, None)
            self.d["kette"].pop(conv, None)
        await self._sichern()

    def gruppe_mitglieder(self, schluessel: str) -> list[str]:
        conv = self.d.get("gruppen", {}).get(schluessel)
        return self.mitglieder(conv) if conv else []

    def _bereit_pruefen(self) -> None:
        if self.zustand == "abgeloest":
            raise PingFehler("abgeloest")
        if not self.bereit:
            raise PingFehler("aus")

    def _sperre(self, conv: str) -> asyncio.Lock:
        return self._sperren.setdefault(conv, asyncio.Lock())

    async def _versiegeln(self, conv: str, inhalt: dict[str, Any], nachricht: bytes, nur: set[str] | None = None) -> pk.Versiegelt:
        await self._karten_frisch()
        await self.epochen_abgleichen(conv)
        kette = self.d["kette"].get(conv) or []
        if not kette or not kette[-1].get("K"):
            raise PingFehler("keineEpoche")
        blatt = pk.lese_blatt(unb64(kette[-1]["blatt"]))
        gehen = self._gegangen(conv)
        alle = [m.konto for m in blatt.mitglieder if m.konto not in gehen]
        # Keinem schicken, dessen Schlüssel sich geändert hat, bis der Admin bestätigt (Abschnitt 12).
        for m in alle:
            if m != self.konto:
                self.aktuelle_karte(m)
        mein = blatt.fingerabdruck_von(self.konto)
        neuere = any(not pk.gleich(self.aktuelle_karte(m.konto)[0], m.fingerabdruck) for m in blatt.mitglieder if m.konto not in gehen)
        if gehen or neuere or mein is None or epoche_alt(blatt.erstellt, self.uhr()):
            await self._neue_epoche_oder_nachziehen(conv, alle)
            kette = self.d["kette"][conv]
            if not kette[-1].get("K"):
                raise PingFehler("keineEpoche")
        if nur is not None:
            # Genau das Blatt, unter dem versiegelt wird: Wer darin steht, kann die Nachricht lesen.
            darin = pk.lese_blatt(unb64(kette[-1]["blatt"])).mitglieder
            if any(m.konto != self.konto and m.konto not in nur for m in darin):
                raise PingFehler("fremd")
        u = self.d["unterh"][conv]
        u["zaehler"] += 1
        await self._sichern()  # nie einen Zähler zweimal, auch nach einem Absturz
        return pk.versiegeln(
            bytes.fromhex(conv), kette[-1]["epoche"], self.konto, unb64(self.d["geraet"]), u["zaehler"],
            self.uhr(), inhalt, unb64(kette[-1]["K"]), self.schluessel.sig_seed, nachricht=nachricht,
        )

    async def _senden(self, conv: str, inhalt: dict[str, Any], zaehlen: bool = True, nur: set[str] | None = None) -> None:
        if zaehlen:
            self._zaehlen(conv)
        nachricht = pk.zufall(16)
        n = await self._versiegeln(conv, inhalt, nachricht, nur)
        netz = 0
        for _ in range(6):
            try:
                await self.api.ping_senden(conv, {"kopf": b64(n.kopf), "geheim": b64(n.geheim), "sig": b64(n.sig)})
                return
            except NichtErreichbar:
                # Dieselben Bytes noch einmal: Kam die erste an, antwortet der Server mit 200.
                netz += 1
                if netz >= 3:
                    raise
                await asyncio.sleep(netz)
            except FamilySyncFehler as err:
                if err.status != 409:
                    raise
                if err.fehler == "mitglieder":
                    await self.karten_abgleichen()
                    drin = set(self.personen) | {self.konto}
                    bisher = self.d["unterh"][conv]["mitglieder"]
                    bleiben = [m for m in bisher if m in drin]
                    if not [m for m in bleiben if m != self.konto]:
                        # Niemand mehr außer Zuhause: nicht still ins Leere senden.
                        raise PingFehler("weg", next((m for m in bisher if m not in drin), None)) from err
                    await self._neue_epoche_oder_nachziehen(conv, bleiben)
                elif err.fehler == "zaehler":
                    await self.nachrichten_abholen(conv)
                elif err.fehler != "epoche":
                    raise
                n = await self._versiegeln(conv, inhalt, nachricht, nur)
        raise PingFehler("keineEpoche")

