"""Fixtures: a small simulated wallbox speaking Modbus TCP."""

import asyncio
from collections.abc import AsyncGenerator
import struct

from homeassistant.const import CONF_HOST, CONF_PORT
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.daheimlader import coordinator as coordinator_module
from custom_components.daheimlader.const import DATA_INITIALIZED, DOMAIN

SERIAL = "DL12345678"


class FakeWallbox:
    """Answers function codes 3 and 16 from a register dictionary."""

    def __init__(self) -> None:
        """Set up a wallbox that is charging with 10 A on three phases."""
        self.regs = dict.fromkeys(range(114), 0) | dict.fromkeys(range(184, 189), 0)
        self.regs |= {0: 4, 2: 1, 6: 100, 8: 99, 10: 101}
        self.regs |= {12: 0, 13: 6900, 17: 2300, 21: 2290, 25: 2310}
        self.regs |= {28: 1, 29: 2}  # 65538 -> 6553.8 kWh
        self.regs |= {32: 160, 34: 60, 36: 320, 72: 123, 79: 600}
        self.regs |= {91: 100, 93: 1, 109: 2301, 111: 2295, 113: 2310}
        self.regs |= {184: 3, 188: 0}
        for index, char in enumerate(SERIAL):
            self.regs[38 + index] = ord(char)
        self.writes: list[tuple[int, int]] = []
        self.reject_gaps = False
        self.drop_next = False
        self.connections = 0
        self.units: set[int] = set()
        self.port = 0
        self._server: asyncio.Server | None = None
        self._writers: set[asyncio.StreamWriter] = set()

    async def start(self) -> None:
        """Start listening."""
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", self.port)
        self.port = self._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        """Stop and drop all connections."""
        if self._server:
            self._server.close()
            self._server = None
        for writer in list(self._writers):
            writer.close()
        await asyncio.sleep(0.01)

    async def _handle(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.connections += 1
        self._writers.add(writer)
        try:
            while True:
                tid, _, length, unit = struct.unpack(
                    ">HHHB", await reader.readexactly(7)
                )
                pdu = await reader.readexactly(length - 1)
                self.units.add(unit)
                if self.drop_next:
                    self.drop_next = False
                    return
                body = self._answer(pdu)
                writer.write(struct.pack(">HHHB", tid, 0, len(body) + 1, unit) + body)
                await writer.drain()
        except asyncio.IncompleteReadError, ConnectionError:
            pass
        finally:
            self._writers.discard(writer)
            writer.close()

    def _answer(self, pdu: bytes) -> bytes:
        function, address, count = struct.unpack(">BHH", pdu[:5])
        addresses = range(address, address + count)
        if any(item not in self.regs for item in addresses) or (
            self.reject_gaps and count > 16
        ):
            return bytes([function | 0x80, 2])
        if function == 3:
            values = [self.regs[item] for item in addresses]
            return struct.pack(f">BB{count}H", 3, count * 2, *values)
        assert function == 16
        value = struct.unpack(">H", pdu[6:8])[0]
        self.writes.append((address, value))
        self.regs[address] = value
        return struct.pack(">BHH", 16, address, count)


@pytest.fixture(autouse=True)
def _enable(
    enable_custom_integrations: None,
    socket_enabled: None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Load the integration, allow local sockets and shorten waiting times."""
    monkeypatch.setattr(coordinator_module, "CURRENT_WRITE_INTERVAL", 0.2)
    monkeypatch.setattr(coordinator_module, "REFRESH_DELAY", 0.01)


@pytest.fixture
async def wallbox() -> AsyncGenerator[FakeWallbox]:
    """Run a simulated wallbox."""
    box = FakeWallbox()
    await box.start()
    yield box
    await box.stop()


@pytest.fixture
def entry(wallbox: FakeWallbox) -> MockConfigEntry:
    """Return a config entry for the simulated wallbox."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="DaheimLader",
        unique_id=SERIAL,
        data={CONF_HOST: "127.0.0.1", CONF_PORT: wallbox.port, DATA_INITIALIZED: True},
    )
