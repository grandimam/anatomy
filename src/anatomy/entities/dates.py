"""Date and date-range recognition.

Handles month names (English plus common European languages), abbreviations
with or without periods, numeric MM/YYYY, YYYY-MM, year-only, 'YY, seasons,
'Present'-style open ends, LinkedIn's "(2 years 3 months)" annotations, and
expected/graduation phrasing.
"""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "febr": 2, "mar": 3, "march": 3, "apr": 4,
    "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7, "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9, "oct": 10, "october": 10, "nov": 11, "november": 11,
    "dec": 12, "december": 12,
    # German / Dutch / French / Spanish / Portuguese / Italian (unambiguous forms)
    "januar": 1, "februar": 2, "märz": 3, "maerz": 3, "mai": 5, "juni": 6, "juli": 7, "okt": 10,
    "oktober": 10, "dez": 12, "dezember": 12, "januari": 1, "februari": 2, "maart": 3, "mei": 5,
    "augustus": 8, "janvier": 1, "février": 2, "fevrier": 2, "avril": 4, "juin": 6, "juillet": 7,
    "août": 8, "aout": 8, "septembre": 9, "octobre": 10, "novembre": 11, "décembre": 12,
    "decembre": 12, "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11,
    "diciembre": 12, "janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "maio": 5, "junho": 6,
    "julho": 7, "setembro": 9, "outubro": 10, "dezembro": 12, "gennaio": 1, "febbraio": 2,
    "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "settembre": 9, "ottobre": 10,
    "dicembre": 12,
}
SEASONS = {"spring": 3, "summer": 6, "fall": 9, "autumn": 9, "winter": 1}

_MONTH_ALT = "|".join(sorted((re.escape(m) for m in MONTHS), key=len, reverse=True))
_SEASON_ALT = "|".join(SEASONS)
_PRESENT_ALT = (
    r"present|current(?:ly)?|now|today|ongoing|to\s+date|till\s+date|till\s+now|until\s+now|"
    r"actual|heute|aujourd['’]hui|presente|actualidad|atual|momento|jetzt"
)
_SEP = r"\s*(?:-{1,2}|–|—|−|‐|‑|~|→|›|»|>|\bto\b|\buntil\b|\btill\b|\bthrough\b|\bthru\b|\bbis\b|\bau\b|\bal\b|\ba\b)\s*"

