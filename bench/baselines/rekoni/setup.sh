#!/usr/bin/env bash
# Sets up the Rekoni baseline (Huly's resume parser, hcengineering/platform
# services/rekoni): fetches services/rekoni at a pinned commit into vendor/
# (gitignored) with a shallow, blobless, sparse fetch, installs the npm deps that
# Rekoni's parse path imports (at the versions in the monorepo's pnpm-lock.yaml),
# bundles the parser into vendor/dist/rekoni-parser.cjs, and runs a smoke test
# that replays Rekoni's own upstream unit tests against the bundle.
#
#   bash bench/baselines/rekoni/setup.sh
#   node bench/baselines/rekoni/run.mjs some-resume.pdf
#
# Requires: git, node >= 18, npm. Network: github.com and the npm registry only.
set -euo pipefail

REPO_URL="https://github.com/hcengineering/platform.git"
# Pinned: "Windows development support without WSL (#11061)", 2026-10-06, the most
# recent commit touching services/rekoni on `develop` as of 2026-11-28.
COMMIT="74e6e5d53d8c86a93854283dbd5410bdd54a2012"
SUBDIR="services/rekoni"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
SRC="$VENDOR/platform"
REKONI="$SRC/$SUBDIR"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required" >&2; exit 1; }; }
need git
need node
need npm
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
if [ "$NODE_MAJOR" -lt 18 ]; then
  echo "error: node >= 18 required (found $(node --version))" >&2
  exit 1
fi

# 1. Fetch only services/rekoni at the pinned commit: depth 1 (no history),
#    blob:none (file contents fetched lazily, only for the sparse paths), cone-mode
#    sparse checkout of one directory. About 6 MB instead of the whole monorepo.
mkdir -p "$VENDOR"
if [ ! -d "$SRC/.git" ]; then
  echo "==> initialising sparse checkout of $REPO_URL ($SUBDIR)"
  rm -rf "$SRC"
  git init --quiet "$SRC"
  git -C "$SRC" remote add origin "$REPO_URL"
fi
git -C "$SRC" sparse-checkout set --cone "$SUBDIR"
if ! git -C "$SRC" cat-file -e "$COMMIT^{commit}" 2>/dev/null; then
  echo "==> fetching $COMMIT"
  git -C "$SRC" fetch --quiet --depth 1 --filter=blob:none origin "$COMMIT"
fi
git -C "$SRC" -c advice.detachedHead=false checkout --quiet --detach "$COMMIT"
echo "==> Rekoni at $(git -C "$SRC" rev-parse HEAD) ($SUBDIR)"

# Rekoni's code must be exactly as committed.
if ! git -C "$SRC" diff --quiet HEAD -- "$SUBDIR"; then
  echo "error: $REKONI has local modifications; refusing to build" >&2
  git -C "$SRC" status --short -- "$SUBDIR" >&2
  exit 1
fi

# 2. Runtime deps. Optional deps are NOT omitted: sharp's prebuilt libvips binary
#    (@img/sharp-<platform>) is an optional dependency, and Rekoni's PDF path calls
#    sharp for every embedded image.
echo "==> installing runtime deps"
cd "$HERE"
if [ -f package-lock.json ]; then
  npm ci --no-audit --no-fund --loglevel=error
else
  npm install --no-audit --no-fund --loglevel=error
fi

# 3. Bundle the parser (TypeScript -> one CommonJS file, upstream's esbuild settings).
echo "==> building runner bundle"
node "$HERE/build.mjs"

# 4. Smoke test: Rekoni's own unit tests (src/__tests__/demo.test.ts, hh.test.ts,
#    docx.smoke.test.ts) replayed against the bundle through the runner.
echo "==> smoke test"
node "$HERE/smoke.mjs"
echo "==> done. Runner: node $HERE/run.mjs <file.pdf|file.docx> [...]"
