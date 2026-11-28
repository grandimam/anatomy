"""Benchmark adapter for OpenATS's LLM CV parser (chamals3n4/OpenATS,
backend/src/modules/candidate/cv-analysis.service.ts, ParsedCvWithGemini).

Runs OpenATS's own TypeScript code through the Node runner built by
bench/baselines/openats_gemini/setup.sh: upstream's prompt, its Google Gemini call
(model "gemini-3-flash-preview", the PDF sent as inline data) and its response handling,
verbatim, plus the "is this a CV" check runAnalysis() applies to the result.

Off unless GEMINI_API_KEY is set: every document is a paid API call. Mapping decisions
and fairness notes: bench/baselines/openats_gemini/README.md.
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

NAME = "openats_gemini"
# Upstream sends the stored file as inlineData with mimeType "application/pdf"
# (OpenATS accepts CV uploads as PDF only).
FORMATS = {"pdf"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "openats_gemini"
_RUNNER = _BASE / "run.mjs"
_BUNDLE = _BASE / "vendor" / "dist" / "gemini.cjs"
_SDK = _BASE / "node_modules" / "@google" / "genai" / "package.json"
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


def _key_set() -> bool:
    # Upstream: `process.env.GEMINI_API_KEY?.trim()`; empty means AI analysis is off.
    return bool((os.environ.get("GEMINI_API_KEY") or "").strip())


@functools.lru_cache(maxsize=1)
def _runner_ok() -> bool:
    node = _node()
    if not node or not (_RUNNER.exists() and _BUNDLE.exists() and _SDK.exists()):
        return False
    try:
        out = subprocess.run(
            [node, "--version"], capture_output=True, text=True, timeout=20, check=False
        )
        major = int(re.match(r"v(\d+)", out.stdout.strip()).group(1))
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        return False
    return major >= _MIN_NODE


def available() -> bool:
    """True only with GEMINI_API_KEY set (and the runner built): never call Gemini by accident."""
    return _key_set() and _runner_ok()


_worker = None


def _get_worker():
    global _worker
    if _worker is None:
        # Upstream gives each Gemini request 30 s (GEMINI_TIMEOUT_MS); the SDK may retry.
        _worker = C.JsonLineWorker(
            [_node(), str(_RUNNER), "--serve"], cwd=str(_BASE), timeout=180, max_requests=200
        )
    return _worker


def run_native(path: Path) -> dict:
    """OpenATS's raw ParsedCv for one PDF (one Gemini call)."""
    if not _key_set():
        raise RuntimeError("GEMINI_API_KEY is not set; openats_gemini is off")
    if not _runner_ok():
        raise RuntimeError(
            "OpenATS Gemini runner not built; run bench/baselines/openats_gemini/setup.sh"
        )
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"OpenATS Gemini parser failed on {path}: {msg}")
    return reply["parsed"]


def _strings(value) -> list[str]:
    if not isinstance(value, list):
        return []
    return C.dedupe(s for s in (C.clean(v) for v in value if isinstance(v, str)) if s)


def to_record(parsed: dict) -> dict:
    """Map upstream's ParsedCv to the normalized record.

    ParsedCv holds only documentType, isCvOrResume, confidence, rationale, listedSkills,
    projectTechnologies, impliedSkills, certifications, totalExperienceYears and jobLevel.
    """
    rec = C.empty_record()
    # listedSkills: "skills/technologies explicitly mentioned ANYWHERE in the CV". It is
    # the field that holds the skills section's items. projectTechnologies are, by the
    # prompt, only items NOT already in listedSkills, taken from project descriptions,
    # and impliedSkills are inferred ("github.com URL -> Git"), not written: neither can
    # add a skills-section item, so they are left out.
    rec["skills"] = _strings(parsed.get("listedSkills"))
    rec["certifications"] = _strings(parsed.get("certifications"))
    # No name, contact details, summary, experience, education, languages or projects.
    # totalExperienceYears / jobLevel / documentType / confidence have no schema slot.
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
