"""Education entries: institution, degree (+ normalised level), field, dates, GPA."""

from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass
from dataclasses import field as dc_field

from anatomy.entities.dates import best_range, find_ranges
from anatomy.entities.location import find_location, is_location
from anatomy.extract.document import Line
from anatomy.lexicon import INSTITUTION_WORDS, MAJOR_CITIES, US_STATES
from anatomy.models import Dates, Education, Source
from anatomy.textutil import clean, is_bullet, merge_wrapped, strip_bullet

_FIELD_WORDS = r"(?:(?!(?:IN|AT|FROM|WITH)\b)[A-Z][\w&'’-]*)(?:\s+(?:and\s+|&\s+)?(?!(?:IN|AT|FROM|WITH)\b)[A-Z][\w&'’-]*){0,3}"
_OF = r"\s+(?i:of)\s+" + _FIELD_WORDS
_IN_OF = r"\s+(?i:in|of)\s+" + _FIELD_WORDS

_LONG_FORMS: list[tuple[str, re.Pattern]] = [
    ("doctorate", re.compile(r"\b(?:(?i:doctor)" + _OF + r"|(?i:doctorate)(?:\s+(?i:degree))?)")),
    ("master", re.compile(r"\b(?:(?i:master(?:'s|’s|s)?)(?:\s+(?i:degree))?(?:" + _OF + r")?)")),
    ("bachelor", re.compile(r"\b(?:(?i:bachelor(?:'s|’s|s)?)(?:\s+(?i:degree))?(?:" + _OF + r")?)")),
    ("associate", re.compile(r"\b(?:(?i:associate(?:'s|’s)?)\s+(?:(?i:degree)|(?i:of)\s+" + _FIELD_WORDS + r")|(?i:associate\s+in\s+(?:arts|science|applied science)))")),
    ("high_school", re.compile(r"\b(?:High\s+School(?:\s+Diploma)?|Secondary\s+School(?:\s+Certificate)?|Senior\s+Secondary|Higher\s+Secondary(?:\s+Certificate)?|GED|A[- ]Levels?|GCSEs?|International\s+Baccalaureate(?:\s+Diploma)?|IB\s+Diploma|Abitur|Baccalauréat)\b", re.IGNORECASE)),
    ("diploma", re.compile(r"\b(?:(?i:(?:post\s*graduate|graduate|advanced|higher\s+national)\s+diploma|diploma))(?:" + _IN_OF + r")?")),
    ("certificate", re.compile(r"\b(?:(?i:(?:graduate|professional|postgraduate)\s+)?(?i:certificate))(?:" + _IN_OF + r")?")),
]

_ABBREVIATIONS: dict[str, list[str]] = {
    "doctorate": ["Ph.D.", "PhD", "D.Phil.", "DPhil", "Ed.D.", "EdD", "M.D.", "MD", "J.D.", "JD", "D.B.A.", "DBA", "D.Sc.", "DSc", "Pharm.D.", "PharmD", "DNP", "PsyD", "Psy.D."],
    "master": ["M.S.", "MS", "M.Sc.", "MSc", "M.A.", "MA", "M.B.A.", "MBA", "M.Eng.", "MEng", "M.E.", "ME", "M.Tech.", "MTech", "M.C.A.", "MCA", "M.Com.", "MCom", "M.F.A.", "MFA", "M.P.H.", "MPH", "M.P.A.", "MPA", "MPP", "LL.M.", "LLM", "M.Ed.", "MEd", "M.S.W.", "MSW", "M.Phil.", "MPhil", "MRes", "M.Arch.", "MArch", "MSN", "M.S.N.", "MSE", "M.S.E.", "MiM", "EMBA"],
    "bachelor": ["B.S.", "BS", "B.Sc.", "BSc", "B.A.", "BA", "B.Eng.", "BEng", "B.E.", "BE", "B.Tech.", "BTech", "B.Com.", "BCom", "B.B.A.", "BBA", "B.C.A.", "BCA", "B.F.A.", "BFA", "B.Arch.", "BArch", "B.S.N.", "BSN", "LL.B.", "LLB", "B.Ed.", "BEd", "A.B.", "S.B.", "B.A.Sc.", "BASc", "B.Pharm", "BPharm", "B.Des.", "BDes", "BSE", "B.S.E.", "B.S.B.A.", "BSBA"],
    "associate": ["A.A.", "AA", "A.S.", "A.A.S.", "AAS", "A.A.Sc."],
}
_STATE_LIKE = {"MA", "ME", "MS", "MD", "AA", "AS", "BE", "DE", "IN", "PA"}


