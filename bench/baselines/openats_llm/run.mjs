#!/usr/bin/env node
// Command-line runner for academy-ux/openats's resume pipeline (unmodified code from
// vendor/openats, bundled by build.mjs). It makes, for one file, the calls the app's
// database-driven steps make for a resume uploaded through the careers page:
//
//   1. apply   src/server/applications.ts:64-65
//              extractText({ data, source: 'apply', timeoutMs: 5000 }); ENCRYPTED is refused.
//   2. backfill src/server/resume-text.ts:36,139 (the resume-text cron)
//              a FAILED extraction is retried with extractText({ data, source: 'backfill',
//              timeoutMs: 20_000 }), up to MAX_TEXT_ATTEMPTS attempts in all.
//   3. OCR     src/server/resume-ocr.ts:41,136-137 (the ocr cron)
//              text status EMPTY or UNSUPPORTED (OCR_TEXT_STATUSES): ocrDocument(data,
//              { engine, timeoutMs: 60_000, source: 'backfill' }) with one engine per run
//              (createOcrEngine()), FAILED retried up to MAX_OCR_ATTEMPTS.
//   4. parse   src/server/resume-parse/run.ts:58,148,483-502 (the resume-parse cron)
//              only for a file whose apply-time text status was OK, FAILED or EMPTY
//              (parseQueueFields), and only once it has text:
//                cfg     = resumeParserConfig(process.env)
//                text    = sanitizeResumeText(resumeText, cfg.maxChars)
//                result  = await completeResumeJson(cfg, text, { deadline: now + 240_000 })
//                profile = validateParsedResume(result.raw, text).profile
//
// What is left out is bookkeeping: claiming rows, leases, daily limits, the 15-minute
// retry schedule of the crons, the self-tests, and fillContactFromResume() (it copies
// a few fields onto the candidate; the parsed profile itself is what is stored).
//
// Extraction runs as in production: text in the app's extraction worker thread
// (text/host.ts: 256 MB heap, RSS watchdog, per-job timeout), the OCR page scan in its
// own worker thread (ocr/pages-host.ts), Tesseract in tesseract.js's thread. build.mjs
// compiles the two worker files the way Next.js's bundler does.
//
//   node run.mjs --text a.pdf [b.docx ...]  -> steps 1-3 only: the text the parser would
//                                             get, one JSON line per file. No LLM call.
//   node run.mjs --config                   -> describeResumeParser(): is parsing on, which
//                                             provider/model (never the key). No network.
//   node run.mjs a.pdf [b.pdf ...]          -> steps 1-4, printed as JSON / JSONL
//   node run.mjs --serve                    -> long-lived mode used by bench/adapters/openats_llm.py:
//                                             one path per stdin line in, one line out:
//                                             {"ok": true, "profile": {...}, ...} or {"ok": false, "error": "..."}
//
// Step 4 needs RESUME_PARSER_BASE_URL and/or RESUME_PARSER_API_KEY / GROQ_API_KEY
// (see docs/resume-parsing.md); without them it reports that parsing is off.
import fs from "node:fs";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath, pathToFileURL } from "node:url";

// stdout carries only our JSON.
const writeStdout = process.stdout.write.bind(process.stdout);
process.stdout.write = (chunk, encoding, cb) => process.stderr.write(chunk, encoding, cb);
console.log = console.error;
console.info = console.error;
console.debug = console.error;

const here = path.dirname(fileURLToPath(import.meta.url));
const bundle = path.join(here, "vendor", "dist", "openats-llm.mjs");
if (!fs.existsSync(bundle)) {
  console.error(`openats bundle not found at ${bundle}; run bench/baselines/openats_llm/setup.sh`);
  process.exit(2);
}
// pdf.ts and ocr/engine.ts find pdfjs-dist, tesseract.js and the language data from
// the working directory (as the app does from its root): it must be this folder.
// Paths given on the command line stay relative to where the runner was started.
const callerCwd = process.cwd();
const resolvePath = (p) => path.resolve(callerCwd, p);
process.chdir(here);
const O = await import(pathToFileURL(bundle).href);

const APPLY_TIMEOUT_MS = 5_000; // applications.ts:64
const BACKFILL_TIMEOUT_MS = 20_000; // resume-text.ts:36 FILE_TIMEOUT_MS
const OCR_FILE_TIMEOUT_MS = 60_000; // resume-ocr.ts:41
const RESUME_PARSE_BUDGET_MS = 240_000; // resume-parse/run.ts:58
const PARSE_QUEUED = new Set(["OK", "FAILED", "EMPTY"]); // resume-parse/run.ts:148

let engine = null; // one Tesseract engine per run, as resume-ocr.ts:136
const ocrEngine = () => (engine ??= O.createOcrEngine());

class PipelineError extends Error {
  constructor(code, message) {
    super(message);
    this.name = "PipelineError";
    this.code = code;
  }
}

