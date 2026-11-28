"""Contact block: name, headline, emails, phones, URLs, location."""

from __future__ import annotations

import re

import phonenumbers

from anatomy.entities.dates import find_ranges
from anatomy.entities.location import find_location, is_location
from anatomy.extract.document import Document, Line
from anatomy.lexicon import COUNTRIES, MAJOR_CITIES, SENIORITY_WORDS, TITLE_WORDS
from anatomy.models import Contact, Phone, Url
from anatomy.sections.detect import Section, match_heading
from anatomy.textutil import SEP_SPLIT, clean, smart_title

EMAIL_RE = re.compile(r"(?<![\w.+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,24}\b")
_OBFUSCATED_EMAIL = re.compile(
    r"\b([\w.+-]+)\s*[\[(]\s*at\s*[\])]\s*([\w-]+(?:\s*[\[(]\s*dot\s*[\])]\s*[\w-]+)+)", re.IGNORECASE
)
_URL_RE = re.compile(
    r"(?<![@\w.])(?:https?://)?(?:www\.)?"
    r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+"
    r"(?:com|io|dev|me|net|org|ai|co|app|xyz|tech|site|page|info|us|uk|in|de|ca|eu|ae|sh|so|gg|blog|design|codes|works|pro|space|online|portfolio|cv|link)"
    r"(?![\w-])(?:/[^\s,;|)\]>]*)?",
    re.IGNORECASE,
)
_NOT_WEBSITES = {"asp.net", "vb.net", "ado.net", "node.js", "vue.js", "next.js", "react.js", "d3.js", "three.js", "express.js"}
_URL_KINDS = [
    ("linkedin", re.compile(r"linkedin\.com/(?:in|pub|profile)/", re.IGNORECASE)),
    ("github", re.compile(r"github\.com/[^/\s]+", re.IGNORECASE)),
    ("gitlab", re.compile(r"gitlab\.com/", re.IGNORECASE)),
    ("stackoverflow", re.compile(r"stackoverflow\.com/", re.IGNORECASE)),
    ("twitter", re.compile(r"(?:twitter|x)\.com/", re.IGNORECASE)),
    ("kaggle", re.compile(r"kaggle\.com/", re.IGNORECASE)),
    ("medium", re.compile(r"medium\.com/", re.IGNORECASE)),
    ("behance", re.compile(r"behance\.net/", re.IGNORECASE)),
    ("dribbble", re.compile(r"dribbble\.com/", re.IGNORECASE)),
]
_IGNORED_LINK_HOSTS = re.compile(r"(?:mailto:|tel:|maps\.google|goo\.gl/maps|calendly\.com)", re.IGNORECASE)
_NAME_NOISE = re.compile(r"\b(?:resume|résumé|curriculum vitae|cv|profile)\b", re.IGNORECASE)
_REGION_HINTS = {
    "india": "IN", "united kingdom": "GB", "uk": "GB", "england": "GB", "london": "GB",
    "united arab emirates": "AE", "uae": "AE", "dubai": "AE", "abu dhabi": "AE", "germany": "DE",
    "berlin": "DE", "munich": "DE", "france": "FR", "paris": "FR", "canada": "CA", "toronto": "CA",
    "australia": "AU", "sydney": "AU", "singapore": "SG", "saudi arabia": "SA", "riyadh": "SA",
    "pakistan": "PK", "nigeria": "NG", "brazil": "BR", "netherlands": "NL", "amsterdam": "NL",
    "spain": "ES", "madrid": "ES", "italy": "IT", "ireland": "IE", "dublin": "IE", "mexico": "MX",
    "philippines": "PH", "egypt": "EG", "kenya": "KE", "south africa": "ZA", "japan": "JP",
    "china": "CN", "hong kong": "HK", "qatar": "QA", "doha": "QA", "bangalore": "IN",
    "bengaluru": "IN", "mumbai": "IN", "delhi": "IN", "hyderabad": "IN", "pune": "IN", "chennai": "IN",
}


def extract_contact(doc: Document, sections: list[Section]) -> Contact:
    header_lines = _header_lines(doc, sections)
    header_text = "\n".join(ln.text for ln in header_lines)
    all_text = doc.text

    wrapped = _wrapped_tokens(doc.lines) if doc.kind == "pdf" else ""
    contact = Contact()
    contact.emails = _emails(all_text + "\n" + wrapped, doc)
    contact.urls = _urls(header_text + "\n" + wrapped, doc, contact.emails)
    region = _region_hint(header_text)
    contact.phones = _phones(header_lines, region) or _phones(doc.lines[:80], region)
    contact.name, name_idx = _name(doc, header_lines, contact.emails)
    contact.headline = _headline(header_lines, name_idx)
    contact.location = _location(header_lines)
    return contact


