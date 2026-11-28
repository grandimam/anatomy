#!/usr/bin/env bash
# Sets up the OpenATS Gemini baseline: clones chamals3n4/OpenATS at a pinned commit
# into vendor/ (gitignored, sparse: the backend's candidate module, its test helpers
# and the lockfile), installs @google/genai and its dependencies at the versions in
# OpenATS's pnpm-lock.yaml (plus esbuild-wasm for the build), bundles
# ParsedCvWithGemini() into vendor/dist/gemini.cjs, and runs an OFFLINE smoke test
# against a local stub of the Gemini API. It never contacts Google.
#
#   bash bench/baselines/openats_gemini/setup.sh
#   GEMINI_API_KEY=... node bench/baselines/openats_gemini/run.mjs some-resume.pdf   # real call, costs money
#
# Requires: git, node >= 24 (OpenATS backend "engines"), npm. Idempotent.
set -euo pipefail

REPO_URL="https://github.com/chamals3n4/OpenATS.git"
# Pinned: "docs: add a 1.0 announcement banner to the homepage (#209)", 2026-11-22
# (HEAD of main as of 2026-11-28, v1.0.0). Same commit as the openats_cvtext baseline.
COMMIT="8f3f56ccbc17a354cb3ba861c193935351527702"
SPARSE=(backend/src/modules/candidate backend/tests/helpers)
CODE=backend/src/modules/candidate/cv-analysis.service.ts

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
SRC="$VENDOR/OpenATS"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required" >&2; exit 1; }; }
need git
need node
need npm
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
if [ "$NODE_MAJOR" -lt 24 ]; then
  echo "error: node >= 24 required by the OpenATS backend (found $(node --version))" >&2
  exit 1
fi

# 1. Clone OpenATS at the pinned commit (sparse; cone mode also brings the files at the
#    repo root and in backend/, e.g. LICENSE, pnpm-lock.yaml, backend/package.json).
mkdir -p "$VENDOR"
if [ ! -d "$SRC/.git" ]; then
  echo "==> cloning $REPO_URL"
  git clone --quiet --filter=blob:none --no-checkout "$REPO_URL" "$SRC"
fi
git -C "$SRC" sparse-checkout set --cone "${SPARSE[@]}"
if ! git -C "$SRC" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
  git -C "$SRC" fetch --quiet origin
fi
git -C "$SRC" -c advice.detachedHead=false checkout --quiet --detach "$COMMIT"
echo "==> OpenATS at $(git -C "$SRC" rev-parse HEAD)"

# The parser must be OpenATS's code exactly as committed.
if ! git -C "$SRC" diff --quiet HEAD -- "$CODE" backend/tests/helpers; then
  echo "error: $SRC/$CODE has local modifications; refusing to build" >&2
  git -C "$SRC" status --short -- "$CODE" >&2
  exit 1
fi

# The @google/genai version in package.json must be the one OpenATS locks.
LOCKED="$(grep -A2 "^      '@google/genai':" "$SRC/pnpm-lock.yaml" | sed -n 's/^ *version: *\([^(]*\).*/\1/p' | head -1)"
cd "$HERE"
OURS="$(node -p 'require("./package.json").dependencies["@google/genai"]')"
if [ "$LOCKED" != "$OURS" ]; then
  echo "error: OpenATS locks @google/genai $LOCKED but package.json pins $OURS" >&2
  exit 1
fi

# 2. Runtime deps. package-lock.json (with the overrides in package.json) reproduces
#    the transitive versions in OpenATS's pnpm-lock.yaml. --omit=peer skips the SDK's
#    optional @modelcontextprotocol/sdk peer, which the parser does not use.
echo "==> installing runtime deps"
if [ -f package-lock.json ]; then
  npm ci --omit=optional --omit=peer --no-audit --no-fund --loglevel=error
else
  npm install --omit=optional --omit=peer --no-audit --no-fund --loglevel=error
fi

# 3. Bundle.
echo "==> building runner bundle"
node "$HERE/build.mjs"

# 4. Offline smoke test: upstream code + the real SDK, answered by a local stub.
echo "==> smoke test (offline, local stub server)"
node "$HERE/run.mjs" --selftest 2>/dev/null \
  | node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const r=JSON.parse(s);
      console.log(`ok: POST ${r.url}, prompt ${r.promptChars} chars + inline PDF; parsed ${r.parsed.listedSkills.length} listed skills, ${r.parsed.certifications.length} certification(s)`);})'
echo "==> done. Runner (needs GEMINI_API_KEY; real calls cost money): node $HERE/run.mjs <file.pdf> [...]"
