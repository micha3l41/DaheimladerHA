"""Register access for the DaheimLader wallbox."""

from dataclasses import dataclass

from .const import (
    COMMAND_START,
    COMMAND_STOP,
    PHASE_SWITCH_ACTIVE,
    REG_CABLE,
    REG_CABLE_MAX_CURRENT,
    REG_CARD_ID,
    REG_COMMAND,
    REG_CURRENT_L1,
    REG_CURRENT_L2,
    REG_CURRENT_L3,
    REG_CURRENT_LIMIT,
    REG_ENERGY_TOTAL,
    REG_ERROR,
    REG_MAX_CURRENT,
    REG_MIN_CURRENT,
    REG_MODE,
    REG_PHASE_COMMAND,
    REG_PHASE_SWITCH_STATE,
    REG_PHASES,
    REG_POWER,
    REG_POWER_L1,
    REG_POWER_L2,
    REG_POWER_L3,
    REG_SERIAL,
    REG_SESSION_ENERGY,
    REG_SESSION_TIME,
    REG_STATE,
    REG_VOLTAGE_L1,
    REG_VOLTAGE_L2,
    REG_VOLTAGE_L3,
    UNIT_ID,
)
from .modbus import (
    ILLEGAL_DATA_ADDRESS,
    ILLEGAL_DATA_VALUE,
    ModbusResponseError,
    ModbusTcpClient,
)

_TEXT_LENGTH = 16

# Documented registers as (address, number of registers).
_MAIN_REGISTERS: tuple[tuple[int, int], ...] = (
    (REG_STATE, 1),
    (REG_CABLE, 1),
    (REG_ERROR, 1),
    (REG_CURRENT_L1, 1),
    (REG_CURRENT_L2, 1),
    (REG_CURRENT_L3, 1),
    (REG_POWER, 2),
    (REG_POWER_L1, 2),
    (REG_POWER_L2, 2),
    (REG_POWER_L3, 2),
    (REG_ENERGY_TOTAL, 2),
    (REG_MAX_CURRENT, 1),
    (REG_MIN_CURRENT, 1),
    (REG_CABLE_MAX_CURRENT, 1),
    (REG_SERIAL, _TEXT_LENGTH),
    (REG_CARD_ID, _TEXT_LENGTH),
    (REG_SESSION_ENERGY, 1),
    (REG_SESSION_TIME, 2),
    (REG_CURRENT_LIMIT, 1),
    (REG_MODE, 1),
    (REG_VOLTAGE_L1, 1),
    (REG_VOLTAGE_L2, 1),
    (REG_VOLTAGE_L3, 1),
)
_PHASE_REGISTERS: tuple[tuple[int, int], ...] = (
    (REG_PHASES, 1),
    (REG_PHASE_SWITCH_STATE, 1),
)


@dataclass(frozen=True, kw_only=True)
class WallboxData:
    """Decoded values. None means the wallbox does not provide the register."""

    state: int | None
    cable: int | None
    error: int | None
    current_l1: float | None
    current_l2: float | None
    current_l3: float | None
    power: int | None
    power_l1: int | None
    power_l2: int | None
    power_l3: int | None
    energy_total: float | None
    max_current: float | None
    min_current: float | None
    cable_max_current: float | None
    serial: str | None
    card_id: str | None
    session_energy: float | None
    session_time: int | None
    current_limit: float | None
    mode: int | None
    voltage_l1: float | None
    voltage_l2: float | None
    voltage_l3: float | None
    phases: int | None
    phase_switch_state: int | None

    @property
    def phase_switch_active(self) -> bool:
        """Return whether the wallbox is currently changing phases."""
        return self.phase_switch_state == PHASE_SWITCH_ACTIVE


