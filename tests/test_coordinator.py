"""Regression tests for refresh, readback, availability and serialized I/O."""

import asyncio
import threading
from unittest.mock import AsyncMock
from unittest.mock import patch

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_component import async_update_entity
import pytest
from pythermiagenesis import ThermiaConnectionError

from custom_components.thermiagenesis import ThermiaGenesisDataUpdateCoordinator
from custom_components.thermiagenesis.const import DOMAIN


@pytest.mark.parametrize(
    "error", [ThermiaConnectionError("offline"), OSError("offline")]
)
async def test_library_connection_failure(hass, config_entry, thermia, error):
    """The library's own connection exception schedules a setup retry."""
    thermia.async_update.side_effect = error
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    thermia._client.close.assert_called()


@pytest.mark.parametrize("failure", ["write", "readback", "empty", "missing"])
async def test_write_failure(hass, config_entry, thermia, failure):
    """Failed writes/readback reach the caller, without retrying the write."""
    coordinator = ThermiaGenesisDataUpdateCoordinator(hass, config_entry)
    await coordinator.async_refresh()
    if failure == "write":
        thermia.async_set.side_effect = ThermiaConnectionError("offline")
    elif failure == "readback":
        thermia.async_update.side_effect = ThermiaConnectionError("offline")
    elif failure == "empty":
        thermia.async_update.side_effect = lambda **kwargs: {}
    else:
        thermia.async_update.side_effect = lambda **kwargs: {"other": 1}
    with pytest.raises(HomeAssistantError):
        await coordinator.async_write({"coil_enable_heat": True})
    thermia.async_set.assert_awaited_once()
    assert not coordinator.last_update_success


async def test_availability_and_recovery(hass, config_entry, thermia):
    """Numbers, switches and climates become unavailable together, then recover."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    number = registry.async_get_entity_id(
        "number", DOMAIN, f"{config_entry.entry_id}_holding_comfort_wheel_setting"
    )
    registry.async_update_entity(number, disabled_by=None)
    await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    ids = [
        entity.entity_id
        for entity in er.async_entries_for_config_entry(registry, config_entry.entry_id)
        if entity.disabled_by is None
    ]
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    read = thermia.async_update.side_effect
    thermia.async_update.side_effect = ThermiaConnectionError("offline")
    await coordinator.async_refresh()
    assert all(hass.states.get(entity_id).state == "unavailable" for entity_id in ids)
    thermia.async_update.side_effect = read
    await coordinator.async_refresh()
    assert all(hass.states.get(entity_id).state != "unavailable" for entity_id in ids)


@pytest.mark.parametrize(
    ("domain", "key"), [("switch", "coil_enable_heat"), ("climate", "heat")]
)
async def test_forced_refresh(hass, config_entry, thermia, domain, key):
    """The update_entity action uses the coordinator without AttributeError."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    entity_id = er.async_get(hass).async_get_entity_id(
        domain, DOMAIN, f"{config_entry.entry_id}_{key}"
    )
    with patch.object(coordinator, "async_request_refresh", new=AsyncMock()) as refresh:
        await async_update_entity(hass, entity_id)
        refresh.assert_awaited_once()


async def test_serialized_executor_io(hass, config_entry, thermia):
    """Concurrent read/write requests never overlap and do not run on HA's thread."""
    coordinator = ThermiaGenesisDataUpdateCoordinator(hass, config_entry)
    main_thread = threading.get_ident()
    active = 0
    peak = 0
    threads = []

    async def read(**kwargs):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        threads.append(threading.get_ident())
        await asyncio.sleep(0.01)
        active -= 1
        return dict(thermia.data)

    thermia.async_update.side_effect = read
    await asyncio.gather(
        coordinator.async_refresh(),
        coordinator.async_write({"coil_enable_heat": True}),
        coordinator.async_refresh(),
    )
    assert peak == 1
    assert threads and all(thread != main_thread for thread in threads)


@pytest.mark.parametrize("cancellations", [1, 3])
@pytest.mark.parametrize("write_fails", [False, True])
async def test_cancelled_io_keeps_lock(
    hass, config_entry, thermia, cancellations, write_fails
):
    """Cancellation cannot release the connection while its thread still uses it."""
    coordinator = ThermiaGenesisDataUpdateCoordinator(hass, config_entry)
    started = asyncio.Event()
    release = threading.Event()
    loop = asyncio.get_running_loop()

    async def write(**kwargs):
        loop.call_soon_threadsafe(started.set)
        assert release.wait(5)
        if write_fails:
            raise ThermiaConnectionError("offline during cancellation")

    thermia.async_set.side_effect = write
    task = asyncio.create_task(coordinator.async_write({"coil_enable_heat": True}))
    try:
        await started.wait()
        for _ in range(cancellations):
            task.cancel()
            await asyncio.sleep(0)
            assert coordinator._lock.locked()
            assert not task.done()
    finally:
        release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not coordinator._lock.locked()
    thermia._client.close.assert_called()


async def test_unload_removes_subscriptions(hass, config_entry, thermia):
    """Unloaded entities no longer keep registers subscribed."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    assert coordinator.attributes
    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert not coordinator.attributes
