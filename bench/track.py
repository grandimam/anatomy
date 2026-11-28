"""Record benchmark results over time and show what changed.

    uv run python -m bench.track --label "fix LinkedIn wrapped URLs"

Reads bench/results/scores.json (written by bench.run), appends a compact
snapshot to bench/history.jsonl (committed, so progress is visible in git), and
prints the delta against the previous snapshot for the same parser. Exits
non-zero when a tracked metric regresses by more than --tolerance points, so
it can gate CI.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HISTORY = ROOT / "history.jsonl"


def _flatten(scores: dict) -> dict[str, float]:
    out: dict[str, float] = {}
    for view in ("all", "pdf_only"):
        s = scores.get(view) or {}
        if not s:
            continue
        out[f"{view}.overall"] = s["overall"]
        for g, v in s.get("groups", {}).items():
            out[f"{view}.{g}"] = v
        if view != "all":
            continue
        for name, v in s.get("scalars", {}).items():
            if v.get("accuracy") is not None:
                out[f"field.{name}"] = v["accuracy"]
        for sec in ("experience", "education"):
            sd = s.get(sec, {})
            if "entries" in sd:
                out[f"{sec}.entry_f1"] = sd["entries"]["f1"]
            for name, v in sd.get("fields", {}).items():
                out[f"{sec}.{name}"] = v["accuracy"]
        for name, v in s.get("sets", {}).items():
            if isinstance(v, dict) and v.get("f1") is not None:
                out[f"set.{name}"] = v["f1"]
    for tpl, v in (scores.get("by_template") or {}).items():
        if isinstance(v, dict) and "overall" in v:
            out[f"template.{tpl}"] = v["overall"]
    return {k: round(v * 100, 2) for k, v in out.items() if isinstance(v, (int, float))}


def _git_rev() -> str | None:
    try:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, cwd=ROOT, check=True).stdout.strip()
        return rev + ("+dirty" if dirty else "")
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def _previous(parser: str, corpus_key: str) -> dict | None:
    if not HISTORY.exists():
        return None
    prev = None
    for line in HISTORY.read_text().splitlines():
        rec = json.loads(line)
        if rec["parser"] == parser and rec.get("corpus") == corpus_key:
            prev = rec
    return prev


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", default=str(ROOT / "results" / "scores.json"))
    ap.add_argument("--label", default="")
    ap.add_argument("--parsers", default="anatomy", help="parsers to record (comma-separated)")
    ap.add_argument("--tolerance", type=float, default=0.5, help="allowed drop in points before failing")
    ap.add_argument("--dry-run", action="store_true", help="show deltas without appending")
    args = ap.parse_args(argv)

    data = json.loads(Path(args.scores).read_text())
    if data.get("filters") and any(data["filters"].values()):
        print(f"refusing to track a filtered run: {data['filters']}", file=sys.stderr)
        return 2
    corpus_key = f"{Path(data['corpus']).name}:{data['n_docs']}"
    status = 0
    for parser in args.parsers.split(","):
        pdata = data["parsers"].get(parser)
        if not pdata:
            print(f"{parser}: not in scores", file=sys.stderr)
            continue
        metrics = _flatten(pdata["scores"])
        rec = {
            "time": dt.datetime.now().isoformat(timespec="seconds"),
            "parser": parser,
            "corpus": corpus_key,
            "git": _git_rev(),
            "label": args.label,
            "metrics": metrics,
            "mean_seconds": pdata.get("runtime", {}).get("all", {}).get("mean"),
        }
        prev = _previous(parser, corpus_key)
        print(f"\n## {parser}  overall {metrics.get('all.overall')}  (pdf-only {metrics.get('pdf_only.overall')})")
        if prev:
            changes = []
            for k, v in sorted(metrics.items()):
                old = prev["metrics"].get(k)
                if old is not None and abs(v - old) >= 0.05:
                    changes.append((k, old, v))
            regressions = [c for c in changes if c[2] < c[1] - args.tolerance]
            for k, old, new in sorted(changes, key=lambda c: c[2] - c[1]):
                mark = "▼" if new < old else "▲"
                print(f"  {mark} {k:32s} {old:6.2f} → {new:6.2f}  ({new - old:+.2f})")
            if not changes:
                print("  no change")
            if regressions:
                print(f"  {len(regressions)} regression(s) beyond {args.tolerance} pts", file=sys.stderr)
                status = 1
        if not args.dry_run:
            with HISTORY.open("a") as f:
                f.write(json.dumps(rec) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
