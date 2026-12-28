"""Selects of the DaheimLader wallbox."""

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, MODES, PHASES
from .coordinator import DaheimLaderConfigEntry
from .entity import DaheimLaderEntity

PARALLEL_UPDATES = 0

MODE = SelectEntityDescription(
    key="mode",
    translation_key="mode",
    entity_category=EntityCategory.CONFIG,
    options=list(MODES.values()),
)
PHASE = SelectEntityDescription(
    key="phases",
    translation_key="phases",
    options=list(PHASES.values()),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DaheimLaderConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = [DaheimLaderModeSelect(coordinator, MODE)]
    if coordinator.data.phases is not None:
        entities.append(DaheimLaderPhaseSelect(coordinator, PHASE))
    async_add_entities(entities)


class DaheimLaderModeSelect(DaheimLaderEntity, SelectEntity):
    """Plug & charge or authentication."""

    @property
    def current_option(self) -> str | None:
        """Return the charging mode."""
        return MODES.get(self.coordinator.data.mode)

    async def async_select_option(self, option: str) -> None:
        """Set the charging mode."""
        mode = next(key for key, name in MODES.items() if name == option)
        await self.coordinator.async_execute(
            self.coordinator.client.async_set_mode(mode)
        )


class DaheimLaderPhaseSelect(DaheimLaderEntity, SelectEntity):
    """Single-phase or three-phase charging."""

    @property
    def current_option(self) -> str | None:
        """Return the active number of phases."""
        return PHASES.get(self.coordinator.data.phases)

    async def async_select_option(self, option: str) -> None:
        """Switch phases. The wallbox pauses charging for about two minutes."""
        if self.coordinator.data.phase_switch_active:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="phase_switch_active"
            )
        if option == self.current_option:
            return
        phases = next(key for key, name in PHASES.items() if name == option)
        await self.coordinator.async_execute(
            self.coordinator.client.async_set_phases(phases)
        )
