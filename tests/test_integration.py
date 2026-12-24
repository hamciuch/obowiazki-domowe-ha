"""Testy połączenia z Home Assistant."""

import pytest
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.obowiazki_domowe.const import DOMAIN, EVENT, PANEL_URL
from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect


def state(hass, unique_id):
    """Stan sensora po unikalnym id."""
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)
    return entity_id and hass.states.get(entity_id)


async def test_config_flow(hass):
    """Integrację dodaje się jednym potwierdzeniem i tylko raz."""
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert flow["type"] == "form"
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert done["type"] == "create_entry"
    await hass.async_block_till_done()
    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert again["reason"] == "single_instance_allowed"


async def test_sensors_follow_children(hass, entry, manager, kids, add_chore):
    """Sensory powstają, zmieniają się i znikają razem z dzieckiem."""
    add_chore(emoji="🍽️")
    manager.adjust_points(kids[0], 15, "")
    await hass.async_block_till_done()
    assert state(hass, f"{kids[0]}_points").state == "15"
    assert state(hass, f"{kids[0]}_points").attributes["age"] == 9
    left = state(hass, f"{kids[0]}_chores_left")
    assert left.state == "1"
    assert [item["emoji"] for item in left.attributes["chores"]] == ["🍽️"]
    assert state(hass, f"{entry.entry_id}_pending").state == "0"
    manager.delete_item("children", kids[0])
    await hass.async_block_till_done()
    assert state(hass, f"{kids[0]}_points") is None
    assert state(hass, f"{kids[1]}_points").state == "0"


