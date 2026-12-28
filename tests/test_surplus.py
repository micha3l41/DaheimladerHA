"""Tests for surplus charging."""

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.daheimlader import surplus as surplus_module
from custom_components.daheimlader.const import (
    CONF_EXPORT_SENSOR,
    CONF_GRID_INVERTED,
    CONF_GRID_SENSOR,
    CONF_SOLAR_SENSOR,
    DATA_SURPLUS_RESTORE,
)

from .conftest import FakeWallbox
from .test_init import _call, _entity_id, _setup, _state

GRID = "sensor.grid"
EXPORT = "sensor.export"
SOLAR = "sensor.solar"


class Clock:
    """Replaces the time module of the controller."""

    now = 1000.0

    def monotonic(self) -> float:
        """Return the simulated time."""
        return self.now


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Control the time seen by the controller."""
    clock = Clock()
    monkeypatch.setattr(surplus_module, "time", clock)
    return clock


def _set(hass: HomeAssistant, entity_id: str, value: object, unit: str = "W") -> None:
    hass.states.async_set(entity_id, str(value), {"unit_of_measurement": unit})


async def _poll(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Poll once and let the control step finish."""
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done(wait_background_tasks=True)


def _idle(wallbox: FakeWallbox, phases: int = 1) -> None:
    """Connect a vehicle that is not charging."""
    wallbox.regs |= {0: 2, 13: 0, 6: 0, 8: 0, 10: 0, 184: phases}


def _charging(wallbox: FakeWallbox, ampere: int, power: int) -> None:
    """Charge on a single phase."""
    wallbox.regs |= {0: 4, 13: power, 6: ampere * 10, 8: 0, 10: 0, 184: 1}


