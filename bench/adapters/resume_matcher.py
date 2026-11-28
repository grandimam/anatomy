"""Benchmark adapter for Resume Matcher (https://github.com/srbhr/resume-matcher).

Resume Matcher turns a PDF/DOCX into Markdown with MarkItDown and asks an LLM (through
LiteLLM) to fill its `ResumeData` schema. Its backend needs Python 3.14 and its own
dependency lock, so it runs in an isolated venv built by
bench/baselines/resume_matcher/setup.sh; this adapter talks to
bench/baselines/resume_matcher/runner.py over a pipe and maps `ResumeData` to the
normalized record in bench/SCHEMA.md. Decisions: bench/baselines/resume_matcher/README.md.

Configuration (environment, or bench/.env, which bench/adapters/__init__.py loads):

    GROQ_API_KEY              required (or RESUME_MATCHER_API_KEY, which wins)
    RESUME_MATCHER_BASE_URL   default https://api.groq.com/openai/v1
    RESUME_MATCHER_MODEL      default openai/gpt-oss-20b
    RESUME_MATCHER_PROVIDER   default groq (upstream's provider name; see the README)
    RESUME_MATCHER_MAX_ATTEMPTS / RESUME_MATCHER_MAX_WAIT   rate-limit retry policy

`available()` is False unless a key is configured, so the runner skips this parser
instead of failing every document.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import random
import re
import subprocess
import sys
import time
from pathlib import Path

NAME = "resume_matcher"
# POST /resumes/upload accepts PDF and DOCX only (ALLOWED_TYPES in app/routers/resumes.py;
# legacy .doc is refused). TXT is not accepted, so TXT documents score as unsupported.
FORMATS = {"pdf", "docx"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "resume_matcher"
_PYTHON = _BASE / ".venv" / "bin" / "python"
_RUNNER = _BASE / "runner.py"
_PARSER = _BASE / "vendor" / "resume-matcher" / "apps" / "backend" / "app" / "services" / "parser.py"

# One attempt = upstream's whole upload request: conversion + LLM call(s) under its
# 240 s operation budget, with the LiteLLM Router's own 429/5xx/timeout retries inside.
_ATTEMPT_TIMEOUT_S = 330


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


def _api_key() -> str:
    return (os.environ.get("RESUME_MATCHER_API_KEY") or os.environ.get("GROQ_API_KEY") or "").strip()


_PASS_SECRETS = {"RESUME_MATCHER_API_KEY", "GROQ_API_KEY"}
_SECRET_RE = re.compile(r"(_API_KEY|_TOKEN|_SECRET|_PASSWORD)$")


def _env() -> dict:
    """Child environment: no foreign interpreter paths, no unrelated credentials."""
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")
        and (k in _PASS_SECRETS or not _SECRET_RE.search(k))
    }
    env["PYTHONWARNINGS"] = "ignore"
    return env


@functools.lru_cache(maxsize=1)
def _env_ready() -> bool:
    if not (_PYTHON.exists() and _RUNNER.exists() and _PARSER.exists()):
        return False
    try:
        res = subprocess.run(
            [str(_PYTHON), "-c", "import litellm, markitdown, pydantic_settings, fastapi"],
            capture_output=True,
            timeout=180,
            env=_env(),
            cwd=str(_BASE),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return res.returncode == 0


def available() -> bool:
    return bool(_api_key()) and _env_ready()


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        _worker = C.JsonLineWorker(
            [str(_PYTHON), str(_RUNNER), "--serve"],
            cwd=str(_BASE),
            env=_env(),
            timeout=_ATTEMPT_TIMEOUT_S,
        )
    return _worker


class ResumeMatcherError(RuntimeError):
    pass


def _wait_before_retry(attempt: int, retry_after) -> float | None:
    """Seconds to sleep before attempt `attempt + 1`, or None to give up.

    Exponential (10, 20, 40, 80, 120 s, plus up to 1 s jitter), never shorter than the
    server's Retry-After. A Retry-After longer than RESUME_MATCHER_MAX_WAIT (default 300 s)
    means a daily quota is exhausted, so the document fails instead of stalling the run.
    """
    max_wait = float(os.environ.get("RESUME_MATCHER_MAX_WAIT", "300"))
    base = min(10.0 * 2 ** (attempt - 1), 120.0) + random.random()
    if isinstance(retry_after, (int, float)) and retry_after > 0:
        if retry_after > max_wait:
            return None
        return max(base, float(retry_after) + 1.0)
    return base


def run_native(path: Path) -> dict:
    """{"resume": upstream ResumeData dict, "markdown": MarkItDown text, "llm_calls": [...]}.

    Retries transient failures (HTTP 429, 5xx, connection errors, timeouts) with backoff;
    anything else, or the last transient failure, raises so the runner counts it.
    """
    if not _api_key():
        raise ResumeMatcherError("no API key: set GROQ_API_KEY (or RESUME_MATCHER_API_KEY)")
    if not _env_ready():
        raise ResumeMatcherError("venv not set up; run bench/baselines/resume_matcher/setup.sh")
    attempts = max(1, int(os.environ.get("RESUME_MATCHER_MAX_ATTEMPTS", "6")))
    reply: dict = {}
    for attempt in range(1, attempts + 1):
        try:
            reply = _get_worker().request(str(Path(path).resolve()))
        except (TimeoutError, RuntimeError) as exc:  # worker hung (killed) or died
            reply = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "transient": True}
        if reply.get("ok"):
            return reply["result"]
        if not reply.get("transient") or attempt == attempts:
            break
        wait = _wait_before_retry(attempt, reply.get("retry_after"))
        if wait is None:
            break
        time.sleep(wait)
    status = reply.get("status")
    first = (reply.get("error") or "unknown error").strip().splitlines()[0][:500]
    raise ResumeMatcherError(
        f"Resume Matcher failed on {Path(path).name} after {attempt} attempt(s)"
        + (f" (HTTP {status})" if status else "")
        + f": {first}"
    )


# ----------------------------------------------------------------------------- mapping

_SKILL_ROW_BREAK = "---"  # app/schemas/models.py SKILL_ROW_BREAK: layout marker, not a skill
_LIST_SEP_RE = re.compile(r"\s*[,;|•·]\s*")
_PAREN_RE = re.compile(r"\s*[(\[][^)\]]*[)\]]")
_LANG_LEVEL_SEP_RE = re.compile(r"\s+[-–—]\s+|\s*:\s*")
_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*"
_CERT_DATE_RE = re.compile(
    r"[\s,;:–—-]*\(?\s*(?:(?:issued|obtained|earned|expires?)\s*:?\s*)?"
    rf"(?:{_MONTH}\.?\s+)?(?:19|20)\d{{2}}\s*\)?\s*$",
    re.IGNORECASE,
)
_CERT_ISSUER_SEP_RE = re.compile(r"\s+[–—|]\s+")
_GPA_RES = (
    re.compile(r"\b(?:c?gpa|grade point average)\b\s*(?:of|is|:|-|=)?\s*(\d{1,2}(?:\.\d{1,3})?)", re.IGNORECASE),
    re.compile(r"\b(\d{1,2}(?:\.\d{1,3})?)\s*(?:/\s*\d{1,3}(?:\.\d+)?\s*)?c?gpa\b", re.IGNORECASE),
    re.compile(r"\b(\d{1,2}\.\d{1,3})\s*/\s*(?:4|5|10)(?:\.0+)?\b"),
)


def _s(value) -> str | None:
    return C.clean(value) if isinstance(value, (str, int, float)) else None


def _strings(value) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    return [v for v in (_s(x) for x in value) if v]


def _urls(pi: dict) -> dict:
    """Route personalInfo.linkedin/github/website by host; a value whose host says nothing
    (a bare handle) stays in the slot the model chose, if nothing better landed there."""
    out = {"linkedin": None, "github": None, "website": None}
    handles = []
    for slot in ("linkedin", "github", "website"):
        value = _s(pi.get(slot))
        routed = C.classify_urls([value]) if value else {}
        kind = next((k for k, v in routed.items() if v), None)
        if kind is None:
            continue
        if kind == "website" and slot != "website":
            handles.append((slot, routed[kind]))
        elif out[kind] is None:
            out[kind] = routed[kind]
    for slot, bare in handles:
        if out[slot] is None:
            out[slot] = bare
    return out


def _gpa(*texts) -> str | None:
    for text in texts:
        text = _s(text)
        if not text:
            continue
        for rx in _GPA_RES:
            m = rx.search(text)
            if m:
                return m.group(1)
    return None


def _language_names(items: list[str]) -> list[str]:
    """"English (Native)", "Hindi - Fluent", "German: B2" -> the language name."""
    out = []
    for item in items:
        for part in _LIST_SEP_RE.split(item):
            name = _LANG_LEVEL_SEP_RE.split(_PAREN_RE.sub("", part).strip())[0]
            name = C.clean(name.strip(" .-–—"))
            if name:
                out.append(name)
    return C.dedupe(out)


def _cert_name(item: str) -> str | None:
    """Drop a trailing year/date and an issuer written after an en/em dash or a pipe.
    A spaced hyphen is kept: it is part of names like "Solutions Architect - Associate"."""
    name = _CERT_DATE_RE.sub("", item).strip()
    name = _CERT_ISSUER_SEP_RE.split(name)[0]
    return C.clean(name.strip(" ,;:–—-"))


def _custom_items(section: dict) -> list[str]:
    kind = section.get("sectionType")
    if kind == "itemList":
        return [t for t in (_s((i or {}).get("title")) for i in section.get("items") or []) if t]
    if kind == "stringList":
        return _strings(section.get("strings"))
    if kind == "text":
        return [ln for ln in (C.clean(x) for x in str(section.get("text") or "").splitlines()) if ln]
    return []


def to_record(result: dict) -> dict:
    """Map upstream's ResumeData (app/schemas/models.py) to the normalized record."""
    data = (result or {}).get("resume") or {}
    rec = C.empty_record()

    pi = data.get("personalInfo") or {}
    rec["name"] = _s(pi.get("name"))
    rec["email"] = _s(pi.get("email"))
    rec["phone"] = _s(pi.get("phone"))
    rec["location"] = _s(pi.get("location"))
    rec.update(_urls(pi))
    rec["summary"] = _s(data.get("summary"))

    for w in data.get("workExperience") or []:
        if not isinstance(w, dict):
            continue
        start, end = C.parse_date_range(_s(w.get("years")), single="start")
        entry = C.experience_entry(
            title=_s(w.get("title")),
            company=_s(w.get("company")),
            location=_s(w.get("location")),
            start=start,
            end=end,
            bullets=_strings(w.get("description")),
        )
        if any(v for v in entry.values()):
            rec["experience"].append(entry)

    for e in data.get("education") or []:
        if not isinstance(e, dict):
            continue
        degree_text = _s(e.get("degree"))
        degree, field = C.split_degree_field(degree_text)
        start, end = C.parse_date_range(_s(e.get("years")), single="end")
        entry = C.education_entry(
            institution=_s(e.get("institution")),
            degree=degree,
            degree_level=C.degree_level(degree_text),
            field=field,
            start=start,
            end=end,
            gpa=_gpa(degree_text, e.get("description")),
        )
        if any(v for v in entry.values()):
            rec["education"].append(entry)

    add = data.get("additional") or {}
    skills = [s for s in _strings(add.get("technicalSkills")) if s != _SKILL_ROW_BREAK]
    languages = _strings(add.get("languages"))
    certs = _strings(add.get("certificationsTraining"))
    projects = [n for n in (_s((p or {}).get("name")) for p in data.get("personalProjects") or []) if n]

    # Sections the model filed under customSections instead of the standard slots.
    for key, section in (data.get("customSections") or {}).items():
        if not isinstance(section, dict):
            continue
        k = str(key).lower()
        items = _custom_items(section)
        if "language" in k:
            languages += items
        elif "certif" in k or "licen" in k:
            certs += items
        elif "project" in k:
            projects += items
        elif "skill" in k or "competenc" in k:
            skills += items

    rec["skills"] = C.split_skill_lines(skills)
    rec["languages"] = _language_names(languages)
    rec["certifications"] = C.dedupe([c for c in (_cert_name(x) for x in certs) if c])
    rec["projects"] = C.dedupe(projects)
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
