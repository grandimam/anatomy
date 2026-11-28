// SHIM for `../../shared/services/r2.service` (OpenATS object storage: S3/R2 or a
// local folder), imported by cv-analysis.service.ts. In the backend,
// runAnalysis() fetches the CV with r2Service.getResume(resumeKey) and hands the
// Buffer to ParsedCvWithGemini(). The runner reads the Buffer from disk and calls
// ParsedCvWithGemini() itself, so storage is never used; this throws if it is.
export const r2Service = {
  getResume(): never {
    throw new Error("benchmark shim: r2Service (object storage) is not available in the OpenATS Gemini runner");
  },
};
