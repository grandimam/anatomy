"""Command line interface.

    anatomy parse resume.pdf [--pretty] [--format json|jsonresume]
    anatomy debug resume.pdf          # show lines, layout regions and sections
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path


def _today(value: str | None) -> _dt.date | None:
    return _dt.date.fromisoformat(value) if value else None


def cmd_parse(args) -> int:
    from anatomy import parse
    from anatomy.export import to_json_resume

    status = 0
    for path in args.files:
        try:
            resume = parse(path, today=_today(args.today))
        except Exception as exc:  # pragma: no cover - CLI surface
            print(f"{path}: error: {exc}", file=sys.stderr)
            status = 1
            continue
        if args.format == "jsonresume":
            data = to_json_resume(resume)
        else:
            data = resume.model_dump(exclude_none=not args.full)
        indent = 2 if args.pretty or len(args.files) == 1 else None
        print(json.dumps(data, indent=indent, ensure_ascii=False))
    return status


def cmd_debug(args) -> int:
    from anatomy.extract import load
    from anatomy.sections.detect import detect_sections

    doc = load(args.file)
    print(f"# kind={doc.kind} pages={doc.pages} body_size={doc.body_size} layout={doc.layout}")
    if doc.warnings:
        print(f"# warnings: {doc.warnings}")
    if doc.links:
        print(f"# links: {[link.uri for link in doc.links]}")
    for sec in detect_sections(doc):
        print(f"\n== [{sec.kind}] {sec.heading or ''}")
        for ln in sec.lines:
            flags = "".join(
                [
                    "B" if ln.bold >= 0.6 else "-",
                    "I" if ln.italic >= 0.6 else "-",
                    "C" if ln.caps >= 0.9 else "-",
                    "A" if ln.accent else "-",
                ]
            )
            segs = " || ".join(s.text for s in ln.segments)
            print(f"  p{ln.page} r{ln.region:<2} {ln.size:4.1f} {flags} | {segs}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="anatomy", description="Layout-aware resume parser")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("parse", help="parse resumes to JSON")
    p.add_argument("files", nargs="+", type=Path)
    p.add_argument("--format", choices=["json", "jsonresume"], default="json")
    p.add_argument("--pretty", action="store_true")
    p.add_argument("--full", action="store_true", help="include null fields")
    p.add_argument("--today", help="reference date (YYYY-MM-DD) for 'Present' durations")
    p.set_defaults(func=cmd_parse)
    d = sub.add_parser("debug", help="show extracted lines, regions and sections")
    d.add_argument("file", type=Path)
    d.set_defaults(func=cmd_debug)
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
