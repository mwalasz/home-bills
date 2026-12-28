"""Reading fields from bills."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.utility_bills import documents, parser
from custom_components.utility_bills.layout import words_to_text

from .samples import EXPECTED, make_pdf


@pytest.mark.parametrize("name", EXPECTED)
def test_pdf_bill(name, tmp_path) -> None:
    """Every field of a PDF bill is found."""
    items, expected = EXPECTED[name]
    path = tmp_path / "bill.pdf"
    path.write_bytes(make_pdf(items))
    pages, words = documents.inspect(path, documents.PDF)
    text = words_to_text(words[0])
    assert pages == 1
    assert documents.has_usable_text(text)
    found = parser.parse_bill(text)
    assert {key: found[key] for key in expected} == expected
    assert found["estimated"] is False


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("15.06.2026", date(2026, 6, 15)),
        ("2026-06-15", date(2026, 6, 15)),
        ("15 czerwca 2026", date(2026, 6, 15)),
        ("1st June 2026", date(2026, 6, 1)),
        ("June 5, 2026", date(2026, 6, 5)),
        ("31.02.2026", None),
        ("hello", None),
    ],
)
def test_parse_date(text, expected) -> None:
    """Dates in all supported spellings."""
    assert parser.parse_date(text) == expected


@pytest.mark.parametrize(
    ("text", "comma", "expected"),
    [
        ("1 234,5", True, 1234.5),
        ("12,345", True, 12.345),
        ("1.234", True, 1234.0),
        ("0.234", True, 0.234),
        ("1,234", False, 1234.0),
        ("1,204.5", False, 1204.5),
        ("186", True, 186.0),
    ],
)
def test_quantity(text, comma, expected) -> None:
    """Thousands and decimals depend on the language."""
    assert parser._quantity(text, comma) == expected


def test_two_zones_are_added() -> None:
    """Day and night usage of a G12 tariff make one total."""
    found = parser.parse_bill(
        "Energia elektryczna G12\n"
        "Zużycie strefa dzienna 120 kWh\n"
        "Zużycie strefa nocna 80 kWh\n"
        "Do zapłaty 210,50 zł"
    )
    assert (found["usage"], found["unit"], found["amount"]) == (200, "kWh", 210.5)


def test_forecast_is_marked() -> None:
    """A forecast invoice is recognised."""
    found = parser.parse_bill(
        "Faktura prognozowa nr 1/2026\nEnergia elektryczna wg prognozy 150 kWh\n"
        "Kwota do zapłaty 120,00 zł"
    )
    assert found["estimated"] is True


def test_date_is_never_an_amount() -> None:
    """The date between the label and the amount is skipped."""
    found = parser.parse_bill("Do zapłaty do 15.06.2026: 1 099,90 zł")
    assert found["amount"] == 1099.9


def test_unknown_text() -> None:
    """Text that is not a bill gives no made-up fields."""
    found = parser.parse_bill("A letter with nothing useful in it")
    assert not any(value for value in found.values())


def test_empty_text() -> None:
    """No text at all is fine too."""
    assert parser.parse_bill("")["amount"] is None


def test_ocr_slips() -> None:
    """Letters that OCR often confuses do not hide the fields."""
    found = parser.parse_bill(
        "Prad Domowy Sp. z 0.0.      Faktura VAT nrE/0012345/06/2026\n"
        "Rozliczenie za energie elektryczna\n"
        "Zuzycie: 412 kWh\n"
        "Termin ptatnosci      Do zaptaty\n"
        "22.06.2026            423,17 zt"
    )
    assert found["provider"] == "Prad Domowy Sp. z o.o."
    assert found["invoice_number"] == "E/0012345/06/2026"
    assert (found["amount"], found["currency"]) == (423.17, "PLN")
    assert found["due_date"] == "2026-06-22"


def test_ocr_cubic_metres() -> None:
    """OCR rarely gets the superscript of m³ right."""
    found = parser.parse_bill(
        "Paliwo gazowe\nZużycie gazu: 186 m?\nDo zapłaty 10,00 zł"
    )
    assert (found["usage"], found["unit"]) == (186, "m³")


def test_candidates() -> None:
    """Every amount and usage is offered, with the words that describe it."""
    found = parser.find_candidates(
        "Opis                 Zużycie [kWh]     Brutto\n"
        "Strefa dzienna       120               96,40\n"
        "Strefa nocna         80                41,10\n"
        "Okres 01.05.2026 - 31.05.2026\n"
        "Do zapłaty           137,50 zł\n"
        "Zużycie gazu         21,00 m3"
    )
    amounts = [(item["label"], item["value"]) for item in found["amounts"]]
    assert ("Strefa dzienna", 96.4) in amounts
    assert ("Strefa nocna", 41.1) in amounts
    assert ("Do zapłaty", 137.5) in amounts
    assert len(amounts) == 3
    assert {"value": 21.0, "unit": "m³", "label": "Zużycie gazu"} in found["usages"]
    assert found["usages"][0]["value"] == 120
