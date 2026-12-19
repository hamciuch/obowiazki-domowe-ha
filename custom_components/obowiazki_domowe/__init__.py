"""Integracja Obowiązki domowe."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from homeassistant.components import frontend, panel_custom
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import DOMAIN, PANEL_URL, SIGNAL_UPDATE, STATIC_URL
from .manager import ChoresManager
from .services import async_register_services
from .websocket import async_register_websocket

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = [Platform.SENSOR]

type ChoresConfigEntry = ConfigEntry[ChoresManager]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Zarejestruj to, co nie zależy od wpisu konfiguracji."""
    await hass.http.async_register_static_paths(
        [StaticPathConfig(STATIC_URL, str(Path(__file__).parent / "frontend"), False)]
    )
    async_register_websocket(hass)
    async_register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ChoresConfigEntry) -> bool:
    """Uruchom integrację."""
    integration = await async_get_integration(hass, DOMAIN)
    manager = ChoresManager(hass)
    manager.version = str(integration.version)
    await manager.async_load()
    entry.runtime_data = manager
    hass.data[DOMAIN] = manager

    @callback
    def midnight(_now: datetime) -> None:
        manager.rollover()

    @callback
    def part_of_day(now: datetime) -> None:
        # O granicy rana i wieczoru zmienia się, które zadania można zgłosić.
        settings = manager.data["settings"]
        if now.strftime("%H:%M") in (
            settings["morning_until"],
            settings["evening_from"],
        ):
            async_dispatcher_send(hass, SIGNAL_UPDATE)

    entry.async_on_unload(
        async_track_time_change(hass, midnight, hour=0, minute=0, second=0)
    )
    entry.async_on_unload(async_track_time_change(hass, part_of_day, second=0))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="obowiazki-domowe-panel",
        module_url=f"{STATIC_URL}/panel.js?v={integration.version}",
        sidebar_title="Obowiązki",
        sidebar_icon="mdi:broom",
        require_admin=False,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ChoresConfigEntry) -> bool:
    """Wyłącz integrację."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_save()
    hass.data.pop(DOMAIN)
    frontend.async_remove_panel(hass, PANEL_URL)
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ChoresConfigEntry) -> None:
    """Usuń dane razem z integracją."""
    await ChoresManager(hass).async_remove()
