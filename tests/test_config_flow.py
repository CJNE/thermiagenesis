"""Test the actual host/port/model configuration flow."""

from unittest.mock import AsyncMock
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pythermiagenesis import ThermiaConnectionError

from custom_components.thermiagenesis.const import DOMAIN

from .const import MOCK_CONFIG


async def test_user_flow(hass, thermia):
    """A reachable pump creates an entry with its connection settings."""
    with patch(
        "custom_components.thermiagenesis.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], MOCK_CONFIG
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["title"] == "192.0.2.1:502"
        assert result["data"] == MOCK_CONFIG
        assert result["result"].unique_id == "192.0.2.1:502"
        assert result["result"].version == 2


@pytest.mark.parametrize(
    ("error", "errors"),
    [
        (ThermiaConnectionError("offline"), {"base": "connection_error"}),
        (ValueError("bad host"), {"host": "wrong_host"}),
        (RuntimeError("unexpected"), {"base": "connection_error"}),
    ],
)
async def test_connection_errors(hass, thermia, error, errors):
    """Failed validation keeps the form open and preserves user input."""
    thermia.async_update.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], MOCK_CONFIG
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == errors
