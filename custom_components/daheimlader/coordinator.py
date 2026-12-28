"""Data update coordinator for the DaheimLader integration."""

import asyncio
from collections.abc import Awaitable
from datetime import timedelta
import logging
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import DaheimLaderClient, WallboxData
from .const import (
    CURRENT_WRITE_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    REFRESH_DELAY,
)
from .modbus import ModbusError

if TYPE_CHECKING:
    from .surplus import SurplusController

_LOGGER = logging.getLogger(__name__)

type DaheimLaderConfigEntry = ConfigEntry[DaheimLaderCoordinator]


class DaheimLaderCoordinator(DataUpdateCoordinator[WallboxData]):
    """Poll the wallbox and send commands."""

    config_entry: DaheimLaderConfigEntry
    surplus: SurplusController | None = None

    def __init__(self, hass: HomeAssistant, entry: DaheimLaderConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
            request_refresh_debouncer=Debouncer(
                hass, _LOGGER, cooldown=REFRESH_DELAY, immediate=False
            ),
        )
        self.client = DaheimLaderClient(entry.data[CONF_HOST], entry.data[CONF_PORT])
        self._current_lock = asyncio.Lock()
        self._current_target: float | None = None
        self._next_current_write = 0.0

    async def _async_update_data(self) -> WallboxData:
        """Read the wallbox."""
        try:
            return await self.client.async_get_data()
        except ModbusError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def async_execute(self, command: Awaitable[None]) -> None:
        """Send a command and schedule reading back the result."""
        try:
            await command
        except ModbusError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await self.async_request_refresh()

    async def async_set_current_limit(self, ampere: float) -> None:
        """Set the current limit, at most once per allowed interval.

        If several values arrive while waiting, only the latest one is sent.
        """
        self._current_target = ampere
        async with self._current_lock:
            await asyncio.sleep(
                max(0.0, self._next_current_write - self.hass.loop.time())
            )
            target = self._current_target
            if target is None:
                return
            self._current_target = None
            try:
                await self.async_execute(self.client.async_set_current_limit(target))
            finally:
                self._next_current_write = (
                    self.hass.loop.time() + CURRENT_WRITE_INTERVAL
                )

    async def async_shutdown(self) -> None:
        """Stop polling and close the connection."""
        await super().async_shutdown()
        await self.client.async_close()
