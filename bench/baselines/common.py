"""Shared helpers for the competitor-baseline adapters (bench/adapters/openresume.py,
bench/adapters/pyresparser.py).

Everything here is a *format conversion* from a competitor's native output into the
normalized record in bench/SCHEMA.md. The rules are deliberately generous; every
decision is documented in bench/baselines/README.md.
"""

from __future__ import annotations

import atexit
import json
import os
import queue
import re
import subprocess
import threading
from collections.abc import Iterable, Sequence
from datetime import date
from itertools import zip_longest

# --------------------------------------------------------------------------- record


def empty_record() -> dict:
    """A schema-complete record with every key present and empty."""
    return {
        "name": None,
        "email": None,
        "phone": None,
        "location": None,
        "linkedin": None,
        "github": None,
        "website": None,
        "summary": None,
        "experience": [],
        "education": [],
        "skills": [],
        "certifications": [],
        "languages": [],
        "projects": [],
    }


def experience_entry(title=None, company=None, location=None, start=None, end=None, bullets=None):
    return {
        "title": title,
        "company": company,
        "location": location,
        "start": start,
        "end": end,
        "bullets": list(bullets or []),
    }


def education_entry(
    institution=None, degree=None, degree_level=None, field=None, start=None, end=None, gpa=None
):
    return {
        "institution": institution,
        "degree": degree,
        "degree_level": degree_level,
        "field": field,
        "start": start,
        "end": end,
        "gpa": gpa,
    }


def clean(value) -> str | None:
    """Strip a scalar; empty / whitespace-only / non-string becomes None."""
    if value is None:
        return None
    if not isinstance(value, str):
        value = str(value)
    value = re.sub(r"\s+", " ", value).strip()
    return value or None


def dedupe(items: Iterable[str]) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        key = item.casefold()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


# --------------------------------------------------------------------------- dates

_MONTHS = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}  # fmt: skip
_MONTH_RE = (
    r"jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?"
)
_PRESENT_RE = r"present|current(?:ly)?|now|today|ongoing|till\s+date|to\s+date|until\s+now|date"
_YEAR4 = r"(?:19|20)\d{2}"

# One scanner; alternatives are tried left to right, most specific first.
_DATE_TOKEN_RE = re.compile(
    rf"""
    (?P<present>\b(?:{_PRESENT_RE})\b)
  | (?P<ym>\b(?P<ym_y>{_YEAR4})[-/.](?P<ym_m>0?[1-9]|1[0-2])\b(?![-/.]\d))   # 2021-03, 2021/3
  | (?P<my>\b(?P<my_m>0?[1-9]|1[0-2])\s?[-/.]\s?(?P<my_y>{_YEAR4})\b)        # 03/2021, 3-2021
  | (?P<my2>\b(?P<my2_m>0?[1-9]|1[0-2])/(?P<my2_y>\d{{2}})\b(?!/))           # 03/21
  | (?P<season>\b(?P<season_s>spring|summer|fall|autumn|winter)\b\.?,?\s*
        (?P<season_y>{_YEAR4}|'\d{{2}})?)                                     # Summer 2018
  | (?P<mon>\b(?P<mon_m>{_MONTH_RE})\b\.?,?\s*
        (?:\d{{1,2}}(?:st|nd|rd|th)?,?\s+)?                                   # optional day
        (?P<mon_y>{_YEAR4}\b|'\d{{2}}\b|\d{{2}}\b(?!\s*[-/.]?\s*\d))?)        # Jan 2020, Jan '20
  | (?P<yr2>\b(?P<yr2_a>{_YEAR4})\s*[-–—]\s*(?P<yr2_b>\d{{2}})\b(?![-/.]?\d)) # 2015-19
  | (?P<year>\b{_YEAR4}\b)
    """,
    re.IGNORECASE | re.VERBOSE,
)
_START_HINT_RE = re.compile(r"\b(since|from|starting|started|joined)\b", re.IGNORECASE)
_END_HINT_RE = re.compile(
    r"\b(expected|anticipated|graduat\w*|completed|completion|until|till|by|class\s+of|ended)\b",
    re.IGNORECASE,
)


