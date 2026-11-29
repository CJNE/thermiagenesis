"""Configure a Thermia Genesis Modbus connection."""

import logging

from homeassistant import config_entries
from homeassistant.const import CONF_HOST
from homeassistant.const import CONF_PORT
from homeassistant.const import CONF_TYPE
from homeassistant.helpers.selector import selector
from pythermiagenesis import ThermiaConnectionError
from pythermiagenesis import ThermiaGenesis
from pythermiagenesis.const import ATTR_COIL_ENABLE_HEAT
import voluptuous as vol

from .api import async_call
from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)


class ThermiaGenesisConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Validate and configure a heat pump."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                thermia = ThermiaGenesis(
                    user_input[CONF_HOST],
                    user_input[CONF_PORT],
                    kind=user_input[CONF_TYPE],
                )
                data = await async_call(
                    self.hass,
                    thermia,
                    thermia.async_update,
                    only_registers=[ATTR_COIL_ENABLE_HEAT],
                )
                if ATTR_COIL_ENABLE_HEAT not in data:
                    raise ThermiaConnectionError("No data received from the heat pump")
            except (ThermiaConnectionError, OSError):
                errors["base"] = "connection_error"
            except ValueError:
                errors[CONF_HOST] = "wrong_host"
            except Exception:
                _LOGGER.exception("Unexpected error validating heat pump connection")
                errors["base"] = "connection_error"
            else:
                return self.async_create_entry(
                    title=f"{user_input[CONF_HOST]}:{user_input[CONF_PORT]}",
                    data=user_input,
                )

        defaults = user_input or {CONF_HOST: "", CONF_PORT: 502, CONF_TYPE: "inverter"}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=defaults[CONF_HOST]): str,
                    vol.Required(CONF_PORT, default=defaults[CONF_PORT]): vol.All(
                        int, vol.Range(min=1, max=65535)
                    ),
                    vol.Required(CONF_TYPE, default=defaults[CONF_TYPE]): selector(
                        {"select": {"options": ["inverter", "mega"]}}
                    ),
                }
            ),
            errors=errors,
        )
