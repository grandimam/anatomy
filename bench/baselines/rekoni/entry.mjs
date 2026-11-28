// Build entry for the Rekoni baseline runner (bundled by build.mjs).
//
// Rekoni's parsing code is imported unmodified from the pinned vendor checkout.
// `recognize()` below is the body of the HTTP handler `app.post('/recognize', ...)` in
// vendor/platform/services/rekoni/src/server.ts, with only the HTTP plumbing removed
// (JWT check, multipart stream reading, extractQueue, res.status/res.json). The parse
// logic and both branches are copied verbatim; see README.md "What runs". build.mjs
// refuses to build if server.ts differs from the version this copy was made from.
//
// Huly's client (packages/rekoni/src/index.ts, recognizeDocument) uploads the file as
// multipart form data with `type = file.type` (the browser's MIME type for the file)
// and `name = file.name`. recognizeFile() does the same from a path.
import { readFile } from "node:fs/promises";
import { basename } from "node:path";
import { lookup } from "mime-types";

import { extractDocument } from "./vendor/platform/services/rekoni/src/process.ts";
import { extract } from "./vendor/platform/services/rekoni/src/extractors/index.ts";
import { parseGenericResume } from "./vendor/platform/services/rekoni/src/generic.ts";

// Rekoni's own functions, re-exported for smoke.mjs and debugging.
export { extractDocument, extract, parseGenericResume };

export class RekoniRequestError extends Error {}

// ---- verbatim from server.ts `/recognize` (HTTP plumbing removed) ------------------
export async function recognize(name, contentType, body) {
  if (contentType === "application/pdf") {
    const { resume: doc } = await extractDocument(body);
    return doc;
  } else {
    const { content, error } = await extract(name, contentType, body);
    if (error !== undefined) {
      // server.ts: res.status(400); res.json({ error: JSON.stringify(error) })
      throw error instanceof Error ? error : new RekoniRequestError(JSON.stringify(error));
    }

    const resume = {
      format: "unknown",
      firstName: "",
      lastName: "",
      skills: [],
    };

    const textContent = content
      .split(/ |\t|\f/)
      .filter((it) => it)
      .join(" ")
      .split(/\n+/)
      .join("\n")
      .trim();

    parseGenericResume(
      {
        author: undefined,
        annotations: [],
        images: [],
        lines: textContent.split("\n").map((it) => ({
          items: [it],
          height: 0,
          widths: [],
        })),
      },
      resume
    );
    return resume;
  }
}
// -------------------------------------------------------------------------------------

// What a browser's File.type is for the corpus formats (.pdf, .docx, .txt); "" if unknown.
export const browserMimeType = (path) => lookup(path) || "";

export async function recognizeFile(path) {
  const body = await readFile(path);
  return await recognize(basename(path), browserMimeType(path), body);
}
