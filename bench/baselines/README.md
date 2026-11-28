# Competitor baselines

The competitor parsers we benchmark against, made runnable from the command line and
mapped into the normalized record in [`bench/SCHEMA.md`](../SCHEMA.md).

| Parser | Version under test | How it runs | `FORMATS` | Adapter |
|---|---|---|---|---|
| [OpenResume](https://github.com/xitanggg/open-resume) | commit `4f8255a2c763479837f69f1dccf2a3338730cd79` (2024-10-29, HEAD of `main`) | its own TypeScript parser, unmodified, bundled with esbuild and run by Node | `pdf` | `bench/adapters/openresume.py` |
| [pyresparser](https://github.com/OmkarPathak/pyresparser) | 1.0.6 (PyPI, last release) | isolated Python 3.8 venv with spaCy 2.3.9 | `pdf`, `docx` | `bench/adapters/pyresparser.py` |
| [GATE ResumeParser](https://github.com/gogsbread/ResumeParser) | commit `3f225133` (code from 2015) | its prebuilt jar + GATE 8/ANNIE + Tika on Java 21 (`--add-opens` flags only), persistent worker | `pdf`, `docx`, `txt` | `bench/adapters/gate_resumeparser.py` ([notes](gate_resumeparser/README.md)) |
| [Huly Rekoni](https://github.com/hcengineering/platform/tree/develop/services/rekoni) | commit `74e6e5d5` | Huly's resume-recognition service code, unmodified, esbuild bundle in Node | `pdf`, `docx` | `bench/adapters/rekoni.py` ([notes](rekoni/README.md)) |
| [Horilla](https://github.com/horilla-opensource/horilla) | commit `6c15617b` (2.4.0) | `extract_info()` and helpers extracted verbatim via `ast`; PyMuPDF + spaCy `en_core_web_sm` venv | `pdf` | `bench/adapters/horilla.py` ([notes](horilla/README.md)) |
| [FreeATS](https://github.com/freeats/freeats) | commit `4b4e696c` | the app's own `Candidates::UpdateFromCV` + `CVParser`, Ruby, gems pinned to its lockfile | `pdf` | `bench/adapters/freeats.py` ([notes](freeats/README.md)) |
| [OpenATS (chamals3n4)](https://github.com/chamals3n4/OpenATS): CV text | commit `8f3f56cc` | its `cv-text` module (unpdf + heuristics) via the backend's worker path | `pdf` | `bench/adapters/openats_cvtext.py` ([notes](openats_cvtext/README.md)) |
| OpenATS (chamals3n4): Gemini analysis | commit `8f3f56cc` | its `ParsedCvWithGemini()` prompt verbatim, `gemini-3-flash-preview`; **needs `GEMINI_API_KEY`** | `pdf` | `bench/adapters/openats_gemini.py` ([notes](openats_gemini/README.md)) |
| [OpenATS (academy-ux)](https://github.com/academy-ux/openats) | commit `b407837a` | its text extraction + OCR + LLM parse pipeline verbatim; **needs `GROQ_API_KEY`** (or any OpenAI-compatible endpoint) | `pdf`, `docx`, `txt` | `bench/adapters/openats_llm.py` ([notes](openats_llm/README.md)) |
| [Resume Matcher](https://github.com/srbhr/resume-matcher) | commit `959e4587` (v1.4.0) | its MarkItDown conversion + LLM parse (LiteLLM, Groq `gpt-oss-20b`) verbatim; **needs `GROQ_API_KEY`** | `pdf`, `docx` | `bench/adapters/resume_matcher.py` ([notes](resume_matcher/README.md)) |

Not runnable: **OpenCATS** sends resumes to a hosted SOAP service
(`soap.resfly.com`) that no longer resolves, and **Odoo** resume digitization is
an Enterprise feature backed by Odoo's paid, proprietary IAP OCR service.

API keys for the LLM-based baselines go in `bench/.env` (gitignored, loaded by
`bench/adapters/__init__.py`). Without keys, those adapters report themselves
unavailable and the runner skips them.

Third-party code lives only in gitignored directories (`*/vendor/`,
`*/node_modules/`, `*/.venv/`).

## Setup

```bash
bash bench/baselines/openresume/setup.sh    # needs git, node >= 18, npm   (~25 s)
bash bench/baselines/pyresparser/setup.sh   # needs uv (fetches CPython 3.8) (~50 s)
```

Each script is idempotent and ends with a smoke test. Then:

```bash
node bench/baselines/openresume/run.mjs resume.pdf [more.pdf ...]          # raw OpenResume JSON / JSONL
bench/baselines/pyresparser/.venv/bin/python bench/baselines/pyresparser/runner.py resume.pdf [...]
uv run python -c "from bench.adapters import openresume as a; print(a.available(), a.parse('resume.pdf'))"
```

Both adapters keep one long-lived child process (`run.mjs --serve` / `runner.py --serve`)
and send it one path per line, so per-document time is parsing time, not interpreter
start-up. The worker is thread- and fork-safe, restarts after a crash or timeout
(60 s OpenResume, 180 s pyresparser), and recycles itself every 200 documents.
`run_native(path)` on each adapter returns the parser's raw output, for debugging.

Shared mapping helpers (date ranges, degree level, degree/field split, skill splitting,
URL routing, the subprocess worker) are in `bench/baselines/common.py`.

Files:

```
bench/baselines/
  common.py                      shared mapping helpers + JsonLineWorker
  openresume/
    setup.sh                     clone pinned commit -> npm ci -> build -> smoke test
    package.json, package-lock.json   runtime deps (versions from OpenResume's own lockfile)
    entry.mjs                    re-exports parseResumeFromPdf from the vendor checkout
    build.mjs                    esbuild bundle -> vendor/dist/openresume-parser.cjs
    shims/pdf-worker-entry.cjs   the only shim (see below)
    run.mjs                      CLI runner (single, JSONL, --serve)
  pyresparser/
    setup.sh                     uv venv (3.8) -> pinned requirements -> NLTK data -> smoke test
    requirements.txt             exact verified environment
    runner.py                    CLI runner (single, JSONL, --serve); Python 3.8 compatible
bench/adapters/openresume.py, bench/adapters/pyresparser.py
```

---

## OpenResume

### What runs

`parseResumeFromPdf()` from `src/app/lib/parse-resume-from-pdf/index.ts`, i.e. the full
pipeline readPdf → groupTextItemsIntoLines → groupLinesIntoSections →
extractResumeFromSections, exactly as committed at the pinned hash. `setup.sh` refuses
to build if `vendor/open-resume/src/app/lib` has local modifications.

`build.mjs` uses esbuild (the `esbuild-wasm` build, so there is no native binary or
install script) to strip TypeScript types, resolve the app's `lib/...` path alias
through `vendor/open-resume/tsconfig.json` (`baseUrl: ./src/app`), and write one
CommonJS file, `vendor/dist/openresume-parser.cjs` (17 OpenResume source files).
`run.mjs` loads it.

Runtime dependencies are OpenResume's own, at the exact versions in its
`package-lock.json`: `pdfjs-dist@3.7.107` and `@reduxjs/toolkit@1.9.5` (with
`immer`/`redux`/`redux-thunk`/`reselect` at their lockfile versions). Redux is needed
because `extract-skills.ts` imports `initialFeaturedSkills` from
`lib/redux/resumeSlice`, which calls `createSlice()` when it is imported. Nothing else
from the Next.js app is installed.

**Check:** the runner parses OpenResume's own sample resumes
(`vendor/open-resume/public/resume-example/*.pdf`, which its parser demo page uses)
correctly. For `openresume-resume.pdf` it returns John Doe / hello@openresume.com /
123-456-7890 / NYC, NY / linkedin.com/in/john-doe, 3 jobs, "Bachelor of Science in
Computer Science - 3.8 GPA" with GPA 3.8, project "OpenResume", and featured skills
HTML/TypeScript/CSS... `setup.sh` runs this as its smoke test.

### Shims (complete list)

1. **`pdfjs-dist/build/pdf.worker.entry` → `shims/pdf-worker-entry.cjs`.** The original
   is a webpack-only file, `(typeof window !== "undefined" ? window : {}).pdfjsWorker = require("./pdf.worker.js")`.
   In the browser it puts the worker module on `window.pdfjsWorker`, and pdf.js then runs
   it on the same thread (a "fake worker"). In Node there is no `window`, so it would do
   nothing and export `{}`, which is not a usable `GlobalWorkerOptions.workerSrc`. The shim
   puts the same worker module (`pdfjs-dist/build/pdf.worker.js`, same version) on
   `globalThis.pdfjsWorker` and exports its file path. This is the only redirected import.

Runner-level choices. These are not changes to OpenResume code:

- **Input is a `file://` URL.** The web app passes a `blob:` URL to
  `parseResumeFromPdf(fileUrl)` → `pdfjs.getDocument(fileUrl)`. In Node, pdf.js reads
  `file://` URLs from disk with `fs`. `pathToFileURL` handles spaces, `#` and `?` in paths.
- **`console.log` is routed to stderr** so stdout carries only JSON. pdf.js prints its
  warnings with `console.log`.
- **pdf.js default (modern) build, not `legacy/`.** This is the build the Next.js app
  ships. In 3.7.107 the legacy build hard-requires the native `canvas` package at load
  time in Node (DOMMatrix/Path2D polyfills), and the modern build does not. Node 18+ runs
  the modern build fine.
- **`npm ci --omit=optional`.** This skips pdfjs-dist's optional `canvas`/`path2d-polyfill`.
  They are used only for rendering, never for text extraction.
- **Harmless warning:** for PDFs that use non-embedded base-14 fonts, pdf.js warns
  `fetchStandardFontData: ... "standardFontDataUrl" API parameter is provided`. The app's
  `getDocument(fileUrl)` call doesn't pass that parameter in the browser either. Glyph
  widths come from pdf.js's built-in metrics, and font names such as `Helvetica-Bold`, which
  OpenResume uses for its bold features, are unaffected. Verified on a hand-built PDF.

### Output → normalized record

OpenResume's `Resume` type (`src/app/lib/redux/types.ts`) is
`profile{name,email,phone,url,summary,location}`,
`workExperiences[{company,jobTitle,date,descriptions[]}]`,
`educations[{school,degree,date,gpa,descriptions[]}]`,
`projects[{project,date,descriptions[]}]`,
`skills{featuredSkills[6 × {skill,rating}],descriptions[]}`, and `custom{descriptions[]}`.

| Record key | From | Mapping |
|---|---|---|
| `name`, `email`, `phone`, `location`, `summary` | `profile.*` | Whitespace collapsed. `""` → `null`. |
| `linkedin` / `github` / `website` | `profile.url` | Routed by host (`linkedin.com` → linkedin, `github.com` → github, anything else → website). Leading `http(s)://` and `www.` and a trailing `/` are dropped, matching the bare form in SCHEMA.md. |
| `experience[].title` / `.company` | `jobTitle` / `company` | As is, with one exception: OpenResume has no work-location field, so a location written on the company line ends up inside `company` ("YMCA, Pomona, CA"). A trailing `, <City>, <ST>` (OpenResume's own `matchCityAndState` regex, anchored at the end) or `Remote` is split off into `experience[].location`. |
| `experience[].start` / `.end` | `date` (raw, e.g. "Jan 2020 - Present") | Date-range parser, see below. A single date with no range becomes `start`. |
| `experience[].bullets` | `descriptions` | As is. OpenResume has already removed bullet glyphs. |
| `education[].institution` | `school` | A trailing `, <City>, <ST>` is dropped (the schema has no school location). |
| `education[].degree` / `.field` | `degree` | OpenResume returns one string ("Bachelor of Science in Computer Science"). It is split at the first ` in ` or separator (`,`, `|`, ` - `, en and em dashes): "Bachelor of Science" / "Computer Science". A degree abbreviation followed by the field ("B.S. Computer Science") is split too. LinkedIn-style "Bachelor of Engineering - BE, Computer Science" skips the abbreviation. Parenthesised parts and trailing GPA/honours/date fragments are not used as the field. No split → `field: null`. |
| `education[].degree_level` | `degree` (full string) | Keyword rules, highest level wins: doctorate (PhD, Ph.D., Doctor of, MD, JD, EdD...) > master (Master, M.S., MS, MSc, MA, MBA, M.Eng, M.Tech, ME, MCA, MPhil, MPH, LLM...) > bachelor (Bachelor, B.S., BS, BSc, BA, AB, B.Eng, B.Tech, BE, BBA, BCom, LLB, MBBS...) > associate (Associate, A.A., A.S. with dots, AAS) > high_school (High School, Secondary, HSC/SSC, GED, CBSE, A-level, 12th...) > diploma > certificate. Unrecognised non-empty text → `other`. No degree → `null`. |
| `education[].start` / `.end` | `date` | Same parser. A single date becomes `end` (graduation). "Expected May 2025" → end 2025-05. |
| `education[].gpa` | `gpa` | As is. |
| `skills` | `featuredSkills[].skill` (non-empty) + `descriptions` | Each line is split on `,` `;` `\|` and bullet glyphs, but not inside parentheses, so "Python (Django, Flask)" stays whole. "/" is not a separator (CI/CD). A leading `Label:` of at most 4 words is dropped ("Languages: Python, Go" → Python, Go). A leading "and "/"& " and trailing periods are stripped. Case-insensitive de-dup. |
| `projects` | `projects[].project` | Non-empty names, de-duplicated. |
| `certifications`, `languages` | (none) | Always `[]`. OpenResume has no such fields. |

Entries with every field empty are dropped. `educations[].descriptions`,
`projects[].date/descriptions` and `custom` have no place in the schema and are ignored.

### Date-range parser (both adapters)

`common.parse_date_range(text, single="start"|"end")` scans the string for date tokens
in order and takes the first two as start and end, so any separator works (`-` `–` `—`
`to` `until` `through` `~` ...). Recognised tokens:

- Month names, full or 3-4 letters, with an optional `.`, comma or day ("Sept. 2019", "May 15, 2018") → `YYYY-MM`
- `MM/YYYY`, `M/YYYY`, `MM-YYYY`, `MM.YYYY`, `MM/YY` → `YYYY-MM`
- `YYYY-MM`, `YYYY/MM`, `YYYY.MM` → `YYYY-MM`. "2011-12" is read as Dec 2011, not 2011–2012.
- Year only → `YYYY`. "2015-19" → 2015 / 2019. "Jan '21" → 2021-01.
- Seasons ("Summer 2018") → `YYYY`. A season names no month, and SCHEMA.md says month precision only when a month is shown.
- Present / Current / Currently / Now / Today / Ongoing / "to date" / "till date" → `present`
- "Jan - Mar 2020": a month without a year borrows the next year → 2020-01 / 2020-03.

With a single date, the hint words "since/from" make it a start date, and
"expected/graduated/until/by/class of" make it an end date. Otherwise it goes to
`single`. "Present" alone → `end: present`.

### Things the adapter deliberately does *not* fix

These are parsing failures, not format differences, so they are left as OpenResume
produced them:

- A title and company on one text item, e.g. "Data Scientist, Flipkart", comes back as
  `company` with an empty `jobTitle`. OpenResume treats each PDF text item as atomic,
  and its title keyword matcher fails on "Scientist,". It is not re-split.
- A section heading OpenResume doesn't recognise (anything that is neither bold-and-ALL-CAPS
  nor one of its keywords, e.g. "Languages" or "Certifications") is merged into the
  previous section, so its lines can appear as skills.
- GPAs not in `[0-4].dd` form, such as "CGPA 8.9/10", are missed. They are not
  re-extracted from the degree text.

---

## pyresparser

### Status: runs

pyresparser 1.0.6 depends on spaCy 2.x (its bundled custom NER model is spaCy-2 format
and its code uses the spaCy-2 `Matcher.add(key, None, pattern)` API) and on NLTK
stopwords. This combination works:

- `uv venv --no-project --python 3.8 bench/baselines/pyresparser/.venv` (uv downloads CPython 3.8.20, arm64)
- `spacy==2.3.9` (the last 2.x release, with arm64 wheels), `thinc==7.4.6`, `blis==0.7.11`, `numpy==1.24.4`
- `en_core_web_sm==2.3.1` from the spacy-models GitHub release tarball
- NLTK `stopwords` and `words` in `.venv/nltk_data` (on NLTK's default path)
- The rest is pinned in `pyresparser/requirements.txt`, including `pdfminer.six==20250324`
  and `docx2txt==0.9`. pyresparser only declares lower bounds. The modern pdfminer works
  with its code unchanged, and it is if anything better than the 2019 versions.

**spaCy version check:** the bundled custom NER model (`meta.json`:
`spacy_version >=2.1.4`) was trained with spaCy 2.1. spaCy 2.3.9 loads it with warning
W031 ("may lead to unexpected results"). To rule out an accuracy loss, we also built the
original-era stack: spaCy 2.1.9 + thinc 7.0.8 + `en_core_web_sm` 2.1.0. It has no arm64
wheels, so it needs x86_64 CPython 3.8 under Rosetta plus two source-build workarounds:
`--build-constraints` with `setuptools<60` for `preshed==2.0.1`, which otherwise fails with
`cannot import name 'msvccompiler' from 'distutils'`; and `MACOSX_DEPLOYMENT_TARGET=10.9`
for `blis==0.2.4`, which otherwise fails with `$MACOSX_DEPLOYMENT_TARGET mismatch`.
On our 4 test resumes (3 PDF, 1 DOCX), `get_extracted_data()` was **identical** between
spaCy 2.1.9 and 2.3.9 in every field. We therefore use 2.3.9, which installs from wheels on
arm64 and x86_64 with no compiler.

`runner.py` calls `ResumeParser(path).get_extracted_data()` and returns that dict verbatim,
plus the raw text pyresparser extracted (read from the parser object), which the adapter
uses only to restore document order. The adapter starts the worker with
`PYTHONHASHSEED=0`, so pyresparser's set-based de-duplication is deterministic.

### Output → normalized record

pyresparser returns flat fields: `name`, `email`, `mobile_number`, `skills`,
`college_name`, `degree`, `designation`, `experience`, `company_names`,
`total_experience`, `no_of_pages`.

| Record key | From | Mapping |
|---|---|---|
| `name`, `email` | `name`, `email` | As is. `name` is the custom-NER Name, falling back to the first PROPN-PROPN pair. |
| `phone` | `mobile_number` | As is. |
| `skills` | `skills` | Passed through, case-insensitively de-duplicated. These are matches of `skills.csv` against tokens and noun chunks of the *whole document*, Capitalized, in no order, not a skills section. Expect low precision. That is how pyresparser works, not a mapping artifact. |
| `experience[]` | `designation` + `company_names` | Two independent NER entity lists. pyresparser de-duplicates them through `set()`, which loses document order. Each item is located at its first occurrence in pyresparser's own text, then titles and companies are paired greedily by proximity, closest first, so a title goes with the company written next to it instead of the one at the same list index. Leftovers become title-only or company-only entries. Entries come in document order. `start`/`end`/`location`/`bullets` are `null`/`[]`: pyresparser's `experience` is an undivided list of raw lines from the "experience" section, and splitting it into roles would mean writing a new parser. |
| `education[]` | `degree` + `college_name` | Paired the same way. `degree` is split into degree/field, and `degree_level` derived, with the same rules as OpenResume. Dates and GPA are `null` (not produced). |
| `location`, `linkedin`, `github`, `website`, `summary`, `certifications`, `languages`, `projects` | (none) | `null` / `[]`. pyresparser has no such fields. |
| (ignored) | `experience` lines, `total_experience`, `no_of_pages` | No schema slot. |

### pyresparser bugs that affect its score (left as is)

- **`college_name` is always `null`.** `resume_parser.py` reads `entities['College Name']`
  from the *section* dict (`extract_entity_sections_grad`, whose keys are lowercase section
  names), not from the custom-NER dict, so the lookup always raises `KeyError`.
  `education[].institution` is therefore always `null`. A one-word fix
  (`cust_ent['College Name']`) would recover it. We don't apply it, because the released
  package behaves this way.
- **Phone regex.** The `(\d{3}) ddd-dddd` branch of its triple-quoted regex contains a
  literal newline plus indentation, so it never matches. "(415) 555-0134" comes back as
  "555-0134", and "+91 98765 43210" as "765 4321".
- **DOCX:** `docx2txt` output is joined into one line, so section detection
  (`extract_entity_sections_grad`) finds nothing, and the NER name can swallow the next
  line ("Maria Garcia maria.garcia@outlook.com").
- `FORMATS` excludes `doc` and `txt`. `.doc` needs `textract` and silently returns `" "`
  without it. `.txt` returns `""`. The extension test is case-sensitive (`.PDF` yields no text).

---

## Fairness notes

In OpenResume's favour (generous mapping):

- The date strings, the single degree string, the single URL and the skills lines are
  re-parsed into the schema's structure. Without this, OpenResume would score zero on
  start/end, field, degree_level, linkedin/github/website and skills items purely
  because of its output format.
- Company-line locations are split off ("YMCA, Pomona, CA" → company "YMCA").

Against OpenResume (inherent, not fixed):

- It is PDF-only. DOCX/TXT documents score as empty predictions, per SCHEMA.md.
- By its own documentation it targets single-column English resumes, with section
  headings that are bold and ALL CAPS or match a small keyword list. Two-column layouts
  and unusual headings degrade it heavily.
- It has no fields for certifications, languages or work location (apart from the split-off
  location above), so these are always empty.

pyresparser:

- In its favour: entity order is restored from the text and title/company pairing uses
  proximity, not list position. It runs on spaCy 2.3.9 with a modern pdfminer.six.
- Against it: no dates, bullets, summary, URLs, location, projects, certifications or
  languages at all. Skills are whole-document vocabulary hits. The `college_name` bug
  zeroes institutions.
- **Speed:** `ResumeParser.__init__` calls `spacy.load()` twice (en_core_web_sm and the
  custom model) for *every document*, about 0.5 s per document even in our warm worker.
  That is inherent to its public API, and we do not cache the models. If latency is
  reported, note this. OpenResume takes about 15-30 ms per document in the warm worker.
- A spaCy-2.1-trained model running on spaCy 2.3.9 (W031) could cost some NER accuracy
  relative to its original environment. See the caveat above.
