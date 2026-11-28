# OpenATS (chamals3n4) Gemini CV parser: `openats_gemini`

The LLM half of [chamals3n4/OpenATS](https://github.com/chamals3n4/OpenATS) (Apache-2.0)
CV handling: `ParsedCvWithGemini()` in
`backend/src/modules/candidate/cv-analysis.service.ts` sends the CV PDF to Google Gemini
with a fixed prompt and parses the JSON answer. The deterministic half is the
`openats_cvtext` baseline.

| | |
|---|---|
| Version under test | commit `8f3f56ccbc17a354cb3ba861c193935351527702` (2026-11-22, HEAD of `main`, v1.0.0), the same as `openats_cvtext` |
| How it runs | its own TypeScript, bundled with esbuild (CommonJS) and run by Node; upstream's prompt, its `generateContent` call and its response handling, verbatim |
| Model | `gemini-3-flash-preview`, hard-coded upstream |
| Runtime deps | `@google/genai@2.32.0` and its 41 dependencies at the versions in OpenATS's `pnpm-lock.yaml` (`package.json` overrides pin `ws`, `@types/node` and `gcp-metadata`'s `google-logging-utils`, which npm would otherwise resolve differently) |
| `FORMATS` | `pdf` |
| Adapter | `bench/adapters/openats_gemini.py` |
| `available()` | **False unless `GEMINI_API_KEY` is set** (and the runner is built, node >= 24) |

## Environment

| Variable | |
|---|---|
| `GEMINI_API_KEY` | **Required.** A Google AI Studio key. Upstream reads it on the first call (`process.env.GEMINI_API_KEY?.trim()`). Every document is one paid Gemini request with the whole PDF attached. |
| `GOOGLE_GEMINI_BASE_URL` | Optional. Honoured by the `@google/genai` SDK; points the client at another Gemini-API-compatible endpoint (the offline tests use it for a local stub). |
| `OPENATS_NODE` | Optional path to the `node` binary (default: `node` on `PATH`). |

The key can also go in `bench/.env` (gitignored), which `bench/adapters/__init__.py`
loads for variables that are not already set. The SDK also switches to Vertex AI when
`GOOGLE_GENAI_USE_VERTEXAI` and project settings are present. That is SDK behaviour
upstream inherits; unset them to use the Gemini API.

## Setup and checks (offline)

```bash
bash bench/baselines/openats_gemini/setup.sh                # needs git, node >= 24, npm (~10 s); never calls Google
uv run python bench/baselines/openats_gemini/offline_test.py   # adapter end to end against a local stub
GEMINI_API_KEY=... node bench/baselines/openats_gemini/run.mjs resume.pdf    # a real, paid call
```

