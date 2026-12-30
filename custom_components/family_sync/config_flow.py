"""Einrichtung mit Gerätecode (docs/HOME-ASSISTANT.md 5.1, Protokoll Abschnitt 49).

1. Adresse des Servers.
2. Home Assistant startet einen Gerätecode der Art `haus` und zeigt ihn mit einem Link, der den
   Web-Client auf der Seite Familie mit dem Code öffnet. Der Admin der Familie bestätigt dort.
3. Home Assistant fragt im Takt des Servers nach, bis das Token kommt oder der Code abläuft.
Eine erneute Anmeldung (401) läuft genauso und behält die Einrichtung.

Die Optionen legen Gruppen von Zuhause für Ping an und ändern sie (docs/HOME-ASSISTANT.md 8.3).
Die Personen gelten, wie das letzte Blatt sie nennt: Wer gegangen ist, fehlt auch hier. Vertraute
sind in der Auswahl gekennzeichnet (12.1, L9). Dazu: welche Kalender die Sensoren der Termine
zeigen (L2), wohin „Alle Einkäufe“ neue Artikel einträgt (12.2) und wie viele Ping je Stunde und Unterhaltung gehen (L10).
"""

from __future__ import annotations

import asyncio
import secrets
import time
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    ConfigEntry,
    ConfigEntryState,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
)

from . import gerichte, heute
from .abgleich import neuer_knoten
from .api import (
    Abgemeldet,
    FamilySyncApi,
    FamilySyncFehler,
    NichtErreichbar,
    pruefe_adresse,
)
from .const import (
    CONF_ANTWORTEN,
    CONF_GRUPPEN,
    CONF_JE_STUNDE,
    CONF_KNOTEN,
    CONF_SERVER,
    CONF_TERMIN_KALENDER,
    CONF_TOKEN,
    CONF_ZIELLISTE,
    DOMAIN,
    JE_STUNDE_MAX,
    JE_STUNDE_VORGABE,
    LOGGER,
    STANDARD_SERVER,
)
from .ping_dienst import PingFehler
from .ping_kern import KryptoFehler


class ZuAlt(Exception):
    """Der Server gibt beim Gerätecode eine Uhr: Er kennt Abschnitt 49 nicht."""


class Abgelaufen(Exception):
    """Der Code gilt nicht mehr."""


def code_text(code: str) -> str:
    """K7Q4MX als K7Q-4MX, wie die Apps ihn zeigen."""
    return code[:3] + "-" + code[3:] if len(code) == 6 else code


