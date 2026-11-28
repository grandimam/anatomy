"""Skill recognition and normalisation.

Two complementary paths:

* **skills sections** are parsed structurally (category labels, delimiters,
  parenthesised groups, proficiency suffixes). Every item is kept, even when
  it is not in the taxonomy, because the candidate explicitly listed it.
* **free text** (experience bullets, projects, summary) is scanned with an
  n-gram matcher against the taxonomy. Ambiguous names that double as English
  words ("Go", "Swift", "Spring") need exact casing and nearby skill context.
"""

from __future__ import annotations

import itertools
import json
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache
from importlib import resources
from pathlib import Path

from anatomy.lexicon import LANGUAGE_PROFICIENCY, SPOKEN_LANGUAGES
from anatomy.textutil import strip_bullet

_TOKEN = re.compile(r"\.?[A-Za-z0-9+#][A-Za-z0-9+#.\-/'’]*[A-Za-z0-9+#]|[A-Za-z0-9+#]")
_VERSION = re.compile(r"^v?\d+(?:\.\d+)*(?:\.x)?\+?$", re.IGNORECASE)
_TRAILING_VERSION = re.compile(r"^(.*?[a-z+#])[\s\-]?v?\d+(?:\.\d+)*(?:\.x)?\+?$", re.IGNORECASE)
_PROFICIENCY_TAIL = re.compile(
    r"\s*(?:[-–—:(]\s*)?(?:\(?\s*(?:expert|advanced|intermediate|beginner|basic|proficient|familiar|"
    r"working knowledge|novice|fluent|native|strong|good|excellent|level\s*\w+|\d+\+?\s*(?:years?|yrs?|y)"
    r"(?:\s+of\s+experience)?|\d{1,3}\s*%)\s*\)?)\s*$",
    re.IGNORECASE,
)
_RATING = re.compile(r"[★☆●○◉◯⬤■□▪▫•]{2,}|\(\s*\d(?:\.\d)?\s*/\s*\d+\s*\)|\b\d(?:\.\d)?\s*/\s*(?:5|10)\b")
_SPLIT_CHARS = ",;|•·▪●◦•"
_SENTENCE_START = re.compile(r"(?:^|[.!?]\s+)$")
_CONTEXT_WORDS = {"in", "using", "with", "and", "or", "on", "via", "including", "like", "of"}


@dataclass(frozen=True)
class SkillEntry:
    name: str
    category: str
    ambiguous: bool
    forms: tuple[str, ...]  # canonical name + aliases as written


@dataclass
class SkillHit:
    entry: SkillEntry | None
    surface: str
    span: tuple[int, int] = (0, 0)


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().strip()
    text = text.replace("’", "'")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" .,;:()[]{}\"'")


def _squash(text: str) -> str:
    return re.sub(r"[\s.\-_]", "", _key(text))


