"""Benchmark adapter for OpenATS's deterministic CV reader
(chamals3n4/OpenATS, backend/src/modules/candidate/cv-text).

Runs OpenATS's own TypeScript code, unmodified, through the Node runner built by
bench/baselines/openats_cvtext/setup.sh, on the backend's own call path
(extractCvTextWithTimeout: a worker thread with a 30 s limit), and maps the
ExtractedCv / CvProfile it returns to the normalized record in bench/SCHEMA.md.

What the reader produces, by design ("Job titles, employer names and a list of skills
are deliberately not here", profile.ts): the cleaned text, the text split into
sections (key + heading + body), contacts (emails, phones, links), an estimate of
years of experience and the highest education level. No name, no location, no
experience or education entries. Mapping decisions and fairness notes:
bench/baselines/openats_cvtext/README.md.
"""

from __future__ import annotations

import functools
import importlib.util
import itertools
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "openats_cvtext"
# extractCvText() sniffs the bytes and accepts only PDF: a .docx is rejected with
# "Word files are not supported yet", anything else with "The file is not a PDF".
FORMATS = {"pdf"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "openats_cvtext"
_RUNNER = _BASE / "run.mjs"
_BUNDLES = (
    _BASE / "vendor" / "dist" / "cvtext.cjs",
    _BASE / "vendor" / "dist" / "extract-thread.cjs",
)
_UNPDF = _BASE / "node_modules" / "unpdf" / "package.json"
_MIN_NODE = 24  # OpenATS backend/package.json "engines": {"node": ">=24.x"}


def _load_common():
    try:
        from bench.baselines import common  # type: ignore

        return common
    except ImportError:  # adapter loaded by file path, repo root not on sys.path
        spec = importlib.util.spec_from_file_location(
            "_baselines_common", _ROOT / "bench" / "baselines" / "common.py"
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        return mod


C = _load_common()


def _node() -> str | None:
    return os.environ.get("OPENATS_NODE") or shutil.which("node")


@functools.lru_cache(maxsize=1)
def available() -> bool:
    node = _node()
    if not node or not (_RUNNER.exists() and _UNPDF.exists() and all(b.exists() for b in _BUNDLES)):
        return False
    try:
        out = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=20, check=False
        )
        major = int(re.match(r"v(\d+)", out.stdout.strip()).group(1))
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        return False
    return major >= _MIN_NODE


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        # The reader has its own 30 s limit per file (CV_EXTRACT_TIMEOUT_MS); this is a backstop.
        _worker = C.JsonLineWorker([_node(), str(_RUNNER), "--serve"], cwd=str(_BASE), timeout=60)
    return _worker


def run_native(path: Path) -> dict:
    """OpenATS's raw ExtractedCv for one file (status, fileType, text, profile, ...)."""
    if not available():
        raise RuntimeError(
            "OpenATS cv-text runner not built; run bench/baselines/openats_cvtext/setup.sh"
        )
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"OpenATS cv-text failed on {path}: {msg}")
    return reply["cv"]


# --------------------------------------------------------------------------- mapping

# Bullet glyphs the reader's cleanCvText() leaves alone ("∗", "–" ...); it only turns
# a few into "- ".
_BULLET_RE = re.compile(r"^\s*[-–—∗*•·▪◦‣●○■□➢➤►▶▸✓✔❖◆◇]+\s+")
_LABEL_START_RE = re.compile(r"^[^:,;]{1,40}:(?:\s|$)")
_LABEL_ONLY_RE = re.compile(r"^[^:,;]{1,40}:$")
_HYPHEN_END_RE = re.compile(r"[^\W\d_]-$")  # a letter, then "-" at the line end
_SEPS = ",;|·•"
_LIST_SPLIT = ",;|" + C._BULLETS  # same separators as common.split_skill_lines


def _strip_bullet(line: str) -> str:
    """Drop a leading bullet glyph, and stray leading punctuation left when a bold
    "Label" and its ": items" came out as two lines."""
    return _BULLET_RE.sub("", line).strip().lstrip(":;, ").strip()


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


def _sections(cv: dict, key: str) -> list[dict]:
    profile = cv.get("profile") or {}
    return [s for s in profile.get("sections") or [] if s.get("key") == key]


def _list_lines(section: dict) -> list[str]:
    """Lines of a list-type section (skills, certifications, languages).

    The body lines, plus content the reader put in the heading: a heading line is
    anything short and title-shaped that matches a keyword, so "Developer Tools: Celery,
    Git" (items after a colon) or "Google Analytics Certification, Google" (a comma; real
    headings have none) can become a heading. That content is kept.
    """
    lines: list[str] = []
    heading = C.clean(section.get("heading")) or ""
    if ":" in heading:
        rest = heading.split(":", 1)[1].strip()
        if rest:
            lines.append(rest)
    elif "," in heading:
        lines.append(heading)
    lines += [ln.strip() for ln in (section.get("text") or "").split("\n") if ln.strip()]
    return lines


