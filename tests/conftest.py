"""Wspólne przygotowanie testów."""

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.obowiazki_domowe.const import DOMAIN
from custom_components.obowiazki_domowe.manager import ChoresManager


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Pozwól HA wczytać integrację z tego repo."""


@pytest.fixture
async def entry(hass, freezer: FrozenDateTimeFactory):
    """Integracja uruchomiona w środę 2 grudnia 2026 w południe."""
    await hass.config.async_set_time_zone("Europe/Warsaw")
    freezer.move_to("2026-12-02 11:00:00+00:00")
    config_entry = MockConfigEntry(domain=DOMAIN, title="Obowiązki domowe")
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry


@pytest.fixture
def manager(entry) -> ChoresManager:
    """Menedżer danych."""
    return entry.runtime_data


@pytest.fixture
def kids(manager) -> tuple[str, str]:
    """Dwoje dzieci."""
    return (
        manager.save_item("children", {"name": "Ala", "age": 9}),
        manager.save_item("children", {"name": "Olek", "age": 6}),
    )


@pytest.fixture
def add_chore(manager, kids):
    """Dodaj zadanie z wartościami domyślnymi."""

    def add(**changes) -> str:
        chore = {
            "name": "Zmywarka",
            "points": 10,
            "penalty": 4,
            "deduct_missed": True,
            "children": [kids[0]],
            "schedule": "daily",
        }
        return manager.save_item("chores", chore | changes)

    return add
