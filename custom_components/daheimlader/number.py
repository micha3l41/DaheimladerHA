"""Charging current limit of the DaheimLader wallbox."""

import math

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import UnitOfElectricCurrent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import FALLBACK_MAX_CURRENT, FALLBACK_MIN_CURRENT
from .coordinator import DaheimLaderConfigEntry
from .entity import DaheimLaderEntity

PARALLEL_UPDATES = 0

CURRENT_LIMIT = NumberEntityDescription(
    key="current_limit",
    translation_key="current_limit",
    device_class=NumberDeviceClass.CURRENT,
    native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
    native_step=1,
    mode=NumberMode.SLIDER,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the number."""
    async_add_entities([DaheimLaderCurrentLimit(entry.runtime_data, CURRENT_LIMIT)])


class DaheimLaderCurrentLimit(DaheimLaderEntity, NumberEntity):
    """Charging current limit per phase."""

    @property
    def native_min_value(self) -> float:
        """Return the lowest current the wallbox supports."""
        return self.coordinator.data.min_current or FALLBACK_MIN_CURRENT

    @property
    def native_max_value(self) -> float:
        """Return the highest current the wallbox supports."""
        return self.coordinator.data.max_current or FALLBACK_MAX_CURRENT

    @property
    def native_value(self) -> float | None:
        """Return the current limit."""
        return self.coordinator.data.current_limit

    async def async_set_native_value(self, value: float) -> None:
        """Set the limit in whole amps, rounded down to avoid grid import."""
        await self.coordinator.async_set_current_limit(
            max(self.native_min_value, math.floor(value))
        )
