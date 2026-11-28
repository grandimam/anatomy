#!/usr/bin/env bash
# Builds the isolated environment for the pyresparser baseline:
#   bench/baselines/pyresparser/.venv   (gitignored)  Python 3.8 + spaCy 2.3.9 + pyresparser 1.0.6
#                                                     + en_core_web_sm 2.3.1 + NLTK stopwords/words
#
#   bash bench/baselines/pyresparser/setup.sh
#   bench/baselines/pyresparser/.venv/bin/python bench/baselines/pyresparser/runner.py resume.pdf
#
# Requires: uv (it downloads CPython 3.8 if needed). Override the interpreter with
# PYRESPARSER_PYTHON=3.9 (3.7-3.9 should work; 3.8 is what was verified).
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HERE/.venv"
PY="${PYRESPARSER_PYTHON:-3.8}"

command -v uv >/dev/null 2>&1 || { echo "error: 'uv' is required" >&2; exit 1; }

if [ ! -x "$VENV/bin/python" ]; then
  echo "==> creating $VENV (Python $PY)"
  # --no-project: the repo's pyproject requires Python >= 3.10; this venv is separate.
  uv venv --no-project --python "$PY" "$VENV"
fi

echo "==> installing pyresparser + spaCy 2.x"
uv pip install --python "$VENV/bin/python" -r "$HERE/requirements.txt"

echo "==> downloading NLTK data (stopwords, words) into the venv"
"$VENV/bin/python" -m nltk.downloader -q -d "$VENV/nltk_data" stopwords words

echo "==> smoke test"
"$VENV/bin/python" -W ignore - <<'EOF'
import os, warnings
warnings.filterwarnings("ignore")
import spacy, en_core_web_sm, pyresparser
from pyresparser import utils
nlp = spacy.load("en_core_web_sm")
custom = spacy.load(os.path.dirname(os.path.abspath(pyresparser.__file__)))
doc = custom("John Smith\nSoftware Engineer at Google\nB.Tech in Computer Science")
print("ok: spaCy", spacy.__version__, "| custom NER labels:", sorted({e.label_ for e in doc.ents}) or "(none)")
EOF
echo "==> done. Runner: $VENV/bin/python $HERE/runner.py <file.pdf|file.docx> [...]"
