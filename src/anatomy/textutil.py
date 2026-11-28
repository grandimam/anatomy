"""Small text helpers shared across stages."""

from __future__ import annotations

import re
import unicodedata

# Bullet glyphs seen in the wild, including Symbol/Wingdings private-use code
# points that Word emits into PDFs (U+F0B7 etc.).
BULLET_CHARS = set("•●○◦▪▫■□◆◇►▸▹‣⁃∙·✓✔✗➢➤➔→⇒♦❖⦿⦾⬤◉★☆∗⁎✱◾◼⦁❯➜▶-–—*>~+") | {chr(c) for c in range(0xF000, 0xF100)}
_BULLET_RE = re.compile(r"^\s*(?:[•●○◦▪▫■□◆◇►▸▹‣⁃∙·✓✔✗➢➤➔→⇒♦❖⦿⦾⬤◉★☆∗⁎✱◾◼⦁❯➜▶-]|[-–—*>~+](?=\s)|\d{1,2}[.)](?=\s))\s*")

# Inline separators people put between contact items / entry parts.
SEP_CHARS = "|•·◦▪▫♦◆◇⋄⬩●∙⋅■□►▸‣⁃✦✧★☆"
SEP_SPLIT = r"\s*[" + SEP_CHARS + r"]\s*"

PUNCT_STRIP = " \t\n\r.,;:|/\\-–—•·*_()[]{}\"'`"


def nfkc(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def is_bullet(text: str) -> bool:
    return bool(_BULLET_RE.match(text)) and len(text.strip()) > 1


def strip_bullet(text: str) -> str:
    return _BULLET_RE.sub("", text, count=1).strip()


def clean(text: str) -> str:
    text = text.replace("­", "").replace("\u200b", "").replace("﻿", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def norm_key(text: str) -> str:
    """Lowercase, accent-stripped, punctuation-free key for lexicon lookups."""
    text = nfkc(text).lower().replace("&", " and ")
    text = "".join(ch for ch in unicodedata.normalize("NFKD", text) if not unicodedata.combining(ch))
    text = re.sub(r"[^a-z0-9+#]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def collapse_spaced(text: str) -> str:
    """'E X P E R I E N C E' -> 'EXPERIENCE' (letter-spaced headings)."""
    tokens = text.split(" ")
    if len(tokens) >= 4 and sum(len(t) == 1 for t in tokens) >= 0.7 * len(tokens):
        words = re.split(r"\s{2,}", text)
        return " ".join(w.replace(" ", "") for w in words)
    return text


def smart_title(name: str) -> str:
    """Title-case an ALL-CAPS name without mangling particles and Mc/O' names."""
    if not name.isupper():
        return name
    out = []
    for word in name.lower().split():
        if word in {"van", "von", "de", "da", "del", "der", "di", "la", "le", "bin", "binti", "al", "el", "ibn"} and out:
            out.append(word)
            continue
        parts = re.split(r"([-'’])", word)
        fixed = []
        for p in parts:
            if p and p[0].isalpha():
                if p.startswith("mc") and len(p) > 2:
                    p = "Mc" + p[2:].capitalize()
                else:
                    p = p.capitalize()
            fixed.append(p)
        out.append("".join(fixed))
    return " ".join(out)


def word_count(text: str) -> int:
    return len(re.findall(r"[\w+#.&'-]+", text))


def merge_wrapped(lines: list, same_style: bool = True) -> list[tuple[str, list]]:
    """Join visually wrapped lines (a line that runs to its column's right
    edge, or ends with a connector, continued at the same indent).
    Returns [(text, [lines...])]."""
    out: list[tuple[str, list]] = []
    for ln in lines:
        text = clean(ln.text)
        if not text:
            continue
        if out:
            ptext, plines = out[-1]
            prev = plines[-1]
            connector = bool(re.search(r"(?:[–—&,/-]|\b(?:and|of|in|for|the|&))$", ptext))
            wrapped = prev.region_width > 1 and (prev.region_x1 - prev.x1) <= 0.15 * prev.region_width
            style_ok = not same_style or (
                abs(prev.size - ln.size) < 0.6 and (prev.bold >= 0.6) == (ln.bold >= 0.6) and (prev.italic >= 0.6) == (ln.italic >= 0.6)
            )
            aligned = abs(prev.x0 - ln.x0) <= 3 and prev.page == ln.page and prev.region == ln.region
            if (
                style_ok
                and aligned
                and (connector or wrapped)
                and not is_bullet(text)
                and not re.search(r"[.:;]$", ptext)
                and ln.gap_before < 0.8 * max(ln.size, 1)
                and len(prev.segments) <= 1
            ):
                out[-1] = (f"{ptext} {text}", plines + [ln])
                continue
        out.append((text, [ln]))
    return out
