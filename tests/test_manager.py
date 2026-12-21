"""Testy zasad przyznawania punktów i nagród."""

from collections import Counter
import contextlib
import random

import pytest
from pytest_homeassistant_custom_component.common import MockUser, async_capture_events

from custom_components.obowiazki_domowe.const import DOMAIN, EVENT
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
    manager.save_settings(allow_negative=True)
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


def journal(manager, view="done", child_id=None, limit=50):
    """Dziennik widziany przez rodzica."""
    user = MockUser(is_owner=True)
    return manager.history(user, view, child_id, limit)["rows"]


async def test_journal_done(manager, kids, add_chore, freezer):
    """Widać, kto i kiedy zrobił oraz kto i kiedy zatwierdził."""
    manager.claim([kids[0]], add_chore(emoji="🍽️"))
    (row,) = journal(manager)
    assert (row["child"], row["name"], row["emoji"]) == ("Ala", "Zmywarka", "🍽️")
    assert (row["kind"], row["day"], row["time"]) == (
        "chore_claimed",
        "2026-12-02",
        "12:00",
    )
    freezer.move_to("2026-12-03 17:30:00+00:00")
    with manager.acting("Mama"):
        manager.review_chore(claim_key(manager), True)
    (row,) = journal(manager)
    assert (row["day"], row["time"], row["points"]) == ("2026-12-02", "12:00", 10)
    assert (row["approved_day"], row["approved_time"], row["by"]) == (
        "2026-12-03",
        "18:30",
        "Mama",
    )
    assert journal(manager, child_id=kids[1]) == []
    # Kliknięcie rodzica po północy nie robi z niego autora rozliczenia.
    freezer.move_to("2026-12-04 11:00:00+00:00")
    with manager.acting("Mama"):
        manager.adjust_points(kids[0], 1, "")
    rows = journal(manager, "all")
    assert [(r["kind"], r["by"]) for r in rows[:2]] == [
        ("points_adjusted", "Mama"),
        ("chore_missed", ""),
    ]


async def test_journal_together_and_restored(manager, kids, add_chore, freezer):
    """Wspólna praca ma oba imiona, a uznane zadanie znika z niezrobionych."""
    chore = add_chore(children=list(kids), shared=True)
    manager.claim(list(kids), chore, approve=True)
    (row,) = journal(manager)
    assert row["together"] == ["Ala", "Olek"]
    assert "approved_time" not in row
    next_day(manager, freezer, 3)
    next_day(manager, freezer, 4)
    missed = journal(manager, "missed")
    assert {(r["child"], r["day"]) for r in missed} == {
        ("Ala", "2026-12-03"),
        ("Olek", "2026-12-03"),
    }
    manager.restore([kids[1]], chore, "2026-12-03")
    assert journal(manager, "missed") == []
    row = journal(manager)[0]
    assert (row["child"], row["day"], row["time"]) == ("Olek", "2026-12-03", None)
    assert row["approved_day"] == "2026-12-04"


async def test_journal_limit_and_deleted_chore(manager, kids, add_chore):
    """Dziennik przeżywa usunięcie zadania i jest dzielony na części."""
    chore = add_chore(auto_approve=True)
    manager.claim([kids[0]], chore)
    manager.delete_item("chores", chore)
    assert [r["name"] for r in journal(manager)] == ["Zmywarka"]
    manager.adjust_points(kids[0], 1, "")
    user = MockUser(is_owner=True)
    assert manager.history(user, "all", None, 1)["more"] is True
    assert manager.history(user, "all", None, 2)["more"] is False


async def test_journal_from_older_version(
    hass, hass_storage, manager, kids, add_chore, freezer
):
    """Z historii sprzed 0.4.0 odtwarzany jest czas wykonania."""
    chore = add_chore(emoji="🍽️")
    manager.claim([kids[0]], chore)
    freezer.move_to("2026-12-02 15:00:00+00:00")
    manager.review_chore(claim_key(manager), True)
    next_day(manager, freezer, 3)
    freezer.move_to("2026-12-03 23:00:05+00:00")
    manager.rollover()
    manager.claim([kids[0]], chore)
    await manager.async_save()
    stored = hass_storage[DOMAIN]
    stored["minor_version"] = 2
    for entry in stored["data"]["log"]:
        for field in ("by", "chore_id", "day", "done_at", "at_once", "together"):
            entry.pop(field, None)
    for record in stored["data"]["records"].values():
        record.pop("claimed_at", None)
        record.pop("together", None)
    loaded = ChoresManager(hass)
    await loaded.async_load()
    assert [(r["day"], r["time"]) for r in journal(loaded)] == [
        ("2026-12-04", "00:00"),
        ("2026-12-02", "12:00"),
    ]
    assert journal(loaded)[1]["approved_time"] == "16:00"
    assert journal(loaded)[1]["emoji"] == "🍽️"
    assert [r["day"] for r in journal(loaded, "missed")] == ["2026-12-03"]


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


