"""Test enum holding-register controls."""

from unittest.mock import call

from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.thermiagenesis.const import DOMAIN


@pytest.mark.parametrize(
    ("kind", "register", "options"),
    [
        (
            "inverter",
            "holding_outdoor_temperature_source",
            [("Built-in PT1000 sensor", 0), ("BMS register", 1)],
        ),
        (
            "inverter",
            "holding_desired_power_consumption_control_mode",
            [
                ("Normal", 0),
                ("Load-Up (SG-Ready) / Power Limit (PL/LU)", 1),
                ("EVU (SG-Ready) / Load-Up (PL/LU)", 2),
                ("Boost (SG-Ready) / Power Limit (PL/LU)", 3),
            ],
        ),
        (
            "inverter",
            "holding_selected_mode_for_mixing_valve_1",
            [("Heat", 0), ("Cool", 1), ("Auto", 2)],
        ),
        (
            "mega",
            "holding_enabled_immersion_heater",
            [
                ("Disable immersion heater", 0),
                ("Internal immersion heater enabled", 2),
            ],
        ),
    ],
)
async def test_select_options_write_codes_and_report_readback(
    hass, config_entry, thermia, kind, register, options
):
    """Each select label writes its documented code and reports device readback."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, "type": kind}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "select", DOMAIN, f"{config_entry.entry_id}_{register}"
    )
    assert entity_id is not None
    registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()

    for option, _ in options:
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": entity_id, "option": option},
            blocking=True,
        )

    assert thermia.async_set.await_args_list == [
        call(register=register, value=value) for _, value in options
    ]
    assert hass.states.get(entity_id).state == options[-1][0]