/** Steps 1-3: the resume text the parser would read, as the app would store it. */
async function resumeText(data) {
  const attempts = [];
  let extracted = await O.extractText({ data, source: "apply", timeoutMs: APPLY_TIMEOUT_MS });
  attempts.push(extracted.status);
  const applyStatus = extracted.status;
  if (applyStatus === "ENCRYPTED") {
    throw new PipelineError("encrypted", "The document is password-protected (the careers page refuses it)");
  }
  while (extracted.status === "FAILED" && attempts.length < O.MAX_TEXT_ATTEMPTS) {
    extracted = await O.extractText({ data, source: "backfill", timeoutMs: BACKFILL_TIMEOUT_MS });
    attempts.push(extracted.status);
  }
  const out = {
    format: extracted.format,
    textStatus: extracted.status,
    textAttempts: attempts,
    applyStatus,
    links: extracted.links,
    pages: extracted.pages ?? null,
    ocr: null,
    text: extracted.text,
  };
  if (!out.text && O.OCR_TEXT_STATUSES.includes(extracted.status)) {
    let r;
    let tries = 0;
    do {
      r = await O.ocrDocument(data, { engine: ocrEngine(), timeoutMs: OCR_FILE_TIMEOUT_MS, source: "backfill" });
      tries++;
    } while (r.status === "FAILED" && tries < O.MAX_OCR_ATTEMPTS);
    out.ocr = { status: r.status, confidence: r.confidence, pages: r.pages, error: r.error ?? null, attempts: tries };
    if (r.text) out.text = r.text;
  }
  return out;
}

/** Steps 1-4. */
async function parseFile(p) {
  const abs = resolvePath(p);
  if (!fs.existsSync(abs)) throw new Error(`no such file: ${abs}`);
  const cfg = O.resumeParserConfig(process.env);
  if (cfg.state !== "on") {
    throw new PipelineError(
      `parser_${cfg.state}`,
      cfg.state === "off"
        ? "Resume parsing is off: set RESUME_PARSER_BASE_URL and/or RESUME_PARSER_API_KEY / GROQ_API_KEY"
        : `Resume parsing is misconfigured: ${cfg.reason}`,
    );
  }
  const got = await resumeText(new Uint8Array(fs.readFileSync(abs)));
  if (!PARSE_QUEUED.has(got.applyStatus)) {
    throw new PipelineError("not_queued", `Not queued for parsing: text status ${got.applyStatus}`);
  }
  if (!got.text) {
    throw new PipelineError(
      "no_text",
      `No resume text (text ${got.textStatus}${got.ocr ? `, OCR ${got.ocr.status}${got.ocr.error ? ` ${got.ocr.error}` : ""}` : ""})`,
    );
  }
  const text = O.sanitizeResumeText(got.text, cfg.maxChars);
  let result;
  try {
    result = await O.completeResumeJson(cfg, text, { deadline: Date.now() + RESUME_PARSE_BUDGET_MS });
  } catch (e) {
    if (e instanceof O.ResumeParseError) {
      throw new PipelineError(e.code, `${e.code}${e.status ? ` (HTTP ${e.status})` : ""} after ${e.calls} call(s)`);
    }
    throw e;
  }
  const { profile, empty } = O.validateParsedResume(result.raw, text);
  return {
    profile,
    empty,
    model: cfg.model,
    host: cfg.host,
    mode: result.mode,
    calls: result.calls,
    salvaged: result.salvaged,
    usage: result.usage,
    ms: result.ms,
    format: got.format,
    textStatus: got.textStatus,
    ocr: got.ocr,
    sentChars: text.length,
  };
}

const errText = (e) =>
  e && typeof e === "object" ? `${e.name || "Error"}: ${e.message}${e.code ? "" : `\n${e.stack || ""}`}` : String(e);
// Resolves once the line is handed to the OS, so exiting right after loses nothing.
const writeLine = (obj, indent) =>
  new Promise((resolve) => writeStdout(JSON.stringify(obj, null, indent) + "\n", () => resolve()));
// The app's extraction thread stays alive for a minute after its last job (text/host.ts
// idleMs), and its message port holds the event loop, so the runner exits explicitly.
const shutdown = async () => {
  if (engine) await engine.close();
  process.exit(process.exitCode ?? 0);
};

const args = process.argv.slice(2);
if (args[0] === "--serve") {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) {
    const p = line.trim();
    if (!p) continue;
    try {
      await writeLine({ ok: true, ...(await parseFile(p)) });
    } catch (e) {
      await writeLine({ ok: false, code: e?.code ?? null, error: errText(e) });
    }
  }
  await shutdown();
} else if (args[0] === "--config") {
  await writeLine(O.describeResumeParser(process.env));
  await shutdown();
} else if (args[0] === "--text") {
  let failed = 0;
  for (const p of args.slice(1)) {
    try {
      const abs = resolvePath(p);
      await writeLine({ path: p, ...(await resumeText(new Uint8Array(fs.readFileSync(abs)))) });
    } catch (e) {
      failed++;
      await writeLine({ path: p, error: errText(e) });
    }
  }
  process.exitCode = failed ? 1 : 0;
  await shutdown();
} else if (args.length === 0 || args[0] === "-h" || args[0] === "--help") {
  console.error("usage: node run.mjs [--text] <file> [more ...] | node run.mjs --serve | node run.mjs --config");
  process.exit(args.length === 0 ? 2 : 0);
} else {
  let failed = 0;
  for (const p of args) {
    try {
      await writeLine(await parseFile(p), args.length === 1 ? 2 : undefined);
    } catch (e) {
      failed++;
      await writeLine({ path: p, code: e?.code ?? null, error: errText(e) });
    }
  }
  process.exitCode = failed ? 1 : 0;
  await shutdown();
}
