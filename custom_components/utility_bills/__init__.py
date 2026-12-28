"""Home Bills: upload household bills, read them, and follow cost and usage."""

from __future__ import annotations

from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.typing import ConfigType

from . import api
from .const import (
    CONF_ADMIN_ONLY,
    DEFAULT_ADMIN_ONLY,
    DOMAIN,
    SIGNAL_UPDATED,
    VERSION,
)
from .manager import BillManager, BillsConfigEntry

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]
PANEL_PATH = "utility-bills"
STATIC_URL = f"/{DOMAIN}_static/{VERSION}"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what lasts as long as Home Assistant runs."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), True)]
    )
    api.async_register(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BillsConfigEntry) -> bool:
    """Load the bills and show the page."""
    manager = BillManager(hass, entry)
    await manager.async_load()
    entry.runtime_data = manager

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_PATH,
        webcomponent_name="utility-bills-panel",
        sidebar_title="Rachunki" if hass.config.language == "pl" else "Bills",
        sidebar_icon="mdi:receipt-text-outline",
        module_url=f"{STATIC_URL}/panel.js",
        require_admin=entry.options.get(CONF_ADMIN_ONLY, DEFAULT_ADMIN_ONLY),
        config={"static_url": STATIC_URL},
    )
    entry.async_on_unload(lambda: frontend.async_remove_panel(hass, PANEL_PATH))
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))

    @callback
    def _refresh_open_pages() -> None:
        # They stay open during a reload, and need the bills and options of now.
        if entry.state is ConfigEntryState.LOADED:
            async_dispatcher_send(hass, SIGNAL_UPDATED)

    entry.async_on_unload(entry.async_on_state_change(_refresh_open_pages))

    await manager.async_restore_statistics()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BillsConfigEntry) -> bool:
    """Unload. Bills and files stay on disk, also after removal."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_changed(hass: HomeAssistant, entry: BillsConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
