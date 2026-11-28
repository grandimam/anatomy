// Bundles Rekoni's parser (vendor/platform/services/rekoni, pinned commit) into one
// CommonJS file that Node can load: vendor/dist/rekoni-parser.cjs.
//
// Settings follow upstream's own services/rekoni/esbuild.js: bundle for Node, `.node`
// files via the file loader, and `canvas`, `sharp` and `pdfjs-dist` left external
// (loaded at runtime from ./node_modules, exactly as upstream's Docker image does).
// Upstream also minifies with keepNames; we keep names and skip minification so the
// bundle stays readable. That changes no behaviour.
//
// esbuild only strips TypeScript types. No import is redirected and nothing is stubbed:
// Rekoni's parse path (process.ts, extractpdf.ts, generic.ts, headhunter.ts,
// linkedin.ts, podborio.ts, skills.ts, utils.ts, extractors/*, tempfile.ts) imports no
// @hcengineering/* package. Those are imported only by server.ts, jwt.ts and config.ts
// (HTTP server, JWT, metrics), which are not bundled. The build fails if any
// @hcengineering/* import is reached.
import * as esbuild from "esbuild-wasm";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const rekoni = path.join(here, "vendor", "platform", "services", "rekoni");
const outfile = path.join(here, "vendor", "dist", "rekoni-parser.cjs");

// entry.mjs copies the body of the `/recognize` handler from server.ts. If the pin is
// moved, re-check that copy against the new server.ts, then update this hash.
const SERVER_TS_SHA256 = "07de3224b1f3d720b95c8b33702284c95c34aa7308db291e94bd3e2794807a6d";
const serverTs = path.join(rekoni, "src", "server.ts");
if (!fs.existsSync(serverTs)) {
  console.error(`error: ${serverTs} not found; run setup.sh`);
  process.exit(1);
}
const got = crypto.createHash("sha256").update(fs.readFileSync(serverTs)).digest("hex");
if (got !== SERVER_TS_SHA256) {
  console.error(
    `error: ${path.relative(here, serverTs)} changed (sha256 ${got}); ` +
      "re-verify the /recognize copy in entry.mjs, then update SERVER_TS_SHA256 in build.mjs"
  );
  process.exit(1);
}

// services/rekoni/tsconfig.json extends the monorepo's
// foundations/utils/packages/platform-rig/profiles/default/tsconfig.json, which the
// sparse checkout does not contain. These are that file's compiler options that
// esbuild reads (target esnext => useDefineForClassFields; strict => alwaysStrict).
const tsconfigRaw = {
  compilerOptions: {
    target: "esnext",
    strict: true,
    experimentalDecorators: true,
    esModuleInterop: true,
    isolatedModules: true,
  },
};

const guardWorkspaceImports = {
  name: "no-hcengineering-imports",
  setup(build) {
    build.onResolve({ filter: /^@hcengineering\// }, (args) => ({
      errors: [{ text: `unexpected workspace import ${args.path} from ${args.importer}` }],
    }));
  },
};

fs.mkdirSync(path.dirname(outfile), { recursive: true });
const result = await esbuild
  .build({
    entryPoints: [path.join(here, "entry.mjs")],
    outfile,
    bundle: true,
    platform: "node",
    format: "cjs",
    target: "node18",
    keepNames: true,
    loader: { ".node": "file" },
    external: ["canvas", "sharp", "pdfjs-dist"],
    tsconfigRaw,
    plugins: [guardWorkspaceImports],
    // esbuild-wasm can crash on Node >= 26 while writing its own log to stderr,
    // so we silence it and print diagnostics ourselves.
    logLevel: "silent",
    metafile: true,
  })
  .catch((err) => {
    for (const e of err.errors ?? []) {
      console.error(`error: ${e.text} (${e.location?.file}:${e.location?.line})`);
    }
    if (!err.errors) console.error(err);
    process.exit(1);
  });

for (const w of result.warnings) {
  console.error(`warning: ${w.text} (${w.location?.file}:${w.location?.line})`);
}
const inputs = Object.keys(result.metafile.inputs).filter((p) => p.includes("services/rekoni/"));
console.error(`built ${path.relative(here, outfile)} from ${inputs.length} Rekoni source files:`);
console.error("  " + inputs.map((p) => p.replace(/^.*services\/rekoni\//, "")).sort().join(" "));
