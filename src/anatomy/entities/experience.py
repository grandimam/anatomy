"""Experience-style entry parsing (work, volunteer, leadership).

Approach:

1. Classify each line: bullet, header-like (short, emphasised, carries a date
   or title/company/location cues) or body.
2. Group lines into blocks: a run of header lines followed by body lines.
3. Split blocks holding several dated roles (no bullets in between), with a
   shared company line when present.
4. Break header lines into chunks (segments, separators, "at", commas) and
   score each chunk as title / company / location.
5. Use the document's own consistency: when a chunk is ambiguous, adopt the
   role that confident entries assign to the same line position and style.
6. Inherit the company for consecutive roles listed under one employer.
"""

from __future__ import annotations

import datetime as _dt
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from anatomy.entities.dates import DateRange, best_range, find_ranges, is_duration_only
from anatomy.entities.location import find_location, is_location
from anatomy.extract.document import Line
from anatomy.lexicon import (
    COMPANY_SUFFIXES,
    INSTITUTION_WORDS,
    SENIORITY_WORDS,
    TITLE_WORDS,
    WELL_KNOWN_COMPANIES,
)
from anatomy.models import Dates, Position, Source
from anatomy.textutil import clean, is_bullet, strip_bullet, word_count

_EMPLOYMENT_TYPES = [
    ("internship", re.compile(r"\b(?:intern|internship|co-?op|trainee|apprentice(?:ship)?)\b", re.IGNORECASE)),
    ("contract", re.compile(r"\b(?:contract|contractor|consultant \(contract\))\b", re.IGNORECASE)),
    ("part_time", re.compile(r"\bpart[- ]?time\b", re.IGNORECASE)),
    ("freelance", re.compile(r"\b(?:freelance|freelancer|self[- ]employed)\b", re.IGNORECASE)),
    ("full_time", re.compile(r"\bfull[- ]?time\b", re.IGNORECASE)),
]
_TYPE_ONLY = re.compile(r"^\(?\s*(?:full[- ]?time|part[- ]?time|contract|internship|freelance|temporary|permanent|seasonal|remote|hybrid|on-?site)\s*\)?$", re.IGNORECASE)
_CHUNK_SPLIT = re.compile(r"\s+[|•·◦▪♦]\s+|\s+[–—]\s+|\s+-\s+|\s{2,}|\s*\|\s*")
_AT_SPLIT = re.compile(r"\s+(?:at|@)\s+", re.IGNORECASE)
_SUFFIX_ONLY = re.compile(r"^(?:inc|llc|ltd|limited|corp|co|gmbh|ag|plc|pvt|llp|lp|s\.?a|n\.?v|b\.?v)\.?$", re.IGNORECASE)


@dataclass
class _Rec:
    line: Line
    index: int  # index in document lines
    text: str
    bullet: bool
    rng: DateRange | None = None
    duration_only: bool = False
    emph: bool = False
    header: bool = False


@dataclass
class _Chunk:
    text: str
    line_offset: int
    seg: int
    bold: bool
    italic: bool
    standalone_line: bool  # the chunk's line had no date
    title_s: float = 0.0
    company_s: float = 0.0
    loc: bool = False
    role: str | None = None
    confident: bool = False

    @property
    def style_key(self) -> tuple:
        return (self.line_offset, self.seg, self.bold, self.italic)


@dataclass
class _Entry:
    header: list[_Rec]
    body: list[_Rec] = field(default_factory=list)
    shared_prefix: bool = False
    chunks: list[_Chunk] = field(default_factory=list)
    rng: DateRange | None = None


def parse_experience(
    lines: list[Line],
    line_index: dict[int, int],
    doc_kind: str,
    section: str = "experience",
    today: _dt.date | None = None,
) -> list[Position]:
    if not lines:
        return []
    recs = [_rec(ln, line_index.get(id(ln), -1)) for ln in lines]
    _mark_emphasis(recs)
    for i, r in enumerate(recs):
        r.header = _header_like(r)
        if r.header and i > 0 and r.rng is None and _continues_wrapped(recs[i - 1], r):
            r.header = False
    blocks = _blocks(recs)
    entries = _split_blocks(blocks)
    for e in entries:
        e.chunks = _chunks(e)
        _score(e.chunks)
    _assign_roles(entries)
    positions = []
    prev: Position | None = None
    prev_entry: _Entry | None = None
    for e in entries:
        pos = _to_position(e, doc_kind, section, today)
        if pos is None:
            continue
        if not pos.company and prev is not None and prev.company and pos.title and _can_inherit(e, prev_entry):
            pos.company = prev.company
            if not pos.location:
                pos.location = prev.location
        positions.append(pos)
        prev, prev_entry = pos, e
    return positions


