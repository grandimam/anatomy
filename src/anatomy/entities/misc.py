"""Smaller sections: summary, certifications, languages, projects, awards,
publications, interests, courses."""

from __future__ import annotations

import datetime as _dt
import re

from anatomy.entities.dates import best_range, find_ranges
from anatomy.extract.document import Line
from anatomy.lexicon import LANGUAGE_PROFICIENCY, SPOKEN_LANGUAGES
from anatomy.models import Certification, Dates, Item, Language, Project
from anatomy.textutil import clean, is_bullet, strip_bullet, word_count

_ISSUERS = [
    "Amazon Web Services", "AWS", "Microsoft", "Google Cloud", "Google", "Cisco", "CompTIA", "PMI",
    "Project Management Institute", "Oracle", "Salesforce", "(ISC)²", "ISC2", "ISACA", "Coursera",
    "Udemy", "edX", "Scrum Alliance", "Scrum.org", "Linux Foundation", "CNCF", "HashiCorp", "IBM",
    "Meta", "Databricks", "Snowflake", "Red Hat", "VMware", "SAP", "Tableau", "HubSpot", "Adobe",
    "Axelos", "PeopleCert", "CFA Institute", "AICPA", "IIBA", "SHRM", "HRCI", "NVIDIA", "Kubernetes",
    "LinkedIn", "DeepLearning.AI", "Stanford", "Harvard", "MIT", "Udacity", "DataCamp", "freeCodeCamp",
    "Offensive Security", "EC-Council", "GIAC", "APICS", "ASCM", "ASQ", "IASSC", "Six Sigma",
]
_LEVEL_WORDS = {"associate", "professional", "specialty", "practitioner", "foundation", "foundational", "expert", "fundamentals", "advanced", "developer", "administrator", "architect"}
_URL = re.compile(r"(?:https?://)?(?:www\.)?(?:github\.com|gitlab\.com|[a-z0-9-]+\.(?:com|io|dev|app|ai|me|org|net))(?:/[^\s,;|)]*)?", re.IGNORECASE)


def merge_items(lines: list[Line], doc_kind: str) -> list[tuple[str, list[Line]]]:
    """Merge wrapped lines into logical list items."""
    items: list[tuple[str, list[Line]]] = []
    glyphs = any(is_bullet(clean(ln.text)) for ln in lines)
    prev: Line | None = None
    for ln in lines:
        t = clean(ln.text)
        if not t:
            continue
        bullet = is_bullet(t)
        body = strip_bullet(t) if bullet else t
        cont = False
        if items and prev is not None and not bullet:
            if body[:1].islower() or items[-1][0].endswith(("-", "–", "—", ",", "&", "/", " and", " of")) or glyphs and doc_kind != "docx":
                cont = True
            elif doc_kind == "pdf" and prev.region_width > 1 and prev.width >= 0.8 * prev.region_width:
                cont = not items[-1][0].endswith((".", ")"))
            elif body.lower() in _LEVEL_WORDS:
                cont = True
        if cont:
            text, lns = items[-1]
            items[-1] = (f"{text} {body}", lns + [ln])
        else:
            items.append((body, [ln]))
        prev = ln
    return items


def parse_summary(lines: list[Line]) -> str | None:
    text = " ".join(clean(strip_bullet(ln.text) if is_bullet(clean(ln.text)) else ln.text) for ln in lines)
    text = re.sub(r"(\w)- (\w)", r"\1\2", text)
    text = clean(text)
    return text or None


def parse_certifications(lines: list[Line], doc_kind: str) -> list[Certification]:
    out = []
    for text, _ in merge_items(lines, doc_kind):
        for piece in _split_multi(text):
            cert = _certification(piece)
            if cert:
                out.append(cert)
    return out


def _split_multi(text: str) -> list[str]:
    # "AWS SAA (2021); CKA (2022)" or "PMP | CSM"
    parts = [p.strip() for p in re.split(r"\s*[;|•·]\s*", text) if p.strip()]
    return parts or [text]


def _certification(text: str) -> Certification | None:
    raw = text
    date = None
    rng = best_range(text)
    if rng is not None:
        d = rng.end or rng.start
        date = d.iso() if d else None
        text = (text[: rng.span[0]] + text[rng.span[1] :])
        text = re.sub(r"(?i)\b(?:issued|earned|obtained|completed|expires?|expiry|valid until|credential id\s*\S+)\b:?", " ", text)
    text = re.sub(r"\(\s*\)", " ", text)
    text = clean(text).strip(" ,|·•-–—:()")
    if not text or len(text) < 2:
        return None
    issuer = None
    m = re.search(r"(?:\s*,|\s[-–—|]|\sby|\sfrom)\s+([^,–—|]+)$", text)
    if m:
        tail = m.group(1).strip(" ()")
        head_words = len(text[: m.start()].split())
        if _is_issuer(tail) or (head_words >= 2 and _issuer_shaped(tail)):
            issuer = tail
            text = text[: m.start()].strip(" ,-–—")
    if issuer is None:
        m = re.search(r"\(([^)]+)\)\s*$", text)
        if m and _is_issuer(m.group(1)):
            issuer = m.group(1).strip()
            text = text[: m.start()].strip()
    if issuer is None:
        for name in _ISSUERS:
            if re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text):
                issuer = name
                break
    return Certification(name=text, issuer=issuer, date=date, raw=raw)


def _issuer_shaped(text: str) -> bool:
    """'Scaled Agile', 'Dassault Systèmes', 'NCEES': a short proper name that
    isn't a certification level, date or acronym-in-parens of the name."""
    t = text.strip()
    words = t.split()
    if not 1 <= len(words) <= 5 or t.lower() in _LEVEL_WORDS:
        return False
    if re.search(r"\d{4}|certif|associate|professional|specialist|level|part\s+[iv\d]", t, re.I):
        return False
    return all(w[0].isupper() or w.lower() in {"of", "and", "for", "the", "&"} for w in words if w[0].isalpha())


