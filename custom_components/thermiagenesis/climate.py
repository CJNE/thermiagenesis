"""Thermia Genesis heating, pool and hot-water controls."""

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate import ClimateEntityFeature
from homeassistant.components.climate import HVACAction
from homeassistant.components.climate import HVACMode
from homeassistant.components.climate.const import ATTR_CURRENT_TEMPERATURE
from homeassistant.components.climate.const import ATTR_MAX_TEMP
from homeassistant.components.climate.const import ATTR_MIN_TEMP
from homeassistant.components.climate.const import ATTR_TARGET_TEMP_HIGH
from homeassistant.components.climate.const import ATTR_TARGET_TEMP_LOW
from homeassistant.components.climate.const import ATTR_TARGET_TEMP_STEP
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.const import UnitOfTemperature
from pythermiagenesis.const import REGISTERS

from .const import ATTR_ENABLED
from .const import ATTR_STATUS
from .const import CLIMATE_TYPES
from .const import DOMAIN
from .const import KEY_STATUS_VALUES
from .entity import ThermiaGenesisEntity

TEMPERATURE_KEYS = (
    ATTR_CURRENT_TEMPERATURE,
    ATTR_TEMPERATURE,
    ATTR_TARGET_TEMP_HIGH,
    ATTR_TARGET_TEMP_LOW,
)


async def async_setup_entry(hass, config_entry, async_add_entities):
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    entities = []
    for kind, meta in CLIMATE_TYPES.items():
        registers = {
            meta[key] for key in (*TEMPERATURE_KEYS, ATTR_ENABLED) if key in meta
        } | {ATTR_STATUS}
        if all(REGISTERS[key][coordinator.kind] for key in registers):
            entities.append(ThermiaClimateSensor(coordinator, kind, meta, registers))
    async_add_entities(entities)


class ThermiaClimateSensor(ThermiaGenesisEntity, ClimateEntity):
    """A heating circuit with native Celsius readings."""

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_hvac_modes = [HVACMode.OFF, HVACMode.AUTO]
    _enable_turn_on_off_backwards_compatibility = False

    def __init__(self, coordinator, kind, meta, registers):
        super().__init__(coordinator, kind, meta, registers)
        self._attr_min_temp = meta[ATTR_MIN_TEMP]
        self._attr_max_temp = meta[ATTR_MAX_TEMP]
        self._attr_target_temperature_step = meta.get(ATTR_TARGET_TEMP_STEP, 1)
        self._attr_supported_features = (
            ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        )
        if ATTR_TEMPERATURE in meta:
            self._attr_supported_features |= ClimateEntityFeature.TARGET_TEMPERATURE
        if ATTR_TARGET_TEMP_HIGH in meta and ATTR_TARGET_TEMP_LOW in meta:
            self._attr_supported_features |= (
                ClimateEntityFeature.TARGET_TEMPERATURE_RANGE
            )

    def _temperature(self, key):
        return self.coordinator.data.get(self.meta.get(key))

    @property
    def native_current_temperature(self):
        return self._temperature(ATTR_CURRENT_TEMPERATURE)

    @property
    def native_target_temperature(self):
        return self._temperature(ATTR_TEMPERATURE)

    @property
    def native_target_temperature_low(self):
        return self._temperature(ATTR_TARGET_TEMP_LOW)

    @property
    def native_target_temperature_high(self):
        return self._temperature(ATTR_TARGET_TEMP_HIGH)

    @property
    def hvac_mode(self):
        return (
            HVACMode.AUTO
            if self.coordinator.data.get(self.meta[ATTR_ENABLED])
            else HVACMode.OFF
        )

    @property
    def hvac_action(self):
        if self.hvac_mode == HVACMode.OFF:
            return HVACAction.OFF
        if self.coordinator.data.get(ATTR_STATUS) in self.meta[KEY_STATUS_VALUES]:
            return HVACAction.HEATING
        return HVACAction.IDLE

    async def async_set_hvac_mode(self, hvac_mode):
        await self.coordinator.async_write(
            {self.meta[ATTR_ENABLED]: hvac_mode == HVACMode.AUTO}
        )

    async def async_turn_on(self):
        await self.async_set_hvac_mode(HVACMode.AUTO)

    async def async_turn_off(self):
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def async_set_temperature(self, **kwargs):
        values = {
            self.meta[key]: kwargs[key]
            for key in (ATTR_TEMPERATURE, ATTR_TARGET_TEMP_LOW, ATTR_TARGET_TEMP_HIGH)
            if key in kwargs and key in self.meta
        }
        if values:
            await self.coordinator.async_write(values)
