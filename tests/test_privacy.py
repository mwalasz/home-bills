"""Finding and hiding personal details."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from custom_components.utility_bills import documents, privacy

from .samples import EXPECTED, PERSONAL, PERSONAL_WORDS, PUBLIC_WORDS, make_pdf


def covered(words, boxes) -> set[str]:
    """Return the words whose centre is under a box."""
    return {
        word.text.strip(",:")
        for word in words
        for x0, y0, x1, y1 in boxes
        if x0 <= (word.area[0] + word.area[2]) / 2 <= x1
        and y0 <= (word.area[1] + word.area[3]) / 2 <= y1
    }


@pytest.fixture
def bill(tmp_path):
    """Write a bill with invented personal details."""
    path = tmp_path / "bill.pdf"
    path.write_bytes(make_pdf(PERSONAL))
    return path


def test_personal_details_are_found(bill) -> None:
    """The customer is covered, and the seller and the figures are not."""
    _, (words,) = documents.inspect(bill, documents.PDF)
    hidden = covered(words, privacy.find_personal(words))
    assert hidden >= PERSONAL_WORDS
    assert not hidden & PUBLIC_WORDS


@pytest.mark.parametrize("name", EXPECTED)
def test_figures_stay_visible(name, tmp_path) -> None:
    """Nothing that a bill is kept for gets covered."""
    path = tmp_path / "bill.pdf"
    path.write_bytes(make_pdf(EXPECTED[name][0]))
    _, (words,) = documents.inspect(path, documents.PDF)
    hidden = covered(words, privacy.find_personal(words))
    assert not any("," in word or "/" in word or "Sp" in word for word in hidden)


def test_redacted_pdf_has_nothing_underneath(bill, tmp_path) -> None:
    """The copy has black areas and no text or other trace of the original."""
    box = [0.0, 0.1, 0.5, 0.2]
    data, mime = documents.redact(bill, documents.PDF, [[box]])
    assert mime == documents.PDF
    assert b"Zmy" not in data
    copy = tmp_path / "copy.pdf"
    copy.write_bytes(data)
    pages, (left,) = documents.inspect(copy, documents.PDF)
    assert (pages, left) == (1, [])
    image = Image.open(io.BytesIO(documents.render_page(copy, documents.PDF, 0)))
    assert max(image.getpixel((image.width // 4, int(image.height * 0.15)))) < 20
    assert min(image.getpixel((image.width // 4, int(image.height * 0.9)))) > 235


def test_redacted_photo_drops_metadata(tmp_path) -> None:
    """Where a photo was taken does not survive in the copy."""
    path = tmp_path / "photo.jpg"
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    Image.new("RGB", (400, 600), "white").save(path, exif=exif)
    assert b"SecretCamera" in path.read_bytes()
    data, mime = documents.redact(path, "image/jpeg", [[[0.1, 0.1, 0.5, 0.2]]])
    assert mime == "image/jpeg"
    assert b"SecretCamera" not in data
    assert max(Image.open(io.BytesIO(data)).getpixel((120, 90))) < 20


def test_empty_page() -> None:
    """A page without words is fine."""
    assert privacy.find_personal([]) == []
