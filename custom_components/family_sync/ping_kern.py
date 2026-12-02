"""Der Kern von Ping in Python (ping/docs/PING-PROTOKOLL.md, Abschnitte 1 bis 7 und 12).

Übernommen aus dem JavaScript-Kern in ping/js/ping: Kodierung, Bausteine, HPKE nach RFC 9180,
Kontoschlüssel und Karten, Epochenblätter mit Schlüsselbriefen, Nachrichten. Nur das, was ein
Hauskonto braucht: kein Koppeln, keine Anhänge, kein Wiederherstellungsschlüssel zum Zeigen.
Die Bausteine kommen aus `cryptography`, das Home Assistant selbst mitbringt. Die Tests prüfen
alles gegen die Vektoren aus ping/vektoren (Abschnitt 10). Ohne Home Assistant.
"""

from __future__ import annotations

import hashlib
import hmac as _hmac
import json
import os
import struct
from dataclasses import dataclass
from typing import Any, Callable

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

U64_MAX = 2**53 - 1
LEER = b""
NULL16 = bytes(16)
NULL32 = bytes(32)


class KryptoFehler(Exception):
    """Abgelehnt mit dem Grund aus den Testvektoren, etwa `signatur` oder `aead`."""

    def __init__(self, grund: str) -> None:
        super().__init__(grund)
        self.grund = grund


# MARK: Kodierung (Abschnitt 2)


class Schreiber:
    """Schreibt Bytefolgen fester Form."""

    def __init__(self) -> None:
        self.teile: list[bytes] = []

    def u8(self, v: int) -> Schreiber:
        self.teile.append(bytes([v & 0xFF]))
        return self

    def u16(self, v: int) -> Schreiber:
        if not 0 <= v <= 0xFFFF:
            raise ValueError("u16")
        self.teile.append(struct.pack(">H", v))
        return self

    def u32(self, v: int) -> Schreiber:
        if not 0 <= v <= 0xFFFFFFFF:
            raise ValueError("u32")
        self.teile.append(struct.pack(">I", v))
        return self

    def u64(self, v: int) -> Schreiber:
        if not 0 <= v <= U64_MAX:
            raise ValueError("u64")
        self.teile.append(struct.pack(">Q", v))
        return self

    def str(self, s: str) -> Schreiber:
        b = s.encode("utf-8")
        self.u16(len(b))
        self.teile.append(b)
        return self

    def bytes(self, b: bytes, n: int) -> Schreiber:
        if len(b) != n:
            raise ValueError(f"bytes({n}) bekam {len(b)}")
        self.teile.append(bytes(b))
        return self

    def var(self, b: bytes) -> Schreiber:
        self.u32(len(b))
        self.teile.append(bytes(b))
        return self

    def fertig(self) -> bytes:
        return b"".join(self.teile)


class Leser:
    """Liest streng: zu kurz `kurz`, Rest `rest`, kaputtes UTF-8 `utf8`, zu groß `u64`."""

    def __init__(self, b: bytes) -> None:
        self.b = bytes(b)
        self.i = 0

    def nimm(self, n: int) -> bytes:
        if n < 0 or self.i + n > len(self.b):
            raise KryptoFehler("kurz")
        out = self.b[self.i : self.i + n]
        self.i += n
        return out

    def u8(self) -> int:
        return self.nimm(1)[0]

    def u16(self) -> int:
        return struct.unpack(">H", self.nimm(2))[0]

    def u32(self) -> int:
        return struct.unpack(">I", self.nimm(4))[0]

    def u64(self) -> int:
        v = struct.unpack(">Q", self.nimm(8))[0]
        if v > U64_MAX:
            raise KryptoFehler("u64")
        return v

    def str(self) -> str:
        roh = self.nimm(self.u16())
        try:
            return roh.decode("utf-8")
        except UnicodeDecodeError as err:
            raise KryptoFehler("utf8") from err

    def bytes(self, n: int) -> bytes:
        return self.nimm(n)

    def var(self) -> bytes:
        return self.nimm(self.u32())

    def ende(self) -> None:
        if self.i != len(self.b):
            raise KryptoFehler("rest")


