"""Set up Utility Bills from the interface."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ADMIN_ONLY,
    CONF_AI_TASK_ENTITY,
    CONF_KEEP_FILE,
    DEFAULT_ADMIN_ONLY,
    DEFAULT_KEEP_FILE,
    DOMAIN,
    KEEP_FILE_CHOICES,
)


class BillsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single entry."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for confirmation only."""
        if user_input is not None:
            return self.async_create_entry(title="Bills", data={})
        return self.async_show_form(step_id="user")

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> BillsOptionsFlow:
        """Return the options flow."""
        return BillsOptionsFlow()


class BillsOptionsFlow(OptionsFlow):
    """Change who sees the page and what reads the bills."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ADMIN_ONLY, default=DEFAULT_ADMIN_ONLY
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_KEEP_FILE, default=DEFAULT_KEEP_FILE
                ): selector.SelectSelector(
                    selector.SelectSelectorConfig(
                        options=list(KEEP_FILE_CHOICES), translation_key=CONF_KEEP_FILE
                    )
                ),
                vol.Optional(CONF_AI_TASK_ENTITY): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="ai_task")
                ),
            }
        )
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                schema, self.config_entry.options
            ),
        )
