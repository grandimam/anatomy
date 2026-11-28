"""Reading-order reconstruction for PDF pages.

Resumes mix full-width bands (name/contact header) with multi-column bodies
(sidebars). Most open-source parsers read PDF text in content-stream order or
plain top-to-bottom, which interleaves sidebar and main-column lines. We find
column gutters directly from word geometry:

1. Rasterise word boxes onto a coarse occupancy grid.
2. A gutter is a vertical strip that is empty over a tall, contiguous run of
   rows, with substantial text density on both sides.
3. Split the page into bands (above / below the gutter run) and columns, and
   recurse to catch nested structure (e.g. three columns).

A right-aligned date column is not a text column: its side is sparse and
date-like, so it fails the density test and stays on the same line as the
title it belongs to (as a separate segment).
"""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

import numpy as np

from anatomy.extract.document import Line, Word, median
from anatomy.extract.pdf import RawPage, Rule

_RES = 2.0  # grid resolution in points
_DATEISH = re.compile(
    r"^(?:\d{1,2}[/.-])?(?:19|20)\d{2}$|^(?:present|current|now|to|-|–|—|remote|hybrid)$|"
    r"^(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?,?$|^[A-Z]{2}$|^\(.*\)$",
    re.IGNORECASE,
)


@dataclass
class Region:
    words: list[Word]
    x0: float
    x1: float
    column: bool = False  # part of a multi-column split


def build_lines(pages: list[RawPage]) -> tuple[list[Line], list[dict]]:
    lines: list[Line] = []
    layout: list[dict] = []
    for page in pages:
        words = page.words
        if not words:
            layout.append({"page": page.index, "regions": 0, "columns": 1})
            continue
        regions = _split(words, depth=0)
        n_columns = max(1, len({round(r.x0 / 20) for r in regions if r.column}))
        layout.append(
            {
                "page": page.index,
                "regions": len(regions),
                "columns": n_columns,
                "column_bounds": [
                    [round(r.x0, 1), round(r.x1, 1)] for r in regions if r.column
                ],
            }
        )
        for ri, region in enumerate(regions):
            region_lines = _group_lines(region.words)
            prev = None
            for ln in region_lines:
                ln.page = page.index
                ln.region = ri
                ln.region_x0 = region.x0
                ln.region_x1 = region.x1
                ln.gap_before = (ln.y0 - prev.y1) if prev else 99.0
                _attach_rules(ln, page.rules)
                prev = ln
            lines.extend(region_lines)
    lines = _strip_running_headers(lines, pages)
    return lines, layout


# --------------------------------------------------------------------------- columns


def _split(words: list[Word], depth: int) -> list[Region]:
    x0 = min(w.x0 for w in words)
    x1 = max(w.x1 for w in words)
    if depth >= 3 or len(words) < 12:
        return [Region(words, x0, x1)]
    gutter = _find_gutter(words)
    if gutter is None:
        return [Region(words, x0, x1)]
    gx0, gx1, ya, yb = gutter
    gmid = (gx0 + gx1) / 2
    above = [w for w in words if w.yc < ya]
    below = [w for w in words if w.yc > yb]
    middle = [w for w in words if ya <= w.yc <= yb]
    left = [w for w in middle if (w.x0 + w.x1) / 2 < gmid]
    right = [w for w in middle if (w.x0 + w.x1) / 2 >= gmid]
    out: list[Region] = []
    if above:
        out.extend(_split(above, depth + 1))
    for side in (left, right):
        if side:
            for r in _split(side, depth + 1):
                r.column = True
                out.append(r)
    if below:
        out.extend(_split(below, depth + 1))
    return out