def _abbr_regex(abbr: str) -> str:
    parts = []
    for ch in abbr:
        if ch == ".":
            continue
        parts.append(re.escape(ch))
    core = r"\.?\s?".join(parts)
    return core + r"\.?"


_ABBR_RES: list[tuple[str, str, re.Pattern]] = []
for _level, _abbrs in _ABBREVIATIONS.items():
    for _a in _abbrs:
        _ABBR_RES.append((_level, _a, re.compile(rf"(?<![A-Za-z]){_abbr_regex(_a)}(?![A-Za-z])")))
_ABBR_RES.sort(key=lambda t: -len(t[1]))

_GPA = [
    re.compile(r"\b(?:c?gpa|grade point average|cpi|cgpa)\b\s*(?:of)?\s*[:=\-]?\s*(\d{1,2}(?:\.\d{1,3})?)\s*(?:/\s*(\d{1,2}(?:\.\d{1,2})?)|out of\s*(\d{1,2}(?:\.\d{1,2})?))?", re.IGNORECASE),
    re.compile(r"\b(\d(?:\.\d{1,3})?)\s*/\s*(4(?:\.0+)?|5(?:\.0+)?|10(?:\.0+)?)\s*(?:c?gpa)?\b", re.IGNORECASE),
    re.compile(r"\b(\d\.\d{1,3})\s*(?:c?gpa)\b", re.IGNORECASE),
]
_PERCENT = re.compile(r"\b(\d{2}(?:\.\d{1,2})?)\s*%")
_HONORS = re.compile(
    r"\b(?:summa cum laude|magna cum laude|cum laude|with (?:high(?:est)? )?(?:honou?rs|distinction)|first class(?: honou?rs)?|"
    r"upper second class|second class(?: upper| lower)?|2:1|dean'?s list|valedictorian|salutatorian|honou?rs)\b",
    re.IGNORECASE,
)


@dataclass
class _Edu:
    institution: str | None = None
    degree: str | None = None
    level: str | None = None
    field: str | None = None
    location: str | None = None
    rng: object = None
    gpa: str | None = None
    gpa_scale: str | None = None
    honors: list[str] = dc_field(default_factory=list)
    details: list[str] = dc_field(default_factory=list)
    lines: list[int] = dc_field(default_factory=list)
    page: int = 0


def detect_degree(text: str) -> tuple[str, str, tuple[int, int]] | None:
    """Return (level, degree text, span) for the first degree mention."""
    best = None
    for level, rx in _LONG_FORMS:
        m = rx.search(text)
        if m and (best is None or m.start() < best[2][0]):
            best = (level, m.group(0).strip(), (m.start(), m.start() + len(m.group(0).strip())))
    caps_line = text.isupper()
    for level, abbr, rx in _ABBR_RES:
        for m in rx.finditer(text):
            token = m.group(0).strip()
            bare = token.replace(".", "").replace(" ", "")
            if caps_line and "." not in token and len(bare) <= 2:
                continue
            if bare in _STATE_LIKE and "." not in token:
                before = text[: m.start()]
                after = text[m.end() :]
                if re.search(r",\s*$", before) and (not after.strip() or re.match(r"^\s*(?:\d{5}|[|•·)]|$)", after)):
                    continue  # "Boston, MA"
                if bare in US_STATES and re.search(r"[A-Z][a-z]+,\s*$", before):
                    continue
            if bare in {"AS", "IN", "BE", "ME", "MA"} and not re.search(r"\b(?:in|of)\b|,|\(", text[m.end() : m.end() + 6] + " ,"):
                # "AS" etc. only count when followed by a field ("BA in ...", "MA, History")
                if bare in {"AS", "IN"}:
                    continue
            if best is None or m.start() < best[2][0]:
                best = (level, token, (m.start(), m.end()))
            break
    return best


def _field_after(text: str, end: int) -> str | None:
    after = text[end:]
    # LinkedIn: "Master of Science - MS, Computer Science"
    after = re.sub(r"^\s*[-–—,]?\s*\(?(?:[A-Z]\.?){2,5}\.?\)?(?=\s*[,\-–—:]|\s*$)", "", after)
    m = re.match(r"^\s*(?:degree\s+)?(?:in|of|,|-|–|—|:|\()\s*(?:in\s+)?([^,;|()\[\]\n]+)", after)
    if not m:
        m = re.match(r"^\s+([A-Z][^,;|()\[\]\n]+)", after)
    if not m:
        return None
    fld = m.group(1)
    fld = re.split(r"\s+(?:at|from)\s+|\s[|•·–—-]\s|\s{2,}", fld)[0]
    for rr in find_ranges(fld):
        fld = fld.replace(rr.text, " ")
    fld = re.sub(r"\b(?:c?gpa|grade point average)\b.*$", "", fld, flags=re.IGNORECASE)
    fld = _HONORS.sub("", fld)
    fld = clean(fld).strip(" ,.-–—:()")
    if not fld or len(fld.split()) > 8 or _has_institution(fld) or is_location(fld):
        return None
    if not fld[0].isupper():
        return None
    return fld