def _header_lines(doc: Document, sections: list[Section]) -> list[Line]:
    out: list[Line] = []
    seen = set()
    for sec in sections:
        if sec.kind in ("header", "contact"):
            for ln in sec.lines:
                if id(ln) not in seen:
                    seen.add(id(ln))
                    out.append(ln)
    # Also the top of page 1 above the first section heading, whatever
    # section reading order put it in (e.g. a main column after a sidebar).
    heading_tops = [s.heading_line.y0 for s in sections if s.heading_line is not None and s.heading_line.page == 0]
    limit = min(heading_tops) if heading_tops else float("inf")
    for ln in doc.lines[:15]:
        if ln.page == 0 and id(ln) not in seen and ln.y0 < limit + 1:
            seen.add(id(ln))
            out.append(ln)
    return out


def _wrapped_tokens(lines: list[Line]) -> str:
    """Re-join emails/URLs broken across lines in narrow sidebars:
    'yazganalp_durmus@examp' + 'le.com', 'www.linkedin.com/in/jenna-' +
    'stewart-c8b9db'. Conservative: a capitalised next word ('Profile') or a
    complete token of its own is never glued on."""
    out = []
    for prev, cur in zip(lines, lines[1:]):
        if prev.page != cur.page or prev.region != cur.region:
            continue
        ptoks = prev.text.split()
        ctoks = cur.text.split()
        if not ptoks or not ctoks:
            continue
        last, first = ptoks[-1], ctoks[0]
        if not re.match(r"^[\w.@/%+-]+$", first) or "@" in first or first.lower().startswith(("http", "www")):
            continue
        if not re.search(r"[A-Za-z]", first):
            continue
        if "@" in last:
            complete = bool(EMAIL_RE.fullmatch(last))
            if complete and not re.fullmatch(r"[a-z]{1,4}", first):
                continue
            out.append(last + first)
            continue
        url_like = "/" in last or last.lower().startswith(("http", "www")) or re.search(r"\.[a-z]{2,6}(?:/|$)", last)
        if not url_like and not last.endswith("-"):
            continue
        if not (first[0].islower() or first[0].isdigit() or first[0] in ".-_/"):
            continue
        if prev.region_x1 - prev.x1 > 0.12 * prev.region_width:
            continue  # previous line doesn't reach the right edge: not wrapped
        out.append(last + first)
    return "\n".join(out)


def _drop_prefixes(items: list[str]) -> list[str]:
    low = [i.lower() for i in items]
    return [i for i, li in zip(items, low) if not any(o != li and o.startswith(li) for o in low)]


def _emails(text: str, doc: Document) -> list[str]:
    found: list[str] = []
    for m in EMAIL_RE.finditer(text):
        e = m.group(0).rstrip(".")
        if e.lower() not in (x.lower() for x in found):
            found.append(e)
    for m in _OBFUSCATED_EMAIL.finditer(text):
        domain = re.sub(r"\s*[\[(]\s*dot\s*[\])]\s*", ".", m.group(2), flags=re.IGNORECASE)
        e = f"{m.group(1)}@{domain}"
        if e.lower() not in (x.lower() for x in found):
            found.append(e)
    for link in doc.links:
        if link.uri.lower().startswith("mailto:"):
            e = link.uri[7:].split("?")[0].strip()
            if EMAIL_RE.fullmatch(e) and e.lower() not in (x.lower() for x in found):
                found.append(e)
    return _drop_prefixes(found)


def _classify(url: str) -> str:
    for kind, rx in _URL_KINDS:
        if rx.search(url):
            return kind
    return "portfolio"


def _norm_url(url: str) -> str:
    url = url.strip().rstrip(".,;:)")
    url = re.sub(r"^https?://", "", url, flags=re.IGNORECASE)
    url = re.sub(r"^www\.", "", url, flags=re.IGNORECASE)
    return url.rstrip("/")


