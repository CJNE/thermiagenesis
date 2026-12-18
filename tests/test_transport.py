"""Exercise the real Thermia library over a mocked Modbus transport."""

import threading
from unittest.mock import Mock
from unittest.mock import patch

from homeassistant.const import CONF_TYPE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pyModbusTCP.client import ModbusClient
import pytest
from pythermiagenesis.const import KEY_ADDRESS
from pythermiagenesis.const import KEY_REG_TYPE
from pythermiagenesis.const import KEY_SCALE
from pythermiagenesis.const import REG_COIL
from pythermiagenesis.const import REG_DISCRETE_INPUT
from pythermiagenesis.const import REG_HOLDING
from pythermiagenesis.const import REG_INPUT
from pythermiagenesis.const import REGISTERS

from custom_components.thermiagenesis.const import DOMAIN


@pytest.fixture
def modbus():
    """Use the library's real decoding, chunking and scaling, without a socket."""
    client = Mock(spec=ModbusClient)
    connected = False
    memory = {
        kind: {} for kind in (REG_COIL, REG_DISCRETE_INPUT, REG_HOLDING, REG_INPUT)
    }
    values = {
        "input_software_version_major": 10,
        "input_software_version_minor": 0,
        "input_software_version_micro": 83,
        "input_room_temperature_sensor": 200,
        "input_first_prioritised_demand": 4,
        "holding_comfort_wheel_setting": 20,
        "coil_enable_heat": True,
        "coil_enable_tap_water": True,
    }
    for key, value in values.items():
        meta = REGISTERS[key]
        memory[meta[KEY_REG_TYPE]][meta[KEY_ADDRESS]] = int(value * meta[KEY_SCALE])

    io_threads = []

    def connect():
        nonlocal connected
        connected = True
        return True

    def close():
        nonlocal connected
        connected = False

    def read(kind, address, length):
        io_threads.append(threading.get_ident())
        return [memory[kind].get(address + offset, 0) for offset in range(length)]

    def write(kind, address, value):
        io_threads.append(threading.get_ident())
        memory[kind][address] = value
        return True

    client.is_open.side_effect = lambda: connected
    client.open.side_effect = connect
    client.close.side_effect = close
    client.read_coils.side_effect = lambda address, length: read(
        REG_COIL, address, length
    )
    client.read_discrete_inputs.side_effect = lambda address, length: read(
        REG_DISCRETE_INPUT, address, length
    )
    client.read_input_registers.side_effect = lambda address, length: read(
        REG_INPUT, address, length
    )
    client.read_holding_registers.side_effect = lambda address, length: read(
        REG_HOLDING, address, length
    )
    client.write_single_coil.side_effect = lambda address, value: write(
        REG_COIL, address, value
    )
    client.write_single_register.side_effect = lambda address, value: write(
        REG_HOLDING, address, value
    )
    with patch("pythermiagenesis.ModbusClient", return_value=client):
        yield client, io_threads


@pytest.mark.parametrize(("target", "raw_target"), [(22.5, 2250), (16.9, 1690)])
async def test_real_library_read_and_control(
    hass, config_entry, modbus, target, raw_target
):
    """Actual register decoding and control scaling reach HA through the adapter."""
    transport, threads = modbus
    main_thread = threading.get_ident()
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    climate_id = registry.async_get_entity_id(
        "climate", DOMAIN, f"{config_entry.entry_id}_heat"
    )
    switch_id = registry.async_get_entity_id(
        "switch", DOMAIN, f"{config_entry.entry_id}_coil_enable_heat"
    )
    climate = hass.states.get(climate_id)
    assert climate.state == "auto"
    assert climate.attributes["current_temperature"] is None
    assert climate.attributes["temperature"] == 20
    assert climate.attributes["hvac_action"] == "heating"

    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": climate_id, "temperature": target},
        blocking=True,
    )
    meta = REGISTERS["holding_comfort_wheel_setting"]
    transport.write_single_register.assert_called_once_with(
        meta[KEY_ADDRESS], raw_target
    )
    assert hass.states.get(climate_id).attributes["temperature"] == target

    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": switch_id}, blocking=True
    )
    transport.write_single_coil.assert_called_once_with(
        REGISTERS["coil_enable_heat"][KEY_ADDRESS], False
    )
    assert hass.states.get(switch_id).state == "off"
    assert hass.states.get(climate_id).state == "off"
    assert threads and all(thread != main_thread for thread in threads)
    assert not transport.is_open()


