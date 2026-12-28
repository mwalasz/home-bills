"""Find the fields of a bill in its text. Understands Polish and English bills."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterator
from datetime import date, timedelta

from .const import CATEGORY_UNITS

# --- Text helpers -----------------------------------------------------------

_FOLD = {"ł": "l", "Ł": "l", "³": "3", "\u00a0": " ", "–": "-", "—": "-", "−": "-"}


def fold(text: str) -> str:
    """Lower-case and strip accents, keeping every character in its place."""
    out = []
    for char in text:
        if (mapped := _FOLD.get(char)) is None:
            mapped = unicodedata.normalize("NFD", char)[0].lower()
        out.append(mapped if len(mapped) == 1 else char)
    return "".join(out)


# --- Dates ------------------------------------------------------------------

_MONTHS = {
    1: r"stycz(?:en|nia)|jan(?:uary)?",
    2: r"lut(?:y|ego)|feb(?:ruary)?",
    3: r"mar(?:zec|ca|ch)?",
    4: r"kwie(?:cien|tnia)|apr(?:il)?",
    5: r"maja?|may",
    6: r"czerw(?:iec|ca)|june?",
    7: r"lip(?:iec|ca)|july?",
    8: r"sierp(?:ien|nia)|aug(?:ust)?",
    9: r"wrzes(?:ien|nia)|sept?(?:ember)?",
    10: r"pazdziernika?|oct(?:ober)?",
    11: r"listopada?|nov(?:ember)?",
    12: r"grud(?:zien|nia)|dec(?:ember)?",
}
_MONTH = "|".join(_MONTHS.values())
_DATE = (
    r"(?:(?<!\d)20\d\d[-./]\d{1,2}[-./]\d{1,2}(?!\d)"
    r"|(?<!\d)\d{1,2}\s?[-./]\s?\d{1,2}\s?[-./]\s?20\d\d(?!\d)"
    rf"|(?<!\d)\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{_MONTH})\.?,?\s+20\d\d(?!\d)"
    rf"|\b(?:{_MONTH})\.?\s+\d{{1,2}},?\s+20\d\d(?!\d))"
)
_DATE_RE = re.compile(_DATE)
_RANGE_RE = re.compile(
    rf"(?:\b(?:od|from)\s+)?({_DATE})\s*(?:r\.?)?\s*(?:-|do|to|until|/)\s*(?:dnia\s+)?({_DATE})"
)
_SHORT_RANGE_RE = re.compile(
    r"(?<![\d.])(\d{1,2})(?:\.(\d{1,2}))?\.?\s*(?:-|do|to)\s*(\d{1,2}\.(\d{1,2})\.(20\d\d))(?!\d)"
)
_MONTH_YEAR_RE = re.compile(
    rf"(?:(?<![\d./-])(0?[1-9]|1[0-2])\s?[./-]\s?(20\d\d)(?!\d)"
    rf"|\b({_MONTH})\s+(20\d\d)(?!\d))"
)


def _month_number(name: str) -> int | None:
    for number, pattern in _MONTHS.items():
        if re.fullmatch(pattern, name):
            return number
    return None


def parse_date(text: str) -> date | None:
    """Parse one date in any of the supported spellings (day first)."""
    text = fold(text).strip()
    try:
        if match := re.fullmatch(r"(20\d\d)[-./](\d{1,2})[-./](\d{1,2})", text):
            return date(*map(int, match.groups()))
        if match := re.fullmatch(
            r"(\d{1,2})\s?[-./]\s?(\d{1,2})\s?[-./]\s?(20\d\d)", text
        ):
            day, month, year = map(int, match.groups())
            if month > 12 >= day:
                day, month = month, day
            return date(year, month, day)
        if (
            match := re.fullmatch(
                r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)\.?,?\s+(20\d\d)", text
            )
        ) and (month := _month_number(match[2])):
            return date(int(match[3]), month, int(match[1]))
        if (match := re.fullmatch(r"([a-z]+)\.?\s+(\d{1,2}),?\s+(20\d\d)", text)) and (
            month := _month_number(match[1])
        ):
            return date(int(match[3]), month, int(match[2]))
    except ValueError:
        pass
    return None


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    following = date(year + month // 12, month % 12 + 1, 1)
    return date(year, month, 1), following - timedelta(days=1)


# --- Numbers ----------------------------------------------------------------

_AMOUNT_RE = re.compile(
    r"(?<![\d.,/])(-\s?)?(\d{1,3}(?:[ .,]\d{3})+|\d+)[.,](\d{2})(?![\d/]|[.,]\d)"
)
_NUMBER = r"(?<![\d.,/])\d{1,3}(?:[ .,]\d{3})+(?:[.,]\d+)?|(?<![\d.,/])\d+(?:[.,]\d+)?"
_UNIT = r"(kwh|mwh|gj|m\s?[3*?°])(?![a-z0-9])"
_USAGE_RE = re.compile(rf"({_NUMBER})\s*{_UNIT}")


def _amounts(line: str) -> list[tuple[int, float]]:
    found = []
    for match in _AMOUNT_RE.finditer(line):
        value = float(f"{re.sub(r'[ .,]', '', match[2])}.{match[3]}")
        found.append((match.start(), -value if match[1] else value))
    return found


def _quantity(text: str, decimal_comma: bool) -> float:
    """Parse a quantity. "1,234" means 1.234 in Polish and 1234 in English."""
    text = text.replace(" ", "")
    decimal, thousands = (",", ".") if decimal_comma else (".", ",")
    if text.count(decimal) > 1:
        text = text.replace(decimal, "")
    elif thousands in text and decimal not in text:
        # Lone wrong separator: a decimal point unless it groups by three.
        head, _, tail = text.rpartition(thousands)
        if len(tail) != 3 or head == "0":
            return float(f"{head.replace(thousands, '')}.{tail}")
    return float(text.replace(thousands, "").replace(decimal, "."))


# --- Label lookup -----------------------------------------------------------


def _after_label(
    lines: list[str], label: str, value: re.Pattern[str]
) -> Iterator[re.Match[str]]:
    """Yield the value that belongs to each occurrence of a label.

    The value is on the same line after the label, or else on one of the next
    lines, in the column nearest to the label.
    """
    label_re = re.compile(label)
    for index, line in enumerate(lines):
        for found in label_re.finditer(line):
            if match := value.search(line, found.end()):
                # Text in between means the value belongs to another label.
                between = line[found.end() : match.start()]
                if len(re.sub(r"[^a-z]", "", between)) <= 14:
                    yield match
                    continue
            for below in lines[index + 1 : index + 3]:
                matches = [
                    m
                    for m in value.finditer(below)
                    if m.start() < found.end() + 12 and m.end() > found.start() - 12
                ]
                if matches:
                    yield min(matches, key=lambda m: abs(m.start() - found.start()))
                    break


def _first_date(lines: list[str], label: str) -> date | None:
    for match in _after_label(lines, label, _DATE_RE):
        if parsed := parse_date(match[0]):
            return parsed
    return None


# "[lt]" and "[o0]" below cover what OCR makes of "ł" and "o.o."

# --- Knowledge about bills --------------------------------------------------

# name, pattern, category hint, weight of the hint
_PROVIDERS: tuple[tuple[str, str, str | None, int], ...] = (
    ("PGE", r"\bpge\b", "electricity", 3),
    ("Tauron", r"\btauron\b", "electricity", 3),
    ("Enea", r"\benea\b", "electricity", 3),
    ("Energa", r"\benerga\b", "electricity", 3),
    ("E.ON", r"\be\.on\b|\beon (?:polska|energia)\b", "electricity", 3),
    ("Stoen Operator", r"\bstoen\b", "electricity", 3),
    ("Fortum", r"\bfortum\b", None, 0),
    ("PGNiG", r"\bpgnig\b", "gas", 5),
    ("myORLEN", r"\bmyorlen\b", "gas", 5),
    ("Polska Spółka Gazownictwa", r"polska spolka gazownictwa", "gas", 2),
    ("Orange", r"\borange polska\b|\borange\.pl\b", "internet", 2),
    ("T-Mobile", r"\bt-mobile\b", "phone", 3),
    ("Play", r"\bp4 sp|\bplay\.pl\b", "phone", 3),
    ("Plus", r"\bpolkomtel\b|\bplus\.pl\b", "phone", 3),
    ("UPC", r"\bupc\b", "internet", 5),
    ("Vectra", r"\bvectra\b", "internet", 5),
    ("Netia", r"\bnetia\b", "internet", 5),
    ("Inea", r"\binea\b", "internet", 5),
    ("Toya", r"\btoya\b", "internet", 5),
    ("Veolia", r"\bveolia\b", "heating", 2),
    ("Aquanet", r"\baquanet\b", "water", 5),
)

# Any known provider, for telling the seller from the customer.
PROVIDER_PATTERNS = "|".join(f"(?:{item[1]})" for item in _PROVIDERS)

_KEYWORDS: dict[str, tuple[tuple[str, int], ...]] = {
    "electricity": (
        (r"energi[aieę] elektryczn", 3),
        (r"energii? czynn", 2),
        (r"\belectric(?:ity|al)?\b", 3),
        (r"\bkwh\b", 1),
        (r"\btaryf\w* g1[1-3]", 2),
    ),
    "gas": (
        (r"paliw[aoe]\w* gazow", 4),
        (r"\bgaz(?:u|em|ie)?\b(?: ziemn\w*)?", 3),
        (r"\bnatural gas\b|\bgas (?:bill|usage|supply|charge)", 4),
        (r"wspolczynnik\w* konwersji", 3),
    ),
    "water": (
        (r"\bwod(?:a|y|e)\b", 3),
        (r"\bscie(?:ki|kow)\b|\bkanalizac", 3),
        (r"\bwodociag", 4),
        (r"\bwater\b|\bsewer|\bwastewater\b", 3),
    ),
    "internet": (
        (r"\binternetu?\b", 2),
        (r"\bswiatlowod|\bbroadband\b|\bfib(?:re|er)\b", 4),
        (r"\btelewizj", 2),
        (r"\b\d+ ?mb(?:it)?/s\b", 3),
    ),
    "phone": (
        (r"uslug\w* telekomunikacyjn", 1),
        (r"\bkomorkow", 3),
        (r"\bmobile (?:plan|phone|service)", 4),
        (r"\bsms\b|\bmms\b|\broaming", 2),
    ),
    "heating": (
        (r"energi\w* cieplna?|\bciepl(?:o|a|em)\b", 3),
        (r"centralne\w* ogrzewani|\bdistrict heating\b|\bheating\b", 3),
        (r"\bgj\b", 2),
    ),
    "waste": (
        (r"\bodpad(?:y|ow|ami)\b", 4),
        (r"\bsmieci\b|\bgarbage\b|\brefuse collection\b|\bwaste (?:collection|fee)", 4),
    ),
    "rent": (
        (r"\bczynsz", 5),
        (r"wspolnot\w* mieszkaniow|spoldzielni\w* mieszkaniow", 4),
        (r"fundusz\w* remontow", 5),
        (r"\bmonthly rent\b|\bservice charge statement\b", 5),
    ),
}

_AMOUNT_LABELS = (
    r"(?:razem|lacznie|ogolem|suma|kwota|naleznosc|pozostaje)\s*(?:naleznosci\s*)?do zap[lt]aty"
    r"|(?:total )?amount (?:due|payable)|total due|balance due|total to pay",
    r"do zap[lt]aty|prosimy o zap[lt]ate|\bplease pay\b",
    r"naleznosc ogolem|kwota (?:naleznosci|faktury|brutto)|wartosc faktury"
    r"|(?:razem|ogolem|suma|wartosc|naleznosc) brutto|grand total|invoice total"
    r"|total incl\w*|this month'?s charges",
)
_TOTAL_LINE = re.compile(r"^\s*(?:razem|ogolem|suma|total)\b")

_ISSUE = (
    r"data wystawienia(?: faktury)?|wystawion[ayeo]\w*(?: w dniu| dnia)?|data faktury"
    r"|invoice date|bill(?:ing)? date|statement date|date of issue|issue date|issued(?: on)?"
)
_DUE = (
    r"termin(?:em)? (?:p[lt]atnosci|zap[lt]aty)|p[lt]atn[ea] do(?: dnia)?|(?:zap[lt]ac|zap[lt]aty) do(?: dnia)?"
    r"|payment due(?: date)?|due date|due by|(?:please )?pay by|due on"
)
_PERIOD = (
    r"okres(?:u|ie)?(?: (?:rozliczeni\w*|abonamentow\w*|obrachunkow\w*|sprzedazy|dostaw\w*"
    r"|uslugi|swiadczenia\w*|faktury))?"
    r"|(?:billing|service|statement|invoice|supply) period|period(?: covered)?"
)
_INVOICE = (
    r"(?:faktur[aye](?: vat)?|rachun(?:ek|ku)|nota)\s*(?:rozliczeniowa|prognozowa|elektroniczna)?"
    r"\s*(?:nr|numer|no)(?![a-z]{2})\.?:?|(?:nr|numer) (?:faktury|rachunku|dokumentu)(?! bank)"
    r"|(?:invoice|bill|statement) (?:number|no\.?|#)"
)
_INVOICE_VALUE = re.compile(
    r"(?:(?<![\w/.-])|(?<=\bnr))(?=[\w/.-]*\d)[a-z0-9][\w/.-]{3,}(?<![.-])"
)

_USAGE_LABEL = r"zuzyci[eau]|zuzyto|\bpobor|\bilosc|\bconsumption\b|\busage\b|\bused\b"
_USAGE_TOTAL = r"razem|ogolem|lacznie|suma\b|calkowit|\btotal\b"
_USAGE_SKIP = re.compile(
    r"sredni|roczn|poprzedni|ubiegl|umown|\baverage\b|\bprevious\b|last year|annual|per day"
)
_ESTIMATED = re.compile(
    r"faktur\w*[^\n]{0,20}prognoz|wg prognozy|wedlug prognozy|zuzyci\w* prognozowan"
    r"|odczyt\w* szacunkow|zuzyci\w* szacunkow|estimated (?:reading|bill|usage|consumption)"
)
_SETTLED = re.compile(r"odczyt\w* rzeczywist|faktura rozliczeniowa|\bactual reading\b")
COMPANY = re.compile(
    r"\bsp\.? ?z ?[o0]\.? ?[o0]\b|\bs\.a\.|\bs\.k\.|\bltd\b|\bplc\b|\binc\b|\bllc\b"
)


def _find_amount(lines: list[str]) -> float | None:
    # Blank out dates so that "15.06" in "15.06.2026" is never an amount.
    lines = [_DATE_RE.sub(lambda m: " " * len(m[0]), line) for line in lines]
    for label in _AMOUNT_LABELS:
        values = [
            _amounts(match.string[match.start() :])[0][1]
            for match in _after_label(lines, label, _AMOUNT_RE)
            if _amounts(match.string[match.start() :])
        ]
        if values := [value for value in values if value]:
            counts = Counter(values)
            return max(counts, key=lambda value: (counts[value], value))
    totals = [
        found[-1][1]
        for line in lines
        if _TOTAL_LINE.match(line) and (found := _amounts(line))
    ]
    return max(totals, default=None)


def _find_period(lines: list[str]) -> tuple[date, date] | None:
    def from_range(match: re.Match[str]) -> tuple[date, date] | None:
        start, end = parse_date(match[1]), parse_date(match[2])
        if start and end and 0 <= (end - start).days <= 800:
            return start, end
        return None

    def from_short(match: re.Match[str]) -> tuple[date, date] | None:
        end = parse_date(match[3])
        start = parse_date(f"{match[1]}.{match[2] or match[4]}.{match[5]}")
        return (start, end) if start and end and start <= end else None

    for match in _after_label(lines, _PERIOD, _RANGE_RE):
        if period := from_range(match):
            return period
    for match in _after_label(lines, _PERIOD, _SHORT_RANGE_RE):
        if period := from_short(match):
            return period
    for match in _after_label(lines, _PERIOD + r"|\bza miesiac\b", _MONTH_YEAR_RE):
        month = int(match[1]) if match[1] else _month_number(match[3])
        if month:
            return _month_bounds(int(match[2] or match[4]), month)
    for line in lines:
        for match in _RANGE_RE.finditer(line):
            if (period := from_range(match)) and (period[1] - period[0]).days >= 5:
                return period
    return None


def _uses_decimal_comma(text: str) -> bool:
    return len(re.findall(r"\d,\d{2}(?!\d)", text)) >= len(
        re.findall(r"\d\.\d{2}(?![\d.])", text)
    )


def _normalise(value: float, unit: str) -> tuple[float, str]:
    """Return the value in one of the units the integration knows."""
    if unit == "mwh":
        value, unit = value * 1000, "kwh"
    return round(value, 3), {"kwh": "kWh", "gj": "GJ"}.get(unit, "m³")


def _table_cells(
    lines: list[str], index: int
) -> Iterator[tuple[tuple[int, re.Match[str]], str]]:
    """Yield the number below a column header such as "Zużycie [kWh]"."""
    for header in re.finditer(rf"(?:{_USAGE_LABEL})\W*{_UNIT}", lines[index]):
        for row in range(index + 1, min(index + 4, len(lines))):
            cells = [
                m
                for m in re.finditer(_NUMBER, lines[row])
                if m.start() < header.end() and m.end() > header.start()
            ]
            if cells and not _DATE_RE.search(lines[row], max(0, cells[0].start() - 6)):
                yield (row, cells[0]), header[1]
                break


def _find_usage(
    lines: list[str], category: str | None, decimal_comma: bool
) -> tuple[float, str] | None:
    units = CATEGORY_UNITS.get(category or "", ())
    if not units:
        return None
    total: dict[str, list[float]] = {}
    labelled: dict[str, list[float]] = {}
    zoned: dict[str, list[float]] = {}
    other: dict[str, list[float]] = {}

    def add(target: dict[str, list[float]], value: float, unit: str) -> None:
        value, name = _normalise(value, unit)
        if value > 0:
            target.setdefault(name, []).append(value)

    for index, line in enumerate(lines):
        if _USAGE_SKIP.search(line):
            continue
        has_label = re.search(_USAGE_LABEL, line) is not None
        found = list(_USAGE_RE.finditer(line))
        for match in found:
            if has_label and re.search(_USAGE_TOTAL, line):
                target = total
            elif has_label:
                target = labelled
            else:
                target = other
            value = _quantity(match[1], decimal_comma)
            add(target, value, match[2])
            if re.search(r"stref|dzien|noc|szczyt|\bday\b|\bnight\b|\bpeak\b", line):
                add(zoned, value, match[2])
        if found or not has_label:
            continue
        for (_, cell), unit in _table_cells(lines, index):
            add(labelled, _quantity(cell[0], decimal_comma), unit)

    for unit in units:
        if values := total.get(unit):
            return max(values), unit
        zones = zoned.get(unit, [])
        if len(zones) == 2 and max(labelled.get(unit, [0])) <= max(zones):
            return round(sum(zones), 3), unit
        if values := labelled.get(unit):
            return max(values), unit
        if values := other.get(unit):
            counts = Counter(values)
            return max(counts, key=lambda value: (counts[value], value)), unit
    return None


def _find_provider(
    lines: list[str], originals: list[str]
) -> tuple[str | None, str | None, int]:
    text = "\n".join(lines)
    best: tuple[int, tuple[str, str, str | None, int]] | None = None
    for provider in _PROVIDERS:
        count = len(re.findall(provider[1], text))
        if count and (best is None or count > best[0]):
            best = (count, provider)
    if best:
        name, _, category, weight = best[1]
        return name, category, weight
    for line, original in zip(lines, originals, strict=True):
        if match := COMPANY.search(line):
            start = line.rfind("  ", 0, match.start()) + 1
            end = line.find("  ", match.end())
            name = original[start : end if end != -1 else None].strip(" ,;:|")
            name = re.sub(
                r"^(?:sprzedawca|wystawca|dostawca|seller|supplier)\s*:?\s*",
                "",
                name,
                flags=re.IGNORECASE,
            )
            name = re.sub(r"\b[o0]\.( ?)[o0]\b", r"o.\1o", name)
            return name[:80] or None, None, 0
    return None, None, 0


def _find_category(text: str, hint: str | None, hint_weight: int) -> str | None:
    scores: Counter[str] = Counter()
    if hint:
        scores[hint] += hint_weight
    for category, keywords in _KEYWORDS.items():
        for pattern, weight in keywords:
            scores[category] += weight * min(len(re.findall(pattern, text)), 4)
    category, score = scores.most_common(1)[0]
    return category if score >= 3 else None


def find_tax_id(text: str) -> str | None:
    """Return the first valid Polish tax number (NIP), which is the seller's."""
    for match in re.finditer(
        r"\bnip\b\D{0,12}(\d{3}[- ]?\d{2,3}[- ]?\d{2}[- ]?\d{2,3})(?!\d)", fold(text)
    ):
        digits = re.sub(r"\D", "", match[1])
        if len(digits) != 10:
            continue
        weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
        checksum = sum(w * int(d) for w, d in zip(weights, digits, strict=False)) % 11
        if checksum == int(digits[9]):
            return digits
    return None


