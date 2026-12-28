"""Spreading bills over time."""

from __future__ import annotations

import pytest

from custom_components.utility_bills import stats


def bill(bill_id="a", **values):
    """Build a confirmed bill."""
    return {
        "id": bill_id, "status": "confirmed", "category": "electricity", "provider": "P",
        "amount": 60.0, "currency": "PLN", "usage": None, "unit": None, "estimated": False,
        "period_start": None, "period_end": None, "issue_date": None, "due_date": None,
        "created_at": "2026-06-01T00:00:00", **values,
    }  # fmt: skip


def test_bill_is_spread_over_its_days() -> None:
    """A two month bill counts in both months, by days."""
    cost, _ = stats.daily_series(
        [bill(period_start="2026-04-01", period_end="2026-05-30")]
    )
    rows = {row["month"]: row["value"] for row in stats.monthly(cost)}
    assert rows == {"2026-04": pytest.approx(30), "2026-05": pytest.approx(30)}


def test_bill_without_period_counts_on_issue_date() -> None:
    """The issue date stands in for a missing period."""
    cost, _ = stats.daily_series([bill(issue_date="2026-05-10")])
    assert [(r["month"], r["value"]) for r in stats.monthly(cost)] == [("2026-05", 60)]


def test_drafts_do_not_count() -> None:
    """Unconfirmed bills are left out."""
    cost, _ = stats.daily_series([bill(issue_date="2026-05-10", status="draft")])
    assert not cost


def test_metered_bill_replaces_estimated_usage() -> None:
    """Usage is not counted twice, but both amounts were paid."""
    period = {"period_start": "2026-05-01", "period_end": "2026-05-31", "unit": "kWh"}
    cost, usage = stats.daily_series(
        [
            bill("a", usage=100, estimated=True, **period),
            bill("b", usage=130, amount=15.0, **period),
        ]
    )
    assert sum(usage["electricity", "kWh"].values()) == pytest.approx(130)
    assert sum(cost["electricity", "PLN"].values()) == pytest.approx(75)


def test_each_bill_chooses_what_counts() -> None:
    """Cost and usage can be left out separately."""
    period = {"period_start": "2026-05-01", "period_end": "2026-05-31", "unit": "kWh"}
    cost, usage = stats.daily_series(
        [
            bill("a", usage=100, count_cost=False, **period),
            bill("b", usage=70, count_usage=False, **period),
            bill("c", usage=5, count_cost=False, count_usage=False, **period),
        ]
    )
    assert sum(usage["electricity", "kWh"].values()) == pytest.approx(100)
    assert sum(cost["electricity", "PLN"].values()) == pytest.approx(60)


def test_uncounted_usage_does_not_replace_an_estimate() -> None:
    """An estimate stays when the metered bill was left out."""
    period = {"period_start": "2026-05-01", "period_end": "2026-05-31", "unit": "kWh"}
    _, usage = stats.daily_series(
        [
            bill("a", usage=100, estimated=True, **period),
            bill("b", usage=130, count_usage=False, **period),
        ]
    )
    assert sum(usage["electricity", "kWh"].values()) == pytest.approx(100)
