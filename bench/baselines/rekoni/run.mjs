#!/usr/bin/env node
// Command-line runner for Huly's Rekoni resume parser (unmodified).
//
//   node run.mjs a.pdf            -> prints Rekoni's ReconiDocument as (indented) JSON,
//                                   i.e. exactly what POST /recognize would respond with
//   node run.mjs a.pdf b.docx ... -> one JSON object per line (JSONL), in order;
//                                   a file that fails prints {"path", "error"}
//   node run.mjs --serve          -> long-lived mode used by bench/adapters/rekoni.py:
//                                   reads one file path per stdin line and writes one
//                                   line per path: {"ok": true, "resume": {...}} or
//                                   {"ok": false, "error": "..."}
//
// Each file goes through the same code path as an upload to Rekoni's /recognize
// endpoint from Huly's UI (see entry.mjs): PDFs (by MIME type) go to extractDocument()
// with podbor.io / HeadHunter / LinkedIn / generic format detection; anything else goes
// through Rekoni's text extractors and then parseGenericResume().
//
// Requires the bundle built by setup.sh (vendor/dist/rekoni-parser.cjs).
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

// pdf.js and Rekoni's extractors print with console.log. Route all console output to
// stderr so stdout carries only JSON. This does not affect parsing.
console.log = console.error;
console.info = console.error;
console.debug = console.error;
console.warn = console.error;

const here = path.dirname(fileURLToPath(import.meta.url));
const bundle = path.join(here, "vendor", "dist", "rekoni-parser.cjs");
if (!fs.existsSync(bundle)) {
  console.error(`Rekoni bundle not found at ${bundle}; run bench/baselines/rekoni/setup.sh`);
  process.exit(2);
}

// Resolve user paths first, then work from this directory: extractpdf.ts passes pdf.js
// the cwd-relative paths './node_modules/pdfjs-dist/cmaps/' and '.../standard_fonts/',
// which in upstream's Docker image resolve against the app directory.
const args = process.argv.slice(2);
const callerCwd = process.cwd();
const files = args.filter((a) => !a.startsWith("--")).map((p) => path.resolve(callerCwd, p));
process.chdir(here);
const { recognizeFile } = createRequire(import.meta.url)(bundle);

const parseFile = async (abs) => {
  if (!fs.existsSync(abs)) throw new Error(`no such file: ${abs}`);
  return await recognizeFile(abs);
};

const errText = (e) =>
  e && typeof e === "object" ? `${e.name || "Error"}: ${e.message}\n${e.stack || ""}` : String(e);
const writeLine = (obj, indent) =>
  new Promise((resolve) => {
    if (process.stdout.write(JSON.stringify(obj, null, indent) + "\n")) resolve();
    else process.stdout.once("drain", resolve);
  });

// Rekoni's server logs and survives unhandled rejections (server.ts); the runner
// reports the current file as failed instead of crashing.
process.on("unhandledRejection", (e) => console.error("unhandledRejection:", e));

if (args[0] === "--serve") {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) {
    const p = line.trim();
    if (!p) continue;
    try {
      await writeLine({ ok: true, resume: await parseFile(path.resolve(callerCwd, p)) });
    } catch (e) {
      await writeLine({ ok: false, error: errText(e) });
    }
  }
} else if (args.length === 0 || args[0] === "-h" || args[0] === "--help") {
  console.error("usage: node run.mjs <file.pdf|file.docx> [more ...] | node run.mjs --serve");
  process.exit(args.length === 0 ? 2 : 0);
} else {
  let failed = 0;
  for (const p of files) {
    try {
      const resume = await parseFile(p);
      await writeLine(resume, files.length === 1 ? 2 : undefined);
    } catch (e) {
      failed++;
      await writeLine({ path: p, error: errText(e) });
    }
  }
  process.exitCode = failed ? 1 : 0;
}