async def test_journal_together_is_one_row(manager, kids, add_chore):
    """Wspólne zgłoszenie i zatwierdzenie to po jednym wierszu, nie po dwa."""
    chore = add_chore(children=list(kids), shared=True)
    manager.claim(list(kids), chore)
    assert [r["kind"] for r in journal(manager)] == ["chore_claimed"]
    manager.review_chore(claim_key_any(manager), True)
    assert [r["kind"] for r in journal(manager)] == ["chore_approved"]
    kinds = [r["kind"] for r in journal(manager, "all")]
    assert kinds == ["chore_approved", "chore_claimed"]
    # Dziecko wybrane w filtrze nadal widzi swoją wspólną pracę.
    assert len(journal(manager, "done", kids[1])) == 1
    for child_id in kids:
        assert manager.data["children"][child_id]["points"] == together_points(10)


def claim_key_any(manager):
    """Klucz dowolnego oczekującego zgłoszenia."""
    return next(
        k for k, r in manager.data["records"].items() if r["status"] == "pending"
    )


async def test_events_mark_one_child_of_group(hass, manager, kids, add_chore):
    """Przy wspólnej pracy tylko jedno zdarzenie ma „lead”, więc powiadomienie jest jedno."""
    events = async_capture_events(hass, EVENT)
    chore = add_chore(children=list(kids), shared=True)
    alone = add_chore(name="Śmieci")
    manager.claim(list(kids), chore)
    manager.claim([kids[0]], alone)
    await hass.async_block_till_done()
    claimed = [e.data for e in events if e.data["type"] == "chore_claimed"]
    assert [(e["name"], e["lead"], e["together"]) for e in claimed] == [
        ("Zmywarka", True, ["Ala", "Olek"]),
        ("Zmywarka", False, ["Ala", "Olek"]),
        ("Śmieci", True, []),
    ]
    manager.review_chore(manager.pending_claims()[0]["key"], True)
    await hass.async_block_till_done()
    approved = [e.data for e in events if e.data["type"] == "chore_approved"]
    assert sorted(e["lead"] for e in approved) == [False, True]
    assert len(manager.pending_claims()) == 1


@pytest.mark.parametrize("seed", range(40))
async def test_never_approved_twice(manager, kids, freezer, seed):
    """Losowe klikanie nigdy nie daje dwóch zatwierdzeń ani duplikatów do sprawdzenia."""
    rnd = random.Random(seed)
    children = [*kids, manager.save_item("children", {"name": "Ewa"})]
    chores = [
        manager.save_item(
            "chores",
            {
                "name": f"Zadanie {i}",
                "points": rnd.choice([4, 10]),
                "penalty": rnd.choice([0, 3]),
                "children": rnd.sample(children, rnd.randint(1, 3)),
                "shared": rnd.random() < 0.6,
                "auto_approve": rnd.random() < 0.2,
                "deduct_missed": rnd.random() < 0.7,
                "deduct_unapproved": rnd.random() < 0.4,
                "schedule": rnd.choice(["daily", "weekly", "once"]),
                "weekdays": [0, 2, 4],
                "due_date": rnd.choice([None, "2026-12-05"]),
            },
        )
        for i in range(4)
    ]
    manager.adjust_points(children[0], 50, "")
    day = 2
    for _ in range(60):
        chore = manager.data["chores"][rnd.choice(chores)]
        some = rnd.sample(chore["children"], rnd.randint(1, len(chore["children"])))
        action = rnd.random()
        with contextlib.suppress(ChoresError):
            if action < 0.1 and day < 12:
                day += 1
                next_day(manager, freezer, day)
            elif action < 0.45:
                manager.claim(some, chore["id"])
            elif action < 0.75 and (pending := manager.pending_claims()):
                key = rnd.choice(pending)["key"]
                approve = rnd.random() < 0.7
                manager.review_chore(key, approve)
                # Drugie kliknięcie, np. z drugiego telefonu rodzica.
                with pytest.raises(ChoresError):
                    manager.review_chore(key, approve)
            elif action < 0.85:
                manager.unclaim(some[0], chore["id"])
            elif missed := manager.missed_items():
                item = rnd.choice(missed)
                manager.restore(item["child_ids"][:1], item["chore_id"], item["period"])
        pending = {
            k for k, r in manager.data["records"].items() if r["status"] == "pending"
        }
        shown = [
            k for item in manager.pending_claims() for k in manager._group(item["key"])
        ]
        assert sorted(shown) == sorted(pending)
        approved = Counter(
            (e["child_id"], e["chore_id"], e["day"])
            for e in manager.data["log"]
            if e["kind"] == "chore_approved"
        )
        assert max(approved.values(), default=0) <= 1
        for child in manager.data["children"].values():
            logged = sum(
                e["points"] for e in manager.data["log"] if e["child_id"] == child["id"]
            )
            assert logged == child["points"]


