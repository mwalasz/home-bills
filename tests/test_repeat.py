"""Copying a bill to other months."""

from datetime import date

import pytest

from custom_components.utility_bills import repeat, stats

RENT = {
    "period_start": "2026-01-01",
    "period_end": "2026-01-31",
    "issue_date": "2026-01-05",
    "due_date": "2026-01-31",
    "invoice_number": "7/2026",
    "paid": True,
}
TWO_MONTHS = RENT | {"period_start": "2026-02-01", "period_end": "2026-03-31"}


@pytest.mark.parametrize(
    ("bill", "first", "last", "expected"),
    [
        (RENT, "2026-01", "2026-04", [1, 2, 3]),
        (RENT, "2025-11", "2026-02", [-2, -1, 1]),
        (RENT, "2026-06", "2026-06", [5]),
        (RENT, "2026-01", "2026-01", []),
        # A bill for two months goes into every other month.
        (TWO_MONTHS, "2026-01", "2026-08", [2, 4, 6]),
        (TWO_MONTHS, "2026-05", "2026-05", [3]),
        # Without a period, the date of issue tells the month.
        (
            RENT | {"period_start": None, "period_end": None},
            "2026-02",
            "2026-03",
            [1, 2],
        ),
    ],
)
def test_offsets(bill, first, last, expected) -> None:
    """The months to fill."""
    assert repeat.offsets(bill, first, last) == expected


def test_offsets_limits() -> None:
    """A range must make sense."""
    with pytest.raises(ValueError, match="after"):
        repeat.offsets(RENT, "2026-03", "2026-02")
    assert len(repeat.offsets(RENT, "2026-02", "2031-01")) == 60
    with pytest.raises(ValueError, match="60"):
        repeat.offsets(RENT, "2026-02", "2031-02")


def test_move() -> None:
    """Dates stay at the same place in the month, and only the past is paid."""
    copy = repeat.move(RENT, 1, "2026-03-15")
    assert copy == {
        "period_start": "2026-02-01",
        "period_end": "2026-02-28",
        "issue_date": "2026-02-05",
        "due_date": "2026-02-28",
        "invoice_number": None,
        "paid": True,
    }
    assert not repeat.move(RENT, 2, "2026-03-15")["paid"]
    # The end of a short month becomes the end of a longer one.
    february = RENT | {"period_start": "2026-02-01", "period_end": "2026-02-28"}
    assert repeat.move(february, 1, "2026-03-15")["period_end"] == "2026-03-31"
    assert repeat.move(RENT, -1, "2026-03-15")["issue_date"] == "2025-12-05"
    middle = RENT | {"period_start": "2026-01-15", "period_end": "2026-02-14"}
    assert repeat.move(middle, 12, "2026-03-15")["period_end"] == "2027-02-14"


def test_upcoming() -> None:
    """A bill is upcoming until its month begins."""
    assert stats.is_upcoming(RENT, date(2025, 12, 31))
    assert not stats.is_upcoming(RENT, date(2026, 1, 1))


@pytest.mark.parametrize(
    ("due", "paid", "expected"),
    [
        ("2026-01-02", False, True),
        ("2026-01-05", False, True),
        ("2026-01-06", False, False),
        ("2025-12-20", False, True),
        (None, False, False),
        ("2026-01-02", True, False),
    ],
)
def test_unpaid_before_its_month(due, paid, expected) -> None:
    """A rent for January that is due soon has to be paid in December."""
    bill = {**RENT, "due_date": due, "paid": paid}
    assert stats.is_unpaid(bill, date(2025, 12, 29)) is expected
