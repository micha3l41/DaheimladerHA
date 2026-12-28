"""The DaheimLader integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_GRID_SENSOR
from .coordinator import DaheimLaderConfigEntry, DaheimLaderCoordinator
from .surplus import SurplusController

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
]


async def async_setup_entry(hass: HomeAssistant, entry: DaheimLaderConfigEntry) -> bool:
    """Set up a wallbox from a config entry."""
    coordinator = DaheimLaderCoordinator(hass, entry)
    try:
        await coordinator.async_config_entry_first_refresh()
    except BaseException:
        await coordinator.client.async_close()
        raise
    entry.runtime_data = coordinator
    if entry.options.get(CONF_GRID_SENSOR):
        coordinator.surplus = SurplusController(coordinator)
        entry.async_on_unload(
            coordinator.async_add_listener(coordinator.surplus.async_handle_update)
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: DaheimLaderConfigEntry
) -> bool:
    """Unload a config entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_shutdown()
    return unloaded