def _field_before(text: str, start: int) -> str | None:
    before = text[:start].rstrip(" ,-–—(:")
    if not before:
        return None
    cand = re.split(r"\s[|•·–—-]\s|,\s|\s{2,}", before)[-1].strip()
    if not cand or len(cand.split()) > 6 or _has_institution(cand) or is_location(cand) or find_ranges(cand):
        return None
    if not cand[0].isupper():
        return None
    return cand


def _has_institution(text: str) -> bool:
    toks = {t.lower().strip(".,()") for t in re.split(r"[\s\-–]+", text)}
    return bool(toks & INSTITUTION_WORDS)


def _institution(text: str) -> str | None:
    chunks = [c.strip(" ,|·•-–—:()") for c in re.split(r"\s[|•·]\s|\s[–—-]\s|\s{2,}|,\s|\t", text)]
    chunks = [c for c in chunks if c]
    for i, c in enumerate(chunks):
        if _has_institution(c):
            name = c
            for rr in find_ranges(name):
                name = name.replace(rr.text, " ")
            deg = detect_degree(name)
            if deg and deg[2][0] > 0:
                name = name[: deg[2][0]]
            elif deg:
                name = name[deg[2][1] :]
                name = re.sub(r"^\s*(?:in|of)\s+[^,]+?\s+(?:at|from)\s+", "", name)
            name = re.sub(r"^\s*(?:at|from)\s+", "", name)
            name = clean(name).strip(" ,|·•-–—:()")
            next_is_region = i + 2 < len(chunks) and (re.fullmatch(r"[A-Z]{2}", chunks[i + 2]) or is_location(chunks[i + 2]))
            if i + 1 < len(chunks) and _is_campus_system(name) and chunks[i + 1].lower() not in name.lower() and not next_is_region:
                name = f"{name}, {chunks[i + 1]}"
            if name and len(name.split()) <= 10:
                return name
    return None


_CAMPUS_SYSTEMS = re.compile(
    r"^(?:University of (?:California|Wisconsin|Massachusetts|Illinois|Maryland|Colorado|Missouri|"
    r"North Carolina|Minnesota|Hawaii|Nebraska)|(?:Vietnam )?National University|State University of New York|"
    r"City University of New York|Indian Institute of Technology|National Institute of Technology)$",
    re.I,
)


def _is_campus_system(name: str) -> bool:
    """'University of California, Berkeley': the campus is part of the name.
    For other institutions a trailing city is the location."""
    return bool(_CAMPUS_SYSTEMS.match(name.strip()))


def _gpa(text: str) -> tuple[str, str | None] | None:
    for rx in _GPA:
        m = rx.search(text)
        if m:
            val = m.group(1)
            scale = next((g for g in m.groups()[1:] if g), None)
            try:
                if float(val) > (float(scale) if scale else 10.0):
                    continue
            except ValueError:
                continue
            return val, scale
    return None


