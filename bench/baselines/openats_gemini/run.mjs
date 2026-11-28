#!/usr/bin/env node
// Command-line runner for OpenATS's Gemini CV parser, ParsedCvWithGemini() from
// backend/src/modules/candidate/cv-analysis.service.ts, unmodified: its own prompt,
// its own generateContent call (model "gemini-3-flash-preview", the PDF as inline
// data, 30 s timeout) and its own response handling (code-fence stripping, JSON.parse).
//
// In the backend, the BullMQ cv-analysis worker calls cvAnalysisService.runAnalysis(),
// which reads the CV from object storage, calls ParsedCvWithGemini(pdfBuffer), and then
// rejects the result unless `isCvOrResume && confidence >= 0.6`. This runner reads the
// Buffer from disk, calls ParsedCvWithGemini(), and applies that same check (copied
// below). It does not run the job-description parse, the skill match or the AI summary
// (two more Gemini calls whose output is about the job, not the CV).
//
//   node run.mjs a.pdf            -> prints the ParsedCv as (indented) JSON
//   node run.mjs a.pdf b.pdf ...  -> one JSON object per line (JSONL), in order
//   node run.mjs --serve          -> long-lived mode used by bench/adapters/openats_gemini.py:
//                                   one path per stdin line in, one line out per path:
//                                   {"ok": true, "parsed": {...}} or {"ok": false, "error": "..."}
//   node run.mjs --selftest       -> OFFLINE check: points the Gemini SDK at a local stub
//                                   server (GOOGLE_GEMINI_BASE_URL) that answers with
//                                   test/gemini-response.json, and checks the request and
//                                   the parsed result. Never contacts Google.
//
// Needs GEMINI_API_KEY (upstream reads it on the first call). Requires the bundle
// built by setup.sh (vendor/dist/gemini.cjs).
import { createRequire } from "node:module";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import readline from "node:readline";
import { fileURLToPath } from "node:url";

// stdout carries only our JSON.
const writeStdout = process.stdout.write.bind(process.stdout);
process.stdout.write = (chunk, encoding, cb) => process.stderr.write(chunk, encoding, cb);
console.log = console.error;
console.info = console.error;
console.debug = console.error;

const here = path.dirname(fileURLToPath(import.meta.url));
const bundle = path.join(here, "vendor", "dist", "gemini.cjs");
if (!fs.existsSync(bundle)) {
  console.error(`OpenATS Gemini bundle not found at ${bundle}; run bench/baselines/openats_gemini/setup.sh`);
  process.exit(2);
}

const args = process.argv.slice(2);
let stub = null;
if (args[0] === "--selftest") {
  // Before the bundle loads and long before upstream creates its client: the SDK reads
  // these when the client is constructed. Vertex AI settings are cleared so nothing
  // can route the call anywhere but the local stub.
  stub = await startStub(JSON.parse(fs.readFileSync(path.join(here, "test", "gemini-response.json"), "utf8")));
  for (const k of Object.keys(process.env)) if (/^GOOGLE_(GENAI|CLOUD|VERTEX|APPLICATION)/.test(k)) delete process.env[k];
  process.env.GEMINI_API_KEY = "offline-selftest-not-a-key";
  process.env.GOOGLE_GEMINI_BASE_URL = stub.url;
  process.env.GOOGLE_VERTEX_BASE_URL = stub.url;
}
const { ParsedCvWithGemini, buildPdf } = createRequire(import.meta.url)(bundle);

/** cvAnalysisService.runAnalysis(), cv-analysis.service.ts lines 538-542 at the pinned commit. */
function runAnalysisGate(parsedCv) {
  if (!parsedCv.isCvOrResume || parsedCv.confidence < 0.6) {
    throw new Error(
      `Uploaded document doesn't look like a CV/resume (type: ${parsedCv.documentType}, confidence: ${parsedCv.confidence}). Please upload a resume/CV PDF.`,
    );
  }
  return parsedCv;
}

