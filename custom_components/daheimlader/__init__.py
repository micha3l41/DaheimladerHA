"""The DaheimLader integration."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError

from .const import (
    DATA_INITIALIZED,
    DATA_SURPLUS_RESTORE,
    MODE_AUTHENTICATION,
    MODE_PLUG_AND_CHARGE,
    SURPLUS_SENSORS,
)
from .coordinator import DaheimLaderConfigEntry, DaheimLaderCoordinator
from .surplus import SurplusController, async_restore_settings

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
        await _async_prepare_wallbox(hass, entry, coordinator)
    except BaseException:
        await coordinator.async_shutdown()
        raise
    entry.runtime_data = coordinator
    if _surplus_configured(entry):
        coordinator.surplus = SurplusController(coordinator)
        entry.async_on_unload(
            coordinator.async_add_listener(coordinator.surplus.async_handle_update)
        )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


def _surplus_configured(entry: DaheimLaderConfigEntry) -> bool:
    """Return whether at least one sensor for surplus charging is selected."""
    return any(entry.options.get(key) for key in SURPLUS_SENSORS)


async def _async_prepare_wallbox(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    coordinator: DaheimLaderCoordinator,
) -> None:
    """Make sure vehicles are charged automatically unless surplus charging is on."""
    try:
        if not entry.data.get(DATA_INITIALIZED):
            if coordinator.data.mode == MODE_AUTHENTICATION:
                await coordinator.async_execute(
                    coordinator.client.async_set_mode(MODE_PLUG_AND_CHARGE)
                )
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, DATA_INITIALIZED: True}
            )
        if DATA_SURPLUS_RESTORE in entry.data and not _surplus_configured(entry):
            # All sensors were removed while surplus charging was on.
            await async_restore_settings(coordinator)
    except HomeAssistantError as err:
        raise ConfigEntryNotReady(str(err)) from err


async def async_unload_entry(
    hass: HomeAssistant, entry: DaheimLaderConfigEntry
) -> bool:
    """Unload a config entry."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.async_shutdown()
    return unloaded
