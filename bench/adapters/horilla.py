"""Benchmark adapter for Horilla's resume parser (https://github.com/horilla-opensource/horilla).

Horilla is an open-source HRMS. Its recruitment module fills the candidate form from an
uploaded PDF CV with `extract_info()` in recruitment/views/views.py, which extracts contact
details only. bench/baselines/horilla/setup.sh extracts that code verbatim into an isolated
Python 3.12 venv (PyMuPDF + spaCy 3.8). This adapter talks to
bench/baselines/horilla/runner.py over a pipe and maps Horilla's dict to the normalized
record in bench/SCHEMA.md. Mapping decisions: bench/baselines/horilla/README.md.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

NAME = "horilla"
# Horilla accepts only PDF resumes: the model field has a `validate_pdf` validator, the
# form widget sets accept=".pdf", and extract_text_with_font_info() opens the upload with
# pymupdf.open("pdf", ...).
FORMATS = {"pdf"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "horilla"
_PYTHON = _BASE / ".venv" / "bin" / "python"
_RUNNER = _BASE / "runner.py"
_MODULE = _BASE / "vendor" / "horilla_resume.py"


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
    env = {
        k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV")
    }
    env["PYTHONWARNINGS"] = "ignore"
    return env


@functools.lru_cache(maxsize=1)
def available() -> bool:
    if not (_PYTHON.exists() and _RUNNER.exists() and _MODULE.exists()):
        return False
    check = "import pymupdf, spacy, en_core_web_sm, phonenumbers, pycountry, dateutil"
    try:
        res = subprocess.run(
            [str(_PYTHON), "-c", check],
            capture_output=True,
            timeout=180,
            env=_env(),
            cwd=str(_BASE),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return res.returncode == 0


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        _worker = C.JsonLineWorker(
            [str(_PYTHON), str(_RUNNER), "--serve"], cwd=str(_BASE), env=_env(), timeout=120
        )
    return _worker


def run_native(path: Path) -> dict:
    """Horilla's extract_info() dict, verbatim (what its resume_completion view returns)."""
    if not available():
        raise RuntimeError("horilla venv not set up; run bench/baselines/horilla/setup.sh")
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"horilla failed on {path}: {msg}")
    return reply["result"]


# --------------------------------------------------------------------------- location

# Horilla's `address` is either a span containing the word "address" (keyword pass) or,
# failing that, the whole PDF span that contains the first spaCy GPE entity that pycountry
# recognises (often a contact line: "jane@x.com | +1 415 ... | Toronto, Canada").
_SEGMENT_SPLIT_RE = re.compile(r"\s*(?:[|•·●▪◦♦✉☎📍]|\t|\s{3,})\s*")
_LABEL_RE = re.compile(
    r"^\s*(?:address|location|based\s+in|residence)\b\s*[:\-–]?\s*", re.IGNORECASE
)
_EMAIL_RE = re.compile(r"\S+@\S+")
_URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|\b[\w-]+\.(?:com|io|dev|net|org|me|in)/\S*", re.IGNORECASE
)
_LOWER_OK = {"of", "de", "da", "do", "del", "la", "le", "el", "upon", "on", "am", "an", "der",
             "dos", "das", "y", "en", "sur", "and"}  # fmt: skip
_PHONE_RE = re.compile(r"^\+?[\d()\-.\s/]{7,}$")


def _is_contact(segment: str) -> bool:
    return bool(_EMAIL_RE.search(segment) or _URL_RE.search(segment) or _PHONE_RE.match(segment))


def _looks_like_place(segment: str) -> bool:
    """A short, capitalised phrase such as "Pune", "San Francisco, CA" or
    "Kisumu, Kisumu County, Kenya". Rejects labels ("ADDRESS") and sentences."""
    words = re.findall(r"[^\W\d_][\w.'’-]*", segment)
    if not words or len(words) > 7:
        return False
    if segment.strip(" :").lower() in {"address", "location", "contact", "home"}:
        return False
    return all(w[0].isupper() or w.lower() in _LOWER_OK for w in words)


def _address_location(address: str | None) -> str | None:
    if not address or not address.strip():
        return None
    segments = []
    # Split before collapsing whitespace: tabs and wide gaps separate fields too.
    for seg in _SEGMENT_SPLIT_RE.split(address.strip()):
        seg = C.clean(_LABEL_RE.sub("", seg).strip(" ,;:-–—"))
        if seg and not _is_contact(seg):
            segments.append(seg)
    places = [s for s in segments if _looks_like_place(s)]
    if not places:
        return None
    # Prefer a "City, Region" segment over a bare word.
    return next((p for p in places if "," in p), places[0])


def _location(info: dict) -> str | None:
    """Generous: the address when it reads as a place, completed with Horilla's state and
    country when the address is a single place name; otherwise "state, country"."""
    state, country = C.clean(info.get("state")), C.clean(info.get("country"))
    parts = []
    place = _address_location(info.get("address"))
    if place:
        parts.append(place)
        if "," in place:  # already "City, Region[, Country]"; Horilla's state/country add noise
            return place
    for extra in (state, country):
        if extra and not any(extra.casefold() in p.casefold() for p in parts):
            parts.append(extra)
    return ", ".join(parts) or None


# --------------------------------------------------------------------------- record


def _url(value) -> str | None:
    # Horilla's url_pattern ends in \S+, so trailing punctuation can come along.
    url = C.clean(value)
    return url.rstrip(".,;:)]}>|\"'") if url else None


def to_record(info: dict) -> dict:
    rec = C.empty_record()
    rec["name"] = C.clean(info.get("full_name"))
    rec["email"] = C.clean(info.get("email_id"))
    rec["phone"] = C.clean(info.get("phone_number"))
    rec["location"] = _location(info)
    rec.update(C.classify_urls([_url(info.get("portfolio"))]))
    # dob and zip have no schema slot; Horilla extracts nothing else.
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