const parseFile = async (p) => {
  const abs = path.resolve(p);
  if (!fs.existsSync(abs)) throw new Error(`no such file: ${abs}`);
  // runAnalysis: `const pdfBuffer = await r2Service.getResume(resumeKey);` (a Buffer)
  return runAnalysisGate(await ParsedCvWithGemini(fs.readFileSync(abs)));
};

const errText = (e) =>
  e && typeof e === "object" ? `${e.name || "Error"}: ${e.message}\n${e.stack || ""}` : String(e);
const writeLine = (obj, indent) =>
  new Promise((resolve) => {
    if (writeStdout(JSON.stringify(obj, null, indent) + "\n")) resolve();
    else process.stdout.once("drain", resolve);
  });

/** A local stand-in for POST {base}/{version}/models/{model}:generateContent. */
function startStub(parsedCv) {
  const requests = [];
  const server = http.createServer((req, res) => {
    let body = "";
    req.on("data", (d) => (body += d));
    req.on("end", () => {
      requests.push({ method: req.method, url: req.url, headers: req.headers, body });
      if (req.method !== "POST" || !/:generateContent$/.test(req.url.split("?")[0])) {
        res.writeHead(404, { "content-type": "application/json" });
        res.end(JSON.stringify({ error: { code: 404, message: "not found", status: "NOT_FOUND" } }));
        return;
      }
      // Wrapped in a ```json fence, which upstream's response handling strips.
      const text = "```json\n" + JSON.stringify(parsedCv, null, 2) + "\n```";
      res.writeHead(200, { "content-type": "application/json" });
      res.end(
        JSON.stringify({
          candidates: [{ content: { role: "model", parts: [{ text }] }, finishReason: "STOP", index: 0 }],
          usageMetadata: { promptTokenCount: 1, candidatesTokenCount: 1, totalTokenCount: 2 },
          modelVersion: "gemini-3-flash-preview",
        }),
      );
    });
  });
  return new Promise((resolve) =>
    server.listen(0, "127.0.0.1", () =>
      resolve({ url: `http://127.0.0.1:${server.address().port}`, requests, close: () => server.close() }),
    ),
  );
}

async function selftest() {
  const lines = ["Jane Doe", "jane.doe@example.com", "Skills", "Python, Go, PostgreSQL"];
  const pdf = buildPdf([lines.map((text, i) => ({ text, x: 50, y: 780 - i * 16 }))]);
  const parsed = runAnalysisGate(await ParsedCvWithGemini(pdf));
  stub.close();
  const want = JSON.parse(fs.readFileSync(path.join(here, "test", "gemini-response.json"), "utf8"));
  const problems = [];
  if (stub.requests.length !== 1) problems.push(`${stub.requests.length} requests`);
  const r = stub.requests[0] ?? { url: "", headers: {}, body: "{}" };
  if (!/\/models\/gemini-3-flash-preview:generateContent$/.test(r.url.split("?")[0])) problems.push(`url ${r.url}`);
  if (r.headers["x-goog-api-key"] !== "offline-selftest-not-a-key") problems.push("api key header");
  const sent = JSON.parse(r.body || "{}");
  const parts = sent.contents?.[0]?.parts ?? [];
  if (!parts[0]?.text?.startsWith("You are a strict CV/resume parser and document classifier.")) problems.push("prompt");
  if (parts[1]?.inlineData?.mimeType !== "application/pdf") problems.push("mime type");
  if (parts[1]?.inlineData?.data !== pdf.toString("base64")) problems.push("pdf bytes");
  if (JSON.stringify(parsed) !== JSON.stringify(want)) problems.push("parsed result differs from the stub's answer");
  if (problems.length) {
    console.error("selftest failed:", problems.join("; "));
    process.exit(1);
  }
  await writeLine({ ok: true, url: r.url.split("?")[0], promptChars: parts[0].text.length, parsed });
}

if (args[0] === "--serve") {
  const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
  for await (const line of rl) {
    const p = line.trim();
    if (!p) continue;
    try {
      await writeLine({ ok: true, parsed: await parseFile(p) });
    } catch (e) {
      await writeLine({ ok: false, error: errText(e) });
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
      await writeLine({ path: p, error: errText(e) });
    }
  }
  process.exitCode = failed ? 1 : 0;
}
