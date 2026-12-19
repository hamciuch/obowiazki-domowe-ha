"""Akcje do użycia w automatyzacjach (tylko dla administratorów)."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

from .const import DOMAIN
from .manager import PARTS, ChoresError, ChoresManager


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Zarejestruj akcje."""

    def loaded() -> ChoresManager:
        manager: ChoresManager | None = hass.data.get(DOMAIN)
        if manager is None:
            raise ChoresError("Integracja jest wyłączona.")
        return manager

    def resolve(call: ServiceCall) -> tuple[ChoresManager, str]:
        manager = loaded()
        return manager, manager.find("children", call.data["child"])

    async def actor(call: ServiceCall) -> str:
        user_id = call.context.user_id
        user = await hass.auth.async_get_user(user_id) if user_id else None
        return (user and user.name) or "Automatyzacja"

    async def add_points(call: ServiceCall) -> None:
        name = await actor(call)
        manager, child_id = resolve(call)
        with manager.acting(name):
            manager.adjust_points(child_id, call.data["points"], call.data["reason"])

    async def complete_chore(call: ServiceCall) -> None:
        name = await actor(call)
        manager = loaded()
        child_ids = [manager.find("children", child) for child in call.data["child"]]
        chore_id = manager.find("chores", call.data["chore"])
        with manager.acting(name):
            manager.claim(
                child_ids,
                chore_id,
                approve=call.data["approve"],
                anytime=True,
                part=call.data.get("part"),
            )

    async def pay_money(call: ServiceCall) -> None:
        name = await actor(call)
        manager, child_id = resolve(call)
        with manager.acting(name):
            manager.pay_money(child_id, call.data["amount"])

    async def use_screen_time(call: ServiceCall) -> None:
        name = await actor(call)
        manager, child_id = resolve(call)
        with manager.acting(name):
            manager.use_screen_time(child_id, call.data["minutes"])

    child = {vol.Required("child"): cv.string}
    for handler, schema in (
        (
            add_points,
            {
                vol.Required("points"): vol.All(
                    vol.Coerce(int), vol.Range(min=-100000, max=100000)
                ),
                vol.Optional("reason", default=""): cv.string,
            },
        ),
        (
            complete_chore,
            {
                vol.Required("child"): vol.All(cv.ensure_list, [cv.string]),
                vol.Required("chore"): cv.string,
                vol.Optional("approve", default=False): cv.boolean,
                vol.Optional("part"): vol.In(PARTS),
            },
        ),
        (pay_money, {vol.Required("amount"): vol.Coerce(float)}),
        (use_screen_time, {vol.Required("minutes"): vol.Coerce(int)}),
    ):
        async_register_admin_service(
            hass, DOMAIN, handler.__name__, handler, vol.Schema({**child, **schema})
        )