def _urls(header_text: str, doc: Document, emails: list[str]) -> list[Url]:
    email_domains = {e.split("@")[1].lower() for e in emails}
    found: dict[str, Url] = {}

    def add(raw: str, from_link: bool):
        if _IGNORED_LINK_HOSTS.search(raw):
            return
        u = _norm_url(raw)
        if not u or "@" in u or u.lower() in _NOT_WEBSITES:
            return
        host = u.split("/")[0].lower()
        if host in email_domains and "/" not in u:
            return
        kind = _classify(u)
        if kind == "portfolio" and not from_link and "." not in host:
            return
        key = u.lower()
        if key not in found:
            found[key] = Url(kind=kind, url=u)

    # Profile URLs can appear anywhere; personal websites only in the header.
    def matches(text: str):
        for m in _URL_RE.finditer(text):
            if text[m.end() : m.end() + 1] == "@" or (m.start() > 0 and text[m.start() - 1] == "@"):
                continue  # part of an email address ("mauro.so@example.com")
            yield m.group(0)

    for u in matches(doc.text):
        if _classify(u) != "portfolio":
            add(u, False)
    for u in matches(header_text):
        add(u, False)
    for link in doc.links:
        if link.uri.lower().startswith(("http", "www")):
            add(link.uri, True)
    # Prefer the most specific variant (with path), e.g. the re-joined URL.
    urls = list(found.values())
    out: list[Url] = []
    for u in urls:
        if any(
            o.kind == u.kind and o.url.lower() != u.url.lower() and o.url.lower().startswith(u.url.lower()) for o in urls
        ):
            continue
        out.append(u)
    # Profile links found only as annotations go first: they're usually the canonical ones.
    order = {"linkedin": 0, "github": 1}
    out.sort(key=lambda u: order.get(u.kind, 2))
    return out


def _region_hint(text: str) -> str:
    low = text.lower()
    for key, region in _REGION_HINTS.items():
        if re.search(rf"\b{re.escape(key)}\b", low):
            return region
    return "US"


def _phones(lines: list[Line], region: str) -> list[Phone]:
    out: list[Phone] = []
    seen = set()
    regions = [region] + [r for r in ("US", "GB", "IN", "AE", "DE", "FR", "AU", "CA", "SG") if r != region]
    for ln in lines:
        text = ln.text
        if sum(ch.isdigit() for ch in text) < 7:
            continue
        # Mask date ranges so '2019 - 2021' never looks like a phone number.
        masked = text
        for r in find_ranges(text):
            if r.is_range:
                s, e = r.span
                masked = masked[:s] + " " * (e - s) + masked[e:]
        for reg in regions:
            hits = list(phonenumbers.PhoneNumberMatcher(masked, reg, leniency=phonenumbers.Leniency.VALID))
            if not hits and reg == regions[0]:
                # Reserved/fictional ranges (UK 07700 900xxx, US 555) aren't
                # "valid" but are clearly phone numbers when written with a
                # country code or as a full national number.
                hits = [
                    h
                    for h in phonenumbers.PhoneNumberMatcher(masked, reg, leniency=phonenumbers.Leniency.POSSIBLE)
                    if h.raw_string.strip().startswith("+") or sum(ch.isdigit() for ch in h.raw_string) >= 10
                ]
            if hits:
                for h in hits:
                    e164 = phonenumbers.format_number(h.number, phonenumbers.PhoneNumberFormat.E164)
                    if e164 in seen:
                        continue
                    seen.add(e164)
                    out.append(
                        Phone(raw=h.raw_string.strip(), e164=e164, country=phonenumbers.region_code_for_number(h.number))
                    )
                break
    return out


