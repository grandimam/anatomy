"""Benchmark adapter for Rekoni, the resume parser of the Huly platform
(https://github.com/hcengineering/platform, services/rekoni).

Runs Rekoni's own TypeScript code, unmodified, through the Node runner built by
bench/baselines/rekoni/setup.sh. Each file takes the same path as an upload to Rekoni's
POST /recognize from Huly's UI. The adapter maps the resulting ReconiDocument to the
normalized record in bench/SCHEMA.md. Mapping decisions: bench/baselines/rekoni/README.md.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "rekoni"
# Rekoni's /recognize sends application/pdf to its PDF parser and anything else through
# its text extractors (pdf, rtf, html, doc, docx). There is no text/plain extractor: a
# .txt upload matches none, and the server answers 200 with an empty document. So txt
# is not a supported format.
FORMATS = {"pdf", "docx"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "rekoni"
_RUNNER = _BASE / "run.mjs"
_BUNDLE = _BASE / "vendor" / "dist" / "rekoni-parser.cjs"
_DEPS = (
    _BASE / "node_modules" / "pdfjs-dist" / "package.json",
    _BASE / "node_modules" / "sharp" / "package.json",
)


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
    return os.environ.get("REKONI_NODE") or shutil.which("node")


@functools.lru_cache(maxsize=1)
def available() -> bool:
    node = _node()
    if not node or not (_RUNNER.exists() and _BUNDLE.exists() and all(p.exists() for p in _DEPS)):
        return False
    try:
        out = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=20, check=False
        )
        major = int(re.match(r"v(\d+)", out.stdout.strip()).group(1))
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        return False
    return major >= 18


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        _worker = C.JsonLineWorker([_node(), str(_RUNNER), "--serve"], cwd=str(_BASE), timeout=60)
    return _worker


def run_native(path: Path) -> dict:
    """Rekoni's raw ReconiDocument (the /recognize response body) for one file."""
    if not available():
        raise RuntimeError("Rekoni runner not built; run bench/baselines/rekoni/setup.sh")
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"Rekoni failed on {path}: {msg}")
    return reply["resume"]


# Formats whose parser stores the *first* token(s) of the name line in `lastName` and
# the rest in `firstName` (surname-first convention of Russian CVs / HeadHunter):
# parseGenericResume ("unknown") and parseHeadHunter. parseLinkedin and parsePodborIO
# store the given name first. Rekoni's own test hh.test.ts pins this: a generic PDF
# headed "Dmitry Prosolupov" gives lastName "Dmitry", firstName "Prosolupov".
_SURNAME_FIRST_FORMATS = {"unknown", "headhunter"}


def _full_name(doc: dict) -> str | None:
    """The name as written in the resume (SCHEMA.md), rebuilt from Rekoni's two fields in
    the order its format-specific parser took them from the name line."""
    first, last = C.clean(doc.get("firstName")), C.clean(doc.get("lastName"))
    parts = [last, first] if doc.get("format") in _SURNAME_FIRST_FORMATS else [first, last]
    return C.clean(" ".join(p for p in parts if p))


def _bare_url(value) -> str | None:
    """Drop scheme, "www." and a trailing "/" (the bare form used in SCHEMA.md)."""
    value = C.clean(value)
    if not value:
        return None
    value = re.sub(r"^(?:https?://)?(?:www\.)?", "", value, flags=re.IGNORECASE)
    return value.rstrip("/") or None


_SKILL_SEPARATORS = re.compile(r"[,;|•·●▪‣◦]")


def _skills(items) -> list[str]:
    """Rekoni's skills are single items (skillset vocabulary hits, or one PDF text run
    per item in its HeadHunter/LinkedIn/podbor skill blocks). A run that still holds a
    separated list is split like the other adapters do; anything else is kept as is."""
    out: list[str] = []
    for item in items or []:
        item = C.clean(item)
        if not item:
            continue
        out.extend(C.split_skill_lines([item]) if _SKILL_SEPARATORS.search(item) else [item])
    return C.dedupe(out)


def to_record(doc: dict) -> dict:
    """Map Rekoni's ReconiDocument to the normalized record (generously).

    ReconiDocument has only contact fields, a headline `title`, and `skills`. Rekoni does
    not extract experience, education, summary, certifications, languages or projects
    (the RekoniModel it parses from is just text lines, link annotations and images), so
    those stay empty. `title` is a headline and has no slot in the schema; it is not
    turned into an experience entry.
    """
    rec = C.empty_record()
    rec["name"] = _full_name(doc)
    rec["email"] = C.clean(doc.get("email"))
    rec["phone"] = C.clean(doc.get("phone"))
    rec["location"] = C.clean(doc.get("city"))
    rec["linkedin"] = _bare_url(doc.get("linkedin"))
    rec["github"] = _bare_url(doc.get("github"))
    # No personal-website field exists (skype/telegram/twitter/facebook are not one).
    rec["skills"] = _skills(doc.get("skills"))
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
