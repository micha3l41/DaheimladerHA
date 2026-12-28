"""Base entity for the DaheimLader integration."""

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import EntityDescription
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER, MODEL
from .coordinator import DaheimLaderCoordinator


class DaheimLaderEntity(CoordinatorEntity[DaheimLaderCoordinator]):
    """Common properties of all entities."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: DaheimLaderCoordinator, description: EntityDescription
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self.entity_description = description
        entry = coordinator.config_entry
        identifier = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{identifier}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifier)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name="DaheimLader",
            serial_number=coordinator.data.serial,
        )
