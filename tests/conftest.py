"""Fixtures with no connection to a real heat pump."""

from unittest.mock import AsyncMock
from unittest.mock import Mock
from unittest.mock import patch

import pytest
from pytest_homeassistant.common import MockConfigEntry
from pythermiagenesis.const import REGISTERS

from custom_components.thermiagenesis.const import ATTR_STATUS
from custom_components.thermiagenesis.const import DOMAIN

from .const import MOCK_CONFIG

pytest_plugins = "pytest_homeassistant"


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Allow loading the integration under test."""


@pytest.fixture
def config_entry(hass):
    """A configured inverter."""
    entry = MockConfigEntry(domain=DOMAIN, data=MOCK_CONFIG)
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
def thermia():
    """Mock the library boundary for both setup and config validation."""
    client = Mock()
    client.data = dict.fromkeys(REGISTERS, 0)
    client.data[ATTR_STATUS] = "Heat"
    client.model = "Diplomat Inverter"
    client.firmware = "1.2.3"

    async def read(only_registers):
        return {key: client.data[key] for key in only_registers if key in client.data}

    client.async_update = AsyncMock(side_effect=read)

    async def write(register, value):
        client.data[register] = value

    client.async_set = AsyncMock(side_effect=write)
    with (
        patch("custom_components.thermiagenesis.ThermiaGenesis", return_value=client),
        patch(
            "custom_components.thermiagenesis.config_flow.ThermiaGenesis",
            return_value=client,
        ),
    ):
        yield client
