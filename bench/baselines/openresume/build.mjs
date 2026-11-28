// Bundles OpenResume's parser (vendor/open-resume, pinned commit) into a single
// CommonJS file that Node can load: vendor/dist/openresume-parser.cjs.
//
// esbuild only strips TypeScript types and resolves the app's `lib/...` path
// alias (from vendor/open-resume/tsconfig.json). The parser source is not
// modified. Exactly one import specifier is redirected (see README.md "Shims"):
//
//   SHIM  "pdfjs-dist/build/pdf.worker.entry" -> shims/pdf-worker-entry.cjs
//
// pdfjs-dist itself is left external and loaded at runtime from ./node_modules,
// at the exact version in OpenResume's package-lock.json (3.7.107). We use its
// default (modern) build, i.e. the same build the Next.js app ships. The
// "legacy" build is NOT used: in 3.7.107 it hard-requires the native `canvas`
// package at load time in Node (DOMMatrix/Path2D polyfills), the modern build
// does not, and Node >= 18 runs the modern build fine.
import * as esbuild from "esbuild-wasm";
import path from "node:path";
import fs from "node:fs";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const outfile = path.join(here, "vendor", "dist", "openresume-parser.cjs");

const pdfjsNodeShim = {
  name: "pdfjs-node-shim",
  setup(build) {
    // SHIM: Node replacement for the webpack-only worker entry.
    build.onResolve({ filter: /^pdfjs-dist\/build\/pdf\.worker\.entry$/ }, () => ({
      path: path.join(here, "shims", "pdf-worker-entry.cjs"),
    }));
    // "pdfjs-dist" itself (and type-only subpaths, which are erased) stay external.
    build.onResolve({ filter: /^pdfjs-dist(\/|$)/ }, (args) => ({
      path: args.path,
      external: true,
    }));
  },
};

fs.mkdirSync(path.dirname(outfile), { recursive: true });
const result = await esbuild.build({
  entryPoints: [path.join(here, "entry.mjs")],
  outfile,
  bundle: true,
  platform: "node",
  format: "cjs",
  target: "node18",
  plugins: [pdfjsNodeShim],
  define: { "process.env.NODE_ENV": '"production"' },
  // esbuild-wasm can crash on Node >= 26 while writing its own log to stderr,
  // so we silence it and print diagnostics ourselves.
  logLevel: "silent",
  metafile: true,
}).catch((err) => {
  for (const e of err.errors ?? []) {
    console.error(`error: ${e.text} (${e.location?.file}:${e.location?.line})`);
  }
  if (!err.errors) console.error(err);
  process.exit(1);
});

for (const w of result.warnings) {
  console.error(`warning: ${w.text} (${w.location?.file}:${w.location?.line})`);
}
const inputs = Object.keys(result.metafile.inputs).filter((p) => p.includes("open-resume"));
console.error(`built ${path.relative(here, outfile)} from ${inputs.length} OpenResume source files`);
