"""Dodawanie integracji w interfejsie HA."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class ChoresConfigFlow(ConfigFlow, domain=DOMAIN):
    """Jedno potwierdzenie; resztę ustawia się w panelu."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Potwierdź dodanie."""
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="Obowiązki domowe", data={})