def _find_currency(text: str) -> str | None:
    counts = {
        "PLN": len(re.findall(r"\bz[lt]\b|\bpln\b", text)),
        "EUR": len(re.findall(r"€|\beur\b", text)),
        "GBP": len(re.findall(r"£|\bgbp\b", text)),
        "USD": len(re.findall(r"\$|\busd\b", text)),
        "CZK": len(re.findall(r"\bkc\b|\bczk\b", text)),
    }
    currency = max(counts, key=lambda code: counts[code])
    return currency if counts[currency] else None


def _label_for(
    lines: list[str], originals: list[str], row: int, start: int, end: int
) -> str:
    """Return the words that say what a value is: before it, or else above it."""

    def clean(text: str) -> str:
        parts = [part.strip(" :;|-") for part in re.split(r"\s{2,}", text)]
        parts = [part for part in parts if sum(char.isalpha() for char in part) >= 3]
        return parts[0][:60] if parts else ""

    if label := clean(originals[row][:start]):
        return label
    for above in range(row - 1, max(row - 3, -1), -1):
        segments = [
            match
            for match in re.finditer(r"\S+(?: \S+)*", lines[above])
            if match.start() < end + 4 and match.end() > start - 4
        ]
        for match in segments:
            if label := clean(originals[above][match.start() : match.end()]):
                return label
    return ""


