#!/usr/bin/env node
// Command-line runner for OpenATS's deterministic CV reader (unmodified):
// backend/src/modules/candidate/cv-text, called the way the backend's cv-extract
// queue worker (backend/src/queues/cv-extract/worker.ts) calls it:
//
//   const file = await r2Service.getResume(resumeKey);      // a Buffer
//   const cv = await extractCvTextWithTimeout(file);        // own thread, 30 s limit
//   await cvTextService.save(candidateId, resumeKey, cv);   // stores cv.* and cv.profile.*
//
// Here the Buffer comes from disk instead of object storage, and the ExtractedCv is
// printed instead of stored.
//
//   node run.mjs a.pdf            -> prints the ExtractedCv as (indented) JSON
//   node run.mjs a.pdf b.pdf ...  -> one JSON object per line (JSONL), in order;
//                                   a file that fails prints {"path", "error"}
//   node run.mjs --serve          -> long-lived mode used by bench/adapters/openats_cvtext.py:
//                                   one path per stdin line in, one line out per path:
//                                   {"ok": true, "cv": {...}} or {"ok": false, "error": "...", "name": "..."}
//   node run.mjs --selftest       -> smoke test on a PDF built by the backend's own test helper
//
// Requires the bundle built by setup.sh (vendor/dist/cvtext.cjs).
import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

// stdout carries only our JSON. pdf.js (inside unpdf) prints warnings with
// console.log, and output from the extraction thread is piped into this
// process's stdout by Node, so every other write goes to stderr.
const writeStdout = process.stdout.write.bind(process.stdout);
process.stdout.write = (chunk, encoding, cb) => process.stderr.write(chunk, encoding, cb);
console.log = console.error;
console.info = console.error;
console.debug = console.error;

const here = path.dirname(fileURLToPath(import.meta.url));
const bundle = path.join(here, "vendor", "dist", "cvtext.cjs");
if (!fs.existsSync(bundle)) {
  console.error(`OpenATS cv-text bundle not found at ${bundle}; run bench/baselines/openats_cvtext/setup.sh`);
  process.exit(2);
}
const cvtext = createRequire(import.meta.url)(bundle);

const parseFile = async (p) => {
  const abs = path.resolve(p);
  if (!fs.existsSync(abs)) throw new Error(`no such file: ${abs}`);
  return await cvtext.extractCvTextWithTimeout(fs.readFileSync(abs));
};

const errName = (e) => (e instanceof cvtext.UnreadableCvError ? "UnreadableCvError" : e?.name || "Error");
const errText = (e) =>
  e && typeof e === "object" ? `${errName(e)}: ${e.message}\n${e.stack || ""}` : String(e);
const writeLine = (obj, indent) =>
  new Promise((resolve) => {
    if (writeStdout(JSON.stringify(obj, null, indent) + "\n")) resolve();
    else process.stdout.once("drain", resolve);
  });

async function selftest() {
  // A small resume laid out with the backend's own PDF test helper
  // (backend/tests/helpers/pdf.ts), so no binary fixture is needed.
  const lines = [
    "Jane Doe",
    "jane.doe@example.com | +1 (415) 555-0134 | linkedin.com/in/janedoe",
    "Summary",
    "Backend engineer with eight years of experience building payment systems.",
    "Experience",
    "Senior Software Engineer, Stripe",
    "Mar 2021 - Present",
    "- Led the migration of the ledger service.",
    "Software Engineer, Square",
    "Jan 2017 - Feb 2021",
    "Education",
    "University of Michigan",
    "B.S. in Computer Science, 2013 - 2017",
    "Skills",
    "Python, Go, PostgreSQL, Kubernetes, Terraform, Docker, Redis, Kafka",
  ];
  const pdf = cvtext.buildPdf([lines.map((text, i) => ({ text, x: 50, y: 780 - i * 16 }))]);
  const cv = await cvtext.extractCvTextWithTimeout(pdf);
  const p = cv.profile;
  const keys = (p?.sections ?? []).map((s) => s.key).join(",");
  const problems = [];
  if (cv.status !== "done") problems.push(`status ${cv.status}`);
  if (keys !== "header,summary,experience,education,skills") problems.push(`sections ${keys}`);
  if (p?.contacts.emails[0] !== "jane.doe@example.com") problems.push(`emails ${p?.contacts.emails}`);
  if (!p?.contacts.links.includes("linkedin.com/in/janedoe")) problems.push(`links ${p?.contacts.links}`);
  if (p?.educationLevel !== "bachelor") problems.push(`educationLevel ${p?.educationLevel}`);
  if (!(p?.experienceYears > 8)) problems.push(`experienceYears ${p?.experienceYears}`);
  if (problems.length) {
    console.error("smoke test failed:", problems.join("; "));
    process.exit(1);
  }
  await writeLine({
    ok: true,
    sections: keys,
    emails: p.contacts.emails,
    phones: p.contacts.phones,
    links: p.contacts.links,
    educationLevel: p.educationLevel,
    experienceYears: p.experienceYears,
  });
}

const args = process.argv.slice(2);
if (args[0] === "--serve") {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) {
    const p = line.trim();
    if (!p) continue;
    try {
      await writeLine({ ok: true, cv: await parseFile(p) });
    } catch (e) {
      await writeLine({ ok: false, name: errName(e), error: errText(e) });
    }
  }
} else if (args[0] === "--selftest") {
  await selftest();
} else if (args.length === 0 || args[0] === "-h" || args[0] === "--help") {
  console.error("usage: node run.mjs <file.pdf> [more.pdf ...] | node run.mjs --serve | node run.mjs --selftest");
  process.exit(args.length === 0 ? 2 : 0);
} else {
  let failed = 0;
  for (const p of args) {
    try {
      await writeLine(await parseFile(p), args.length === 1 ? 2 : undefined);
    } catch (e) {
      failed++;
      await writeLine({ path: p, name: errName(e), error: errText(e) });
    }
  }
  process.exitCode = failed ? 1 : 0;
}