async def test_part_of_day(manager, kids, add_chore, freezer):
    """Zadanie poranne dziecko zgłasza rano, a wieczorne wieczorem."""
    morning = add_chore(name="Ścielenie łóżka", parts=["morning"])
    evening = add_chore(name="Mycie zębów", parts=["evening"])
    anytime = add_chore(name="Zmywarka")
    freezer.move_to("2026-12-02 06:30:00+00:00")  # 7:30 w Warszawie
    items = {i["name"]: i for i in manager.today_items(kids[0])}
    assert items["Ścielenie łóżka"]["available"] is True
    assert items["Mycie zębów"]["available"] is False
    assert items["Mycie zębów"]["part_hint"] == "wieczorem, od 17:00"
    manager.claim([kids[0]], morning)
    with pytest.raises(ChoresError, match="wieczorem, od 17:00"):
        manager.claim([kids[0]], evening)
    freezer.move_to("2026-12-02 16:00:00+00:00")  # 17:00
    with pytest.raises(ChoresError, match="rano, do 12:00"):
        manager.claim(
            [kids[1]],
            add_chore(name="Śniadanie", parts=["morning"], children=[kids[1]]),
        )
    manager.claim([kids[0]], evening)
    manager.claim([kids[0]], anytime)
    assert status(manager, kids[0]) == ["pending"] * 3


async def test_parent_claims_any_time(manager, kids, add_chore):
    """Rodzic może zgłosić zadanie poranne także po południu."""
    morning = add_chore(parts=["morning"])
    with pytest.raises(ChoresError):
        manager.claim([kids[0]], morning)
    manager.claim([kids[0]], morning, anytime=True)
    assert status(manager, kids[0]) == ["pending"]


async def test_part_of_day_settings(manager, kids, add_chore, freezer):
    """Godziny rana i wieczoru ustawia rodzic."""
    evening = add_chore(parts=["evening"])
    manager.save_settings(evening_from="11:30")
    assert manager.data["settings"]["morning_until"] == "12:00"
    assert manager.data["settings"]["allow_negative"] is False
    manager.claim([kids[0]], evening)
    with pytest.raises(ChoresError):
        manager.save_settings(morning_until="25:00")
    with pytest.raises(ChoresError):
        manager.save_item(
            "chores", {**manager.data["chores"][evening], "parts": ["noc"]}
        )


async def test_old_chores_any_time(hass, hass_storage, manager, kids, add_chore):
    """Zadania sprzed 0.5.0 można zgłaszać o każdej porze."""
    chore = add_chore()
    await manager.async_save()
    stored = hass_storage[DOMAIN]
    stored["minor_version"] = 3
    stored["data"]["chores"][chore].pop("parts")
    stored["data"]["settings"] = {"allow_negative": True}
    loaded = ChoresManager(hass)
    await loaded.async_load()
    assert loaded.data["chores"][chore]["parts"] == []
    assert loaded.data["settings"] == {
        "allow_negative": True,
        "morning_until": "12:00",
        "evening_from": "17:00",
    }
    loaded.claim([kids[0]], chore)


def items_by_part(manager, child_id):
    """Dzisiejsze zadania dziecka jako (nazwa, pora, status)."""
    return [(i["name"], i["part"], i["status"]) for i in manager.today_items(child_id)]


