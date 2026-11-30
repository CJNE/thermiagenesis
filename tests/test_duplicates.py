"""Reject duplicate endpoints without connecting to the configured pump."""

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.thermiagenesis.const import DOMAIN
from custom_components.thermiagenesis.migration import connection_unique_id

from .const import MOCK_CONFIG


@pytest.mark.parametrize("migrated", [False, True])
@pytest.mark.parametrize(
    ("configured", "submitted"),
    [
        ("192.0.2.1", "192.0.2.1"),
        ("PUMP.local", "pump.LOCAL."),
        ("2001:0db8::1", "2001:db8::1"),
    ],
)
async def test_duplicate_endpoint(hass, thermia, migrated, configured, submitted):
    """Legacy entries and different spellings of an endpoint are recognized."""
    data = {**MOCK_CONFIG, "host": configured}
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=data,
        version=2 if migrated else 1,
        unique_id=connection_unique_id(data) if migrated else None,
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**MOCK_CONFIG, "host": submitted, "type": "mega"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    thermia.async_update.assert_not_awaited()


async def test_different_port_is_distinct(hass, thermia):
    """Two endpoints on one host can still be configured."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data=MOCK_CONFIG,
        unique_id=connection_unique_id(MOCK_CONFIG),
        version=2,
    )
    entry.add_to_hass(hass)
    from unittest.mock import AsyncMock
    from unittest.mock import patch

    with patch(
        "custom_components.thermiagenesis.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**MOCK_CONFIG, "port": 503}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "192.0.2.1:503"
