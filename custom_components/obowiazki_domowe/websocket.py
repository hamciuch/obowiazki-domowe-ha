"""Komunikacja panelu z integracją."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.components.websocket_api import ActiveConnection
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from .const import DOMAIN, SIGNAL_UPDATE
from .manager import LOG_LIMIT, PARTS, SCHEMAS, ChoresError, ChoresManager

type Handler = Callable[[ChoresManager, dict[str, Any]], Any]


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    """Zarejestruj polecenia panelu."""
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_history)

    def command(name: str, schema: dict, handler: Handler, *, admin: bool) -> None:
        @callback
        def handle(
            hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
        ) -> None:
            manager: ChoresManager | None = hass.data.get(DOMAIN)
            if manager is None:
                connection.send_error(
                    msg["id"], "not_loaded", "Integracja jest wyłączona."
                )
                return
            # Przy wspólnej pracy wystarczy, że jest wśród nich to dziecko.
            involved = msg.get("child_ids") or [msg.get("child_id")]
            if not admin and not set(involved) & set(
                manager.visible_children(connection.user)
            ):
                connection.send_error(
                    msg["id"], "unauthorized", "To konto nie obsługuje tego dziecka."
                )
                return
            try:
                with manager.acting(connection.user.name):
                    result = handler(
                        manager, {**msg, "is_admin": connection.user.is_admin}
                    )
            except ChoresError as err:
                connection.send_error(msg["id"], "invalid", str(err))
                return
            connection.send_result(msg["id"], result)

        full = {vol.Required("type"): f"{DOMAIN}/{name}", **schema}
        websocket_api.async_register_command(
            hass,
            websocket_api.websocket_command(full)(
                websocket_api.require_admin(handle) if admin else handle
            ),
        )

    child = {vol.Required("child_id"): str}
    chore = {**child, vol.Required("chore_id"): str}
    review = {vol.Required("key"): str, vol.Required("approve"): bool}
    collection = {vol.Required("collection"): vol.In(list(SCHEMAS))}

    # Dla dzieci i wspólnego tabletu.
    command(
        "claim",
        {
            vol.Optional("child_ids"): vol.All([str], vol.Length(min=1)),
            # Panel z wersji 0.1.0, który został otwarty w trakcie aktualizacji.
            vol.Optional("child_id"): str,
            vol.Required("chore_id"): str,
            vol.Optional("part"): vol.In(PARTS),
        },
        lambda m, x: m.claim(
            x.get("child_ids") or [x.get("child_id")],
            x["chore_id"],
            anytime=x["is_admin"],
            part=x.get("part"),
        ),
        admin=False,
    )
    command(
        "unclaim",
        {**chore, vol.Optional("part"): vol.In(PARTS)},
        lambda m, x: m.unclaim(x["child_id"], x["chore_id"], x.get("part")),
        admin=False,
    )
    command(
        "redeem",
        {**child, vol.Required("reward_id"): str},
        lambda m, x: m.redeem(x["child_id"], x["reward_id"]),
        admin=False,
    )

    # Tylko dla rodziców, czyli administratorów HA.
    command(
        "review_chore",
        review,
        lambda m, x: m.review_chore(x["key"], x["approve"]),
        admin=True,
    )
    command(
        "restore",
        {
            vol.Required("child_ids"): vol.All([str], vol.Length(min=1)),
            vol.Required("chore_id"): str,
            vol.Required("period"): str,
        },
        lambda m, x: m.restore(x["child_ids"], x["chore_id"], x["period"]),
        admin=True,
    )
    command(
        "review_reward",
        review,
        lambda m, x: m.review_reward(x["key"], x["approve"]),
        admin=True,
    )
    command(
        "adjust_points",
        {
            **child,
            vol.Required("points"): vol.All(int, vol.Range(min=-100000, max=100000)),
            vol.Optional("reason", default=""): vol.All(str, vol.Length(max=80)),
        },
        lambda m, x: m.adjust_points(x["child_id"], x["points"], x["reason"]),
        admin=True,
    )
    command(
        "pay_money",
        {**child, vol.Required("amount"): vol.Coerce(float)},
        lambda m, x: m.pay_money(x["child_id"], x["amount"]),
        admin=True,
    )
    command(
        "use_screen_time",
        {**child, vol.Required("minutes"): int},
        lambda m, x: m.use_screen_time(x["child_id"], x["minutes"]),
        admin=True,
    )
    command(
        "save_item",
        {**collection, vol.Required("item"): dict},
        lambda m, x: m.save_item(x["collection"], x["item"]),
        admin=True,
    )
    command(
        "delete_item",
        {**collection, vol.Required("item_id"): str},
        lambda m, x: m.delete_item(x["collection"], x["item_id"]),
        admin=True,
    )
    command(
        "save_settings",
        {
            vol.Optional("allow_negative"): bool,
            vol.Optional("morning_until"): str,
            vol.Optional("evening_from"): str,
        },
        lambda m, x: m.save_settings(
            **{
                key: x[key]
                for key in ("allow_negative", "morning_until", "evening_from")
                if key in x
            }
        ),
        admin=True,
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{DOMAIN}/history",
        vol.Required("view"): vol.In(["done", "missed", "all"]),
        vol.Optional("child_id", default=None): vol.Any(None, str),
        vol.Optional("limit", default=50): vol.All(int, vol.Range(1, 2 * LOG_LIMIT)),
    }
)
@callback
def ws_history(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """Zwróć dziennik dzieci widocznych dla tego konta."""
    manager: ChoresManager | None = hass.data.get(DOMAIN)
    if manager is None:
        connection.send_error(msg["id"], "not_loaded", "Integracja jest wyłączona.")
        return
    connection.send_result(
        msg["id"],
        manager.history(connection.user, msg["view"], msg["child_id"], msg["limit"]),
    )


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: ActiveConnection, msg: dict[str, Any]
) -> None:
    """Wysyłaj stan panelu po każdej zmianie."""

    @callback
    def send() -> None:
        # Menedżer jest pobierany za każdym razem, bo przeładowanie go wymienia.
        if manager := hass.data.get(DOMAIN):
            connection.send_message(
                websocket_api.event_message(
                    msg["id"], manager.snapshot(connection.user)
                )
            )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATE, send
    )
    connection.send_result(msg["id"])
    send()
