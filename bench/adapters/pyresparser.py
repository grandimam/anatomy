"""Benchmark adapter for pyresparser 1.0.6 (https://github.com/OmkarPathak/pyresparser).

pyresparser needs spaCy 2.x, so it runs in an isolated Python 3.8 venv built by
bench/baselines/pyresparser/setup.sh; this adapter talks to
bench/baselines/pyresparser/runner.py over a pipe and maps pyresparser's flat output to
the normalized record in bench/SCHEMA.md. Mapping decisions: bench/baselines/README.md.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

NAME = "pyresparser"
# pyresparser.utils.extract_text handles .pdf (pdfminer) and .docx (docx2txt). Its .doc
# path needs `textract` (not installed, and it silently returns " "); .txt returns "".
FORMATS = {"pdf", "docx"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "pyresparser"
_PYTHON = _BASE / ".venv" / "bin" / "python"
_RUNNER = _BASE / "runner.py"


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
    env["PYTHONHASHSEED"] = "0"  # pyresparser de-dups entities via set(); make that deterministic
    env["PYTHONWARNINGS"] = "ignore"
    return env


@functools.lru_cache(maxsize=1)
def available() -> bool:
    if not (_PYTHON.exists() and _RUNNER.exists()):
        return False
    check = (
        "import nltk, spacy, en_core_web_sm, pyresparser; "
        "nltk.data.find('corpora/stopwords'); "
        "assert spacy.__version__.startswith('2.')"
    )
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
            [str(_PYTHON), str(_RUNNER), "--serve"], cwd=str(_BASE), env=_env(), timeout=180
        )
    return _worker


def run_native(path: Path) -> dict:
    """{"data": pyresparser's get_extracted_data() verbatim, "text": its raw text}."""
    if not available():
        raise RuntimeError("pyresparser venv not set up; run bench/baselines/pyresparser/setup.sh")
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"pyresparser failed on {path}: {msg}")
    return reply["result"]


def _as_list(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    return [v for v in (C.clean(x) for x in value) if v]


def to_record(result: dict) -> dict:
    """Map pyresparser's flat dict to the normalized record (generously)."""
    data, text = result.get("data") or {}, result.get("text") or ""
    rec = C.empty_record()
    rec["name"] = C.clean(data.get("name"))
    rec["email"] = C.clean(data.get("email"))
    rec["phone"] = C.clean(data.get("mobile_number"))
    # Whole-document vocabulary matches (skills.csv), not a skills section; passed through.
    rec["skills"] = C.dedupe(_as_list(data.get("skills")))

    # designation / company_names / degree / college_name are independent NER entity
    # lists that pyresparser de-duplicates through set(), losing document order. Pair
    # each title with the nearest company (and degree with college) by position in
    # pyresparser's own text, and emit entries in document order.
    titles, companies = _as_list(data.get("designation")), _as_list(data.get("company_names"))
    for title, company in C.pair_by_proximity(titles, companies, text):
        rec["experience"].append(C.experience_entry(title=title, company=company))

    degrees, colleges = _as_list(data.get("degree")), _as_list(data.get("college_name"))
    for degree_text, college in C.pair_by_proximity(degrees, colleges, text):
        degree, field = C.split_degree_field(degree_text)
        rec["education"].append(
            C.education_entry(
                institution=college,
                degree=degree,
                degree_level=C.degree_level(degree_text),
                field=field,
            )
        )
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