def parse_education(lines: list[Line], line_index: dict[int, int], today: _dt.date | None = None) -> list[Education]:
    entries: list[_Edu] = []
    cur: _Edu | None = None
    logical = merge_wrapped(lines)
    leader = _leader(logical)
    for joined, group in logical:
        ln = group[0]
        # keep visual segment boundaries ("Northwestern University || Evanston, IL")
        text = joined if len(ln.segments) <= 1 else "   ".join(clean(sg.text) for sg in ln.segments)
        if not text.strip():
            continue
        idx = line_index.get(id(ln), -1)
        bullet = is_bullet(text)
        body = strip_bullet(text) if bullet else text
        inst = None if bullet else _institution(body)
        deg = detect_degree(body)
        rng = best_range(body)
        gpa = _gpa(body)
        honors = [m.group(0) for m in _HONORS.finditer(body)]
        if bullet and not deg:
            if cur is None:
                continue
            if gpa and not cur.gpa:
                cur.gpa, cur.gpa_scale = gpa
            cur.honors.extend(h for h in honors if h not in cur.honors)
            cur.details.append(body)
            cur.lines.append(idx)
            continue
        new = cur is None
        if cur is not None:
            if leader == "degree" and deg and cur.degree:
                new = True
            elif leader == "institution" and inst and cur.institution:
                new = True
            elif (inst and cur.institution) or (deg and cur.degree):
                new = True
            elif rng and rng.is_range and cur.rng is not None and not inst and not deg and (cur.degree or cur.institution):
                new = True
        if new:
            cur = _Edu(page=ln.page)
            entries.append(cur)
        cur.lines.append(idx)
        consumed = False
        if inst and not cur.institution:
            cur.institution = inst
            consumed = True
        if deg and not cur.degree:
            level, dtext, span = deg
            cur.degree = dtext.strip(" ,")
            cur.level = level
            cur.field = _field_after(body, span[1]) or _field_before(body, span[0])
            consumed = True
        if rng is not None and cur.rng is None:
            cur.rng = rng
            consumed = True
        if gpa and not cur.gpa:
            cur.gpa, cur.gpa_scale = gpa
            consumed = True
        for h in honors:
            if h not in cur.honors:
                cur.honors.append(h)
        if not cur.location:
            loc = _line_location(body, inst)
            if loc:
                cur.location = loc
                consumed = True
        if not consumed:
            if not cur.institution and _plausible_institution(body, ln, cur):
                cur.institution = body
            elif cur.degree and not cur.field and _plausible_field(body):
                cur.field = body
            else:
                cur.details.append(body)
    out = []
    for e in entries:
        if not (e.institution or e.degree):
            continue
        out.append(
            Education(
                institution=e.institution,
                degree=e.degree,
                degree_level=e.level,
                field=e.field,
                location=e.location,
                dates=_dates(e.rng, today),
                gpa=e.gpa,
                gpa_scale=e.gpa_scale,
                honors=e.honors,
                details=e.details,
                confidence=round(0.4 + 0.2 * bool(e.institution) + 0.2 * bool(e.degree) + 0.2 * bool(e.rng), 2),
                source=Source(page=e.page, section="education", lines=[i for i in e.lines if i >= 0]),
            )
        )
    return out


def _leader(logical: list[tuple[str, list]]) -> str | None:
    """Which line type opens an entry in this document: the degree or the
    institution? Taken from the first line that has either."""
    for text, _ in logical:
        if is_bullet(text):
            continue
        has_inst = _institution(text) is not None
        has_deg = detect_degree(text) is not None
        if has_inst and not has_deg:
            return "institution"
        if has_deg and not has_inst:
            return "degree"
        if has_deg and has_inst:
            return None
    return None


def _plausible_institution(text: str, ln: Line, cur: _Edu) -> bool:
    """A short, name-like line in an entry that still lacks an institution
    ('BrainStation', 'KAIST', 'Springboard')."""
    if find_ranges(text) or is_location(text) or _gpa(text) or _HONORS.search(text):
        return False
    words = text.split()
    if not 1 <= len(words) <= 8 or text.endswith((".", ":")):
        return False
    if re.match(r"(?i)(relevant )?(coursework|courses|thesis|dissertation|minor|major|concentration|activities)\b", text):
        return False
    caps = sum(w[0].isupper() for w in words if w[0].isalpha()) / max(1, sum(w[0].isalpha() for w in words))
    return caps >= 0.6 and (cur.degree is not None or ln.bold >= 0.6 or ln.italic >= 0.6)


def _plausible_field(text: str) -> bool:
    return (
        len(text.split()) <= 6
        and text[:1].isupper()
        and not find_ranges(text)
        and not _has_institution(text)
        and not is_location(text)
        and not re.search(r"[:.]$", text)
    )


def _line_location(text: str, inst: str | None) -> str | None:
    t = text
    if inst:
        t = t.replace(inst, " ")
    for rr in find_ranges(t):
        t = t.replace(rr.text, " ")
    for part in re.split(r"\s[|•·]\s|\s[–—-]\s|\s{2,}|\t", t):
        part = part.strip(" ,|·•-–—()")
        if not part:
            continue
        hit = find_location(part)
        if hit and len(hit[0]) >= len(part) * 0.6 and hit[0].lower() not in ("remote", "hybrid"):
            return hit[0]
        if part.lower() in MAJOR_CITIES:
            return part
    return None


def _dates(rng, today) -> Dates | None:
    if rng is None:
        return None
    return Dates(
        start=rng.start.iso() if rng.start else None,
        end=None if rng.current else (rng.end.iso() if rng.end else None),
        current=rng.current,
        expected=rng.expected,
        raw=rng.text.strip(),
        months=rng.months(today) if rng.is_range else None,
    )
