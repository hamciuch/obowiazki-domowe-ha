"""Dane i zasady: dzieci, obowiązki, punkty i nagrody."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, time, timedelta
from typing import Any
from uuid import uuid4

import voluptuous as vol

from homeassistant.auth.models import User
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import APPROVED, DOMAIN, EVENT, MISSED, NO_DUE, PENDING, SIGNAL_UPDATE

LOG_LIMIT = 3000
LOG_SHOWN = 100
KEEP_DAYS = 60
# Przez ile dni rodzic może uznać niezrobione zadanie.
RESTORE_DAYS = 7
# Ile procent punktów dostaje każde dziecko, gdy robią zadanie razem.
TOGETHER_PERCENT = 75


class ChoresError(ServiceValidationError):
    """Błąd, którego treść można pokazać użytkownikowi."""


def _iso_date(value: Any) -> str:
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as err:
        raise vol.Invalid("nieprawidłowa data") from err


# Do której można zgłaszać zadania poranne i od której wieczorne.
DEFAULT_SETTINGS = {
    "allow_negative": False,
    "morning_until": "12:00",
    "evening_from": "17:00",
}
PARTS = ["morning", "evening"]


def _hhmm(value: Any) -> str:
    try:
        moment = time.fromisoformat(value)
    except (TypeError, ValueError) as err:
        raise vol.Invalid("nieprawidłowa godzina") from err
    return moment.strftime("%H:%M")


_TEXT = vol.All(str, vol.Strip, vol.Length(min=1, max=80))
_EMOJI = vol.All(str, vol.Strip, vol.Length(max=16))
_POINTS = vol.All(int, vol.Range(min=0, max=100000))

SCHEMAS: dict[str, vol.Schema] = {
    "children": vol.Schema(
        {
            vol.Optional("id"): str,
            vol.Required("name"): _TEXT,
            vol.Optional("age", default=None): vol.Any(
                None, vol.All(int, vol.Range(min=0, max=99))
            ),
            vol.Optional("emoji", default=""): _EMOJI,
            vol.Optional("user_id", default=None): vol.Any(None, str),
        }
    ),
    "chores": vol.Schema(
        {
            vol.Optional("id"): str,
            vol.Required("name"): _TEXT,
            vol.Optional("emoji", default=""): _EMOJI,
            vol.Required("points"): _POINTS,
            vol.Optional("penalty", default=0): _POINTS,
            vol.Required("children"): vol.All([str], vol.Length(min=1)),
            vol.Optional("shared", default=False): bool,
            vol.Optional("auto_approve", default=False): bool,
            # Bez zaznaczenia o północy nic nie jest odejmowane.
            vol.Optional("deduct_missed", default=False): bool,
            vol.Optional("deduct_unapproved", default=False): bool,
            vol.Required("schedule"): vol.In(["daily", "weekly", "once"]),
            vol.Optional("weekdays", default=list): [
                vol.All(int, vol.Range(min=0, max=6))
            ],
            vol.Optional("due_date", default=None): vol.Any(None, _iso_date),
            # Pusta lista: raz dziennie o dowolnej porze. Rano i wieczorem: dwa razy.
            vol.Optional("parts", default=list): [vol.In(PARTS)],
        }
    ),
    "rewards": vol.Schema(
        {
            vol.Optional("id"): str,
            vol.Required("name"): _TEXT,
            vol.Optional("emoji", default=""): _EMOJI,
            vol.Required("kind"): vol.In(["money", "screen_time", "other"]),
            vol.Required("cost"): vol.All(int, vol.Range(min=1, max=100000)),
            vol.Optional("amount", default=0): vol.All(
                vol.Coerce(float), vol.Range(min=0, max=100000)
            ),
        }
    ),
}


def _base_period(chore: dict[str, Any], day: date) -> str | None:
    if chore["schedule"] == "daily":
        return day.isoformat()
    if chore["schedule"] == "weekly":
        return day.isoformat() if day.weekday() in chore["weekdays"] else None
    due = chore["due_date"]
    if due is None:
        return NO_DUE
    return due if due >= day.isoformat() else None


def open_period(
    chore: dict[str, Any], day: date, part: str | None = None
) -> str | None:
    """Zwróć okres, w którym zadanie można wykonać danego dnia.

    Zadanie na rano i wieczór ma dwa okresy dziennie, np. „2026-12-02@morning”.
    """
    base = _base_period(chore, day)
    if base is None or part is None:
        return base
    return f"{base}@{part}"


def split_period(period: str) -> tuple[str, str | None]:
    """Dzień (albo termin) i pora dnia okresu."""
    base, _, part = period.partition("@")
    return base, part or None


def occurrences(chore: dict[str, Any]) -> list[str | None]:
    """Pory dnia zadania; None to raz dziennie o dowolnej porze."""
    return [part for part in PARTS if part in chore["parts"]] or [None]


def is_joint(chore: dict[str, Any]) -> bool:
    """Czy to jedno zadanie dla kilkorga dzieci."""
    return chore["shared"] and len(chore["children"]) > 1


def penalty(chore: dict[str, Any]) -> int:
    """Punkty odejmowane o północy; 0, gdy odejmowanie jest wyłączone."""
    return chore["penalty"] if chore.get("deduct_missed") else 0


def together_points(points: int) -> int:
    """Punkty dla każdego z dzieci, zaokrąglone do najbliższej całości."""
    return (points * TOGETHER_PERCENT + 50) // 100


def _local(at: str | None) -> tuple[str | None, str | None]:
    """Dzień i godzina w strefie czasowej HA."""
    moment = dt_util.parse_datetime(at) if at else None
    if moment is None:
        return None, None
    moment = dt_util.as_local(moment)
    return moment.date().isoformat(), moment.strftime("%H:%M")


def _add_times(data: dict[str, Any]) -> None:
    """Odtwórz z historii sprzed 0.4.0, kiedy zadania zostały zrobione."""
    names = {i: chore["name"] for i, chore in data["chores"].items()}
    done = {
        (rec["child_id"], names.get(rec["chore_id"]), rec["period"])
        for rec in data["records"].values()
        if rec["status"] == APPROVED
    }
    ids = {name: i for i, name in names.items()}
    claimed: dict[tuple[str, str], str] = {}
    for entry in data["log"]:
        key = (entry["child_id"], entry["text"])
        if entry["kind"].startswith("chore_"):
            entry["chore_id"] = ids.get(entry["text"])
        if entry["kind"] == "chore_claimed":
            claimed[key] = entry["at"]
        elif entry["kind"] == "chore_rejected":
            claimed.pop(key, None)
        elif entry["kind"] == "chore_approved":
            entry["done_at"] = claimed.pop(key, entry["at"])
        elif entry["kind"] == "chore_missed":
            # Kara jest naliczana tuż po północy, czyli już następnego dnia.
            settled = date.fromisoformat(_local(entry["at"])[0])
            entry["day"] = (settled - timedelta(days=1)).isoformat()
            entry["restored"] = (*key, entry["day"]) in done
    for rec in data["records"].values():
        if rec["status"] == PENDING:
            rec["claimed_at"] = claimed.get(
                (rec["child_id"], names.get(rec["chore_id"]))
            )


def _merge_together(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Wspólna praca to jeden wiersz dziennika, a nie po jednym na dziecko."""
    result: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for row in rows:
        if len(row["together"]) > 1:
            key = tuple(
                tuple(value) if isinstance(value, list) else value
                for name, value in sorted(row.items())
                if name != "child"
            )
            if key in seen:
                continue
            seen.add(key)
        result.append(row)
    return result