`setup.sh` is idempotent. It clones OpenATS at the pinned commit into `vendor/OpenATS`
(gitignored, sparse), refuses to build if `cv-analysis.service.ts` has local
modifications or if `package.json` pins a different `@google/genai` than OpenATS's
lockfile, runs `npm ci`, bundles, and ends with `run.mjs --selftest`: the real upstream
code and the real SDK, with `GOOGLE_GEMINI_BASE_URL` pointed at a local HTTP server that
answers with `test/gemini-response.json` (a hand-written answer in upstream's `ParsedCv`
shape, wrapped in a ```` ```json ```` fence, which upstream strips). It checks the request
(`POST /v1beta/models/gemini-3-flash-preview:generateContent`, the `x-goog-api-key`
header, upstream's prompt as the first part, the PDF as `inlineData` with mime type
`application/pdf`) and that the parsed result equals the stub's answer.

`offline_test.py` does the same through the Python adapter (`adapter.parse()` -> runner
-> upstream -> SDK -> stub), checks the mapped record, checks that an answer with
`isCvOrResume: false` is rejected as upstream rejects it, and checks that without
`GEMINI_API_KEY` `available()` is False and `bench.run` skips the parser. Neither test
sends anything off the machine. **The parser has not been run against the real Gemini
API** (no key was available); the stub reproduces the documented REST shape.

Files:

```
openats_gemini/
  setup.sh            clone pinned commit (sparse) -> npm ci -> build -> offline smoke test
  package.json, package-lock.json   @google/genai 2.32.0 + overrides (+ esbuild-wasm)
  build.mjs           esbuild -> vendor/dist/gemini.cjs (export line + 4 shims, see below)
  shims/              db.ts, r2.service.ts, logger.ts, drizzle-orm.ts
  run.mjs             CLI runner (single, JSONL, --serve, --selftest)
  test/gemini-response.json   hand-written ParsedCv for the offline tests
  offline_test.py     adapter end-to-end test against a local stub
```

## What runs

In the backend, the BullMQ cv-analysis worker calls `cvAnalysisService.runAnalysis()`,
which loads the job from Postgres, fetches the CV from object storage, calls
`ParsedCvWithGemini(pdfBuffer)` (and, in parallel, a second Gemini call that parses the
job description), rejects the CV unless `isCvOrResume && confidence >= 0.6`, matches
skills against the job, makes a third Gemini call for "AI summary" notes, and stores the
match. The parsed CV itself is never returned or stored.

`run.mjs` reads the PDF into a Buffer, calls `ParsedCvWithGemini()` and applies the same
`isCvOrResume` / `confidence >= 0.6` check (copied from `runAnalysis()`, lines 538-542).
A rejected document is reported as a failure, as upstream fails the job. The job
description parse, skill match and summary are about the job, not the CV, and are not
run (they would also cost two more calls per document).

Inside `ParsedCvWithGemini()`, unchanged: the prompt (strict parser and document
classifier; field rules for `listedSkills`, `projectTechnologies`, `impliedSkills`,
`certifications`, `totalExperienceYears`, `jobLevel`), `generateContent({ model:
"gemini-3-flash-preview", contents: [{ text: prompt }, { inlineData: { mimeType:
"application/pdf", data: base64 } }], config: { httpOptions: { timeout: 30_000 } } })`,
then `response.text`, a leading ```` ``` ```` fence stripped, `JSON.parse`. No sampling
parameters are set, so Gemini's defaults apply.

### Changes to make it runnable (complete list)

1. **One appended line.** `ParsedCvWithGemini` is private to its module and its only
   caller never returns its result, so `build.mjs` loads `cv-analysis.service.ts` byte for
   byte and appends `export { ParsedCvWithGemini };`. Nothing in the function changes. The
   build refuses to run if the file no longer has exactly one private
   `async function ParsedCvWithGemini(`.
2. **Four shims** for the module's other imports, none of which `ParsedCvWithGemini()`
   uses. The build checks that all four are in the bundle.
   - `../../db` -> `shims/db.ts`. The real module opens a Postgres pool (pg, drizzle,
     dotenv) on import. Every export throws if touched.
   - `../../shared/services/r2.service` -> `shims/r2.service.ts`. Object storage (AWS
     S3 SDK). The runner reads the file itself. Throws if used.
   - `../../utils/logger` -> `shims/logger.ts`. winston console logger; only
     `runAnalysis()` / `generateAiSummary()` log. Writes to stderr.
   - `drizzle-orm` -> `shims/drizzle-orm.ts`. Only `eq`, only in database queries.
     Throws if used.

`@google/genai` is the real SDK, loaded from `node_modules` (CommonJS entry, as the
backend's CommonJS build loads it).

## Output -> normalized record

Upstream's `ParsedCv` is `documentType`, `isCvOrResume`, `confidence`, `rationale[]`,
`listedSkills[]`, `projectTechnologies[]`, `impliedSkills[]`, `certifications[]`,
`totalExperienceYears`, `jobLevel`.

| Record key | From | Mapping |
|---|---|---|
| `skills` | `listedSkills` | Strings cleaned, case-insensitively de-duplicated. |
| `certifications` | `certifications` | Same. |
| (left out) | `projectTechnologies`, `impliedSkills` | By the prompt, `projectTechnologies` only holds items *not* already in `listedSkills`, taken from project descriptions, and `impliedSkills` are inferred, not written ("github.com URL -> Git"). Neither can add an item of the resume's skills section, which is what `skills` holds (SCHEMA.md), so adding them could only add false positives. |
| (ignored) | `totalExperienceYears`, `jobLevel`, `documentType`, `confidence`, `rationale` | No slot in the schema (`isCvOrResume` / `confidence` drive the rejection above). |
| everything else | (none) | `null` / `[]`: no name, contact details, summary, experience, education, languages or projects. |

## Fairness notes

- It extracts two fields. Everything else scores 0 by design: the feature exists to match
  a CV's skills to a job, not to parse the CV.
- `listedSkills` is defined as skills mentioned *anywhere* in the CV (bullets, projects,
  education too), while the gold `skills` are the skills section's items, so expect
  lower precision on skills. That is upstream's definition, not a mapping artifact.
- The model is a preview model hard-coded upstream; its behaviour can change or it can be
  retired, and no temperature is set, so repeated runs can differ. Record the run date
  with any score.
- PDF only: upstream sends the file as `application/pdf`. DOCX/TXT score as empty.
- Documents Gemini classifies as not a CV, or with confidence below 0.6, are failures (as
  upstream fails the job), and count as empty predictions.
- Latency is one network round trip to Gemini with the whole PDF; it is not comparable to
  local parsers.
