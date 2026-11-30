"""Thermia Genesis number controls."""

from homeassistant.components.number import NumberEntity
from homeassistant.const import UnitOfTemperature
from pythermiagenesis.const import REGISTERS

from .const import ATTR_ICON
from .const import ATTR_MAX_VALUE
from .const import ATTR_MAX_VALUE_REGISTER
from .const import ATTR_MIN_VALUE
from .const import ATTR_UNIT
from .const import DOMAIN
from .const import NUMBER_TYPES
from .entity import ThermiaGenesisEntity


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        ThermiaGenericNumber(coordinator, key, meta)
        for key, meta in NUMBER_TYPES.items()
        if all(
            REGISTERS[register][coordinator.kind]
            for register in (key, meta.get(ATTR_MAX_VALUE_REGISTER, key))
        )
    )


class ThermiaGenericNumber(ThermiaGenesisEntity, NumberEntity):
    """A writable holding register."""

    def __init__(self, coordinator, kind, meta):
        registers = {kind}
        if register := meta.get(ATTR_MAX_VALUE_REGISTER):
            registers.add(register)
        super().__init__(coordinator, kind, meta, registers)
        unit = meta.get(ATTR_UNIT)
        self._attr_native_unit_of_measurement = unit
        self._attr_native_min_value = meta.get(
            ATTR_MIN_VALUE, -40 if unit == UnitOfTemperature.CELSIUS else 0
        )
        self._attr_native_max_value = meta.get(ATTR_MAX_VALUE, 100)
        self._attr_native_step = 1
        self._attr_icon = meta[ATTR_ICON]

    @property
    def native_max_value(self):
        value = self.coordinator.data.get(self.meta.get(ATTR_MAX_VALUE_REGISTER))
        if value is not None and value >= self.native_min_value:
            return value
        return self._attr_native_max_value

    @property
    def native_value(self):
        return self.coordinator.data.get(self.kind)

    async def async_set_native_value(self, value):
        await self.coordinator.async_write({self.kind: value})
