"""Benchmark adapter for FreeATS's CV parser (https://github.com/freeats/freeats).

FreeATS is an open-source ATS (Rails, MIT). When a recruiter uploads a PDF CV to a candidate,
Candidates::UpdateFromCV extracts phones, emails and links (CVParser::Parser.parse_pdf +
CVParser::Content.extract_from_text) and adds them to the profile. It extracts nothing else.
bench/baselines/freeats/setup.sh fetches that code verbatim with the gems from FreeATS's
lockfile. This adapter talks to bench/baselines/freeats/runner.rb over a pipe and maps the
contacts to the normalized record in bench/SCHEMA.md. Mapping decisions:
bench/baselines/freeats/README.md.
"""

from __future__ import annotations

import functools
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "freeats"
# UpdateFromCV returns Failure(:unsupported_file_format) unless the upload's extension is
# "pdf", and CVParser only has parse_pdf.
FORMATS = {"pdf"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "freeats"
_RUNNER = _BASE / "runner.rb"
_VENDOR = _BASE / "vendor"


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


def _ruby() -> str | None:
    return os.environ.get("FREEATS_RUBY") or shutil.which("ruby")


def _env() -> dict:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("BUNDLE_") and k not in ("RUBYOPT", "RUBYLIB", "GEM_HOME", "GEM_PATH")
    }
    env["BUNDLE_GEMFILE"] = str(_BASE / "Gemfile")
    env["BUNDLE_APP_CONFIG"] = str(_VENDOR / ".bundle")
    return env


@functools.lru_cache(maxsize=1)
def available() -> bool:
    ruby = _ruby()
    needed = [_RUNNER, _VENDOR / "freeats" / "app" / "lib" / "cv_parser" / "parser.rb",
              _VENDOR / "bundle", _VENDOR / ".bundle" / "config"]  # fmt: skip
    if not ruby or not all(p.exists() for p in needed):
        return False
    check = 'require "bundler/setup"; require "pdf/reader"; require "phonelib"; require "dry/monads"'
    try:
        res = subprocess.run(
            [ruby, "-e", check],
            capture_output=True,
            timeout=120,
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
            [_ruby(), str(_RUNNER), "--serve"], cwd=str(_BASE), env=_env(), timeout=120
        )
    return _worker


def run_native(path: Path) -> dict:
    """runner.rb's result: status, contacts (what lands on the candidate profile), and the
    intermediate parse_pdf / extract_from_text outputs."""
    if not available():
        raise RuntimeError("freeats env not set up; run bench/baselines/freeats/setup.sh")
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"freeats failed on {path}: {msg}")
    return reply["result"]


def _first(values) -> str | None:
    return next((v for v in (C.clean(x) for x in values or []) if v), None)


def to_record(result: dict) -> dict:
    """Map the contacts FreeATS would store on the candidate to the normalized record.

    phones are E.164 (the evaluator compares trailing digits), emails are lower-cased
    by FreeATS's Normalizer, links are AccountLink-normalized URLs in FreeATS's order
    (link annotations if the PDF has any, otherwise URLs found in the text).
    """
    contacts = result.get("contacts") or {}
    rec = C.empty_record()
    rec["phone"] = _first(contacts.get("phones"))
    rec["email"] = _first(contacts.get("emails"))
    rec.update(C.classify_urls(contacts.get("links") or []))
    # No name, location, or any section content: FreeATS's CV parser extracts none of them.
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
