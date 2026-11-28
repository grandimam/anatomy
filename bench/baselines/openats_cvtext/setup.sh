#!/usr/bin/env bash
# Sets up the OpenATS cv-text baseline: clones chamals3n4/OpenATS at a pinned commit
# into vendor/ (gitignored, sparse: only the backend's candidate module, its test
# helpers and the lockfile), installs unpdf at the version in OpenATS's
# pnpm-lock.yaml (plus esbuild-wasm for the build), bundles the cv-text module
# into vendor/dist/, and runs a smoke test.
#
#   bash bench/baselines/openats_cvtext/setup.sh
#   node bench/baselines/openats_cvtext/run.mjs some-resume.pdf
#
# Requires: git, node >= 24 (OpenATS backend "engines"), npm. Idempotent.
set -euo pipefail

REPO_URL="https://github.com/chamals3n4/OpenATS.git"
# Pinned: "docs: add a 1.0 announcement banner to the homepage (#209)", 2026-11-22
# (HEAD of main as of 2026-11-28, v1.0.0). cv-text last changed in 393a5fe (2026-10-13).
COMMIT="8f3f56ccbc17a354cb3ba861c193935351527702"
SPARSE=(backend/src/modules/candidate backend/tests/helpers)
CODE=backend/src/modules/candidate/cv-text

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

# The reader must be OpenATS's code exactly as committed.
if ! git -C "$SRC" diff --quiet HEAD -- "$CODE" backend/tests/helpers; then
  echo "error: $SRC/$CODE has local modifications; refusing to build" >&2
  git -C "$SRC" status --short -- "$CODE" >&2
  exit 1
fi

# The unpdf version in package.json must be the one OpenATS locks.
LOCKED="$(grep -A2 "^      unpdf:" "$SRC/pnpm-lock.yaml" | sed -n 's/^ *version: *//p' | head -1)"
cd "$HERE"
OURS="$(node -p 'require("./package.json").dependencies.unpdf')"
if [ "$LOCKED" != "$OURS" ]; then
  echo "error: OpenATS locks unpdf $LOCKED but package.json pins $OURS" >&2
  exit 1
fi

# 2. Runtime deps (unpdf has no dependencies of its own).
echo "==> installing runtime deps"
if [ -f package-lock.json ]; then
  npm ci --omit=optional --no-audit --no-fund --loglevel=error
else
  npm install --omit=optional --no-audit --no-fund --loglevel=error
fi

# 3. Bundle (TypeScript -> CommonJS, like the backend's own tsc build).
echo "==> building runner bundle"
node "$HERE/build.mjs"

# 4. Smoke test: a resume PDF built with the backend's own test helper.
echo "==> smoke test"
node "$HERE/run.mjs" --selftest 2>/dev/null \
  | node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const r=JSON.parse(s);
      console.log(`ok: sections ${r.sections}; email ${r.emails[0]}; level ${r.educationLevel}; ${r.experienceYears} years`);})'
echo "==> done. Runner: node $HERE/run.mjs <file.pdf> [...]"
