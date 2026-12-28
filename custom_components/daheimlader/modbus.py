"""Minimal asynchronous Modbus TCP client.

The wallbox only supports function codes 3 and 16. Implementing those two here
avoids a dependency on pymodbus, whose version is pinned by Home Assistant.
"""

import asyncio
import contextlib
import struct

READ_HOLDING_REGISTERS = 3
WRITE_MULTIPLE_REGISTERS = 16

ILLEGAL_DATA_ADDRESS = 2
ILLEGAL_DATA_VALUE = 3

_MBAP = struct.Struct(">HHHB")
_MAX_FRAME_LENGTH = 254


class ModbusError(Exception):
    """Base error for Modbus communication."""


class ModbusConnectionError(ModbusError):
    """The device could not be reached or sent an unusable answer."""


class ModbusResponseError(ModbusError):
    """The device answered with a Modbus exception."""

    def __init__(self, function: int, code: int) -> None:
        """Store the exception code."""
        super().__init__(f"Modbus exception {code} for function {function}")
        self.code = code


class ModbusTcpClient:
    """Modbus TCP client that sends one request at a time."""

    def __init__(self, host: str, port: int, unit: int, timeout: float = 8.0) -> None:
        """Initialize the client."""
        self._host = host
        self._port = port
        self._unit = unit
        self._timeout = timeout
        self._transaction = 0
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None

    async def async_read(self, address: int, count: int) -> list[int]:
        """Read holding registers."""
        data = await self._async_request(
            struct.pack(">BHH", READ_HOLDING_REGISTERS, address, count)
        )
        if len(data) != 1 + 2 * count or data[0] != 2 * count:
            await self.async_close()
            raise ModbusConnectionError("Unexpected length of read response")
        return list(struct.unpack(f">{count}H", data[1:]))

    async def async_write(self, address: int, value: int) -> None:
        """Write one register using "write multiple registers"."""
        data = await self._async_request(
            struct.pack(">BHHBH", WRITE_MULTIPLE_REGISTERS, address, 1, 2, value)
        )
        if data != struct.pack(">HH", address, 1):
            await self.async_close()
            raise ModbusConnectionError("Unexpected write response")

    async def async_close(self) -> None:
        """Close the connection."""
        async with self._lock:
            await self._async_disconnect()

    async def _async_request(self, pdu: bytes) -> bytes:
        """Send a request, reconnecting once if an open connection was lost."""
        async with self._lock:
            reused = self._writer is not None
            try:
                return await self._async_exchange(pdu)
            except ModbusConnectionError:
                if not reused:
                    raise
            return await self._async_exchange(pdu)

    async def _async_exchange(self, pdu: bytes) -> bytes:
        """Send one request and return the payload after the function code."""
        try:
            async with asyncio.timeout(self._timeout):
                if self._reader is None or self._writer is None:
                    self._reader, self._writer = await asyncio.open_connection(
                        self._host, self._port
                    )
                self._transaction = (self._transaction + 1) & 0xFFFF
                self._writer.write(
                    _MBAP.pack(self._transaction, 0, len(pdu) + 1, self._unit) + pdu
                )
                await self._writer.drain()
                header = await self._reader.readexactly(_MBAP.size)
                transaction, protocol, length, _unit = _MBAP.unpack(header)
                if (
                    transaction != self._transaction
                    or protocol != 0
                    or not 3 <= length <= _MAX_FRAME_LENGTH
                ):
                    raise ModbusConnectionError("Invalid response header")
                body = await self._reader.readexactly(length - 1)
        except TimeoutError as err:
            await self._async_disconnect()
            raise ModbusConnectionError("Timeout") from err
        except (OSError, EOFError) as err:
            await self._async_disconnect()
            raise ModbusConnectionError(str(err) or type(err).__name__) from err
        except BaseException:
            # Includes cancellation: a late answer must not reach the next request.
            await self._async_disconnect()
            raise

        if body[0] == pdu[0] | 0x80:
            raise ModbusResponseError(pdu[0], body[1])
        if body[0] != pdu[0]:
            await self._async_disconnect()
            raise ModbusConnectionError("Unexpected function code in response")
        return body[1:]

    async def _async_disconnect(self) -> None:
        """Drop the connection."""
        writer, self._reader, self._writer = self._writer, None, None
        if writer is None:
            return
        writer.close()
        with contextlib.suppress(OSError, TimeoutError):
            async with asyncio.timeout(1):
                await writer.wait_closed()
