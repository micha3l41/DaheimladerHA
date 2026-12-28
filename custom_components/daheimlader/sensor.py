"""Sensors of the DaheimLader wallbox."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from .api import WallboxData
from .const import ERRORS, PHASE_SWITCH_STATES, STATES
from .coordinator import DaheimLaderConfigEntry, DaheimLaderCoordinator
from .entity import DaheimLaderEntity
from .surplus import SurplusController

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class DaheimLaderSensorDescription(SensorEntityDescription):
    """Describes a sensor."""

    value_fn: Callable[[WallboxData], StateType]


def _enum(
    key: str,
    names: dict[int, str],
    value_fn: Callable[[WallboxData], int | None],
    category: EntityCategory | None = None,
) -> DaheimLaderSensorDescription:
    return DaheimLaderSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.ENUM,
        entity_category=category,
        options=list(names.values()),
        value_fn=lambda data: names.get(value_fn(data)),
    )


def _power(
    key: str, value_fn: Callable[[WallboxData], StateType]
) -> DaheimLaderSensorDescription:
    return DaheimLaderSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        value_fn=value_fn,
    )


def _current(
    key: str, value_fn: Callable[[WallboxData], StateType]
) -> DaheimLaderSensorDescription:
    return DaheimLaderSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=1,
        value_fn=value_fn,
    )


def _limit(
    key: str, value_fn: Callable[[WallboxData], StateType]
) -> DaheimLaderSensorDescription:
    return DaheimLaderSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.CURRENT,
        native_unit_of_measurement=UnitOfElectricCurrent.AMPERE,
        suggested_display_precision=0,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=value_fn,
    )


def _voltage(
    key: str, value_fn: Callable[[WallboxData], StateType]
) -> DaheimLaderSensorDescription:
    return DaheimLaderSensorDescription(
        key=key,
        translation_key=key,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=value_fn,
    )


SENSORS: tuple[DaheimLaderSensorDescription, ...] = (
    _enum("state", STATES, lambda data: data.state),
    _enum("error", ERRORS, lambda data: data.error, EntityCategory.DIAGNOSTIC),
    _power("power", lambda data: data.power),
    _power("power_l1", lambda data: data.power_l1),
    _power("power_l2", lambda data: data.power_l2),
    _power("power_l3", lambda data: data.power_l3),
    _current("current_l1", lambda data: data.current_l1),
    _current("current_l2", lambda data: data.current_l2),
    _current("current_l3", lambda data: data.current_l3),
    _voltage("voltage_l1", lambda data: data.voltage_l1),
    _voltage("voltage_l2", lambda data: data.voltage_l2),
    _voltage("voltage_l3", lambda data: data.voltage_l3),
    DaheimLaderSensorDescription(
        key="energy_total",
        translation_key="energy_total",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda data: data.energy_total,
    ),
    DaheimLaderSensorDescription(
        key="session_energy",
        translation_key="session_energy",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        value_fn=lambda data: data.session_energy,
    ),
    DaheimLaderSensorDescription(
        key="session_time",
        translation_key="session_time",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        suggested_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value_fn=lambda data: data.session_time,
    ),
    _limit("max_current", lambda data: data.max_current),
    _limit("min_current", lambda data: data.min_current),
    _limit("cable_max_current", lambda data: data.cable_max_current),
    DaheimLaderSensorDescription(
        key="card_id",
        translation_key="card_id",
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.card_id,
    ),
)

SURPLUS_SENSOR = SensorEntityDescription(
    key="surplus_power",
    translation_key="surplus_power",
    device_class=SensorDeviceClass.POWER,
    state_class=SensorStateClass.MEASUREMENT,
    native_unit_of_measurement=UnitOfPower.WATT,
    suggested_display_precision=0,
)

PHASE_SWITCH_SENSOR = _enum(
    "phase_switch_state", PHASE_SWITCH_STATES, lambda data: data.phase_switch_state
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensors."""
    coordinator = entry.runtime_data
    descriptions = list(SENSORS)
    if coordinator.data.phase_switch_state is not None:
        descriptions.append(PHASE_SWITCH_SENSOR)
    entities: list[SensorEntity] = [
        DaheimLaderSensor(coordinator, description) for description in descriptions
    ]
    if coordinator.surplus:
        entities.append(DaheimLaderSurplusSensor(coordinator, coordinator.surplus))
    async_add_entities(entities)


class DaheimLaderSensor(DaheimLaderEntity, SensorEntity):
    """A value read from the wallbox."""

    entity_description: DaheimLaderSensorDescription

    @property
    def native_value(self) -> StateType:
        """Return the value."""
        return self.entity_description.value_fn(self.coordinator.data)


class DaheimLaderSurplusSensor(DaheimLaderEntity, SensorEntity):
    """The solar power available to the vehicle."""

    def __init__(
        self, coordinator: DaheimLaderCoordinator, surplus: SurplusController
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, SURPLUS_SENSOR)
        self._surplus = surplus

    @property
    def native_value(self) -> float | None:
        """Return the available power."""
        return self._surplus.available_power