def _two_digit_year(yy: str) -> int:
    n = int(yy.lstrip("'"))
    pivot = date.today().year % 100 + 5
    return 2000 + n if n <= pivot else 1900 + n


def _fmt(year: int | None, month: int | None) -> str | None:
    if year is None:
        return None
    return f"{year:04d}-{month:02d}" if month else f"{year:04d}"


def _scan_dates(text: str) -> list[tuple]:
    """Ordered tokens: ("present",) or ("date", year|None, month|None)."""
    tokens: list[tuple] = []
    for m in _DATE_TOKEN_RE.finditer(text):
        g = m.groupdict()
        if g["present"]:
            # A bare "date" only means present in "to date"/"till date" (matched above);
            # skip a stray "date" word.
            if g["present"].lower() == "date":
                continue
            tokens.append(("present",))
        elif g["ym"]:
            tokens.append(("date", int(g["ym_y"]), int(g["ym_m"])))
        elif g["my"]:
            tokens.append(("date", int(g["my_y"]), int(g["my_m"])))
        elif g["my2"]:
            tokens.append(("date", _two_digit_year(g["my2_y"]), int(g["my2_m"])))
        elif g["season"]:
            y = g["season_y"]
            year = None if not y else (_two_digit_year(y) if y.startswith("'") else int(y))
            # A season names no month, so per the schema it is year precision.
            tokens.append(("date", year, None))
        elif g["mon"]:
            y = g["mon_y"]
            key = g["mon_m"].lower()
            month = _MONTHS.get(key) or _MONTHS[key[:3]]
            year = None if not y else (int(y) if len(y) == 4 else _two_digit_year(y))
            tokens.append(("date", year, month))
        elif g["yr2"]:
            a, b = int(g["yr2_a"]), int(g["yr2_b"])
            b_full = (a // 100) * 100 + b
            if b_full < a:
                b_full += 100
            tokens.append(("date", a, None))
            tokens.append(("date", b_full, None))
        elif g["year"]:
            tokens.append(("date", int(g["year"]), None))
    # "Jan - Mar 2020": a month without a year borrows the next token's year.
    for i, tok in enumerate(tokens):
        if tok[0] == "date" and tok[1] is None:
            nxt = next((t for t in tokens[i + 1 :] if t[0] == "date" and t[1] is not None), None)
            if nxt is not None:
                tokens[i] = ("date", nxt[1], tok[2])
    return [t for t in tokens if t[0] == "present" or t[1] is not None]


def parse_date_range(text: str | None, single: str = "start") -> tuple[str | None, str | None]:
    """Parse a free-text date range into (start, end) in schema format.

    Handles month names (full / 3-4 letter, optional "." and day), MM/YYYY, MM-YYYY,
    MM/YY, YYYY-MM, YYYY/MM, year only, seasons, '20-style years, 2015-19 style year
    ranges, Present/Current/Now/Today/Ongoing/"to date", and -, –, —, "to", "until",
    "through" separators (separators are implied by token order).

    A single date with no range goes to `single` ("start" or "end"), unless the text
    has an explicit hint ("since 2019" -> start, "Expected May 2025" -> end).
    """
    text = clean(text)
    if not text:
        return None, None
    tokens = _scan_dates(text)
    if not tokens:
        return None, None

    def fmt(tok):
        return "present" if tok[0] == "present" else _fmt(tok[1], tok[2])

    if len(tokens) >= 2:
        start, end = fmt(tokens[0]), fmt(tokens[1])
        if start == "present":  # "Present - 2020" is nonsense; keep the real date as start
            start, end = end, "present"
        return start, end
    only = fmt(tokens[0])
    if only == "present":
        return None, "present"
    if _START_HINT_RE.search(text):
        return only, None
    if _END_HINT_RE.search(text):
        return None, only
    return (only, None) if single == "start" else (None, only)


# --------------------------------------------------------------------------- degrees

_DOCTORATE = {"phd", "dphil", "edd", "dba", "dsc", "md", "jd", "doctorate", "doctoral",
              "doctor", "pharmd", "psyd", "dnp", "dds", "dvm"}  # fmt: skip
_MASTER = {"master", "masters", "ms", "msc", "ma", "mba", "meng", "mtech", "me", "mca", "mphil",
           "mfa", "mpa", "mph", "mcom", "llm", "mse", "msw", "mres", "mst", "mpp", "med",
           "mim", "mdes", "mlis", "pgdm"}  # fmt: skip
_BACHELOR = {"bachelor", "bachelors", "bs", "bsc", "ba", "ab", "sb", "beng", "btech", "be",
             "bca", "bba", "bcom", "llb", "barch", "bfa", "bse", "bsba", "bsn", "bed", "bdes",
             "bpharm", "mbbs", "undergraduate"}  # fmt: skip
_ASSOCIATE = {"associate", "associates", "aa", "as", "aas", "aat"}
_HIGH_SCHOOL = {"ged", "hsc", "ssc", "xii", "cbse", "icse", "gcse", "matriculation", "abitur"}
_HIGH_SCHOOL_PHRASES = ("high school", "secondary school", "senior secondary", "higher secondary",
                        "a-level", "a level", "12th", "10th", "intermediate")  # fmt: skip


def degree_level(degree: str | None) -> str | None:
    """Keyword rules over the degree text. Highest level mentioned wins."""
    text = clean(degree)
    if not text:
        return None
    low = text.lower()
    # Tokens with dots/apostrophes removed so "B.S." -> "bs", "Master's" -> "masters".
    tokens = {t.replace(".", "").replace("'", "").replace("’", "")
              for t in re.split(r"[\s,;:/()&+|\-–—]+", low) if t}  # fmt: skip
    # "M.S" style without trailing dot, or "Ph.D." -> "phd" handled by token cleanup above.
    if tokens & _DOCTORATE or "ph.d" in low or "doctor of" in low:
        return "doctorate"
    if (
        tokens & _MASTER
        or "master" in low
        or "m.arch" in low
        or ("post graduate" in low and "diploma" not in low)
    ):
        return "master"
    if tokens & _BACHELOR or "bachelor" in low:
        return "bachelor"
    # "as" is an English word; only accept the abbreviation when it is written with dots.
    if "associate" in low or tokens & (_ASSOCIATE - {"as"}) or re.search(r"\ba\.s\.", low):
        return "associate"
    if tokens & _HIGH_SCHOOL or any(p in low for p in _HIGH_SCHOOL_PHRASES):
        return "high_school"
    if "diploma" in low:
        return "diploma"
    if "certificat" in low:
        return "certificate"
    return "other"


_DEGREE_SEP_RE = re.compile(r"\s*[,–—|]\s*|\s+-\s+")


def split_degree_field(text: str | None) -> tuple[str | None, str | None]:
    """Split a parser's single degree string into (degree, field).

    "Bachelor of Science in Computer Science"         -> ("Bachelor of Science", "Computer Science")
    "B.S. in Computer Science, GPA 3.8"               -> ("B.S.", "Computer Science")
    "B.Tech, Electrical Engineering"                  -> ("B.Tech", "Electrical Engineering")
    "B.S. Computer Science"                           -> ("B.S.", "Computer Science")
    "Bachelor of Engineering - BE, Computer Science"  -> ("Bachelor of Engineering", "Computer Science")
    "MBA" / "Doctor of Medicine"                      -> (unchanged, None)
    """
    text = clean(text)
    if not text:
        return None, None
    deg, rest = text, None
    m_in = re.search(r"\s+in\s+", text, re.IGNORECASE)
    m_sep = _DEGREE_SEP_RE.search(text)
    # Split at whichever comes first: " in " or a separator (",", "|", " - ", dashes).
    m = min((x for x in (m_in, m_sep) if x), key=lambda x: x.start(), default=None)
    if m:
        deg, rest = text[: m.start()], text[m.end() :]
    else:
        # "B.S. Computer Science": an abbreviation followed by the field.
        m = re.match(r"^((?:[A-Z][A-Za-z]{0,3}\.){1,4}|[A-Z]{2,5}\b)\s+(.+)$", text)
        if m and degree_level(m.group(1)) not in (None, "other"):
            deg, rest = m.group(1), m.group(2)
    field = None
    if rest:
        rest = re.sub(r"\([^)]*\)", " ", rest)  # "(M.S.)", "(Hons)"
        for part in _DEGREE_SEP_RE.split(rest):
            part = clean(part.strip(" ,:;"))
            if not part:
                continue
            # LinkedIn style "Bachelor of Engineering - BE, Computer Science": skip the abbreviation.
            if len(part) <= 8 and degree_level(part) not in (None, "other"):
                continue
            # Trailing GPA / honours / dates are not the field.
            if not re.search(
                r"\b(c?gpa|grade|percentage|honou?rs|cum laude)\b|\d", part, re.IGNORECASE
            ):
                field = part
            break
    return clean(deg), field


# --------------------------------------------------------------------------- skills & urls

_BULLETS = "•·●▪‣◦○⦁⋅∙⚫⬤⚬■□►▸➢✓✔◆◇"
_LABEL_RE = re.compile(r"^\s*([^:,;]{1,40}?)\s*:\s*(?=\S)")


def _split_outside_parens(text: str, seps: str) -> list[str]:
    out, buf, depth = [], [], 0
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if depth == 0 and ch in seps:
            out.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    out.append("".join(buf))
    return out


def split_skill_lines(lines: Sequence[str]) -> list[str]:
    """Turn skills-section lines into skill items.

    Splits on commas, semicolons, pipes and bullet characters (not inside parentheses,
    so "Python (Django, Flask)" stays whole), drops a leading "Label:" category prefix
    of at most 4 words, strips trailing periods, and de-duplicates case-insensitively.
    "/" is not a separator (CI/CD, TCP/IP).
    """
    items: list[str] = []
    for raw in lines:
        line = clean(raw)
        if not line:
            continue
        for chunk in _split_outside_parens(line, ",;|" + _BULLETS):
            chunk = clean(chunk)
            if not chunk:
                continue
            m = _LABEL_RE.match(chunk)
            if m and len(m.group(1).split()) <= 4:
                chunk = chunk[m.end() :]
            chunk = clean(re.sub(r"^(?:and|&)\s+", "", chunk.strip(" .-–—*")))
            if chunk and not chunk.endswith(":"):
                items.append(chunk)
    return dedupe(items)


def _bare_url(url: str) -> str:
    url = re.sub(r"^\s*(?:https?://)?(?:www\.)?", "", url.strip(), flags=re.IGNORECASE)
    return url.rstrip("/")


def classify_urls(urls: Iterable[str | None]) -> dict[str, str | None]:
    """Route URLs into linkedin / github / website (first of each kind wins).

    The scheme ("https://") and "www." are dropped and a trailing "/" is removed, which
    matches the bare form used in bench/SCHEMA.md ("linkedin.com/in/janedoe").
    """
    out: dict[str, str | None] = {"linkedin": None, "github": None, "website": None}
    for url in urls:
        url = clean(url)
        if not url:
            continue
        bare = _bare_url(url)
        low = bare.lower()
        key = (
            "linkedin" if "linkedin.com" in low else "github" if "github.com" in low else "website"
        )
        if out[key] is None:
            out[key] = bare
    return out


# --------------------------------------------------------------------------- order helpers


def zip_pad(*lists):
    return zip_longest(*lists, fillvalue=None)


def pair_by_proximity(
    left: Sequence[str] | None, right: Sequence[str] | None, text: str
) -> list[tuple[str | None, str | None]]:
    """Pair two entity lists (e.g. designations and companies) by where they occur.

    Each item is placed at its first occurrence in `text`; pairs are formed greedily,
    closest (left, right) first, so a title is matched with the company written next to
    it rather than with whatever happens to share its list index. Unpaired items become
    half-filled pairs. Pairs come back in document order. Items not found in `text` fall
    back to plain positional zipping after the found ones.
    """
    low = text.lower()
    left, right = list(left or []), list(right or [])
    lpos = [low.find(s.lower()) for s in left]
    rpos = [low.find(s.lower()) for s in right]
    cand = sorted(
        (abs(lp - rp), i, j)
        for i, lp in enumerate(lpos) if lp >= 0
        for j, rp in enumerate(rpos) if rp >= 0
    )  # fmt: skip
    used_l, used_r, pairs = set(), set(), []
    for _, i, j in cand:
        if i not in used_l and j not in used_r:
            used_l.add(i), used_r.add(j)
            pairs.append((min(lpos[i], rpos[j]), left[i], right[j]))
    pairs += [
        (lpos[i], left[i], None) for i in range(len(left)) if i not in used_l and lpos[i] >= 0
    ]
    pairs += [
        (rpos[j], None, right[j]) for j in range(len(right)) if j not in used_r and rpos[j] >= 0
    ]
    out = [(a, b) for _, a, b in sorted(pairs, key=lambda t: t[0])]
    lost_l = [left[i] for i in range(len(left)) if lpos[i] < 0]
    lost_r = [right[j] for j in range(len(right)) if rpos[j] < 0]
    out += list(zip_longest(lost_l, lost_r, fillvalue=None))
    return out


# --------------------------------------------------------------------------- subprocess worker


class JsonLineWorker:
    """A long-lived child process that answers one JSON line per request line.

    Used so per-document cost reflects parsing, not interpreter start-up. Thread-safe,
    fork-safe (a forked child starts its own worker), restarts after a crash or timeout,
    and recycles itself every `max_requests` documents to bound memory.
    """

    def __init__(self, argv: list[str], cwd: str | None = None, env: dict | None = None,
                 timeout: float = 120.0, max_requests: int = 200):  # fmt: skip
        self.argv, self.cwd, self.env = argv, cwd, env
        self.timeout, self.max_requests = timeout, max_requests
        self._proc: subprocess.Popen | None = None
        self._pid = None
        self._lines: queue.Queue = queue.Queue()
        self._served = 0
        self._lock = threading.Lock()
        atexit.register(self.close)

    def _start(self) -> None:
        self._proc = subprocess.Popen(
            self.argv, cwd=self.cwd, env=self.env, text=True, encoding="utf-8",
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=1,
        )  # fmt: skip
        self._pid = os.getpid()
        self._served = 0
        self._lines = queue.Queue()
        proc, lines = self._proc, self._lines

        def pump():
            for line in proc.stdout:
                lines.put(line)
            lines.put(None)  # EOF

        threading.Thread(target=pump, daemon=True).start()

    def close(self) -> None:
        proc, self._proc = self._proc, None
        if proc is None or self._pid != os.getpid():
            return
        try:
            proc.stdin.close()
            proc.wait(timeout=5)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            proc.kill()

    def request(self, line: str) -> dict:
        with self._lock:
            if (
                self._proc is None
                or self._pid != os.getpid()
                or self._proc.poll() is not None
                or self._served >= self.max_requests
            ):
                if self._pid == os.getpid():
                    self.close()
                self._start()
            self._served += 1
            try:
                self._proc.stdin.write(line.replace("\n", " ") + "\n")
                self._proc.stdin.flush()
                out = self._lines.get(timeout=self.timeout)
            except queue.Empty:
                self._proc.kill()
                self._proc = None
                raise TimeoutError(f"{self.argv[0]} worker timed out after {self.timeout}s")
            except BrokenPipeError:
                self._proc = None
                raise RuntimeError(f"{self.argv[0]} worker died")
            if out is None:
                self._proc = None
                raise RuntimeError(f"{self.argv[0]} worker exited unexpectedly")
            return json.loads(out)