@pytest.mark.parametrize("kind", ["inverter", "mega"])
@pytest.mark.parametrize(
    ("supply_raw", "return_raw", "supply_value", "return_value"),
    [
        (1836, 1724, 18.36, 17.24),
        (0, 0, 0.0, 0.0),
        (65536 - 1836, 65536 - 1724, -18.36, -17.24),
    ],
)
async def test_pool_temperatures_from_raw_registers(
    hass, config_entry, modbus, kind, supply_raw, return_raw, supply_value, return_value
):
    """The pool sensors and climate consume corrected Celsius values directly."""
    transport, _ = modbus
    read = transport.read_input_registers.side_effect
    raw_values = {119: supply_raw, 120: return_raw, 121: 215}

    def read_temperatures(address, length):
        values = read(address, length)
        for register, value in raw_values.items():
            if 0 <= (offset := register - address) < length:
                values[offset] = value
        return values

    transport.read_input_registers.side_effect = read_temperatures
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_TYPE: kind}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    expected = {
        "input_pool_supply_line_temperature": supply_value,
        "input_pool_return_line_temperature": return_value,
    }
    for key in expected:
        entity_id = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{config_entry.entry_id}_{key}"
        )
        registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    for key, value in expected.items():
        entity_id = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{config_entry.entry_id}_{key}"
        )
        state = hass.states.get(entity_id)
        assert float(state.state) == value
        assert state.attributes["unit_of_measurement"] == "°C"
    for key, value in (("pool", round(return_value, 1)), ("heat", 21.5)):
        entity_id = registry.async_get_entity_id(
            "climate", DOMAIN, f"{config_entry.entry_id}_{key}"
        )
        assert hass.states.get(entity_id).attributes["current_temperature"] == value


async def test_power_from_raw_registers(hass, config_entry, modbus):
    """Heat output and consumed power are reported in kW."""
    transport, _ = modbus
    read = transport.read_input_registers.side_effect
    raw_values = {157: 291, 158: 72}

    def read_power(address, length):
        values = read(address, length)
        for register, value in raw_values.items():
            if 0 <= (offset := register - address) < length:
                values[offset] = value
        return values

    transport.read_input_registers.side_effect = read_power
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    expected = {
        "current_power_output_heat_pump": 2.91,
        "current_consumed_power_heat_pump": 0.72,
    }
    entity_ids = {
        key: registry.async_get_entity_id(
            "sensor", DOMAIN, f"{config_entry.entry_id}_{key}"
        )
        for key in expected
    }
    for entity_id in entity_ids.values():
        registry.async_update_entity(entity_id, disabled_by=None)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    for key, value in expected.items():
        state = hass.states.get(entity_ids[key])
        assert float(state.state) == value
        assert state.attributes["unit_of_measurement"] == "kW"


@pytest.mark.parametrize(
    ("raw_status", "expected"),
    [
        (0, "OFF"),
        (1, "Manual Operation"),
        (2, "Defrost"),
        (3, "Hot water"),
        (4, "Heat"),
        (5, "Cool"),
        (6, "Pool"),
        (7, "Anti legionella"),
        (8, "Passive Cooling"),
        (98, "Standby"),
        (99, "No demand"),
        (100, "OFF"),
    ],
)
async def test_heatpump_status_from_raw_registers(
    hass, config_entry, modbus, raw_status, expected
):
    """The status sensor displays decoded demands without changing heat controls."""
    transport, _ = modbus
    read = transport.read_input_registers.side_effect

    def read_status(address, length):
        values = read(address, length)
        if 0 <= (offset := 1 - address) < length:
            values[offset] = raw_status
        return values

    transport.read_input_registers.side_effect = read_status
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{config_entry.entry_id}_heatpump"
    )
    assert hass.states.get(entity_id).state == expected
    climate_id = registry.async_get_entity_id(
        "climate", DOMAIN, f"{config_entry.entry_id}_heat"
    )
    climate = hass.states.get(climate_id)
    assert climate.state == "auto"
    assert climate.attributes["hvac_action"] == (
        "heating" if raw_status == 4 else "idle"
    )
    transport.write_single_coil.assert_not_called()
    transport.write_single_register.assert_not_called()


