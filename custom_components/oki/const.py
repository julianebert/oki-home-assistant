"""Constants for the oki integration."""

from datetime import timedelta
import logging

DOMAIN = "oki"
LOGGER = logging.getLogger(__package__)

DEFAULT_URL = "https://oki.julianebert.de"

# Änderungen am Kochmodus meldet oki über eine offene Verbindung. Die Abfrage bemerkt nur noch
# Geräte, die sich nicht abgemeldet haben. Ohne Verbindung muss sie öfter laufen.
COOK_MODE_INTERVAL = timedelta(seconds=15)
COOK_MODE_INTERVAL_LIVE = timedelta(seconds=60)
STATE_INTERVAL = timedelta(seconds=60)

# So viele Abfragen dürfen ausfallen, bevor der Kochmodus als nicht verfügbar gilt.
COOK_MODE_ALLOWED_FAILURES = 3

# Pausen vor einem neuen Verbindungsversuch in Sekunden.
RECONNECT_MIN = 5
RECONNECT_MAX = 300
