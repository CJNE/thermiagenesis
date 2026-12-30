"""Test entity readings and controls against a mocked heat pump."""

from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.thermiagenesis.const import ATTR_ENABLED
from custom_components.thermiagenesis.const import ATTR_TEMPERATURE as TARGET
from custom_components.thermiagenesis.const import CLIMATE_TYPES
from custom_components.thermiagenesis.const import DOMAIN

NEW_REGISTER_ENTITIES = [
    ("switch", "coil_enable_continuous_operation_mode_for_condenser_pump"),
    ("switch", "coil_allow_current_limiter_to_restrict_external_additional_heater"),
    ("switch", "coil_allow_current_limiter_to_restrict_secondary_heat_pump_units"),
    ("switch", "coil_external_brine_pump_control_enable_delta_control"),
    ("switch", "coil_external_brine_pump_control_intermediate_heat_exchanger"),
    ("binary_sensor", "dinput_tap_water_top_sensor_alarm"),
    ("binary_sensor", "dinput_refrigerant_safety_module_internal_failure_1"),
    ("binary_sensor", "dinput_refrigerant_safety_module_internal_failure_2"),
    (
        "binary_sensor",
        "dinput_ventilation_test_failed_pressure_sensor_triggered_before_test",
    ),
    (
        "binary_sensor",
        "dinput_ventilation_test_failed_pressure_sensor_not_triggered_during_test",
    ),
    ("binary_sensor", "dinput_refrigerant_leakage_detected"),
    ("binary_sensor", "dinput_refrigerant_leakage_sensor_failure"),
    ("binary_sensor", "dinput_refrigerant_safety_module_communication_error"),
    ("binary_sensor", "dinput_ventilation_test_failed"),
    ("binary_sensor", "dinput_distribution_circuit_2_pump_control_signal"),
    ("binary_sensor", "dinput_distribution_circuit_3_pump_control_signal"),
    ("binary_sensor", "dinput_distribution_circuit_4_pump_control_signal"),
    ("binary_sensor", "dinput_distribution_circuit_5_pump_control_signal"),
    ("binary_sensor", "dinput_compressor_allowed_to_run_status"),
    ("sensor", "input_control_software_version_major"),
    ("sensor", "input_control_software_version_minor"),
    ("sensor", "input_control_software_version_micro"),
    ("sensor", "input_expansion_valve_opening_degree"),
    ("sensor", "input_inverter_temperature"),
    ("sensor", "input_ventilation_test_status"),
    ("sensor", "input_surplus_heat_mixing_valve_position"),
    ("sensor", "input_distribution_circuit_2_humidity"),
    ("sensor", "input_distribution_circuit_3_humidity"),
    ("sensor", "input_distribution_circuit_4_humidity"),
    ("sensor", "input_distribution_circuit_5_humidity"),
    ("number", "holding_condenser_pump_minimum_speed_tap_water"),
    ("select", "holding_outdoor_temperature_source"),
    ("number", "holding_bms_outdoor_temperature"),
    ("number", "holding_maximum_phase_current"),
    ("number", "holding_compressor_current_hysteresis"),
    ("number", "holding_external_brine_pump_control_desired_delta_temperature"),
    ("number", "holding_external_brine_pump_control_minimum_speed"),
    ("number", "holding_external_brine_pump_control_maximum_speed"),
    ("select", "holding_desired_power_consumption_control_mode"),
    ("number", "holding_input_power_limit_during_power_limitation"),
    ("select", "holding_selected_mode_for_mixing_valve_1"),
    ("select", "holding_enabled_immersion_heater"),
    (
        "number",
        "holding_distribution_circuit_2_desired_room_temperature_setpoint",
    ),
    (
        "number",
        "holding_distribution_circuit_3_desired_room_temperature_setpoint",
    ),
    (
        "number",
        "holding_distribution_circuit_4_desired_room_temperature_setpoint",
    ),
    (
        "number",
        "holding_distribution_circuit_5_desired_room_temperature_setpoint",
    ),
]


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


async def test_protocol_register_entities_default_disabled(hass, config_entry, thermia):
    """Each requested protocol register is exposed but initially disabled."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, "type": "mega"}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    for domain, key in NEW_REGISTER_ENTITIES:
        entity_id = registry.async_get_entity_id(
            domain, DOMAIN, f"{config_entry.entry_id}_{key}"
        )
        assert entity_id is not None, key
        assert (
            registry.async_get(entity_id).disabled_by
            is er.RegistryEntryDisabler.INTEGRATION
        ), key


async def test_immersion_heater_select_is_mega_only(hass, config_entry, thermia):
    """The immersion-heater register is not exposed for an inverter."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert (
        er.async_get(hass).async_get_entity_id(
            "select",
            DOMAIN,
            f"{config_entry.entry_id}_holding_enabled_immersion_heater",
        )
        is None
    )
