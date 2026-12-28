"""Read bill files: type detection, embedded text and page images.

Everything here blocks, so call it from an executor.
"""

from __future__ import annotations

import ctypes
import io
import threading
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageDraw, ImageOps

from .const import MAX_PAGES
from .layout import Word

# PDFium is not thread-safe, not even for two different documents.
_PDFIUM_LOCK = threading.Lock()

PDF = "application/pdf"
EXTENSIONS = {
    PDF: ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}
_MAX_RENDER_SIDE = 2600
_RENDER_DPI = 220
# Steps per point when PDFium maps coordinates, which it does in integers.
_GRID = 100


class DocumentError(Exception):
    """The file cannot be read."""


def detect_mime(data: bytes) -> str | None:
    """Return the type of a supported file from its first bytes."""
    if b"%PDF-" in data[:1024]:
        return PDF
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def inspect(path: Path, mime: str) -> tuple[int, list[list[Word]]]:
    """Check that the file opens. Return its page count and the words in it."""
    if mime != PDF:
        try:
            with Image.open(path) as image:
                image.verify()
        except Exception as err:  # Pillow raises many types for broken files
            raise DocumentError("The image cannot be opened") from err
        return 1, []

    with _PDFIUM_LOCK:
        try:
            pdf = pdfium.PdfDocument(path)
        except pdfium.PdfiumError as err:
            raise DocumentError(
                "The PDF cannot be opened. It may be damaged or password protected"
            ) from err
        try:
            count = min(len(pdf), MAX_PAGES)
            return count, [_page_words(pdf[i]) for i in range(count)]
        finally:
            pdf.close()


def _page_words(page: pdfium.PdfPage) -> list[Word]:
    # Pages can be rotated or cropped, so let PDFium map to the visible page.
    width, height = page.get_size()
    size = (round(width * _GRID), round(height * _GRID))

    def visible(x: float, y: float) -> tuple[float, float]:
        out_x, out_y = ctypes.c_int(), ctypes.c_int()
        pdfium_c.FPDF_PageToDevice(page, 0, 0, *size, 0, x, y, out_x, out_y)
        return out_x.value / _GRID, out_y.value / _GRID

    textpage = page.get_textpage()
    words: list[Word] = []
    current: Word | None = None
    for index in range(textpage.count_chars()):
        code = pdfium_c.FPDFText_GetUnicode(textpage, index)
        char = chr(code) if code else " "
        if char.isspace() or code < 32 or code == 0xFFFE:
            current = None
            continue
        left, bottom, right, top = textpage.get_charbox(index, loose=True)
        (ax, ay), (bx, by) = visible(left, bottom), visible(right, top)
        x0, x1, y0, y1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
        if (
            current is not None
            and abs(current.y1 - y1) < (y1 - y0) * 0.5
            and -1 < x0 - current.x1 < (y1 - y0) * 0.25
        ):
            current.text += char
            current.x1 = max(current.x1, x1)
        else:
            current = Word(char, x0, y0, x1, y1)
            words.append(current)
    for word in words:
        word.area = (
            word.x0 / width,
            word.y0 / height,
            word.x1 / width,
            word.y1 / height,
        )
    return words


def has_usable_text(text: str) -> bool:
    """Tell whether embedded text is good enough to skip OCR."""
    letters = sum(char.isalpha() for char in text)
    digits = sum(char.isdigit() for char in text)
    printable = sum(not char.isspace() for char in text)
    return letters >= 60 and digits >= 10 and (letters + digits) / printable > 0.6


def _render_pdf_page(pdf: pdfium.PdfDocument, number: int) -> tuple[Image.Image, float]:
    """Return a page as an image, and its resolution."""
    page = pdf[number]
    scale = min(_RENDER_DPI / 72, _MAX_RENDER_SIDE / max(page.get_size()))
    return page.render(scale=scale).to_pil().convert("RGB"), scale * 72


def _open_photo(path: Path) -> Image.Image:
    """Return a photo upright, without its metadata such as the location."""
    with Image.open(path) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
    image.thumbnail((_MAX_RENDER_SIDE, _MAX_RENDER_SIDE))
    image.info.clear()
    image.getexif().clear()
    return image


def render_page(path: Path, mime: str, number: int) -> bytes:
    """Return one page as JPEG, upright and at a size that suits OCR."""
    if mime == PDF:
        with _PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(path)
            try:
                if not 0 <= number < min(len(pdf), MAX_PAGES):
                    raise DocumentError("No such page")
                image, _ = _render_pdf_page(pdf, number)
            finally:
                pdf.close()
    else:
        if number != 0:
            raise DocumentError("No such page")
        image = _open_photo(path)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=88)
    return buffer.getvalue()


def redact(path: Path, mime: str, boxes: list[list[list[float]]]) -> tuple[bytes, str]:
    """Return a copy with areas blacked out, and its type.

    The copy is made of page images only. Text, links and metadata of the
    original are not in it, so nothing is left under the black areas.
    """
    images: list[Image.Image] = []
    resolution = 72.0
    if mime == PDF:
        with _PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(path)
            try:
                for number in range(min(len(pdf), MAX_PAGES)):
                    image, resolution = _render_pdf_page(pdf, number)
                    images.append(image)
            finally:
                pdf.close()
    else:
        images.append(_open_photo(path))

    for image, areas in zip(images, boxes, strict=False):
        draw = ImageDraw.Draw(image)
        for x0, y0, x1, y1 in areas:
            draw.rectangle(
                (
                    int(x0 * image.width),
                    int(y0 * image.height),
                    round(x1 * image.width),
                    round(y1 * image.height),
                ),
                fill="black",
            )
    buffer = io.BytesIO()
    if mime == PDF:
        images[0].save(
            buffer,
            "PDF",
            save_all=True,
            append_images=images[1:],
            resolution=resolution,
            quality=85,
        )
        return buffer.getvalue(), PDF
    images[0].save(buffer, "JPEG", quality=88)
    return buffer.getvalue(), "image/jpeg"
