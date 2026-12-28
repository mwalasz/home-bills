"""Find personal details on a bill, so that they can be blacked out.

This only proposes areas. The person checks them before anything is hidden.
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

from .layout import Word, char_width, group_lines
from .parser import COMPANY, PROVIDER_PATTERNS, fold

type Box = list[float]

_ACCOUNT = re.compile(r"(?<!\d)(?:pl ?)?\d{2}(?: ?\d{4}){6}(?!\d)")
_LONG_NUMBER = re.compile(r"(?<!\d)\d{16,}(?!\d)")
_PESEL = re.compile(r"(?<![\d/-])\d{11}(?![\d/-])")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_ID_LABEL = re.compile(
    r"\b(?:(?:nr|numer|kod|id)\.? (?:ewidencyjn\w+ )?(?:klienta|platnika|nabywcy|odbiorcy"
    r"|kontrahenta|umowy|licznika|gazomierza|wodomierza|cieplomierza|ppe|ppg|punktu(?: poboru)?"
    r"|konta|abonenta|lokalu)|(?:licznik|gazomierz|wodomierz) nr|kod ppe|\bppe\b|\bpesel\b"
    r"|(?:customer|account|client|contract|meter|supply)(?: point)? (?:number|no\b\.?|id\b|ref\w*)"
    r"|\bmp[ar]n\b)\s*:?"
)
_PERSON_LABEL = re.compile(
    r"^(?:(?:dane )?(?:nabywc[ay]|odbiorc[ay]|platnik|najemca|lokator|abonent)\b(?! nr)\s*:?"
    r"|(?:klient|uzytkownik|imie i nazwisko|customer(?: name)?|bill(?:ed)? to|account holder"
    r"|name|(?:adres|miejsce)(?: \w+){0,3}|(?:\w+ )?address)\s*(?::|$))"
)
_STOP = re.compile(
    r":|\b(?:faktur|data|termin|okres|razem|rozliczeni|do zap|invoice|date|period|total)"
)
_POSTCODE = re.compile(r"(?<![\d-])\d{2}-\d{3}\s+[a-z]")
_SELLER = re.compile(
    rf"{COMPANY.pattern}|\bnip\b|\bkrs\b|www\.|infolini|\bbank\b|{PROVIDER_PATTERNS}"
)


@dataclass(slots=True)
class _Segment:
    """Words next to each other in one column of a line."""

    words: list[Word]
    text: str = ""

    def __post_init__(self) -> None:
        self.text = fold(" ".join(word.text for word in self.words))

    @property
    def x0(self) -> float:
        return self.words[0].x0

    @property
    def x1(self) -> float:
        return self.words[-1].x1

    @property
    def y(self) -> float:
        return sum((word.y0 + word.y1) / 2 for word in self.words) / len(self.words)

    @property
    def height(self) -> float:
        return max(word.y1 - word.y0 for word in self.words)

    def cut(self, start: int, end: int | None = None) -> list[Word]:
        """Return the words that overlap a span of the text."""
        end = len(self.text) if end is None else end
        found, position = [], 0
        for word in self.words:
            if position < end and position + len(word.text) > start:
                found.append(word)
            position += len(word.text) + 1
        return found


def _valid_pesel(digits: str) -> bool:
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    total = sum(w * int(d) for w, d in zip(weights, digits, strict=False))
    return (10 - total % 10) % 10 == int(digits[10])


def _split(line: list[Word], width: float) -> list[_Segment]:
    groups = [[line[0]]]
    for before, word in itertools.pairwise(line):
        if word.x0 - before.x1 > 1.8 * width:
            groups.append([])
        groups[-1].append(word)
    return [_Segment(group) for group in groups]


def find_personal(words: list[Word]) -> list[Box]:
    """Return boxes, as fractions of the page, around personal details."""
    words = [word for word in words if word.text.strip()]
    if not (lines := group_lines(words)):
        return []
    width = char_width(words)
    rows = [_split(line, width) for line in lines]
    hidden: list[list[Word]] = []

    def neighbours(
        row: int, segment: _Segment, step: int, limit: int
    ) -> list[_Segment]:
        """Return the segments right above or below in the same column."""
        found: list[_Segment] = []
        current = segment
        index = row + step
        while 0 <= index < len(rows) and len(found) < limit:
            near = [
                other
                for other in rows[index]
                if abs(other.x0 - segment.x0) < 4 * width
                and abs(other.y - current.y) < 2.4 * current.height
            ]
            if near:
                current = near[0]
                found.append(current)
            elif abs(rows[index][0].y - current.y) > 2.4 * current.height:
                break
            index += step
        return found

    def is_seller(segments: list[_Segment]) -> bool:
        return any(_SELLER.search(segment.text) for segment in segments)

    names: list[list[str]] = []
    for row, segments in enumerate(rows):
        whole = _Segment(lines[row])
        for pattern in (_ACCOUNT, _LONG_NUMBER, _EMAIL):
            hidden.extend(whole.cut(*m.span()) for m in pattern.finditer(whole.text))
        hidden.extend(
            whole.cut(*m.span())
            for m in _PESEL.finditer(whole.text)
            if _valid_pesel(m[0])
        )

        for index, segment in enumerate(segments):
            following = segments[index + 1 : index + 2]
            below = neighbours(row, segment, 1, 4)

            for label in _ID_LABEL.finditer(segment.text):
                value = re.compile(r"\s*[a-z]{0,3}[\d][\w/.-]*(?: \d[\w/.-]*)*")
                if match := value.match(segment.text, label.end()):
                    hidden.append(segment.cut(*match.span()))
                elif segment.text[label.end() :].strip():
                    continue
                elif following and value.match(following[0].text):
                    hidden.append(following[0].words)
                elif below and value.match(below[0].text):
                    hidden.append(below[0].words)

            if label := _PERSON_LABEL.match(segment.text):
                rest = (
                    segment.cut(label.end())
                    if segment.text[label.end() :].strip()
                    else []
                )
                block = [_Segment(rest)] if rest else []
                if not block and following and not _STOP.search(following[0].text):
                    block = following
                    below = neighbours(row, following[0], 1, 4)
                for other in below:
                    if _STOP.search(other.text) or _ID_LABEL.search(other.text):
                        break
                    block.append(other)
                hidden.extend(other.words for other in block)
                if block:
                    first = [w for w in block[0].text.split() if w.isalpha()]
                    if len(first) >= 2:
                        names.append(first[:2])

            if _POSTCODE.search(segment.text):
                above = neighbours(row, segment, -1, 3)
                if not is_seller([segment, *above, *below[:2]]):
                    block = []
                    for other in above[:2]:
                        if _STOP.search(other.text):
                            break
                        block.append(other)
                    hidden.extend(other.words for other in (segment, *block))

    # The name found in the address block is often repeated elsewhere.
    for line in lines:
        folded = [fold(word.text).strip(",.;:") for word in line]
        for first, last in names:
            for index in range(len(folded) - 1):
                if folded[index : index + 2] in ([first, last], [last, first]):
                    hidden.append(line[index : index + 2])

    return _boxes(lines, {id(word) for group in hidden for word in group}, width)


def _boxes(lines: list[list[Word]], hidden: set[int], width: float) -> list[Box]:
    """Join hidden words that stand side by side into one padded box."""
    runs: list[list[Word]] = []
    for line in lines:
        previous: Word | None = None
        for word in line:
            if id(word) in hidden:
                if previous and word.x0 - previous.x1 <= 1.8 * width:
                    runs[-1].append(word)
                else:
                    runs.append([word])
                previous = word
            else:
                previous = None
    boxes = []
    for run in runs:
        areas = [word.area for word in run if word.area]
        if not areas:
            continue
        x0, y0 = min(a[0] for a in areas), min(a[1] for a in areas)
        x1, y1 = max(a[2] for a in areas), max(a[3] for a in areas)
        box = (x0 - 0.004, y0 - 0.002, x1 + 0.004, y1 + 0.002)
        boxes.append([round(min(1.0, max(0.0, value)), 4) for value in box])
    return boxes
