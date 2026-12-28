"""Tell if a bill was entered before. No I/O here."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import Any

from .const import STATUS_CONFIRMED

type Bill = dict[str, Any]

# The start or end of a period is easily read or typed a little differently.
_DAYS_APART = 3


def _plain(text: str | None) -> str:
    """Return only the letters and digits."""
    return "".join(filter(str.isalnum, text or "")).casefold()


def _same_provider(a: Bill, b: Bill) -> bool:
    """Compare names loosely: PGE and PGE Obrót S.A. are the same."""
    one, two = _plain(a.get("provider")), _plain(b.get("provider"))
    return one in two or two in one


def _same_amount(a: Bill, b: Bill) -> bool:
    if a.get("amount") is None and b.get("amount") is None:
        return bool(a.get("usage")) and a["usage"] == b.get("usage")
    return a.get("amount") == b.get("amount") and a["currency"] == b["currency"]


def _near(a: str, b: str) -> bool:
    return abs((date.fromisoformat(a) - date.fromisoformat(b)).days) <= _DAYS_APART


def _same_time(a: Bill, b: Bill) -> bool:
    """Compare the period, or the first date that both bills have."""
    if a.get("period_start") and b.get("period_start"):
        return all(
            a.get(key) and b.get(key) and _near(a[key], b[key])
            for key in ("period_start", "period_end")
        )
    for key in ("issue_date", "due_date"):
        if a.get(key) and b.get(key):
            return a[key] == b[key]
    return False


def _is_similar(a: Bill, b: Bill) -> bool:
    if a.get("category") != b.get("category") or not _same_provider(a, b):
        return False
    number = _plain(a.get("invoice_number"))
    if number and number == _plain(b.get("invoice_number")):
        return True
    return _same_amount(a, b) and _same_time(a, b)


def find(bill: Bill, others: Iterable[Bill]) -> list[str]:
    """Return the ids of confirmed bills that look like this one."""
    return [
        other["id"]
        for other in others
        if other["status"] == STATUS_CONFIRMED
        and other["id"] != bill.get("id")
        and _is_similar(bill, other)
    ]