def str_bytes(s: str) -> bytes:
    return Schreiber().str(s).fertig()


def gleich(a: bytes, b: bytes) -> bool:
    return len(a) == len(b) and _hmac.compare_digest(a, b)


# MARK: Bausteine (Abschnitt 1)


def zufall(n: int) -> bytes:
    return os.urandom(n)


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def hmac256(key: bytes, data: bytes) -> bytes:
    return _hmac.new(key, data, hashlib.sha256).digest()


def extract(salt: bytes, ikm: bytes) -> bytes:
    """RFC 5869 Extract, leeres Salz heißt 32 Nullbytes."""
    return hmac256(salt or NULL32, ikm)


def expand(prk: bytes, info: bytes, n: int) -> bytes:
    if n > 255 * 32:
        raise ValueError("expand")
    out = b""
    t = b""
    i = 1
    while len(out) < n:
        t = hmac256(prk, t + info + bytes([i]))
        out += t
        i += 1
    return out[:n]


def hkdf(ikm: bytes, salt: bytes, info: str | bytes, n: int) -> bytes:
    return expand(extract(salt, ikm), info.encode() if isinstance(info, str) else info, n)


def aes_gcm_zu(key: bytes, nonce: bytes, pt: bytes, aad: bytes) -> bytes:
    return AESGCM(key).encrypt(nonce, pt, aad)


