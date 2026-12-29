"""Keep the bills and their files, and publish what they add up to."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfEnergy, UnitOfVolume
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util import slugify
from homeassistant.util.ulid import ulid_now

from . import documents, parser, privacy, repeat, stats
from .ai import async_read_with_ai
from .const import (
    CATEGORIES,
    CONF_AI_TASK_ENTITY,
    DOMAIN,
    KEEP_NOTHING,
    KEEP_ORIGINAL,
    KEEP_REDACTED,
    SIGNAL_UPDATED,
    SOURCE_AI,
    SOURCE_MANUAL,
    SOURCE_OCR,
    SOURCE_TEXT,
    STATUS_CONFIRMED,
    STATUS_DRAFT,
    UNITS,
)
from .layout import Word, words_to_text

_LOGGER = logging.getLogger(__name__)

# A year outside of this is a typing mistake, such as 0026 for 2026.
_FIRST_YEAR = 2000
_YEARS_AHEAD = 10

type BillsConfigEntry = ConfigEntry[BillManager]

_UNIT_CLASS = {
    UnitOfEnergy.KILO_WATT_HOUR: "energy",
    UnitOfEnergy.GIGA_JOULE: "energy",
    UnitOfVolume.CUBIC_METERS: "volume",
}


def _iso_date(value: Any) -> str:
    return cv.date(value).isoformat()


def _short_text(value: Any) -> str | None:
    return vol.All(str, vol.Length(max=500))(value).strip() or None


_NUMBER = vol.All(vol.Coerce(float), vol.Range(min=-1e9, max=1e9))

# The fields a person can edit.
FIELDS: dict[str, Any] = {
    "category": vol.Any(None, vol.In(CATEGORIES)),
    "provider": vol.Any(None, _short_text),
    "invoice_number": vol.Any(None, _short_text),
    "issue_date": vol.Any(None, _iso_date),
    "due_date": vol.Any(None, _iso_date),
    "period_start": vol.Any(None, _iso_date),
    "period_end": vol.Any(None, _iso_date),
    "amount": vol.Any(None, _NUMBER),
    "currency": vol.All(str, vol.Match(r"^[A-Z]{3}$")),
    "usage": vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=1e9))),
    "unit": vol.Any(None, vol.In(UNITS)),
    "estimated": bool,
    "paid": bool,
    "count_cost": bool,
    "count_usage": bool,
    "note": vol.Any(None, _short_text),
}


# What a draft carries to help the person check it. Dropped when it is saved.
DRAFT_ONLY = ("candidates", "personal", "ai_error")


def _check_years(days: Iterable[str | None]) -> None:
    last = dt_util.now().year + _YEARS_AHEAD
    if any(day and not _FIRST_YEAR <= int(day[:4]) <= last for day in days):
        raise HomeAssistantError("Check the year in the dates")


def _to_text(pages: list[list[Word]]) -> str:
    return "\n\n".join(words_to_text(words) for words in pages)


@dataclass(slots=True)
class _Series:
    """One long-term statistic."""

    category: str
    kind: str
    unit: str
    unit_class: str | None
    days: stats.Daily

    @property
    def statistic_id(self) -> str:
        return f"{DOMAIN}:{self.category}_{self.kind}_{slugify(self.unit)}"

    def fingerprint(self) -> str:
        """Return a value that changes when the days or their values do."""
        return hashlib.sha256(repr(sorted(self.days.items())).encode()).hexdigest()

    def metadata(self) -> StatisticMetaData:
        """Describe the statistic to the recorder."""
        return StatisticMetaData(
            mean_type=StatisticMeanType.NONE,
            has_sum=True,
            name=f"Bills: {self.category} {self.kind}",
            source=DOMAIN,
            statistic_id=self.statistic_id,
            unit_class=self.unit_class,
            unit_of_measurement=self.unit,
        )

    def points(self) -> list[StatisticData]:
        """Return one point a day, without gaps."""
        points: list[StatisticData] = []
        total = 0.0
        day, last = min(self.days), max(self.days)
        while day <= last:
            value = self.days.get(day, 0.0)
            total += value
            points.append(
                StatisticData(
                    start=_day_start(day), state=round(value, 4), sum=round(total, 4)
                )
            )
            day += timedelta(days=1)
        return points


def _day_start(day: date) -> datetime:
    """Return the first full UTC hour of a local day.

    The recorder takes full hours only, but midnight is not one everywhere, for
    example in India.
    """
    start = dt_util.as_utc(
        datetime.combine(day, time.min, dt_util.get_default_time_zone())
    )
    full = start.replace(minute=0, second=0, microsecond=0)
    return full if full == start else full + timedelta(hours=1)


class DuplicateBillError(HomeAssistantError):
    """The same file was uploaded before."""

    def __init__(self, bill_id: str) -> None:
        """Remember which bill has the file."""
        super().__init__("This file has already been uploaded")
        self.bill_id = bill_id


class BillManager:
    """All bills of this Home Assistant."""

    def __init__(self, hass: HomeAssistant, entry: BillsConfigEntry) -> None:
        """Set up the paths. Call async_load before use."""
        self.hass = hass
        self.entry = entry
        self.bills: dict[str, dict[str, Any]] = {}
        # Category to the name of the colour a person chose for it.
        self.colors: dict[str, str] = {}
        self.folder = Path(hass.config.path(DOMAIN))
        self._store: Store[dict[str, Any]] = Store(hass, 1, DOMAIN, private=True)
        # Statistic id to a fingerprint of what was last published under it.
        self._published: dict[str, str] = {}

    async def async_load(self) -> None:
        """Load the stored bills."""
        data = await self._store.async_load() or {}
        self.bills = {bill["id"]: bill for bill in data.get("bills", [])}
        self._published = data.get("published", {})
        self.colors = data.get("colors", {})
        for bill in self.bills.values():
            # Version 0.1.0 had no choice of what counts, and kept every file.
            bill.setdefault("count_cost", True)
            bill.setdefault("count_usage", True)
            bill.setdefault("file_hash", bill["file"] and bill["file"].get("sha256"))

    # --- Files ----------------------------------------------------------------

    def path(self, bill: dict[str, Any]) -> Path:
        """Return where the file of a bill is."""
        return self.folder / f"{bill['id']}{documents.EXTENSIONS[bill['file']['mime']]}"

    def get(self, bill_id: str) -> dict[str, Any]:
        """Return a bill or raise."""
        if (bill := self.bills.get(bill_id)) is None:
            raise HomeAssistantError("This bill no longer exists")
        return bill

    async def async_add_file(self, name: str, data: bytes) -> dict[str, Any]:
        """Store an uploaded file, read it, and return the draft."""
        if (mime := documents.detect_mime(data)) is None:
            raise HomeAssistantError("Only PDF, JPEG, PNG and WebP files can be read")
        digest = await self.hass.async_add_executor_job(
            lambda: hashlib.sha256(data).hexdigest()
        )
        for bill in self.bills.values():
            if bill["file_hash"] == digest:
                raise DuplicateBillError(bill["id"])

        bill = self._new_bill()
        bill["file"] = {
            "name": name[:200],
            "mime": mime,
            "size": len(data),
            "pages": 1,
        }
        # Outlives the file, so that a second upload is still noticed.
        bill["file_hash"] = digest
        path = self.path(bill)

        def _write_and_inspect() -> tuple[int, list[list[Word]]]:
            self.folder.mkdir(mode=0o700, exist_ok=True)
            try:
                path.write_bytes(data)
                return documents.inspect(path, mime)
            except BaseException:
                path.unlink(missing_ok=True)
                raise

        # Claim the file before the first await, so a double upload is caught.
        self.bills[bill["id"]] = bill
        try:
            pages, words = await self.hass.async_add_executor_job(_write_and_inspect)
        except documents.DocumentError as err:
            del self.bills[bill["id"]]
            raise HomeAssistantError(str(err)) from err
        except BaseException:
            del self.bills[bill["id"]]
            raise
        bill["file"]["pages"] = pages

        if entity_id := self.entry.options.get(CONF_AI_TASK_ENTITY):
            try:
                self._apply(
                    bill,
                    await async_read_with_ai(self.hass, entity_id, bill),
                    SOURCE_AI,
                )
            except HomeAssistantError as err:
                bill["ai_error"] = str(err)
        if documents.has_usable_text(_to_text(words)):
            try:
                await self._async_parse(bill, words, SOURCE_TEXT)
            except Exception:  # an odd bill must not be lost, a person can fill it in
                _LOGGER.exception("The text of a bill could not be read")
        await self._async_changed()
        return bill

    async def async_apply_ocr(
        self, bill_id: str, pages: list[list[Word]], keep_fields: bool = False
    ) -> dict[str, Any]:
        """Read a draft again from the words OCR found on its pages.

        With keep_fields, the words only add the values to pick from and the
        areas to hide.
        """
        bill = self.get(bill_id)
        if bill["status"] != STATUS_DRAFT:
            raise HomeAssistantError(
                "Only a bill that is not confirmed can be read again"
            )
        if not keep_fields:
            bill["source"] = None
        await self._async_parse(bill, pages, SOURCE_OCR)
        await self._async_changed()
        return bill

    async def _async_parse(
        self, bill: dict[str, Any], pages: list[list[Word]], source: str
    ) -> None:
        """Find the fields, the values to pick from, and the areas to hide."""

        def _parse() -> tuple[dict[str, Any], dict[str, Any]]:
            text = _to_text(pages)
            tax_id = parser.find_tax_id(text)
            known = self._known_seller(tax_id)
            found = parser.parse_bill(text, known["category"] if known else None)
            if known:
                found["provider"] = known["provider"] or found["provider"]
                found["count_cost"] = known["count_cost"]
                found["count_usage"] = known["count_usage"]
            return found, {
                "candidates": parser.find_candidates(text),
                "personal": [privacy.find_personal(words) for words in pages],
            }

        found, extras = await self.hass.async_add_executor_job(_parse)
        bill.update(extras)
        # Fields that the AI already found stay as they are.
        if bill["source"] is None:
            self._apply(bill, found, source)

    def _known_seller(self, tax_id: str | None) -> dict[str, Any] | None:
        """Return the newest confirmed bill from the same seller."""
        if tax_id is None:
            return None
        matches = [
            bill
            for bill in stats.confirmed(list(self.bills.values()))
            if bill["tax_id"] == tax_id
        ]
        return matches[-1] if matches else None

    @staticmethod
    def _apply(bill: dict[str, Any], found: dict[str, Any], source: str) -> None:
        currency = found.pop("currency", None)
        bill.update(found)
        if currency:
            bill["currency"] = currency
        bill["source"] = source
        # Old bills are usually uploaded to fill in history, not to be paid.
        if due := bill["due_date"]:
            bill["paid"] = due < f"{dt_util.now() - timedelta(days=60):%Y-%m-%d}"

    # --- Changes --------------------------------------------------------------

    def _new_bill(self) -> dict[str, Any]:
        bill: dict[str, Any] = dict.fromkeys(FIELDS)
        bill.update(
            id=ulid_now().lower(),
            status=STATUS_DRAFT,
            created_at=dt_util.utcnow().isoformat(),
            currency=self.hass.config.currency,
            estimated=False,
            paid=False,
            count_cost=True,
            count_usage=True,
            file_hash=None,
            tax_id=None,
            source=None,
            file=None,
        )
        return bill

    async def async_save(
        self,
        bill_id: str | None,
        changes: dict[str, Any],
        keep_file: str = KEEP_ORIGINAL,
        boxes: list[list[privacy.Box]] | None = None,
        months: tuple[str, str] | None = None,
    ) -> dict[str, Any]:
        """Save what a person entered and confirm the bill.

        The file is kept, replaced by a copy with the boxes blacked out, or
        deleted. If that fails, the bill is not saved.

        With months, the first and the last one as YYYY-MM, the bill is also
        copied to each month in between that does not have it yet.
        """
        if bill_id is None:
            bill = self._new_bill()
            bill["source"] = SOURCE_MANUAL
        else:
            bill = dict(self.get(bill_id))
        bill.update(changes)

        if bill["category"] is None or (bill["amount"] is None and bill["count_cost"]):
            raise HomeAssistantError("A bill needs a category and an amount")
        if bool(bill["period_start"]) != bool(bill["period_end"]):
            raise HomeAssistantError("Enter both the start and the end of the period")
        _check_years([*(bill[key] for key in repeat.DATES), *(months or ())])
        if bill["period_start"]:
            days = stats.bill_days(bill | {"issue_date": None, "due_date": None})
            if days is None or days[1] > 800:
                raise HomeAssistantError("The period is not valid")
        elif not bill["issue_date"] and not bill["due_date"]:
            raise HomeAssistantError("Enter a period or an issue date")
        if not bill["usage"]:
            bill["usage"] = bill["unit"] = None
        elif not bill["unit"]:
            raise HomeAssistantError("Choose the unit of the usage")
        try:
            offsets = repeat.offsets(bill, *months) if months else []
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err

        old_path = self.path(bill) if bill["file"] else None
        if bill["file"] and keep_file == KEEP_REDACTED:
            await self._async_redact(bill, boxes or [])
            if bill["id"] not in self.bills:
                # It was deleted while the copy was made.
                paths = (old_path, self.path(bill))
                await self.hass.async_add_executor_job(
                    lambda: [path.unlink(missing_ok=True) for path in paths if path]
                )
                raise HomeAssistantError("This bill no longer exists")
        elif keep_file == KEEP_NOTHING:
            bill["file"] = None

        for key in DRAFT_ONLY:
            bill.pop(key, None)
        bill["status"] = STATUS_CONFIRMED
        self.bills[bill["id"]] = bill
        copies = self._copy(bill, offsets)
        await self._async_changed()
        if old_path and (not bill["file"] or self.path(bill) != old_path):
            await self.hass.async_add_executor_job(
                lambda: old_path.unlink(missing_ok=True)
            )
        return {**bill, "copies": copies}

    def _copy(self, bill: dict[str, Any], offsets: list[int]) -> int:
        """Add copies of a bill in other months, and return how many."""

        def _key(item: dict[str, Any]) -> tuple[Any, ...]:
            return tuple(item[key] for key in ("category", "provider", *repeat.DATES))

        existing = {_key(item) for item in self.bills.values()}
        today = dt_util.now().date().isoformat()
        count = 0
        for months in offsets:
            copy = {
                **bill,
                **repeat.move(bill, months, today),
                "id": ulid_now().lower(),
                "created_at": dt_util.utcnow().isoformat(),
                "source": SOURCE_MANUAL,
                "file": None,
                "file_hash": None,
            }
            if _key(copy) not in existing:
                self.bills[copy["id"]] = copy
                count += 1
        return count

    async def _async_redact(
        self, bill: dict[str, Any], boxes: list[list[privacy.Box]]
    ) -> None:
        if not any(boxes):
            raise HomeAssistantError("Mark at least one area to hide")
        source = self.path(bill)
        file = dict(bill["file"])

        def _replace() -> None:
            data, file["mime"] = documents.redact(source, file["mime"], boxes)
            target = self.path(bill | {"file": file})
            temporary = target.with_suffix(".new")
            try:
                temporary.write_bytes(data)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
            file["size"] = len(data)

        try:
            await self.hass.async_add_executor_job(_replace)
        except Exception as err:  # PDFium, Pillow and the disk can all fail
            raise HomeAssistantError(
                "The copy could not be made, so the bill was not saved"
            ) from err
        # File names often hold a customer or invoice number.
        file["name"] = f"bill{documents.EXTENSIONS[file['mime']]}"
        file["redacted"] = True
        bill["file"] = file

    async def async_find_personal(self, bill_id: str) -> list[list[privacy.Box]]:
        """Return the areas with personal details, for each page."""
        bill = self.get(bill_id)
        if "personal" in bill:
            return bill["personal"]
        if not bill["file"] or bill["file"]["mime"] != documents.PDF:
            return []
        path = self.path(bill)

        def _find() -> list[list[privacy.Box]]:
            _, pages = documents.inspect(path, documents.PDF)
            return [privacy.find_personal(words) for words in pages]

        try:
            return await self.hass.async_add_executor_job(_find)
        except documents.DocumentError as err:
            raise HomeAssistantError(str(err)) from err

    async def async_set_paid(self, bill_id: str, paid: bool) -> None:
        """Mark a bill as paid or not."""
        self.get(bill_id)["paid"] = paid
        await self._async_changed()

    async def async_delete(self, bill_id: str) -> None:
        """Delete a bill and its file."""
        bill = self.get(bill_id)
        del self.bills[bill_id]
        await self._async_changed()
        if bill["file"]:
            path = self.path(bill)
            await self.hass.async_add_executor_job(lambda: path.unlink(missing_ok=True))

    async def _async_changed(self) -> None:
        self.publish_statistics()
        await self._async_store()

    async def _async_store(self) -> None:
        await self._store.async_save(
            {
                "bills": list(self.bills.values()),
                "published": self._published,
                "colors": self.colors,
            }
        )
        async_dispatcher_send(self.hass, SIGNAL_UPDATED)

    async def async_set_colors(self, colors: dict[str, str]) -> None:
        """Remember the colours of the categories. None means the usual ones."""
        self.colors = colors
        await self._async_store()

    # --- Long-term statistics -------------------------------------------------

    def _series(self) -> dict[str, _Series]:
        """Return what to publish, by statistic id."""
        cost, usage = stats.daily_series(self.bills.values())
        series = [
            _Series(category, "cost", currency, None, days)
            for (category, currency), days in cost.items()
        ]
        series.extend(
            _Series(category, "usage", unit, _UNIT_CLASS[unit], days)
            for (category, unit), days in usage.items()
        )
        return {item.statistic_id: item for item in series}

    async def async_restore_statistics(self) -> None:
        """Publish again what the recorder lost, such as with a new database."""
        expected = {
            statistic_id: item.points()[-1]
            for statistic_id, item in self._series().items()
            if statistic_id in self._published
        }

        def _find_lost() -> list[str]:
            lost = []
            for statistic_id, point in expected.items():
                rows = get_last_statistics(
                    self.hass, 1, statistic_id, False, {"sum"}
                ).get(statistic_id)
                if (
                    not rows
                    or rows[0]["start"] != point["start"].timestamp()
                    or abs((rows[0].get("sum") or 0) - point["sum"]) > 0.001
                ):
                    lost.append(statistic_id)
            return lost

        try:
            lost = await get_instance(self.hass).async_add_executor_job(_find_lost)
        except Exception:  # bills work without the statistics
            _LOGGER.exception("The statistics could not be checked")
            return
        if lost:
            for statistic_id in lost:
                self._published.pop(statistic_id, None)
            self.publish_statistics()

    @callback
    def publish_statistics(self) -> None:
        """Rebuild the long-term statistics that changed, one point a day.

        An edited bill can shorten a series, so old points are cleared first.
        The recorder runs these jobs in order.
        """
        series = self._series()
        fingerprints = {key: item.fingerprint() for key, item in series.items()}
        stale = {
            statistic_id
            for statistic_id, fingerprint in self._published.items()
            if fingerprints.get(statistic_id) != fingerprint
        }
        if stale:
            get_instance(self.hass).async_clear_statistics(sorted(stale))
        previous, self._published = self._published, {}

        for statistic_id, item in series.items():
            if previous.get(statistic_id) != fingerprints[statistic_id]:
                try:
                    async_add_external_statistics(
                        self.hass, item.metadata(), item.points()
                    )
                except HomeAssistantError:
                    # Tried again with the next change. Bills matter more.
                    _LOGGER.exception("Could not publish %s", statistic_id)
                    continue
            self._published[statistic_id] = fingerprints[statistic_id]