def _when(period: str) -> dict[str, Any]:
    """Dzień i pora dnia do zapisania w dzienniku."""
    day, part = split_period(period)
    return {"day": day, "part": part} if part else {"day": day}


class ChoresStore(Store[dict[str, Any]]):
    """Zapis danych z obsługą starszych wersji."""

    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        """Przenieś dane ze starszych wersji integracji."""
        if old_major_version == 1 and old_minor_version < 2:
            # Od 0.2.0 zadanie dla kilkorga dzieci jest domyślnie jedno.
            for chore in old_data["chores"].values():
                chore["shared"] = len(chore["children"]) > 1
        if old_major_version == 1 and old_minor_version < 3:
            _add_times(old_data)
        if old_major_version == 1 and old_minor_version < 4:
            # Od 0.5.0 zadanie może być na rano albo na wieczór.
            for chore in old_data["chores"].values():
                chore.setdefault("parts", [])
            old_data["settings"] = DEFAULT_SETTINGS | old_data["settings"]
        if old_major_version == 1 and old_minor_version < 5:
            # Od 0.5.1 odejmowanie o północy włącza się w zadaniu. Zostaje
            # tylko tam, gdzie zaznaczono odejmowanie za niezatwierdzone.
            for chore in old_data["chores"].values():
                chore.setdefault(
                    "deduct_missed",
                    bool(chore.get("deduct_unapproved")) and chore["penalty"] > 0,
                )
        return old_data


