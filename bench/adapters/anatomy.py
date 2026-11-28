"""Benchmark adapter for anatomy (this repository's parser)."""

from __future__ import annotations

import datetime as _dt
from pathlib import Path

NAME = "anatomy"
FORMATS = {"pdf", "docx", "txt"}


def available() -> bool:
    try:
        import anatomy  # noqa: F401
    except ImportError:
        return False
    return True


def parse(path: Path) -> dict:
    from anatomy import parse as anatomy_parse

    r = anatomy_parse(path, today=_dt.date(2026, 1, 1))
    c = r.contact
    return {
        "name": c.name,
        "email": c.emails[0] if c.emails else None,
        "phone": c.phones[0].raw if c.phones else None,
        "location": c.location,
        "linkedin": c.url("linkedin"),
        "github": c.url("github"),
        "website": c.url("portfolio") or next(
            (u.url for u in c.urls if u.kind in ("dribbble", "behance", "medium", "kaggle")), None
        ),
        "summary": r.summary,
        "experience": [
            {
                "title": p.title,
                "company": p.company,
                "location": p.location,
                "start": p.dates.start if p.dates else None,
                "end": ("present" if p.dates.current else p.dates.end) if p.dates else None,
                "bullets": p.bullets,
            }
            for p in r.experience
        ],
        "education": [
            {
                "institution": e.institution,
                "degree": e.degree,
                "degree_level": e.degree_level,
                "field": e.field,
                "start": e.dates.start if e.dates else None,
                "end": ("present" if e.dates.current else e.dates.end) if e.dates else None,
                "gpa": e.gpa,
            }
            for e in r.education
        ],
        "skills": [s.surface_forms[0] if s.surface_forms else s.name for s in r.skills if s.listed],
        "certifications": [x.name for x in r.certifications],
        "languages": [lang.name for lang in r.languages],
        "projects": [p.name for p in r.projects if p.name],
    }
