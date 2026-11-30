"""Registry migration and independent multi-pump behavior."""

from unittest.mock import AsyncMock
from unittest.mock import Mock
from unittest.mock import patch

from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.thermiagenesis import async_migrate_entry
from custom_components.thermiagenesis.const import DOMAIN

from .const import MOCK_CONFIG


@pytest.mark.parametrize(
    ("domain", "key"),
    [
        ("sensor", "heatpump"),
        ("binary_sensor", "dinput_alarm_active_class_a"),
        ("switch", "coil_enable_heat"),
        ("number", "holding_comfort_wheel_setting"),
        ("climate", "heat"),
    ],
)
@pytest.mark.parametrize("disabled_by", [None, er.RegistryEntryDisabler.USER])
async def test_preserve_registry_customizations(
    hass, config_entry, thermia, domain, key, disabled_by
):
    """Migration preserves automation targets, registry IDs and user settings."""
    devices = dr.async_get(hass)
    registry = er.async_get(hass)
    area = ar.async_get(hass).async_create("Utility room")
    device = devices.async_get_or_create(
        config_entry_id=config_entry.entry_id,
        identifiers={(DOMAIN, "Diplomat Inverter Duo")},
        name="Diplomat Inverter Duo",
    )
    devices.async_update_device(
        device.id, area_id=area.id, name_by_user="Our heat pump"
    )
    entity = registry.async_get_or_create(
        domain,
        DOMAIN,
        f"thermiagenesis_{key}",
        config_entry=config_entry,
        device_id=device.id,
    )
    entity_id = f"{domain}.our_heatpump_setting"
    registry.async_update_entity(
        entity.entity_id,
        new_entity_id=entity_id,
        name="Our setting",
        icon="mdi:heat-pump",
        area_id=area.id,
        disabled_by=disabled_by,
    )

    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.version == 2
    assert config_entry.unique_id == "192.0.2.1:502"
    migrated = registry.async_get(entity_id)
    assert migrated.id == entity.id
    assert migrated.unique_id == f"{config_entry.entry_id}_{key}"
    assert migrated.name == "Our setting"
    assert migrated.icon == "mdi:heat-pump"
    assert migrated.area_id == area.id
    assert migrated.disabled_by == disabled_by
    assert migrated.device_id == device.id
    migrated_device = devices.async_get(device.id)
    assert migrated_device.identifiers == {(DOMAIN, config_entry.entry_id)}
    assert migrated_device.area_id == area.id
    assert migrated_device.name_by_user == "Our heat pump"
    assert migrated_device.model == "Diplomat Inverter"
    assert await async_migrate_entry(hass, config_entry)
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(entity_id).id == entity.id
    assert devices.async_get(device.id).identifiers == {(DOMAIN, config_entry.entry_id)}


async def test_migration_collision_is_not_destructive(hass, config_entry):
    """An unexpected target collision leaves the old entry untouched for repair."""
    registry = er.async_get(hass)
    original = registry.async_get_or_create(
        "switch", DOMAIN, "thermiagenesis_coil_enable_heat", config_entry=config_entry
    )
    collision = registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"{config_entry.entry_id}_coil_enable_heat",
        config_entry=config_entry,
    )
    assert not await async_migrate_entry(hass, config_entry)
    assert config_entry.version == 1
    assert (
        registry.async_get(original.entity_id).unique_id
        == "thermiagenesis_coil_enable_heat"
    )
    registry.async_remove(collision.entity_id)
    assert await async_migrate_entry(hass, config_entry)
    assert (
        registry.async_get(original.entity_id).unique_id
        == f"{config_entry.entry_id}_coil_enable_heat"
    )


async def test_partial_and_future_migrations(hass, config_entry):
    """Already migrated identities are left alone; newer entry formats are rejected."""
    registry = er.async_get(hass)
    entity = registry.async_get_or_create(
        "switch",
        DOMAIN,
        f"{config_entry.entry_id}_coil_enable_heat",
        config_entry=config_entry,
    )
    assert await async_migrate_entry(hass, config_entry)
    assert registry.async_get(entity.entity_id).id == entity.id
    hass.config_entries.async_update_entry(config_entry, version=3)
    assert not await async_migrate_entry(hass, config_entry)
    assert config_entry.version == 3


async def test_existing_duplicate_endpoints_migrate(hass, config_entry):
    """Legacy duplicate entries are retained, not deleted or blocked at startup."""
    second = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG)
    second.add_to_hass(hass)
    assert await async_migrate_entry(hass, config_entry)
    assert await async_migrate_entry(hass, second)
    assert config_entry.unique_id == "192.0.2.1:502"
    assert second.version == 2
    assert second.unique_id is None


async def test_two_pumps_are_independent(hass, config_entry, thermia):
    """Pumps have different devices/entities and control only their own client."""
    second = MockConfigEntry(
        domain=DOMAIN, data={**MOCK_CONFIG, "host": "192.0.2.2", "type": "mega"}
    )
    other = Mock(model="Mega", firmware="1.2.3")
    other.data = dict(thermia.data)
    thermia.data["coil_enable_heat"] = True
    other.data["coil_enable_heat"] = True

    async def read(**kwargs):
        return dict(other.data)

    async def write(register, value):
        other.data[register] = value

    other.async_update = AsyncMock(side_effect=read)
    other.async_set = AsyncMock(side_effect=write)
    with patch(
        "custom_components.thermiagenesis.ThermiaGenesis",
        side_effect=lambda host, **kwargs: thermia if host == "192.0.2.1" else other,
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        second.add_to_hass(hass)
        assert await hass.config_entries.async_setup(second.entry_id)
        await hass.async_block_till_done()
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    first_entities = er.async_entries_for_config_entry(registry, config_entry.entry_id)
    second_entities = er.async_entries_for_config_entry(registry, second.entry_id)
    assert {entity.entity_id for entity in first_entities}.isdisjoint(
        entity.entity_id for entity in second_entities
    )
    first_device = dr.async_entries_for_config_entry(devices, config_entry.entry_id)[0]
    second_device = dr.async_entries_for_config_entry(devices, second.entry_id)[0]
    assert first_device.id != second_device.id
    assert first_device.model == "Diplomat Inverter"
    assert second_device.model == "Mega"
    first_switch = registry.async_get_entity_id(
        "switch", DOMAIN, f"{config_entry.entry_id}_coil_enable_heat"
    )
    second_switch = registry.async_get_entity_id(
        "switch", DOMAIN, f"{second.entry_id}_coil_enable_heat"
    )
    await hass.services.async_call(
        "switch", "turn_off", {"entity_id": second_switch}, blocking=True
    )
    other.async_set.assert_awaited_once_with(register="coil_enable_heat", value=False)
    thermia.async_set.assert_not_awaited()
    assert hass.states.get(first_switch).state == "on"
    assert hass.states.get(second_switch).state == "off"
    assert await hass.config_entries.async_unload(second.entry_id)
    assert hass.states.get(first_switch).state == "on"