def _is_issuer(text: str) -> bool:
    t = text.strip()
    if t.lower() in _LEVEL_WORDS or not t:
        return False
    if any(t.lower() == i.lower() or t.lower().startswith(i.lower() + " ") for i in _ISSUERS):
        return True
    return bool(re.search(r"\b(?:university|institute|academy|inc|llc|ltd|foundation|association|council|board)\b", t, re.IGNORECASE))


def parse_languages(lines: list[Line]) -> list[Language]:
    out: list[Language] = []
    seen = set()
    for ln in lines:
        text = strip_bullet(clean(ln.text))
        segments = [s.text for s in ln.segments] if len(ln.segments) > 1 else [text]
        for seg in segments:
            seg = strip_bullet(seg)
            label = None
            m = re.match(r"^([^:]{2,40}):\s*(.+)$", seg)
            if m and m.group(1).strip().lower() in LANGUAGE_PROFICIENCY:
                label, seg = m.group(1).strip(), m.group(2)
            depth = 0
            buf, parts = [], []
            for ch in seg:
                depth += ch == "("
                depth -= ch == ")"
                if depth == 0 and ch in ",;|•·/":
                    parts.append("".join(buf))
                    buf = []
                else:
                    buf.append(ch)
            parts.append("".join(buf))
            for part in parts:
                lang = _language(part, label)
                if lang and lang.name.lower() not in seen:
                    seen.add(lang.name.lower())
                    out.append(lang)
    return out


def _language(text: str, label: str | None) -> Language | None:
    t = clean(text).strip(" -–—:")
    if not t:
        return None
    low = t.lower()
    name = None
    for lang in sorted(SPOKEN_LANGUAGES, key=len, reverse=True):
        m = re.search(rf"(?<![\w]){re.escape(lang)}(?![\w])", low)
        if m:
            name = t[m.start() : m.end()]
            rest = (t[: m.start()] + " " + t[m.end() :]).strip(" -–—:()")
            break
    if name is None:
        return None
    prof = clean(re.sub(r"[()]", " ", rest)).strip(" -–—:,") or label
    if prof and not any(p in prof.lower() for p in LANGUAGE_PROFICIENCY):
        prof = label
    name = name[0].upper() + name[1:]
    return Language(name=name, proficiency=prof or None)


def parse_projects(lines: list[Line], doc_kind: str, today: _dt.date | None = None) -> list[Project]:
    projects: list[Project] = []
    cur: Project | None = None
    body_bold = _base_bold(lines)
    prev_body = True
    for text, lns in merge_items(lines, doc_kind):
        ln = lns[0]
        bullet = is_bullet(clean(ln.text))
        header = (
            not bullet
            and word_count(text) <= 16
            and not text.endswith(".")
            and (ln.bold >= 0.6 > body_bold or (ln.segments and ln.segments[0].bold >= 0.8 > body_bold) or best_range(text) is not None or prev_body or cur is None)
        )
        if header and (cur is None or prev_body or not cur.bullets):
            name, dates, url = _project_header(text, today)
            if cur is not None and not cur.bullets and cur.name and not dates and prev_body is False:
                pass
            cur = Project(name=name, dates=dates, url=url)
            projects.append(cur)
            prev_body = False
            continue
        if cur is None:
            cur = Project()
            projects.append(cur)
        cur.bullets.append(text)
        if cur.url is None:
            m = _URL.search(text)
            if m and ("github" in m.group(0).lower() or "/" in m.group(0)):
                cur.url = m.group(0)
        prev_body = True
    return [p for p in projects if p.name or p.bullets]


def _base_bold(lines: list[Line]) -> float:
    if not lines:
        return 0.0
    return sum(ln.bold for ln in lines) / len(lines)


def _project_header(text: str, today) -> tuple[str | None, Dates | None, str | None]:
    dates = None
    rng = best_range(text)
    if rng is not None:
        dates = Dates(
            start=rng.start.iso() if rng.start else (rng.end.iso() if rng.end else None),
            end=None if rng.current else (rng.end.iso() if rng.end else None),
            current=rng.current,
            raw=rng.text.strip(),
            months=rng.months(today) if rng.is_range else None,
        )
        text = text[: rng.span[0]] + " " + text[rng.span[1] :]
    url = None
    m = _URL.search(text)
    if m:
        url = m.group(0)
        text = text.replace(url, " ")
    text = clean(text).strip(" ,|·•-–—:()")
    name = re.split(r"\s[|•·–—]\s|\s-\s|:\s|\s{2,}", text)[0].strip(" ,|·•-–—:()") if text else None
    return (name or None), dates, url


def parse_items(lines: list[Line], doc_kind: str) -> list[Item]:
    out = []
    for text, _ in merge_items(lines, doc_kind):
        rng = find_ranges(text)
        date = None
        if rng:
            d = rng[-1].end or rng[-1].start
            date = d.iso() if d else None
        out.append(Item(text=text, date=date))
    return out


def parse_list(lines: list[Line]) -> list[str]:
    out: list[str] = []
    for ln in lines:
        text = strip_bullet(clean(ln.text))
        segs = [s.text for s in ln.segments] if len(ln.segments) > 1 else [text]
        for seg in segs:
            seg = re.sub(r"^[^:]{1,30}:\s*", "", strip_bullet(seg))
            for part in re.split(r"\s*[,;|•·]\s*", seg):
                part = part.strip(" .")
                if part and len(part) <= 60 and part.lower() not in (o.lower() for o in out):
                    out.append(part)
    return out
