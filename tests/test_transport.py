"""Exercise the real Thermia library over a mocked Modbus transport."""

import threading
from unittest.mock import Mock
from unittest.mock import patch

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


async def test_real_library_read_and_control(hass, config_entry, modbus):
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
        {"entity_id": climate_id, "temperature": 22.5},
        blocking=True,
    )
    meta = REGISTERS["holding_comfort_wheel_setting"]
    transport.write_single_register.assert_called_once_with(
        meta[KEY_ADDRESS], int(22.5 * meta[KEY_SCALE])
    )
    assert hass.states.get(climate_id).attributes["temperature"] == 22.5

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


async def test_real_library_connection_failure(hass, config_entry, modbus):
    """A refused connection is translated to a retry and closes the client."""
    from homeassistant.config_entries import ConfigEntryState

    transport, _ = modbus
    transport.open.side_effect = None
    transport.open.return_value = False
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY
    transport.close.assert_called()
