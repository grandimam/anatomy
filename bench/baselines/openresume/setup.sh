#!/usr/bin/env bash
# Sets up the OpenResume baseline: clones OpenResume at a pinned commit into
# vendor/ (gitignored), installs the minimal runtime (pdfjs-dist + @reduxjs/toolkit at
# the versions in OpenResume's own package-lock.json, plus esbuild-wasm for the build),
# and bundles OpenResume's parser into vendor/dist/openresume-parser.cjs.
#
#   bash bench/baselines/openresume/setup.sh
#   node bench/baselines/openresume/run.mjs some-resume.pdf
#
# Requires: git, node >= 18, npm.
set -euo pipefail

REPO_URL="https://github.com/xitanggg/open-resume.git"
# Pinned: "Fix scrollbar-thumb-gray override issue", 2024-10-29 (HEAD of main as of 2026-11-28).
COMMIT="4f8255a2c763479837f69f1dccf2a3338730cd79"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
SRC="$VENDOR/open-resume"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required" >&2; exit 1; }; }
need git
need node
need npm
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
if [ "$NODE_MAJOR" -lt 18 ]; then
  echo "error: node >= 18 required (found $(node --version))" >&2
  exit 1
fi

# 1. Clone OpenResume at the pinned commit.
mkdir -p "$VENDOR"
if [ ! -d "$SRC/.git" ]; then
  echo "==> cloning $REPO_URL"
  git clone --quiet --filter=blob:none --no-checkout "$REPO_URL" "$SRC"
fi
if ! git -C "$SRC" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
  git -C "$SRC" fetch --quiet origin
fi
git -C "$SRC" -c advice.detachedHead=false checkout --quiet --detach "$COMMIT"
echo "==> OpenResume at $(git -C "$SRC" rev-parse HEAD)"

# The parser must be OpenResume's code exactly as committed.
if ! git -C "$SRC" diff --quiet HEAD -- src/app/lib; then
  echo "error: $SRC/src/app/lib has local modifications; refusing to build" >&2
  git -C "$SRC" status --short -- src/app/lib >&2
  exit 1
fi

# 2. Minimal runtime deps. --omit=optional skips pdfjs-dist's optional native
#    `canvas` package, which text extraction does not need.
echo "==> installing runtime deps"
cd "$HERE"
if [ -f package-lock.json ]; then
  npm ci --omit=optional --no-audit --no-fund --loglevel=error
else
  npm install --omit=optional --no-audit --no-fund --loglevel=error
fi

# 3. Bundle the parser (TypeScript + `lib/...` path aliases -> one CommonJS file).
echo "==> building runner bundle"
node "$HERE/build.mjs"

# 4. Smoke test on OpenResume's own example resume.
echo "==> smoke test"
node "$HERE/run.mjs" "$SRC/public/resume-example/openresume-resume.pdf" 2>/dev/null \
  | node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{const r=JSON.parse(s);
      if(r.profile.name!=="John Doe") {console.error("smoke test failed:", r.profile); process.exit(1);}
      console.log(`ok: parsed "${r.profile.name}" with ${r.workExperiences.length} work experiences`);})'
echo "==> done. Runner: node $HERE/run.mjs <file.pdf> [...]"
