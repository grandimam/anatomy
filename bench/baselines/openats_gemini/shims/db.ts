// SHIM for `../../db` (OpenATS backend/src/db/index.ts), imported by
// cv-analysis.service.ts. The real module opens a Postgres pool (pg + drizzle +
// dotenv) when it is imported. The function under test, ParsedCvWithGemini(),
// never touches the database: only markPending / clear / markFailed / runAnalysis
// do, and the runner calls none of them. Every export here throws if it is used,
// which proves that.
const unavailable = (name: string): never => {
  throw new Error(`benchmark shim: ${name} (database) is not available in the OpenATS Gemini runner`);
};
const table = (name: string) =>
  new Proxy({}, { get: (_t, prop) => (prop === Symbol.toPrimitive ? undefined : unavailable(`${name}.${String(prop)}`)) });

export const db = table("db");
export const candidateCvAnalysis = table("candidateCvAnalysis");
export const jobSkills = table("jobSkills");
export const jobs = table("jobs");
