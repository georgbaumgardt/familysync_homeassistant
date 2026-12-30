"""Konstanten der Integration Family Sync."""

from __future__ import annotations

import logging

DOMAIN = "family_sync"
LOGGER = logging.getLogger(__package__)

CONF_SERVER = "server"
CONF_TOKEN = "token"
CONF_KNOTEN = "knoten"

STANDARD_SERVER = "https://link.family-sync.de"
GERAET = "Home Assistant"

# Farben der Kalender, hell, wie calColors in sync/server/ical.go und EigeneKalender.swift.
FARBEN = {
    "gruen": "#26784B",
    "gelb": "#E0A800",
    "blau": "#2B62B8",
    "rot": "#C0392B",
    "lila": "#5B4B9A",
    "orange": "#D35400",
    "tuerkis": "#16808A",
    "grau": "#5F6670",
}

# Fenster für den laufenden oder nächsten Termin (docs/HOME-ASSISTANT.md 6.2).
NAECHSTE_TAGE = 14

# Optionen: Gruppen von Zuhause, Schlüssel -> Name (docs/HOME-ASSISTANT.md 8.3).
CONF_GRUPPEN = "gruppen"

# Optionen: welche Kalender die Sensoren „Termine heute“ und „Termine morgen“ zeigen, als
# `space/id`. Fehlt der Schlüssel, alle außer „Essen“ (docs/HOME-ASSISTANT.md 12.1, L2).
CONF_TERMIN_KALENDER = "termin_kalender"

# Optionen: höchstens so viele Ping je Unterhaltung und Stunde (L10). Vorgabe wie bisher fest.
CONF_JE_STUNDE = "ping_je_stunde"
JE_STUNDE_VORGABE = 30
JE_STUNDE_MAX = 120

# Optionen: in welche Liste „Alle Einkäufe“ neue Artikel einträgt, als Kennung der Liste. Beim
# ersten Mal schreibt die Integration ihre Vorgabe hinein (docs/HOME-ASSISTANT.md 12.2).
CONF_ZIELLISTE = "zielliste"

# Ereignis je Antwort in Text in einer Unterhaltung von Zuhause (L6).
EREIGNIS_ANTWORT = "family_sync_ping_antwort"
# Welche Antworten als Ereignis kommen: "aus" (Vorgabe), "zu_zweit" oder "alle" (L6).
CONF_ANTWORTEN = "ping_antworten"
