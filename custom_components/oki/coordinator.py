"""Coordinators for the oki integration."""

from abc import abstractmethod
import asyncio
from dataclasses import dataclass
from datetime import timedelta
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CONNECTED, CookMode, OkiAuthError, OkiClient, OkiError, OkiState
from .const import (
    COOK_MODE_ALLOWED_FAILURES,
    COOK_MODE_INTERVAL,
    COOK_MODE_INTERVAL_LIVE,
    DOMAIN,
    LOGGER,
    RECONNECT_MAX,
    RECONNECT_MIN,
    STATE_INTERVAL,
)

type OkiConfigEntry = ConfigEntry[OkiData]


class OkiCoordinator[DataT](DataUpdateCoordinator[DataT]):
    """Base for all oki coordinators."""

    config_entry: OkiConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: OkiConfigEntry,
        client: OkiClient,
        name: str,
        interval: timedelta,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=f"oki {name}",
            update_interval=interval,
            always_update=False,
        )
        self.client = client

    @override
    async def _async_update_data(self) -> DataT:
        try:
            return await self._async_fetch()
        except OkiAuthError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="invalid_auth"
            ) from err
        except OkiError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err

    @abstractmethod
    async def _async_fetch(self) -> DataT:
        """Fetch the data."""


class OkiStateCoordinator(OkiCoordinator[OkiState]):
    """Fetches shopping lists and today's dinner."""

    def __init__(
        self, hass: HomeAssistant, entry: OkiConfigEntry, client: OkiClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, client, "state", STATE_INTERVAL)

    @override
    async def _async_fetch(self) -> OkiState:
        return await self.client.get_state(dt_util.now().date())


class OkiCookModeCoordinator(OkiCoordinator[CookMode]):
    """Knows whether someone is cooking."""

    _failures = 0
    _changes = 0

    def __init__(
        self, hass: HomeAssistant, entry: OkiConfigEntry, client: OkiClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, client, "cook mode", COOK_MODE_INTERVAL)

    @override
    async def _async_fetch(self) -> CookMode:
        try:
            while True:
                changes = self._changes
                cook_mode = await self.client.get_cook_mode()
                # Sonst überschreibt eine ältere Antwort die gerade gemeldete Änderung.
                if changes == self._changes:
                    break
        except OkiAuthError:
            raise
        except OkiError:
            # Ein kurzer Aussetzer soll Automationen nicht erneut auslösen.
            self._failures += 1
            if self.data is None or self._failures > COOK_MODE_ALLOWED_FAILURES:
                raise
            return self.data
        self._failures = 0
        return cook_mode

    async def async_listen(self) -> None:
        """Keep a connection to oki open that reports changes at once."""
        delay = 0
        while True:
            try:
                async for event in self.client.listen_cook_mode():
                    delay = 0
                    await self._async_handle_event(event)
            except OkiAuthError:
                # Die Abfrage startet die erneute Anmeldung, danach lädt der Eintrag neu.
                await self._async_poll(COOK_MODE_INTERVAL)
                return
            except OkiError as err:
                LOGGER.debug("Cook mode connection failed: %s", err)
                delay = min(max(delay * 2, RECONNECT_MIN), RECONNECT_MAX)
                await self._async_poll(COOK_MODE_INTERVAL)
            else:
                delay = 1
            await asyncio.sleep(delay)

    async def _async_handle_event(self, event: str) -> None:
        if event == CONNECTED:
            # Holt nach, was ohne Verbindung passiert ist.
            await self._async_poll(COOK_MODE_INTERVAL_LIVE)
            return
        self._changes += 1
        if event != "delete":
            if self.data.active and event == "update":
                return
            if not self.data.active:
                # Sofort schalten, die Titel der Rezepte folgen mit der Abfrage.
                self.async_set_updated_data(CookMode(active=True, recipes=[]))
        await self.async_refresh()

    async def _async_poll(self, interval: timedelta) -> None:
        self.update_interval = interval
        await self.async_refresh()


@dataclass
class OkiData:
    """Runtime data of a config entry."""

    state: OkiStateCoordinator
    cook_mode: OkiCookModeCoordinator