def find_candidates(text: str) -> dict[str, list[dict[str, object]]]:
    """List the amounts and usage values on a bill, for a person to pick from."""
    originals = [line for line in text.splitlines() if line.strip()]
    lines = [fold(line) for line in originals]
    decimal_comma = _uses_decimal_comma("\n".join(lines))
    amounts: dict[tuple[float, str], dict[str, object]] = {}
    usages: dict[tuple[float, str, str], dict[str, object]] = {}

    def add_usage(row: int, start: int, end: int, number: str, unit: str) -> None:
        value, name = _normalise(_quantity(number, decimal_comma), unit)
        if value > 0:
            label = _label_for(lines, originals, row, start, end)
            usages.setdefault(
                (value, name, label), {"value": value, "unit": name, "label": label}
            )

    for row, full in enumerate(lines):
        line = _DATE_RE.sub(lambda m: " " * len(m[0]), full)
        measured = list(_USAGE_RE.finditer(line))
        for match in measured:
            add_usage(row, *match.span(), match[1], match[2])
        for cell, unit in _table_cells(lines, row) if not measured else ():
            add_usage(cell[0], cell[1].start(), cell[1].end(), cell[1][0], unit)
        for start, value in _amounts(line):
            if not value or any(m.start() <= start < m.end() for m in measured):
                continue
            label = _label_for(lines, originals, row, start, start + 4)
            amounts.setdefault((value, label), {"value": value, "label": label})
    return {
        "amounts": list(amounts.values())[:20],
        "usages": list(usages.values())[:20],
    }