async def test_midnight(hass, manager, kids, add_chore, freezer):
    """O północy czasu lokalnego dzień jest rozliczany sam."""
    add_chore()
    manager.adjust_points(kids[0], 10, "")
    events = async_capture_events(hass, EVENT)
    freezer.move_to("2026-12-02 23:00:01+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert manager.data["children"][kids[0]]["points"] == 6
    assert [e.data["type"] for e in events] == ["chore_missed"]


async def test_reload(hass, entry, manager, kids):
    """Przeładowanie zachowuje dane i panel."""
    manager.adjust_points(kids[0], 5, "")
    assert PANEL_URL in hass.data["frontend_panels"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data is not manager
    assert entry.runtime_data.data["children"][kids[0]]["points"] == 5
    assert PANEL_URL in hass.data["frontend_panels"]
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert PANEL_URL not in hass.data["frontend_panels"]


async def test_actions(hass, manager, kids, add_chore, hass_read_only_user):
    """Akcje działają po imieniu, ale nie dla zwykłego konta."""
    add_chore()

    async def call(service, context=None, **data):
        await hass.services.async_call(
            DOMAIN, service, {"child": "ala", **data}, blocking=True, context=context
        )

    await call("complete_chore", chore="zmywarka", approve=True)
    await call("add_points", points=-3)
    assert manager.data["log"][-1]["by"] == "Automatyzacja"
    assert manager.data["children"][kids[0]]["points"] == 7
    add_chore(name="Pranie", children=list(kids), shared=True)
    await hass.services.async_call(
        DOMAIN,
        "complete_chore",
        {"child": ["Ala", "Olek"], "chore": "Pranie", "approve": True},
        blocking=True,
    )
    assert manager.data["children"][kids[1]]["points"] == 8
    manager.adjust_points(kids[0], -8, "")
    with pytest.raises(ServiceValidationError):
        await call("pay_money", amount=1)
    with pytest.raises(Unauthorized):
        await call("add_points", Context(user_id=hass_read_only_user.id), points=100)
    assert manager.data["children"][kids[0]]["points"] == 7


async def test_websocket_permissions(
    hass, manager, kids, add_chore, hass_ws_client, hass_read_only_access_token
):
    """Dziecko z własnym kontem widzi i obsługuje tylko siebie."""
    chore = add_chore(children=list(kids), shared=True)
    client = await hass_ws_client(hass, hass_read_only_access_token)

    async def send(command, **data):
        await client.send_json_auto_id({"type": f"{DOMAIN}/{command}", **data})
        while (msg := await client.receive_json())["type"] != "result":
            pass
        return msg

    await send("subscribe")
    shared = (await client.receive_json())["event"]
    assert len(shared["children"]) == 2
    assert "claims" not in shared
    assert "user_id" not in shared["children"][0]

    token = hass.auth.async_validate_access_token(hass_read_only_access_token)
    manager.save_item(
        "children", {"id": kids[0], "name": "Ala", "user_id": token.user.id}
    )
    own = (await client.receive_json())["event"]
    assert [child["name"] for child in own["children"]] == ["Ala"]

    assert own["linked"] is True
    other = await send("claim", child_ids=[kids[1]], chore_id=chore)
    assert other["error"]["code"] == "unauthorized"
    assert own["version"]
    # Stary panel (0.1.0) wysyła jedno dziecko w polu child_id.
    old = await send("claim", child_id=kids[1], chore_id=chore)
    assert old["error"]["code"] == "unauthorized"
    assert (await send("claim", child_id=kids[0], chore_id=chore))["success"]
    assert (await send("unclaim", child_id=kids[0], chore_id=chore))["success"]
    assert (await send("claim", chore_id=chore))["error"]["code"] == "unauthorized"
    assert (await send("claim", child_ids=list(kids), chore_id=chore))["success"]
    log = (await send("history", view="done"))["result"]["rows"]
    assert [(r["child"], r["together"]) for r in log] == [("Ala", ["Ala", "Olek"])]
    other = await send("history", view="all", child_id=kids[1])
    assert other["result"]["rows"] == []
    for command, data in (
        ("adjust_points", {"child_id": kids[0], "points": 100}),
        ("review_chore", {"key": next(iter(manager.data["records"])), "approve": True}),
        (
            "restore",
            {"child_ids": [kids[0]], "chore_id": chore, "period": "2026-12-01"},
        ),
        ("delete_item", {"collection": "children", "item_id": kids[1]}),
        ("save_settings", {"allow_negative": True}),
    ):
        assert (await send(command, **data))["error"]["code"] == "unauthorized"
    assert manager.data["children"][kids[0]]["points"] == 0


async def test_websocket_admin(hass, manager, kids, hass_ws_client):
    """Rodzic zapisuje dane z panelu, a błąd wraca jako czytelny tekst."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": f"{DOMAIN}/save_item",
            "collection": "rewards",
            "item": {"name": "Lody", "kind": "other", "cost": 40},
        }
    )
    assert (await client.receive_json())["result"] in manager.data["rewards"]
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/pay_money", "child_id": kids[0], "amount": 5}
    )
    assert "Kwota" in (await client.receive_json())["error"]["message"]
    await client.send_json_auto_id(
        {"type": f"{DOMAIN}/adjust_points", "child_id": kids[0], "points": 5}
    )
    assert (await client.receive_json())["success"]
    await client.send_json_auto_id({"type": f"{DOMAIN}/history", "view": "all"})
    (row,) = (await client.receive_json())["result"]["rows"]
    assert (row["points"], row["by"]) == (5, "Mock User")


async def test_panel_file(hass, entry, hass_client_no_auth):
    """Plik panelu jest dostępny dla przeglądarki."""
    client = await hass_client_no_auth()
    response = await client.get(f"/{DOMAIN}_static/panel.js")
    assert response.status == 200


async def test_websocket_part_of_day(
    hass, manager, kids, add_chore, hass_ws_client, hass_read_only_access_token
):
    """Po 12:00 dziecko nie zgłosi zadania porannego, a rodzic tak."""
    morning = add_chore(parts=["morning"])
    child = await hass_ws_client(hass, hass_read_only_access_token)
    await child.send_json_auto_id(
        {"type": f"{DOMAIN}/claim", "child_ids": [kids[0]], "chore_id": morning}
    )
    assert "rano, do 12:00" in (await child.receive_json())["error"]["message"]
    parent = await hass_ws_client(hass)
    await parent.send_json_auto_id(
        {"type": f"{DOMAIN}/claim", "child_ids": [kids[0]], "chore_id": morning}
    )
    assert (await parent.receive_json())["success"]
    await parent.send_json_auto_id(
        {"type": f"{DOMAIN}/save_settings", "morning_until": "13:15"}
    )
    assert (await parent.receive_json())["success"]
    assert manager.data["settings"]["morning_until"] == "13:15"


async def test_panel_refreshes_at_part_of_day(hass, manager, freezer):
    """O godzinie granicy rana panel dostaje nowy stan bez czyjegoś kliknięcia."""
    updates = []
    async_dispatcher_connect(hass, f"{DOMAIN}_update", lambda: updates.append(1))
    freezer.move_to("2026-12-02 11:30:00+00:00")  # 12:30, nic się nie zmienia
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert updates == []
    freezer.move_to("2026-12-02 16:00:00+00:00")  # 17:00, początek wieczoru
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert updates
