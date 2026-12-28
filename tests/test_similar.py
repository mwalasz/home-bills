"""Noticing a bill that was entered before."""

import pytest

from custom_components.utility_bills import similar

BILL = {
    "id": "1",
    "status": "confirmed",
    "category": "electricity",
    "provider": "PGE Obrót S.A.",
    "invoice_number": "FV/01/2026",
    "amount": 200.0,
    "currency": "PLN",
    "usage": 150.0,
    "period_start": "2026-01-01",
    "period_end": "2026-01-31",
    "issue_date": "2026-02-03",
    "due_date": "2026-02-17",
}
NO_PERIOD = {"period_start": None, "period_end": None}
NEXT_PERIOD = {"period_start": "2026-02-01", "period_end": "2026-02-28"}
NO_NUMBER = {"invoice_number": None}


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, True),
        # The number is enough, however it is written.
        ({"invoice_number": "fv 01 2026", "amount": 1.0} | NEXT_PERIOD, True),
        ({"provider": "Tauron"}, False),
        ({"category": "gas"}, False),
        # Typed by hand, with less to go by.
        (NO_NUMBER | {"provider": "pge"}, True),
        (NO_NUMBER | {"provider": None}, True),
        (NO_NUMBER | {"period_end": "2026-02-01"}, True),
        (NO_NUMBER | NO_PERIOD, True),
        (NO_NUMBER | NO_PERIOD | {"issue_date": None}, True),
        (NO_NUMBER | NO_PERIOD | {"issue_date": "2026-03-03"}, False),
        # The same amount each month is not the same bill.
        (NO_NUMBER | NEXT_PERIOD, False),
        (NO_NUMBER | {"amount": 201.0}, False),
        (NO_NUMBER | {"currency": "EUR"}, False),
        (NO_NUMBER | {"amount": None}, False),
    ],
)
def test_find(changes, expected) -> None:
    """Compare a new bill with a saved one."""
    assert similar.find({**BILL, "id": None, **changes}, [BILL]) == (
        ["1"] if expected else []
    )


def test_only_other_confirmed_bills() -> None:
    """A bill is not like itself, and drafts do not count yet."""
    assert similar.find(BILL, [BILL, {**BILL, "id": "2", "status": "draft"}]) == []


def test_without_amount() -> None:
    """Bills that count only for their usage are compared by that."""
    bill = BILL | NO_NUMBER | {"amount": None}
    assert similar.find(bill | {"id": None}, [bill]) == ["1"]
    assert similar.find(bill | {"id": None, "usage": 151.0}, [bill]) == []
    assert (
        similar.find(bill | {"id": None, "usage": None}, [bill | {"usage": None}]) == []
    )
