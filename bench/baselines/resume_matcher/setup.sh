#!/usr/bin/env bash
# Builds the isolated environment for the Resume Matcher baseline:
#   bench/baselines/resume_matcher/vendor/resume-matcher/   (gitignored) upstream checkout, pinned
#                                                           commit, sparse: apps/backend only
#   bench/baselines/resume_matcher/.venv/                   (gitignored) CPython 3.14 + upstream's
#                                                           hash-locked requirements-lock.txt
#
#   bash bench/baselines/resume_matcher/setup.sh
#
# Requires: git, uv (it downloads CPython 3.14 if needed). Network: GitHub + PyPI only.
# The smoke test converts upstream's own fixture PDF with upstream's converter and resolves
# the LLM configuration from LiteLLM's bundled model registry. It never calls an LLM.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_URL="https://github.com/srbhr/resume-matcher.git"
COMMIT="959e4587dab33d7ff849d822b8182e11e7669dfc"   # main, 2026-11-16 (v1.4.0 backend)
SRC="$HERE/vendor/resume-matcher"
BACKEND="$SRC/apps/backend"
VENV="$HERE/.venv"
PY="${RESUME_MATCHER_PYTHON:-3.14}"   # upstream: apps/backend/.python-version = 3.14

command -v git >/dev/null 2>&1 || { echo "error: 'git' is required" >&2; exit 1; }
command -v uv >/dev/null 2>&1 || { echo "error: 'uv' is required" >&2; exit 1; }

# ---------------------------------------------------------------- 1. pinned upstream checkout
if [ -d "$SRC/.git" ] && [ "$(git -C "$SRC" rev-parse HEAD 2>/dev/null || true)" = "$COMMIT" ]; then
  echo "==> vendor checkout already at $COMMIT"
else
  echo "==> fetching resume-matcher @ $COMMIT (sparse: apps/backend)"
  rm -rf "$SRC"
  mkdir -p "$SRC"
  git -C "$SRC" init -q
  git -C "$SRC" remote add origin "$REPO_URL"
  git -C "$SRC" sparse-checkout set apps/backend
  git -C "$SRC" fetch -q --depth 1 --filter=blob:none origin "$COMMIT"
  git -C "$SRC" checkout -q --detach FETCH_HEAD
fi
if [ -n "$(git -C "$SRC" status --porcelain -- apps/backend/app apps/backend/requirements-lock.txt)" ]; then
  echo "error: $BACKEND/app has local modifications; this baseline runs upstream code verbatim." >&2
  echo "       Delete $SRC and re-run setup.sh." >&2
  exit 1
fi

# ---------------------------------------------------------------- 2. venv + upstream lock
# Upstream's lock has no wheels for free-threaded (cp314t) or pre-release interpreters, so
# insist on a stable, GIL-enabled CPython; recreate the venv if it was built otherwise.
CHECK_PY='import sys, sysconfig; sys.exit(0 if sys.version_info.releaselevel == "final" and not sysconfig.get_config_var("Py_GIL_DISABLED") else 1)'
if [ -x "$VENV/bin/python" ] && ! "$VENV/bin/python" -c "$CHECK_PY"; then
  echo "==> $VENV uses a pre-release or free-threaded interpreter; recreating"
  rm -rf "$VENV"
fi
if [ ! -x "$VENV/bin/python" ]; then
  echo "==> creating $VENV (Python $PY)"
  # A uv-managed interpreter (--managed-python), so a Homebrew upgrade can't pull it out
  # from under the venv; `uv python install` first so the newest stable $PY is preferred
  # over any older/pre-release one already installed. --no-project: the repo's own
  # pyproject is unrelated to this venv.
  uv python install "$PY"
  uv venv --no-project --managed-python --python "$PY" "$VENV"
  "$VENV/bin/python" -c "$CHECK_PY" || {
    echo "error: $VENV/bin/python is pre-release or free-threaded; set RESUME_MATCHER_PYTHON=3.14.N" >&2
    exit 1
  }
fi

echo "==> installing upstream's hash-locked requirements (apps/backend/requirements-lock.txt)"
uv pip install --python "$VENV/bin/python" --require-hashes -r "$BACKEND/requirements-lock.txt"

# ---------------------------------------------------------------- 3. smoke test (no LLM call)
echo "==> smoke test (offline: document conversion + LLM config resolution; no LLM call)"
RESUME_MATCHER_API_KEY="" GROQ_API_KEY="" \
  "$VENV/bin/python" "$HERE/runner.py" --selftest "$BACKEND/tests/fixtures/ats/renders/single-column.pdf"
echo "==> done. Adapter: uv run python -c \"from bench.adapters import resume_matcher as a; print(a.available())\""
