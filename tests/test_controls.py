"""Readback regression tests for number and climate controls."""

from unittest.mock import call

from homeassistant.components.climate import HVACMode
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.thermiagenesis.const import ATTR_ENABLED
from custom_components.thermiagenesis.const import ATTR_STATUS
from custom_components.thermiagenesis.const import CLIMATE_TYPES
from custom_components.thermiagenesis.const import DOMAIN


async def test_number_readback(hass, config_entry, thermia):
    """A number service reports readback, not an optimistic cached value."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    key = "holding_comfort_wheel_setting"
    entity_id = registry.async_get_entity_id(
        "number", DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    registry.async_update_entity(entity_id, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    async def write(register, value):
        thermia.data[register] = value - 1  # The device rounds or clamps the value.

    thermia.async_set.side_effect = write
    await hass.services.async_call(
        "number", "set_value", {"entity_id": entity_id, "value": 22}, blocking=True
    )
    thermia.async_set.assert_awaited_once_with(register=key, value=22)
    assert float(hass.states.get(entity_id).state) == 21


async def test_protocol_coil_switch_write(hass, config_entry, thermia):
    """An enabled protocol coil writes once and displays device readback."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    key = "coil_enable_continuous_operation_mode_for_condenser_pump"
    entity_id = er.async_get(hass).async_get_entity_id(
        "switch", DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    assert entity_id is not None
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "switch", "turn_on", {"entity_id": entity_id}, blocking=True
    )

    thermia.async_set.assert_awaited_once_with(register=key, value=True)
    assert hass.states.get(entity_id).state == "on"


async def test_protocol_holding_number_write(hass, config_entry, thermia):
    """An enabled protocol holding number writes once and displays readback."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    key = "holding_maximum_phase_current"
    entity_id = er.async_get(hass).async_get_entity_id(
        "number", DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    assert entity_id is not None
    er.async_get(hass).async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        "number",
        "set_value",
        {"entity_id": entity_id, "value": 25},
        blocking=True,
    )

    thermia.async_set.assert_awaited_once_with(register=key, value=25)
    assert hass.states.get(entity_id).state == "25"


@pytest.mark.parametrize("mode", [HVACMode.AUTO, HVACMode.OFF])
async def test_hvac_mode(hass, config_entry, thermia, mode):
    """Changing the mode publishes the resulting pump state."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        "climate", DOMAIN, f"{config_entry.entry_id}_heat"
    )
    await hass.services.async_call(
        "climate",
        "set_hvac_mode",
        {"entity_id": entity_id, "hvac_mode": mode},
        blocking=True,
    )
    thermia.async_set.assert_awaited_once_with(
        register=CLIMATE_TYPES["heat"][ATTR_ENABLED], value=mode == HVACMode.AUTO
    )
    assert hass.states.get(entity_id).state == mode


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize(
    ("status", "heating"),
    [
        ("Hot water", "tap_water"),
        ("Anti legionella", "tap_water"),
        ("Heat", "heat"),
        ("Pool", "pool"),
        ("OFF", None),
        (None, None),
    ],
)
async def test_climate_heating_status(
    hass, config_entry, thermia, enabled, status, heating
):
    """Legionella heats hot water only, without overriding disabled circuits."""
    thermia.data[ATTR_STATUS] = status
    for kind, meta in CLIMATE_TYPES.items():
        thermia.data[meta[ATTR_ENABLED]] = enabled if kind == "tap_water" else True
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    for kind in CLIMATE_TYPES:
        entity_id = registry.async_get_entity_id(
            "climate", DOMAIN, f"{config_entry.entry_id}_{kind}"
        )
        expected = "heating" if heating == kind else "idle"
        if kind == "tap_water" and not enabled:
            expected = "off"
        assert hass.states.get(entity_id).attributes["hvac_action"] == expected


async def test_hot_water_range(hass, config_entry, thermia):
    """Both setpoints are written exactly once before a single readback."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        "climate", DOMAIN, f"{config_entry.entry_id}_tap_water"
    )
    thermia.async_update.reset_mock()
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {
            "entity_id": entity_id,
            "target_temp_low": 40,
            "target_temp_high": 55,
        },
        blocking=True,
    )
    assert thermia.async_set.await_args_list == [
        call(register="holding_start_temperature_tap_water", value=40),
        call(register="holding_stop_temperature_tap_water", value=55),
    ]
    thermia.async_update.assert_awaited_once()
    state = hass.states.get(entity_id)
    assert state.attributes["target_temp_low"] == 40
    assert state.attributes["target_temp_high"] == 55
