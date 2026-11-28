"""Gold/render consistency check.

Extracts the text of every rendered document and verifies that each gold
value (names, titles, companies, bullets, skills, ...) occurs in it. Text is
squashed to lowercase, accent-free alphanumerics before comparing, so line
wrapping, hyphenation, ligatures, case transforms and punctuation don't matter.

    uv run python -m bench.generate.check --corpus bench/corpus
"""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from collections import Counter
from pathlib import Path


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        import pypdfium2 as pdfium

        doc = pdfium.PdfDocument(str(path))
        try:
            return "\n".join(doc[i].get_textpage().get_text_range() for i in range(len(doc)))
        finally:
            doc.close()
    if suffix == ".docx":
        import docx

        d = docx.Document(str(path))
        out: list[str] = []

        def walk(container):
            for block in container.iter_inner_content():
                if hasattr(block, "rows"):
                    for row in block.rows:
                        for cell in row.cells:
                            walk(cell)
                else:
                    out.append(block.text)

        walk(d)
        return "\n".join(out)
    return path.read_text(encoding="utf-8")


def squash(s: str) -> str:
    # accent-insensitive: LaTeX small caps build letters like "ğ" from "g" + a spacing breve
    s = unicodedata.normalize("NFKD", unicodedata.normalize("NFKC", s)).lower()
    return "".join(ch for ch in s if ch.isalnum() and not unicodedata.combining(ch))


def gold_values(g: dict) -> list[tuple[str, str]]:
    vals: list[tuple[str, str]] = []
    for k in ("name", "email", "phone", "location", "linkedin", "github", "website", "summary"):
        if g.get(k):
            vals.append((k, g[k]))
    for i, e in enumerate(g["experience"]):
        for k in ("title", "company", "location"):
            if e.get(k):
                vals.append((f"experience[{i}].{k}", e[k]))
        for j, b in enumerate(e["bullets"]):
            vals.append((f"experience[{i}].bullets[{j}]", b))
        for k in ("start", "end"):
            v = e.get(k)
            if v and v != "present":
                vals.append((f"experience[{i}].{k}.year", v[:4]))
    for i, e in enumerate(g["education"]):
        for k in ("institution", "degree", "field", "gpa"):
            if e.get(k):
                vals.append((f"education[{i}].{k}", e[k]))
        for k in ("start", "end"):
            if e.get(k):
                vals.append((f"education[{i}].{k}.year", e[k][:4]))
    for k in ("skills", "certifications", "languages", "projects"):
        for j, v in enumerate(g[k]):
            vals.append((f"{k}[{j}]", v))
    return vals


def check_entry(entry: dict, corpus: Path) -> list[str]:
    text = squash(extract_text(corpus / entry["file"]))
    problems = []
    for field, value in gold_values(entry["gold"]):
        sv = squash(value)
        if sv and sv not in text:
            problems.append(f"{field}: {value!r}")
    return problems


def check_corpus(corpus: Path, verbose: bool = True) -> int:
    entries = [json.loads(line) for line in (corpus / "manifest.jsonl").read_text().splitlines() if line.strip()]
    bad = 0
    per_template = Counter()
    for e in entries:
        problems = check_entry(e, corpus)
        if problems:
            bad += 1
            per_template[e["template"]] += 1
            if verbose:
                print(f"[check] {e['id']} ({e['template']}): {len(problems)} gold value(s) not found in the document")
                for p in problems[:8]:
                    print(f"         - {p}")
    print(f"[check] {len(entries) - bad}/{len(entries)} documents fully consistent with gold"
          + (f"; failures by template: {dict(per_template)}" if bad else ""))
    return bad


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", default="bench/corpus", type=Path)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)
    return 1 if check_corpus(args.corpus, verbose=not args.quiet) else 0


if __name__ == "__main__":
    sys.exit(main())
