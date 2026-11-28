#!/usr/bin/env bash
# The improvement loop: measure -> inspect -> fix -> re-measure -> record.
#
#   scripts/bench.sh                 # anatomy only, dev corpus, show deltas vs last record
#   scripts/bench.sh --all           # also run OpenResume + pyresparser
#   scripts/bench.sh --record "msg"  # append the result to bench/history.jsonl
#   scripts/bench.sh --holdout       # score the held-out corpus (never inspect its diffs)
#
# Per-document diffs for anatomy land in bench/results/diffs/anatomy/ (worst first
# in index.md). Fix the engine, never the corpus or gold.
set -euo pipefail
cd "$(dirname "$0")/.."

PARSERS="anatomy"
RECORD=""
CORPUS="bench/corpus"
OUT="bench/results"
SEED=7
while [[ $# -gt 0 ]]; do
  case "$1" in
    --all) PARSERS="anatomy,openresume,pyresparser"; shift ;;
    --record) RECORD="$2"; shift 2 ;;
    --holdout) CORPUS="bench/corpus_holdout"; OUT="bench/results_holdout"; SEED=20261128; shift ;;
    *) echo "unknown option $1" >&2; exit 2 ;;
  esac
done

if [[ ! -f "$CORPUS/manifest.jsonl" ]]; then
  uv run python -m bench.generate --n 120 --seed "$SEED" --out "$CORPUS"
fi

DIFF=()
[[ "$CORPUS" == "bench/corpus" ]] && DIFF=(--diff anatomy)
uv run pytest -q
uv run python -m bench.run --corpus "$CORPUS" --parsers "$PARSERS" --out "$OUT" "${DIFF[@]}"

if [[ "$CORPUS" == "bench/corpus" ]]; then
  if [[ -n "$RECORD" ]]; then
    uv run python -m bench.track --scores "$OUT/scores.json" --label "$RECORD" --parsers "$PARSERS"
  else
    uv run python -m bench.track --scores "$OUT/scores.json" --dry-run
  fi
fi
