// Build entry for the OpenResume baseline runner. It re-exports OpenResume's own
// top-level parser function, unmodified, from the pinned vendor checkout.
// (Imports inside the vendor tree use the app's `lib/...` path alias; esbuild
// resolves those through vendor/open-resume/tsconfig.json `baseUrl`.)
export { parseResumeFromPdf } from "./vendor/open-resume/src/app/lib/parse-resume-from-pdf/index.ts";
