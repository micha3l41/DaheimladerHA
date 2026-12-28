"""Binary sensors of the DaheimLader wallbox."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DaheimLaderConfigEntry
from .entity import DaheimLaderEntity

PARALLEL_UPDATES = 0

CABLE = BinarySensorEntityDescription(
    key="cable",
    translation_key="cable",
    device_class=BinarySensorDeviceClass.PLUG,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_entities([DaheimLaderCableSensor(entry.runtime_data, CABLE)])


class DaheimLaderCableSensor(DaheimLaderEntity, BinarySensorEntity):
    """Whether a vehicle is plugged in."""

    @property
    def is_on(self) -> bool | None:
        """Return true if the cable is connected."""
        cable = self.coordinator.data.cable
        return None if cable is None else cable == 1
