"""Coordinators for the oki integration."""

from abc import abstractmethod
from dataclasses import dataclass
from datetime import timedelta
from typing import override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CookMode, OkiAuthError, OkiClient, OkiError, OkiState
from .const import (
    COOK_MODE_ALLOWED_FAILURES,
    COOK_MODE_INTERVAL,
    DOMAIN,
    LOGGER,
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
    """Fetches whether someone is cooking."""

    _failures = 0

    def __init__(
        self, hass: HomeAssistant, entry: OkiConfigEntry, client: OkiClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(hass, entry, client, "cook mode", COOK_MODE_INTERVAL)

    @override
    async def _async_fetch(self) -> CookMode:
        try:
            cook_mode = await self.client.get_cook_mode()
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


@dataclass
class OkiData:
    """Runtime data of a config entry."""

    state: OkiStateCoordinator
    cook_mode: OkiCookModeCoordinator
