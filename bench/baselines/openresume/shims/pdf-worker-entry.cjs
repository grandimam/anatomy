// SHIM (the only one) -- replaces `pdfjs-dist/build/pdf.worker.entry` (imported by
// OpenResume's src/app/lib/parse-resume-from-pdf/read-pdf.ts).
//
// The original entry is a webpack-only file:
//   (typeof window !== "undefined" ? window : {}).pdfjsWorker = require("./pdf.worker.js");
// In the browser it puts the worker module on `window.pdfjsWorker`, which pdf.js
// then uses as a same-thread ("fake") worker. In Node there is no `window`, so the
// assignment is lost and the default export is `{}`, which is not a usable
// `GlobalWorkerOptions.workerSrc`.
//
// This shim does the Node equivalent: it puts the same worker module on
// `globalThis.pdfjsWorker` (same-thread worker, exactly like the browser path)
// and exports the worker's file path so `workerSrc` is a valid string as well.
// No parsing logic is involved.
const workerPath = require.resolve("pdfjs-dist/build/pdf.worker.js");
globalThis.pdfjsWorker = require(workerPath);
module.exports = workerPath;