class Taxonomy:
    def __init__(self, data: dict | None):
        self.by_key: dict[str, SkillEntry] = {}
        self.by_squash: dict[str, SkillEntry] = {}
        self.ambiguous_keys: set[str] = set()
        self.max_ngram = 1
        for item in (data or {}).get("skills", []):
            forms = (item["name"], *item.get("aliases", []))
            entry = SkillEntry(item["name"], item.get("category", "other"), bool(item.get("ambiguous")), forms)
            short = [f for f in forms if _is_short_form(f)]
            for form in forms:
                k = _key(form)
                if not k:
                    continue
                if entry.ambiguous and _form_is_ambiguous(form, has_short=bool(short)):
                    self.ambiguous_keys.add(k)
                self.by_key.setdefault(k, entry)
                sq = _squash(form)
                if len(sq) >= 4:
                    self.by_squash.setdefault(sq, entry)
                self.max_ngram = max(self.max_ngram, len(k.split()))
        self.max_ngram = min(self.max_ngram, 6)

    def __len__(self) -> int:
        return len({e.name for e in self.by_key.values()})

    def lookup(self, text: str) -> SkillEntry | None:
        k = _key(text)
        if not k:
            return None
        hit = self.by_key.get(k)
        if hit:
            return hit
        m = _TRAILING_VERSION.match(k)
        if m:
            hit = self.by_key.get(m.group(1).strip())
            if hit:
                return hit
        sq = _squash(k)
        if len(sq) >= 4:
            return self.by_squash.get(sq)
        return None

    def find(self, text: str, list_context: bool = False) -> list[SkillHit]:
        """Scan text for taxonomy skills."""
        tokens = [(m.group(0), m.start(), m.end()) for m in _TOKEN.finditer(text)]
        hits: list[SkillHit] = []
        i = 0
        while i < len(tokens):
            matched = False
            for n in range(min(self.max_ngram, len(tokens) - i), 0, -1):
                window = tokens[i : i + n]
                if n > 1 and any(not text[a[2] : b[1]].isspace() for a, b in itertools.pairwise(window)):
                    continue
                phrase = " ".join(t[0] for t in window)
                entry = self.by_key.get(_key(phrase))
                if entry is None and n == 1:
                    entry = self.lookup(phrase)
                if entry is None:
                    continue
                start, end = window[0][1], window[-1][2]
                surface = text[start:end]
                if _key(phrase) in self.ambiguous_keys and not self._accept_ambiguous(entry, surface, text, start, end, list_context):
                    continue
                # swallow a trailing version number: "Python 3.11", "Vue 3"
                j = i + n
                if j < len(tokens) and _VERSION.match(tokens[j][0]) and text[end : tokens[j][1]].isspace():
                    end = tokens[j][2]
                    j += 1
                hits.append(SkillHit(entry, surface, (start, end)))
                i = j
                matched = True
                break
            if not matched:
                tok = tokens[i][0]
                if "/" in tok or "-" in tok:
                    offset = tokens[i][1]
                    for part in re.finditer(r"[^/\-]+", tok):
                        entry = self.lookup(part.group(0))
                        if entry and (_key(part.group(0)) not in self.ambiguous_keys or part.group(0) in entry.forms):
                            s = offset + part.start()
                            hits.append(SkillHit(entry, part.group(0), (s, s + len(part.group(0)))))
                i += 1
        return hits

    def _accept_ambiguous(self, entry, surface, text, start, end, list_context) -> bool:
        exact_case = surface in entry.forms
        if list_context:
            return exact_case or len(surface) > 2 or text.strip() == surface
        if not exact_case:
            return False
        before = text[:start]
        if _SENTENCE_START.search(before):
            return False
        prev_word = re.findall(r"[A-Za-z]+", before[-20:])
        if prev_word and prev_word[-1].lower() in _CONTEXT_WORDS:
            return True
        # A capitalised, non-sentence-initial proper-noun form ("Designed Airflow
        # DAGs") is a strong signal for names of 3+ characters.
        if len(surface) >= 3 and surface[0].isupper() and not text.isupper() and not _is_title_case_line(text):
            return True
        window = text[max(0, start - 60) : end + 60]
        others = [h for h in self.find_simple(window) if h.name != entry.name]
        return bool(others)

    def find_simple(self, text: str) -> list[SkillEntry]:
        out = []
        for m in _TOKEN.finditer(text):
            e = self.by_key.get(_key(m.group(0)))
            if e and _key(m.group(0)) not in self.ambiguous_keys:
                out.append(e)
        return out


def _is_short_form(form: str) -> bool:
    return len(re.sub(r"[^A-Za-z]", "", form)) <= 2 and not re.search(r"[+#]", form)


def _form_is_ambiguous(form: str, has_short: bool) -> bool:
    """The taxonomy flags whole skills; decide per surface form. Short tokens
    ("JS", "R", "Go") and single common words ("Swift", "Spring") are
    ambiguous; multi-word phrases and symbol/camel-case names are not."""
    if _is_short_form(form):
        return True
    if has_short:
        return False  # flagged because of a short alias ("JavaScript" via "JS")
    if " " in form.strip() or re.search(r"[.+#/\d]", form):
        return False
    return not re.search(r"[a-z][A-Z]", form)  # camelCase brands are distinctive


def _is_title_case_line(text: str) -> bool:
    words = [w for w in re.findall(r"\b[A-Za-z][a-z]+\b", text) if len(w) > 3]
    return len(words) >= 3 and sum(w[0].isupper() for w in words) / len(words) > 0.8


