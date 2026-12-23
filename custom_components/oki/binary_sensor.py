"""Binary sensors for the oki integration."""

from typing import Any, override

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OkiConfigEntry, OkiCookModeCoordinator
from .entity import OkiEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OkiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_entities([OkiCookModeSensor(entry.runtime_data.cook_mode)])


class OkiCookModeSensor(OkiEntity[OkiCookModeCoordinator], BinarySensorEntity):
    """On while someone in the household has the cook mode open."""

    _attr_translation_key = "cook_mode"

    def __init__(self, coordinator: OkiCookModeCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "cook_mode")

    @property
    @override
    def is_on(self) -> bool:
        """Return whether someone is cooking."""
        return self.coordinator.data.active

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the recipes being cooked."""
        return {"recipes": self.coordinator.data.recipes}
