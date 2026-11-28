"""Date formatting. Every display format has a matching gold encoding.

Gold rules (see SCHEMA.md): "YYYY-MM" when a month is shown, "YYYY" when only
a year is shown (this includes seasons like "Summer 2020"), "present" for an
ongoing role. A single displayed date (e.g. "Summer 2020", or "2019" for a
role that started and ended within 2019) sets start == end.
"""

from __future__ import annotations

YM = tuple[int, int]

REF: YM = (2026, 11)  # "today" for the corpus: LinkedIn durations are computed against it

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MON_DOT = ["Jan.", "Feb.", "Mar.", "Apr.", "May", "June", "July", "Aug.", "Sept.", "Oct.", "Nov.", "Dec."]

# format key -> (example, shows month?)
DATE_FORMATS = {
    "mon": ("Jan 2020", True),
    "month": ("January 2020", True),
    "mon_dot": ("Jan. 2020", True),
    "mm_yyyy": ("01/2020", True),
    "yyyy_mm": ("2020-01", True),
    "mm_dot_yyyy": ("01.2020", True),
    "year": ("2020", False),
}

SEASONS = {6: "Summer", 7: "Summer", 5: "Summer", 9: "Fall", 10: "Fall", 1: "Winter", 2: "Spring", 3: "Spring"}


def ym_add(ym: YM, months: int) -> YM:
    y, m = ym
    idx = y * 12 + (m - 1) + months
    return (idx // 12, idx % 12 + 1)


def ym_diff(a: YM, b: YM) -> int:
    """Months from a to b."""
    return (b[0] - a[0]) * 12 + (b[1] - a[1])


def fmt_ym(ym: YM, fmt: str) -> str:
    y, m = ym
    if fmt == "mon":
        return f"{MON[m - 1]} {y}"
    if fmt == "month":
        return f"{MONTHS[m - 1]} {y}"
    if fmt == "mon_dot":
        return f"{MON_DOT[m - 1]} {y}"
    if fmt == "mm_yyyy":
        return f"{m:02d}/{y}"
    if fmt == "yyyy_mm":
        return f"{y}-{m:02d}"
    if fmt == "mm_dot_yyyy":
        return f"{m:02d}.{y}"
    if fmt == "year":
        return str(y)
    raise ValueError(fmt)


def gold_ym(ym: YM, fmt: str) -> str:
    y, m = ym
    return f"{y}-{m:02d}" if DATE_FORMATS[fmt][1] else str(y)


def fmt_range(start: YM, end: YM | None, fmt: str, sep: str, present: str,
              season: bool = False) -> tuple[str, str, str]:
    """Return (display, gold_start, gold_end)."""
    if season and end is not None:
        label = SEASONS.get(start[1], "Summer")
        return f"{label} {start[0]}", str(start[0]), str(start[0])
    if end is None:
        return f"{fmt_ym(start, fmt)}{sep}{present}", gold_ym(start, fmt), "present"
    if fmt == "year" and start[0] == end[0]:
        return str(start[0]), str(start[0]), str(start[0])
    return f"{fmt_ym(start, fmt)}{sep}{fmt_ym(end, fmt)}", gold_ym(start, fmt), gold_ym(end, fmt)


def linkedin_duration(start: YM, end: YM | None) -> str:
    """LinkedIn counts months inclusively: Jan 2020 - Nov 2024 is 4 years 11 months."""
    months = ym_diff(start, end or REF) + 1
    y, m = divmod(max(months, 1), 12)
    parts = []
    if y:
        parts.append(f"{y} year{'s' if y != 1 else ''}")
    if m:
        parts.append(f"{m} month{'s' if m != 1 else ''}")
    return " ".join(parts)
