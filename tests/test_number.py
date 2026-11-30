"""Gear-limit controls follow the pump's reported number of gears."""

from homeassistant.const import CONF_TYPE
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
import pytest
from pythermiagenesis.const import REGISTERS

from custom_components.thermiagenesis.const import DOMAIN

GEAR_COUNT = "input_compressor_available_gears"
GEAR_LIMITS = [
    f"holding_{bound}_allowed_gear_in_{circuit}"
    for bound in ("minimum", "maximum")
    for circuit in ("heating", "tap_water", "pool", "cooling")
]


@pytest.mark.parametrize("kind", ["inverter", "mega"])
@pytest.mark.parametrize("key", GEAR_LIMITS)
async def test_gear_limit_tracks_available_gears(
    hass, config_entry, thermia, kind, key
):
    """All eight controls can restore the hardware maximum without exceeding it."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_TYPE: kind}
    )
    thermia.data[GEAR_COUNT] = 10
    thermia.data[key] = 10
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    assert GEAR_COUNT not in coordinator.registers
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "number", DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    sensor_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{config_entry.entry_id}_{GEAR_COUNT}"
    )
    assert registry.async_get(sensor_id).disabled_by is not None
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    assert hass.states.get(entity_id).attributes["max"] == 10
    assert GEAR_COUNT in thermia.async_update.call_args.kwargs["only_registers"]

    for gears in (9, 10, 12, 9):
        thermia.data[GEAR_COUNT] = gears
        await coordinator.async_refresh()
        assert hass.states.get(entity_id).attributes["max"] == gears
        thermia.async_set.reset_mock()
        await hass.services.async_call(
            "number",
            "set_value",
            {"entity_id": entity_id, "value": gears},
            blocking=True,
        )
        thermia.async_set.assert_awaited_once_with(register=key, value=gears)
        assert float(hass.states.get(entity_id).state) == gears
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(
                "number",
                "set_value",
                {"entity_id": entity_id, "value": gears + 1},
                blocking=True,
            )
        thermia.async_set.assert_awaited_once()

    registry.async_update_entity(entity_id, disabled_by=er.RegistryEntryDisabler.USER)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert GEAR_COUNT not in hass.data[DOMAIN][config_entry.entry_id].registers


@pytest.mark.parametrize("kind", ["inverter", "mega"])
async def test_gear_limit_requires_supported_count(
    hass, config_entry, thermia, monkeypatch, kind
):
    """Do not expose a control whose range depends on an unsupported register."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_TYPE: kind}
    )
    monkeypatch.setitem(REGISTERS[GEAR_COUNT], kind, False)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id(
            "number",
            DOMAIN,
            f"{config_entry.entry_id}_holding_maximum_allowed_gear_in_heating",
        )
        is None
    )
    assert (
        registry.async_get_entity_id(
            "number", DOMAIN, f"{config_entry.entry_id}_holding_comfort_wheel_setting"
        )
        is not None
    )


@pytest.mark.parametrize("gears", [None, 0, -1])
async def test_unknown_gear_count_keeps_existing_limit(
    hass, config_entry, thermia, gears
):
    """A missing or non-positive count must not invent a higher write ceiling."""
    key = "holding_maximum_allowed_gear_in_heating"
    thermia.data[GEAR_COUNT] = gears
    thermia.data[key] = 1
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "number", DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).attributes["max"] == 9
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            "number", "set_value", {"entity_id": entity_id, "value": 10}, blocking=True
        )
    thermia.async_set.assert_not_awaited()
