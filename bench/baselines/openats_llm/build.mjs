// Bundles academy-ux/openats's resume reading and parsing code (vendor/openats,
// pinned commit) into one ES module Node can load: vendor/dist/openats-llm.mjs.
//
//   src/server/text/          extractText(): format sniffing, the PDF/DOCX/DOC/ODT/RTF/
//                             TXT/HTML readers, normalization (pdf.js via unpdf)
//   src/server/ocr/           createOcrEngine(), ocrDocument(): scanned PDFs through
//                             pdfjs-dist + tesseract.js
//   src/server/resume-parse/  resumeParserConfig() (env), sanitizeResumeText() and the
//                             prompt + JSON schema, completeResumeJson() (the
//                             chat-completions client, its request parameters, retries
//                             and fallbacks), validateParsedResume()
//   src/server/resume.ts      isPhone(), uniqueLinks() (used by the validator)
//
// esbuild strips TypeScript types and resolves the app's `@/...` path alias
// through vendor/openats/tsconfig.json. No import is redirected: none of these
// files imports the database, the cron, Next.js or any other app module (their
// @prisma/client imports are type-only and vanish). The modules that do
// (resume-parse/run.ts, resume-text.ts, resume-ocr.ts, applications.ts) are not
// bundled; run.mjs makes the same calls they make.
//
// The app reads documents in worker threads, started as
//   new Worker(new URL('./extract.worker.ts', import.meta.url), ...)   text/host.ts:68
//   new Worker(new URL('./pages.worker.ts', import.meta.url), ...)     ocr/pages-host.ts:24
// Next.js's bundler (Turbopack) compiles each worker into its own file and rewrites
// that URL to it (host.ts explains the exact shape it needs). This build does the
// same: the two workers become vendor/dist/extract.worker.mjs and
// vendor/dist/pages.worker.mjs, and in those two lines the file name is rewritten
// to them. That is the only change to source text; everything else is loaded byte
// for byte. Running the workers matters beyond fidelity: unpdf (text) and
// pdfjs-dist (OCR page scan) each put their own pdf.js worker on
// globalThis.pdfjsWorker, and only separate threads keep them apart.
//
// unpdf, pdfjs-dist, tesseract.js and word-extractor stay external and load from
// ./node_modules at the versions in openats's package-lock.json.
import * as esbuild from "esbuild-wasm";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const repo = path.join(here, "vendor", "openats");
const server = path.join(repo, "src", "server");
const dist = path.join(here, "vendor", "dist");

// Turbopack's worker-URL rewrite, done the same way (see above).
const WORKER_URLS = {
  [path.join(server, "text", "host.ts")]: ["new URL('./extract.worker.ts', import.meta.url)", "new URL('./extract.worker.mjs', import.meta.url)"],
  [path.join(server, "ocr", "pages-host.ts")]: ["new URL('./pages.worker.ts', import.meta.url)", "new URL('./pages.worker.mjs', import.meta.url)"],
};
const workerUrls = {
  name: "worker-urls",
  setup(build) {
    build.onLoad({ filter: /(host|pages-host)\.ts$/ }, (args) => {
      const rewrite = WORKER_URLS[args.path];
      if (!rewrite) return undefined;
      const source = fs.readFileSync(args.path, "utf8");
      if (source.split(rewrite[0]).length !== 2) {
        throw new Error(`expected exactly one ${rewrite[0]} in ${args.path}; upstream changed?`);
      }
      return { contents: source.replace(rewrite[0], rewrite[1]), loader: "ts", resolveDir: path.dirname(args.path) };
    });
  },
};

fs.mkdirSync(dist, { recursive: true });
// The entry is generated (not hand-edited vendor code): it only re-exports.
const from = (rel) => JSON.stringify(path.join(server, rel));
const entry = path.join(dist, "entry.ts");
fs.writeFileSync(
  entry,
  [
    `export { extractText, MAX_EXTRACT_BYTES, RESUME_UPLOAD_FORMATS } from ${from("text/index.ts")};`,
    `export { EXTRACTOR_VERSION, MAX_TEXT_ATTEMPTS } from ${from("text/status.ts")};`,
    `export { createOcrEngine, ocrDocument, OCR_VERSION } from ${from("ocr/index.ts")};`,
    `export { OCR_TEXT_STATUSES, MAX_OCR_ATTEMPTS } from ${from("ocr/status.ts")};`,
    `export { resumeParserConfig, describeResumeParser } from ${from("resume-parse/config.ts")};`,
    `export { completeResumeJson, ResumeParseError, requestBody } from ${from("resume-parse/client.ts")};`,
    `export { sanitizeResumeText, systemPrompt, RESUME_SCHEMA } from ${from("resume-parse/prompt.ts")};`,
    `export { validateParsedResume } from ${from("resume-parse/validate.ts")};`,
    "",
  ].join("\n"),
);

async function build(entryPoint, outName) {
  const result = await esbuild
    .build({
      entryPoints: [entryPoint],
      outfile: path.join(dist, outName),
      bundle: true,
      platform: "node",
      format: "esm",
      target: "node20",
      tsconfig: path.join(repo, "tsconfig.json"),
      external: ["unpdf", "pdfjs-dist", "pdfjs-dist/*", "tesseract.js", "word-extractor"],
      plugins: [workerUrls],
      // esbuild-wasm can crash on Node >= 26 while writing its own log to stderr,
      // so we silence it and print diagnostics ourselves.
      logLevel: "silent",
      metafile: true,
    })
    .catch((err) => {
      for (const e of err.errors ?? []) console.error(`error: ${e.text} (${e.location?.file}:${e.location?.line})`);
      if (!err.errors) console.error(err);
      process.exit(1);
    });
  for (const w of result.warnings) console.error(`warning: ${w.text} (${w.location?.file}:${w.location?.line})`);
  const inputs = Object.keys(result.metafile.inputs).filter((p) => p.includes("vendor/openats/"));
  const outside = inputs.filter(
    (p) => !/vendor\/openats\/src\/server\/(text|ocr|resume-parse)\/|vendor\/openats\/src\/server\/resume\.ts$/.test(p),
  );
  if (outside.length) {
    console.error(`error: unexpected modules in the bundle: ${outside.join(", ")}`);
    process.exit(1);
  }
  console.error(`built vendor/dist/${outName} from ${inputs.length} openats source files`);
}

await build(entry, "openats-llm.mjs");
await build(path.join(server, "text", "extract.worker.ts"), "extract.worker.mjs");
await build(path.join(server, "ocr", "pages.worker.ts"), "pages.worker.mjs");
