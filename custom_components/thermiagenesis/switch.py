"""Thermia Genesis switches."""

from homeassistant.components.switch import SwitchEntity
from pythermiagenesis.const import REGISTERS

from .const import ATTR_CLASS
from .const import DOMAIN
from .const import SWITCH_TYPES
from .entity import ThermiaGenesisEntity


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        ThermiaSwitch(coordinator, key, meta)
        for key, meta in SWITCH_TYPES.items()
        if REGISTERS[key][coordinator.kind]
    )


class ThermiaSwitch(ThermiaGenesisEntity, SwitchEntity):
    """A writable coil."""

    def __init__(self, coordinator, kind, meta):
        super().__init__(coordinator, kind, meta)
        self._attr_device_class = meta.get(ATTR_CLASS)

    @property
    def is_on(self):
        return self.coordinator.data.get(self.kind)

    async def async_turn_on(self, **kwargs):
        await self.coordinator.async_write({self.kind: True})

    async def async_turn_off(self, **kwargs):
        await self.coordinator.async_write({self.kind: False})
