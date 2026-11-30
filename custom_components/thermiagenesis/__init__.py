"""The Thermia Genesis integration."""

import asyncio
from collections import Counter
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.const import CONF_PORT
from homeassistant.const import CONF_TYPE
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.helpers.update_coordinator import UpdateFailed
from pythermiagenesis import ThermiaConnectionError
from pythermiagenesis import ThermiaGenesis
from pythermiagenesis.const import ATTR_INPUT_ROOM_TEMPERATURE_SENSOR
from pythermiagenesis.const import ATTR_INPUT_SOFTWARE_VERSION_MAJOR
from pythermiagenesis.const import ATTR_INPUT_SOFTWARE_VERSION_MICRO
from pythermiagenesis.const import ATTR_INPUT_SOFTWARE_VERSION_MINOR
from pythermiagenesis.const import REGISTERS

from .api import async_call
from .const import DOMAIN
from .migration import async_migrate_entry as async_migrate_entry

PLATFORMS = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.NUMBER,
]
SCAN_INTERVAL = timedelta(seconds=30)
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
_LOGGER = logging.getLogger(__name__)
FIRMWARE_REGISTERS = (
    ATTR_INPUT_SOFTWARE_VERSION_MAJOR,
    ATTR_INPUT_SOFTWARE_VERSION_MINOR,
    ATTR_INPUT_SOFTWARE_VERSION_MICRO,
)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a pump, retrying when the first connection fails."""
    coordinator = ThermiaGenesisDataUpdateCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Platform entities have now registered the dependencies they need.
    await coordinator.async_request_refresh()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload all platforms, retaining runtime data if unloading fails."""
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)
    return unloaded


class ThermiaGenesisDataUpdateCoordinator(DataUpdateCoordinator):
    """Serialize reads and writes to one Modbus connection."""

    def __init__(self, hass, entry):
        self.thermia = ThermiaGenesis(
            entry.data[CONF_HOST],
            port=entry.data[CONF_PORT],
            kind=entry.data[CONF_TYPE],
            delay=0.05,
            max_registers=16,
        )
        self.kind = entry.data[CONF_TYPE]
        self.attributes = Counter()
        self._lock = asyncio.Lock()
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
            config_entry=entry,
        )

    @property
    def registers(self):
        """Always read firmware, but only enabled entities' other registers."""
        return set(self.attributes) | {
            reg for reg in FIRMWARE_REGISTERS if REGISTERS[reg][self.kind]
        }

    async def _async_read(self, registers):
        data = await async_call(
            self.hass,
            self.thermia,
            self.thermia.async_update,
            only_registers=sorted(registers),
        )
        if not data:
            raise ThermiaConnectionError("No data received from the heat pump")
        # This register reports 200°C when no room sensor is installed.
        if data.get(ATTR_INPUT_ROOM_TEMPERATURE_SENSOR) == 200:
            data = {**data, ATTR_INPUT_ROOM_TEMPERATURE_SENSOR: None}
        return data

    async def _async_update_data(self):
        try:
            async with self._lock:
                return await self._async_read(self.registers)
        except (ThermiaConnectionError, OSError) as err:
            raise UpdateFailed(str(err)) from err

    async def async_write(self, values):
        """Write once per register, then publish the device's actual readings."""
        async with self._lock:
            try:
                for register, value in values.items():
                    await async_call(
                        self.hass,
                        self.thermia,
                        self.thermia.async_set,
                        register=register,
                        value=value,
                    )
                data = await self._async_read(self.registers | set(values))
                if not set(values) <= data.keys():
                    raise ThermiaConnectionError(
                        "Written registers were not returned by the heat pump"
                    )
            except (ThermiaConnectionError, OSError) as err:
                self.async_set_update_error(UpdateFailed(str(err)))
                raise HomeAssistantError(
                    f"Could not write/read back heat pump settings: {err}"
                ) from err
            self.async_set_updated_data(data)

    @callback
    def async_register(self, registers):
        """Track dependencies until the entity is removed or disabled."""
        self.attributes.update(registers)

        @callback
        def remove():
            self.attributes.subtract(registers)
            self.attributes = +self.attributes

        return remove
