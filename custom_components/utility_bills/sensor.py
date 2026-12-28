"""Sensors that sum up the bills."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.util import dt as dt_util

from . import stats
from .const import DOMAIN, SIGNAL_UPDATED
from .manager import BillManager, BillsConfigEntry

PARALLEL_UPDATES = 0


@dataclass(slots=True)
class _Data:
    """What a sensor can compute from."""

    bills: list[dict[str, Any]]
    cost: dict[tuple[str, str], stats.Daily]
    currency: str
    today: date
    category: str | None

    def cost_between(self, start: date, end: date) -> float:
        return round(
            sum(
                stats.period_sum(days, start, end)
                for (category, currency), days in self.cost.items()
                if currency == self.currency and self.category in (None, category)
            ),
            2,
        )

    @property
    def counted(self) -> list[dict[str, Any]]:
        """Return the bills that count as cost, without those of later months."""
        return [
            bill
            for bill in self.bills
            if bill["count_cost"] and not stats.is_upcoming(bill, self.today)
        ]

    @property
    def unpaid(self) -> list[dict[str, Any]]:
        """Return the bills to pay, in any currency."""
        return [bill for bill in self.bills if not bill["paid"]]


@dataclass(frozen=True, kw_only=True)
class BillSensorDescription(SensorEntityDescription):
    """Describe a sensor and how to compute it."""

    value: Callable[[_Data], float | date | None]
    money: bool = True


def _next_due(data: _Data) -> date | None:
    dates = [bill["due_date"] for bill in data.unpaid if bill["due_date"]]
    return date.fromisoformat(min(dates)) if dates else None


COMMON: tuple[BillSensorDescription, ...] = (
    BillSensorDescription(
        key="cost_this_year",
        value=lambda d: d.cost_between(date(d.today.year, 1, 1), d.today),
    ),
    BillSensorDescription(
        key="cost_12_months",
        value=lambda d: d.cost_between(d.today - timedelta(days=364), d.today),
    ),
)
OVERALL: tuple[BillSensorDescription, ...] = (
    *COMMON,
    BillSensorDescription(
        key="unpaid",
        value=lambda d: round(
            sum(
                bill["amount"] or 0
                for bill in d.unpaid
                if bill["currency"] == d.currency
                and not stats.is_upcoming(bill, d.today)
            ),
            2,
        ),
    ),
    BillSensorDescription(
        key="next_due",
        device_class=SensorDeviceClass.DATE,
        money=False,
        value=_next_due,
    ),
)
PER_CATEGORY: tuple[BillSensorDescription, ...] = (
    BillSensorDescription(
        key="latest_bill",
        value=lambda d: d.counted[-1]["amount"] if d.counted else None,
    ),
    *COMMON,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BillsConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the overall sensors, and those of a category with its first bill."""
    manager = entry.runtime_data
    async_add_entities(BillSensor(manager, item, None) for item in OVERALL)
    known: set[str] = set()

    @callback
    def _add_categories() -> None:
        used = {bill["category"] for bill in stats.confirmed(manager.bills.values())}
        for category in sorted(used - known):
            known.add(category)
            async_add_entities(
                BillSensor(manager, item, category) for item in PER_CATEGORY
            )

    _add_categories()
    entry.async_on_unload(
        async_dispatcher_connect(hass, SIGNAL_UPDATED, _add_categories)
    )


class BillSensor(SensorEntity):
    """One figure about all bills or one category."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: BillSensorDescription

    def __init__(
        self,
        manager: BillManager,
        description: BillSensorDescription,
        category: str | None,
    ) -> None:
        """Initialize the sensor."""
        self.entity_description = description
        self._manager = manager
        self._category = category
        self._attr_translation_key = description.key
        scope = category or "all"
        self._attr_unique_id = f"{manager.entry.entry_id}_{scope}_{description.key}"
        self._attr_device_info = DeviceInfo(
            entry_type=DeviceEntryType.SERVICE,
            identifiers={(DOMAIN, f"{manager.entry.entry_id}_{scope}")},
            translation_key=scope,
        )
        if description.money:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_suggested_display_precision = 2
        self._refresh()

    async def async_added_to_hass(self) -> None:
        """Follow changes of the bills and the change of day."""

        @callback
        def _update(*_: Any) -> None:
            self._refresh()
            self.async_write_ha_state()

        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_UPDATED, _update)
        )
        self.async_on_remove(
            async_track_time_change(self.hass, _update, hour=0, minute=0, second=5)
        )

    @callback
    def _refresh(self) -> None:
        bills = stats.confirmed(self._manager.bills.values())
        currency = stats.main_currency(bills, self._manager.hass.config.currency)
        if self._category:
            bills = [bill for bill in bills if bill["category"] == self._category]
        cost, _ = stats.daily_series(bills)
        data = _Data(
            bills=bills,
            cost=cost,
            currency=currency,
            today=dt_util.now().date(),
            category=self._category,
        )
        if self.entity_description.money:
            self._attr_native_unit_of_measurement = currency
        self._attr_native_value = self.entity_description.value(data)
        if self.entity_description.key == "latest_bill" and data.counted:
            latest = data.counted[-1]
            self._attr_native_unit_of_measurement = latest["currency"]
            self._attr_extra_state_attributes = {
                key: latest[key]
                for key in (
                    "provider",
                    "period_start",
                    "period_end",
                    "due_date",
                    "usage",
                    "unit",
                    "paid",
                )
            }
