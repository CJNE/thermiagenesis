"""Thermia Genesis select controls."""

from homeassistant.components.select import SelectEntity
from pythermiagenesis.const import REGISTERS

from .const import ATTR_OPTIONS
from .const import DOMAIN
from .const import SELECT_TYPES
from .entity import ThermiaGenesisEntity


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        ThermiaGenericSelect(coordinator, key, meta)
        for key, meta in SELECT_TYPES.items()
        if REGISTERS[key][coordinator.kind]
    )


class ThermiaGenericSelect(ThermiaGenesisEntity, SelectEntity):
    """A writable enum holding register."""

    def __init__(self, coordinator, kind, meta):
        super().__init__(coordinator, kind, meta)
        self._attr_options = list(meta[ATTR_OPTIONS])

    @property
    def current_option(self):
        value = self.coordinator.data.get(self.kind)
        return next(
            (
                option
                for option, register_value in self.meta[ATTR_OPTIONS].items()
                if register_value == value
            ),
            None,
        )

    async def async_select_option(self, option):
        if option not in self._attr_options:
            raise ValueError(f"Unsupported option: {option}")
        await self.coordinator.async_write({self.kind: self.meta[ATTR_OPTIONS][option]})
