"""Benchmark adapter for gogsbread/ResumeParser (https://github.com/gogsbread/ResumeParser).

A rule-based Java parser built on GATE 8.0 / ANNIE (JAPE grammars + gazetteers) with
Apache Tika for file conversion. It runs in a persistent JVM started by
bench/baselines/gate_resumeparser/run.sh (built by setup.sh in that directory); this
adapter talks to it over a pipe and maps the upstream JSON to the normalized record in
bench/SCHEMA.md. Every mapping decision is documented in
bench/baselines/gate_resumeparser/README.md.

GATE_RESUMEPARSER_MODE=cli runs the unmodified upstream CLI (ResumeParserProgram.main)
in a fresh JVM per document instead of the persistent worker (about 2 s per document);
see the README for why the two can differ on a few tie-broken fields.
"""

from __future__ import annotations

import functools
import html
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

NAME = "gate_resumeparser"
# Upstream's own extension switch (ResumeParserProgram.parseToHTMLUsingApacheTikka) accepts
# pdf/doc/docx/html (-> XHTML via Tika) and txt/rtf. All three corpus formats run.
FORMATS = {"pdf", "docx", "txt"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "gate_resumeparser"
_RUN = _BASE / "run.sh"
_APP = _BASE / "vendor" / "ResumeParser"
_WORKER_CLASS = _BASE / "vendor" / "build" / "GateResumeParserWorker.class"
_REQUIRED = [
    _APP / "GATEFiles" / "bin" / "gate.jar",
    _APP / "GATEFiles" / "ANNIEResumeParser.gapp",
    _APP / "ResumeTransducer" / "bin" / "ResumeTransducer.jar",
    _APP / "ResumeTransducer" / "lib" / "tika-app-1.7.jar",
    _APP / "ResumeTransducer" / "lib" / "json-simple-1.1.1.jar",
    _WORKER_CLASS,
    _RUN,
]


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


def _env() -> dict:
    env = dict(os.environ)
    env.pop("CLASSPATH", None)  # the classpath is set explicitly by run.sh
    env.pop("JAVA_TOOL_OPTIONS", None)
    return env


@functools.lru_cache(maxsize=1)
def available() -> bool:
    if not all(p.exists() for p in _REQUIRED):
        return False
    java = os.environ.get("GATE_RESUMEPARSER_JAVA") or (
        os.path.join(os.environ["JAVA_HOME"], "bin", "java")
        if os.environ.get("JAVA_HOME")
        else None
    )
    java = java or shutil.which("java")
    if not java:
        return False
    try:
        res = subprocess.run(
            [java, "-version"], capture_output=True, text=True, timeout=60, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return False
    # run.sh uses --add-opens, which needs Java 9+ ("1.8.0_x" would fail).
    m = re.search(r'version "(\d+)', res.stderr or "")
    return res.returncode == 0 and bool(m) and int(m.group(1)) >= 9


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        _worker = C.JsonLineWorker(
            ["bash", str(_RUN), "--serve"], cwd=str(_BASE), env=_env(), timeout=120
        )
    return _worker


def _run_cli(path: Path) -> dict:
    """Upstream ResumeParserProgram.main() in a fresh JVM, on a scratch copy of the file."""
    with tempfile.TemporaryDirectory(prefix="gate_resumeparser_cli_") as tmp:
        copy = Path(tmp) / path.name
        shutil.copyfile(path, copy)
        out = Path(tmp) / "parsed_resume.json"
        subprocess.run(
            ["bash", str(_RUN), "--cli", str(copy), str(out)],
            cwd=str(_BASE), env=_env(), capture_output=True, timeout=300, check=False,
        )  # fmt: skip
        if not out.exists():  # main() swallows exceptions ("Sad Face") and writes nothing
            raise RuntimeError(f"upstream CLI produced no output for {path}")
        ext = ".txt" if path.suffix.lower() in (".txt", ".rtf") else ".html"
        conv = copy.with_suffix(ext)
        converted = conv.read_text(encoding="utf-8", errors="replace") if conv.exists() else ""
        return {"data": json.loads(out.read_text(encoding="utf-8")), "converted": converted}


def run_native(path: Path) -> dict:
    """{"data": upstream JSON verbatim, "converted": text of the file GATE parsed}."""
    if not available():
        raise RuntimeError(
            "gate_resumeparser not set up; run bench/baselines/gate_resumeparser/setup.sh"
        )
    path = Path(path).resolve()
    if os.environ.get("GATE_RESUMEPARSER_MODE", "").lower() == "cli":
        return _run_cli(path)
    reply = _get_worker().request(str(path))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"gate_resumeparser failed on {path}: {msg}")
    return reply["result"]


# --------------------------------------------------------------------------- mapping

# Section buckets of the upstream JSON (ResumeParserProgram: "otherSections"); each is a
# list of {"<heading as written in the resume>": "<section text>"}.
_SECTION_BUCKETS = ("summary", "education_and_training", "skills", "accomplishments",
                    "awards", "credibility", "extracurricular", "misc")  # fmt: skip

# Heading keywords that name a record field. They override upstream's bucket, whose
# gazetteer files "LANGUAGE SKILLS" and "ACADEMIC QUALIFICATIONS" under skills,
# "Certifications" under education_and_training and "SKILLS SUMMARY" under summary.
_H_LANGUAGES = re.compile(r"\blanguages?\b", re.IGNORECASE)
_H_NOT_SPOKEN = re.compile(
    r"programming|computer|coding|scripting|technical|software", re.IGNORECASE
)
_H_CERTS = re.compile(r"certific|licen[cs]", re.IGNORECASE)
_H_SKILLS = re.compile(r"skill|expertise|technolog|competenc|tools|proficienc", re.IGNORECASE)
_H_EDUCATION = re.compile(r"educat|academic|qualification|training|degree", re.IGNORECASE)
_H_PROJECTS = re.compile(r"project", re.IGNORECASE)

_GLYPHS = C._BULLETS + "∗➤→"
_GLYPH_RE = re.compile("[" + re.escape(_GLYPHS) + "]")
# "-" and dashes are bullet markers only at a line start or after a sentence end
# (". – Taught ..."), so date ranges ("2017 – Mar. 2020") are left alone; a
# whitespace-delimited "*" is a marker anywhere.
_DASH_BULLET_RE = re.compile(r"(?m)(?:^|(?<=[.!?;:]))[ \t]*[–—-][ \t]+(?=\S)|(?<!\S)\*[ \t]+(?=\S)")
_TAG_RE = re.compile(r"<[^<>]*>|<[^<>]*$")
_XHTML_NS = "w3.org/1999/xhtml"
_PRESENT_TAIL_RE = re.compile(
    r"^[ \t]*(?:[-–—~]+|to\b|until\b|till\b)[ \t]*([^\n" + re.escape(_GLYPHS) + r"]{0,30})",
    re.IGNORECASE,
)


def _detag(text: str | None, is_txt: bool) -> str:
    """Undo upstream's .txt conversion artifact.

    For a .txt input upstream writes Tika's XHTML into a file that still ends in .txt, so
    GATE reads it as plain text and section values contain markup ("&amp;", "</p>").
    """
    text = text or ""
    if is_txt:
        text = html.unescape(_TAG_RE.sub(" ", text))
    return text


def _norm_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def _doc_text(converted: str) -> str:
    return _norm_ws(html.unescape(_TAG_RE.sub(" ", converted or "")))


def _position(doc: str, *candidates: str | None) -> int:
    """Offset of the first locatable candidate string in the document text (or -1)."""
    for cand in candidates:
        needle = _doc_text(cand or "")[:80]
        if len(needle) >= 4:
            pos = doc.find(needle)
            if pos >= 0:
                return pos
    return -1


def _in_doc_order(items: list, doc: str, key) -> list:
    """Stable sort by document position; unlocatable items keep their place at the end."""
    pos = [_position(doc, *key(it)) for it in items]
    order = sorted(range(len(items)), key=lambda i: (pos[i] < 0, pos[i], i))
    return [items[i] for i in order]


def _route(bucket: str, heading: str) -> str:
    h = heading or ""
    if _H_LANGUAGES.search(h) and not _H_NOT_SPOKEN.search(h):
        return "languages"
    if _H_CERTS.search(h):
        return "certifications"
    if _H_SKILLS.search(h) or (_H_LANGUAGES.search(h) and _H_NOT_SPOKEN.search(h)):
        return "skills"
    if _H_EDUCATION.search(h):
        return "education"
    if _H_PROJECTS.search(h):
        return "projects"
    return bucket


def _strip_heading_tail(value: str) -> str:
    """Drop the rest of a multi-word heading that upstream matched only partly.

    Its gazetteer matches "SKILLS" in "SKILLS & TOOLS", so the value starts with
    " & TOOLS". Only a first line starting with "&"/"and" is treated this way.
    """
    m = re.match(r"^[ \t]*(?:&|and\b)[^\n]*(\n|$)", value, re.IGNORECASE)
    return value[m.end() :] if m else value


def _lines(value: str) -> list[str]:
    value = re.sub(r"^\s*[-=_]{3,}\s*$", "", value, flags=re.MULTILINE)  # txt heading underlines
    return [ln for ln in (C.clean(x) for x in value.splitlines()) if ln]


def _split_list(value: str) -> list[str]:
    """Section text -> list items (common.split_skill_lines).

    A line ending in "," is a wrapped comma-separated list, so the next line is joined to
    it before splitting. Items without a letter (a lone year) are dropped.
    """
    lines: list[str] = []
    for ln in _lines(value):
        if lines and lines[-1].endswith(","):
            lines[-1] += " " + ln
        else:
            lines.append(ln)
    # A spaced slash separates items ("ANSYS / Siemens NX"); "CI/CD" stays whole.
    lines = [re.sub(r"\s+/\s+", ", ", ln) for ln in lines]
    return [it for it in C.split_skill_lines(lines) if re.search(r"[^\W\d_]", it)]


def _certifications(value: str) -> list[str]:
    """List items, each cut at its first spaced dash: "PRINCE2 Practitioner — AXELOS"."""
    out = []
    for item in _split_list(value):
        item = C.clean(re.split(r"\s+[–—-]\s+", item)[0])
        if item and re.search(r"[^\W\d_]", item):
            out.append(item)
    return C.dedupe(out)


def _summary_rank(heading: str) -> int:
    h = heading.lower()
    if "summary" in h:
        return 0
    if "objective" in h or "about" in h:
        return 1
    if "profile" in h:
        return 2
    return 3


def _languages(value: str) -> list[str]:
    """'Hindi (Mother tongue) English (Professional)' / 'Turkish – Native speaker, ...'
    -> language names. Proficiency qualifiers are dropped; ')' followed by more text is
    an item boundary."""
    value = re.sub(r"\)[ \t]+(?=\S)", "),", value)
    out = []
    for item in C.split_skill_lines(_lines(value)):
        item = re.sub(r"\([^)]*\)", " ", item)
        item = re.split(r"\s+[-–—]\s+|:|\s+/\s+", item)[0]
        item = C.clean(item.strip(" .-–—*"))
        if item and re.search(r"[^\W\d_]", item):
            out.append(item)
    return C.dedupe(out)


def _bullets(text: str) -> list[str]:
    """The body upstream attached to a work-experience marker -> bullet lines.

    The text starts right after the marker (title/company/dates), so whatever precedes
    the first bullet marker is the end of the header line ("(5 months) Sunnyvale, CA",
    "– Present") and is skipped. Items are split at bullet glyphs, at " * ", and at
    line-initial/sentence-initial "-", "–", "—". Without markers, every line is an item,
    except a short (<= 60 chars) first line that continues the header line.
    """
    marked = _DASH_BULLET_RE.sub("\x00", _GLYPH_RE.sub("\x00", text))
    if "\x00" in marked:
        parts = marked.split("\x00")[1:]
        items = [" ".join(p.split()) for p in parts]
    else:
        lines = text.splitlines()
        if lines and not text.startswith(("\n", "\r")) and len(lines[0].strip()) <= 60:
            lines = lines[1:]
        items = [ln.strip() for ln in lines]
    out = []
    for it in items:
        it = C.clean(it.strip(" -–—*"))
        if not it or len(re.findall(r"[^\W\d_]", it)) < 2:
            continue
        if len(it.split()) <= 4 and C.parse_date_range(it) != (None, None):
            continue  # "Present", "Mar. 2020": the rest of a date range, not a bullet
        out.append(it)
    return out


def _dates(entry: dict, text: str) -> tuple[str | None, str | None]:
    start, end = C.parse_date_range(entry.get("date_start"), single="start")
    if entry.get("date_end"):
        s2, e2 = C.parse_date_range(entry.get("date_end"), single="end")
        end = e2 or s2 or end
    elif end is None:
        # Upstream's DATE_RULE has no "Present"/"Now": for "Aug 2024 – Now" the marker ends
        # after "Aug 2024" and its text starts with " – Now". Read the range's end from there.
        m = _PRESENT_TAIL_RE.match(text or "")
        if m:
            s2, e2 = C.parse_date_range(m.group(1), single="end")
            end = e2 or s2
    return start, end


def _first(value) -> str | None:
    if isinstance(value, list):
        for v in value:
            v = C.clean(v)
            if v:
                return v
        return None
    return C.clean(value)


def to_record(result: dict, fmt: str | None = None) -> dict:
    """Map the upstream JSON to the normalized record (generously; see README)."""
    data = result.get("data") or {}
    is_txt = fmt == "txt"
    doc = _doc_text(result.get("converted") or "")
    rec = C.empty_record()

    def tx(s):
        return C.clean(_detag(s, is_txt))

    # ---- basics
    basics = data.get("basics") or {}
    name = basics.get("name") or {}
    rec["name"] = C.clean(
        " ".join(tx(name.get(k)) or "" for k in ("firstName", "middleName", "surname"))
    )

    # Lists come in HashMap order; when there are several, take the first in the document.
    def first_in_doc(key):
        values = [v for v in (basics.get(key) or []) if C.clean(v)]
        return tx(_first(_in_doc_order(values, doc, key=lambda v: (v,))))

    rec["email"] = first_in_doc("email")
    rec["phone"] = first_in_doc("phone")
    rec["location"] = first_in_doc("address")
    urls = [u for u in (basics.get("url") or []) if _XHTML_NS not in (u or "")]
    urls = _in_doc_order(urls, doc, key=lambda u: (u,))
    rec.update(C.classify_urls(tx(u) for u in urls))

    # ---- sections ({heading: text}), routed by heading, in document order
    sections = []
    for bucket in _SECTION_BUCKETS:
        for obj in data.get(bucket) or []:
            for heading, value in obj.items():
                sections.append((bucket, heading, value))
    sections = _in_doc_order(sections, doc, key=lambda s: (s[2], s[1]))

    skills, langs, certs, summaries = [], [], [], []
    for bucket, heading, value in sections:
        value = _strip_heading_tail(_detag(value, is_txt))
        target = _route(bucket, _detag(heading, is_txt))
        if target == "skills":
            skills += _split_list(value)
        elif target == "languages":
            langs += _languages(value)
        elif target == "certifications":
            certs += _certifications(value)
        elif target == "summary":
            summaries.append((_summary_rank(_detag(heading, is_txt)), len(summaries), value))
    rec["skills"] = C.dedupe(skills)
    rec["languages"] = C.dedupe(langs)
    rec["certifications"] = C.dedupe(certs)
    if summaries:
        # One summary: upstream often returns several summary-bucket sections (a
        # LinkedIn export's "Profile" contact block and its "Summary"). Pick by heading.
        best = min(summaries)[2]
        rec["summary"] = C.clean(re.sub(r"^[\s:\-–—=_]+", "", best))

    # ---- experience: upstream's work-experience markers. Entries keyed by a section
    # heading instead of "work_experience_marker" hold undivided section text and are
    # not experience entries.
    markers = [
        w for w in (data.get("work_experience") or [])
        if any(k in w for k in ("jobtitle", "organization", "date_start", "date_end"))
    ]  # fmt: skip
    markers = _in_doc_order(
        markers, doc, key=lambda w: (w.get("text"), w.get("jobtitle"), w.get("organization"))
    )
    for w in markers:
        text = _detag(w.get("text"), is_txt)
        start, end = _dates(w, text)
        rec["experience"].append(
            C.experience_entry(
                title=tx(w.get("jobtitle")),
                company=tx(w.get("organization")),
                start=start,
                end=end,
                bullets=_bullets(text),
            )
        )
    # education / projects: upstream emits only undivided section text (see README).
    return rec


def parse(path: Path) -> dict:
    path = Path(path)
    return to_record(run_native(path), fmt=path.suffix.lower().lstrip("."))
