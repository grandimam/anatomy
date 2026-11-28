"""Validate the skills taxonomy at src/anatomy/data/skills.json.

Usage: uv run python scripts/validate_skills.py [path/to/skills.json]

Checks: valid JSON, top-level shape, required fields and types, allowed categories,
non-empty names/aliases without stray whitespace, no alias equal to its own name,
no duplicate surface form (name or alias) anywhere in the file (case-insensitive),
`ambiguous` is only ever `true` (omit when false), and skills are sorted by name.
Prints counts per category. Exits non-zero on any error.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parent.parent / "src" / "anatomy" / "data" / "skills.json"

ALLOWED_CATEGORIES = {
    "language", "frontend", "backend", "mobile", "database", "cloud", "devops", "data",
    "ml_ai", "testing", "security", "tool", "os", "methodology", "design", "business",
    "marketing", "finance", "healthcare", "office", "soft_skill", "hardware_embedded", "other",
}
REQUIRED_FIELDS = {"name", "category", "aliases"}
ALLOWED_FIELDS = REQUIRED_FIELDS | {"ambiguous"}


def _check_text(value: object, where: str, errors: list[str]) -> bool:
    if not isinstance(value, str):
        errors.append(f"{where}: expected a string, got {type(value).__name__}")
        return False
    if not value.strip():
        errors.append(f"{where}: empty string")
        return False
    if value != value.strip():
        errors.append(f"{where}: leading/trailing whitespace in {value!r}")
    return True


def validate(data: object) -> tuple[list[str], list[dict]]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["top level must be a JSON object"], []
    if data.get("version") != 1:
        errors.append(f"'version' must be 1, got {data.get('version')!r}")
    skills = data.get("skills")
    if not isinstance(skills, list) or not skills:
        return errors + ["'skills' must be a non-empty list"], []

    owners: dict[str, str] = {}  # casefolded surface form -> canonical name that owns it
    valid: list[dict] = []
    prev_key = None
    for i, skill in enumerate(skills):
        where = f"skills[{i}]"
        if not isinstance(skill, dict):
            errors.append(f"{where}: expected an object")
            continue
        missing = REQUIRED_FIELDS - skill.keys()
        unknown = skill.keys() - ALLOWED_FIELDS
        if missing:
            errors.append(f"{where}: missing field(s) {sorted(missing)}")
        if unknown:
            errors.append(f"{where}: unknown field(s) {sorted(unknown)}")
        if missing:
            continue

        name = skill["name"]
        if not _check_text(name, f"{where}.name", errors):
            continue
        where = f"{where} ({name})"

        if skill["category"] not in ALLOWED_CATEGORIES:
            errors.append(f"{where}: category {skill['category']!r} is not allowed")
        if "ambiguous" in skill and skill["ambiguous"] is not True:
            errors.append(f"{where}: 'ambiguous' must be true when present (omit when false)")

        aliases = skill["aliases"]
        if not isinstance(aliases, list):
            errors.append(f"{where}: 'aliases' must be a list")
            aliases = []

        surfaces = [name]
        for j, alias in enumerate(aliases):
            if not _check_text(alias, f"{where}.aliases[{j}]", errors):
                continue
            if alias.casefold() == name.casefold():
                errors.append(f"{where}: alias {alias!r} equals its own name")
                continue
            surfaces.append(alias)

        for surface in surfaces:
            key = surface.casefold()
            if key in owners:
                other = owners[key]
                what = "within the same skill" if other == name else f"also used by {other!r}"
                errors.append(f"{where}: duplicate surface form {surface!r} ({what})")
            else:
                owners[key] = name

        sort_key = name.casefold()
        if prev_key is not None and sort_key < prev_key:
            errors.append(f"{where}: not sorted alphabetically by name")
        prev_key = sort_key
        valid.append(skill)

    return errors, valid


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else DEFAULT_PATH
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"error: {path} not found")
        return 1
    except json.JSONDecodeError as exc:
        print(f"error: {path} is not valid JSON: {exc}")
        return 1

    errors, skills = validate(data)

    counts = Counter(s["category"] for s in skills)
    print(f"{path}")
    print(f"{len(skills)} skills, "
          f"{sum(1 + len(s['aliases']) for s in skills)} surface forms, "
          f"{sum(1 for s in skills if s.get('ambiguous'))} ambiguous")
    width = max((len(c) for c in counts), default=0)
    for category, n in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {category:<{width}}  {n:>4}")

    if errors:
        print(f"\nFAILED: {len(errors)} error(s)")
        for err in errors:
            print(f"  - {err}")
        return 1
    print("\nOK")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
