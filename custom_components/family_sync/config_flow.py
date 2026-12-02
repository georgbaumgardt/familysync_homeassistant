"""Einrichtung mit Gerätecode (docs/HOME-ASSISTANT.md 5.1, Protokoll Abschnitt 49).

1. Adresse des Servers.
2. Home Assistant startet einen Gerätecode der Art `haus` und zeigt ihn mit einem Link, der den
   Web-Client auf der Seite Familie mit dem Code öffnet. Der Admin der Familie bestätigt dort.
3. Home Assistant fragt im Takt des Servers nach, bis das Token kommt oder der Code abläuft.
Eine erneute Anmeldung (401) läuft genauso und behält die Einrichtung.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .abgleich import neuer_knoten
from .api import Abgemeldet, FamilySyncApi, FamilySyncFehler, NichtErreichbar, pruefe_adresse
from .const import CONF_KNOTEN, CONF_SERVER, CONF_TOKEN, DOMAIN, LOGGER, STANDARD_SERVER


class ZuAlt(Exception):
    """Der Server gibt beim Gerätecode eine Uhr: Er kennt Abschnitt 49 nicht."""


class Abgelaufen(Exception):
    """Der Code gilt nicht mehr."""


def code_text(code: str) -> str:
    """K7Q4MX als K7Q-4MX, wie die Apps ihn zeigen."""
    return code[:3] + "-" + code[3:] if len(code) == 6 else code


class FamilySyncConfigFlow(ConfigFlow, domain=DOMAIN):
    """Family Sync über einen Gerätecode anbinden."""

    VERSION = 1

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
            return self.async_show_form(
                step_id="reauth_confirm",
                description_placeholders={"server": self._server},
            )
        return await self.async_step_code()

    async def async_step_code(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        api = FamilySyncApi(async_get_clientsession(self.hass), self._server)
        if self._code is None:
            try:
                self._code = await api.geraetecode()
            except NichtErreichbar:
                return self.async_abort(reason="nicht_erreichbar")
            except FamilySyncFehler as err:
                LOGGER.warning("Gerätecode abgelehnt: %s", err)
                return self.async_abort(reason="code_abgelehnt")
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
                # Ein älterer Server hat eine Uhr angemeldet: wieder abmelden.
                try:
                    await angemeldet.abmelden()
                except (FamilySyncFehler, NichtErreichbar):
                    pass
                raise ZuAlt
            return

    async def async_step_gescheitert(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_abort(reason=self._fehler)

    async def async_step_fertig(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        assert self._token is not None
        familie = self._me.get("family", "")
        await self.async_set_unique_id(f"{self._server}|{familie}")
        if self.source == SOURCE_REAUTH:
            self._abort_if_unique_id_mismatch(reason="andere_familie")
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data_updates={CONF_TOKEN: self._token}
            )
        if self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, self.unique_id):
            # Schon eingerichtet: das neue Gerät wieder abmelden, damit es nicht verwaist.
            neu = FamilySyncApi(async_get_clientsession(self.hass), self._server, self._token)
            try:
                await neu.abmelden()
            except (FamilySyncFehler, NichtErreichbar):
                pass
            return self.async_abort(reason="already_configured")
        return self.async_create_entry(
            title=self._me.get("familyName") or self._me.get("display") or "Family Sync",
            data={CONF_SERVER: self._server, CONF_TOKEN: self._token, CONF_KNOTEN: neuer_knoten()},
        )


def _grund(err: BaseException) -> str:
    if isinstance(err, ZuAlt):
        return "zu_alt"
    if isinstance(err, Abgelaufen):
        return "abgelaufen"
    if isinstance(err, NichtErreichbar):
        return "nicht_erreichbar"
    LOGGER.warning("Anmeldung gescheitert: %s", err)
    return "unbekannt"
