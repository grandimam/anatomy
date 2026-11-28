// SHIM for `drizzle-orm`, imported by cv-analysis.service.ts for `eq`, which is
// only used in its database queries (markPending / clear / markFailed /
// runAnalysis). The runner calls none of them; this throws if it is used.
export function eq(): never {
  throw new Error("benchmark shim: drizzle-orm (database) is not available in the OpenATS Gemini runner");
}
