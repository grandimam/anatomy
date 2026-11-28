"""Benchmark adapter for OpenResume (https://github.com/xitanggg/open-resume).

Runs OpenResume's own TypeScript parser, unmodified, through the Node runner built by
bench/baselines/openresume/setup.sh, and maps its Resume object to the normalized
record in bench/SCHEMA.md. Mapping decisions: bench/baselines/README.md.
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

NAME = "openresume"
FORMATS = {"pdf"}

_ROOT = Path(__file__).resolve().parents[2]
_BASE = _ROOT / "bench" / "baselines" / "openresume"
_RUNNER = _BASE / "run.mjs"
_BUNDLE = _BASE / "vendor" / "dist" / "openresume-parser.cjs"
_PDFJS = _BASE / "node_modules" / "pdfjs-dist" / "package.json"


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
    return os.environ.get("OPENRESUME_NODE") or shutil.which("node")


@functools.lru_cache(maxsize=1)
def available() -> bool:
    node = _node()
    if not node or not (_RUNNER.exists() and _BUNDLE.exists() and _PDFJS.exists()):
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
    """OpenResume's raw Resume object for one PDF."""
    if not available():
        raise RuntimeError("OpenResume runner not built; run bench/baselines/openresume/setup.sh")
    reply = _get_worker().request(str(Path(path).resolve()))
    if not reply.get("ok"):
        msg = (reply.get("error") or "unknown error").strip().splitlines()[0]
        raise RuntimeError(f"OpenResume failed on {path}: {msg}")
    return reply["resume"]


# OpenResume's own "<City>, <ST>" location regex (extract-profile.ts matchCityAndState),
# anchored at the end of a company/school string.
_TRAILING_LOCATION_RE = re.compile(
    r"^(?P<org>.*?\S)\s*(?:,|\s[-–—|]\s)\s*(?P<loc>[A-Z][a-zA-Z\s]+, [A-Z]{2}|Remote)\s*$"
)


def _peel_location(text: str | None) -> tuple[str | None, str | None]:
    """OpenResume has no work/school location field, so a same-line location ends up
    inside the company/school text ("YMCA, Pomona, CA"). Split it back off."""
    text = C.clean(text)
    if not text:
        return None, None
    m = _TRAILING_LOCATION_RE.match(text)
    if not m:
        return text, None
    return C.clean(m.group("org")), C.clean(m.group("loc"))


def to_record(resume: dict) -> dict:
    """Map OpenResume's Resume object to the normalized record (generously)."""
    rec = C.empty_record()
    profile = resume.get("profile") or {}
    rec["name"] = C.clean(profile.get("name"))
    rec["email"] = C.clean(profile.get("email"))
    rec["phone"] = C.clean(profile.get("phone"))
    rec["location"] = C.clean(profile.get("location"))
    rec["summary"] = C.clean(profile.get("summary"))
    rec.update(C.classify_urls([profile.get("url")]))

    for w in resume.get("workExperiences") or []:
        title = C.clean(w.get("jobTitle"))
        company, location = _peel_location(w.get("company"))
        start, end = C.parse_date_range(w.get("date"), single="start")
        bullets = [b for b in (C.clean(d) for d in w.get("descriptions") or []) if b]
        if title or company or start or end or bullets:
            rec["experience"].append(
                C.experience_entry(
                    title=title,
                    company=company,
                    location=location,
                    start=start,
                    end=end,
                    bullets=bullets,
                )
            )

    for e in resume.get("educations") or []:
        school, _ = _peel_location(e.get("school"))  # the schema has no school location
        degree, field = C.split_degree_field(e.get("degree"))
        start, end = C.parse_date_range(e.get("date"), single="end")
        gpa = C.clean(e.get("gpa"))
        if school or degree or start or end or gpa:
            rec["education"].append(
                C.education_entry(
                    institution=school,
                    degree=degree,
                    degree_level=C.degree_level(e.get("degree")),
                    field=field,
                    start=start,
                    end=end,
                    gpa=gpa,
                )
            )

    skills = resume.get("skills") or {}
    lines = [fs.get("skill") for fs in skills.get("featuredSkills") or [] if isinstance(fs, dict)]
    lines += list(skills.get("descriptions") or [])
    rec["skills"] = C.split_skill_lines([s for s in lines if C.clean(s)])

    rec["projects"] = C.dedupe(
        p for p in (C.clean(x.get("project")) for x in resume.get("projects") or []) if p
    )
    return rec


def parse(path: Path) -> dict:
    return to_record(run_native(Path(path)))
