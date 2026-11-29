"""A missing room sensor must not appear as a 200°C measurement."""

from homeassistant.helpers import entity_registry as er

from custom_components.thermiagenesis.const import DOMAIN


async def test_room_sensor_connect_disconnect(hass, config_entry, thermia):
    """Missing readings affect only the measurement, not heating or its setpoint."""
    key = "input_room_temperature_sensor"
    thermia.data[key] = 200
    thermia.data["holding_comfort_wheel_setting"] = 20
    thermia.data["coil_enable_heat"] = True
    # Exercise normalization without mutating the library's own raw data.
    thermia.async_update.side_effect = lambda **kwargs: thermia.data
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    sensor_id = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    climate_id = registry.async_get_entity_id(
        "climate", DOMAIN, f"{config_entry.entry_id}_heat"
    )
    registry.async_update_entity(sensor_id, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]

    for raw, expected in [(200, None), (21.5, 21.5), (200, None)]:
        thermia.data[key] = raw
        await coordinator.async_refresh()
        climate = hass.states.get(climate_id)
        assert climate.state == "auto"
        assert climate.attributes["current_temperature"] == expected
        assert climate.attributes["temperature"] == 20
        assert hass.states.get(sensor_id).state == (
            "unknown" if expected is None else str(expected)
        )
        assert thermia.data[key] == raw

    thermia.async_set.assert_not_awaited()
