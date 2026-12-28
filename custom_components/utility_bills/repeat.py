"""Copy a bill to other months. No I/O here."""

from __future__ import annotations

from calendar import monthrange
from datetime import date
from typing import Any

MAX_MONTHS = 60
DATES = ("period_start", "period_end", "issue_date", "due_date")


def _index(month: str) -> int:
    """Return a number for the month of an ISO date, one higher each month."""
    return int(month[:4]) * 12 + int(month[5:7]) - 1


def _shift(day: str, months: int, keep_end: bool = False) -> str:
    """Move a date by whole months.

    A day the new month lacks becomes its last day. With keep_end, the last day
    of a month stays the last day.
    """
    old = date.fromisoformat(day)
    year, month = divmod(_index(day) + months, 12)
    last = monthrange(year, month + 1)[1]
    is_end = old.day == monthrange(old.year, old.month)[1]
    return date(
        year, month + 1, last if keep_end and is_end else min(old.day, last)
    ).isoformat()


def offsets(bill: dict[str, Any], first: str, last: str) -> list[int]:
    """Return by how many months to move the bill, to fill a range of months.

    The month of the bill itself is left out. A bill for several months is not
    repeated more often than it covers.
    """
    start, end = _index(first), _index(last)
    if start > end:
        raise ValueError("The first month is after the last one")
    if end - start >= MAX_MONTHS:
        raise ValueError("Choose at most 60 months")
    own = _index(bill["period_start"] or bill["issue_date"] or bill["due_date"])
    step = 1
    if bill["period_start"] and start != end:
        days = date.fromisoformat(bill["period_end"]) - date.fromisoformat(
            bill["period_start"]
        )
        step = max(1, round((days.days + 1) / 30.44))
    return [
        month - own
        for month in range(start, end + 1)
        if month != own and (month - own) % step == 0
    ]


def move(bill: dict[str, Any], months: int, today: str) -> dict[str, Any]:
    """Return the fields of a copy that is some months away."""
    moved = {
        key: bill[key] and _shift(bill[key], months, key == "period_end")
        for key in DATES
    }
    day = moved["due_date"] or moved["issue_date"] or moved["period_end"]
    # A paid bill says nothing about those that are not due yet.
    return {**moved, "paid": bill["paid"] and day <= today, "invoice_number": None}
