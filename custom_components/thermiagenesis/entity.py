"""Shared entity lifecycle and device information."""

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FIRMWARE_REGISTERS
from .const import ATTR_DEFAULT_ENABLED
from .const import ATTR_LABEL
from .const import ATTR_MANUFACTURER
from .const import DOMAIN
from .migration import entity_unique_id


class ThermiaGenesisEntity(CoordinatorEntity):
    """A coordinator-backed entity with enabled-only register subscriptions."""

    def __init__(self, coordinator, kind, meta, registers=None):
        super().__init__(coordinator)
        self.kind = kind
        self.meta = meta
        self._registers = set(registers or [kind])
        self._attr_name = meta[ATTR_LABEL]
        self._attr_unique_id = entity_unique_id(coordinator.config_entry.entry_id, kind)
        self._attr_entity_registry_enabled_default = meta.get(
            ATTR_DEFAULT_ENABLED, True
        )

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self.coordinator.config_entry.entry_id)},
            "name": self.coordinator.thermia.model,
            "manufacturer": ATTR_MANUFACTURER,
            "model": self.coordinator.thermia.model,
            "sw_version": ".".join(
                str(self.coordinator.data[reg]) for reg in FIRMWARE_REGISTERS
            )
            if all(reg in self.coordinator.data for reg in FIRMWARE_REGISTERS)
            else None,
        }

    async def async_added_to_hass(self):
        self.async_on_remove(self.coordinator.async_register(self._registers))
        await super().async_added_to_hass()
