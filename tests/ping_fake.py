"""Ein Ping-Server im Speicher, der prüft wie sync/server/ping.go, soweit es ohne Schlüssel geht,
und Menschen, die mit dem Kern öffnen, was Home Assistant schickt."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from typing import Any

from custom_components.family_sync import ping_kern as pk
from custom_components.family_sync.api import FamilySyncFehler, NichtErreichbar

FAMILIE = "fam1"
HAUS = "haus1"


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def unb64(s: str) -> bytes:
    return base64.b64decode(s)


def fehler(status: int, grund: str) -> FamilySyncFehler:
    return FamilySyncFehler(status, grund, {"error": grund})


@dataclass
class Conv:
    family: str
    epochen: list[dict[str, Any]] = field(default_factory=list)  # {blatt, sig, briefe{konto: {enc, ct}}}
    msgs: list[dict[str, Any]] = field(default_factory=list)
    zaehler: dict[tuple[str, bytes], int] = field(default_factory=dict)


class PingServer:
    """Die Pfade aus Abschnitt 8 für ein angemeldetes Konto je Aufruf (`als`)."""

    def __init__(self) -> None:
        self.familie_mitglieder = {"anna", "ben"}
        self.ping_an = True
        # Ein Server vor PR 662 kennt die Ping-Pfade für das Hauskonto nicht: 403 haus.
        self.haus_verboten = False
        self.karten: dict[str, list[dict[str, Any]]] = {}
        self.tresor: dict[str, str] = {}
        self.convs: dict[str, Conv] = {}
        self.seq = 0
        self.netz_weg = 0  # so viele Anfragen scheitern ohne Verbindung
        self.angenommen_ohne_antwort = 0  # so viele POST msg kommen an, die Antwort nicht

    def als(self, konto: str) -> Client:
        return Client(self, konto)

    # Hilfen

    def _aktuelle(self, konto: str) -> dict[str, Any] | None:
        return self.karten.get(konto, [None])[-1] if self.karten.get(konto) else None

    def _in_familie(self, konto: str) -> bool:
        return konto in self.familie_mitglieder or konto == HAUS

    def _blatt_pruefen(self, konto: str, conv: str, c: Conv | None, blatt_b: bytes, sig: bytes, briefe: list) -> None:
        try:
            b = pk.lese_blatt(blatt_b)
        except pk.KryptoFehler as err:
            raise fehler(400, "blatt") from err
        if b.unterhaltung.hex() != conv or b.ersteller != konto:
            raise fehler(400, "ersteller")
        karte = self._aktuelle(konto)
        fa = pk.fingerabdruck(unb64(karte["karte"])) if karte else None
        if fa is None or b.ersteller_karte != fa or b.fingerabdruck_von(konto) != fa:
            raise fehler(400, "ersteller")
        if not pk.ed25519_verify(pk.lese_karte(unb64(karte["karte"])).sig_pub, sig, blatt_b):
            raise fehler(400, "signatur")
        if c is None:
            if b.epoche != 0 or b.vorgaenger != pk.NULL32:
                raise fehler(400, "vorgaenger")
        else:
            letzte = c.epochen[-1]
            if b.epoche != len(c.epochen):
                raise fehler(409, "epoche")
            if b.vorgaenger != pk.sha256(letzte["blatt"]):
                raise fehler(400, "vorgaenger")
            if pk.lese_blatt(letzte["blatt"]).fingerabdruck_von(konto) is None:
                raise fehler(400, "ersteller")
        for m in b.mitglieder:
            mk = self._aktuelle(m.konto)
            if not self._in_familie(m.konto) or not mk or pk.fingerabdruck(unb64(mk["karte"])) != m.fingerabdruck:
                raise fehler(400, "mitglied")
        if sorted(x["konto"] for x in briefe) != sorted(m.konto for m in b.mitglieder):
            raise fehler(400, "briefe")

    def _sichtbar(self, konto: str, c: Conv) -> bool:
        return pk.lese_blatt(c.epochen[-1]["blatt"]).fingerabdruck_von(konto) is not None and self._in_familie(konto)


class Client:
    """Spricht wie api.FamilySyncApi, angemeldet als ein Konto."""

    def __init__(self, s: PingServer, konto: str) -> None:
        self.s = s
        self.konto = konto
        self.aufrufe: list[str] = []

    def _netz(self, was: str) -> None:
        self.aufrufe.append(was)
        if self.s.netz_weg > 0:
            self.s.netz_weg -= 1
            raise NichtErreichbar("weg")
        if self.konto == HAUS and self.s.haus_verboten:
            raise fehler(403, "haus")
        if not self.s.ping_an:
            raise fehler(404, "not-found")

    async def ping_karte(self) -> dict[str, Any]:
        self._netz("GET card")
        if not self.s.karten.get(self.konto):
            raise fehler(404, "karte")
        return {"karten": list(self.s.karten[self.konto]), "tresor": self.s.tresor[self.konto], "ahnen": None}

    async def ping_karte_ablegen(self, body: dict[str, Any]) -> None:
        self._netz("PUT card")
        karte = unb64(body["karte"])
        try:
            k = pk.karte_gueltig(karte, unb64(body["sig"]))
        except pk.KryptoFehler as err:
            raise fehler(400, err.grund) from err
        if k.konto != self.konto:
            raise fehler(400, "karte")
        bisher = self.s.karten.get(self.konto, [])
        if k.generation != len(bisher):
            raise fehler(400, "generation")
        if k.generation > 0 and not body.get("neuanfang"):
            if not body.get("vorSig") or not pk.nachfolger_gueltig(unb64(bisher[-1]["karte"]), karte, unb64(body["sig"]), unb64(body["vorSig"])):
                raise fehler(400, "vorgaenger")
        if body.get("neuanfang") and k.vorgaenger != pk.NULL32:
            raise fehler(400, "vorgaenger")
        if not body.get("tresor"):
            raise fehler(400, "tresor")
        self.s.karten.setdefault(self.konto, []).append({"karte": body["karte"], "sig": body["sig"], "vorSig": body.get("vorSig")})
        self.s.tresor[self.konto] = body["tresor"]

    async def ping_karten(self, familie: str) -> list[dict[str, Any]]:
        self._netz("GET cards")
        if familie != FAMILIE:
            raise fehler(403, "forbidden")
        # Das Hauskonto steht nie darin (Abschnitt 12).
        return [{"konto": k, "karten": list(v)} for k, v in sorted(self.s.karten.items()) if k in self.s.familie_mitglieder]

    async def ping_unterhaltungen(self) -> list[dict[str, Any]]:
        self._netz("GET conv")
        out = []
        for i, c in self.s.convs.items():
            if self.s._sichtbar(self.konto, c):
                seq = max((m["seq"] for m in c.msgs), default=0)
                out.append({"id": i, "family": c.family, "epoch": len(c.epochen) - 1, "seq": str(seq),
                            "members": [m.konto for m in pk.lese_blatt(c.epochen[-1]["blatt"]).mitglieder]})
        return out

    async def ping_anlegen(self, body: dict[str, Any]) -> None:
        self._netz("POST conv")
        if body["id"] in self.s.convs:
            raise fehler(409, "id")
        b = unb64(body["blatt"])
        self.s._blatt_pruefen(self.konto, body["id"], None, b, unb64(body["sig"]), body["briefe"])
        if body["id"] in (pk.kennung_familiengruppe(FAMILIE).hex(), pk.kennung_erweitert(FAMILIE).hex()):
            if pk.lese_blatt(b).fingerabdruck_von(HAUS) is not None:
                raise fehler(400, "mitglied")
        self.s.convs[body["id"]] = Conv(body["family"], [{"blatt": b, "sig": unb64(body["sig"]), "briefe": {x["konto"]: x for x in body["briefe"]}}])

    def _conv(self, conv: str) -> Conv:
        c = self.s.convs.get(conv)
        if not c or not self.s._sichtbar(self.konto, c):
            raise fehler(404, "not-found")
        return c

    async def ping_epoche(self, conv: str, body: dict[str, Any]) -> None:
        self._netz("POST epoch")
        c = self._conv(conv)
        b = unb64(body["blatt"])
        self.s._blatt_pruefen(self.konto, conv, c, b, unb64(body["sig"]), body["briefe"])
        c.epochen.append({"blatt": b, "sig": unb64(body["sig"]), "briefe": {x["konto"]: x for x in body["briefe"]}})

    async def ping_epochen(self, conv: str, ab: int) -> list[dict[str, Any]]:
        self._netz("GET epochs")
        c = self._conv(conv)
        out = []
        for i, e in enumerate(c.epochen[ab:], ab):
            x: dict[str, Any] = {"epoch": i, "blatt": b64(e["blatt"]), "sig": b64(e["sig"])}
            if self.konto in e["briefe"]:
                x["brief"] = {"enc": e["briefe"][self.konto]["enc"], "ct": e["briefe"][self.konto]["ct"]}
            out.append(x)
        return out

    async def ping_conv_karten(self, conv: str) -> list[dict[str, Any]]:
        self._netz("GET conv cards")
        c = self._conv(conv)
        konten = {m.konto for e in c.epochen for m in pk.lese_blatt(e["blatt"]).mitglieder}
        return [{"konto": k, **x} for k in sorted(konten) for x in self.s.karten.get(k, [])]

    async def ping_senden(self, conv: str, body: dict[str, Any]) -> dict[str, Any]:
        self._netz("POST msg")
        c = self._conv(conv)
        kopf_b = unb64(body["kopf"])
        kopf = pk.lese_kopf(kopf_b)
        for m in c.msgs:
            if m["kopf"].nachricht == kopf.nachricht:
                if m["kopf_b"] == kopf_b:
                    return {"seq": str(m["seq"])}
                raise fehler(409, "nachricht")
        blatt = pk.lese_blatt(c.epochen[-1]["blatt"])
        if any(not self.s._in_familie(m.konto) for m in blatt.mitglieder):
            raise fehler(409, "mitglieder")
        if kopf.unterhaltung.hex() != conv or kopf.absender != self.konto:
            raise fehler(400, "kopf")
        if kopf.epoche != len(c.epochen) - 1:
            raise fehler(409, "epoche")
        fa = blatt.fingerabdruck_von(self.konto)
        karte = next(x for x in self.s.karten[self.konto] if pk.fingerabdruck(unb64(x["karte"])) == fa)
        try:
            pk.pruefen(kopf_b, unb64(body["geheim"]), unb64(body["sig"]), pk.lese_karte(unb64(karte["karte"])).sig_pub)
        except pk.KryptoFehler as err:
            raise fehler(400, "signatur") from err
        schl = (kopf.absender, kopf.geraet)
        if kopf.zaehler <= c.zaehler.get(schl, 0):
            raise fehler(409, "zaehler")
        c.zaehler[schl] = kopf.zaehler
        self.s.seq += 1
        c.msgs.append({"seq": self.s.seq, "kopf": kopf, "kopf_b": kopf_b, "geheim": body["geheim"], "sig": body["sig"]})
        if self.s.angenommen_ohne_antwort > 0:
            self.s.angenommen_ohne_antwort -= 1
            raise NichtErreichbar("Antwort verloren")
        return {"seq": str(self.s.seq)}

    async def ping_nachrichten(self, conv: str, nach: int) -> dict[str, Any]:
        self._netz("GET msg")
        c = self._conv(conv)
        mit_brief = {i for i, e in enumerate(c.epochen) if self.konto in e["briefe"]}
        out = [
            {"seq": str(m["seq"]), "kopf": b64(m["kopf_b"]), "geheim": m["geheim"], "geheimHash": "", "sig": m["sig"], "empfangen": 0}
            for m in c.msgs
            if m["seq"] > nach and m["kopf"].epoche in mit_brief
        ]
        return {"nachrichten": out, "mehr": False}


class Mensch:
    """Ein Konto mit Ping in der Familie, das liest und schreibt wie eine App."""

    def __init__(self, server: PingServer, konto: str, A: bytes | None = None) -> None:
        self.server = server
        self.konto = konto
        self.A = A or pk.zufall(32)
        self.k = pk.konto_aus(self.A)
        self.api = server.als(konto)
        self.geraet = pk.zufall(16)
        self.zaehler = 0

    async def einrichten(self, neuanfang: bool = False) -> None:
        gen = len(self.server.karten.get(self.konto, []))
        karte, sig = pk.karte_erstellen(self.k, self.konto, gen, 1_700_000_000_000 + gen, neuanfang=neuanfang)
        body = {"karte": b64(karte), "sig": b64(sig), "tresor": b64(b"x")}
        if neuanfang:
            body["neuanfang"] = True
        await self.api.ping_karte_ablegen(body)

    def fa(self) -> bytes:
        """Der Fingerabdruck der Karte zu diesem Schlüssel, nicht unbedingt der neuesten."""
        for x in self.server.karten[self.konto]:
            karte = unb64(x["karte"])
            if pk.lese_karte(karte).sig_pub == self.k.sig_pub:
                return pk.fingerabdruck(karte)
        raise KeyError(self.konto)

    def lesen(self, conv: str) -> list[dict[str, Any]]:
        """Öffnet jede Nachricht mit dem Brief der Epoche, prüft wie eine App ohne Kette."""
        c = self.server.convs[conv]
        alle_karten = {pk.fingerabdruck(unb64(x["karte"])): unb64(x["karte"]) for v in self.server.karten.values() for x in v}
        out = []
        K_je = {}
        for i, e in enumerate(c.epochen):
            if self.konto not in e["briefe"] or pk.lese_blatt(e["blatt"]).fingerabdruck_von(self.konto) != self.fa():
                continue  # kein Brief, oder einer an eine eigene Karte ohne diesen Schlüssel
            br = e["briefe"][self.konto]
            voriges = (pk.sha256(c.epochen[i - 1]["blatt"]), pk.lese_blatt(c.epochen[i - 1]["blatt"])) if i else None
            k = pk.Kontext(alle_karten.get, lambda a, b: True, voriges, self.konto, [(self.fa(), self.k.dh_secret)])
            K, blatt, _ = pk.epoche_oeffnen(e["blatt"], e["sig"], unb64(br["enc"]), unb64(br["ct"]), k)
            K_je[i] = (K, blatt)
        for m in c.msgs:
            kopf = m["kopf"]
            if kopf.epoche not in K_je:
                continue
            K, blatt = K_je[kopf.epoche]
            sig_pub = pk.lese_karte(alle_karten[blatt.fingerabdruck_von(kopf.absender)]).sig_pub
            _, inhalt = pk.oeffnen(m["kopf_b"], unb64(m["geheim"]), unb64(m["sig"]), K, sig_pub, bytes.fromhex(conv), kopf.epoche, kopf.absender)
            out.append({"von": kopf.absender, "epoche": kopf.epoche, **inhalt})
        return out

    async def schreiben(self, conv: str, inhalt: dict[str, Any], gesendet: int = 1) -> None:
        c = self.server.convs[conv]
        i = len(c.epochen) - 1
        e = c.epochen[i]
        br = e["briefe"][self.konto]
        alle = {pk.fingerabdruck(unb64(x["karte"])): unb64(x["karte"]) for v in self.server.karten.values() for x in v}
        voriges = (pk.sha256(c.epochen[i - 1]["blatt"]), pk.lese_blatt(c.epochen[i - 1]["blatt"])) if i else None
        K, _, _ = pk.epoche_oeffnen(e["blatt"], e["sig"], unb64(br["enc"]), unb64(br["ct"]),
                                    pk.Kontext(alle.get, lambda a, b: True, voriges, self.konto, [(self.fa(), self.k.dh_secret)]))
        self.zaehler += 1
        n = pk.versiegeln(bytes.fromhex(conv), i, self.konto, self.geraet, self.zaehler, gesendet, inhalt, K, self.k.sig_seed)
        await self.api.ping_senden(conv, {"kopf": b64(n.kopf), "geheim": b64(n.geheim), "sig": b64(n.sig)})


class SpeicherImSpeicher:
    def __init__(self) -> None:
        self.daten: dict[str, Any] | None = None
        self.geschrieben = 0

    async def laden(self) -> dict[str, Any] | None:
        import copy

        return copy.deepcopy(self.daten)

    async def sichern(self, daten: dict[str, Any]) -> None:
        import copy

        self.daten = copy.deepcopy(daten)
        self.geschrieben += 1