async def test_real_library_connection_failure(hass, config_entry, modbus):
    """A refused connection is translated to a retry and closes the client."""
    from homeassistant.config_entries import ConfigEntryState

    transport, _ = modbus
    transport.open.side_effect = None
    transport.open.return_value = False
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    transport.close.assert_called()


@pytest.mark.parametrize(
    "register,method",
    [
        ("coil_enable_heat", "write_single_coil"),
        ("holding_comfort_wheel_setting", "write_single_register"),
    ],
)
@pytest.mark.parametrize("failure", [False, None, OSError("transport failed")])
async def test_rejected_write_fails_without_retry(
    hass, config_entry, modbus, register, method, failure
):
    transport, _ = modbus
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    previous = coordinator.data
    writer = getattr(transport, method)
    writer.side_effect = failure if isinstance(failure, Exception) else None
    writer.return_value = failure
    transport.read_input_registers.reset_mock()
    with pytest.raises(HomeAssistantError, match=register):
        await coordinator.async_write({register: 1})
    writer.assert_called_once()
    transport.read_input_registers.assert_not_called()
    assert not coordinator.last_update_success
    assert coordinator.data is previous
    assert not transport.is_open()


async def test_cleanup_failure_preserves_write_error(hass, config_entry, modbus):
    """The adapter must not close again and replace the library's write error."""
    transport, _ = modbus
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    transport.write_single_coil.side_effect = None
    transport.write_single_coil.return_value = False
    transport.close.reset_mock()
    transport.close.side_effect = OSError("cleanup failed")
    with pytest.raises(HomeAssistantError, match="coil_enable_heat"):
        await coordinator.async_write({"coil_enable_heat": True})
    transport.close.assert_called_once()
    assert not coordinator.last_update_success


@pytest.mark.parametrize("failure", [None, [], OSError("read failed")])
async def test_partial_poll_is_unavailable_and_preserves_snapshot(
    hass, config_entry, modbus, failure
):
    transport, _ = modbus
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    previous = coordinator.data
    cached = coordinator.thermia.data
    transport.read_input_registers.side_effect = (
        failure if isinstance(failure, Exception) else None
    )
    transport.read_input_registers.return_value = failure
    transport.read_coils.reset_mock()
    await coordinator.async_refresh()
    assert transport.read_coils.called  # Earlier chunks succeeded.
    assert not coordinator.last_update_success
    assert coordinator.data is previous
    assert coordinator.thermia.data is cached
    assert not transport.is_open()
    assert "input" in str(coordinator.last_exception)


async def test_conditional_setpoint_transitions_do_not_fail_poll(
    hass, config_entry, modbus
):
    transport, _ = modbus
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    key = "holding_fixed_system_supply_set_point"
    enable = "coil_enable_fixed_system_supply_set_point"
    enabled = False
    coil_reader = transport.read_coils.side_effect
    holding_reader = transport.read_holding_registers.side_effect

    def read_coils(address, length):
        result = coil_reader(address, length)
        offset = REGISTERS[enable][KEY_ADDRESS] - address
        if 0 <= offset < length:
            result[offset] = enabled
        return result

    def read_holding(address, length):
        result = holding_reader(address, length)
        offset = REGISTERS[key][KEY_ADDRESS] - address
        if 0 <= offset < length:
            result[offset] = 4500
        return result

    transport.read_coils.side_effect = read_coils
    transport.read_holding_registers.side_effect = read_holding
    remove = coordinator.async_register({key})
    try:
        for enabled in (False, True, False, True):
            await coordinator.async_refresh()
            assert coordinator.last_update_success
            assert coordinator.data.get(key) == (45 if enabled else None)
            assert not transport.is_open()
    finally:
        remove()
