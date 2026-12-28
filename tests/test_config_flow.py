"""Tests for the config flow."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.daheimlader.const import (
    CONF_SOLAR_SENSOR,
    DOMAIN,
)

from .conftest import SERIAL, FakeWallbox


async def test_user(hass: HomeAssistant, wallbox: FakeWallbox) -> None:
    """A failed connection can be corrected; a second setup is refused."""
    data = {CONF_HOST: "127.0.0.1", CONF_PORT: wallbox.port}
    await wallbox.stop()
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    assert result["errors"] == {"base": "cannot_connect"}

    await wallbox.start()
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"].items() >= data.items()
    assert result["result"].unique_id == SERIAL
    await hass.async_block_till_done()
    # Initially, vehicles are charged automatically.
    assert wallbox.writes == [(93, 0)]

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}, data=data
    )
    assert result["reason"] == "already_configured"


async def test_reconfigure(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """The address can be changed, but only for the same wallbox."""
    entry.add_to_hass(hass)
    await wallbox.stop()
    wallbox.port = 0
    await wallbox.start()
    new = {CONF_HOST: "127.0.0.1", CONF_PORT: wallbox.port}
    assert entry.data[CONF_PORT] != wallbox.port
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["reason"] == "reconfigure_successful"
    assert {key: entry.data[key] for key in new} == new
    await hass.async_block_till_done()

    wallbox.regs[38] = ord("X")
    result = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], new)
    assert result["reason"] == "wrong_device"


async def test_options(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """The polling interval is applied."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30, CONF_SOLAR_SENSOR: "sensor.pv"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.update_interval.total_seconds() == 30
    assert entry.runtime_data.surplus is not None

    # Clearing the sensors turns the feature off again.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 30}
    )
    await hass.async_block_till_done()
    assert CONF_SOLAR_SENSOR not in entry.options
    assert entry.runtime_data.surplus is None


async def test_mode_is_only_set_once(
    hass: HomeAssistant, wallbox: FakeWallbox, entry: MockConfigEntry
) -> None:
    """A mode chosen later by the user survives a restart."""
    entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        entry, data={CONF_HOST: "127.0.0.1", CONF_PORT: wallbox.port}
    )
    await hass.config_entries.async_setup(entry.entry_id)
    assert wallbox.writes == [(93, 0)]
    wallbox.regs[93] = 1
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert wallbox.writes == [(93, 0)]
