"""Sensory z saldami i zadaniami dzieci."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import ChoresConfigEntry
from .const import DOMAIN, SIGNAL_UPDATE
from .manager import ChoresManager


@dataclass(frozen=True, kw_only=True)
class ChildSensorDescription(SensorEntityDescription):
    """Opis sensora dziecka."""

    value: Callable[[ChoresManager, str], Any]


def _remaining(manager: ChoresManager, child_id: str) -> int:
    return sum(item["status"] == "todo" for item in manager.today_items(child_id))


SENSORS = (
    ChildSensorDescription(
        key="points",
        translation_key="points",
        icon="mdi:star-circle",
        native_unit_of_measurement="pkt",
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda m, c: m.data["children"][c]["points"],
    ),
    ChildSensorDescription(
        key="money",
        translation_key="money",
        icon="mdi:piggy-bank",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value=lambda m, c: m.data["children"][c]["money"],
    ),
    ChildSensorDescription(
        key="screen_time",
        translation_key="screen_time",
        icon="mdi:cellphone-clock",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        state_class=SensorStateClass.MEASUREMENT,
        value=lambda m, c: m.data["children"][c]["screen_minutes"],
    ),
    ChildSensorDescription(
        key="chores_left",
        translation_key="chores_left",
        icon="mdi:broom",
        state_class=SensorStateClass.MEASUREMENT,
        value=_remaining,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ChoresConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Dodawaj i usuwaj sensory razem z dziećmi."""
    manager = entry.runtime_data
    known: set[str] = set()

    @callback
    def sync() -> None:
        registry = dr.async_get(hass)
        children = manager.data["children"]
        for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
            child_id = next(i[1] for i in device.identifiers if i[0] == DOMAIN)
            if child_id == entry.entry_id:
                continue
            if child_id not in children:
                registry.async_remove_device(device.id)
            elif device.name != children[child_id]["name"]:
                registry.async_update_device(device.id, name=children[child_id]["name"])
        new = [child_id for child_id in children if child_id not in known]
        known.clear()
        known.update(children)
        if new:
            async_add_entities(
                ChildSensor(manager, child_id, description)
                for child_id in new
                for description in SENSORS
            )

    async_add_entities([PendingSensor(manager, entry.entry_id)])
    sync()
    entry.async_on_unload(async_dispatcher_connect(hass, SIGNAL_UPDATE, sync))


class ChoresSensor(SensorEntity):
    """Wspólna część sensorów."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: ChoresManager) -> None:
        """Zapamiętaj źródło danych."""
        self.manager = manager

    async def async_added_to_hass(self) -> None:
        """Odświeżaj stan po każdej zmianie."""
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATE, self._refresh)
        )

    @callback
    def _refresh(self) -> None:
        self.async_write_ha_state()


class ChildSensor(ChoresSensor):
    """Sensor jednego dziecka."""

    entity_description: ChildSensorDescription

    def __init__(
        self, manager: ChoresManager, child_id: str, description: ChildSensorDescription
    ) -> None:
        """Utwórz sensor."""
        super().__init__(manager)
        self.entity_description = description
        self.child_id = child_id
        self._attr_unique_id = f"{child_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, child_id)},
            name=manager.data["children"][child_id]["name"],
            manufacturer="Obowiązki domowe",
            entry_type=DeviceEntryType.SERVICE,
        )
        if description.key == "money":
            self._attr_native_unit_of_measurement = manager.hass.config.currency

    @callback
    def _refresh(self) -> None:
        if self.child_id in self.manager.data["children"]:
            super()._refresh()

    @property
    def native_value(self) -> Any:
        """Wartość sensora."""
        return self.entity_description.value(self.manager, self.child_id)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Lista zadań na dziś albo wiek dziecka."""
        if self.entity_description.key == "chores_left":
            return {
                "chores": [
                    {key: item[key] for key in ("name", "emoji", "status", "points")}
                    for item in self.manager.today_items(self.child_id)
                ]
            }
        if self.entity_description.key == "points":
            return {"age": self.manager.data["children"][self.child_id]["age"]}
        return None


class PendingSensor(ChoresSensor):
    """Ile spraw czeka na decyzję rodzica."""

    _attr_translation_key = "pending"
    _attr_icon = "mdi:account-check"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, manager: ChoresManager, entry_id: str) -> None:
        """Utwórz sensor."""
        super().__init__(manager)
        self._attr_unique_id = f"{entry_id}_pending"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name="Obowiązki domowe",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def native_value(self) -> int:
        """Liczba oczekujących spraw."""
        return self.manager.pending_count()
