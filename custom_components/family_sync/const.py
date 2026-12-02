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