def aes_gcm_auf(key: bytes, nonce: bytes, ct: bytes, aad: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(nonce, ct, aad)
    except (InvalidTag, ValueError) as err:
        raise KryptoFehler("aead") from err


def _roh(pub: Any) -> bytes:
    return pub.public_bytes(Encoding.Raw, PublicFormat.Raw)


def x25519_pub(sk: bytes) -> bytes:
    return _roh(X25519PrivateKey.from_private_bytes(sk).public_key())


def x25519(sk: bytes, pk: bytes) -> bytes:
    try:
        out = X25519PrivateKey.from_private_bytes(sk).exchange(X25519PublicKey.from_public_bytes(pk))
    except ValueError as err:
        raise KryptoFehler("x25519") from err
    if out == NULL32:
        raise KryptoFehler("x25519")
    return out


def ed25519_pub(seed: bytes) -> bytes:
    return _roh(Ed25519PrivateKey.from_private_bytes(seed).public_key())


def ed25519_sign(seed: bytes, data: bytes) -> bytes:
    return Ed25519PrivateKey.from_private_bytes(seed).sign(data)


def ed25519_verify(pub: bytes, sig: bytes, data: bytes) -> bool:
    if len(pub) != 32 or len(sig) != 64:
        return False
    try:
        Ed25519PublicKey.from_public_bytes(pub).verify(sig, data)
        return True
    except (InvalidSignature, ValueError):
        return False


# MARK: HPKE (RFC 9180, Modus base, DHKEM(X25519, HKDF-SHA256), HKDF-SHA256, AES-128-GCM)

_V1 = b"HPKE-v1"
_KEM_ID = b"\x00\x20"
_SUITE_KEM = b"KEM" + _KEM_ID
_SUITE = b"HPKE" + _KEM_ID + b"\x00\x01" + b"\x00\x01"


def _labeled_extract(suite: bytes, salt: bytes, label: str, ikm: bytes) -> bytes:
    return extract(salt, _V1 + suite + label.encode() + ikm)


def _labeled_expand(suite: bytes, prk: bytes, label: str, info: bytes, n: int) -> bytes:
    return expand(prk, struct.pack(">H", n) + _V1 + suite + label.encode() + info, n)


def _kem_geheimnis(dh: bytes, enc: bytes, pk_r: bytes) -> bytes:
    prk = _labeled_extract(_SUITE_KEM, LEER, "eae_prk", dh)
    return _labeled_expand(_SUITE_KEM, prk, "shared_secret", enc + pk_r, 32)


def _plan(geheimnis: bytes, info: bytes) -> tuple[bytes, bytes]:
    psk_id_hash = _labeled_extract(_SUITE, LEER, "psk_id_hash", LEER)
    info_hash = _labeled_extract(_SUITE, LEER, "info_hash", info)
    kontext = b"\x00" + psk_id_hash + info_hash
    secret = _labeled_extract(_SUITE, geheimnis, "secret", LEER)
    return _labeled_expand(_SUITE, secret, "key", kontext, 16), _labeled_expand(_SUITE, secret, "base_nonce", kontext, 12)


def hpke_versiegeln(pk_r: bytes, info: bytes, aad: bytes, pt: bytes, sk_e: bytes | None = None) -> tuple[bytes, bytes]:
    """Versiegelt einmal an pk_r. sk_e nur für Testvektoren. Gibt (enc, ct)."""
    sk = sk_e or zufall(32)
    enc = x25519_pub(sk)
    key, nonce = _plan(_kem_geheimnis(x25519(sk, pk_r), enc, pk_r), info)
    return enc, aes_gcm_zu(key, nonce, pt, aad)


def hpke_oeffnen(sk_r: bytes, enc: bytes, info: bytes, aad: bytes, ct: bytes) -> bytes:
    if len(enc) != 32:
        raise KryptoFehler("enc")
    pk_r = x25519_pub(sk_r)
    key, nonce = _plan(_kem_geheimnis(x25519(sk_r, enc), enc, pk_r), info)
    return aes_gcm_auf(key, nonce, ct, aad)


# MARK: Kontoschlüssel und Karten (Abschnitte 3, 4 und 12)


@dataclass(frozen=True)
class Konto:
    A: bytes
    sig_seed: bytes
    sig_pub: bytes
    dh_secret: bytes
    dh_pub: bytes
    tresor: bytes


def konto_aus(A: bytes) -> Konto:
    if len(A) != 32:
        raise ValueError("A braucht 32 Byte")
    sig_seed = hkdf(A, LEER, "PING-SIG-1", 32)
    dh_secret = hkdf(A, LEER, "PING-DH-1", 32)
    return Konto(A, sig_seed, ed25519_pub(sig_seed), dh_secret, x25519_pub(dh_secret), hkdf(A, LEER, "PING-TRESOR-1", 32))


@dataclass(frozen=True)
class Karte:
    konto: str
    generation: int
    sig_pub: bytes
    dh_pub: bytes
    erstellt: int
    vorgaenger: bytes


def karte_bytes(k: Karte) -> bytes:
    return (
        Schreiber().str("PING-KARTE-1").str(k.konto).u32(k.generation).bytes(k.sig_pub, 32)
        .bytes(k.dh_pub, 32).u64(k.erstellt).bytes(k.vorgaenger, 32).fertig()
    )


def lese_karte(b: bytes) -> Karte:
    r = Leser(b)
    if r.str() != "PING-KARTE-1":
        raise KryptoFehler("etikett")
    k = Karte(r.str(), r.u32(), r.bytes(32), r.bytes(32), r.u64(), r.bytes(32))
    r.ende()
    return k


def fingerabdruck(karte: bytes) -> bytes:
    return sha256(karte)


def karte_erstellen(konto: Konto, konto_id: str, generation: int, erstellt: int, neuanfang: bool = False) -> tuple[bytes, bytes]:
    """Karte der Generation 0 oder, beim Neuanfang, einer späteren ohne Vorgänger. Gibt (karte, sig).
    Ein Hauskonto erneuert nie mit Kette, es fängt neu an (Abschnitt 12)."""
    if (generation == 0) == neuanfang:
        raise ValueError("Generation 0 ohne Neuanfang, später nur als Neuanfang")
    b = karte_bytes(Karte(konto_id, generation, konto.sig_pub, konto.dh_pub, erstellt, NULL32))
    return b, ed25519_sign(konto.sig_seed, b)


def karte_gueltig(b: bytes, sig: bytes) -> Karte:
    k = lese_karte(b)
    if not ed25519_verify(k.sig_pub, sig, b):
        raise KryptoFehler("signatur")
    return k


def nachfolger_gueltig(bekannt: bytes, neu: bytes, sig: bytes, vor_sig: bytes | None) -> bool:
    """Eine neuere Karte, die die bekannte unterschrieben hat (Abschnitt 3)."""
    alt = lese_karte(bekannt)
    k = karte_gueltig(neu, sig)
    if k.konto != alt.konto or k.generation != alt.generation + 1:
        return False
    if not gleich(k.vorgaenger, fingerabdruck(bekannt)):
        return False
    return bool(vor_sig) and ed25519_verify(alt.sig_pub, vor_sig, neu)


def tresorbrief_zu(R: bytes, A: bytes, konto_id: str, generation: int, nonce: bytes | None = None) -> bytes:
    """Tresorbrief nach Abschnitt 4. Das Hauskonto nimmt ein R, das es sofort vergisst (Abschnitt 12)."""
    huelle = hkdf(R, LEER, Schreiber().str("PING-WIEDERHERSTELLUNG-1").str(konto_id).fertig(), 32)
    aad = Schreiber().str("PING-TRESORBRIEF-1").str(konto_id).u32(generation).fertig()
    n = nonce or zufall(12)
    return n + aes_gcm_zu(huelle, n, A, aad)


def tresorbrief_auf(R: bytes, brief: bytes, konto_id: str, generation: int) -> bytes:
    if len(brief) < 28:
        raise KryptoFehler("kurz")
    huelle = hkdf(R, LEER, Schreiber().str("PING-WIEDERHERSTELLUNG-1").str(konto_id).fertig(), 32)
    aad = Schreiber().str("PING-TRESORBRIEF-1").str(konto_id).u32(generation).fertig()
    return aes_gcm_auf(huelle, brief[:12], brief[12:], aad)


# MARK: Kennungen (Abschnitte 6 und 12)


def kennung_zu_zweit(familie: str, a: str, b: str, generation: int | None = None) -> bytes:
    """Feste Kennung zu zweit. Mit der Generation des letzten Neuanfangs des Hauskontos hängt
    u32(g) an, wie bei der Notiz an sich selbst."""
    x, y = sorted([a, b], key=lambda s: s.encode())
    w = Schreiber().str("PING-ZWEI-1").str(familie).str(x).str(y)
    if generation:
        w.u32(generation)
    return sha256(w.fertig())[:16]


def kennung_familiengruppe(familie: str) -> bytes:
    return sha256(Schreiber().str("PING-FAMILIENGRUPPE-1").str(familie).fertig())[:16]


def kennung_erweitert(familie: str) -> bytes:
    return sha256(Schreiber().str("PING-ERWEITERT-1").str(familie).fertig())[:16]


# MARK: Epochen (Abschnitt 6)


@dataclass(frozen=True)
class Mitglied:
    konto: str
    fingerabdruck: bytes


@dataclass(frozen=True)
class Blatt:
    unterhaltung: bytes
    epoche: int
    vorgaenger: bytes
    ersteller: str
    ersteller_karte: bytes
    mitglieder: list[Mitglied]
    bindung: bytes
    erstellt: int

    def fingerabdruck_von(self, konto: str) -> bytes | None:
        return next((m.fingerabdruck for m in self.mitglieder if m.konto == konto), None)


def _sortiert(m: list[Mitglied]) -> list[Mitglied]:
    s = sorted(m, key=lambda x: x.konto.encode())
    for i in range(1, len(s)):
        if s[i].konto == s[i - 1].konto:
            raise KryptoFehler("doppelt")
    return s


def blatt_bytes(b: Blatt) -> bytes:
    w = (
        Schreiber().str("PING-EPOCHE-1").bytes(b.unterhaltung, 16).u32(b.epoche).bytes(b.vorgaenger, 32)
        .str(b.ersteller).bytes(b.ersteller_karte, 32).u16(len(b.mitglieder))
    )
    for m in b.mitglieder:
        w.str(m.konto).bytes(m.fingerabdruck, 32)
    return w.bytes(b.bindung, 32).u64(b.erstellt).fertig()


def lese_blatt(b: bytes) -> Blatt:
    r = Leser(b)
    if r.str() != "PING-EPOCHE-1":
        raise KryptoFehler("etikett")
    unterhaltung, epoche, vorgaenger = r.bytes(16), r.u32(), r.bytes(32)
    ersteller, ersteller_karte = r.str(), r.bytes(32)
    mitglieder = [Mitglied(r.str(), r.bytes(32)) for _ in range(r.u16())]
    bindung, erstellt = r.bytes(32), r.u64()
    r.ende()
    if [m.konto for m in _sortiert(mitglieder)] != [m.konto for m in mitglieder]:
        raise KryptoFehler("reihenfolge")
    return Blatt(unterhaltung, epoche, vorgaenger, ersteller, ersteller_karte, mitglieder, bindung, erstellt)


def bindung_von(K: bytes, unterhaltung: bytes, epoche: int) -> bytes:
    return hmac256(K, Schreiber().str("PING-BINDUNG-1").bytes(unterhaltung, 16).u32(epoche).fertig())


def _brief_info(blatt_hash: bytes, konto: str, fa: bytes) -> bytes:
    return Schreiber().str("PING-BRIEF-1").bytes(blatt_hash, 32).str(konto).bytes(fa, 32).fertig()


@dataclass(frozen=True)
class Empfaenger:
    konto: str
    fingerabdruck: bytes
    dh_pub: bytes


@dataclass(frozen=True)
class NeueEpoche:
    K: bytes
    bytes: bytes
    hash: bytes
    sig: bytes
    briefe: list[tuple[str, bytes, bytes]]  # (konto, enc, ct)


def epoche_anlegen(
    unterhaltung: bytes,
    epoche: int,
    vorgaenger: bytes,
    ersteller: str,
    ersteller_karte: bytes,
    sig_seed: bytes,
    erstellt: int,
    empfaenger: list[Empfaenger],
    K: bytes | None = None,
) -> NeueEpoche:
    K = K or zufall(32)
    mitglieder = _sortiert([Mitglied(e.konto, e.fingerabdruck) for e in empfaenger])
    if not any(m.konto == ersteller for m in mitglieder):
        raise KryptoFehler("ersteller")
    b = blatt_bytes(Blatt(unterhaltung, epoche, vorgaenger, ersteller, ersteller_karte, mitglieder,
                          bindung_von(K, unterhaltung, epoche), erstellt))
    h = sha256(b)
    briefe = []
    for e in sorted(empfaenger, key=lambda x: x.konto.encode()):
        enc, ct = hpke_versiegeln(e.dh_pub, _brief_info(h, e.konto, e.fingerabdruck), LEER, K)
        briefe.append((e.konto, enc, ct))
    return NeueEpoche(K, b, h, ed25519_sign(sig_seed, b), briefe)


@dataclass
class Kontext:
    """Was ein Gerät zum Prüfen eines Blatts weiß. karte_von liefert nur angenommene Karten."""

    karte_von: Callable[[bytes], bytes | None]
    ist_nachfolger: Callable[[bytes, bytes], bool]
    voriges: tuple[bytes, Blatt] | None  # (hash, blatt)
    ich: str = ""
    eigene: list[tuple[bytes, bytes]] | None = None  # (fingerabdruck, dhSecret)


def blatt_pruefen(b_bytes: bytes, sig: bytes, k: Kontext) -> tuple[Blatt, bytes]:
    """Abschnitt 6, Punkte 1 bis 4, auch ohne eigenen Brief. Gibt (blatt, hash)."""
    b = lese_blatt(b_bytes)
    ersteller_fa = b.fingerabdruck_von(b.ersteller)
    if not ersteller_fa or not gleich(ersteller_fa, b.ersteller_karte):
        raise KryptoFehler("ersteller")
    roh = k.karte_von(b.ersteller_karte)
    if not roh:
        raise KryptoFehler("karte")
    karte = lese_karte(roh)
    if karte.konto != b.ersteller:
        raise KryptoFehler("karte")
    if not ed25519_verify(karte.sig_pub, sig, b_bytes):
        raise KryptoFehler("signatur")
    if b.epoche == 0:
        if k.voriges or b.vorgaenger != NULL32:
            raise KryptoFehler("vorgaenger")
    else:
        v = k.voriges
        if not v or v[1].epoche != b.epoche - 1 or not gleich(v[0], b.vorgaenger) or not gleich(v[1].unterhaltung, b.unterhaltung):
            raise KryptoFehler("vorgaenger")
        vorher = v[1].fingerabdruck_von(b.ersteller)
        if not vorher or not (gleich(vorher, b.ersteller_karte) or k.ist_nachfolger(vorher, b.ersteller_karte)):
            raise KryptoFehler("ersteller")
    return b, sha256(b_bytes)


def epoche_oeffnen(b_bytes: bytes, sig: bytes, enc: bytes, ct: bytes, k: Kontext) -> tuple[bytes, Blatt, bytes]:
    """Abschnitt 6, Punkte 1 bis 6, öffnet den eigenen Brief. Gibt (K, blatt, hash)."""
    b, h = blatt_pruefen(b_bytes, sig, k)
    mein = b.fingerabdruck_von(k.ich)
    eigen = next((d for fa, d in (k.eigene or []) if mein and gleich(fa, mein)), None)
    if not mein or eigen is None:
        raise KryptoFehler("mitglied")
    K = hpke_oeffnen(eigen, enc, _brief_info(h, k.ich, mein), LEER, ct)
    if len(K) != 32 or not gleich(bindung_von(K, b.unterhaltung, b.epoche), b.bindung):
        raise KryptoFehler("bindung")
    return K, b, h


# MARK: Nachrichten (Abschnitt 7)

ART_INHALT, ART_LOESCHEN, ART_AUFBEWAHRUNG = 0, 1, 2


@dataclass(frozen=True)
class Kopf:
    unterhaltung: bytes
    epoche: int
    absender: str
    geraet: bytes
    zaehler: int
    nachricht: bytes
    gesendet: int
    laeuft_ab: int
    art: int
    ziel: bytes
    nonce: bytes


def kopf_bytes(k: Kopf) -> bytes:
    if k.zaehler < 1:
        raise ValueError("zaehler")
    return (
        Schreiber().u8(1).bytes(k.unterhaltung, 16).u32(k.epoche).str(k.absender).bytes(k.geraet, 16)
        .u64(k.zaehler).bytes(k.nachricht, 16).u64(k.gesendet).u64(k.laeuft_ab).u8(k.art)
        .bytes(k.ziel, 16).bytes(k.nonce, 12).fertig()
    )


def lese_kopf(b: bytes) -> Kopf:
    r = Leser(b)
    if r.u8() != 1:
        raise KryptoFehler("fassung")
    k = Kopf(r.bytes(16), r.u32(), r.str(), r.bytes(16), r.u64(), r.bytes(16), r.u64(), r.u64(), r.u8(), r.bytes(16), r.bytes(12))
    r.ende()
    if k.zaehler < 1:
        raise KryptoFehler("zaehler")
    if k.art > 2:
        raise KryptoFehler("art")
    if k.art == ART_INHALT and k.ziel != NULL16:
        raise KryptoFehler("ziel")
    return k


def zielgroesse(n: int) -> int:
    g = 256
    while g < n and g < 65536:
        g *= 2
    if n <= g:
        return g
    return -(-n // 65536) * 65536


def auffuellen(x: bytes) -> bytes:
    out = bytearray(zielgroesse(len(x) + 1))
    out[: len(x)] = x
    out[len(x)] = 0x80
    return bytes(out)


def entfuellen(x: bytes) -> bytes:
    i = len(x) - 1
    while i >= 0 and x[i] == 0:
        i -= 1
    if i < 0 or x[i] != 0x80 or len(x) != zielgroesse(i + 1):
        raise KryptoFehler("auffuellung")
    return x[:i]


def _sig_eingabe(kopf: bytes, geheim_hash: bytes) -> bytes:
    return Schreiber().str("PING-SIG-1").var(kopf).bytes(geheim_hash, 32).fertig()


def _schluessel(K: bytes, nachricht: bytes) -> bytes:
    return hkdf(K, nachricht, "PING-NACHRICHT-1", 32)


@dataclass(frozen=True)
class Versiegelt:
    kopf: bytes
    geheim: bytes
    sig: bytes


def versiegeln(
    unterhaltung: bytes,
    epoche: int,
    absender: str,
    geraet: bytes,
    zaehler: int,
    gesendet: int,
    inhalt: dict[str, Any],
    K: bytes,
    sig_seed: bytes,
    nachricht: bytes | None = None,
    art: int = ART_INHALT,
    ziel: bytes = NULL16,
    nonce: bytes | None = None,
) -> Versiegelt:
    k = Kopf(unterhaltung, epoche, absender, geraet, zaehler, nachricht or zufall(16), gesendet, 0, art, ziel, nonce or zufall(12))
    kb = kopf_bytes(k)
    klar = auffuellen(json.dumps(inhalt, ensure_ascii=False, separators=(",", ":")).encode())
    geheim = aes_gcm_zu(_schluessel(K, k.nachricht), k.nonce, klar, kb)
    return Versiegelt(kb, geheim, ed25519_sign(sig_seed, _sig_eingabe(kb, sha256(geheim))))


def pruefen(kopf: bytes, geheim: bytes, sig: bytes, sig_pub: bytes) -> Kopf:
    """Nur Kopf und Signatur, wie der Server."""
    k = lese_kopf(kopf)
    if not ed25519_verify(sig_pub, sig, _sig_eingabe(kopf, sha256(geheim))):
        raise KryptoFehler("signatur")
    return k


def grabstein_pruefen(kopf: bytes, geheim_hash: bytes, sig: bytes, sig_pub: bytes) -> Kopf:
    k = lese_kopf(kopf)
    if not ed25519_verify(sig_pub, sig, _sig_eingabe(kopf, geheim_hash)):
        raise KryptoFehler("signatur")
    return k


def oeffnen(
    kopf: bytes, geheim: bytes, sig: bytes, K: bytes, sig_pub: bytes, unterhaltung: bytes, epoche: int, absender: str
) -> tuple[Kopf, dict[str, Any]]:
    """Prüft und öffnet gegen das, was das Gerät erwartet."""
    k = pruefen(kopf, geheim, sig, sig_pub)
    if k.absender != absender:
        raise KryptoFehler("absender")
    if k.epoche != epoche:
        raise KryptoFehler("epoche")
    if not gleich(k.unterhaltung, unterhaltung):
        raise KryptoFehler("unterhaltung")
    klar = entfuellen(aes_gcm_auf(_schluessel(K, k.nachricht), k.nonce, geheim, kopf))
    try:
        inhalt = json.loads(klar.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as err:
        raise KryptoFehler("inhalt") from err
    if not isinstance(inhalt, dict) or not isinstance(inhalt.get("t"), str):
        raise KryptoFehler("inhalt")
    return k, inhalt


def lese_aufbewahrung(ziel: bytes) -> dict[str, int]:
    r = Leser(ziel)
    a = {"verlauf": r.u32(), "anhaenge": r.u32(), "ab": r.u64()}
    r.ende()
    return a
