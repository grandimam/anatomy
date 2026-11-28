# academy-ux/openats ("Source") LLM resume parser: `openats_llm`

[academy-ux/openats](https://github.com/academy-ux/openats) (formerly adamperlis/openats;
the app calls itself "Source") is an AGPL-3.0 applicant tracking system (Next.js +
Prisma). It reads every resume's text itself (pdf.js via unpdf, its own DOCX/RTF/ODT/TXT
readers, Tesseract OCR for scans) and, when configured, sends that text to an LLM over
an OpenAI-compatible chat-completions API to get a structured profile
([`docs/resume-parsing.md`](https://github.com/academy-ux/openats/blob/main/docs/resume-parsing.md)).
This baseline runs that pipeline, unmodified, outside the app.

| | |
|---|---|
| Version under test | commit `b407837adcedc51e0b2fd8e8f45c7c82c6ac463d` (2026-09-26, "Source: the open-source ATS", the repository's only commit, HEAD of `main` as of 2026-11-28) |
| How it runs | its own TypeScript, bundled with esbuild (ES modules) and run by Node; text extraction and OCR in the app's own worker threads |
| Default model | `openai/gpt-oss-20b` on Groq (upstream default); any OpenAI-compatible endpoint |
| Runtime deps | `unpdf@1.8.1`, `pdfjs-dist@6.1.200`, `tesseract.js@7.0.0`, `@tesseract.js-data/eng@1.0.0`, `word-extractor@1.0.4`, all transitive versions as in openats's `package-lock.json` (`package.json` overrides pin `wasm-feature-detect` and the optional `@napi-rs/canvas`, which npm would resolve differently) |
| `FORMATS` | `pdf`, `docx`, `txt` (upstream also reads DOC, ODT, RTF and HTML; the corpus has none) |
| Adapter | `bench/adapters/openats_llm.py` |
| `available()` | **False unless `RESUME_PARSER_BASE_URL`, `RESUME_PARSER_API_KEY` or `GROQ_API_KEY` is set** and upstream's own config check (`describeResumeParser()`) says parsing is `on` |
| License | AGPL-3.0. Its code stays in `vendor/` (gitignored) and is only run, never copied into this repository. |

## Environment

Read by upstream's `resumeParserConfig()` exactly as in the app (`docs/resume-parsing.md`,
"Settings"):

| Variable | |
|---|---|
| `GROQ_API_KEY` | Turns parsing on with Groq (`https://api.groq.com/openai/v1`, model `openai/gpt-oss-20b`). Simplest setup. |
| `RESUME_PARSER_API_KEY` | A key; takes precedence over `GROQ_API_KEY`. Alone, it is used with Groq. |
| `RESUME_PARSER_BASE_URL` | Any OpenAI-compatible endpoint instead of Groq (DeepInfra `https://api.deepinfra.com/v1/openai`, OpenRouter `https://openrouter.ai/api/v1`, Ollama `http://localhost:11434/v1`, ...). Known hosted providers need `RESUME_PARSER_API_KEY`; a private/loopback host needs none. |
| `RESUME_PARSER_MODEL` | The model. Default `openai/gpt-oss-20b` on Groq, DeepInfra and OpenRouter; **required** for any other endpoint (e.g. `gpt-oss:20b` on Ollama). |
| `RESUME_PARSER_TIMEOUT_MS` | Per HTTP attempt, default 20000 (use 120000 for a local model). |
| `RESUME_PARSER_MAX_CHARS` | UTF-8 bytes of resume text sent, default 12000. |
| `RESUME_PARSER=off` | Turns parsing off (then `available()` is False). |
| `OCR_LANGS` | Tesseract languages for scans, default `eng` (others need their `@tesseract.js-data/<lang>` package). |
| `OPENATS_NODE` | Optional path to the `node` binary. |

They can also go in `bench/.env` (gitignored), which `bench/adapters/__init__.py` loads
for variables that are not already set. `RESUME_PARSER_DAILY_LIMIT`,
`RESUME_PARSER_GLOBAL_DAILY_LIMIT` and `RESUME_PARSER_EXCLUDE_ORGS` are app bookkeeping
and have no effect here.

Cost and limits, from upstream's docs: about 3,000 input + 1,200 output tokens per
resume, about $0.0006 per resume on Groq's gpt-oss-20b (September 2026 prices), so about
$0.07 for a 120-document corpus. Groq's free tier allows about 40 resumes a day; a
rate-limited document fails with `provider_rate_limited` once upstream's one short retry
is used up.

## Setup and checks (offline)

```bash
bash bench/baselines/openats_llm/setup.sh                    # needs git, node >= 20, npm (~125 MB of deps); no LLM call
node bench/baselines/openats_llm/run.mjs --text resume.pdf   # the text the LLM would get (offline)
node bench/baselines/openats_llm/run.mjs --config            # upstream's view of the config (no network)
uv run python bench/baselines/openats_llm/offline_test.py    # adapter end to end against a local stub
GROQ_API_KEY=... node bench/baselines/openats_llm/run.mjs resume.pdf   # a real, paid call
```

`setup.sh` is idempotent. It clones openats at the pinned commit into `vendor/openats`
(gitignored; sparse: `src/server/{text,ocr,resume-parse}`, the files directly in the root,
`src/` and `src/server/`, the resume-parse cron route and `docs/`), refuses to build if
that code has local modifications or if `package.json` pins anything other than the
versions in openats's `package.json`, runs `npm ci`, bundles, and ends with an offline
smoke test on openats's own test fixtures, with the expectations of its own tests:
`resume.pdf` must contain "Rowan Q. Testperson", the email and the phone; `resume.docx`
must be read; `scan-letter.pdf` (a scan) must come out of text extraction `EMPTY` and out
of OCR `OK` with "ROWAN Q. TESTPERSON" (confidence 92 here).

`offline_test.py` points `RESUME_PARSER_BASE_URL` at a local stub of the chat-completions
API and runs a TXT, a DOCX and a PDF resume through `adapter.parse()`: Python adapter ->
runner -> upstream extraction (worker thread) -> `sanitizeResumeText()` ->
`completeResumeJson()` -> stub -> `validateParsedResume()` -> mapping. The stub checks
the request (upstream's system prompt, the resume between random markers, strict
`json_schema` `response_format` with upstream's schema, `max_tokens: 3000`,
`stream: false`, `reasoning_effort: "low"` and no `temperature` for gpt-oss, no key sent
to a local server) and answers with a schema-valid profile that also carries an invented
email and phone, which upstream's validator must drop, and a "Jan 2017" date it must
normalize to `2017-01`. It also checks that a 401 is reported as `provider_auth`, that a
400 refusing `json_schema` makes upstream retry with `json_object` and its JSON-only
prompt, and that without any of the three variables `available()` is False and
`bench.run` skips the parser. **No LLM API was called** (no key was available); the stub
speaks the documented chat-completions shape.

Upstream's text extraction also ran over the whole dev corpus offline
(`run.mjs --text`): all 75 PDF, 30 DOCX and 15 TXT files come out `OK`.

Files:

```
openats_llm/
  setup.sh            clone pinned commit (sparse) -> npm ci -> build -> offline smoke test
  package.json, package-lock.json   runtime deps at openats's versions (+ esbuild-wasm)
  build.mjs           esbuild -> vendor/dist/{openats-llm,extract.worker,pages.worker}.mjs
  run.mjs             CLI runner (--text, --config, single/JSONL, --serve)
  offline_test.py     adapter end-to-end test against a local chat-completions stub
```

## What runs

`run.mjs` makes, for one file, the calls the app's database-driven steps make for a
resume uploaded on the careers page (file references are to the pinned commit):

1. **Apply** (`src/server/applications.ts:64-65`): `extractText({ data, source: 'apply',
   timeoutMs: 5000 })`. `ENCRYPTED` is refused.
2. **Text backfill** (`src/server/resume-text.ts:36,139`): a `FAILED` extraction is
   retried with `timeoutMs: 20_000`, up to `MAX_TEXT_ATTEMPTS` (3) attempts in all.
3. **OCR** (`src/server/resume-ocr.ts:41,136-137`): text status `EMPTY` or `UNSUPPORTED`
   -> `ocrDocument(data, { engine, timeoutMs: 60_000, source: 'backfill' })`, one
   `createOcrEngine()` per run, `FAILED` retried up to `MAX_OCR_ATTEMPTS` (3).
4. **Parse** (`src/server/resume-parse/run.ts:58,148,483-502`): only if the apply-time
   status was `OK`, `FAILED` or `EMPTY` (`parseQueueFields`) and there is text:
   `cfg = resumeParserConfig(process.env)`;
   `text = sanitizeResumeText(resumeText, cfg.maxChars)`;
   `result = await completeResumeJson(cfg, text, { deadline: now + 240_000 })`;
   `profile = validateParsedResume(result.raw, text).profile`.

All of that is upstream code, unchanged: the format sniffer and readers; text
normalization; the OCR page scan (pdfjs-dist) and Tesseract settings; the system prompt,
the random resume markers and the input sanitizing; the strict JSON schema; the request
body per provider profile (Groq / DeepInfra / OpenRouter / generic, gpt-oss vs other
models); the client's retries and fallbacks (429/5xx once, 413 with half the text,
`finish_reason: length` with a larger budget, `json_schema` -> `json_object` -> none,
`json_validate_failed` salvage); and the validator (contact details must appear in the
resume, planted "note to the AI" sentences, dates to `YYYY` / `YYYY-MM` / `present`,
length caps).

Left out, as bookkeeping: claiming rows, leases, daily limits, the crons' 15-minute retry
schedule (a `FAILED` parse is retried up to 3 times in the app; here it is one attempt,
which itself makes up to 3 HTTP calls), the self-tests, and `fillContactFromResume()`,
which copies a few fields onto the candidate (the parsed profile itself is what the app
stores). None of the bundled files imports the database, the cron, Next.js or any other
app module (their `@prisma/client` imports are type-only and vanish), so **there are no
shims**: the modules that touch the database (`run.ts`, `resume-text.ts`,
`resume-ocr.ts`, `applications.ts`, `fill.ts`) are simply not bundled, and `run.mjs`
makes their calls (the constants they use are copied with line references).

### The one build-time rewrite: worker URLs

The app reads documents in worker threads started as
`new Worker(new URL('./extract.worker.ts', import.meta.url), ...)` (`text/host.ts:68`)
and `new Worker(new URL('./pages.worker.ts', import.meta.url), ...)`
(`ocr/pages-host.ts:24`). Next.js's bundler compiles each worker into its own file and
rewrites that URL to it. `build.mjs` does the same: it bundles the two workers as
`vendor/dist/extract.worker.mjs` and `vendor/dist/pages.worker.mjs` and rewrites the file
name in exactly those two expressions (it refuses to build if either is not found
exactly once). All other source is loaded byte for byte. So extraction runs as in
production: in a worker thread with a 256 MB heap limit, an RSS watchdog and real
timeouts, and the OCR page scan in a thread of its own. This also matters for
correctness: unpdf and pdfjs-dist each put their pdf.js worker on
`globalThis.pdfjsWorker`. When both ran in one thread (upstream's in-process mode,
`TEXT_EXTRACT_WORKER=0`, which this runner tried first), the OCR scan picked up unpdf's
worker, whose image decoders are stubbed out, and found no scanned pages in the scan
fixture.

Runner-level choices: the working directory is the baseline folder (upstream finds
pdfjs-dist's CMaps/fonts and the Tesseract data from `process.cwd()`, as from the app
root); stdout carries only JSON (everything else, including worker-thread output, goes
to stderr); the runner exits explicitly when done, because the app's extraction thread
stays alive for a minute after its last job (`idleMs`); one long-lived process per
benchmark run (`--serve`, `common.JsonLineWorker`, 420 s backstop per document).

## Output -> normalized record

Upstream's validated `ResumeProfile` (`src/server/resume-parse/validate.ts`): `name`,
`headline`, `location`, `summary`, `emails[]`, `phones[]`, `links[]`, `skills[]` (at most
40), `experience[{title, company, location, start, end}]` (at most 20),
`education[{school, degree, field, start, end}]` (at most 10).

| Record key | From | Mapping |
|---|---|---|
| `name`, `location`, `summary` | same | Whitespace collapsed. |
| `email` / `phone` | `emails[0]` / `phones[0]` | As validated (both must appear in the resume text). |
| `linkedin` / `github` / `website` | `links` | `common.classify_urls`: first of each kind by host; scheme, `www.` and trailing `/` dropped (upstream adds `https://` to bare links). |
| `skills` | `skills` | Cleaned, case-insensitively de-duplicated. |
| `experience[]` | `experience` | `title`, `company`, `location` as is; `start` / `end` already normalized by upstream (`YYYY`, `YYYY-MM`, `present`, else `null`). `bullets: []` (not in upstream's schema). Order as returned ("most recent first" per the prompt; entry matching is order-independent). |
| `education[]` | `education` | `school` -> `institution`; `degree`, `field` as is, except: no `field` -> split from the degree with `common.split_degree_field` ("Bachelor of Science in Computer Science"), and a field repeated at the end of the degree is cut off it. `degree_level` derived from the degree with `common.degree_level` (same rules as the other baselines). `gpa: null` (not in upstream's schema). |
| (ignored) | `headline` | A current title or tagline; no slot. |
| `certifications`, `languages`, `projects` | (none) | Not in upstream's schema. `[]`. |

## Fairness notes

In its favour:

- `degree_level` is derived and degree/field split when the model returns them together;
  links are routed to linkedin / github / website.
- Scans are OCR'd (the app's own Tesseract step), which the deterministic parsers can't do.

Against it (inherent, not fixed):

- Its schema has no bullets, GPA, certifications, languages or projects, so those score 0.
- Only the first `RESUME_PARSER_MAX_CHARS` (12,000 bytes by default) of text is sent:
  content past that in a long resume is lost.
- The validator drops contact details it can't find in the text (an email not written
  there; a phone whose digits are not whole, consecutive digit groups of one number in the
  text) and any date not in a form it reads (`"Summer 2018"` -> `null`). That guards
  against invented values, and can also drop a value the model reformatted.
- Results depend on the endpoint and model; report which (`RESUME_PARSER_MODEL`,
  provider). gpt-oss models run with their default sampling (upstream sends no
  `temperature` for them, `0` for other models), so repeated runs can differ; report the
  mean of several runs, with the date.
- Latency is LLM round trips; it is not comparable to local parsers.
