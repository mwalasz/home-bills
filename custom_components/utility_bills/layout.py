"""Turn positioned words into text that keeps the columns of the page.

Bills put labels and values in columns. Keeping the horizontal position of each
word lets the parser look for a value right below its label.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median


@dataclass(slots=True)
class Word:
    """A word and its box, with y growing down the page."""

    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    # Where the word is on the page image, as fractions of its size.
    area: tuple[float, float, float, float] | None = None


def char_width(words: list[Word]) -> float:
    """Return the typical width of a character."""
    return median((w.x1 - w.x0) / len(w.text) for w in words) or 1.0


def group_lines(words: list[Word]) -> list[list[Word]]:
    """Group the words of a page into lines, each sorted from left to right."""
    lines: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.y0 + w.y1) / 2):
        center = (word.y0 + word.y1) / 2
        for line in reversed(lines[-4:]):
            anchor = line[0]
            if anchor.y0 < center < anchor.y1:
                line.append(word)
                break
        else:
            lines.append([word])
    for line in lines:
        line.sort(key=lambda w: w.x0)
    return lines


def words_to_text(words: list[Word]) -> str:
    """Lay the words of one page out as monospaced text."""
    words = [word for word in words if word.text.strip()]
    if not words:
        return ""
    width = char_width(words)
    left = min(w.x0 for w in words)

    rendered = []
    for line in group_lines(words):
        out = ""
        previous: Word | None = None
        for word in line:
            column = round((word.x0 - left) / width)
            if previous is None:
                out = " " * column
            else:
                # Two spaces or more mean "a different column".
                gap = word.x0 - previous.x1
                minimum = 2 if gap > 1.8 * width else 1
                wide = gap > 4 * width
                out += " " * (max(minimum, column - len(out)) if wide else minimum)
            out += word.text
            previous = word
        rendered.append(out.rstrip())
    return "\n".join(rendered)
