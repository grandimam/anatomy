"""Sanity adapter: returns an all-empty record for every document. Must score ~0."""

from __future__ import annotations

import pathlib

NAME = "empty"
FORMATS = {"pdf", "docx", "txt"}


def available() -> bool:
    return True


def parse(path: pathlib.Path) -> dict:
    return {
        "name": None, "email": None, "phone": None, "location": None, "linkedin": None,
        "github": None, "website": None, "summary": None, "experience": [], "education": [],
        "skills": [], "certifications": [], "languages": [], "projects": [],
    }
