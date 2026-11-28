"""Sanity adapter: returns the gold record from the corpus manifest. Must score ~100%."""

from __future__ import annotations

import copy
import json
import pathlib

NAME = "gold_oracle"
FORMATS = {"pdf", "docx", "txt"}

_CACHE: dict[pathlib.Path, dict[str, dict]] = {}


def available() -> bool:
    return True


def _manifest(path: pathlib.Path) -> dict[str, dict]:
    # documents live in <corpus>/docs/<id>.<ext>; the manifest is <corpus>/manifest.jsonl
    manifest = path.resolve().parent.parent / "manifest.jsonl"
    if manifest not in _CACHE:
        rows = (json.loads(line) for line in manifest.read_text(encoding="utf-8").splitlines() if line.strip())
        _CACHE[manifest] = {row["id"]: row["gold"] for row in rows}
    return _CACHE[manifest]


def parse(path: pathlib.Path) -> dict:
    return copy.deepcopy(_manifest(pathlib.Path(path))[pathlib.Path(path).stem])