class DaheimLaderClient:
    """Read and control the wallbox."""

    def __init__(self, host: str, port: int) -> None:
        """Initialize the client."""
        self._modbus = ModbusTcpClient(host, port, UNIT_ID)
        self._read_individually: set[int] = set()

    async def async_get_data(self) -> WallboxData:
        """Read all values."""
        regs = await self._async_read_group(_MAIN_REGISTERS)
        regs |= await self._async_read_group(_PHASE_REGISTERS)
        return WallboxData(
            state=_uint16(regs, REG_STATE),
            cable=_uint16(regs, REG_CABLE),
            error=_uint16(regs, REG_ERROR),
            current_l1=_tenth(_uint16(regs, REG_CURRENT_L1)),
            current_l2=_tenth(_uint16(regs, REG_CURRENT_L2)),
            current_l3=_tenth(_uint16(regs, REG_CURRENT_L3)),
            power=_uint32(regs, REG_POWER),
            power_l1=_uint32(regs, REG_POWER_L1),
            power_l2=_uint32(regs, REG_POWER_L2),
            power_l3=_uint32(regs, REG_POWER_L3),
            energy_total=_tenth(_uint32(regs, REG_ENERGY_TOTAL)),
            max_current=_tenth(_uint16(regs, REG_MAX_CURRENT)),
            min_current=_tenth(_uint16(regs, REG_MIN_CURRENT)),
            cable_max_current=_tenth(_uint16(regs, REG_CABLE_MAX_CURRENT)),
            serial=_text(regs, REG_SERIAL),
            card_id=_text(regs, REG_CARD_ID),
            session_energy=_tenth(_uint16(regs, REG_SESSION_ENERGY)),
            session_time=_uint32(regs, REG_SESSION_TIME),
            current_limit=_tenth(_uint16(regs, REG_CURRENT_LIMIT)),
            mode=_uint16(regs, REG_MODE),
            voltage_l1=_tenth(_uint16(regs, REG_VOLTAGE_L1)),
            voltage_l2=_tenth(_uint16(regs, REG_VOLTAGE_L2)),
            voltage_l3=_tenth(_uint16(regs, REG_VOLTAGE_L3)),
            phases=_uint16(regs, REG_PHASES),
            phase_switch_state=_uint16(regs, REG_PHASE_SWITCH_STATE),
        )

    async def async_set_current_limit(self, ampere: float) -> None:
        """Set the charging current limit."""
        await self._modbus.async_write(REG_CURRENT_LIMIT, round(ampere * 10))

    async def async_set_mode(self, mode: int) -> None:
        """Set the charging mode."""
        await self._modbus.async_write(REG_MODE, mode)

    async def async_start(self) -> None:
        """Start charging."""
        await self._modbus.async_write(REG_COMMAND, COMMAND_START)

    async def async_stop(self) -> None:
        """Stop charging."""
        await self._modbus.async_write(REG_COMMAND, COMMAND_STOP)

    async def async_set_phases(self, phases: int) -> None:
        """Switch between single-phase and three-phase charging."""
        await self._modbus.async_write(REG_PHASE_COMMAND, phases)

    async def async_close(self) -> None:
        """Close the connection."""
        await self._modbus.async_close()

    async def _async_read_group(
        self, registers: tuple[tuple[int, int], ...]
    ) -> dict[int, int]:
        """Read a group in one request, or one by one if gaps are rejected."""
        start = registers[0][0]
        if start not in self._read_individually:
            count = registers[-1][0] + registers[-1][1] - start
            try:
                values = await self._modbus.async_read(start, count)
            except ModbusResponseError as err:
                if not _is_unsupported(err):
                    raise
                self._read_individually.add(start)
            else:
                return dict(enumerate(values, start))

        result: dict[int, int] = {}
        for address, count in registers:
            try:
                values = await self._modbus.async_read(address, count)
            except ModbusResponseError as err:
                if not _is_unsupported(err):
                    raise
                continue
            result.update(enumerate(values, address))
        return result


def _is_unsupported(err: ModbusResponseError) -> bool:
    """Return whether the wallbox rejected the register range itself."""
    return err.code in (ILLEGAL_DATA_ADDRESS, ILLEGAL_DATA_VALUE)


def _uint16(regs: dict[int, int], address: int) -> int | None:
    return regs.get(address)


def _uint32(regs: dict[int, int], address: int) -> int | None:
    if address not in regs:
        return None
    return regs[address] << 16 | regs[address + 1]


def _tenth(value: int | None) -> float | None:
    return None if value is None else value / 10


def _text(regs: dict[int, int], address: int) -> str | None:
    """Decode text stored with either one or two characters per register."""
    if address not in regs:
        return None
    raw = b"".join(
        regs[address + offset].to_bytes(2) for offset in range(_TEXT_LENGTH)
    ).replace(b"\0", b"")
    if not raw:
        return None
    text = raw.decode("ascii", errors="replace").strip()
    return text if text.isprintable() and "\ufffd" not in text else raw.hex()