class FamilySyncConfigFlow(ConfigFlow, domain=DOMAIN):
    """Family Sync über einen Gerätecode anbinden. Scheitert ein Schritt, führt der Ablauf zum
    Formular zurück, mit dem Grund als Fehler, und ein neuer Versuch holt einen neuen Code."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return GruppenFlow()

    def __init__(self) -> None:
        self._server: str = STANDARD_SERVER
        self._code: dict[str, Any] | None = None
        self._aufgabe: asyncio.Task[None] | None = None
        self._token: str | None = None
        self._me: dict[str, Any] = {}
        self._fehler: str = "unbekannt"

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        fehler: dict[str, str] = {}
        if user_input is not None:
            adresse = pruefe_adresse(user_input[CONF_SERVER])
            if adresse is None:
                fehler[CONF_SERVER] = "adresse"
            else:
                self._server = adresse
                return await self.async_step_code()
        return self._formular(fehler)

    def _formular(self, fehler: dict[str, str]) -> ConfigFlowResult:
        """Das erste Formular, bei einer erneuten Anmeldung die Bestätigung, mit Fehlern."""
        if self.source == SOURCE_REAUTH:
            return self.async_show_form(
                step_id="reauth_confirm",
                description_placeholders={"server": self._server},
                errors=fehler,
            )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({vol.Required(CONF_SERVER, default=self._server): str}),
            errors=fehler,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        self._server = entry_data[CONF_SERVER]
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self._formular({})
        return await self.async_step_code()

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        api = FamilySyncApi(async_get_clientsession(self.hass), self._server)
        if self._code is None:
            try:
                self._code = await api.geraetecode()
            except NichtErreichbar:
                return self._formular({"base": "nicht_erreichbar"})
            except FamilySyncFehler as err:
                LOGGER.warning("Gerätecode abgelehnt: %s", err)
                return self._formular({"base": "code_abgelehnt"})
        if self._aufgabe is None:
            self._aufgabe = self.hass.async_create_task(self._abholen(api))
        if self._aufgabe.done():
            if err := self._aufgabe.exception():
                self._fehler = _grund(err)
                return self.async_show_progress_done(next_step_id="gescheitert")
            return self.async_show_progress_done(next_step_id="fertig")
        code = self._code["user_code"]
        return self.async_show_progress(
            step_id="code",
            progress_action="bestaetigen",
            description_placeholders={
                "code": code_text(code),
                "link": f"{self._server}/app/#haus={code}",
            },
            progress_task=self._aufgabe,
        )

    async def _abholen(self, api: FamilySyncApi) -> None:
        assert self._code is not None
        takt = max(int(self._code.get("interval") or 5), 2)
        ende = self._code.get("expires")
        while True:
            if isinstance(ende, int) and time.time() * 1000 > ende:
                raise Abgelaufen
            await asyncio.sleep(takt)
            try:
                antwort = await api.abholen(self._code["poll"])
            except Abgemeldet as err:
                raise Abgelaufen from err
            except NichtErreichbar:
                continue
            if antwort is None:
                continue
            self._token = antwort["token"]
            angemeldet = FamilySyncApi(api.session, self._server, self._token)
            self._me = await angemeldet.me()
            if self._me.get("art") != "haus":
                # Ein älterer Server hat eine Uhr angemeldet. Der Weg zurück zum Formular meldet sie ab.
                raise ZuAlt
            return

    async def _token_abmelden(self) -> None:
        """Ein Token, das nicht in eine Einrichtung geht, wieder abmelden, damit am Server kein
        Gerät verwaist."""
        token, self._token = self._token, None
        if not token:
            return
        try:
            await FamilySyncApi(async_get_clientsession(self.hass), self._server, token).abmelden()
        except (FamilySyncFehler, NichtErreichbar):
            pass

    async def _neu_versuchen(self, grund: str) -> ConfigFlowResult:
        """Zurück zum Formular: Token abmelden, Code und Abholen vergessen."""
        await self._token_abmelden()
        self._code = None
        self._aufgabe = None
        self._me = {}
        return self._formular({"base": grund})

    async def async_step_gescheitert(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._neu_versuchen(self._fehler)

    async def async_step_fertig(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._token is not None
        familie = self._me.get("family", "")
        await self.async_set_unique_id(f"{self._server}|{familie}")
        if self.source == SOURCE_REAUTH:
            if self.unique_id != self._get_reauth_entry().unique_id:
                return await self._neu_versuchen("andere_familie")
            token, self._token = self._token, None
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data_updates={CONF_TOKEN: token}
            )
        if self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, self.unique_id):
            # Schon eingerichtet: das neue Gerät wieder abmelden, damit es nicht verwaist.
            await self._token_abmelden()
            return self.async_abort(reason="already_configured")
        token, self._token = self._token, None
        return self.async_create_entry(
            title=self._me.get("familyName") or self._me.get("display") or "Family Sync",
            data={CONF_SERVER: self._server, CONF_TOKEN: token, CONF_KNOTEN: neuer_knoten()},
        )

    @callback
    def async_remove(self) -> None:
        """Schließt jemand den Ablauf, nachdem das Token kam, aber bevor es in eine Einrichtung
        ging, wird es abgemeldet."""
        if self._token:
            self.hass.async_create_background_task(self._token_abmelden(), "family_sync_abmelden")


def _grund(err: BaseException) -> str:
    if isinstance(err, ZuAlt):
        return "zu_alt"
    if isinstance(err, Abgelaufen):
        return "abgelaufen"
    if isinstance(err, NichtErreichbar):
        return "nicht_erreichbar"
    LOGGER.warning("Anmeldung gescheitert: %s", err)
    return "unbekannt"


class GruppenFlow(OptionsFlowWithReload):
    """Gruppen von Zuhause: anlegen, Name und Personen ändern, vergessen. Dazu die Kalender der
    Termine und die Grenze für Ping."""

    def __init__(self) -> None:
        self._schluessel: str | None = None

    def _pflege(self):
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return None
        p = self.config_entry.runtime_data.ping
        return p if p is not None and p.dienst.bereit else None

    def _ohne_ping(self) -> ConfigFlowResult:
        """Ohne Ping gibt es nichts einzustellen. Die Meldung sagt, warum, und was hilft."""
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="nicht_geladen")
        p = self.config_entry.runtime_data.ping
        if p is not None and p.dienst.zustand == "abgeloest":
            return self.async_abort(reason="ping_abgeloest")
        return self.async_abort(reason="ping_aus")

    def _gruppen(self) -> dict[str, str]:
        return dict(self.config_entry.options.get(CONF_GRUPPEN, {}))

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if self.config_entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="nicht_geladen")
        menue = ["neu"]
        if self._gruppen():
            menue.append("bearbeiten")
        menue.append("termine")
        if self._ziellisten():
            menue.append("zielliste")
        menue += ["grenze", "antworten"]
        return self.async_show_menu(step_id="init", menu_options=menue)

    async def async_step_termine(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Welche Kalender „Termine heute“ und „Termine morgen“ zeigen. „Essen“ nie."""
        k = self.config_entry.runtime_data
        kalender = [x for x in k.data.kalender if not heute.ist_essen(x)]
        if user_input is not None:
            return self.async_create_entry(
                data={**self.config_entry.options, CONF_TERMIN_KALENDER: list(user_input.get("kalender") or [])}
            )
        namen = [x.get("name") for x in kalender]
        auswahl = [
            SelectOptionDict(
                value=heute.schluessel(x),
                label=f"{x.get('name')} ({x.get('spaceName')})" if namen.count(x.get("name")) > 1 and x.get("spaceName") else str(x.get("name") or ""),
            )
            for x in kalender
        ]
        da = {o["value"] for o in auswahl}
        jetzt = self.config_entry.options.get(CONF_TERMIN_KALENDER)
        vorgabe = [s for s in (jetzt if jetzt is not None else heute.vorgabe(kalender)) if s in da]
        return self.async_show_form(
            step_id="termine",
            data_schema=vol.Schema({
                vol.Optional("kalender", default=vorgabe): SelectSelector(SelectSelectorConfig(options=auswahl, multiple=True)),
            }),
        )

    def _ziellisten(self) -> list[SelectOptionDict]:
        """Die Listen, in die Home Assistant eintragen darf, gleiche Namen mit der Sichtbarkeit dahinter."""
        k = self.config_entry.runtime_data
        namen = [liste["name"] for _, liste in k.data.listen.values()]
        aus = []
        for ident, (space, liste) in k.data.listen.items():
            if k.darf_eintragen(space, liste):
                bereich = (k.zugriff(space) or {}).get("name")
                mehrmals = namen.count(liste["name"]) > 1 and bereich
                aus.append(SelectOptionDict(value=ident, label=f"{liste['name']} ({bereich})" if mehrmals else liste["name"]))
        return aus

    async def async_step_zielliste(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """In welche Liste „Alle Einkäufe“ neue Artikel einträgt (docs/HOME-ASSISTANT.md 12.2)."""
        if user_input is not None:
            return self.async_create_entry(
                data={**self.config_entry.options, CONF_ZIELLISTE: user_input[CONF_ZIELLISTE]}
            )
        auswahl = self._ziellisten()
        jetzt = self.config_entry.options.get(CONF_ZIELLISTE)
        feld = vol.Required(CONF_ZIELLISTE, default=jetzt) if jetzt in {o["value"] for o in auswahl} else vol.Required(CONF_ZIELLISTE)
        return self.async_show_form(
            step_id="zielliste",
            data_schema=vol.Schema({feld: SelectSelector(SelectSelectorConfig(options=auswahl))}),
        )

    async def async_step_antworten(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ob Antworten in Ping als Ereignis kommen (L6). Vorgabe aus: Der Rekorder speichert
        Ereignisse mit Text, und wer schreibt, weiß davon nichts."""
        if user_input is not None:
            return self.async_create_entry(
                data={**self.config_entry.options, CONF_ANTWORTEN: user_input[CONF_ANTWORTEN]}
            )
        jetzt = self.config_entry.options.get(CONF_ANTWORTEN, "aus")
        return self.async_show_form(
            step_id="antworten",
            data_schema=vol.Schema({
                vol.Required(CONF_ANTWORTEN, default=jetzt): SelectSelector(
                    SelectSelectorConfig(options=["aus", "zu_zweit", "alle"], translation_key="antworten")
                ),
            }),
        )

    async def async_step_grenze(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Höchstens so viele Ping je Stunde und Unterhaltung, gegen Fluten aus Automationen."""
        if user_input is not None:
            return self.async_create_entry(
                data={**self.config_entry.options, CONF_JE_STUNDE: int(user_input[CONF_JE_STUNDE])}
            )
        jetzt = int(self.config_entry.options.get(CONF_JE_STUNDE, JE_STUNDE_VORGABE))
        return self.async_show_form(
            step_id="grenze",
            data_schema=vol.Schema({
                vol.Required(CONF_JE_STUNDE, default=jetzt): NumberSelector(
                    NumberSelectorConfig(min=1, max=JE_STUNDE_MAX, step=1, mode=NumberSelectorMode.BOX)
                ),
            }),
        )

    async def async_step_bearbeiten(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        gruppen = self._gruppen()
        if user_input is not None:
            self._schluessel = user_input["gruppe"]
            return await self.async_step_gruppe()
        auswahl = [SelectOptionDict(value=k, label=n) for k, n in gruppen.items()]
        return self.async_show_form(
            step_id="bearbeiten",
            data_schema=vol.Schema({vol.Required("gruppe"): SelectSelector(SelectSelectorConfig(options=auswahl))}),
        )

    async def async_step_neu(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        self._schluessel = None
        return await self.async_step_gruppe(user_input)

    async def async_step_gruppe(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        pflege = self._pflege()
        if pflege is None:
            return self._ohne_ping()
        k = self.config_entry.runtime_data
        dienst = pflege.dienst
        gruppen = self._gruppen()
        schluessel = self._schluessel
        fehler: dict[str, str] = {}
        if user_input is not None:
            if schluessel and user_input.get("entfernen"):
                await dienst.gruppe_vergessen(schluessel)
                gruppen.pop(schluessel, None)
                return self.async_create_entry(data={**self.config_entry.options, CONF_GRUPPEN: gruppen})
            name = user_input["name"].strip()
            personen = user_input.get("personen") or []
            if not name:
                fehler["name"] = "name_fehlt"
            elif not personen:
                fehler["personen"] = "keine_personen"
            else:
                neu = schluessel or secrets.token_hex(6)
                try:
                    await dienst.gruppe_setzen(neu, name, personen)
                except PingFehler as err:
                    fehler["base"] = {"karteFehlt": "ohne_ping", "karteGeaendert": "schluessel"}.get(err.grund, "unbekannt")
                    pflege.reparaturen()
                except NichtErreichbar:
                    fehler["base"] = "nicht_erreichbar"
                except (FamilySyncFehler, KryptoFehler) as err:
                    LOGGER.warning("Ping: Gruppe nicht gesetzt: %s", err)
                    fehler["base"] = "unbekannt"
                else:
                    gruppen[neu] = name
                    return self.async_create_entry(data={**self.config_entry.options, CONF_GRUPPEN: gruppen})
        if not dienst.personen:
            try:
                await dienst.karten_abgleichen()
            except (FamilySyncFehler, NichtErreichbar):
                fehler.setdefault("base", "nicht_erreichbar")
        familie = gerichte.familie(k)
        vertraut = "vertraute Person" if (self.hass.config.language or "").startswith("de") else "trusted person"

        def label(p: str) -> str:
            # Vertraute erkennbar machen (L9): Was in die Gruppe geht, lesen sie mit.
            name = k.name_von(p) or p
            return f"{name} ({vertraut})" if familie is not None and p not in familie else name

        auswahl = [SelectOptionDict(value=p, label=label(p)) for p in dienst.personen]
        name = (user_input or {}).get("name") or (gruppen.get(schluessel, "") if schluessel else "")
        personen = (user_input or {}).get("personen") or (dienst.gruppe_mitglieder(schluessel) if schluessel else [])
        schema: dict[Any, Any] = {
            vol.Required("name", default=name): TextSelector(),
            vol.Required("personen", default=personen): SelectSelector(
                SelectSelectorConfig(options=auswahl, multiple=True)
            ),
        }
        if schluessel:
            schema[vol.Optional("entfernen", default=False)] = bool
        return self.async_show_form(step_id="gruppe", data_schema=vol.Schema(schema), errors=fehler)
