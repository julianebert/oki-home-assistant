"""The oki integration."""

from homeassistant.const import CONF_API_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import OkiClient
from .coordinator import (
    OkiConfigEntry,
    OkiCookModeCoordinator,
    OkiData,
    OkiStateCoordinator,
)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR, Platform.TODO]


async def async_setup_entry(hass: HomeAssistant, entry: OkiConfigEntry) -> bool:
    """Set up oki from a config entry."""
    client = OkiClient(
        async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_TOKEN]
    )
    data = OkiData(
        state=OkiStateCoordinator(hass, entry, client),
        cook_mode=OkiCookModeCoordinator(hass, entry, client),
    )
    await data.state.async_config_entry_first_refresh()
    await data.cook_mode.async_config_entry_first_refresh()
    entry.runtime_data = data

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_create_background_task(
        hass, data.cook_mode.async_listen(), "oki cook mode"
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OkiConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