@lru_cache(maxsize=4)
def load_taxonomy(path: str | None = None) -> Taxonomy:
    try:
        if path:
            data = json.loads(Path(path).read_text())
        else:
            data = json.loads(resources.files("anatomy.data").joinpath("skills.json").read_text())
    except (FileNotFoundError, ModuleNotFoundError, json.JSONDecodeError):
        data = None
    return Taxonomy(data)


# --------------------------------------------------------------------------- skills section


@dataclass
class ListedSkill:
    surface: str
    category_label: str | None
    entry: SkillEntry | None


def _split_top_level(text: str) -> list[str]:
    items, depth, buf = [], 0, []
    for ch in text:
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth = max(0, depth - 1)
        if depth == 0 and ch in _SPLIT_CHARS:
            items.append("".join(buf))
            buf = []
        else:
            buf.append(ch)
    items.append("".join(buf))
    return [i.strip() for i in items if i.strip()]


def _clean_item(item: str) -> str:
    item = strip_bullet(item)
    item = _RATING.sub("", item)
    for _ in range(2):
        item = _PROFICIENCY_TAIL.sub("", item)
    return item.strip(" .:-–—*").strip()


def parse_skill_lines(lines: list[str], taxonomy: Taxonomy) -> tuple[list[ListedSkill], list[str]]:
    """Returns (skills, spoken_languages_found)."""
    out: list[ListedSkill] = []
    spoken: list[str] = []
    label: str | None = None
    for raw in lines:
        text = strip_bullet(raw.strip())
        if not text:
            continue
        text = re.sub(r"\s+/\s+", ", ", text)  # "ANSYS / Siemens NX" (spaced slash = separator)
        m = re.match(r"^([^:：]{1,40}?)\s*[:：]\s*(.*)$", text)
        if m and len(m.group(1).split()) <= 5 and (
            not taxonomy.lookup(m.group(1)) or re.search(r"[,;|•·]", m.group(2)) or not m.group(2).strip()
        ):
            label = m.group(1).strip()
            text = m.group(2).strip()
            if not text:
                continue
        for item in _split_top_level(text):
            for piece in _expand_parens(item, taxonomy):
                piece = _clean_item(piece)
                if not piece or len(piece) > 60:
                    continue
                if piece.lower() in SPOKEN_LANGUAGES and not taxonomy.lookup(piece):
                    spoken.append(piece)
                    continue
                entry = taxonomy.lookup(piece)
                if entry is not None:
                    out.append(ListedSkill(piece, label, entry))
                    continue
                words = piece.split()
                if len(words) <= 5 and not re.search(r"[.!?]$", piece):
                    if "/" in piece and all(taxonomy.lookup(p) for p in piece.split("/") if p.strip()):
                        for p in piece.split("/"):
                            if p.strip():
                                out.append(ListedSkill(p.strip(), label, taxonomy.lookup(p)))
                        continue
                    out.append(ListedSkill(piece, label, None))
                else:
                    for hit in taxonomy.find(piece, list_context=True):
                        out.append(ListedSkill(hit.surface, label, hit.entry))
    return out, spoken


def _expand_parens(item: str, taxonomy: Taxonomy) -> list[str]:
    m = re.match(r"^(.*?)\s*\((.*)\)\s*(.*)$", item)
    if not m:
        return [item]
    head, inner, tail = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
    if _PROFICIENCY_TAIL.fullmatch(" " + inner) or re.fullmatch(r"[\d.+\s]*(?:years?|yrs?|y)?", inner, re.IGNORECASE):
        return [head + (" " + tail if tail else "")]
    if inner.lower() in LANGUAGE_PROFICIENCY:
        return [head]
    if "," in inner or ";" in inner or "/" in inner:
        parts = [p.strip() for p in re.split(r"[,;/]", inner) if p.strip()]
        return ([head] if head else []) + parts
    # "Amazon Web Services (AWS)": an alias in parens
    if taxonomy.lookup(inner) and taxonomy.lookup(head) and taxonomy.lookup(inner) == taxonomy.lookup(head):
        return [head]
    if taxonomy.lookup(inner) and not taxonomy.lookup(head) and head:
        return [head, inner]
    return [item]