def parse_bill(text: str, known_category: str | None = None) -> dict[str, object]:
    """Return the fields found in the text of a bill. Unknown ones are None."""
    originals = [line for line in text.splitlines() if line.strip()]
    lines = [fold(line) for line in originals]
    folded = "\n".join(lines)
    decimal_comma = _uses_decimal_comma(folded)

    provider, hint, weight = _find_provider(lines, originals)
    category = known_category or _find_category(folded, hint, weight)
    period = _find_period(lines)
    usage = _find_usage(lines, category, decimal_comma)

    invoice_number = None
    for match in _after_label(lines, _INVOICE, _INVOICE_VALUE):
        if not _DATE_RE.fullmatch(match[0]):
            original = originals[lines.index(match.string)]
            invoice_number = original[match.start() : match.end()]
            break

    issue = _first_date(lines, _ISSUE) or _first_date(lines, r"\bz dnia\b|\bdated\b")
    due = _first_date(lines, _DUE)
    return {
        "category": category,
        "provider": provider,
        "tax_id": find_tax_id(text),
        "invoice_number": invoice_number,
        "issue_date": issue.isoformat() if issue else None,
        "due_date": due.isoformat() if due else None,
        "period_start": period[0].isoformat() if period else None,
        "period_end": period[1].isoformat() if period else None,
        "amount": _find_amount(lines),
        "currency": _find_currency(folded),
        "usage": usage[0] if usage else None,
        "unit": usage[1] if usage else None,
        "estimated": bool(_ESTIMATED.search(folded) and not _SETTLED.search(folded)),
    }
