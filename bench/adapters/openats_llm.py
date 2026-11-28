"""Benchmark adapter for academy-ux/openats ("Source", formerly adamperlis/openats):
its resume text extraction (src/server/text, OCR in src/server/ocr) and its LLM resume
parser (src/server/resume-parse), run unmodified through the Node runner built by
bench/baselines/openats_llm/setup.sh.

The parser sends the extracted text to an OpenAI-compatible chat-completions endpoint
(default openai/gpt-oss-20b on Groq) with upstream's prompt, strict JSON schema and
request parameters, and checks every field of the answer with upstream's validator.

Off unless RESUME_PARSER_BASE_URL, RESUME_PARSER_API_KEY or GROQ_API_KEY is set (and
upstream's own config check says parsing is on): every document is an LLM call. Mapping
decisions and fairness notes: bench/baselines/openats_llm/README.md.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "openats_llm"
# extractText() reads PDF, DOCX, DOC, ODT, RTF, TXT and HTML (sniffed from the bytes);
# the careers page accepts pdf/docx/doc/odt/rtf/txt (RESUME_UPLOAD_FORMATS).
FORMATS = {"pdf", "docx", "txt"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "openats_llm"
_RUNNER = _BASE / "run.mjs"
_BUILT = (
    _BASE / "vendor" / "dist" / "openats-llm.mjs",
    _BASE / "vendor" / "dist" / "extract.worker.mjs",
    _BASE / "vendor" / "dist" / "pages.worker.mjs",
    _BASE / "node_modules" / "unpdf" / "package.json",
    _BASE / "node_modules" / "pdfjs-dist" / "package.json",
    _BASE / "node_modules" / "tesseract.js" / "package.json",
)
_MIN_NODE = 20
# docs/resume-parsing.md "Settings": any of these turns parsing on (RESUME_PARSER=off
# turns it off again; upstream's own config check below honours that).
ENV_VARS = ("RESUME_PARSER_BASE_URL", "RESUME_PARSER_API_KEY", "GROQ_API_KEY")
_CONFIG_VARS = ENV_VARS + ("RESUME_PARSER", "RESUME_PARSER_MODEL")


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


def _env_set() -> bool:
    return any((os.environ.get(k) or "").strip() for k in ENV_VARS)


@functools.lru_cache(maxsize=1)
def _runner_ok() -> bool:
    node = _node()
    if not node or not (_RUNNER.exists() and all(p.exists() for p in _BUILT)):
        return False
    try:
        out = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=20, check=False
        )
        major = int(re.match(r"v(\d+)", out.stdout.strip()).group(1))
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        return False
    return major >= _MIN_NODE


@functools.lru_cache(maxsize=8)
def _config(signature: tuple) -> dict:
    """Upstream's describeResumeParser() for the current environment (no network)."""
    try:
        out = subprocess.run(
            [_node(), str(_RUNNER), "--config"],
            capture_output=True, text=True, timeout=30, check=False, cwd=str(_BASE),
        )  # fmt: skip
        return json.loads(out.stdout.strip().splitlines()[-1])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return {"state": "error"}


def describe() -> dict:
    """Upstream's view of the configuration: state on/off/misconfigured, provider, model."""
    return _config(tuple(os.environ.get(k) for k in _CONFIG_VARS))


def available() -> bool:
    """True only when an endpoint or key is configured and upstream says parsing is on.
    Never true by accident: each document is a call to an LLM API."""
    return _env_set() and _runner_ok() and describe().get("state") == "on"


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        # Per document: extraction (5 s, FAILED retried at 20 s), OCR for scans (60 s,
        # FAILED retried), and up to three LLM calls inside a 240 s deadline.
        _worker = C.JsonLineWorker([_node(), str(_RUNNER), "--serve"], cwd=str(_BASE), timeout=420)
    return _worker


def run_native(path: Path) -> dict:
    """The runner's reply for one file: upstream's validated ResumeProfile under
    "profile", plus model, mode, calls, usage, text status and OCR status."""
    if not _env_set():
        raise RuntimeError(f"none of {', '.join(ENV_VARS)} is set; openats_llm is off")
    if not _runner_ok():
        raise RuntimeError("openats runner not built; run bench/baselines/openats_llm/setup.sh")
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"openats resume parser failed on {path}: {msg}")
    return reply


def _education(e: dict) -> dict | None:
    school = C.clean(e.get("school"))
    raw_degree = C.clean(e.get("degree"))
    field = C.clean(e.get("field"))
    degree = raw_degree
    if raw_degree and not field:
        # "Bachelor of Science in Computer Science" given as the degree alone.
        degree, field = C.split_degree_field(raw_degree)
    elif (
        raw_degree
        and field
        and raw_degree.lower().endswith(field.lower())
        and raw_degree.lower() != field.lower()
    ):
        # The field repeated inside the degree ("B.S. in Computer Science" + "Computer Science").
        degree = C.split_degree_field(raw_degree)[0] or raw_degree
    start, end = e.get("start"), e.get("end")  # already YYYY / YYYY-MM / present / null
    if not (school or degree or field or start or end):
        return None
    return C.education_entry(
        institution=school,
        degree=degree,
        degree_level=C.degree_level(raw_degree),
        field=field,
        start=start,
        end=end,
    )


def to_record(profile: dict) -> dict:
    """Map upstream's validated ResumeProfile to the normalized record (generously).

    ResumeProfile (src/server/resume-parse/validate.ts): name, headline, location,
    summary, emails[], phones[], links[], skills[], experience[{title, company, location,
    start, end}], education[{school, degree, field, start, end}].
    """
    rec = C.empty_record()
    rec["name"] = C.clean(profile.get("name"))
    rec["location"] = C.clean(profile.get("location"))
    rec["summary"] = C.clean(profile.get("summary"))
    emails = [e for e in (C.clean(x) for x in profile.get("emails") or []) if e]
    phones = [p for p in (C.clean(x) for x in profile.get("phones") or []) if p]
    rec["email"] = emails[0] if emails else None
    rec["phone"] = phones[0] if phones else None
    rec.update(C.classify_urls(profile.get("links") or []))
    rec["skills"] = C.dedupe(s for s in (C.clean(x) for x in profile.get("skills") or []) if s)
    for e in profile.get("experience") or []:
        entry = C.experience_entry(
            title=C.clean(e.get("title")),
            company=C.clean(e.get("company")),
            location=C.clean(e.get("location")),
            start=e.get("start"),
            end=e.get("end"),
        )
        if entry["title"] or entry["company"]:
            rec["experience"].append(entry)
    for e in profile.get("education") or []:
        entry = _education(e)
        if entry:
            rec["education"].append(entry)
    # Not in upstream's schema: bullets, GPA, certifications, languages, projects.
    # headline (a current title or tagline) has no slot in ours.
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path))["profile"])
