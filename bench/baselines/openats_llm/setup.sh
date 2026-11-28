#!/usr/bin/env bash
# Sets up the academy-ux/openats ("Source") baseline: clones the repo at a pinned commit
# into vendor/ (gitignored, sparse: src/server/{text,ocr,resume-parse}, the files
# directly in src/ and src/server/, the resume-parse cron route and docs/), installs
# unpdf, pdfjs-dist, tesseract.js (+ English data), word-extractor at the versions in
# its package-lock.json (plus esbuild-wasm for the build), bundles the code into
# vendor/dist/openats-llm.mjs, and runs an OFFLINE smoke test of text extraction and
# OCR on openats's own test fixtures. No LLM is called.
#
#   bash bench/baselines/openats_llm/setup.sh
#   node bench/baselines/openats_llm/run.mjs --text resume.pdf          # extraction only, offline
#   GROQ_API_KEY=... node bench/baselines/openats_llm/run.mjs resume.pdf # full parse, real LLM call
#
# Requires: git, node >= 20, npm. Idempotent. License: openats is AGPL-3.0; its code
# stays in vendor/ (gitignored) and is only run, never copied into this repository.
set -euo pipefail

REPO_URL="https://github.com/academy-ux/openats.git"   # formerly adamperlis/openats
# Pinned: "Source: the open-source ATS", 2026-09-26 (the repository's only commit; HEAD
# of main as of 2026-11-28).
COMMIT="b407837adcedc51e0b2fd8e8f45c7c82c6ac463d"
SPARSE=(src/server/text src/server/ocr src/server/resume-parse src/app/api/cron/resume-parse docs)
CODE=(src/server/text src/server/ocr src/server/resume-parse src/server/resume.ts)

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENDOR="$HERE/vendor"
SRC="$VENDOR/openats"

need() { command -v "$1" >/dev/null 2>&1 || { echo "error: '$1' is required" >&2; exit 1; }; }
need git
need node
need npm
NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
if [ "$NODE_MAJOR" -lt 20 ]; then
  echo "error: node >= 20 required (found $(node --version))" >&2
  exit 1
fi

# 1. Clone at the pinned commit (sparse; cone mode also brings the files directly in
#    the repo root, src/ and src/server/: package.json, package-lock.json, tsconfig.json,
#    LICENSE, src/server/resume.ts ...).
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
echo "==> openats at $(git -C "$SRC" rev-parse HEAD)"

# The code must be openats's exactly as committed.
if ! git -C "$SRC" diff --quiet HEAD -- "${CODE[@]}"; then
  echo "error: $SRC has local modifications; refusing to build" >&2
  git -C "$SRC" status --short -- "${CODE[@]}" >&2
  exit 1
fi

# Our pins must be the versions openats's package.json pins exactly.
cd "$HERE"
node -e '
  const up = require(process.argv[1]).dependencies, ours = require("./package.json").dependencies;
  const bad = Object.keys(ours).filter((k) => up[k] !== ours[k]);
  if (bad.length) { console.error("error: version mismatch with openats package.json: " + bad.map((k) => `${k} ${ours[k]} vs ${up[k]}`).join(", ")); process.exit(1); }
' "$SRC/package.json"

# 2. Runtime deps. package-lock.json reproduces the versions in openats's own
#    package-lock.json. --omit=optional skips pdfjs-dist's optional native
#    @napi-rs/canvas (rendering only; openats's OCR page scan stubs DOMMatrix itself).
#    --ignore-scripts skips tesseract.js's opencollective-postinstall banner.
echo "==> installing runtime deps (tesseract.js-core and pdfjs-dist are ~90 MB)"
if [ -f package-lock.json ]; then
  npm ci --omit=optional --ignore-scripts --no-audit --no-fund --loglevel=error
else
  npm install --omit=optional --ignore-scripts --no-audit --no-fund --loglevel=error
fi

# 3. Bundle.
echo "==> building runner bundle"
node "$HERE/build.mjs"

# 4. Offline smoke test on openats's own fixtures and the expectations of its own tests
#    (src/server/text/__tests__/pdf.test.ts, formats.test.ts, src/server/ocr/__tests__/ocr.test.ts).
echo "==> smoke test (text extraction + OCR, offline)"
FIX="$SRC/src/server/text/__tests__/fixtures"
node "$HERE/run.mjs" --text "$FIX/resume.pdf" "$FIX/resume.docx" "$SRC/src/server/ocr/__tests__/fixtures/scan-letter.pdf" 2>/dev/null \
  | node -e 'let s="";process.stdin.on("data",d=>s+=d).on("end",()=>{
      const [pdf, docx, scan] = s.trim().split("\n").map((l) => JSON.parse(l));
      const fail = (m) => { console.error("smoke test failed: " + m); process.exit(1); };
      for (const t of ["Rowan Q. Testperson", "rowan.testperson@example.test", "+1 555 010 4477"])
        if (!(pdf.text || "").includes(t)) fail(`resume.pdf lacks ${t}`);
      if (docx.textStatus !== "OK" || !(docx.text || "").includes("Rowan")) fail("resume.docx not read");
      if (scan.textStatus !== "EMPTY" || scan.ocr?.status !== "OK" || !scan.text.includes("ROWAN Q. TESTPERSON")) fail(`scan: ${JSON.stringify(scan.ocr)}`);
      console.log(`ok: resume.pdf ${pdf.text.length} chars; resume.docx ${docx.text.length} chars; scan-letter.pdf text EMPTY -> OCR ${scan.ocr.status} (confidence ${Math.round(scan.ocr.confidence)})`);
    })'
echo "==> done. Runner: node $HERE/run.mjs [--text] <file> [...]   (parsing needs RESUME_PARSER_BASE_URL / RESUME_PARSER_API_KEY / GROQ_API_KEY)"
