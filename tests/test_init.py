"""Test entry setup, register selection and unloading."""

from unittest.mock import AsyncMock
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.helpers import entity_registry as er
import pytest

from custom_components.thermiagenesis.const import DOMAIN


@pytest.mark.parametrize("kind", ["inverter", "mega"])
async def test_setup_and_unload(hass, config_entry, thermia, kind):
    """All six platforms load and an entry can unload and reload."""
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, "type": kind}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    assert coordinator.last_update_success
    registry = er.async_get(hass)
    entities = er.async_entries_for_config_entry(registry, config_entry.entry_id)
    assert {entity.domain for entity in entities} == {
        "sensor",
        "binary_sensor",
        "climate",
        "switch",
        "number",
        "select",
    }
    # Only enabled entities register their dependencies.
    assert coordinator.attributes
    assert len(coordinator.attributes) < len(thermia.data)
    await coordinator.async_request_refresh()
    assert set(thermia.async_update.call_args.kwargs["only_registers"]) == set(
        coordinator.registers
    )

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.entry_id not in hass.data[DOMAIN]
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_connection_failure(hass, config_entry, thermia):
    """An initial transport failure schedules a retry."""
    thermia.async_update.side_effect = ConnectionError("offline")
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_failure_keeps_coordinator(hass, config_entry, thermia):
    """A platform that cannot unload must not lose its coordinator."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    with patch.object(
        hass.config_entries,
        "async_unload_platforms",
        new=AsyncMock(return_value=False),
    ):
        from custom_components.thermiagenesis import async_unload_entry

        assert not await async_unload_entry(hass, config_entry)
    assert config_entry.entry_id in hass.data[DOMAIN]
