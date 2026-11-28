"""Section segmentation.

A heading is recognised from two independent kinds of evidence:

* **vocabulary**: the text is (or contains) a known section phrase;
* **typography**: larger/bold/caps/coloured text, a rule underneath, extra
  space above, or a DOCX heading style.

Resumes are internally consistent, so we learn the document's heading style
from confident headings and use it to accept unknown headings and reject
look-alikes (e.g. a bold "Languages:" sub-label inside the skills section).
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

from anatomy.extract.document import Document, Line
from anatomy.lexicon import SECTION_KEYWORDS, SECTION_LOOKUP
from anatomy.textutil import collapse_spaced, norm_key, word_count

_ICON_PREFIX = re.compile(r"^[\W\d_]{0,3}\s*(?=[A-Za-z])")
_INLINE_LABEL = re.compile(r"^\s*([A-Za-z][A-Za-z &/]{1,40}?)\s*[:：]\s*(\S.*)$")
_INLINE_KINDS = {"skills", "languages", "interests", "certifications", "summary", "courses"}


@dataclass
class Section:
    kind: str  # canonical kind, "header" (top, before any heading) or "other"
    heading: str | None
    lines: list[Line] = field(default_factory=list)
    heading_line: Line | None = None

    @property
    def text(self) -> str:
        return "\n".join(ln.text for ln in self.lines)

    def __repr__(self) -> str:  # pragma: no cover
        return f"Section({self.kind!r}, {self.heading!r}, {len(self.lines)} lines)"


def match_heading(text: str) -> tuple[str | None, int]:
    """Return (kind, strength): 2 = exact phrase, 1 = keyword match, 0 = none."""
    raw = collapse_spaced(text.strip())
    raw = _ICON_PREFIX.sub("", raw).rstrip(":：-–— ")
    key = norm_key(raw)
    if not key or len(key) > 60:
        return None, 0
    if key in SECTION_LOOKUP:
        return SECTION_LOOKUP[key], 2
    # "My Experience", "Experience & Projects"
    words = key.split()
    if len(words) > 5:
        return None, 0
    for prefix in ("my ", "key ", "selected ", "relevant ", "other ", "additional "):
        if key.startswith(prefix) and key[len(prefix):] in SECTION_LOOKUP:
            return SECTION_LOOKUP[key[len(prefix):]], 2
    for part in re.split(r" and | or ", key):
        if part in SECTION_LOOKUP:
            return SECTION_LOOKUP[part], 2
    if len(words) <= 4:
        for kw, kind in SECTION_KEYWORDS:
            if kw in key:
                return kind, 1
    return None, 0


def _typography(line: Line, doc: Document) -> float:
    body = doc.body_size or 10.0
    score = 0.0
    ratio = line.size / body
    if ratio >= 1.3:
        score += 1.5
    elif ratio >= 1.08:
        score += 1.0
    if line.bold >= 0.8 and doc.body_bold < 0.5:
        score += 1.0
    letters = sum(ch.isalpha() for ch in line.text)
    if (line.caps >= 0.9 and letters >= 3) or line.smallcaps >= 0.8:
        score += 1.0
    if line.accent:
        score += 1.0
    if line.rule_below or line.rule_above:
        score += 1.0
    if line.style_hint == "heading":
        score += 2.0
    if line.gap_before >= 0.8 * line.size:
        score += 0.5
    return score


def _signature(line: Line, doc: Document) -> tuple:
    body = doc.body_size or 10.0
    return (
        round(line.size / body * 4) / 4,
        line.bold >= 0.5,
        line.caps >= 0.85 or line.smallcaps >= 0.8,
        line.accent,
        line.rule_below or line.rule_above,
    )


def _short_standalone(line: Line) -> bool:
    text = line.text.strip()
    return (
        len(line.segments) == 1
        and word_count(text) <= 5
        and len(text) <= 48
        and not text.endswith((".", ","))
        and not re.search(r"@|https?:|www\.|\d{3}", text)
    )


def detect_sections(doc: Document) -> list[Section]:
    lines = doc.lines
    candidates: dict[int, tuple[str | None, int, float]] = {}
    continuation: set[int] = set()
    for i, line in enumerate(lines):
        if not _short_standalone(line) or i in continuation:
            continue
        text = line.text
        # A heading wrapped in a narrow column: "EDUCATION &" / "CERTIFICATIONS"
        if i + 1 < len(lines):
            nxt = lines[i + 1]
            same_block = (
                nxt.region == line.region
                and nxt.page == line.page
                and _short_standalone(nxt)
                and abs(nxt.size - line.size) < 0.6
                and (nxt.bold >= 0.6) == (line.bold >= 0.6)
                and (nxt.caps >= 0.9) == (line.caps >= 0.9)
                and nxt.gap_before < 0.5 * max(line.size, 1)
            )
            combined = f"{text} {nxt.text}"
            if same_block and (
                re.search(r"(?:&|\band|,|/)\s*$", text, re.I)
                or (match_heading(combined)[1] == 2 and match_heading(nxt.text)[1] < 2)
            ):
                text = combined
                continuation.add(i + 1)
        kind, strength = match_heading(text)
        typo = _typography(line, doc)
        if strength or typo >= 2.0:
            candidates[i] = (kind, strength, typo)

    # Learn the dominant heading style from confident headings.
    sigs = Counter(
        _signature(lines[i], doc) for i, (k, s, t) in candidates.items() if s == 2 and t >= 1.0
    )
    style = sigs.most_common(1)[0][0] if sigs else None
    style_typo = (
        sorted(t for i, (k, s, t) in candidates.items() if s == 2 and _signature(lines[i], doc) == style)
        if style
        else []
    )
    ref_typo = style_typo[len(style_typo) // 2] if style_typo else 0.0

    accepted: dict[int, str] = {}
    for i, (kind, strength, typo) in candidates.items():
        sig_ok = style is not None and _signature(lines[i], doc) == style
        if strength == 2:
            if style is None or sig_ok or typo >= ref_typo - 0.5 or typo >= 1.0 and lines[i].gap_before >= 0.6 * lines[i].size:
                accepted[i] = kind
        elif strength == 1:
            if sig_ok or (style is None and typo >= 2.0) or typo >= max(2.0, ref_typo):
                accepted[i] = kind
        else:
            if sig_ok and typo >= 2.0 and i > 2 and not _looks_like_name(lines[i], i):
                accepted[i] = "other"

    sections: list[Section] = []
    current = Section(kind="header", heading=None)
    prev_line: Line | None = None
    for i, line in enumerate(lines):
        new_region = prev_line is not None and (line.page == prev_line.page and line.region != prev_line.region)
        if i in continuation and (i - 1) in accepted:
            current.heading = f"{current.heading} {line.text.strip()}"
            prev_line = line
            continue
        if i in accepted:
            if current.lines or current.heading:
                sections.append(current)
            current = Section(kind=accepted[i], heading=line.text.strip(), heading_line=line)
            prev_line = line
            continue
        if new_region and current.lines and _region_breaks_flow(lines, i, prev_line, doc):
            sections.append(current)
            starts_header = not _has_real_sections(sections) or _looks_like_header_block(lines, i, doc)
            current = Section(kind="header" if starts_header else "other", heading=None)

        # Heading in a left margin column: "EXPERIENCE   Senior Engineer ... 2020".
        if len(line.segments) >= 2:
            kind, strength = match_heading(line.segments[0].text)
            if strength == 2 and (_typography(line, doc) >= 1.0 or line.segments[0].bold >= 0.8 or line.caps >= 0.9):
                if current.lines or current.heading:
                    sections.append(current)
                current = Section(kind=kind, heading=line.segments[0].text.strip(), heading_line=line)
                current.lines.append(_tail_line(line, 1))
                prev_line = line
                continue

        # Inline label: "Skills: Python, Go, SQL".
        m = _INLINE_LABEL.match(line.text)
        if m:
            kind, strength = match_heading(m.group(1))
            if (
                strength == 2
                and kind in _INLINE_KINDS
                and current.kind != "skills"
                and kind != current.kind
            ):
                if current.lines or current.heading:
                    sections.append(current)
                current = Section(kind=kind, heading=m.group(1).strip(), heading_line=line)
                current.lines.append(_text_line(line, m.group(2)))
                prev_line = line
                continue

        current.lines.append(line)
        prev_line = line
    if current.lines or current.heading:
        sections.append(current)
    return _merge_continuations(sections)


_CONTACTISH = re.compile(r"@|https?://|www\.|linkedin|github|\+?\d[\d\s().-]{8,}\d")


def _region_breaks_flow(lines: list[Line], i: int, prev: Line, doc: Document) -> bool:
    """Does a new layout region start fresh content, or continue the previous
    section (e.g. the second column of a two-column skills list)?"""
    cur = lines[i]
    head = [ln for ln in lines[i : i + 4] if ln.region == cur.region and ln.page == cur.page]
    if any(_CONTACTISH.search(ln.text) for ln in head):
        return True
    if any(ln.size >= 1.5 * (doc.body_size or 10) for ln in head):
        return True
    w_prev = prev.region_width
    w_cur = cur.region_width
    return abs(w_prev - w_cur) / max(w_prev, w_cur) > 0.25


def _looks_like_header_block(lines: list[Line], i: int, doc: Document) -> bool:
    """A region that opens with the page's biggest text (the name) or with
    contact details is the resume header, wherever reading order puts it."""
    cur = lines[i]
    head = [ln for ln in lines[i : i + 5] if ln.region == cur.region and ln.page == cur.page]
    page_max = max((ln.size for ln in lines if ln.page == cur.page), default=0)
    if cur.page == 0 and any(ln.size >= page_max - 0.1 for ln in head):
        return True
    return any(_CONTACTISH.search(ln.text) for ln in head)


def _has_real_sections(sections: list[Section]) -> bool:
    return any(s.heading for s in sections)


def _looks_like_name(line: Line, index: int) -> bool:
    return index < 5 and line.page == 0


def _tail_line(line: Line, start_segment: int) -> Line:
    if line.explicit_segments is not None:
        segs = [s for s in line.explicit_segments if s.strip()][start_segment:]
        return _clone(line, line.words, segs)
    x = line.segments[start_segment].x0 - 0.5
    words = [w for w in line.words if w.x0 >= x]
    return _clone(line, words or line.words, None)


def _text_line(line: Line, text: str) -> Line:
    return _clone(line, line.words, [text])


def _clone(line: Line, words, segments) -> Line:
    new = Line(
        words=list(words),
        page=line.page,
        region=line.region,
        region_x0=line.region_x0,
        region_x1=line.region_x1,
        gap_before=line.gap_before,
        explicit_segments=segments,
    )
    return new


def _merge_continuations(sections: list[Section]) -> list[Section]:
    """An untitled block that starts a new page continues the previous section;
    two adjacent sections of the same kind (sub-labels) are merged."""
    out: list[Section] = []
    for sec in sections:
        if out and sec.heading is None and sec.kind == "other" and sec.lines:
            prev = out[-1]
            first = sec.lines[0]
            last = prev.lines[-1] if prev.lines else prev.heading_line
            if last is not None and first.page > last.page:
                prev.lines.extend(sec.lines)
                continue
        if out and sec.kind == out[-1].kind and sec.kind in ("skills",) and sec.heading:
            out[-1].lines.extend(sec.lines)
            continue
        out.append(sec)
    return out