def _reflow(lines: list[str], width: int) -> list[str]:
    """Rejoin list items that the PDF wrapped onto the next line.

    The reader returns visual lines, so "Cerner, HIPAA" + "Compliance, Infection Control,"
    is one list wrapped at the column edge. Without the page geometry a wrap can't always
    be told from a new row, so only these cases are joined:
      - a parenthesis left open on the line before, or a line starting with "(":
        "Dutch (Professional" + "Working)", "Chartered Financial Analyst" + "(CFA)";
      - a word hyphenated at the line end: "Event-" + "Driven Architecture".
    And in a delimited list (commas, semicolons, pipes, bullets), unless the line starts
    a new row (a bullet, or a "Label:" with or without items after it):
      - the line before ends with a separator (harmless: the separator still splits), or
      - the list is wrapped: of the lines followed by a continuation line, at least half
        end with a separator, so the ones that don't were cut mid-item (a list in a
        narrow column), or
      - the line's first word would not have fitted on the line before: that line plus
        the word is longer than 85% of `width`, the widest line in the document
        (character counts are only a proxy for width in a proportional font).
    A one-item-per-line list, or rows that each end inside the column, stay as they are.
    """
    if not lines:
        return lines

    def new_row(line: str) -> bool:
        return bool(_BULLET_RE.match(line) or _LABEL_START_RE.match(line))

    def ends_sep(line: str) -> bool:
        return line.rstrip().endswith(tuple(_SEPS))

    delimited = any(ch in ln for ln in lines for ch in _SEPS)
    candidates = [
        ends_sep(ln)
        for ln, nxt in itertools.pairwise(lines)
        if not new_row(nxt) and not _LABEL_ONLY_RE.match(ln)
    ]
    wrapped = delimited and any(candidates) and 2 * sum(candidates) >= len(candidates)
    out: list[str] = []
    prev = ""
    for line in lines:
        if out:
            if _HYPHEN_END_RE.search(out[-1]) and not new_row(line):
                out[-1] = out[-1].rstrip() + line
                prev = line
                continue
            if (
                out[-1].count("(") > out[-1].count(")")
                or line.startswith("(")
                or (
                    delimited
                    and not new_row(line)
                    and (
                        ends_sep(prev)
                        or wrapped
                        or len(prev) + 1 + len(line.split()[0]) > 0.85 * width
                    )
                )
            ):
                out[-1] = f"{out[-1].rstrip()} {line}"
                prev = line
                continue
        out.append(line)
        prev = line
    return out


def _width(cv: dict) -> int:
    return max((len(ln) for ln in (cv.get("text") or "").split("\n")), default=0)


def _skills(cv: dict) -> list[str]:
    lines: list[str] = []
    for s in _sections(cv, "skills"):
        lines += [_strip_bullet(ln) for ln in _reflow(_list_lines(s), _width(cv))]
    return C.split_skill_lines(lines)


_TRAILING_YEAR_RE = re.compile(r"\s*[(\[]\s*(?:19|20)\d{2}\s*[)\]]\s*$")
_CERT_SEP_RE = re.compile(r"\s+[—–-]\s+|\s+\|\s+")


def _cert_name(line: str) -> str | None:
    """'Name, Issuer, 2024' / 'Name — Issuer' / 'Name (2024)' -> 'Name'."""
    s = _TRAILING_YEAR_RE.sub("", _strip_bullet(line))
    s = _split_outside_parens(s, ",")[0]
    s = _CERT_SEP_RE.split(s, maxsplit=1)[0]
    return C.clean(s.strip(" .;:"))


def _certifications(cv: dict) -> list[str]:
    items: list[str] = []
    for s in _sections(cv, "certifications"):
        items += [n for n in (_cert_name(ln) for ln in _reflow(_list_lines(s), _width(cv))) if n]
    return C.dedupe(items)


_LANG_SPLIT_RE = re.compile(r"^(.*?)\s*(?::|\s[—–-]\s)\s*(.*)$")


def _language_name(item: str) -> str | None:
    """'Hindi (Mother tongue)' / 'Hindi: Native' / 'Turkish – Native speaker' -> the language.
    'Languages: English' -> 'English'."""
    s = re.sub(r"\s*[(\[][^)\]]*[)\]]", " ", _strip_bullet(item)).strip()
    m = _LANG_SPLIT_RE.match(s)
    if m and m.group(1) and m.group(2):
        left, right = m.group(1), m.group(2)
        s = right if re.search(r"\blanguages?\b", left, re.IGNORECASE) else left
    return C.clean(s.strip(" .;:"))


def _languages(cv: dict) -> list[str]:
    items: list[str] = []
    for s in _sections(cv, "languages"):
        for line in _reflow(_list_lines(s), _width(cv)):
            for chunk in _split_outside_parens(_strip_bullet(line), _LIST_SPLIT):
                name = _language_name(chunk)
                if name:
                    items.append(name)
    return C.dedupe(items)


def _summary(cv: dict) -> str | None:
    for s in _sections(cv, "summary"):
        text = C.clean(s.get("text"))
        if text:
            return text
    return None


def to_record(cv: dict) -> dict:
    """Map OpenATS's ExtractedCv to the normalized record (generously).

    status "empty" (a scan, or no usable text) has profile null: an empty record.
    """
    rec = C.empty_record()
    profile = cv.get("profile")
    if not profile:
        return rec
    contacts = profile.get("contacts") or {}
    emails = [e for e in (C.clean(x) for x in contacts.get("emails") or []) if e]
    phones = [p for p in (C.clean(x) for x in contacts.get("phones") or []) if p]
    rec["email"] = emails[0] if emails else None
    rec["phone"] = phones[0] if phones else None
    rec.update(C.classify_urls(contacts.get("links") or []))
    rec["summary"] = _summary(cv)
    rec["skills"] = _skills(cv)
    rec["certifications"] = _certifications(cv)
    rec["languages"] = _languages(cv)
    # Not produced by the reader: name, location, experience[], education[], projects
    # (only a "projects" section body, no names). experienceYears and educationLevel are
    # document-level estimates with no slot in the schema.
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
