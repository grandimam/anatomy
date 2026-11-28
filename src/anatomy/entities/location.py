"""Location recognition: 'Austin, TX', 'Berlin, Germany', 'Remote', 'Dubai'."""

from __future__ import annotations

import re

from anatomy.lexicon import CA_PROVINCES, COUNTRIES, MAJOR_CITIES, REMOTE_WORDS, US_STATES

_STATE_NAMES = {v.lower() for v in US_STATES.values()} | {v.lower() for v in CA_PROVINCES.values()}
_CODES = set(US_STATES) | set(CA_PROVINCES)
_WORD = r"(?=[^\W\d_])(?-i:[A-ZÀ-ÖØ-ÞĀ-Ž])[\w'’.\-]*"
_PLACE = _WORD + r"(?:\s+(?:(?:de|da|do|dos|das|del|de la|di|la|le|el|al|sur|upon|on|am|an der|im)\s+)?" + _WORD + r"){0,3}"

# City, ST [zip] / City, State / City, Country / City, Region, Country
_CITY_REGION = re.compile(
    rf"(?<![\w])(?P<loc>{_PLACE},\s*(?:{_PLACE},\s*)?(?P<region>[A-Z]{{2}}\b(?:\s+\d{{5}}(?:-\d{{4}})?)?|{_PLACE}))(?![\w])"
)


def _is_region(region: str) -> bool:
    r = region.strip()
    code = r.split()[0] if r else ""
    if code in _CODES and len(code) == 2:
        return True
    low = r.lower().rstrip(".")
    return low in COUNTRIES or low in _STATE_NAMES


def find_location(text: str) -> tuple[str, tuple[int, int]] | None:
    """Find the most plausible location mention in a short string."""
    best = None
    for m in _CITY_REGION.finditer(text):
        loc = m.group("loc")
        region = m.group("region")
        if not _is_region(region):
            # "Google, Mountain View, CA": the regex may anchor on the company
            continue
        city = loc.split(",")[0].strip()
        if city.lower() in COUNTRIES and not region.strip().isupper():
            pass
        start = m.start("loc")
        # Trim a leading company/title chunk when there are 3+ comma parts and
        # the first doesn't look like a city.
        parts = [p.strip() for p in loc.split(",")]
        two_letter_region = bool(re.fullmatch(r"[A-Z]{2}(?:\s+\d{5}(?:-\d{4})?)?", parts[-1]))
        first_is_city = parts[0].lower() in MAJOR_CITIES
        second_is_city = len(parts) >= 3 and parts[1].lower() in MAJOR_CITIES
        # "Google, Mountain View, CA" / "Careem, Dubai, UAE" -> drop the company;
        # keep "Kisumu, Kisumu County, Kenya" and "Houston, Texas, United States".
        if len(parts) >= 3 and not first_is_city and (two_letter_region or second_is_city):
            loc = ", ".join(parts[1:])
            start = text.find(parts[1], start)
        best = (loc.strip(), (start, start + len(loc.strip())))
    if best:
        return best
    low = text.lower()
    for word in sorted(REMOTE_WORDS, key=len, reverse=True):
        m = re.search(rf"(?<![\w]){re.escape(word)}(?![\w])", low)
        if m:
            return text[m.start() : m.end()], (m.start(), m.end())
    return None


def is_location(text: str) -> bool:
    """Is the whole string a location?"""
    t = text.strip().strip("()|·•,").strip()
    if not t:
        return False
    low = t.lower()
    if low in MAJOR_CITIES or low in COUNTRIES or low in REMOTE_WORDS:
        return True
    if re.fullmatch(r"(?:remote|hybrid|on-?site)\s*[-–(,]?\s*.*", low) and len(low) < 40:
        return True
    hit = find_location(t)
    return bool(hit) and len(hit[0]) >= len(t) - 2