@pytest.mark.parametrize(
    ("options", "states", "expected"),
    [
        ({}, {GRID: (-1000, "W")}, 7900),
        ({}, {GRID: (0.5, "kW")}, 6400),
        ({CONF_GRID_INVERTED: True}, {GRID: (1000, "W")}, 7900),
        ({CONF_EXPORT_SENSOR: EXPORT}, {GRID: (0, "W"), EXPORT: (800, "W")}, 7700),
        ({CONF_SOLAR_SENSOR: SOLAR}, {GRID: (0, "W"), SOLAR: (3, "kW")}, 3000),
        ({CONF_SOLAR_SENSOR: SOLAR}, {GRID: (-100, "W"), SOLAR: (9000, "W")}, 7000),
        ({}, {GRID: (9000, "W")}, 0),
        ({}, {GRID: ("unavailable", "W")}, None),
        ({}, {}, None),
        ({CONF_SOLAR_SENSOR: SOLAR}, {GRID: (0, "W")}, None),
        ({CONF_GRID_SENSOR: None, CONF_SOLAR_SENSOR: SOLAR}, {SOLAR: (2, "kW")}, 2000),
        (
            {CONF_GRID_SENSOR: None, CONF_EXPORT_SENSOR: EXPORT},
            {EXPORT: (5, "W")},
            6905,
        ),
    ],
)
async def test_available_power(
    hass: HomeAssistant,
    wallbox: FakeWallbox,
    entry: MockConfigEntry,
    options: dict,
    states: dict,
    expected: float | None,
) -> None:
    """The surplus is derived from the configured sensors (wallbox uses 6900 W)."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, options={CONF_GRID_SENSOR: GRID, **options}
    )
    for entity_id, (value, unit) in states.items():
        _set(hass, entity_id, value, unit)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.surplus.available_power == expected
    assert wallbox.writes == []


@pytest.fixture
async def surplus(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry, clock: Clock
) -> MockConfigEntry:
    """Set up surplus charging with an idle vehicle and no surplus."""
    _idle(wallbox)
    _set(hass, GRID, 300)
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(entry, options={CONF_GRID_SENSOR: GRID})
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "switch", "surplus_charging") == "off"
    await _call(hass, "switch", "turn_on", "surplus_charging")
    await _poll(hass, entry)
    return entry


async def test_cycle(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry, clock: Clock
) -> None:
    """Charging starts after the delay, follows the surplus and stops again."""
    _set(hass, GRID, -1900)  # 8 A
    await _poll(hass, surplus)
    clock.now += 119
    await _poll(hass, surplus)
    assert wallbox.writes == []
    clock.now += 1
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 80), (95, 1)]
    wallbox.writes.clear()

    # More sun: raised, but not before the vehicle had time to react.
    _charging(wallbox, 8, 1840)
    _set(hass, GRID, -700)  # 2540 W -> 11 A
    await _poll(hass, surplus)
    assert wallbox.writes == []
    clock.now += 30
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 110)]
    wallbox.writes.clear()

    # A cloud: minimum current at first, then stop.
    _charging(wallbox, 11, 2530)
    _set(hass, GRID, 2000)
    clock.now += 30
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 60)]
    _charging(wallbox, 6, 1380)
    _set(hass, GRID, 900)
    clock.now += 299
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 60)]
    clock.now += 1
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 60), (95, 2)]


async def test_short_cloud_does_not_stop(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry, clock: Clock
) -> None:
    """The stop delay starts again after the surplus has recovered."""
    wallbox.regs[91] = 60
    _charging(wallbox, 6, 1380)
    for grid in (500, 0, 500):
        _set(hass, GRID, grid)
        await _poll(hass, surplus)
        clock.now += 200
    await _poll(hass, surplus)
    assert (95, 2) not in wallbox.writes


async def test_lost_sensor_stops(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry, clock: Clock
) -> None:
    """Without a grid value the current is reduced and charging stops."""
    _charging(wallbox, 10, 2300)
    _set(hass, GRID, "unavailable")
    clock.now += 60
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 60)]
    clock.now += 300
    await _poll(hass, surplus)
    assert wallbox.writes == [(91, 60), (95, 2)]


@pytest.mark.parametrize(("phases", "starts"), [(1, True), (3, False)])
async def test_start_depends_on_phases(
    hass: HomeAssistant,
    wallbox: FakeWallbox,
    surplus: MockConfigEntry,
    clock: Clock,
    phases: int,
    starts: bool,
) -> None:
    """3 kW are enough for one phase, but not for three."""
    _idle(wallbox, phases)
    _set(hass, GRID, -3000)
    await _poll(hass, surplus)
    clock.now += 120
    await _poll(hass, surplus)
    assert ((95, 1) in wallbox.writes) is starts


@pytest.mark.parametrize("change", [{0: 1}, {0: 7}, {188: 1}])
async def test_does_not_start(
    hass: HomeAssistant,
    wallbox: FakeWallbox,
    surplus: MockConfigEntry,
    clock: Clock,
    change: dict[int, int],
) -> None:
    """No start without a vehicle, on errors or while phases are switched."""
    wallbox.regs |= change
    _set(hass, GRID, -9000)
    for _ in range(3):
        await _poll(hass, surplus)
        clock.now += 120
    assert wallbox.writes == []


async def test_switched_off(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry, clock: Clock
) -> None:
    """Nothing is controlled while surplus charging is off."""
    await _call(hass, "switch", "turn_off", "surplus_charging")
    wallbox.writes.clear()
    _set(hass, GRID, -9000)
    for _ in range(3):
        await _poll(hass, surplus)
        clock.now += 120
    assert wallbox.writes == []
    assert _state(hass, "sensor", "surplus_power") == "9000.0"


async def test_restored(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry
) -> None:
    """The switch keeps its state across a restart."""
    await hass.config_entries.async_reload(surplus.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, "switch", "surplus_charging") == "on"
    assert wallbox.writes == []


async def test_takes_over_and_restores(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry
) -> None:
    """Automatic charging is suspended and returns with the previous limit."""
    await _call(hass, "switch", "turn_off", "surplus_charging")
    wallbox.regs |= {91: 160, 93: 0}
    await _poll(hass, surplus)
    wallbox.writes.clear()

    await _call(hass, "switch", "turn_on", "surplus_charging")
    await _poll(hass, surplus)
    assert wallbox.writes == [(93, 1)]
    wallbox.regs[91] = 60
    wallbox.writes.clear()

    # The vehicle is plugged in, so it is charged right away.
    await _call(hass, "switch", "turn_off", "surplus_charging")
    assert wallbox.writes == [(91, 160), (95, 1), (93, 0)]
    assert _state(hass, "switch", "surplus_charging") == "off"


async def test_failed_restore_stays_on(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry
) -> None:
    """If the wallbox cannot be reached, switching off reports an error."""
    await wallbox.stop()
    with pytest.raises(HomeAssistantError):
        await _call(hass, "switch", "turn_off", "surplus_charging")
    assert surplus.runtime_data.surplus.enabled


async def test_sensors_removed_while_on(
    hass: HomeAssistant, wallbox: FakeWallbox, surplus: MockConfigEntry
) -> None:
    """Removing the sensors also returns to automatic charging."""
    await _call(hass, "switch", "turn_off", "surplus_charging")
    wallbox.regs[93] = 0
    await _poll(hass, surplus)
    await _call(hass, "switch", "turn_on", "surplus_charging")
    await _poll(hass, surplus)
    assert wallbox.regs[93] == 1
    hass.config_entries.async_update_entry(surplus, options={})
    await hass.config_entries.async_reload(surplus.entry_id)
    await hass.async_block_till_done()
    assert wallbox.regs[93] == 0
    assert DATA_SURPLUS_RESTORE not in surplus.data


async def test_not_configured(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Without a grid sensor there is no surplus charging."""
    await _setup(hass, entry)
    assert entry.runtime_data.surplus is None
    with pytest.raises(AssertionError):
        _entity_id(hass, "switch", "surplus_charging")
