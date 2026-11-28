#!/usr/bin/env node
// Command-line runner for OpenResume's own resume parser (unmodified).
//
//   node run.mjs a.pdf            -> prints OpenResume's Resume object as (indented) JSON
//   node run.mjs a.pdf b.pdf ...  -> one JSON object per line (JSONL), in order;
//                                   a file that fails prints {"path", "error"}
//   node run.mjs --serve          -> long-lived mode used by bench/adapters/openresume.py:
//                                   reads one PDF path per stdin line and writes one
//                                   line per path: {"ok": true, "resume": {...}} or
//                                   {"ok": false, "error": "..."}
//
// Requires the bundle built by setup.sh (vendor/dist/openresume-parser.cjs).
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";

// pdf.js prints its warnings with console.log ("Warning: ..."). Route all console
// output to stderr so stdout carries only JSON. This does not affect parsing.
console.log = console.error;
console.info = console.error;
console.debug = console.error;

const here = path.dirname(fileURLToPath(import.meta.url));
const bundle = path.join(here, "vendor", "dist", "openresume-parser.cjs");
if (!fs.existsSync(bundle)) {
  console.error(`OpenResume bundle not found at ${bundle}; run bench/baselines/openresume/setup.sh`);
  process.exit(2);
}
const { parseResumeFromPdf } = createRequire(import.meta.url)(bundle);

// The web app passes a blob: URL to parseResumeFromPdf (-> pdfjs.getDocument).
// The Node analogue is a file: URL, which pdf.js reads with fs.
const parseFile = async (p) => {
  const abs = path.resolve(p);
  if (!fs.existsSync(abs)) throw new Error(`no such file: ${abs}`);
  return await parseResumeFromPdf(pathToFileURL(abs).href);
};

const errText = (e) =>
  e && typeof e === "object" ? `${e.name || "Error"}: ${e.message}\n${e.stack || ""}` : String(e);
const writeLine = (obj, indent) =>
  new Promise((resolve) => {
    if (process.stdout.write(JSON.stringify(obj, null, indent) + "\n")) resolve();
    else process.stdout.once("drain", resolve);
  });

const args = process.argv.slice(2);
if (args[0] === "--serve") {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) {
    const p = line.trim();
    if (!p) continue;
    try {
      await writeLine({ ok: true, resume: await parseFile(p) });
    } catch (e) {
      await writeLine({ ok: false, error: errText(e) });
    }
  }
} else if (args.length === 0 || args[0] === "-h" || args[0] === "--help") {
  console.error("usage: node run.mjs <file.pdf> [more.pdf ...] | node run.mjs --serve");
  process.exit(args.length === 0 ? 2 : 0);
} else {
  let failed = 0;
  for (const p of args) {
    try {
      const resume = await parseFile(p);
      await writeLine(resume, args.length === 1 ? 2 : undefined);
    } catch (e) {
      failed++;
      await writeLine({ path: p, error: errText(e) });
    }
  }
  process.exitCode = failed ? 1 : 0;
}
