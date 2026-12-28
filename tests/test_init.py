"""Tests for reading, controlling and error handling."""

import asyncio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.daheimlader.const import DOMAIN
from custom_components.daheimlader.diagnostics import async_get_config_entry_diagnostics

from .conftest import SERIAL, FakeWallbox


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def _entity_id(hass: HomeAssistant, platform: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        platform, DOMAIN, f"{SERIAL}_{key}"
    )
    assert entity_id
    return entity_id


def _state(hass: HomeAssistant, platform: str, key: str) -> str:
    return hass.states.get(_entity_id(hass, platform, key)).state


async def _call(
    hass: HomeAssistant, platform: str, service: str, key: str, **data: object
) -> None:
    await hass.services.async_call(
        platform,
        service,
        {"entity_id": _entity_id(hass, platform, key), **data},
        blocking=True,
    )


@pytest.mark.parametrize("reject_gaps", [False, True])
async def test_values(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry, reject_gaps: bool
) -> None:
    """Values are decoded, also if the wallbox rejects reading across gaps."""
    wallbox.reject_gaps = reject_gaps
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert wallbox.units == {255}
    expected = {
        "state": "charging",
        "error": "none",
        "power": 6900,
        "power_l1": 2300,
        "power_l2": 2290,
        "power_l3": 2310,
        "current_l1": 10.0,
        "current_l2": 9.9,
        "current_l3": 10.1,
        "voltage_l1": 230.1,
        "voltage_l2": 229.5,
        "voltage_l3": 231.0,
        "energy_total": 6553.8,
        "session_energy": 12.3,
        "session_time": 10,
        "phase_switch_state": "standby",
    }
    for key, value in expected.items():
        state = _state(hass, "sensor", key)
        if isinstance(value, str):
            assert state == value, key
        else:
            assert float(state) == pytest.approx(value), key
    assert _state(hass, "binary_sensor", "cable") == "on"
    assert _state(hass, "switch", "charging") == "on"
    assert _state(hass, "select", "mode") == "authentication"
    assert _state(hass, "select", "phases") == "three_phase"
    number = hass.states.get(_entity_id(hass, "number", "current_limit"))
    assert float(number.state) == 10
    assert (number.attributes["min"], number.attributes["max"]) == (6, 16)


async def test_commands(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Commands write the documented registers."""
    await _setup(hass, entry)
    await _call(hass, "number", "set_value", "current_limit", value=8.9)
    await _call(hass, "switch", "turn_off", "charging")
    await _call(hass, "switch", "turn_on", "charging")
    await _call(hass, "select", "select_option", "mode", option="plug_and_charge")
    await _call(hass, "select", "select_option", "phases", option="three_phase")
    await _call(hass, "select", "select_option", "phases", option="single_phase")
    assert wallbox.writes == [(91, 80), (95, 2), (95, 1), (93, 0), (186, 1)]
    await asyncio.sleep(0.1)
    await hass.async_block_till_done()
    assert float(_state(hass, "number", "current_limit")) == 8


async def test_current_is_rate_limited(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Only the first and the latest of several quick changes are sent."""
    await _setup(hass, entry)
    start = hass.loop.time()
    await _call(hass, "number", "set_value", "current_limit", value=6)
    await asyncio.gather(
        *(
            _call(hass, "number", "set_value", "current_limit", value=value)
            for value in (7, 8, 9)
        )
    )
    assert wallbox.writes == [(91, 60), (91, 90)]
    assert hass.loop.time() - start >= 0.2


async def test_no_phase_change_while_switching(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """A second phase change is refused."""
    wallbox.regs[188] = 1
    await _setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await _call(hass, "select", "select_option", "phases", option="single_phase")
    assert wallbox.writes == []


async def test_lost_connection(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """A dropped connection is reopened; an outage makes entities unavailable."""
    await _setup(hass, entry)
    assert wallbox.connections == 1
    wallbox.drop_next = True
    await entry.runtime_data.async_refresh()
    assert wallbox.connections == 2
    assert _state(hass, "sensor", "power") == "6900"

    await wallbox.stop()
    await entry.runtime_data.async_refresh()
    assert _state(hass, "sensor", "power") == "unavailable"
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.async_set_current_limit(6)

    await wallbox.start()
    await entry.runtime_data.async_refresh()
    assert _state(hass, "sensor", "power") == "6900"


async def test_without_phase_registers(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Without phase registers there are no phase entities."""
    for address in range(184, 189):
        del wallbox.regs[address]
    await _setup(hass, entry)
    registry = er.async_get(hass)
    assert not registry.async_get_entity_id("select", DOMAIN, f"{SERIAL}_phases")
    assert _state(hass, "sensor", "power") == "6900"


async def test_unload(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Unloading closes the connection."""
    await _setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    await asyncio.sleep(0.05)
    assert not wallbox._writers


async def test_not_ready(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Setup is retried while the wallbox is offline."""
    await wallbox.stop()
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_diagnostics(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """Diagnostics contain no address or serial number."""
    await _setup(hass, entry)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["data"]["power"] == 6900
    assert SERIAL not in str(diagnostics)
    assert "127.0.0.1" not in str(diagnostics)