_YEAR = r"(?:19[5-9]\d|20[0-4]\d)"
_SINGLE = (
    rf"(?:(?P<mon>{_MONTH_ALT})\.?,?\s*(?:\d{{1,2}}(?:st|nd|rd|th)?,?\s+)?(?P<y1>{_YEAR}|['’]\d{{2}})"
    rf"|(?P<season>{_SEASON_ALT})\s*,?\s*(?P<y2>{_YEAR})"
    rf"|(?:\d{{1,2}}[/.-])?(?P<m3>0?[1-9]|1[0-2])\s*[/.-]\s*(?P<y3>{_YEAR})"
    rf"|(?P<y4>{_YEAR})\s*[/.-]\s*(?P<m4>0[1-9]|1[0-2])(?![\d])"
    rf"|(?P<y5>{_YEAR}))"
)
_SINGLE_RE = re.compile(rf"(?<![\w/.$£€]){_SINGLE}(?![\w%])", re.IGNORECASE)
_PRESENT_RE = re.compile(rf"(?<![\w])(?:{_PRESENT_ALT})(?![\w])", re.IGNORECASE)
_SEP_RE = re.compile(rf"^{_SEP}$", re.IGNORECASE)
_LEADING_OPEN = re.compile(r"(?:since|from|depuis|seit|desde)\s*$", re.IGNORECASE)
_EXPECTED = re.compile(r"(?:expected|exp\.?|anticipated|projected|graduating|est\.?)\s*:?\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class PartialDate:
    year: int
    month: int | None = None
    approx_month: int | None = None  # e.g. from a season: used for durations only

    def iso(self) -> str:
        return f"{self.year:04d}-{self.month:02d}" if self.month else f"{self.year:04d}"

    def ordinal(self, default_month: int = 1) -> int:
        return self.year * 12 + (self.month or self.approx_month or default_month) - 1


@dataclass
class DateRange:
    start: PartialDate | None
    end: PartialDate | None
    current: bool
    text: str
    span: tuple[int, int]
    expected: bool = False

    def months(self, today: _dt.date | None = None) -> int | None:
        if self.start is None:
            return None
        if self.current:
            today = today or _dt.date.today()
            end_ord = today.year * 12 + today.month - 1
        elif self.end is not None:
            same_year = self.end.year == self.start.year and not self.end.month
            end_ord = self.end.ordinal(12 if same_year else 1)
        else:
            return None
        start_ord = self.start.ordinal(1)
        return max(0, end_ord - start_ord) + (1 if self.start.month or self.current else 0)

    @property
    def is_range(self) -> bool:
        return self.start is not None and (self.end is not None or self.current)


@dataclass
class _Mention:
    kind: str  # "date" | "present"
    start: int
    end: int
    date: PartialDate | None = None


def _to_date(m: re.Match) -> PartialDate | None:
    g = m.groupdict()
    if g.get("mon"):
        y = g["y1"]
        year = _year(y)
        month = MONTHS.get(g["mon"].lower().rstrip("."))
        return PartialDate(year, month) if year else None
    if g.get("season"):
        # "Summer 2020" names no month: keep year precision, remember the season
        return PartialDate(int(g["y2"]), None, SEASONS[g["season"].lower()])
    if g.get("y3"):
        return PartialDate(int(g["y3"]), int(g["m3"]))
    if g.get("y4"):
        return PartialDate(int(g["y4"]), int(g["m4"]))
    if g.get("y5"):
        return PartialDate(int(g["y5"]))
    return None


def _year(text: str) -> int | None:
    text = text.strip("'’")
    if len(text) == 2:
        yy = int(text)
        return 2000 + yy if yy <= (_dt.date.today().year % 100) + 6 else 1900 + yy
    return int(text)


def _mentions(text: str) -> list[_Mention]:
    out: list[_Mention] = []
    for m in _SINGLE_RE.finditer(text):
        d = _to_date(m)
        if d and 1950 <= d.year <= _dt.date.today().year + 8:
            out.append(_Mention("date", m.start(), m.end(), d))
    for m in _PRESENT_RE.finditer(text):
        if not any(x.start <= m.start() < x.end for x in out):
            out.append(_Mention("present", m.start(), m.end()))
    out.sort(key=lambda x: x.start)
    return out


def find_ranges(text: str) -> list[DateRange]:
    """All date ranges and standalone dates in a string, in order."""
    mentions = _mentions(text)
    results: list[DateRange] = []
    i = 0
    while i < len(mentions):
        a = mentions[i]
        if a.kind == "present":
            # "Present" alone is only meaningful after a separator we already consumed.
            i += 1
            continue
        b = mentions[i + 1] if i + 1 < len(mentions) else None
        if b is not None and _SEP_RE.match(text[a.end : b.start]):
            if b.kind == "present":
                rng = DateRange(a.date, None, True, text[a.start : b.end], (a.start, b.end))
            else:
                start, end = a.date, b.date
                if end and start and end.ordinal() < start.ordinal():
                    start, end = end, start
                rng = DateRange(start, end, False, text[a.start : b.end], (a.start, b.end))
            results.append(_extend_duration(text, rng))
            i += 2
            continue
        before = text[: a.start]
        after = text[a.end :]
        if _LEADING_OPEN.search(before):
            m = _LEADING_OPEN.search(before)
            results.append(DateRange(a.date, None, True, text[m.start() : a.end], (m.start(), a.end)))
        elif re.match(rf"{_SEP}$", after.split("(")[0].strip() or "x", re.IGNORECASE) or re.match(
            r"^\s*(?:-|–|—)\s*(?:\(|$)", after
        ):
            # "2019 –" (open-ended)
            m2 = re.match(r"^\s*(?:-|–|—)\s*", after)
            end = a.end + (m2.end() if m2 else 0)
            results.append(DateRange(a.date, None, True, text[a.start : end], (a.start, end)))
        else:
            exp = bool(_EXPECTED.search(before))
            s = _EXPECTED.search(before).start() if exp else a.start
            results.append(DateRange(None, a.date, False, text[s : a.end], (s, a.end), expected=exp))
        i += 1
    return results


def _extend_duration(text: str, rng: DateRange) -> DateRange:
    """Swallow a trailing '(2 years 3 months)' / '· 1 yr 2 mos' annotation."""
    tail = text[rng.span[1] :]
    m = re.match(r"^\s*[·•|,]?\s*\(?\s*(?:less than a year|\d+\s*(?:years?|yrs?)(?:\s*,?\s*\d+\s*(?:months?|mos?))?|\d+\s*(?:months?|mos?))\s*\)?", tail, re.IGNORECASE)
    if m and m.group(0).strip():
        end = rng.span[1] + m.end()
        return DateRange(rng.start, rng.end, rng.current, text[rng.span[0] : end], (rng.span[0], end), rng.expected)
    return rng


def best_range(text: str) -> DateRange | None:
    """The most 'header-like' date in a line: prefer full ranges, then the last date."""
    ranges = find_ranges(text)
    if not ranges:
        return None
    full = [r for r in ranges if r.is_range]
    return full[0] if full else ranges[-1]


def is_duration_only(text: str) -> bool:
    t = text.strip().strip("()").strip()
    return bool(t) and bool(
        re.fullmatch(r"(?:\d+\s*(?:years?|yrs?)\s*,?\s*)?(?:\d+\s*(?:months?|mos?))?|less than a year", t, re.IGNORECASE)
    )


def merge_months(ranges: list[DateRange], today: _dt.date | None = None) -> int:
    """Total months covered by the union of ranges (overlaps counted once)."""
    today = today or _dt.date.today()
    intervals = []
    for r in ranges:
        if r.start is None:
            continue
        months = r.months(today)
        if months is None:
            continue
        s = r.start.ordinal(1)
        intervals.append((s, s + months))
    intervals.sort()
    total = 0
    cur_s = cur_e = None
    for s, e in intervals:
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return total
