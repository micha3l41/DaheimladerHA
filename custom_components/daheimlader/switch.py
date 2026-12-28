"""Charging switch of the DaheimLader wallbox."""

from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.const import STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity

from .const import STATE_CHARGING, STATE_READY
from .coordinator import DaheimLaderConfigEntry, DaheimLaderCoordinator
from .entity import DaheimLaderEntity
from .surplus import SurplusController

PARALLEL_UPDATES = 0

CHARGING = SwitchEntityDescription(key="charging", translation_key="charging")
SURPLUS = SwitchEntityDescription(
    key="surplus_charging", translation_key="surplus_charging"
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switch."""
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = [DaheimLaderChargingSwitch(coordinator, CHARGING)]
    if coordinator.surplus:
        entities.append(DaheimLaderSurplusSwitch(coordinator, coordinator.surplus))
    async_add_entities(entities)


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


class DaheimLaderSurplusSwitch(DaheimLaderEntity, SwitchEntity, RestoreEntity):
    """Let the integration control charging by solar surplus."""

    def __init__(
        self, coordinator: DaheimLaderCoordinator, surplus: SurplusController
    ) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, SURPLUS)
        self._surplus = surplus

    async def async_added_to_hass(self) -> None:
        """Restore the last state."""
        await super().async_added_to_hass()
        if (state := await self.async_get_last_state()) and state.state == STATE_ON:
            self._surplus.async_set_enabled(True)

    @property
    def available(self) -> bool:
        """Stay switchable (and restorable) while the wallbox is offline."""
        return True

    @property
    def is_on(self) -> bool:
        """Return whether surplus charging is active."""
        return self._surplus.enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Activate surplus charging."""
        self._surplus.async_set_enabled(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Deactivate surplus charging and leave the wallbox as it is."""
        self._surplus.async_set_enabled(False)
        self.async_write_ha_state()
