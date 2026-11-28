#!/usr/bin/env bash
# Builds the Horilla resume-parser baseline:
#   vendor/horilla/            (gitignored) sparse checkout of horilla-opensource/horilla at a pinned
#                              commit: recruitment/views/views.py + requirements.txt only
#   vendor/horilla_resume.py   (gitignored) the parser functions, extracted verbatim by extract.py
#   .venv/                     (gitignored) Python 3.12 + PyMuPDF + spaCy 3.8 + en_core_web_sm 3.8.0
#
#   bash bench/baselines/horilla/setup.sh
#   bench/baselines/horilla/.venv/bin/python bench/baselines/horilla/runner.py resume.pdf
#
# Requires: git, uv (it downloads CPython 3.12 if needed). Idempotent; ends with a smoke test.
set -euo pipefail

REPO_URL="https://github.com/horilla-opensource/horilla.git"
# Pinned: "[REL] Prepare 2.4.0", 2026-11-10 (HEAD of the default branch `2.0` as of 2026-11-28).
COMMIT="6c15617b8297b7a6775daa6c29aefcc48b1eb29f"
PY="${HORILLA_PYTHON:-3.12}"  # Horilla supports 3.12-3.14 (its requirements.txt header)

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
SRC="$VENDOR/horilla"
VENV="$HERE/.venv"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required" >&2; exit 1; }; }
need git
need uv

# 1. Sparse, blob-less checkout of the two files we need at the pinned commit.
mkdir -p "$VENDOR"
if [ ! -d "$SRC/.git" ]; then
  echo "==> cloning $REPO_URL (sparse)"
  git clone --quiet --filter=blob:none --no-checkout "$REPO_URL" "$SRC"
fi
git -C "$SRC" sparse-checkout set --no-cone /recruitment/views/views.py /requirements.txt
if ! git -C "$SRC" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
  git -C "$SRC" fetch --quiet origin
fi
git -C "$SRC" -c advice.detachedHead=false checkout --quiet --detach "$COMMIT"
echo "==> Horilla at $(git -C "$SRC" rev-parse HEAD)"
if ! git -C "$SRC" diff --quiet HEAD -- recruitment/views/views.py requirements.txt; then
  echo "error: $SRC has local modifications; refusing to build" >&2
  exit 1
fi

# 2. Isolated venv. --no-project: the repo's own pyproject is unrelated to this venv.
if [ ! -x "$VENV/bin/python" ]; then
  echo "==> creating $VENV (Python $PY)"
  uv venv --no-project --python "$PY" "$VENV"
fi

# 3. Exact environment; Horilla's own requirements.txt as constraints, so the install fails if
#    our frozen versions ever disagree with the upstream pins.
echo "==> installing PyMuPDF + spaCy 3.8 + en_core_web_sm 3.8.0 (constrained by Horilla's requirements.txt)"
uv pip install --quiet --python "$VENV/bin/python" -r "$HERE/requirements.txt" -c "$SRC/requirements.txt"

# 4. Extract the parser functions verbatim into vendor/horilla_resume.py.
echo "==> extracting the parser from recruitment/views/views.py"
"$VENV/bin/python" "$HERE/extract.py" "$SRC" "$VENDOR/horilla_resume.py" "$COMMIT"

# 5. Smoke test: a one-page PDF with a large-font name and a contact line, built with PyMuPDF.
echo "==> smoke test"
"$VENV/bin/python" - "$HERE" <<'EOF'
import json, os, subprocess, sys, tempfile
import pymupdf
here = sys.argv[1]
doc = pymupdf.open()
page = doc.new_page()
page.insert_text((72, 80), "Jane Doe", fontsize=24)
page.insert_text((72, 110), "jane.doe@example.com | +1 415 555 0134 | Toronto, Canada", fontsize=10)
page.insert_text((72, 140), "Experience", fontsize=14)
path = os.path.join(tempfile.mkdtemp(), "smoke.pdf")
doc.save(path)
out = subprocess.run([sys.executable, os.path.join(here, "runner.py"), path],
                     capture_output=True, text=True, check=True).stdout
r = json.loads(out)
assert r["full_name"] == "Jane Doe", r
assert r["email_id"] == "jane.doe@example.com", r
assert r["phone_number"].replace(" ", "").replace("-", "") == "+14155550134", r
print("ok:", json.dumps(r))
EOF
echo "==> done. Runner: $VENV/bin/python $HERE/runner.py <file.pdf> [...]"
