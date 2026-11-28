// SHIM for `../../utils/logger` (OpenATS's winston console logger), imported by
// cv-analysis.service.ts. ParsedCvWithGemini() does not log; only runAnalysis()
// and generateAiSummary() do, and the runner calls neither. Should anything log,
// it goes to stderr so stdout stays JSON-only.
const write = (level: string) => (message: unknown, ...rest: unknown[]) =>
  console.error(`[openats ${level}]`, message, ...rest);

const logger = { info: write("info"), warn: write("warn"), error: write("error"), debug: write("debug") };
export default logger;
