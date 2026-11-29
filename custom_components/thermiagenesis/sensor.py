"""Thermia Genesis sensors."""

from homeassistant.components.sensor import SensorEntity
from pythermiagenesis.const import REGISTERS

from .const import ATTR_CLASS
from .const import ATTR_ICON
from .const import ATTR_LABEL
from .const import ATTR_STATE_CLASS
from .const import ATTR_UNIT
from .const import DOMAIN
from .const import HEATPUMP_ALARMS
from .const import HEATPUMP_ATTRIBUTES
from .const import HEATPUMP_SENSOR
from .const import SENSOR_TYPES
from .entity import ThermiaGenesisEntity
from .migration import entity_unique_id


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities(
        [
            ThermiaHeatpumpSensor(coordinator),
            *(
                ThermiaGenericSensor(coordinator, key, meta)
                for key, meta in SENSOR_TYPES.items()
                if REGISTERS[key][coordinator.kind]
            ),
        ]
    )


class ThermiaGenericSensor(ThermiaGenesisEntity, SensorEntity):
    """A native sensor reading."""

    def __init__(self, coordinator, kind, meta, registers=None):
        super().__init__(coordinator, kind, meta, registers)
        self._attr_native_unit_of_measurement = meta.get(ATTR_UNIT)
        self._attr_device_class = meta.get(ATTR_CLASS)
        self._attr_state_class = meta.get(ATTR_STATE_CLASS)
        self._attr_icon = meta.get(ATTR_ICON)

    @property
    def native_value(self):
        return self.coordinator.data.get(self.kind)


class ThermiaHeatpumpSensor(ThermiaGenericSensor):
    """Heat-pump demand, operating information and alarm summary."""

    def __init__(self, coordinator):
        registers = {
            HEATPUMP_SENSOR,
            *HEATPUMP_ALARMS,
            *(key for key, _ in HEATPUMP_ATTRIBUTES),
        }
        registers = {key for key in registers if REGISTERS[key][coordinator.kind]}
        super().__init__(
            coordinator, HEATPUMP_SENSOR, {ATTR_LABEL: "Heatpump"}, registers
        )
        self._attr_unique_id = entity_unique_id(
            coordinator.config_entry.entry_id, "heatpump"
        )

    @property
    def extra_state_attributes(self):
        attrs = {}
        for key, unit in HEATPUMP_ATTRIBUTES:
            val = self.coordinator.data.get(key)
            attrs[key.split("_", 1)[-1].title()] = f"{val} {unit}" if unit else val
        if self.has_alarm:
            attrs["Active alarms"] = ""
        return attrs

    @property
    def has_alarm(self):
        return any(self.coordinator.data.get(key) for key in HEATPUMP_ALARMS)

    @property
    def icon(self):
        return "mdi:alert" if self.has_alarm else "mdi:pulse"
