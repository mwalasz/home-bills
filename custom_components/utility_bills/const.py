"""Constants for the Home Bills integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "utility_bills"
VERSION: Final = "0.6.0"

CONF_ADMIN_ONLY: Final = "admin_only"
CONF_AI_TASK_ENTITY: Final = "ai_task_entity"
CONF_KEEP_FILE: Final = "keep_file"

DEFAULT_ADMIN_ONLY: Final = True

# What happens to the uploaded file when a bill is saved.
KEEP_ORIGINAL: Final = "original"
KEEP_REDACTED: Final = "redacted"
KEEP_NOTHING: Final = "nothing"
KEEP_FILE_CHOICES: Final = (KEEP_ORIGINAL, KEEP_REDACTED, KEEP_NOTHING)
DEFAULT_KEEP_FILE: Final = KEEP_REDACTED

CATEGORIES: Final = (
    "electricity",
    "gas",
    "water",
    "internet",
    "heating",
    "waste",
    "rent",
    "phone",
    "other",
)

# Colours to choose from. The panel has a light and a dark shade of each.
COLORS: Final = (
    "blue",
    "sky",
    "teal",
    "green",
    "lime",
    "yellow",
    "orange",
    "brown",
    "red",
    "pink",
    "purple",
    "gray",
)
DEFAULT_COLORS: Final[dict[str, str]] = {
    "electricity": "blue",
    "gas": "orange",
    "water": "sky",
    "internet": "yellow",
    "heating": "red",
    "waste": "green",
    "rent": "purple",
    "phone": "pink",
    "other": "gray",
}

# Units a category can be metered in, the preferred one first.
CATEGORY_UNITS: Final[dict[str, tuple[str, ...]]] = {
    "electricity": ("kWh",),
    "gas": ("m³", "kWh"),
    "water": ("m³",),
    "heating": ("GJ", "kWh"),
}
UNITS: Final = ("kWh", "m³", "GJ")

STATUS_DRAFT: Final = "draft"
STATUS_CONFIRMED: Final = "confirmed"

SOURCE_TEXT: Final = "text"
SOURCE_OCR: Final = "ocr"
SOURCE_AI: Final = "ai"
SOURCE_MANUAL: Final = "manual"

# Bills due within this many days are due soon. The page has the same number.
SOON_DAYS: Final = 7

MAX_FILE_SIZE: Final = 25 * 1024 * 1024
MAX_PAGES: Final = 10

SIGNAL_UPDATED: Final = f"{DOMAIN}_updated"
