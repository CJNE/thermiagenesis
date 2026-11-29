"""Thermia Genesis binary sensors."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from pythermiagenesis.const import REGISTERS

from .const import ATTR_CLASS
from .const import BINARY_SENSOR_TYPES
from .const import DOMAIN
from .entity import ThermiaGenesisEntity


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        ThermiaBinarySensor(coordinator, key, meta)
        for key, meta in BINARY_SENSOR_TYPES.items()
        if REGISTERS[key][coordinator.kind]
    )


class ThermiaBinarySensor(ThermiaGenesisEntity, BinarySensorEntity):
    """A supported discrete input."""

    def __init__(self, coordinator, kind, meta):
        super().__init__(coordinator, kind, meta)
        self._attr_device_class = meta.get(ATTR_CLASS)

    @property
    def is_on(self):
        return self.coordinator.data.get(self.kind)
