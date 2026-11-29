"""Preserve registries when replacing the legacy global identities."""

from ipaddress import ip_address
import logging

from homeassistant.const import CONF_HOST
from homeassistant.const import CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN

LEGACY_MODEL = "Diplomat Inverter Duo"
_LOGGER = logging.getLogger(__name__)


def connection_unique_id(data):
    """Identify an endpoint, not the selected register map."""
    host = data[CONF_HOST].strip().rstrip(".").lower()
    try:
        host = str(ip_address(host))
    except ValueError:
        pass
    return f"{host}:{data[CONF_PORT]}"


def entity_unique_id(entry_id, key):
    """Keep each config entry's entities independent of other pumps."""
    return f"{entry_id}_{key}"


async def async_migrate_entry(hass, entry):
    """Upgrade registry identifiers without changing entity or device IDs."""
    if entry.version > 2:
        return False
    if entry.version == 1:
        registry = er.async_get(hass)
        updates = {}
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if not entity.unique_id.startswith(f"{DOMAIN}_"):
                continue
            new_id = entity_unique_id(
                entry.entry_id, entity.unique_id.removeprefix(f"{DOMAIN}_")
            )
            existing = registry.async_get_entity_id(entity.domain, DOMAIN, new_id)
            if existing is not None and existing != entity.entity_id:
                _LOGGER.error(
                    "Cannot migrate %s: target identity is already registered",
                    entity.entity_id,
                )
                return False
            updates[entity.entity_id] = {"new_unique_id": new_id}

        @callback
        def migrate_entity(entity):
            return updates.get(entity.entity_id)

        await er.async_migrate_entries(hass, entry.entry_id, migrate_entity)
        devices = dr.async_get(hass)
        # Current HA stores devices per config entry, including devices that
        # older HA versions restored from a shared legacy device.
        for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
            if (DOMAIN, LEGACY_MODEL) in device.identifiers:
                devices.async_update_device(
                    device.id,
                    new_identifiers=(device.identifiers - {(DOMAIN, LEGACY_MODEL)})
                    | {(DOMAIN, entry.entry_id)},
                )

        uid = connection_unique_id(entry.data)
        # Older versions allowed duplicate endpoints. Do not discard an entry
        # or prevent startup just because another entry already has this UID.
        unique_id = entry.unique_id
        if not any(
            other.entry_id != entry.entry_id and other.unique_id == uid
            for other in hass.config_entries.async_entries(DOMAIN)
        ):
            unique_id = uid
        hass.config_entries.async_update_entry(entry, version=2, unique_id=unique_id)
    return True