def _name_candidate(text: str) -> str | None:
    text = _NAME_NOISE.sub(" ", text)
    text = re.split(r"\s[|•·–—]\s|\s{2,}|,\s", text)[0]
    text = clean(text.strip(" -–—|•·,"))
    if not text or len(text) > 48:
        return None
    if re.search(r"[\d@/:]|https?|www\.", text):
        return None
    tokens = text.split()
    if not 1 <= len(tokens) <= 5:
        return None
    if not all(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿĀ-ž'’.\-]+", t) for t in tokens):
        return None
    letters = [t for t in tokens if t[0].isalpha()]
    if not letters or not all(t[0].isupper() for t in letters if t.lower() not in {"van", "von", "de", "da", "del", "der", "di", "la", "le", "bin", "al", "el"}):
        return None
    low = {t.lower().strip(".") for t in tokens}
    if low & (TITLE_WORDS - {"chair"}) or (low & SENIORITY_WORDS and len(tokens) > 1 and low & TITLE_WORDS):
        return None
    if match_heading(text)[1] == 2:
        return None
    if text.lower() in MAJOR_CITIES or text.lower() in COUNTRIES or is_location(text):
        return None
    return text


def _name(doc: Document, header_lines: list[Line], emails: list[str]) -> tuple[str | None, int | None]:
    page0 = [ln for ln in doc.lines if ln.page == 0]
    if not page0:
        return None, None
    max_size = max(ln.size for ln in page0)
    body = doc.body_size or 10.0
    email_tokens: set[str] = set()
    for e in emails[:1]:
        local = e.split("@")[0].lower()
        email_tokens = {t for t in re.split(r"[._\-\d]+", local) if len(t) >= 2}
        email_tokens.add(local)
    header_ids = {id(ln) for ln in header_lines}
    best: tuple[float, str, int] | None = None
    for idx, ln in enumerate(page0[:40]):
        candidates = [ln.segments[0].text] if ln.segments else []
        if len(ln.segments) > 1:
            candidates.append(ln.text)
        for raw in candidates:
            name = _name_candidate(raw)
            if not name:
                continue
            tokens = name.split()
            score = 0.0
            if ln.size >= max_size - 0.1:
                score += 3
            elif ln.size >= 1.4 * body:
                score += 2
            elif ln.size >= 1.15 * body:
                score += 1
            if idx < 3:
                score += 2
            elif idx < 8:
                score += 1
            if id(ln) in header_ids:
                score += 1
            if ln.bold >= 0.8:
                score += 0.5
            if 2 <= len(tokens) <= 4:
                score += 1
            elif len(tokens) == 1:
                score -= 2
            low = {t.lower() for t in tokens}
            joined = "".join(t.lower() for t in tokens)
            if email_tokens and (low & email_tokens or any(joined.startswith(t) or t in joined for t in email_tokens if len(t) >= 4)):
                score += 2
            if best is None or score > best[0]:
                best = (score, name, idx)
    if best and best[0] >= 3:
        return smart_title(best[1]), best[2]
    # Fallback: derive from an email like jane.doe@...
    for e in emails[:1]:
        parts = [p for p in re.split(r"[._-]", e.split("@")[0]) if p.isalpha() and len(p) >= 2]
        if len(parts) >= 2:
            return " ".join(p.capitalize() for p in parts[:3]), None
    return (smart_title(best[1]), best[2]) if best and best[0] >= 2 else (None, None)


def _headline(header_lines: list[Line], name_idx: int | None) -> str | None:
    if name_idx is None:
        return None
    for ln in header_lines[:10]:
        text = ln.text
        first = re.split(r"\s[|•·]\s|\s{2,}", text)[0].strip()
        low = {t.lower().strip(",.") for t in first.split()}
        if not first or EMAIL_RE.search(first) or re.search(r"\d{3}", first) or len(first.split()) > 10:
            continue
        if low & TITLE_WORDS and not _name_candidate(first):
            return first
    return None


def _location(header_lines: list[Line]) -> str | None:
    texts = []
    for ln in header_lines[:15]:
        t = "   ".join(sg.text for sg in ln.segments) if ln.segments else ln.text
        if texts and texts[-1].rstrip().endswith(","):
            texts[-1] = texts[-1].rstrip() + " " + t  # "Port Harcourt," / "Nigeria"
        else:
            texts.append(t)
    for text in texts:
        if EMAIL_RE.fullmatch(text.strip()):
            continue
        # Split contact strips like "Austin, TX | (512) 555-0198 | jane@x.com".
        for part in re.split(SEP_SPLIT + r"|\s{2,}|\s[–—]\s", text):
            part = part.strip()
            if not part or "@" in part or re.search(r"https?://|www\.|\.com\b|linkedin|github", part, re.I):
                continue
            hit = find_location(part)
            if hit and not re.search(r"\d{3}[\s.-]?\d{3}", part):
                loc = hit[0]
                if loc.lower() in ("remote", "hybrid"):
                    continue
                return loc
            if part.lower() in MAJOR_CITIES or part.lower() in COUNTRIES:
                return part
    # Second pass: in a contact strip ("Pune · +91 98765 43210 · a@b.com"),
    # a leftover short proper-noun item is the location by elimination.
    for text in texts:
        parts = [p.strip() for p in re.split(SEP_SPLIT + r"|\s{2,}", text) if p.strip()]
        if len(parts) < 2 or not any(EMAIL_RE.search(p) or re.search(r"\d{3}.*\d{3}|linkedin|github|https?://|www\.", p, re.I) for p in parts):
            continue
        for part in parts:
            if EMAIL_RE.search(part) or re.search(r"\d|@|/|\.(?:com|io|dev|me|net|org)\b|linkedin|github", part, re.I):
                continue
            words = part.split()
            if 1 <= len(words) <= 4 and all(w[0].isupper() for w in words if w[0].isalpha()):
                low = {w.lower().strip(",.") for w in words}
                if not (low & TITLE_WORDS) and match_heading(part)[1] == 0:
                    return part
    return None
