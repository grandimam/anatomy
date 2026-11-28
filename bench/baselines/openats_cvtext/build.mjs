// Bundles OpenATS's deterministic CV reader (vendor/OpenATS, pinned commit,
// backend/src/modules/candidate/cv-text/) into CommonJS files Node can load:
//
//   vendor/dist/cvtext.cjs          extractCvTextWithTimeout (the backend's call path),
//                                   extractCvText, buildCvProfile, UnreadableCvError,
//                                   EXTRACTOR_VERSION, and the backend's own test helper
//                                   buildPdf (used only by the smoke test)
//   vendor/dist/extract-thread.cjs  the thread script extract-with-timeout.ts starts
//
// esbuild only strips TypeScript types. No source file is modified and no
// import is redirected: the cv-text files import nothing but each other,
// node:path, node:worker_threads and unpdf. unpdf stays external and is loaded
// from ./node_modules at the version in OpenATS's pnpm-lock.yaml (1.9.1). The
// backend compiles to CommonJS (backend/tsconfig.json "module": "commonjs"),
// so, like production, this loads unpdf's CommonJS entry.
//
// Why two files: extract-with-timeout.ts finds its thread script at
//   path.join(__dirname, `extract-thread${path.extname(__filename)}`)
// i.e. next to itself with its own extension. Bundled as vendor/dist/cvtext.cjs,
// that is vendor/dist/extract-thread.cjs, which is what the second build writes.
import * as esbuild from "esbuild-wasm";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const backend = path.join(here, "vendor", "OpenATS", "backend");
const cvText = path.join(backend, "src", "modules", "candidate", "cv-text");
const dist = path.join(here, "vendor", "dist");

const common = {
  bundle: true,
  platform: "node",
  format: "cjs",
  target: "node20",
  tsconfig: path.join(backend, "tsconfig.json"),
  external: ["unpdf"],
  // esbuild-wasm can crash on Node >= 26 while writing its own log to stderr,
  // so we silence it and print diagnostics ourselves.
  logLevel: "silent",
  metafile: true,
};

async function build(options, label) {
  const result = await esbuild.build({ ...common, ...options }).catch((err) => {
    for (const e of err.errors ?? []) console.error(`error: ${e.text} (${e.location?.file}:${e.location?.line})`);
    if (!err.errors) console.error(err);
    process.exit(1);
  });
  for (const w of result.warnings) console.error(`warning: ${w.text} (${w.location?.file}:${w.location?.line})`);
  const inputs = Object.keys(result.metafile.inputs).filter((p) => p.includes("OpenATS"));
  console.error(`built ${label} from ${inputs.length} OpenATS source files`);
}

fs.mkdirSync(dist, { recursive: true });

// The entry is generated (not hand-edited vendor code): it only re-exports.
const entry = path.join(dist, "entry.ts");
fs.writeFileSync(
  entry,
  [
    `export { extractCvTextWithTimeout, CV_EXTRACT_TIMEOUT_MS } from ${JSON.stringify(path.join(cvText, "extract-with-timeout.ts"))};`,
    `export { extractCvText, UnreadableCvError, EXTRACTOR_VERSION } from ${JSON.stringify(path.join(cvText, "index.ts"))};`,
    `export { buildCvProfile } from ${JSON.stringify(path.join(cvText, "profile.ts"))};`,
    `export { buildPdf } from ${JSON.stringify(path.join(backend, "tests", "helpers", "pdf.ts"))};`,
    "",
  ].join("\n"),
);

await build({ entryPoints: [entry], outfile: path.join(dist, "cvtext.cjs") }, "vendor/dist/cvtext.cjs");
await build(
  { entryPoints: [path.join(cvText, "extract-thread.ts")], outfile: path.join(dist, "extract-thread.cjs") },
  "vendor/dist/extract-thread.cjs",
);
