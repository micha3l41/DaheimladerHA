"""Charging switch of the DaheimLader wallbox."""

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import STATE_CHARGING, STATE_READY
from .coordinator import DaheimLaderConfigEntry
from .entity import DaheimLaderEntity

PARALLEL_UPDATES = 0

CHARGING = SwitchEntityDescription(key="charging", translation_key="charging")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch."""
    async_add_entities([DaheimLaderChargingSwitch(entry.runtime_data, CHARGING)])


class DaheimLaderChargingSwitch(DaheimLaderEntity, SwitchEntity):
    """Start and stop charging."""

    @property
    def is_on(self) -> bool | None:
        """Return true while charging or waiting for the vehicle to draw power."""
        state = self.coordinator.data.state
        return None if state is None else state in (STATE_READY, STATE_CHARGING)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start charging."""
        await self.coordinator.async_execute(self.coordinator.client.async_start())

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop charging."""
        await self.coordinator.async_execute(self.coordinator.client.async_stop())
