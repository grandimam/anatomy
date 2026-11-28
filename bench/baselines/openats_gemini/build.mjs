// Bundles OpenATS's Gemini CV parser (vendor/OpenATS, pinned commit,
// backend/src/modules/candidate/cv-analysis.service.ts) into one CommonJS file
// Node can load: vendor/dist/gemini.cjs.
//
// esbuild strips TypeScript types; the backend itself compiles to CommonJS
// (backend/tsconfig.json), so this does too, and @google/genai stays external:
// it is loaded from ./node_modules (CommonJS entry, as in production) at the
// version in OpenATS's pnpm-lock.yaml.
//
// What is changed, all of it listed in README.md:
//
//   1. EXPORT  cv-analysis.service.ts is loaded byte for byte from the vendor
//              checkout with one line appended, `export { ParsedCvWithGemini };`.
//              The function is private to the module; its only caller,
//              runAnalysis(), also reads the job from the database, needs a second
//              and third Gemini call (job description, AI summary) and never
//              returns the parsed CV. The appended line exposes the function and
//              changes nothing in it.
//   2. SHIMS   four imports of that module are redirected to shims/ (database,
//              object storage, logger, drizzle-orm's `eq`). None of them is used by
//              ParsedCvWithGemini(); the database, storage and `eq` shims throw if used.
import * as esbuild from "esbuild-wasm";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const backend = path.join(here, "vendor", "OpenATS", "backend");
const service = path.join(backend, "src", "modules", "candidate", "cv-analysis.service.ts");
const dist = path.join(here, "vendor", "dist");
const shim = (name) => path.join(here, "shims", name);

const SHIMS = {
  "../../db": shim("db.ts"),
  "../../shared/services/r2.service": shim("r2.service.ts"),
  "../../utils/logger": shim("logger.ts"),
  "drizzle-orm": shim("drizzle-orm.ts"),
};
const EXPORT_LINE = "\nexport { ParsedCvWithGemini };\n";

const source = fs.readFileSync(service, "utf8");
const defs = source.match(/^async function ParsedCvWithGemini\(/gm) ?? [];
if (defs.length !== 1 || /export\s*\{[^}]*ParsedCvWithGemini/.test(source)) {
  console.error(`error: expected one private ParsedCvWithGemini() in ${service}; upstream changed?`);
  process.exit(1);
}

const openatsGemini = {
  name: "openats-gemini",
  setup(build) {
    build.onResolve({ filter: /.*/ }, (args) => {
      if (args.importer !== service) return undefined;
      if (SHIMS[args.path]) return { path: SHIMS[args.path] };
      return undefined;
    });
    build.onLoad({ filter: /cv-analysis\.service\.ts$/ }, (args) => {
      if (args.path !== service) return undefined;
      return { contents: source + EXPORT_LINE, loader: "ts", resolveDir: path.dirname(service) };
    });
  },
};

fs.mkdirSync(dist, { recursive: true });
// The entry is generated (not hand-edited vendor code): it only re-exports.
const entry = path.join(dist, "entry.ts");
fs.writeFileSync(
  entry,
  [
    `export { ParsedCvWithGemini, toAiSummary } from ${JSON.stringify(service)};`,
    `export { buildPdf } from ${JSON.stringify(path.join(backend, "tests", "helpers", "pdf.ts"))};`,
    "",
  ].join("\n"),
);

const result = await esbuild
  .build({
    entryPoints: [entry],
    outfile: path.join(dist, "gemini.cjs"),
    bundle: true,
    platform: "node",
    format: "cjs",
    target: "node20",
    tsconfig: path.join(backend, "tsconfig.json"),
    external: ["@google/genai"],
    plugins: [openatsGemini],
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
const inputs = Object.keys(result.metafile.inputs);
const used = Object.values(SHIMS).filter((p) => inputs.some((i) => path.resolve(i) === p));
if (used.length !== Object.keys(SHIMS).length) {
  console.error(`error: expected ${Object.keys(SHIMS).length} shims in the bundle, found ${used.length}; upstream imports changed?`);
  process.exit(1);
}
const vendored = inputs.filter((p) => p.includes("OpenATS"));
console.error(`built vendor/dist/gemini.cjs from ${vendored.length} OpenATS source files and ${used.length} shims`);
