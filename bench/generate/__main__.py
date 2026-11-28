"""CLI: uv run python -m bench.generate --n 120 --seed 7 --out bench/corpus"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .check import check_corpus
from .core import TEMPLATES, plan, render_doc, renderer


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Generate the synthetic resume corpus (deterministic per seed).")
    ap.add_argument("--n", type=int, default=120, help="number of documents")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=Path("bench/corpus"))
    ap.add_argument("--templates", default=",".join(TEMPLATES),
                    help="comma-separated subset of templates (default: all eight)")
    ap.add_argument("--jobs", type=int, default=6, help="parallel renders (Chrome/pdflatex subprocesses)")
    ap.add_argument("--no-check", action="store_true", help="skip the gold/render consistency check")
    ap.add_argument("--strict", action="store_true", help="exit non-zero if the consistency check fails")
    args = ap.parse_args(argv)

    templates = [t.strip() for t in args.templates.split(",") if t.strip()]
    unknown = set(templates) - set(TEMPLATES)
    if unknown:
        ap.error(f"unknown templates: {sorted(unknown)}")

    out: Path = args.out
    docs = out / "docs"
    docs.mkdir(parents=True, exist_ok=True)
    for f in docs.iterdir():  # remove stale documents from a previous run
        if f.is_file() and f.suffix in (".pdf", ".docx", ".txt"):
            f.unlink()

    for t in templates:  # import renderers up front (concurrent first imports can deadlock)
        renderer(t)
    jobs = plan(args.n, args.seed, templates)
    t0 = time.time()
    entries: list[dict] = []

    def work(job):
        doc_id, template, doc_seed = job
        return render_doc(doc_id, template, doc_seed, docs)

    with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
        for i, entry in enumerate(pool.map(work, jobs), 1):
            entries.append(entry)
            if i % 10 == 0 or i == len(jobs):
                print(f"[generate] {i}/{len(jobs)} documents rendered ({time.time() - t0:.0f}s)", flush=True)

    entries.sort(key=lambda e: e["id"])
    with (out / "manifest.jsonl").open("w", encoding="utf-8") as fh:
        for e in entries:
            fh.write(json.dumps(e, ensure_ascii=False) + "\n")

    by_tpl = Counter(e["template"] for e in entries)
    pages = Counter(next((t for t in e["tags"] if t.startswith("pages:")), "pages:?") for e in entries)
    print(f"[generate] wrote {len(entries)} documents to {docs} and {out / 'manifest.jsonl'}")
    print(f"[generate] templates: {dict(sorted(by_tpl.items()))}")
    print(f"[generate] page counts: {dict(sorted(pages.items()))}")

    if not args.no_check:
        bad = check_corpus(out)
        if bad and args.strict:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
