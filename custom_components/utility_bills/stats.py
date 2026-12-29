"""Cost and usage over time, worked out from confirmed bills. No I/O here."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from .const import SOON_DAYS, STATUS_CONFIRMED

type Bill = dict[str, Any]
type Daily = dict[date, float]


def bill_days(bill: Bill) -> tuple[date, int] | None:
    """Return the first day a bill covers and the number of days."""
    if bill.get("period_start") and bill.get("period_end"):
        start = date.fromisoformat(bill["period_start"])
        end = date.fromisoformat(bill["period_end"])
        if end >= start:
            return start, (end - start).days + 1
    if day := bill.get("issue_date") or bill.get("due_date"):
        return date.fromisoformat(day), 1
    return None


def bill_date(bill: Bill) -> str:
    """Return the date used to order bills."""
    return (
        bill.get("period_end")
        or bill.get("issue_date")
        or bill.get("due_date")
        or bill["created_at"][:10]
    )


def confirmed(bills: Iterable[Bill]) -> list[Bill]:
    """Return the confirmed bills, oldest first."""
    return sorted(
        (bill for bill in bills if bill["status"] == STATUS_CONFIRMED), key=bill_date
    )


def main_currency(bills: Iterable[Bill], preferred: str) -> str:
    """Return the currency to add bills up in.

    That is the preferred one, unless no bill uses it.
    """
    counts = Counter(bill["currency"] for bill in bills)
    if not counts or preferred in counts:
        return preferred
    return max(sorted(counts), key=lambda currency: counts[currency])


def is_upcoming(bill: Bill, today: date) -> bool:
    """Tell if a bill is for a month that has not begun."""
    day = bill.get("issue_date") or bill.get("period_start") or bill.get("due_date")
    return bool(day) and day[:7] > f"{today:%Y-%m}"


def is_unpaid(bill: Bill, today: date) -> bool:
    """Tell if a bill has to be paid now, and not only in a later month."""
    if bill["paid"]:
        return False
    soon = (today + timedelta(days=SOON_DAYS)).isoformat()
    due = bill.get("due_date")
    return bool(due and due <= soon) or not is_upcoming(bill, today)


def _has_usage(bill: Bill) -> bool:
    return bool(bill.get("usage")) and bill.get("count_usage", True)


def _superseded(bills: list[Bill]) -> set[str]:
    """Return ids of estimates whose usage a later, metered bill repeats."""
    covered: dict[tuple[str, str | None, str], set[date]] = defaultdict(set)
    for bill in bills:
        if _has_usage(bill) and not bill.get("estimated") and (days := bill_days(bill)):
            key = (bill["category"], bill.get("provider"), bill["unit"])
            covered[key].update(days[0] + timedelta(i) for i in range(days[1]))
    result = set()
    for bill in bills:
        if _has_usage(bill) and bill.get("estimated") and (days := bill_days(bill)):
            key = (bill["category"], bill.get("provider"), bill["unit"])
            hits = sum(days[0] + timedelta(i) in covered[key] for i in range(days[1]))
            if hits * 2 > days[1]:
                result.add(bill["id"])
    return result


def daily_series(
    bills: Iterable[Bill],
) -> tuple[dict[tuple[str, str], Daily], dict[tuple[str, str], Daily]]:
    """Spread each bill evenly over the days it covers.

    Returns cost by (category, currency) and usage by (category, unit).
    """
    bills = confirmed(bills)
    skip = _superseded(bills)
    cost: dict[tuple[str, str], Daily] = defaultdict(lambda: defaultdict(float))
    usage: dict[tuple[str, str], Daily] = defaultdict(lambda: defaultdict(float))
    for bill in bills:
        if (days := bill_days(bill)) is None:
            continue
        start, count = days
        for offset in range(count):
            day = start + timedelta(offset)
            if bill.get("amount") is not None and bill.get("count_cost", True):
                cost[bill["category"], bill["currency"]][day] += bill["amount"] / count
            if _has_usage(bill) and bill["id"] not in skip:
                usage[bill["category"], bill["unit"]][day] += bill["usage"] / count
    return cost, usage


def monthly(series: dict[tuple[str, str], Daily]) -> list[dict[str, Any]]:
    """Sum daily series into rows of month, category, unit and value."""
    rows = []
    for (category, unit), days in series.items():
        months: dict[str, float] = defaultdict(float)
        for day, value in days.items():
            months[f"{day:%Y-%m}"] += value
        rows.extend(
            {"month": month, "category": category, "unit": unit, "value": round(v, 3)}
            for month, v in months.items()
        )
    return sorted(rows, key=lambda row: (row["month"], row["category"], row["unit"]))


def period_sum(days: Daily, start: date, end: date) -> float:
    """Sum the values from start up to and including end."""
    return sum(value for day, value in days.items() if start <= day <= end)