# --------------------------------------------------------------------------- line features


def _rec(line: Line, index: int) -> _Rec:
    text = clean(line.text)
    rec = _Rec(line=line, index=index, text=text, bullet=is_bullet(text))
    if not rec.bullet:
        rec.rng = _header_date(line, text)
        rec.duration_only = is_duration_only(text)
    return rec


def _header_date(line: Line, text: str) -> DateRange | None:
    rng = best_range(text)
    if rng is None:
        return None
    wc = word_count(text)
    rest = (text[: rng.span[0]] + " " + text[rng.span[1] :]).strip(" ,|·•()-–—:")
    at_edge = not text[: rng.span[0]].strip(" ,|·•()-–—:") or not text[rng.span[1] :].strip(" ,|·•()-–—:.")
    own_segment = any(rng.text.strip() in s.text and len(s.text) <= len(rng.text) + 14 for s in line.segments) and len(line.segments) > 1
    if rng.is_range:
        if own_segment or at_edge or wc <= 14:
            return rng
        return None
    # single date: only when clearly a header element
    if (own_segment or at_edge) and word_count(rest) <= 10 and not rest.endswith("."):
        return rng
    return None


def _mark_emphasis(recs: list[_Rec]) -> None:
    body = [r for r in recs if r.bullet] or recs
    base_bold = sum(r.line.bold for r in body) / len(body)
    base_italic = sum(r.line.italic for r in body) / len(body)
    sizes = sorted(r.line.size for r in body)
    base_size = sizes[len(sizes) // 2] if sizes else 10
    for r in recs:
        ln = r.line
        first = ln.segments[0] if ln.segments else None
        bold = ln.bold >= 0.6 or (first is not None and first.bold >= 0.8)
        italic = ln.italic >= 0.6 or (first is not None and first.italic >= 0.8)
        r.emph = (
            (bold and base_bold < 0.4)
            or (italic and base_italic < 0.4)
            or ln.size >= 1.08 * base_size
            or (ln.caps >= 0.9 and sum(c.isalpha() for c in r.text) >= 4 and base_bold < 0.4)
        )


def _titlecase_ratio(text: str) -> float:
    words = [w for w in re.findall(r"[A-Za-z][\w'’&.-]*", text) if w.lower() not in {"of", "and", "the", "in", "for", "at", "to", "a", "&"}]
    if not words:
        return 0.0
    return sum(w[0].isupper() for w in words) / len(words)


def _has_cues(text: str) -> bool:
    toks = {t.lower().strip(".,()") for t in text.split()}
    return bool(toks & TITLE_WORDS or toks & COMPANY_SUFFIXES or text.lower().strip() in WELL_KNOWN_COMPANIES or is_location(text))


def _continues_wrapped(prev: _Rec, cur: _Rec) -> bool:
    """'• ... presenting variances to the' / 'CFO.': the tail of a wrapped
    bullet, indented past the bullet glyph, is body text even if it's short
    or all caps."""
    if prev.header and not prev.bullet:
        return False
    p, c = prev.line, cur.line
    if p.page != c.page or p.region != c.region or c.gap_before > 0.8 * max(c.size, 1):
        return False
    wrapped = p.region_width > 1 and (p.region_x1 - p.x1) <= 0.15 * p.region_width
    if not wrapped or prev.text.endswith((".", "!", "?")):
        return False
    return c.x0 >= p.x0 + 2 or (not prev.bullet and abs(c.x0 - p.x0) <= 2)


def _header_like(r: _Rec) -> bool:
    if r.bullet:
        return False
    t = r.text
    wc = word_count(t)
    if wc == 0:
        return False
    if r.duration_only:
        return True
    sentence = wc >= 15 or (t.endswith(".") and wc >= 7 and not _SUFFIX_ONLY.search(t.split()[-1])) or t[0].islower()
    if sentence:
        return False
    if r.rng is not None:
        return True
    if r.emph and wc <= 14:
        return True
    return bool(wc <= 7 and _titlecase_ratio(t) >= 0.6 and (_has_cues(t) or len(r.line.segments) > 1))


# --------------------------------------------------------------------------- blocks


def _blocks(recs: list[_Rec]) -> list[_Entry]:
    blocks: list[_Entry] = []
    cur: _Entry | None = None
    in_body = False
    for r in recs:
        if r.header:
            if cur is None or in_body:
                cur = _Entry(header=[r])
                blocks.append(cur)
                in_body = False
            else:
                cur.header.append(r)
        else:
            if cur is None:
                cur = _Entry(header=[])
                blocks.append(cur)
            cur.body.append(r)
            in_body = True
    # A header-only "block" with no date and no entity cues is really an
    # emphasised line inside the previous entry's description.
    merged: list[_Entry] = []
    for b in blocks:
        has_date = any(r.rng for r in b.header)
        cues = any(_has_cues(r.text) for r in b.header)
        if merged and not has_date and not cues:
            merged[-1].body.extend(b.header + b.body)
            continue
        merged.append(b)
    return merged


def _orientation(blocks: list[_Entry]) -> str:
    first = last = 0
    for b in blocks:
        anchors = [i for i, r in enumerate(b.header) if r.rng]
        if len(anchors) == 1 and len(b.header) > 1:
            if anchors[0] == 0:
                first += 1
            elif anchors[0] == len(b.header) - 1:
                last += 1
    return "last" if last > first else "first"


def _split_blocks(blocks: list[_Entry]) -> list[_Entry]:
    orient = _orientation(blocks)
    out: list[_Entry] = []
    for b in blocks:
        anchors = [i for i, r in enumerate(b.header) if r.rng and r.rng.is_range]
        if len(anchors) <= 1:
            out.append(b)
            continue
        h = b.header
        n, k = len(h), len(anchors)
        groups: list[list[_Rec]] | None = None
        shared = False
        if n % k == 0:
            p = n // k
            offs = {a % p for a in anchors}
            if len(offs) == 1 and all(anchors[j] // p == j for j in range(k)):
                groups = [h[j * p : (j + 1) * p] for j in range(k)]
        if groups is None:
            if anchors == list(range(anchors[0], anchors[0] + k)):
                # consecutive dated lines under a shared prefix (company line)
                prefix = h[: anchors[0]]
                tail = h[anchors[-1] + 1 :]
                groups = [prefix + [h[a]] for a in anchors]
                groups[-1] = groups[-1] + tail
                shared = bool(prefix)
            elif orient == "first":
                groups = []
                for j, a in enumerate(anchors):
                    end = anchors[j + 1] if j + 1 < k else n
                    groups.append(h[a:end])
                if anchors[0] > 0:
                    groups[0] = h[: anchors[0]] + groups[0]
            else:
                groups = []
                start = 0
                for a in anchors:
                    groups.append(h[start : a + 1])
                    start = a + 1
                if start < n:
                    groups[-1] = groups[-1] + h[start:]
        for j, g in enumerate(groups):
            e = _Entry(header=g, body=b.body if j == len(groups) - 1 else [], shared_prefix=shared and j > 0)
            out.append(e)
    return out


# --------------------------------------------------------------------------- chunks


def _chunks(e: _Entry) -> list[_Chunk]:
    chunks: list[_Chunk] = []
    anchor_offset = next((i for i, r in enumerate(e.header) if r.rng), 0)
    for i, r in enumerate(e.header):
        if r.duration_only:
            continue
        if r.rng and e.rng is None:
            e.rng = r.rng
        segs = r.line.segments or []
        texts = [s.text for s in segs] if segs else [r.text]
        for si, seg_text in enumerate(texts):
            seg = segs[si] if si < len(segs) else None
            t = seg_text
            if r.rng and r.rng.text in t:
                t = t.replace(r.rng.text, " ")
            elif r.rng:
                for rr in find_ranges(t):
                    t = t.replace(rr.text, " ")
            t = re.sub(r"\(\s*\)", " ", t)
            t = _strip_edges(clean(t))
            if not t:
                continue
            bold = (seg.bold if seg else r.line.bold) >= 0.6
            italic = (seg.italic if seg else r.line.italic) >= 0.6
            for piece in _split_chunk(t):
                chunks.append(
                    _Chunk(
                        text=piece,
                        line_offset=i - anchor_offset,
                        seg=si,
                        bold=bold,
                        italic=italic,
                        standalone_line=r.rng is None,
                    )
                )
    return chunks


def _split_chunk(text: str) -> list[str]:
    pieces: list[str] = []
    for part in _CHUNK_SPLIT.split(text):
        part = _strip_edges(part)
        if not part:
            continue
        at = _AT_SPLIT.split(part, maxsplit=1)
        if len(at) == 2 and _title_score(at[0]) > 0:
            pieces.extend(p.strip() for p in at if p.strip())
            continue
        # Trailing location: "Google, Mountain View, CA" / "Stripe — Remote"
        loc = find_location(part)
        if loc and loc[1][0] == 0 and loc[1][1] >= len(part) - 1:
            pieces.append(loc[0])
            continue
        if loc and loc[1][1] >= len(part) - 1 and loc[1][0] > 0:
            head = part[: loc[1][0]].strip(" ,|·•-–—:(")
            if head:
                pieces.extend(_comma_split(head))
                pieces.append(loc[0])
                continue
        pieces.extend(_comma_split(part))
    return pieces


def _strip_edges(text: str) -> str:
    """Strip separators and *unbalanced* parentheses from both ends."""
    text = text.strip(" ,|·•-–—:")
    while text.endswith(")") and text.count("(") < text.count(")"):
        text = text[:-1].rstrip(" ,|·•-–—:")
    while text.startswith("(") and text.count(")") < text.count("("):
        text = text[1:].lstrip(" ,|·•-–—:")
    if text.startswith("(") and text.endswith(")") and text.count("(") == 1:
        text = text[1:-1].strip()
    return text


def _comma_split(text: str) -> list[str]:
    parts = [p.strip() for p in text.split(",")]
    if len(parts) == 1:
        return parts
    merged: list[str] = []
    for p in parts:
        if not p:
            continue
        if merged and (_SUFFIX_ONLY.match(p) or p[0].islower()):
            merged[-1] = f"{merged[-1]}, {p}"
        else:
            merged.append(p)
    if len(merged) > 3:
        return [text]
    return merged


def _title_score(text: str) -> float:
    toks = [t.lower().strip(".,()/") for t in re.split(r"[\s/]+", text) if t]
    if not toks:
        return 0.0
    s = 0.0
    hits = [t for t in toks if t in TITLE_WORDS]
    if hits:
        s += 2.0
        if toks[-1] in TITLE_WORDS:
            s += 0.5
    if any(t in SENIORITY_WORDS for t in toks):
        s += 0.5
    if len(toks) > 7:
        s -= 1.5
    return s


def _company_score(text: str) -> float:
    low = text.lower().strip()
    toks = [t.lower().strip(".,()") for t in text.split()]
    s = 0.0
    if low in WELL_KNOWN_COMPANIES or low.rstrip(".") in WELL_KNOWN_COMPANIES:
        s += 3.0
    if toks and (toks[-1] in COMPANY_SUFFIXES or toks[-1].rstrip(".") in COMPANY_SUFFIXES):
        s += 2.0
    elif any(t in COMPANY_SUFFIXES for t in toks):
        s += 1.0
    if any(t in INSTITUTION_WORDS for t in toks):
        s += 1.0
    if re.search(r"\.(?:com|io|ai|co)\b", low):
        s += 1.5
    if text.isupper() and 2 <= len(text) <= 6:
        s += 0.5
    return s


def _score(chunks: list[_Chunk]) -> None:
    for c in chunks:
        c.loc = is_location(c.text)
        c.title_s = _title_score(c.text)
        c.company_s = _company_score(c.text)
        if c.loc and c.title_s == 0 and c.company_s < 3:
            c.role, c.confident = "location", True
        elif _TYPE_ONLY.match(c.text):
            c.role, c.confident = "type", True
        elif c.title_s >= 2 and c.title_s > c.company_s + 0.5:
            c.role, c.confident = "title", True
        elif c.company_s >= 2 and c.company_s > c.title_s:
            c.role, c.confident = "company", True


def _assign_roles(entries: list[_Entry]) -> None:
    # Learn which line position/style holds titles vs companies.
    votes: dict[tuple, Counter] = defaultdict(Counter)
    for e in entries:
        for c in e.chunks:
            if c.confident and c.role in ("title", "company", "location"):
                votes[c.style_key][c.role] += 1
                votes[(c.line_offset, c.seg)][c.role] += 0.5
    for e in entries:
        roles = {c.role for c in e.chunks if c.confident}
        open_chunks = [c for c in e.chunks if c.role is None]
        for c in open_chunks:
            v = votes.get(c.style_key) or votes.get((c.line_offset, c.seg))
            if v:
                role = v.most_common(1)[0][0]
                if role not in roles:
                    c.role = role
                    roles.add(role)
        # Fill remaining gaps by best score, then by position.
        for c in e.chunks:
            if c.role is not None:
                continue
            if "title" not in roles and c.title_s > 0:
                c.role = "title"
            elif "company" not in roles:
                c.role = "company"
            elif "title" not in roles:
                c.role = "title"
            elif "location" not in roles and c.loc:
                c.role = "location"
            else:
                continue
            roles.add(c.role)
        # Two titles and no company: the weaker title is the company.
        titles = [c for c in e.chunks if c.role == "title"]
        if len(titles) > 1 and "company" not in roles:
            weakest = min(titles, key=lambda c: (c.title_s - c.company_s, -titles.index(c)))
            weakest.role = "company"


def _can_inherit(e: _Entry, prev: _Entry | None) -> bool:
    if prev is None:
        return False
    if e.shared_prefix:
        return True
    prev_company = next((c for c in prev.chunks if c.role == "company"), None)
    return prev_company is not None and prev_company.standalone_line and not any(c.role == "company" for c in e.chunks)


def _to_dates(rng: DateRange | None, today) -> Dates | None:
    if rng is None:
        return None
    start = rng.start
    end = rng.end
    if start is None and end is not None and not rng.expected:
        start = end  # a single date for a role: treat as start == end
    r2 = DateRange(start, end, rng.current, rng.text, rng.span, rng.expected)
    return Dates(
        start=start.iso() if start else None,
        end=None if rng.current else (end.iso() if end else None),
        current=rng.current,
        expected=rng.expected,
        raw=rng.text.strip(),
        months=r2.months(today),
    )


def _bullets(body: list[_Rec], doc_kind: str) -> list[str]:
    out: list[str] = []
    glyphs = any(r.bullet for r in body)
    prev: _Rec | None = None
    for r in body:
        t = r.text
        if not t:
            continue
        if r.bullet:
            out.append(strip_bullet(t))
        elif out and prev is not None and _continues(prev, r, glyphs, doc_kind):
            out[-1] = f"{out[-1]} {t}".replace("- ", "-") if out[-1].endswith("-") else f"{out[-1]} {t}"
        else:
            out.append(t)
        prev = r
    return [clean(b) for b in out if clean(b)]


def _continues(prev: _Rec, cur: _Rec, glyphs: bool, doc_kind: str) -> bool:
    if cur.text[:1].islower():
        return True
    if doc_kind == "docx":
        return False
    if glyphs:
        # a non-bullet line inside a bulleted list is a wrapped continuation,
        # unless the previous line clearly ended a sentence and this one is
        # back at the bullet's left edge
        return not (prev.text.endswith((".", "!", "?")) and cur.line.x0 <= prev.line.x0 - 4)
    ln = prev.line
    if ln.region_width > 1 and ln.width >= 0.82 * ln.region_width:
        return not prev.text.endswith((".", "!", "?", ":")) or cur.text[:1].islower()
    return False


def _employment_type(e: _Entry, title: str | None) -> str | None:
    texts = [c.text for c in e.chunks] + ([title] if title else [])
    joined = " ".join(texts)
    for kind, rx in _EMPLOYMENT_TYPES:
        if rx.search(joined):
            return kind
    return None


def _to_position(e: _Entry, doc_kind: str, section: str, today) -> Position | None:
    title = next((c.text for c in e.chunks if c.role == "title"), None)
    company = next((c.text for c in e.chunks if c.role == "company"), None)
    location = next((c.text for c in e.chunks if c.role == "location"), None)
    if not title and not company and e.rng is None and not e.body:
        return None
    bullets = _bullets(e.body, doc_kind)
    # Header-only fallbacks: a description line that sneaked into the header
    if not title and not company and not bullets:
        return None
    conf = 0.4
    if e.rng is not None:
        conf += 0.2
    if any(c.role == "title" and c.confident for c in e.chunks):
        conf += 0.2
    if any(c.role == "company" and c.confident for c in e.chunks):
        conf += 0.2
    lines = [r.index for r in e.header + e.body if r.index >= 0]
    page = (e.header or e.body)[0].line.page
    return Position(
        title=_tidy(title),
        company=_tidy(company),
        location=_tidy(location),
        dates=_to_dates(e.rng, today),
        employment_type=_employment_type(e, title),
        bullets=bullets,
        confidence=round(min(conf, 1.0), 2),
        source=Source(page=page, section=section, lines=lines),
    )


def _tidy(text: str | None) -> str | None:
    if not text:
        return None
    text = clean(text).strip(" ,|·•-–—:")
    return text or None