def _find_gutter(words: list[Word]):
    x0 = min(w.x0 for w in words)
    y0 = min(w.y0 for w in words)
    x1 = max(w.x1 for w in words)
    y1 = max(w.y1 for w in words)
    width, height = x1 - x0, y1 - y0
    if width < 150 or height < 100:
        return None
    W = int(width / _RES) + 2
    H = int(height / _RES) + 2
    occ = np.zeros((H, W), dtype=bool)
    for w in words:
        r0 = int((w.y0 - y0) / _RES)
        r1 = max(r0 + 1, int((w.y1 - y0) / _RES))
        c0 = int((w.x0 - x0) / _RES)
        c1 = max(c0 + 1, int(np.ceil((w.x1 - x0) / _RES)))
        occ[r0:r1, c0:c1] = True

    body = median((w.size for w in words), 10.0)
    gap_bins = max(3, round(max(7.0, 0.7 * body) / _RES))
    min_run = max(110.0, 0.28 * height) / _RES

    cs = np.zeros((H, W + 1), dtype=np.int32)
    cs[:, 1:] = np.cumsum(occ, axis=1)
    lo = int(0.12 * W)
    hi = int(0.88 * W) - gap_bins
    if hi <= lo:
        return None
    row_has_text = occ.any(axis=1)

    best = None
    for c in range(lo, hi):
        empty = (cs[:, c + gap_bins] - cs[:, c]) == 0
        ra, rb = _longest_run(empty)
        if rb - ra < min_run:
            continue
        rows = slice(ra, rb)
        text_rows = row_has_text[rows].sum()
        if text_rows == 0:
            continue
        left_mask = occ[rows, :c].any(axis=1)
        right_mask = occ[rows, c + gap_bins :].any(axis=1)
        # Density within each side's own vertical extent: a sidebar is dense
        # where it has content even if it is much shorter than the main
        # column; a right-aligned date "column" is sparse everywhere.
        left_rows = _extent_density(left_mask)
        right_rows = _extent_density(right_mask)
        if left_rows < 0.3 or right_rows < 0.3:
            continue
        if min(left_mask.sum(), right_mask.sum()) < 0.1 * text_rows:
            continue
        score = (rb - ra, min(left_rows, right_rows))
        if best is None or score > best[0]:
            best = (score, c, ra, rb)
    if best is None:
        return None
    _, c, ra, rb = best
    # widen the gutter to the full empty strip over the chosen run
    rows = slice(ra, rb)
    colempty = ~occ[rows].any(axis=0)
    a, b = c, c + gap_bins
    while a > 0 and colempty[a - 1]:
        a -= 1
    while b < W and colempty[b]:
        b += 1
    gx0, gx1 = x0 + a * _RES, x0 + b * _RES
    ya, yb = y0 + ra * _RES, y0 + rb * _RES

    middle = [w for w in words if ya <= w.yc <= yb]
    left = [w for w in middle if w.x1 <= gx0 + _RES]
    right = [w for w in middle if w.x0 >= gx1 - _RES]
    if len(left) < 6 or len(right) < 6:
        return None
    for side in (left, right):
        chars = sum(len(w.text) for w in side)
        dateish = sum(len(w.text) for w in side if _DATEISH.match(w.text))
        if chars == 0 or dateish / chars > 0.55:
            return None
    # Rows where both sides have text should not be mostly perfectly aligned
    # label/value pairs (a table), unless both sides carry real paragraphs.
    if _row_aligned_fraction(left, right) > 0.85 and min(len(left), len(right)) < 25:
        return None
    return gx0, gx1, ya, yb


def _extent_density(mask: np.ndarray) -> float:
    idx = np.flatnonzero(mask)
    if idx.size == 0:
        return 0.0
    extent = idx[-1] - idx[0] + 1
    if extent < 20:  # < ~40pt of content: too little to call a column
        return 0.0
    return float(idx.size) / float(extent)


def _longest_run(mask: np.ndarray) -> tuple[int, int]:
    if not mask.any():
        return 0, 0
    padded = np.concatenate(([False], mask, [False]))
    diff = np.diff(padded.astype(np.int8))
    starts = np.flatnonzero(diff == 1)
    ends = np.flatnonzero(diff == -1)
    lengths = ends - starts
    i = int(np.argmax(lengths))
    return int(starts[i]), int(ends[i])


def _row_aligned_fraction(left: list[Word], right: list[Word]) -> float:
    lrows = _row_centers(left)
    rrows = _row_centers(right)
    if not rrows:
        return 0.0
    aligned = sum(1 for y in rrows if any(abs(y - ly) < 2.0 for ly in lrows))
    return aligned / len(rrows)


def _row_centers(words: list[Word]) -> list[float]:
    centers: list[float] = []
    for w in sorted(words, key=lambda w: w.yc):
        if not centers or abs(w.yc - centers[-1]) > 2.0:
            centers.append(w.yc)
    return centers


