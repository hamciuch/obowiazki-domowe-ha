"""Testy zasad przyznawania punktów i nagród."""

import pytest

from custom_components.obowiazki_domowe.manager import ChoresError, ChoresManager


def status(manager, child_id):
    """Statusy dzisiejszych zadań."""
    return [item["status"] for item in manager.today_items(child_id)]


def claim_key(manager):
    """Klucz jedynego oczekującego zgłoszenia."""
    (key,) = [k for k, r in manager.data["records"].items() if r["status"] == "pending"]
    return key


def next_day(manager, freezer, day):
    """Przejdź do południa podanego dnia grudnia."""
    freezer.move_to(f"2026-12-{day:02} 11:00:00+00:00")
    manager.rollover()


async def test_points_only_after_approval(manager, kids, add_chore):
    """Zgłoszenie samo nie daje punktów."""
    chore = add_chore()
    child = manager.data["children"][kids[0]]
    manager.claim(kids[0], chore)
    assert child["points"] == 0
    with pytest.raises(ChoresError):
        manager.claim(kids[0], chore)
    key = claim_key(manager)
    manager.review_chore(key, True)
    assert child["points"] == 10
    with pytest.raises(ChoresError):
        manager.review_chore(key, True)
    assert child["points"] == 10


async def test_rejected_chore_can_be_repeated(manager, kids, add_chore):
    """Odrzucone tego samego dnia wraca na listę."""
    chore = add_chore()
    manager.claim(kids[0], chore)
    manager.review_chore(claim_key(manager), False)
    assert status(manager, kids[0]) == ["todo"]


async def test_rejected_after_deadline_costs_points(manager, kids, add_chore, freezer):
    """Odrzucone po terminie liczy się jako niewykonane."""
    manager.adjust_points(kids[0], 20, "")
    manager.claim(kids[0], add_chore())
    next_day(manager, freezer, 3)
    assert manager.data["children"][kids[0]]["points"] == 20
    manager.review_chore(claim_key(manager), False)
    assert manager.data["children"][kids[0]]["points"] == 16


async def test_penalty_and_negative_balance(manager, kids, add_chore, freezer):
    """Kara nie schodzi poniżej zera, chyba że na to pozwolono."""
    add_chore()
    child = manager.data["children"][kids[0]]
    manager.adjust_points(kids[0], 3, "")
    next_day(manager, freezer, 3)
    assert child["points"] == 0
    assert status(manager, kids[0]) == ["todo"]
    manager.save_settings(True)
    next_day(manager, freezer, 4)
    assert child["points"] == -4
    manager.rollover()
    assert child["points"] == -4


async def test_days_offline_are_skipped(manager, kids, add_chore, freezer):
    """Po kilku dniach bez HA kara jest tylko za ostatni dzień działania."""
    add_chore()
    manager.adjust_points(kids[0], 100, "")
    next_day(manager, freezer, 9)
    assert manager.data["children"][kids[0]]["points"] == 96


async def test_weekly(manager, kids, add_chore, freezer):
    """Zadanie tygodniowe pojawia się i karze tylko w swoje dni."""
    add_chore(schedule="weekly", weekdays=[3])
    manager.adjust_points(kids[0], 100, "")
    assert status(manager, kids[0]) == []
    next_day(manager, freezer, 3)
    assert status(manager, kids[0]) == ["todo"]
    assert manager.data["children"][kids[0]]["points"] == 100
    next_day(manager, freezer, 4)
    assert status(manager, kids[0]) == []
    assert manager.data["children"][kids[0]]["points"] == 96


async def test_once_without_due_date(manager, kids, add_chore, freezer):
    """Zadanie jednorazowe bez terminu nie karze i po wykonaniu znika."""
    chore = add_chore(schedule="once")
    manager.adjust_points(kids[0], 100, "")
    next_day(manager, freezer, 3)
    assert manager.data["children"][kids[0]]["points"] == 100
    manager.claim(kids[0], chore, approve=True)
    assert status(manager, kids[0]) == ["approved"]
    next_day(manager, freezer, 4)
    assert status(manager, kids[0]) == []


