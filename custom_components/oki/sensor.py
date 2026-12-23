"""Sensors for the oki integration."""

from dataclasses import asdict
from typing import Any, override

from homeassistant.components.sensor import SensorEntity
from homeassistant.const import MAX_LENGTH_STATE_STATE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OkiConfigEntry, OkiStateCoordinator
from .entity import OkiEntity

PARALLEL_UPDATES = 0

NOTHING_PLANNED = "Nichts geplant"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OkiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    async_add_entities([OkiDinnerSensor(entry.runtime_data.state)])


class OkiDinnerSensor(OkiEntity[OkiStateCoordinator], SensorEntity):
    """The dinner planned for today."""

    _attr_translation_key = "dinner_today"

    def __init__(self, coordinator: OkiStateCoordinator) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, "dinner_today")

    @property
    @override
    def native_value(self) -> str:
        """Return the planned dishes."""
        titles = ", ".join(dish.title for dish in self.coordinator.data.dinner)
        if len(titles) > MAX_LENGTH_STATE_STATE:
            titles = f"{titles[: MAX_LENGTH_STATE_STATE - 1]}…"
        return titles or NOTHING_PLANNED

    @property
    @override
    def entity_picture(self) -> str | None:
        """Return the image of the first dish that has one."""
        return next(
            (dish.image_url for dish in self.coordinator.data.dinner if dish.image_url),
            None,
        )

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the details of all dishes."""
        return {"dishes": [asdict(dish) for dish in self.coordinator.data.dinner]}
