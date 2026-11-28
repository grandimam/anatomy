# Resume Matcher baseline

[Resume Matcher](https://github.com/srbhr/resume-matcher) (Apache-2.0, ~29k stars) parses a
resume by converting it to Markdown with MarkItDown and asking an LLM, through LiteLLM, to
fill its `ResumeData` schema. This baseline runs that ingestion path unmodified, on Groq,
with `openai/gpt-oss-20b`, the same model the academy-ux OpenATS baseline uses by default.

| | |
|---|---|
| Version under test | commit `959e4587dab33d7ff849d822b8182e11e7669dfc` (2026-11-16, HEAD of `main`, backend v1.4.0) |
| How it runs | upstream's backend package (`apps/backend/app`), unmodified, in an isolated CPython 3.14.7 venv with upstream's hash-locked `requirements-lock.txt` |
| LLM | Groq, `openai/gpt-oss-20b`, `https://api.groq.com/openai/v1` (upstream's `groq` provider, see below) |
| `FORMATS` | `pdf`, `docx` |
| Adapter | `bench/adapters/resume_matcher.py` |

Third-party code lives only in gitignored directories: `vendor/resume-matcher/` (sparse
checkout of `apps/backend`) and `.venv/`.

## Setup and use

```bash
bash bench/baselines/resume_matcher/setup.sh     # needs git + uv; ~2.5 min the first time, ~4 s after
```

The script is idempotent: it fetches the pinned commit (blobless, sparse: `apps/backend`),
refuses to continue if `apps/backend/app` has local modifications, creates the venv with a
stable, GIL-enabled uv-managed CPython 3.14 (upstream's `.python-version`; the lock has no
`cp314t` wheels), installs `requirements-lock.txt` with `--require-hashes`, and runs a smoke
test. **The smoke test never calls an LLM**: it converts upstream's own fixture
`tests/fixtures/ats/renders/single-column.pdf` with upstream's converter and prints the
resolved LLM settings from LiteLLM's bundled model registry.

Then put the key in `bench/.env` (gitignored; `bench/adapters/__init__.py` loads it):

```
GROQ_API_KEY=...
```

```bash
uv run python -m bench.run --corpus bench/corpus --parsers resume_matcher --out bench/results_resume_matcher
bench/baselines/resume_matcher/.venv/bin/python bench/baselines/resume_matcher/runner.py resume.pdf   # raw output
bench/baselines/resume_matcher/.venv/bin/python bench/baselines/resume_matcher/runner.py --config      # settings, no call
```

Without a key, `available()` is False and `bench.run` prints
`parser 'resume_matcher' is not available on this machine; skipping`.

| Variable | Default | Meaning |
|---|---|---|
| `GROQ_API_KEY` | (none) | API key. Required. |
| `RESUME_MATCHER_API_KEY` | (none) | Overrides `GROQ_API_KEY`. |
| `RESUME_MATCHER_BASE_URL` | `https://api.groq.com/openai/v1` | Upstream's `LLM_API_BASE`. |
| `RESUME_MATCHER_MODEL` | `openai/gpt-oss-20b` | Upstream's `LLM_MODEL`. |
| `RESUME_MATCHER_PROVIDER` | `groq` | Upstream's `LLM_PROVIDER`. |
| `RESUME_MATCHER_MAX_ATTEMPTS` | `6` | Adapter-level attempts per document for transient errors. |
| `RESUME_MATCHER_MAX_WAIT` | `300` | Give up at once when the server asks to wait longer than this (seconds). |

## What runs

`runner.py` executes the body of upstream's upload endpoint, `POST /resumes/upload`
(`app/routers/resumes.py`, `upload_resume`), without the database writes:

| Step | Upstream code (all under `apps/backend/app/`) |
|---|---|
| Upload checks: `.pdf`/`.docx` only, at most 4 MB, not empty | `routers/resumes.py` `_validate_upload_type`, `MAX_FILE_SIZE`. That module imports the database, so these three checks are restated in `runner.py`. |
| 240 s budget for the whole request | `ai_budget.py` `operation_budget(settings.request_timeout_seconds)`, as `AIOperationRoute` wraps every POST |
| Document to Markdown | `services/parser.py` `parse_document` -> `_parse_document_sync`: PDF/DOCX container validation (pdfminer, zip bounds), then `MarkItDown().convert()` (markitdown 0.1.9. PDF: pages that pdfplumber flags as tables/forms are rendered as aligned text, otherwise the whole document goes through pdfminer.six `extract_text`. DOCX: mammoth -> HTML -> Markdown) |
| Size check | `ai_limits.py` `require_source_size` (200k characters) |
| LLM parse | `services/parser.py` `parse_resume_to_json`: `prompts/templates.py` `PARSE_RESUME_PROMPT` filled with `RESUME_SCHEMA_EXAMPLE`, system prompt "You are a JSON extraction engine...", `llm.py` `complete_json(..., retries=3, response_validator=_validate_parsed_resume)` |
| Post-processing | `restore_dates_from_markdown` (puts months the model dropped back from the Markdown), `restore_skills_from_markdown` (appends skills the model dropped from skill-list lines), then `ResumeData.model_validate` (`schemas/models.py`) and the non-empty check |

`complete_json` is upstream's whole response handling: JSON mode when the model supports
it, extraction of the JSON object from the reply (code fences, `<think>` blocks, truncation
checks), up to 3 content retries with a corrective hint, a fallback to prompt-only JSON if
the server rejects `response_format`, and the LiteLLM Router's transport retries.

### Model configuration

The runner sets upstream's own settings (pydantic-settings environment variables, the
mechanism documented in upstream's `.env.example`) before importing upstream code:
`LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-20b`, `LLM_API_BASE=https://api.groq.com/openai/v1`,
`LLM_API_KEY=<key>`. `REASONING_EFFORT`, `DATABASE_URL`, `LITELLM_LOCAL_MODEL_COST_MAP` and
the like are removed from the child environment so upstream's defaults apply. Upstream's
package init sets `LITELLM_LOCAL_MODEL_COST_MAP=True`, so model capabilities come from the
registry bundled with the pinned LiteLLM 1.109.1 and nothing is fetched at import.

**Why the `groq` provider and not `openai_compatible`.** Groq is reached through its
OpenAI-compatible API either way. Upstream has a first-class `groq` provider: LiteLLM model
`groq/openai/gpt-oss-20b`, which posts to `https://api.groq.com/openai/v1/chat/completions`,
and `get_model_name()` has a branch written for exactly this kind of model id ("Groq models
can have publisher namespaces (e.g., openai/gpt-oss-120b ...)"). Upstream's generic
`openai_compatible` provider (meant for llama.cpp, vLLM and LM Studio) does not fit Groq,
which we checked against the local stub:

- With `LLM_MODEL=openai/gpt-oss-20b`, `get_model_name()` keeps the name, and LiteLLM reads
  the `openai/` prefix as its provider and sends `"model": "gpt-oss-20b"`, which is not a Groq
  model id. A user would have to enter `openai/openai/gpt-oss-20b`.
- The model is then unknown to LiteLLM's registry, so `get_safe_max_tokens()` falls back to
  4096 output tokens instead of 8192. That is tight for a reasoning model, because
  reasoning tokens count against the cap.
- Upstream never reads `LLM_API_KEY` for `openai_compatible`
  (`_PROVIDERS_WITHOUT_ENV_KEY_FALLBACK`). The key would have to come from the Settings key
  store.

`RESUME_MATCHER_PROVIDER=openai_compatible RESUME_MATCHER_MODEL=openai/openai/gpt-oss-20b`
still runs that path (the runner then puts the key in the stubbed key store, see below).

### Request parameters (all set by upstream; nothing is overridden)

Checked with `runner.py --config` and on the wire with the stub's request log:

| Parameter | Value | Where upstream sets it |
|---|---|---|
| model | `openai/gpt-oss-20b` (LiteLLM `groq/openai/gpt-oss-20b`) | `get_model_name` |
| messages | system (extraction instruction + "You must respond with valid JSON only...") + user (`PARSE_RESUME_PROMPT`) | `parse_resume_to_json`, `complete_json` |
| `temperature` | **0.1** on the first attempt. 0.3 / 0.5 / 0.7 only on content retries (unparseable or invalid JSON). | `_get_retry_temperature` (sent because the registry lists `temperature` for this model) |
| `seed` | not sent | upstream never sets one |
| `response_format` | `{"type": "json_object"}` | `_supports_json_mode` (registry lists `response_format`) |
| `max_tokens` | 8192 | `get_safe_max_tokens(DEFAULT_JSON_MAX_TOKENS=8192)`, model limit 65536 |
| `reasoning_effort` | not sent, so Groq's default for gpt-oss applies | `REASONING_EFFORT` unset (upstream default `None`) |
| timeout | 360 s per call, capped by the 240 s request budget | `_calculate_timeout("json", 8192, "groq")`, `remaining_timeout` |
| transport retries | 429: 3, 5xx: 2, timeout: 2 (LiteLLM backoff, honours `Retry-After`). 400/401: 0. | `_build_router` `RetryPolicy` |

### Stubs (complete list)

1. **`app.database` -> in-memory key store.** `get_llm_config()` -> `load_config_file()` ->
   `get_api_keys_from_config()` lazily imports `app.database.db` (SQLAlchemy over SQLite in
   `data_dir`) only to read the encrypted API keys saved in the Settings page. The stub's
   `db.get_api_key_ciphertexts()` returns `{}`, so upstream falls back to `LLM_API_KEY`, as
   it does for a key set in `.env`. For `openai_compatible`/`ollama`, which never read
   `LLM_API_KEY`, the stub holds the key encrypted with upstream's own `app.crypto.encrypt`,
   as if saved in Settings. Any other `db` attribute raises. Nothing else from the
   database layer is reachable on this path.
2. **`DATA_DIR` -> a fresh temp directory**, removed when the worker exits. No stale
   `config.json` is read, and upstream's Fernet secret (created only on the
   `openai_compatible` path) is throwaway.

Not used at all: FastAPI app, routers, job queue, Playwright PDF rendering, MCP server.

Runner-level choices. These are not changes to upstream code:
- One long-lived process (`runner.py --serve`) and one asyncio event loop for all documents,
  like the app's single uvicorn worker, so LiteLLM's HTTP clients are reused.
- stdout is reserved for JSON (LiteLLM prints help banners with `print()`), and the
  `pdfminer` logger is set to ERROR (it logs one "Could not get FontBBox" warning per
  glyph for some fonts). These affect logging only.
- A LiteLLM `CustomLogger` records per-call token usage and status in `llm_calls`. It only
  observes.
- Error messages pass through upstream's `redact_credentials`, and the literal key is masked.
  The key is never written to disk or logs. It lives only in the worker's environment.

### Rate limits and failures

Documents run sequentially (the runner calls `parse` one at a time, through one worker). One
adapter attempt is one upstream upload request, with the Router's own retries inside. On
a transient failure (HTTP 429, any 5xx, connection error, timeout or worker hang) the
adapter waits and tries again: 10, 20, 40, 80, 120 s (plus up to 1 s of jitter), never
less than the server's `Retry-After`, for up to `RESUME_MATCHER_MAX_ATTEMPTS`=6 attempts.
If `Retry-After` exceeds `RESUME_MATCHER_MAX_WAIT`=300 s (a daily quota), the document
fails at once instead of stalling the run. Final failures, and every non-transient error
(400, 401, the model returning no valid JSON after upstream's 3 retries, an empty resume),
raise `ResumeMatcherError`, which `bench.run` records as a failed document (scored as an
empty prediction).

## Output -> normalized record

Upstream's `ResumeData` (`app/schemas/models.py`): `personalInfo{name,title,email,phone,location,website,linkedin,github}`,
`summary`, `workExperience[{title,company,location,years,description[],descriptionStyles[]}]`,
`education[{institution,degree,years,description}]`, `personalProjects[{name,role,years,description[]}]`,
`additional{technicalSkills[],languages[],certificationsTraining[],awards[]}`, and
`customSections{key: {sectionType: text|itemList|stringList, ...}}`.

| Record key | From | Mapping |
|---|---|---|
| `name`, `email`, `phone`, `location`, `summary` | `personalInfo.*`, `summary` | Whitespace collapsed. `""` -> `null`. |
| `linkedin` / `github` / `website` | `personalInfo.linkedin/github/website` | Routed by host with `common.classify_urls` (bare form, no scheme, `www.` or trailing `/`). A value with no telling host, e.g. a bare handle, stays in the slot the model chose if that slot is still empty. |
| `experience[]` | `workExperience[]` | `title`, `company`, `location` as is. `years` ("Jan 2020 - Present") -> `start`/`end` with `common.parse_date_range` (a single date becomes `start`). `bullets` = every `description` row (upstream already strips bullet glyphs). Rows styled `plain` are kept too, because models also use `plain` for bullets written without a glyph. |
| `education[]` | `education[]` | `degree` ("B.S. Computer Science", "Bachelor of Science in Physics") is split into `degree`/`field` with `common.split_degree_field`. `degree_level` comes from the full degree string. `years` -> `start`/`end`, a single date becoming `end` (graduation). `gpa`: the schema has no GPA field, so the number is taken from "GPA 3.8", "CGPA: 9.4/10", "3.8 GPA" or "3.8/4.0" in `degree` or `description`. |
| `skills` | `additional.technicalSkills` (+ custom sections whose key contains `skill`/`competenc`) | `common.split_skill_lines`: "Languages: Python, Go" -> Python, Go. Upstream's `---` row-break markers are dropped. |
| `languages` | `additional.languages` (+ custom `*language*` sections) | Split on `,;\|`, proficiency dropped: "English (Native)", "Hindi - Fluent", "German: B2" -> the language name. |
| `certifications` | `additional.certificationsTraining` (+ custom `*certif*`/`*licen*` sections, item titles) | A trailing year or date ("(2021)", ", Mar 2020") and an issuer after an en/em dash or `\|` are dropped. A spaced hyphen is kept ("Solutions Architect - Associate"), and so is ", Issuer" (ambiguous). |
| `projects` | `personalProjects[].name` (+ custom `*project*` section item titles) | Names, de-duplicated. |
| (ignored) | `personalInfo.title`, `awards`, project roles/years/descriptions, other custom sections | No schema slot. |

Entries with every field empty are dropped. Order is upstream's (document order in practice).

### Left as upstream produced it

- `restore_skills_from_markdown` can append non-skills from Markdown lines that mix skills
  with other items (e.g. "linkedin" from a sidebar line). `restore_dates_from_markdown`
  rewrites year-only dates with month dates from the Markdown when it finds a unique match.
  Both are upstream post-processing and are kept.
- The model may normalize text it copies (dates are reformatted by instruction, "Current" ->
  "Present"), merge or split bullets, or file a section under `customSections`. Only the
  custom-section names above are routed.
- TXT is not accepted by upstream's upload endpoint, so TXT documents score as unsupported,
  per SCHEMA.md. MarkItDown would read a `.txt`, but the app refuses it.

## Offline verification (no key, no network)

`stub_llm.py` is a stdlib chat-completions server shaped like Groq's (LiteLLM's Groq
transformer reads `service_tier`). For each request it finds the corpus document whose
gold email appears in the prompt and answers with that gold record rewritten in
`ResumeData` form ("Mar 2021 - Present", "B.Sc. in Public Health", "English (Professional)",
"GPA: 9.4"). It tests the plumbing and the mapping. It is not a model.

```bash
uv run python bench/baselines/resume_matcher/stub_llm.py --port 8765 \
    --manifest bench/corpus/manifest.jsonl --log /tmp/stub.jsonl --fail-first 2 &
RESUME_MATCHER_API_KEY=offline-dummy RESUME_MATCHER_BASE_URL=http://127.0.0.1:8765/v1 \
    uv run python -m bench.run --corpus bench/corpus --parsers resume_matcher --out /tmp/rm_offline --limit 5
```

Results on 2026-11-28 (r0001-r0005: 4 PDF, 1 DOCX):
- Wire request as in the table above: model `openai/gpt-oss-20b`, temperature 0.1,
  `response_format` json_object, max_tokens 8192, no seed, no reasoning_effort.
- The first two requests got 429. LiteLLM's Router retried, and the third succeeded.
- Overall 99.7. Contact, experience, bullets, education, summary and other sections were
  all 100. Skills were 98.2: the only misses were the two extra items appended by upstream's
  `restore_skills_from_markdown` ("linkedin", "HIPAA").
- With a stub that always answers 429 and `RESUME_MATCHER_MAX_ATTEMPTS=2`: 2 x 4 requests,
  then the document was recorded as `error` ("... after 2 attempt(s) (HTTP 429)").
- With no key set, `bench.run` skipped the parser cleanly.
- The `openai_compatible` path also ran end to end. Model `gpt-oss-20b` on the wire, or
  `openai/gpt-oss-20b` with the double prefix, and max_tokens 4096.

## Fairness notes

- **Non-deterministic.** Temperature is 0.1, not 0, there is no seed, and Groq doesn't
  guarantee identical outputs, so scores vary somewhat between runs. Report the run date,
  and ideally run more than once. Upstream raises the temperature on content retries.
- **Same model as OpenATS, different harness.** Both use Groq `openai/gpt-oss-20b`. Each
  parser keeps its upstream's own prompt, temperature, JSON mode and token cap. Here that is
  0.1 / json_object / 8192, with Groq's default reasoning effort.
- **In its favour:** it is an LLM, so it handles layouts, unusual headings, multi-column
  text and title/company splits that rule-based parsers miss. The mapping is generous:
  degree/field split, GPA pulled from free text, proficiency and issuer/year stripped from
  languages and certifications, `Label:` skill lines split, custom sections routed.
- **Against it:** no TXT input. No GPA field (it is recovered from text when written). The
  model may paraphrase or reformat, which costs exact-match points. Upstream's skill
  restoration can add stray items. Text extraction is MarkItDown/pdfminer, with no layout
  analysis, so two-column PDFs can reach the model as interleaved text.
- **Latency is not comparable to local parsers.** Per-document time is network round-trip
  plus generation (reasoning included) plus any 429 backoff sleeps, which the runner's
  `mean s`/`p95 s` include. `run_native(path)["llm_calls"]` holds per-call seconds and
  token counts, and `["seconds"]` splits conversion from the LLM step. Worker start-up
  (importing LiteLLM, ~5-15 s) falls on the first document.
- **Cost.** This is an estimate, not measured, because no live run has been made yet.
  LiteLLM's registry prices `groq/openai/gpt-oss-20b` at $0.075 per M input tokens and
  $0.30 per M output tokens. A document is one call: the prompt is about 1.5-2.5k tokens (the
  schema example and rules are about 1k), and the output, reasoning plus JSON, is about
  2-4k. That is roughly $0.001 per document, about $0.10-0.15 for the corpus's 105
  PDF/DOCX documents (the 15 TXT files are never sent).
  Free-tier per-minute token limits are small next to ~5k tokens per document, so expect
  429s and long runs. The adapter waits them out.
- **Data leaves the machine.** Every resume is sent to Groq. The synthetic corpus is
  fine, but don't point this at real resumes casually.
