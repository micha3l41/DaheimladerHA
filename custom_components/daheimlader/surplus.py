"""Solar surplus charging."""

import logging
import math
import time

from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.unit_conversion import PowerConverter

from .api import WallboxData
from .const import (
    ACTIVE_PHASE_CURRENT,
    CONF_EXPORT_SENSOR,
    CONF_GRID_INVERTED,
    CONF_GRID_SENSOR,
    CONF_SOLAR_SENSOR,
    CONF_START_DELAY,
    CONF_STOP_DELAY,
    DEFAULT_START_DELAY,
    DEFAULT_STOP_DELAY,
    FALLBACK_MAX_CURRENT,
    FALLBACK_MIN_CURRENT,
    NOMINAL_VOLTAGE,
    STARTABLE_STATES,
    STATE_CHARGING,
    STATE_READY,
    SURPLUS_ADJUST_INTERVAL,
)
from .coordinator import DaheimLaderCoordinator

_LOGGER = logging.getLogger(__name__)


def _read_power(hass: HomeAssistant, entity_id: str) -> float | None:
    """Return the power of a sensor in watts, or None if it has no valid value."""
    state = hass.states.get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        return None
    try:
        value = float(state.state)
        value = PowerConverter.convert(
            value,
            state.attributes.get(ATTR_UNIT_OF_MEASUREMENT, UnitOfPower.WATT),
            UnitOfPower.WATT,
        )
    except ValueError, HomeAssistantError:
        return None
    return value if math.isfinite(value) else None


def _power_per_ampere(data: WallboxData) -> float:
    """Return the watts by which one ampere changes the charging power."""
    currents = (data.current_l1, data.current_l2, data.current_l3)
    phases = 0
    if data.state == STATE_CHARGING:
        # A vehicle may use fewer phases than the wallbox offers.
        phases = sum((current or 0) >= ACTIVE_PHASE_CURRENT for current in currents)
    return NOMINAL_VOLTAGE * (phases or data.phases or 3)


class SurplusController:
    """Adjust the charging current to the solar surplus."""

    def __init__(self, coordinator: DaheimLaderCoordinator) -> None:
        """Initialize the controller, which is switched off at first."""
        self.enabled = False
        self._coordinator = coordinator
        self._hass = coordinator.hass
        options = coordinator.config_entry.options
        self._grid_sensor: str = options[CONF_GRID_SENSOR]
        self._grid_inverted: bool = options.get(CONF_GRID_INVERTED, False)
        self._export_sensor: str | None = options.get(CONF_EXPORT_SENSOR)
        self._solar_sensor: str | None = options.get(CONF_SOLAR_SENSOR)
        self._start_delay = options.get(CONF_START_DELAY, DEFAULT_START_DELAY) * 60
        self._stop_delay = options.get(CONF_STOP_DELAY, DEFAULT_STOP_DELAY) * 60
        self._enough_since: float | None = None
        self._short_since: float | None = None
        self._next_adjustment = 0.0
        self._running = False

    @property
    def available_power(self) -> float | None:
        """Return the power the vehicle may use, including what it already uses."""
        grid = _read_power(self._hass, self._grid_sensor)
        if grid is None:
            return None
        if self._grid_inverted:
            grid = -grid
        if self._export_sensor:
            export = _read_power(self._hass, self._export_sensor)
            if export is None:
                return None
            grid -= abs(export)
        available = (self._coordinator.data.power or 0) - grid
        if self._solar_sensor:
            # Keeps a home battery from being discharged into the vehicle.
            solar = _read_power(self._hass, self._solar_sensor)
            if solar is None:
                return None
            available = min(available, solar)
        return max(0.0, available)

    @callback
    def async_set_enabled(self, enabled: bool) -> None:
        """Switch surplus charging on or off."""
        self.enabled = enabled
        self._reset()
        self.async_handle_update()

    @callback
    def async_handle_update(self) -> None:
        """Run the control step after new wallbox data."""
        if self.enabled and self._coordinator.last_update_success and not self._running:
            self._running = True
            self._coordinator.config_entry.async_create_background_task(
                self._hass, self._async_run(), "daheimlader surplus charging"
            )

    async def _async_run(self) -> None:
        try:
            await self._async_step(time.monotonic())
        except HomeAssistantError as err:
            _LOGGER.warning("Surplus charging could not control the wallbox: %s", err)
        finally:
            self._running = False

    async def _async_step(self, now: float) -> None:
        """Start, adjust or stop charging."""
        coordinator = self._coordinator
        data = coordinator.data
        charging = data.state in (STATE_READY, STATE_CHARGING)
        if data.phase_switch_active or not (charging or data.state in STARTABLE_STATES):
            self._reset()
            return

        # Without valid sensor values there is no known surplus.
        available = self.available_power or 0.0
        min_current = data.min_current or FALLBACK_MIN_CURRENT
        max_current = data.max_current or FALLBACK_MAX_CURRENT
        possible = math.floor(available / _power_per_ampere(data))
        enough = possible >= min_current
        target = min(max_current, max(min_current, possible))

        if enough:
            self._short_since = None
            if self._enough_since is None:
                self._enough_since = now
        else:
            self._enough_since = None
            if self._short_since is None:
                self._short_since = now

        if not charging:
            if (
                self._enough_since is not None
                and now - self._enough_since >= self._start_delay
            ):
                _LOGGER.debug("Starting with %s A, %.0f W available", target, available)
                await coordinator.async_set_current_limit(target)
                if not self.enabled:
                    return
                await coordinator.async_execute(coordinator.client.async_start())
                self._reset()
                self._next_adjustment = now + SURPLUS_ADJUST_INTERVAL
            return

        if (
            self._short_since is not None
            and now - self._short_since >= self._stop_delay
        ):
            _LOGGER.debug("Stopping, only %.0f W available", available)
            await coordinator.async_execute(coordinator.client.async_stop())
            self._reset()
            return

        if target != data.current_limit and now >= self._next_adjustment:
            _LOGGER.debug("Setting %s A, %.0f W available", target, available)
            await coordinator.async_set_current_limit(target)
            self._next_adjustment = now + SURPLUS_ADJUST_INTERVAL

    def _reset(self) -> None:
        """Forget how long the surplus has been sufficient or too low."""
        self._enough_since = None
        self._short_since = None
