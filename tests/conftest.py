"""Shared fixtures."""

from __future__ import annotations

import pytest
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.utility_bills.const import DOMAIN


@pytest.fixture
async def entry(recorder_mock, enable_custom_integrations, hass, tmp_path):
    """Set the integration up in a config folder of its own."""
    hass.config.currency = "PLN"
    await hass.config.async_set_time_zone("Europe/Warsaw")
    assert await async_setup_component(hass, "http", {})
    entry = MockConfigEntry(domain=DOMAIN, title="Bills")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entry.runtime_data.folder = tmp_path / "bills"
    return entry
