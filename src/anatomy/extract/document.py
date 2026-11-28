"""Format-independent document model.

Every extractor (PDF, DOCX, plain text) produces the same structure: words with
geometry and typography, grouped into lines in reading order. Coordinates are
in PDF points with a top-left origin. Formats without geometry (DOCX, text)
use synthetic coordinates that preserve order and indentation.
"""

from __future__ import annotations

import itertools
import statistics
from dataclasses import dataclass, field
from functools import cached_property


@dataclass(slots=True)
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    size: float
    bold: bool = False
    italic: bool = False
    smallcaps: bool = False
    color: tuple[int, int, int] | None = None
    page: int = 0

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def height(self) -> float:
        return self.y1 - self.y0


@dataclass(slots=True)
class Segment:
    """A run of words on a line separated from its neighbours by a wide gap
    (e.g. a title on the left and its dates right-aligned on the right)."""

    text: str
    x0: float
    x1: float
    bold: float
    italic: float


@dataclass
class Line:
    words: list[Word]
    page: int
    region: int = 0  # index of the layout region (column/band) on its page
    region_x0: float = 0.0
    region_x1: float = 0.0
    gap_before: float = 0.0  # vertical whitespace above, within the region
    rule_above: bool = False
    rule_below: bool = False
    # Formats without geometry can supply explicit segments (e.g. DOCX tab stops).
    explicit_segments: list[str] | None = None
    style_hint: str | None = None  # e.g. "heading" from a DOCX paragraph style

    @cached_property
    def text(self) -> str:
        if self.explicit_segments is not None:
            return " ".join(s for s in self.explicit_segments if s)
        return " ".join(seg.text for seg in self.segments)

    @cached_property
    def segments(self) -> list[Segment]:
        if self.explicit_segments is not None:
            out = []
            x = self.x0
            for s in self.explicit_segments:
                if s.strip():
                    out.append(Segment(s.strip(), x, x + len(s), self.bold, self.italic))
                x += len(s) + 10
            return out
        return _segment_words(self.words)

    @cached_property
    def x0(self) -> float:
        return min(w.x0 for w in self.words)

    @cached_property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @cached_property
    def y0(self) -> float:
        return min(w.y0 for w in self.words)

    @cached_property
    def y1(self) -> float:
        return max(w.y1 for w in self.words)

    @cached_property
    def size(self) -> float:
        return _weighted_median([(w.size, len(w.text)) for w in self.words])

    @cached_property
    def bold(self) -> float:
        return _char_fraction(self.words, lambda w: w.bold)

    @cached_property
    def italic(self) -> float:
        return _char_fraction(self.words, lambda w: w.italic)

    @cached_property
    def smallcaps(self) -> float:
        return _char_fraction(self.words, lambda w: w.smallcaps)

    @cached_property
    def caps(self) -> float:
        letters = [c for c in self.text if c.isalpha()]
        if not letters:
            return 0.0
        return sum(c.isupper() for c in letters) / len(letters)

    @cached_property
    def accent(self) -> bool:
        """True when most of the text is coloured (not black/grey)."""
        colored = 0
        total = 0
        for w in self.words:
            n = len(w.text)
            total += n
            if w.color and _is_chromatic(w.color):
                colored += n
        return total > 0 and colored / total > 0.6

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def region_width(self) -> float:
        return max(1.0, self.region_x1 - self.region_x0)

    @property
    def indent(self) -> float:
        return self.x0 - self.region_x0

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"Line(p{self.page} r{self.region} {self.text[:60]!r})"


@dataclass(slots=True)
class Link:
    uri: str
    page: int
    bbox: tuple[float, float, float, float] | None = None


@dataclass
class Document:
    kind: str  # "pdf" | "docx" | "txt"
    lines: list[Line]
    links: list[Link] = field(default_factory=list)
    pages: int = 1
    warnings: list[str] = field(default_factory=list)
    layout: list[dict] = field(default_factory=list)  # per-page layout summary
    hidden_text: list[str] = field(default_factory=list)

    @cached_property
    def body_size(self) -> float:
        """Most common font size, weighted by characters."""
        counts: dict[float, int] = {}
        for line in self.lines:
            for w in line.words:
                key = round(w.size * 2) / 2
                counts[key] = counts.get(key, 0) + len(w.text)
        if not counts:
            return 10.0
        return max(counts.items(), key=lambda kv: kv[1])[0]

    @cached_property
    def body_bold(self) -> float:
        total = sum(len(w.text) for ln in self.lines for w in ln.words)
        if not total:
            return 0.0
        return sum(len(w.text) for ln in self.lines for w in ln.words if w.bold) / total

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


def _segment_words(words: list[Word]) -> list[Segment]:
    if not words:
        return []
    segments: list[list[Word]] = [[words[0]]]
    for prev, cur in itertools.pairwise(words):
        gap = cur.x0 - prev.x1
        size = max(1.0, min(prev.size, cur.size))
        if gap > 1.6 * size:
            segments.append([cur])
        else:
            segments[-1].append(cur)
    out = []
    for seg in segments:
        out.append(
            Segment(
                text=" ".join(w.text for w in seg),
                x0=seg[0].x0,
                x1=seg[-1].x1,
                bold=_char_fraction(seg, lambda w: w.bold),
                italic=_char_fraction(seg, lambda w: w.italic),
            )
        )
    return out


def _char_fraction(words, pred) -> float:
    total = sum(len(w.text) for w in words)
    if not total:
        return 0.0
    return sum(len(w.text) for w in words if pred(w)) / total


def _weighted_median(pairs: list[tuple[float, int]]) -> float:
    if not pairs:
        return 0.0
    pairs = sorted(pairs)
    total = sum(w for _, w in pairs)
    acc = 0
    for value, weight in pairs:
        acc += weight
        if acc >= total / 2:
            return value
    return pairs[-1][0]


def _is_chromatic(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    return max(r, g, b) - min(r, g, b) > 40


def median(values, default: float = 0.0) -> float:
    values = list(values)
    return statistics.median(values) if values else default
