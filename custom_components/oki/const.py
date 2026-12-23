"""Constants for the oki integration."""

from datetime import timedelta
import logging

DOMAIN = "oki"
LOGGER = logging.getLogger(__package__)

DEFAULT_URL = "https://oki.julianebert.de"

# Der Kochmodus löst Automationen aus und wird deshalb öfter abgefragt.
COOK_MODE_INTERVAL = timedelta(seconds=15)
STATE_INTERVAL = timedelta(seconds=60)

# So viele Abfragen dürfen ausfallen, bevor der Kochmodus als nicht verfügbar gilt.
COOK_MODE_ALLOWED_FAILURES = 3