async def test_twice_a_day(manager, kids, add_chore, freezer):
    """Mycie zębów rano i wieczorem to dwa osobne zgłoszenia i dwie nagrody."""
    teeth = add_chore(name="Mycie zębów", points=5, parts=["evening", "morning"])
    add_chore(name="Ścielenie łóżka", parts=["morning"])
    child = manager.data["children"][kids[0]]
    freezer.move_to("2026-12-02 06:30:00+00:00")  # 7:30
    assert items_by_part(manager, kids[0]) == [
        ("Mycie zębów", "morning", "todo"),
        ("Mycie zębów", "evening", "todo"),
        ("Ścielenie łóżka", "morning", "todo"),
    ]
    manager.claim([kids[0]], teeth, part="morning")
    with pytest.raises(ChoresError, match="wieczorem"):
        manager.claim([kids[0]], teeth, part="evening")
    manager.review_chore(claim_key(manager), True)
    assert child["points"] == 5
    freezer.move_to("2026-12-02 19:00:00+00:00")  # 20:00
    manager.claim([kids[0]], teeth, part="evening")
    (claim,) = manager.pending_claims()
    assert (claim["part"], claim["open"]) == ("evening", True)
    manager.review_chore(claim["key"], True)
    assert child["points"] == 10
    assert [r["part"] for r in journal(manager)] == ["evening", "morning"]
    with pytest.raises(ChoresError):
        manager.claim([kids[0]], teeth, part="evening")


async def test_twice_a_day_missed_separately(manager, kids, add_chore, freezer):
    """Za każdą pominiętą porę odejmowane są punkty, a uznać można jedną z nich."""
    teeth = add_chore(name="Mycie zębów", penalty=2, parts=["morning", "evening"])
    manager.adjust_points(kids[0], 20, "")
    freezer.move_to("2026-12-02 19:00:00+00:00")
    manager.claim([kids[0]], teeth)  # bez pory: ta, która teraz trwa
    manager.review_chore(claim_key(manager), True)
    next_day(manager, freezer, 3)
    child = manager.data["children"][kids[0]]
    assert child["points"] == 20 + 10 - 2
    (missed,) = manager.missed_items()
    assert missed["part"] == "morning"
    assert [r["part"] for r in journal(manager, "missed")] == ["morning"]
    manager.restore([kids[0]], teeth, missed["period"])
    assert child["points"] == 20 + 10 + 10
    assert journal(manager, "missed") == []
    next_day(manager, freezer, 4)
    assert child["points"] == 40 - 4


async def test_twice_a_day_together(manager, kids, add_chore, freezer):
    """Wspólne zadanie wieczorne i poranne zgłasza się osobno dla każdej pory."""
    chore = add_chore(children=list(kids), shared=True, parts=["morning", "evening"])
    freezer.move_to("2026-12-02 06:30:00+00:00")
    joint = manager.joint_items(list(kids))
    assert [(i["part"], i["available"]) for i in joint] == [
        ("morning", True),
        ("evening", False),
    ]
    manager.claim(list(kids), chore, part="morning")
    assert [i["status"] for i in manager.joint_items(list(kids))] == [
        "pending",
        "todo",
    ]
    manager.unclaim(kids[1], chore, "morning")
    assert [i["status"] for i in manager.joint_items(list(kids))] == ["todo", "todo"]
    with pytest.raises(ChoresError, match="nie ma tej pory"):
        manager.claim(list(kids), add_chore(name="Inne"), part="morning")


async def test_no_deduction_without_option(manager, kids, add_chore, freezer):
    """Bez zaznaczenia odejmowania o północy punkty nie znikają."""
    missed = add_chore(deduct_missed=False)
    claimed = add_chore(name="Pranie", deduct_missed=False, deduct_unapproved=True)
    child = manager.data["children"][kids[0]]
    manager.adjust_points(kids[0], 20, "")
    manager.claim([kids[0]], claimed)
    assert [i["penalty"] for i in manager.today_items(kids[0])] == [0, 0]
    next_day(manager, freezer, 3)
    assert child["points"] == 20
    # Niezrobione nadal widać i rodzic może je uznać.
    assert {i["chore_id"] for i in manager.missed_items()} == {missed}
    manager.restore([kids[0]], missed, "2026-12-02")
    assert child["points"] == 30


async def test_old_penalties_need_option(hass, hass_storage, manager, kids, add_chore):
    """Po 0.5.1 odejmuje tylko zadanie z zaznaczonym odejmowaniem."""
    plain = add_chore()
    marked = add_chore(name="Pranie", deduct_unapproved=True)
    await manager.async_save()
    stored = hass_storage[DOMAIN]
    stored["minor_version"] = 4
    for chore in stored["data"]["chores"].values():
        chore.pop("deduct_missed")
    loaded = ChoresManager(hass)
    await loaded.async_load()
    assert loaded.data["chores"][plain]["deduct_missed"] is False
    assert loaded.data["chores"][marked]["deduct_missed"] is True
