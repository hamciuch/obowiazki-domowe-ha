"""Testy zasad przyznawania punktów i nagród."""

import pytest

from custom_components.obowiazki_domowe.const import DOMAIN
from custom_components.obowiazki_domowe.manager import (
    ChoresError,
    ChoresManager,
    together_points,
)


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
    manager.claim([kids[0]], chore)
    assert child["points"] == 0
    with pytest.raises(ChoresError):
        manager.claim([kids[0]], chore)
    key = claim_key(manager)
    manager.review_chore(key, True)
    assert child["points"] == 10
    with pytest.raises(ChoresError):
        manager.review_chore(key, True)
    assert child["points"] == 10


async def test_rejected_chore_can_be_repeated(manager, kids, add_chore):
    """Odrzucone tego samego dnia wraca na listę."""
    chore = add_chore()
    manager.claim([kids[0]], chore)
    manager.review_chore(claim_key(manager), False)
    assert status(manager, kids[0]) == ["todo"]


async def test_rejected_after_deadline_costs_points(manager, kids, add_chore, freezer):
    """Odrzucone po terminie liczy się jako niewykonane."""
    manager.adjust_points(kids[0], 20, "")
    manager.claim([kids[0]], add_chore())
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
    manager.claim([kids[0]], chore, approve=True)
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
    manager.claim([kids[0]], chore)
    assert status(manager, kids[1]) == ["taken"]
    with pytest.raises(ChoresError):
        manager.claim([kids[1]], chore)
    next_day(manager, freezer, 3)
    assert [manager.data["children"][k]["points"] for k in kids] == [50, 50]
    next_day(manager, freezer, 4)
    assert [manager.data["children"][k]["points"] for k in kids] == [46, 46]


async def test_done_together(manager, kids, add_chore, freezer):
    """Razem: każde dostaje 75% punktów, a rodzic zatwierdza raz."""
    chore = add_chore(children=list(kids), shared=True)
    points = [manager.data["children"][kid] for kid in kids]
    manager.claim(list(kids), chore)
    assert manager.pending_count() == 1
    (claim,) = manager.pending_claims()
    assert claim["child_ids"] == list(kids)
    (item,) = manager.joint_items([kids[0]])
    assert (item["status"], item["done_by"]) == ("pending", list(kids))

    manager.unclaim(kids[1], chore)
    assert manager.data["records"] == {}

    manager.claim(list(kids), chore)
    manager.review_chore(manager.pending_claims()[0]["key"], False)
    assert manager.joint_items([kids[0]])[0]["status"] == "todo"

    manager.claim(list(kids), chore)
    key = manager.pending_claims()[0]["key"]
    manager.review_chore(key, True)
    assert [child["points"] for child in points] == [8, 8]
    with pytest.raises(ChoresError):
        manager.review_chore(key, True)
    next_day(manager, freezer, 3)
    assert [child["points"] for child in points] == [8, 8]


async def test_some_of_three_children(manager, kids, add_chore):
    """Z trojga dzieci zadanie mogą zrobić dowolne dwa."""
    third = manager.save_item("children", {"name": "Zosia"})
    chore = add_chore(children=[*kids, third], shared=True, points=20)
    manager.claim([kids[0], third, third], chore, approve=True)
    result = [manager.data["children"][i]["points"] for i in (*kids, third)]
    assert result == [15, 0, 15]
    assert status(manager, kids[1]) == ["taken"]


async def test_separate_chore_cannot_be_done_together(manager, kids, add_chore):
    """Zadanie osobne każde dziecko zgłasza samo, za pełne punkty."""
    chore = add_chore(children=list(kids))
    assert manager.joint_items(list(kids)) == []
    with pytest.raises(ChoresError):
        manager.claim(list(kids), chore)
    for kid in kids:
        manager.claim([kid], chore, approve=True)
        assert manager.data["children"][kid]["points"] == 10


@pytest.mark.parametrize("points", [(0, 0), (1, 1), (5, 4), (10, 8), (20, 15)])
def test_together_points(points):
    """75% zaokrąglone do najbliższej liczby całkowitej."""
    assert together_points(points[0]) == points[1]