async def test_once_with_due_date(manager, kids, add_chore, freezer):
    """Kara jest naliczana raz, po terminie."""
    add_chore(schedule="once", due_date="2026-12-03")
    manager.adjust_points(kids[0], 100, "")
    next_day(manager, freezer, 3)
    assert manager.data["children"][kids[0]]["points"] == 100
    next_day(manager, freezer, 4)
    assert manager.data["children"][kids[0]]["points"] == 96
    next_day(manager, freezer, 5)
    assert manager.data["children"][kids[0]]["points"] == 96


async def test_shared_chore(manager, kids, add_chore, freezer):
    """Wspólne zadanie wykonuje jedno dziecko, a drugie nie traci punktów."""
    chore = add_chore(children=list(kids), shared=True)
    for kid in kids:
        manager.adjust_points(kid, 50, "")
    manager.claim(kids[0], chore)
    assert status(manager, kids[1]) == ["taken"]
    with pytest.raises(ChoresError):
        manager.claim(kids[1], chore)
    next_day(manager, freezer, 3)
    assert [manager.data["children"][k]["points"] for k in kids] == [50, 50]
    next_day(manager, freezer, 4)
    assert [manager.data["children"][k]["points"] for k in kids] == [46, 46]


async def test_rewards(manager, kids):
    """Punkty są rezerwowane, oddawane po odmowie i zamieniane na nagrodę."""
    child = manager.data["children"][kids[0]]
    money = manager.save_item(
        "rewards", {"name": "5 zł", "kind": "money", "cost": 30, "amount": 5}
    )
    screen = manager.save_item(
        "rewards", {"name": "Gra", "kind": "screen_time", "cost": 20, "amount": 30}
    )
    with pytest.raises(ChoresError):
        manager.redeem(kids[0], money)
    manager.adjust_points(kids[0], 50, "")
    manager.redeem(kids[0], money)
    assert child["points"] == 20
    manager.review_reward(next(iter(manager.data["redemptions"])), False)
    assert (child["points"], child["money"]) == (50, 0)
    for reward in (money, screen):
        manager.redeem(kids[0], reward)
        manager.review_reward(next(iter(manager.data["redemptions"])), True)
    assert (child["points"], child["money"], child["screen_minutes"]) == (0, 5, 30)

    with pytest.raises(ChoresError):
        manager.pay_money(kids[0], 5.01)
    manager.pay_money(kids[0], 2.5)
    manager.use_screen_time(kids[0], 10)
    assert (child["money"], child["screen_minutes"]) == (2.5, 20)


async def test_edit_keeps_balance_and_delete_cleans_up(manager, kids, add_chore):
    """Edycja nie rusza punktów, a usunięcie dziecka sprząta powiązania."""
    chore = add_chore(children=list(kids))
    manager.adjust_points(kids[0], 7, "")
    manager.save_item("children", {"id": kids[0], "name": "Alicja", "age": 10})
    assert manager.data["children"][kids[0]]["points"] == 7
    manager.claim(kids[0], chore)
    manager.delete_item("children", kids[0])
    assert manager.data["chores"][chore]["children"] == [kids[1]]
    assert manager.data["records"] == {}
    assert manager.data["log"] == []


@pytest.mark.parametrize(
    "changes",
    [
        {"name": " "},
        {"children": []},
        {"children": ["obce-id"]},
        {"schedule": "weekly"},
        {"points": -1},
        {"due_date": "jutro"},
    ],
)
async def test_invalid_chore(add_chore, changes):
    """Błędne dane nie są zapisywane."""
    with pytest.raises(ChoresError):
        add_chore(**changes)


async def test_data_survives_restart(hass, manager, kids, add_chore):
    """Po ponownym wczytaniu dane są takie same."""
    add_chore()
    manager.adjust_points(kids[0], 12, "")
    await manager.async_save()
    loaded = ChoresManager(hass)
    await loaded.async_load()
    assert loaded.data == manager.data