# --------------------------------------------------------------------------- lines


def _group_lines(words: list[Word]) -> list[Line]:
    rows: list[list[Word]] = []
    bounds: list[tuple[float, float]] = []
    for w in sorted(words, key=lambda w: (w.yc, w.x0)):
        placed = False
        for k in range(len(rows) - 1, max(-1, len(rows) - 4), -1):
            ry0, ry1 = bounds[k]
            overlap = min(ry1, w.y1) - max(ry0, w.y0)
            if overlap >= 0.5 * min(w.height, ry1 - ry0):
                rows[k].append(w)
                bounds[k] = (min(ry0, w.y0), max(ry1, w.y1)) if w.height <= (ry1 - ry0) * 1.6 else (ry0, ry1)
                placed = True
                break
        if not placed:
            rows.append([w])
            bounds.append((w.y0, w.y1))
    lines = []
    for row in rows:
        row.sort(key=lambda w: w.x0)
        row = _merge_letterspaced(row)
        lines.append(Line(words=row, page=row[0].page))
    lines.sort(key=lambda ln: (ln.y0, ln.x0))
    return lines


def _merge_letterspaced(words: list[Word]) -> list[Word]:
    """'E X P E R I E N C E' / 'J O H N  D O E' -> real words, using gaps."""
    singles = sum(1 for w in words if len(w.text) == 1 and w.text.isalpha())
    if singles < 4 or singles < 0.7 * len(words):
        return words
    gaps = [b.x0 - a.x1 for a, b in itertools.pairwise(words)]
    if not gaps:
        return words
    letter_gap = median(sorted(gaps)[: max(1, len(gaps) * 2 // 3)], 0.0)
    out: list[Word] = []
    cur = [words[0]]
    for gap, w in zip(gaps, words[1:]):
        if gap > max(1.8 * letter_gap, letter_gap + 0.25 * w.size):
            out.append(_join(cur))
            cur = [w]
        else:
            cur.append(w)
    out.append(_join(cur))
    return out


def _join(ws: list[Word]) -> Word:
    first = ws[0]
    return Word(
        text="".join(w.text for w in ws),
        x0=first.x0,
        y0=min(w.y0 for w in ws),
        x1=ws[-1].x1,
        y1=max(w.y1 for w in ws),
        size=first.size,
        bold=first.bold,
        italic=first.italic,
        smallcaps=first.smallcaps,
        color=first.color,
        page=first.page,
    )


def _attach_rules(line: Line, rules: list[Rule]) -> None:
    if not rules:
        return
    size = max(line.size, 6.0)
    rwidth = line.region_x1 - line.region_x0
    for rule in rules:
        overlap = min(rule.x1, line.region_x1) - max(rule.x0, line.region_x0)
        if overlap < 0.5 * rwidth or (rule.x1 - rule.x0) < 0.5 * rwidth:
            continue
        if line.y1 - 1 <= rule.y <= line.y1 + 1.3 * size:
            line.rule_below = True
        elif line.y0 - 1.3 * size <= rule.y <= line.y0 + 1:
            line.rule_above = True


# --------------------------------------------------------------------------- headers/footers

_PAGE_NO = re.compile(r"^\s*(?:page\s*)?\d{1,3}\s*(?:(?:of|/)\s*\d{1,3})?\s*$", re.IGNORECASE)


def _strip_running_headers(lines: list[Line], pages: list[RawPage]) -> list[Line]:
    heights = {p.index: p.height for p in pages}
    margin_text: dict[str, set[int]] = {}

    def in_margin(ln: Line) -> bool:
        h = heights.get(ln.page, 792)
        return ln.y1 < 0.08 * h or ln.y0 > 0.92 * h

    def key(ln: Line) -> str:
        return re.sub(r"\d+", "#", ln.text.lower()).strip()

    for ln in lines:
        if in_margin(ln):
            margin_text.setdefault(key(ln), set()).add(ln.page)
    out = []
    for ln in lines:
        if in_margin(ln):
            if _PAGE_NO.match(ln.text):
                continue
            if len(margin_text.get(key(ln), ())) >= 2 and ln.page > 0:
                continue
        out.append(ln)
    return out
