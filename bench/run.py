"""Benchmark runner.

    uv run python -m bench.run --corpus bench/corpus --parsers anatomy,openresume --out bench/results

Loads `bench.adapters.<name>` for each parser (contract in bench/SCHEMA.md), parses every
document, writes `<out>/<parser>.predictions.jsonl`, `<out>/scores.json` and
`<out>/summary.md`, and prints a markdown comparison.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import sys
import time
import traceback
from pathlib import Path

from tabulate import tabulate

from .evaluate import (EMPTY_RECORD, coerce_record, doc_diff, evaluate, load_manifest, score)


def load_adapter(name: str):
    try:
        mod = importlib.import_module(f"bench.adapters.{name}")
    except Exception as exc:  # noqa: BLE001
        print(f"[run] WARNING: cannot import adapter {name!r}: {exc}", file=sys.stderr)
        return None
    missing = [a for a in ("NAME", "FORMATS", "available", "parse") if not hasattr(mod, a)]
    if missing:
        print(f"[run] WARNING: adapter {name!r} lacks {missing}; skipping", file=sys.stderr)
        return None
    try:
        ok = bool(mod.available())
    except Exception as exc:  # noqa: BLE001
        print(f"[run] WARNING: {name}.available() raised {exc!r}; skipping", file=sys.stderr)
        return None
    if not ok:
        print(f"[run] WARNING: parser {name!r} is not available on this machine; skipping", file=sys.stderr)
        return None
    return mod


def run_parser(mod, entries: list[dict], corpus: Path, verbose: bool) -> list[dict]:
    rows = []
    formats = {f.lower() for f in mod.FORMATS}
    for i, e in enumerate(entries, 1):
        row = {"id": e["id"], "template": e["template"], "format": e["format"], "status": "ok",
               "seconds": None, "error": None, "prediction": None}
        if e["format"].lower() not in formats:
            row["status"] = "unsupported"
        else:
            t0 = time.perf_counter()
            try:
                pred = mod.parse(corpus / e["file"])
                row["seconds"] = time.perf_counter() - t0
                rec, problems = coerce_record(pred)
                row["prediction"] = rec
                if problems:
                    row["schema_problems"] = problems
            except Exception as exc:  # noqa: BLE001
                row["seconds"] = time.perf_counter() - t0
                row["status"] = "error"
                row["error"] = f"{type(exc).__name__}: {exc}"
                row["traceback"] = traceback.format_exc(limit=6)
        rows.append(row)
        if verbose and (i % 20 == 0 or i == len(entries)):
            print(f"[run] {mod.NAME}: {i}/{len(entries)}", file=sys.stderr, flush=True)
    return rows


def runtime_stats(rows: list[dict]) -> dict:
    attempted = [r for r in rows if r["status"] != "unsupported"]
    errors = [r for r in attempted if r["status"] == "error"]
    secs = sorted(r["seconds"] for r in attempted if r["seconds"] is not None)
    p95 = secs[min(len(secs) - 1, max(0, math.ceil(0.95 * len(secs)) - 1))] if secs else None
    return {
        "docs": len(rows), "attempted": len(attempted), "unsupported": len(rows) - len(attempted),
        "failures": len(errors), "failure_rate": (len(errors) / len(attempted)) if attempted else None,
        "mean_latency_s": (sum(secs) / len(secs)) if secs else None, "p95_latency_s": p95,
        "schema_problem_docs": sum(1 for r in attempted if r.get("schema_problems")),
    }


def _pct(x) -> str:
    return "n/a" if x is None else f"{x * 100:.1f}"


def _secs(x) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def tables(results: dict, entries: list[dict]) -> str:
    out = []
    n_all = len(entries)
    n_pdf = sum(1 for e in entries if e["format"] == "pdf")
    head = ["parser", "overall", "overall (exact)", "contact", "experience", "bullets", "education", "skills",
            "summary", "other", "exp entry F1", "edu entry F1", "fail %", "unsupported", "mean s", "p95 s"]
    for view, label, n in (("all", "All formats", n_all), ("pdf_only", "PDF only", n_pdf)):
        rows = []
        for name, res in results.items():
            s = res["scores"][view]
            rt = res["runtime"][view]
            g = s["groups"]
            rows.append([name, _pct(s["overall"]), _pct(s["overall_exact"]), _pct(g["contact"]), _pct(g["experience"]),
                         _pct(g["bullets"]), _pct(g["education"]), _pct(g["skills"]), _pct(g["summary"]),
                         _pct(g["other_sections"]), _pct(s["experience"]["entries"]["f1"]),
                         _pct(s["education"]["entries"]["f1"]), _pct(rt["failure_rate"]), rt["unsupported"],
                         _secs(rt["mean_latency_s"]), _secs(rt["p95_latency_s"])])
        out.append(f"### {label} ({n} docs)\n\n" + tabulate(rows, headers=head, tablefmt="github", disable_numparse=True))

    key_head = ["parser", "view", "name", "email", "phone", "location", "linkedin", "title", "company", "exp start",
                "exp end", "institution", "degree", "edu end", "skills F1", "certs F1", "langs F1"]
    rows = []
    for name, res in results.items():
        for view in ("all", "pdf_only"):
            s = res["scores"][view]
            sc, ef, df = s["scalars"], s["experience"]["fields"], s["education"]["fields"]
            rows.append([name, view, _pct(sc["name"]["accuracy"]), _pct(sc["email"]["accuracy"]),
                         _pct(sc["phone"]["accuracy"]), _pct(sc["location"]["accuracy"]),
                         _pct(sc["linkedin"]["accuracy"]), _pct(ef["title"]["accuracy"]),
                         _pct(ef["company"]["accuracy"]), _pct(ef["start"]["accuracy"]), _pct(ef["end"]["accuracy"]),
                         _pct(df["institution"]["accuracy"]), _pct(df["degree"]["accuracy"]),
                         _pct(df["end"]["accuracy"]), _pct(s["sets"]["skills"]["f1"]),
                         _pct(s["sets"]["certifications"]["f1"]), _pct(s["sets"]["languages"]["f1"])])
    out.append("### Key fields\n\n" + tabulate(rows, headers=key_head, tablefmt="github", disable_numparse=True))

    templates = sorted({e["template"] for e in entries})
    rows = [[name] + [_pct(res["scores"]["by_template"][t]["overall"]) for t in templates]
            for name, res in results.items()]
    out.append("### Overall by template\n\n" + tabulate(rows, headers=["parser"] + templates, tablefmt="github", disable_numparse=True))
    formats = sorted({e["format"] for e in entries})
    rows = [[name] + [_pct(res["scores"]["by_format"][f]["overall"]) for f in formats]
            for name, res in results.items()]
    out.append("### Overall by format\n\n" + tabulate(rows, headers=["parser"] + formats, tablefmt="github", disable_numparse=True))
    fp_rows = []
    for name, res in results.items():
        sc = res["scores"]["all"]["scalars"]
        fp_rows.append([name] + [_pct(sc[f]["false_positive_rate"]) for f in ("location", "linkedin", "github", "website")]
                       + [_pct(res["scores"]["all"]["summary"]["false_positive_rate"])])
    out.append("### False-positive rate where gold is null (all formats)\n\n" + tabulate(
        fp_rows, headers=["parser", "location", "linkedin", "github", "website", "summary"], tablefmt="github", disable_numparse=True))
    return "\n\n".join(out) + "\n"


def write_diffs(name: str, rows: list[dict], entries: list[dict], out: Path, only_errors: bool) -> Path:
    ddir = out / "diffs" / name
    ddir.mkdir(parents=True, exist_ok=True)
    for f in ddir.glob("*.md"):
        f.unlink()
    by_id = {r["id"]: r for r in rows}
    index = []
    for e in entries:
        r = by_id[e["id"]]
        pred = r["prediction"] or EMPTY_RECORD
        s = score([(e["gold"], pred)])
        index.append((s["overall"] or 0.0, e, r))
        if only_errors and (s["overall"] or 0) >= 0.999:
            continue
        header = (f"# {e['id']} — {e['template']} ({e['format']})\n\nfile: `{e['file']}`  status: {r['status']}"
                  + (f"  error: `{r['error']}`" if r.get("error") else "") + f"\n\ntags: {', '.join(e['tags'])}\n\n")
        (ddir / f"{e['id']}.md").write_text(header + doc_diff(e["gold"], pred), encoding="utf-8")
    index.sort(key=lambda x: x[0])
    lines = [f"# {name}: per-document scores (worst first)\n", "| doc | template | format | status | overall |",
             "|---|---|---|---|---|"]
    for sc, e, r in index:
        lines.append(f"| [{e['id']}]({e['id']}.md) | {e['template']} | {e['format']} | {r['status']} | {sc * 100:.1f} |")
    (ddir / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return ddir


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run resume parsers over the corpus and score them.")
    ap.add_argument("--corpus", type=Path, default=Path("bench/corpus"))
    ap.add_argument("--parsers", default="anatomy", help="comma-separated adapter names (bench/adapters/<name>.py)")
    ap.add_argument("--out", type=Path, default=Path("bench/results"))
    ap.add_argument("--limit", type=int, default=None, help="only the first N documents (after filters)")
    ap.add_argument("--template", default=None, help="only these templates (comma-separated)")
    ap.add_argument("--format", default=None, help="only these formats (comma-separated: pdf,docx,txt)")
    ap.add_argument("--diff", default=None, metavar="PARSER",
                    help="write per-document diffs for this parser to <out>/diffs/<parser>/")
    ap.add_argument("--diff-all", action="store_true", help="with --diff, also write perfect documents")
    ap.add_argument("--reuse", action="store_true",
                    help="score existing <out>/<parser>.predictions.jsonl instead of re-running parsers")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    entries = load_manifest(args.corpus)
    if args.template:
        keep = {t.strip() for t in args.template.split(",")}
        entries = [e for e in entries if e["template"] in keep]
    if args.format:
        keep = {f.strip() for f in args.format.split(",")}
        entries = [e for e in entries if e["format"] in keep]
    if args.limit:
        entries = entries[: args.limit]
    if not entries:
        print("[run] no documents selected", file=sys.stderr)
        return 1
    args.out.mkdir(parents=True, exist_ok=True)

    results: dict[str, dict] = {}
    for name in [p.strip() for p in args.parsers.split(",") if p.strip()]:
        pred_path = args.out / f"{name}.predictions.jsonl"
        if args.reuse and pred_path.exists():
            rows_by_id = {}
            for line in pred_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    rows_by_id[row["id"]] = row
            rows = [rows_by_id.get(e["id"], {"id": e["id"], "template": e["template"], "format": e["format"],
                                             "status": "missing", "seconds": None, "error": None,
                                             "prediction": None}) for e in entries]
        else:
            mod = load_adapter(name)
            if mod is None:
                continue
            rows = run_parser(mod, entries, args.corpus, verbose=not args.quiet)
            with pred_path.open("w", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        preds = {r["id"]: (coerce_record(r["prediction"])[0] if r["prediction"] else EMPTY_RECORD) for r in rows}
        pdf_rows = [r for r in rows if r["format"] == "pdf"]
        results[name] = {
            "scores": evaluate(entries, preds),
            "runtime": {"all": runtime_stats(rows), "pdf_only": runtime_stats(pdf_rows)},
            "formats": sorted(getattr(sys.modules.get(f"bench.adapters.{name}"), "FORMATS", []) or []),
        }
        if args.diff == name:
            d = write_diffs(name, rows, entries, args.out, only_errors=not args.diff_all)
            print(f"[run] per-document diffs for {name}: {d}/index.md", file=sys.stderr)

    if not results:
        print("[run] no parser produced results", file=sys.stderr)
        return 1

    scores = {
        "corpus": str(args.corpus), "n_docs": len(entries),
        "filters": {"template": args.template, "format": args.format, "limit": args.limit},
        "parsers": results,
    }
    (args.out / "scores.json").write_text(json.dumps(scores, indent=2), encoding="utf-8")
    md = tables(results, entries)
    (args.out / "summary.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