class ChoresManager:
    """Jedyne miejsce, które zmienia dane integracji."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Przygotuj pusty stan."""
        self.hass = hass
        self.version = ""
        self._store = ChoresStore(hass, 1, DOMAIN, minor_version=5)
        self._actor = ""
        self.data: dict[str, Any] = {
            "day": None,
            "settings": dict(DEFAULT_SETTINGS),
            "children": {},
            "chores": {},
            "rewards": {},
            "records": {},
            "redemptions": {},
            "log": [],
        }

    async def async_load(self) -> None:
        """Wczytaj dane i rozlicz dzień, w którym HA ostatnio działał."""
        if stored := await self._store.async_load():
            self.data.update(stored)
        self.rollover()

    async def async_save(self) -> None:
        """Zapisz dane natychmiast."""
        await self._store.async_save(self.data)

    async def async_remove(self) -> None:
        """Usuń zapisane dane."""
        await self._store.async_remove()

    # --- pomocnicze ---

    @contextmanager
    def acting(self, name: str | None) -> Iterator[None]:
        """Zapisuj w dzienniku, kto wykonuje te zmiany."""
        previous, self._actor = self._actor, name or ""
        try:
            yield
        finally:
            self._actor = previous

    @property
    def today(self) -> date:
        """Dzisiejsza data w strefie czasowej HA."""
        return dt_util.now().date()

    def available(self, part: str | None) -> bool:
        """Czy teraz jest ta pora dnia (rano albo wieczór)."""
        now = dt_util.now().strftime("%H:%M")
        settings = self.data["settings"]
        if part == "morning":
            return now < settings["morning_until"]
        if part == "evening":
            return now >= settings["evening_from"]
        return True

    def part_hint(self, part: str | None) -> str | None:
        """Kiedy można zgłosić zadanie, np. „rano, do 12:00”."""
        settings = self.data["settings"]
        if part == "morning":
            return f"rano, do {settings['morning_until']}"
        if part == "evening":
            return f"wieczorem, od {settings['evening_from']}"
        return None

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(lambda: self.data, 1)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE)

    def _get(self, collection: str, item_id: str) -> dict[str, Any]:
        try:
            return self.data[collection][item_id]
        except KeyError:
            raise ChoresError("Nie znaleziono tej pozycji. Odśwież panel.") from None

    def find(self, collection: str, name_or_id: str) -> str:
        """Znajdź id po id albo po nazwie (dla akcji HA)."""
        items = self.data[collection]
        if name_or_id in items:
            return name_or_id
        wanted = name_or_id.strip().casefold()
        found = [i for i, item in items.items() if item["name"].casefold() == wanted]
        if len(found) != 1:
            problem = "Jest kilka pozycji o nazwie" if found else "Nie znaleziono"
            raise ChoresError(f"{problem}: {name_or_id}")
        return found[0]

    def _entry(
        self,
        child: dict[str, Any],
        kind: str,
        text: str,
        *,
        points: int = 0,
        money: float = 0,
        minutes: int = 0,
        **details: Any,
    ) -> int:
        """Zmień salda, dopisz historię i zwróć faktyczną zmianę punktów."""
        if points < 0 and not self.data["settings"]["allow_negative"]:
            points = -min(-points, max(child["points"], 0))
        child["points"] += points
        child["money"] = round(child["money"] + money, 2)
        child["screen_minutes"] += minutes
        self.data["log"].append(
            {
                "at": dt_util.utcnow().isoformat(),
                "child_id": child["id"],
                "kind": kind,
                "text": text,
                "points": points,
                "money": money,
                "minutes": minutes,
                "by": self._actor,
                **details,
            }
        )
        del self.data["log"][:-LOG_LIMIT]
        together = details.get("together") or []
        children = self.data["children"]
        self.hass.bus.async_fire(
            EVENT,
            {
                "type": kind,
                "child_id": child["id"],
                "child": child["name"],
                "name": text,
                "points": points,
                "balance": child["points"],
                # Wspólna praca daje zdarzenie dla każdego dziecka. Powiadomienie
                # wysyłane tylko przy „lead” przychodzi raz na całą grupę.
                "together": [children[i]["name"] for i in together if i in children],
                "lead": not together or together[0] == child["id"],
            },
        )
        return points

    # --- zmiana dnia ---

    @callback
    def rollover(self) -> None:
        """Rozlicz poprzedni dzień, jeśli data się zmieniła.

        Dni, w których HA w ogóle nie działał, są pomijane, żeby dzieci
        nie traciły punktów za zadania, których nie mogły zgłosić.
        """
        today = self.today.isoformat()
        previous = self.data["day"]
        if previous == today:
            return
        if previous is not None and previous < today:
            # Rozliczenie robi integracja, nawet gdy wywołał je czyjś klik.
            with self.acting(None):
                self._settle(date.fromisoformat(previous))
        self.data["day"] = today
        limit = (self.today - timedelta(days=KEEP_DAYS)).isoformat()
        self.data["records"] = {
            key: rec
            for key, rec in self.data["records"].items()
            if rec["status"] == PENDING
            or split_period(rec["period"])[0] == NO_DUE
            or split_period(rec["period"])[0] >= limit
        }
        self._changed()

    def _settle(self, day: date) -> None:
        records = self.data["records"]
        for chore in self.data["chores"].values():
            for part in occurrences(chore):
                period = open_period(chore, day, part)
                if period is None or split_period(period)[0] != day.isoformat():
                    continue
                claims = self._claims(chore, period)
                if penalty(chore) and chore.get("deduct_unapproved"):
                    for rec in claims.values():
                        if rec["status"] == PENDING:
                            self._deduct(chore, rec, "chore_unapproved")
                if is_joint(chore) and claims:
                    continue
                for child_id in chore["children"]:
                    if self._key(chore, period, child_id) not in records:
                        self._miss(chore, period, child_id)

    def _deduct(self, chore: dict[str, Any], record: dict[str, Any], kind: str) -> None:
        """Odejmij punkty i zapamiętaj ile, żeby dało się je oddać."""
        record["deducted"] = -self._entry(
            self.data["children"][record["child_id"]],
            kind,
            chore["name"],
            points=-penalty(chore),
            chore_id=chore["id"],
            **_when(record["period"]),
        )

    def _refund(self, chore: dict[str, Any], record: dict[str, Any]) -> None:
        """Oddaj punkty odjęte o północy."""
        if deducted := record.pop("deducted", 0):
            self._entry(
                self.data["children"][record["child_id"]],
                "points_returned",
                chore["name"],
                points=deducted,
            )

    def _miss(self, chore: dict[str, Any], period: str, child_id: str) -> None:
        key = self._key(chore, period, child_id)
        previous = self.data["records"].get(key, {})
        record = self.data["records"][key] = {
            "chore_id": chore["id"],
            "child_id": child_id,
            "period": period,
            "status": MISSED,
            "date": split_period(period)[0],
            "points": 0,
        }
        if "deducted" in previous:
            # Punkty zostały już odjęte o północy, więc drugi raz nie znikają.
            record["deducted"] = previous["deducted"]
            self._entry(
                self.data["children"][child_id],
                "chore_missed",
                chore["name"],
                chore_id=chore["id"],
                **_when(period),
            )
        else:
            self._deduct(chore, record, "chore_missed")

    @staticmethod
    def _key(chore: dict[str, Any], period: str | None, child_id: str) -> str:
        return f"{chore['id']}|{period}|{child_id}"

    def _claims(self, chore: dict[str, Any], period: str) -> dict[str, dict[str, Any]]:
        """Zgłoszenia i wykonania zadania w danym okresie."""
        return {
            key: rec
            for key, rec in self.data["records"].items()
            if rec["chore_id"] == chore["id"]
            and rec["period"] == period
            and rec["status"] != MISSED
        }

    def _group(self, key: str) -> dict[str, dict[str, Any]]:
        """Oczekujące zgłoszenie razem z dziećmi, które robiły to wspólnie."""
        record = self._get("records", key)
        chore = self._get("chores", record["chore_id"])
        if not is_joint(chore):
            return {key: record} if record["status"] == PENDING else {}
        return {
            other: rec
            for other, rec in self._claims(chore, record["period"]).items()
            if rec["status"] == PENDING
        }

    # --- obowiązki ---

    @callback
    def claim(
        self,
        child_ids: list[str],
        chore_id: str,
        *,
        approve: bool = False,
        anytime: bool = False,
        part: str | None = None,
    ) -> None:
        """Zgłoś wykonanie zadania przez jedno dziecko albo kilkoro razem.

        Rodzic (anytime) może zgłosić zadanie poranne czy wieczorne o każdej porze.
        """
        self.rollover()
        chore = self._get("chores", chore_id)
        child_ids = list(dict.fromkeys(child_ids))
        parts = occurrences(chore)
        if part is None and parts != [None]:
            # Akcja bez pory dnia: pora, która teraz trwa, a jeśli żadna, pierwsza wolna.
            free = [
                p
                for p in parts
                if not any(
                    self._key(chore, open_period(chore, self.today, p), c)
                    in self.data["records"]
                    for c in child_ids
                )
            ] or parts
            part = next((p for p in free if self.available(p)), free[0])
        if part not in parts:
            raise ChoresError("To zadanie nie ma tej pory dnia. Odśwież panel.")
        period = open_period(chore, self.today, part)
        if not child_ids:
            raise ChoresError("Wybierz, kto zrobił zadanie.")
        if period is None or not set(child_ids) <= set(chore["children"]):
            raise ChoresError("To zadanie nie jest dziś do zrobienia.")
        together = len(child_ids) > 1
        if together and not is_joint(chore):
            raise ChoresError("To zadanie każde dziecko robi osobno.")
        if not anytime and not self.available(part):
            raise ChoresError(f"To zadanie można zgłosić {self.part_hint(part)}.")
        keys = [self._key(chore, period, child_id) for child_id in child_ids]
        if any(key in self.data["records"] for key in keys) or (
            is_joint(chore) and self._claims(chore, period)
        ):
            raise ChoresError("To zadanie jest już zgłoszone.")
        points = together_points(chore["points"]) if together else chore["points"]
        for key, child_id in zip(keys, child_ids, strict=True):
            record = self.data["records"][key] = {
                "chore_id": chore_id,
                "child_id": child_id,
                "period": period,
                "status": PENDING,
                "date": self.today.isoformat(),
                "points": points,
                "claimed_at": dt_util.utcnow().isoformat(),
                "together": child_ids if together else [],
            }
            if approve or chore["auto_approve"]:
                self._approve(record, at_once=True)
            else:
                self._entry(
                    self.data["children"][child_id],
                    "chore_claimed",
                    chore["name"],
                    chore_id=chore_id,
                    together=record["together"],
                )
        self._changed()

    def _approve(self, record: dict[str, Any], *, at_once: bool = False) -> None:
        chore = self.data["chores"][record["chore_id"]]
        self._refund(chore, record)
        record["status"] = APPROVED
        record["date"] = self.today.isoformat()
        self._entry(
            self.data["children"][record["child_id"]],
            "chore_approved",
            chore["name"],
            points=record["points"],
            chore_id=chore["id"],
            **_when(record["period"]),
            done_at=record.get("claimed_at"),
            at_once=at_once,
            together=record.get("together", []),
        )

    def _missed(self, chore: dict[str, Any], period: str) -> list[dict[str, Any]]:
        """Niezrobione zadania, które rodzic może jeszcze uznać."""
        oldest = (self.today - timedelta(days=RESTORE_DAYS)).isoformat()
        return [
            rec
            for rec in self.data["records"].values()
            if rec["chore_id"] == chore["id"]
            and rec["period"] == period
            and split_period(period)[0] >= oldest
            and rec["status"] == MISSED
            and "deducted" in rec
        ]

    @callback
    def restore(self, child_ids: list[str], chore_id: str, period: str) -> None:
        """Uznaj niezrobione zadanie: oddaj odjęte punkty i przyznaj należne."""
        self.rollover()
        chore = self._get("chores", chore_id)
        child_ids = list(dict.fromkeys(child_ids))
        if not child_ids or not set(child_ids) <= set(chore["children"]):
            raise ChoresError("Wybierz, kto zrobił zadanie.")
        joint = is_joint(chore)
        if len(child_ids) > 1 and not joint:
            raise ChoresError("To zadanie każde dziecko robi osobno.")
        missed = [
            rec
            for rec in self._missed(chore, period)
            if joint or rec["child_id"] in child_ids
        ]
        if not missed or (joint and self._claims(chore, period)):
            raise ChoresError("To zadanie jest już rozliczone.")
        for rec in missed:
            self._refund(chore, rec)
            del self.data["records"][self._key(chore, period, rec["child_id"])]
        restored = {rec["child_id"] for rec in missed}
        for entry in self.data["log"]:
            if (
                entry["kind"] == "chore_missed"
                and entry["chore_id"] == chore_id
                and _when(period)
                == {key: entry[key] for key in ("day", "part") if key in entry}
                and entry["child_id"] in restored
            ):
                entry["restored"] = True
        points = chore["points"]
        if len(child_ids) > 1:
            points = together_points(points)
        for child_id in child_ids:
            record = self.data["records"][self._key(chore, period, child_id)] = {
                "chore_id": chore_id,
                "child_id": child_id,
                "period": period,
                "status": PENDING,
                "date": split_period(period)[0],
                "points": points,
                "together": child_ids if len(child_ids) > 1 else [],
            }
            self._approve(record)
        self._changed()

    @callback
    def unclaim(self, child_id: str, chore_id: str, part: str | None = None) -> None:
        """Wycofaj zgłoszenie, zanim rodzic je sprawdzi."""
        self.rollover()
        chore = self._get("chores", chore_id)
        key = self._key(chore, open_period(chore, self.today, part), child_id)
        group = self._group(key) if key in self.data["records"] else {}
        if key not in group:
            raise ChoresError("Tego zgłoszenia nie można już wycofać.")
        for other in group:
            del self.data["records"][other]
        self._changed()

    @callback
    def review_chore(self, key: str, approve: bool) -> None:
        """Zatwierdź albo odrzuć zgłoszenie dziecka."""
        self.rollover()
        group = self._group(key)
        if key not in group:
            raise ChoresError("To zgłoszenie jest już sprawdzone.")
        chore = self._get("chores", group[key]["chore_id"])
        # Jeśli jest jeszcze czas na poprawkę, zadanie wraca na listę.
        period = group[key]["period"]
        still_open = open_period(chore, self.today, split_period(period)[1]) == period
        for other, record in group.items():
            if approve:
                self._approve(record)
            elif still_open:
                del self.data["records"][other]
                self._entry(
                    self.data["children"][record["child_id"]],
                    "chore_rejected",
                    chore["name"],
                    together=record.get("together", []),
                )
            else:
                self._miss(chore, record["period"], record["child_id"])
        self._changed()

    # --- nagrody i salda ---

    @callback
    def redeem(self, child_id: str, reward_id: str) -> None:
        """Poproś o nagrodę; punkty są od razu rezerwowane."""
        self.rollover()
        child = self._get("children", child_id)
        reward = self._get("rewards", reward_id)
        if child["points"] < reward["cost"]:
            raise ChoresError("Za mało punktów na tę nagrodę.")
        request_id = uuid4().hex
        self.data["redemptions"][request_id] = {
            **reward,
            "id": request_id,
            "child_id": child_id,
        }
        self._entry(child, "reward_requested", reward["name"], points=-reward["cost"])
        self._changed()

    @callback
    def review_reward(self, request_id: str, approve: bool) -> None:
        """Przyznaj nagrodę albo oddaj punkty."""
        self.rollover()
        request = self._get("redemptions", request_id)
        child = self._get("children", request["child_id"])
        del self.data["redemptions"][request_id]
        if approve:
            kind, amount = request["kind"], request["amount"]
            self._entry(
                child,
                "reward_approved",
                request["name"],
                money=amount if kind == "money" else 0,
                minutes=int(amount) if kind == "screen_time" else 0,
            )
        else:
            self._entry(
                child, "reward_rejected", request["name"], points=request["cost"]
            )
        self._changed()

    @callback
    def adjust_points(self, child_id: str, points: int, reason: str) -> None:
        """Ręcznie dodaj albo odejmij punkty."""
        self.rollover()
        child = self._get("children", child_id)
        self._entry(child, "points_adjusted", reason or "Korekta", points=points)
        self._changed()

    @callback
    def pay_money(self, child_id: str, amount: float) -> None:
        """Odnotuj wypłatę kieszonkowego."""
        self.rollover()
        child = self._get("children", child_id)
        amount = round(amount, 2)
        if not 0 < amount <= child["money"]:
            raise ChoresError("Kwota musi być większa od zera i nie większa niż saldo.")
        self._entry(child, "money_paid", "Wypłata kieszonkowego", money=-amount)
        self._changed()

    @callback
    def use_screen_time(self, child_id: str, minutes: int) -> None:
        """Odejmij wykorzystany czas przed ekranem."""
        self.rollover()
        child = self._get("children", child_id)
        if not 0 < minutes <= child["screen_minutes"]:
            raise ChoresError(
                "Liczba minut musi być większa od zera i nie większa niż saldo."
            )
        self._entry(
            child, "screen_time_used", "Wykorzystany czas ekranu", minutes=-minutes
        )
        self._changed()

    # --- zarządzanie ---

    @callback
    def save_item(self, collection: str, item: dict[str, Any]) -> str:
        """Dodaj albo zmień dziecko, obowiązek lub nagrodę."""
        self.rollover()
        try:
            item = SCHEMAS[collection](item)
        except vol.Invalid as err:
            raise ChoresError(f"Sprawdź pola formularza: {err}") from err
        if collection == "chores":
            item["children"] = list(dict.fromkeys(item["children"]))
            for child_id in item["children"]:
                self._get("children", child_id)
            if item["schedule"] == "weekly" and not item["weekdays"]:
                raise ChoresError("Wybierz przynajmniej jeden dzień tygodnia.")
            # Zadanie jednorazowe robi się raz, bez podziału na pory dnia.
            item["parts"] = [] if item["schedule"] == "once" else occurrences(item)
            item["parts"] = [part for part in item["parts"] if part]
        if collection == "rewards" and item["kind"] != "other":
            if not item["amount"]:
                raise ChoresError("Podaj kwotę albo liczbę minut.")
            if item["kind"] == "screen_time" and item["amount"] % 1:
                raise ChoresError("Liczba minut musi być całkowita.")
        if "id" in item:
            self._get(collection, item["id"]).update(item)
        else:
            item["id"] = uuid4().hex
            if collection == "children":
                item.update(points=0, money=0.0, screen_minutes=0)
            self.data[collection][item["id"]] = item
        self._changed()
        return item["id"]

    @callback
    def delete_item(self, collection: str, item_id: str) -> None:
        """Usuń pozycję razem z tym, co od niej zależy."""
        self.rollover()
        self._get(collection, item_id)
        del self.data[collection][item_id]
        field = {"children": "child_id", "chores": "chore_id"}.get(collection)
        if field:
            self.data["records"] = {
                key: rec
                for key, rec in self.data["records"].items()
                if rec[field] != item_id
            }
        if collection == "children":
            for chore in self.data["chores"].values():
                chore["children"] = [c for c in chore["children"] if c != item_id]
            self.data["redemptions"] = {
                key: req
                for key, req in self.data["redemptions"].items()
                if req["child_id"] != item_id
            }
            self.data["log"] = [
                entry for entry in self.data["log"] if entry["child_id"] != item_id
            ]
        self._changed()

    @callback
    def save_settings(self, **changes: Any) -> None:
        """Zapisz ustawienia; pominięte zostają bez zmian."""
        settings = self.data["settings"] | changes
        try:
            settings["morning_until"] = _hhmm(settings["morning_until"])
            settings["evening_from"] = _hhmm(settings["evening_from"])
        except vol.Invalid as err:
            raise ChoresError(f"Sprawdź godziny: {err}") from err
        self.data["settings"] = settings
        self._changed()

    # --- odczyt ---

    def today_items(self, child_id: str) -> list[dict[str, Any]]:
        """Lista dzisiejszych zadań dziecka."""
        today = self.today
        items = []
        for chore in self.data["chores"].values():
            for part in occurrences(chore):
                period = open_period(chore, today, part)
                if child_id not in chore["children"] or period is None:
                    continue
                once = chore["schedule"] == "once"
                record = self.data["records"].get(self._key(chore, period, child_id))
                status = record["status"] if record else "todo"
                taken_by = None
                if record is None and is_joint(chore):
                    if claims := self._claims(chore, period):
                        status = "taken"
                        taken_by = ", ".join(
                            self.data["children"][rec["child_id"]]["name"]
                            for rec in claims.values()
                        )
                if once and status == APPROVED and record["date"] != today.isoformat():
                    continue
                items.append(
                    {
                        "chore_id": chore["id"],
                        "name": chore["name"],
                        "emoji": chore["emoji"],
                        "points": record["points"] if record else chore["points"],
                        "penalty": penalty(chore),
                        "joint": is_joint(chore),
                        "due_date": chore["due_date"] if once else None,
                        "status": status,
                        "taken_by": taken_by,
                        "part": part or "any",
                        "available": self.available(part),
                        "part_hint": self.part_hint(part),
                    }
                )
        return items

    def joint_items(self, visible: list[str]) -> list[dict[str, Any]]:
        """Dzisiejsze zadania wspólne, każde tylko raz."""
        today = self.today
        items = []
        for chore in self.data["chores"].values():
            for part in occurrences(chore):
                period = open_period(chore, today, part)
                if (
                    period is None
                    or not is_joint(chore)
                    or not set(visible) & set(chore["children"])
                ):
                    continue
                once = chore["schedule"] == "once"
                claims = list(self._claims(chore, period).values())
                if not claims:
                    status = "todo"
                elif any(rec["status"] == PENDING for rec in claims):
                    status = PENDING
                else:
                    status = APPROVED
                if (
                    once
                    and status == APPROVED
                    and claims[0]["date"] != today.isoformat()
                ):
                    continue
                items.append(
                    {
                        "chore_id": chore["id"],
                        "name": chore["name"],
                        "emoji": chore["emoji"],
                        "points": claims[0]["points"] if claims else chore["points"],
                        "together_points": together_points(chore["points"]),
                        "penalty": penalty(chore),
                        "due_date": chore["due_date"] if once else None,
                        "status": status,
                        "part": part or "any",
                        "available": self.available(part),
                        "part_hint": self.part_hint(part),
                        "children": [
                            {"id": i, "name": self.data["children"][i]["name"]}
                            for i in chore["children"]
                        ],
                        "done_by": [rec["child_id"] for rec in claims],
                    }
                )
        return items

    def pending_claims(self) -> list[dict[str, Any]]:
        """Zgłoszenia do sprawdzenia; wspólna praca to jedna pozycja."""
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for key, rec in self.data["records"].items():
            if rec["status"] != PENDING or key in seen:
                continue
            group = self._group(key)
            seen.update(group)
            chore = self.data["chores"][rec["chore_id"]]
            result.append(
                {
                    "key": key,
                    "child_ids": [other["child_id"] for other in group.values()],
                    "name": chore["name"],
                    "emoji": chore["emoji"],
                    "points": rec["points"],
                    "date": rec["date"],
                    "part": split_period(rec["period"])[1] or "any",
                    "open": open_period(
                        chore, self.today, split_period(rec["period"])[1]
                    )
                    == rec["period"],
                    "deducted": sum(r.get("deducted", 0) for r in group.values()),
                }
            )
        return result

    def missed_items(self) -> list[dict[str, Any]]:
        """Ostatnio niezrobione zadania, od najnowszych."""
        result: list[dict[str, Any]] = []
        for chore in self.data["chores"].values():
            periods = {
                rec["period"]
                for rec in self.data["records"].values()
                if rec["chore_id"] == chore["id"] and rec["status"] == MISSED
            }
            for period in periods:
                missed = self._missed(chore, period)
                joint = is_joint(chore)
                if joint and self._claims(chore, period):
                    continue
                for group in [missed] if joint else [[rec] for rec in missed]:
                    if not group:
                        continue
                    result.append(
                        {
                            "chore_id": chore["id"],
                            "period": period,
                            "part": split_period(period)[1] or "any",
                            "joint": joint,
                            "child_ids": list(chore["children"])
                            if joint
                            else [group[0]["child_id"]],
                            "name": chore["name"],
                            "emoji": chore["emoji"],
                            "points": chore["points"],
                            "deducted": sum(rec["deducted"] for rec in group),
                        }
                    )
        return sorted(result, key=lambda item: item["period"], reverse=True)

    def pending_count(self) -> int:
        """Liczba spraw czekających na rodzica."""
        return len(self.data["redemptions"]) + len(self.pending_claims())

    def visible_children(self, user: User) -> list[str]:
        """Dziecko z własnym kontem widzi tylko siebie."""
        children = self.data["children"]
        if user.is_admin:
            return list(children)
        own = [i for i, child in children.items() if child["user_id"] == user.id]
        return own or list(children)

    def history(
        self, user: User, view: str, child_id: str | None, limit: int
    ) -> dict[str, Any]:
        """Dziennik: co, kto i kiedy zrobił, od najnowszych."""
        children, chores = self.data["children"], self.data["chores"]
        visible = [i for i in self.visible_children(user) if child_id in (None, i)]

        def row(source: dict[str, Any], **values: Any) -> dict[str, Any]:
            chore = chores.get(source.get("chore_id"), {})
            part = source.get("part")
            if "period" in source:
                part = split_period(source["period"])[1]
            return {
                "part": part or "any",
                "child": children[source["child_id"]]["name"],
                "emoji": chore.get("emoji", ""),
                "by": source.get("by", ""),
                "points": source["points"],
                "money": source.get("money", 0),
                "minutes": source.get("minutes", 0),
                "together": [
                    children[i]["name"]
                    for i in source.get("together", [])
                    if i in children
                ],
                **values,
            }

        rows = []
        if view == "done":
            for rec in self.data["records"].values():
                if rec["status"] == PENDING and rec["child_id"] in visible:
                    day, time = _local(rec.get("claimed_at"))
                    rows.append(
                        row(
                            rec,
                            kind="chore_claimed",
                            name=chores[rec["chore_id"]]["name"],
                            day=day or rec["date"],
                            time=time,
                        )
                    )
        for entry in reversed(self.data["log"]):
            kind = entry["kind"]
            if entry["child_id"] not in visible:
                continue
            values = {"kind": kind, "name": entry["text"]}
            at_day, at_time = _local(entry["at"])
            if view == "all":
                values |= {"day": at_day, "time": at_time}
            elif view == "done" and kind == "chore_approved":
                day, time = _local(entry.get("done_at"))
                values |= {"day": day or entry.get("day", at_day), "time": time}
                if not entry.get("at_once"):
                    values |= {"approved_day": at_day, "approved_time": at_time}
            elif (
                view == "missed"
                and kind == "chore_missed"
                and not entry.get("restored")
            ):
                values |= {"day": entry.get("day", at_day), "time": None}
            else:
                continue
            rows.append(row(entry, **values))
        rows = _merge_together(rows)
        if view != "all":
            rows.sort(key=lambda r: (r["day"], r["time"] or ""), reverse=True)
        return {
            "today": self.today.isoformat(),
            "rows": rows[:limit],
            "more": len(rows) > limit,
        }

    def snapshot(self, user: User) -> dict[str, Any]:
        """Stan panelu dla konkretnego użytkownika."""
        data = self.data
        visible = self.visible_children(user)
        result = {
            "version": self.version,
            "is_admin": user.is_admin,
            "linked": not user.is_admin
            and any(data["children"][i]["user_id"] == user.id for i in visible),
            "joint": self.joint_items(visible),
            "currency": self.hass.config.currency,
            "children": [
                {
                    **{
                        key: value
                        for key, value in data["children"][child_id].items()
                        if key != "user_id" or user.is_admin
                    },
                    "today": self.today_items(child_id),
                }
                for child_id in visible
            ],
            "rewards": sorted(data["rewards"].values(), key=lambda r: r["cost"]),
            "redemptions": [
                req
                for req in data["redemptions"].values()
                if req["child_id"] in visible
            ],
            "log": [
                entry for entry in reversed(data["log"]) if entry["child_id"] in visible
            ][:LOG_SHOWN],
        }
        if user.is_admin:
            result["chores"] = list(data["chores"].values())
            result["settings"] = data["settings"]
            result["claims"] = self.pending_claims()
            result["missed"] = self.missed_items()
        return result