async def test_old_chores_become_joint(hass, hass_storage, manager, kids, add_chore):
    """Dane z wersji 0.1.0: zadania kilkorga dzieci stają się wspólne."""
    both = add_chore(children=list(kids))
    single = add_chore()
    manager.claim([kids[0]], both)
    await manager.async_save()
    hass_storage[DOMAIN]["minor_version"] = 1
    loaded = ChoresManager(hass)
    await loaded.async_load()
    assert loaded.data["chores"][both]["shared"] is True
    assert loaded.data["chores"][single]["shared"] is False
    assert loaded.data["children"] == manager.data["children"]
    assert loaded.joint_items(list(kids))[0]["done_by"] == [kids[0]]


async def test_unapproved_at_midnight(manager, kids, add_chore, freezer):
    """Z opcją niezatwierdzone kosztuje, a po zatwierdzeniu punkty wracają."""
    chore = add_chore(deduct_unapproved=True)
    child = manager.data["children"][kids[0]]
    manager.adjust_points(kids[0], 20, "")
    manager.claim([kids[0]], chore)
    assert child["points"] == 20
    next_day(manager, freezer, 3)
    assert child["points"] == 16
    (claim,) = manager.pending_claims()
    assert (claim["deducted"], claim["open"]) == (4, False)
    manager.review_chore(claim["key"], True)
    assert child["points"] == 30


async def test_unapproved_then_rejected(manager, kids, add_chore, freezer):
    """Odrzucenie po północy nie odejmuje punktów drugi raz."""
    chore = add_chore(deduct_unapproved=True)
    child = manager.data["children"][kids[0]]
    manager.adjust_points(kids[0], 20, "")
    manager.claim([kids[0]], chore)
    next_day(manager, freezer, 3)
    manager.review_chore(manager.pending_claims()[0]["key"], False)
    assert child["points"] == 16
    manager.restore([kids[0]], chore, "2026-12-02")
    assert child["points"] == 30


async def test_refund_is_what_was_taken(manager, kids, add_chore, freezer):
    """Gdy saldo nie wystarczyło na karę, wraca tylko to, co zabrano."""
    chore = add_chore(deduct_unapproved=True)
    child = manager.data["children"][kids[0]]
    manager.adjust_points(kids[0], 1, "")
    manager.claim([kids[0]], chore)
    next_day(manager, freezer, 3)
    assert child["points"] == 0
    manager.review_chore(manager.pending_claims()[0]["key"], True)
    assert child["points"] == 11


async def test_unapproved_together(manager, kids, add_chore, freezer):
    """Wspólna praca: odejmuje i oddaje każdemu z robiących."""
    chore = add_chore(children=list(kids), shared=True, deduct_unapproved=True)
    for kid in kids:
        manager.adjust_points(kid, 20, "")
    manager.claim(list(kids), chore)
    next_day(manager, freezer, 3)
    assert [manager.data["children"][k]["points"] for k in kids] == [16, 16]
    manager.review_chore(manager.pending_claims()[0]["key"], True)
    assert [manager.data["children"][k]["points"] for k in kids] == [28, 28]


async def test_restore_missed(manager, kids, add_chore, freezer):
    """Rodzic może uznać niezrobione zadanie, ale tylko raz i do 7 dni."""
    single = add_chore()
    joint = add_chore(name="Pranie", children=list(kids), shared=True)
    for kid in kids:
        manager.adjust_points(kid, 50, "")
    next_day(manager, freezer, 3)
    points = [manager.data["children"][k] for k in kids]
    assert [c["points"] for c in points] == [42, 46]
    assert {(i["chore_id"], i["deducted"]) for i in manager.missed_items()} == {
        (single, 4),
        (joint, 8),
    }
    manager.restore([kids[1]], joint, "2026-12-02")
    assert [c["points"] for c in points] == [46, 60]
    with pytest.raises(ChoresError):
        manager.restore([kids[0]], joint, "2026-12-02")
    with pytest.raises(ChoresError):
        manager.restore(list(kids), single, "2026-12-02")
    manager.restore([kids[0]], single, "2026-12-02")
    assert [c["points"] for c in points] == [60, 60]
    assert manager.missed_items() == []
    next_day(manager, freezer, 20)
    with pytest.raises(ChoresError):
        manager.restore([kids[0]], single, "2026-12-03")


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
    manager.claim([kids[0]], chore)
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
