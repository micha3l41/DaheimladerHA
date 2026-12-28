"""Config flow for the DaheimLader integration."""

from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL, UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import voluptuous as vol

from .api import DaheimLaderClient
from .const import (
    CONF_EXPORT_SENSOR,
    CONF_GRID_INVERTED,
    CONF_GRID_SENSOR,
    CONF_SOLAR_SENSOR,
    CONF_START_DELAY,
    CONF_STOP_DELAY,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_START_DELAY,
    DEFAULT_STOP_DELAY,
    DOMAIN,
    MAX_DELAY,
    MAX_SCAN_INTERVAL,
    MIN_DELAY,
    MIN_SCAN_INTERVAL,
)
from .coordinator import DaheimLaderConfigEntry
from .modbus import ModbusError

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=65535)
        ),
    }
)

_POWER_SENSOR = EntitySelector(
    EntitySelectorConfig(domain="sensor", device_class="power")
)


def _whole_number(minimum: int, maximum: int, unit: str) -> vol.All:
    return vol.All(
        NumberSelector(
            NumberSelectorConfig(
                min=minimum,
                max=maximum,
                step=1,
                mode=NumberSelectorMode.BOX,
                unit_of_measurement=unit,
            )
        ),
        vol.Coerce(int),
    )


OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): _whole_number(
            MIN_SCAN_INTERVAL, MAX_SCAN_INTERVAL, UnitOfTime.SECONDS
        ),
        vol.Optional(CONF_GRID_SENSOR): _POWER_SENSOR,
        vol.Required(CONF_GRID_INVERTED, default=False): bool,
        vol.Optional(CONF_EXPORT_SENSOR): _POWER_SENSOR,
        vol.Optional(CONF_SOLAR_SENSOR): _POWER_SENSOR,
        vol.Required(CONF_START_DELAY, default=DEFAULT_START_DELAY): _whole_number(
            MIN_DELAY, MAX_DELAY, UnitOfTime.MINUTES
        ),
        vol.Required(CONF_STOP_DELAY, default=DEFAULT_STOP_DELAY): _whole_number(
            MIN_DELAY, MAX_DELAY, UnitOfTime.MINUTES
        ),
    }
)


async def _async_get_serial(data: Mapping[str, Any]) -> str | None:
    """Connect to the wallbox and return its serial number."""
    client = DaheimLaderClient(data[CONF_HOST], data[CONF_PORT])
    try:
        return (await client.async_get_data()).serial
    finally:
        await client.async_close()


class DaheimLaderConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle setup and reconfiguration."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: DaheimLaderConfigEntry,
    ) -> DaheimLaderOptionsFlow:
        """Return the options flow."""
        return DaheimLaderOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up a new wallbox."""
        errors: dict[str, str] = {}
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            self._async_abort_entries_match({CONF_HOST: user_input[CONF_HOST]})
            try:
                serial = await _async_get_serial(user_input)
            except ModbusError:
                errors["base"] = "cannot_connect"
            else:
                if serial:
                    await self.async_set_unique_id(serial)
                    self._abort_if_unique_id_configured(updates=user_input)
                return self.async_create_entry(title="DaheimLader", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of an existing wallbox."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            user_input[CONF_HOST] = user_input[CONF_HOST].strip()
            try:
                serial = await _async_get_serial(user_input)
            except ModbusError:
                errors["base"] = "cannot_connect"
            else:
                if entry.unique_id and serial != entry.unique_id:
                    return self.async_abort(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                USER_SCHEMA, user_input or entry.data
            ),
            errors=errors,
        )


class DaheimLaderOptionsFlow(OptionsFlowWithReload):
    """Handle the options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change polling and surplus charging."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if CONF_GRID_SENSOR in user_input or not (
                CONF_EXPORT_SENSOR in user_input or CONF_SOLAR_SENSOR in user_input
            ):
                return self.async_create_entry(data=user_input)
            errors[CONF_GRID_SENSOR] = "grid_sensor_required"
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, user_input or self.config_entry.options
            ),
            errors=errors,
        )
