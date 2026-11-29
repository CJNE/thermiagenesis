"""Test entity readings and controls against a mocked heat pump."""

from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.thermiagenesis.const import ATTR_ENABLED
from custom_components.thermiagenesis.const import ATTR_TEMPERATURE as TARGET
from custom_components.thermiagenesis.const import CLIMATE_TYPES
from custom_components.thermiagenesis.const import DOMAIN


@pytest.mark.parametrize(
    ("domain", "key", "value", "state"),
    [
        ("sensor", "input_outdoor_temperature", 12, "12"),
        ("sensor", "input_outdoor_temperature", 200, "200"),
        ("sensor", "input_room_temperature_sensor", 200, "unknown"),
        ("sensor", "input_room_temperature_sensor", 21.5, "21.5"),
        ("sensor", "input_room_temperature_sensor", -5, "-5"),
        ("sensor", "input_room_temperature_sensor", None, "unknown"),
        ("binary_sensor", "dinput_alarm_active_class_a", True, "on"),
        ("number", "holding_comfort_wheel_setting", 22, "22"),
    ],
)
async def test_sensor_updates(hass, config_entry, thermia, domain, key, value, state):
    """Coordinator updates reach explicitly enabled entities."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        domain, DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    assert entity_id is not None
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    thermia.data[key] = value
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    await coordinator.async_refresh()
    assert hass.states.get(entity_id).state == state


@pytest.mark.parametrize(
    ("domain", "service", "data", "key", "value"),
    [
        ("switch", "turn_on", {}, "coil_enable_heat", True),
        ("switch", "turn_off", {}, "coil_enable_heat", False),
        ("climate", "turn_on", {}, "heat", True),
        ("climate", "turn_off", {}, "heat", False),
        ("climate", "set_temperature", {ATTR_TEMPERATURE: 22}, "heat", 22),
    ],
)
async def test_controls(hass, config_entry, thermia, domain, service, data, key, value):
    """Services write the selected register once, with the requested value."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        domain, DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    assert entity_id is not None
    await hass.services.async_call(
        domain, service, {"entity_id": entity_id, **data}, blocking=True
    )
    register = key
    if domain == "climate":
        register = CLIMATE_TYPES[key][
            TARGET if service == "set_temperature" else ATTR_ENABLED
        ]
    thermia.async_set.assert_awaited_once_with(register=register, value=value)
    if domain == "switch":
        assert hass.states.get(entity_id).state == ("on" if value else "off")
    elif service == "set_temperature":
        assert hass.states.get(entity_id).attributes["temperature"] == value
