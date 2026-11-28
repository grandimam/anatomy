# OpenATS (chamals3n4) deterministic CV reader: `openats_cvtext`

[chamals3n4/OpenATS](https://github.com/chamals3n4/OpenATS) is an Apache-2.0 applicant
tracking system (Express + TypeScript backend). When a CV arrives, its backend reads the
file with a deterministic, rule-based module, `backend/src/modules/candidate/cv-text/`,
and stores the result for full-text search and filters. This baseline runs that module,
unmodified, and scores what it produces.

| | |
|---|---|
| Version under test | commit `8f3f56ccbc17a354cb3ba861c193935351527702` (2026-11-22, HEAD of `main` and v1.0.0 as of 2026-11-28). `cv-text/` last changed in `393a5fe` (2026-10-13). |
| How it runs | its own TypeScript, unmodified, bundled with esbuild (CommonJS, like the backend's own `tsc` build) and run by Node on the backend's own call path |
| Runtime deps | `unpdf@1.9.1`, the version in OpenATS's `pnpm-lock.yaml` (it has no dependencies of its own) |
| `FORMATS` | `pdf` |
| Adapter | `bench/adapters/openats_cvtext.py` |
| Shims | none |

## Setup

```bash
bash bench/baselines/openats_cvtext/setup.sh    # needs git, node >= 24 (OpenATS "engines"), npm   (~10 s)
node bench/baselines/openats_cvtext/run.mjs resume.pdf            # raw ExtractedCv JSON
uv run python -c "from bench.adapters import openats_cvtext as a; print(a.available(), a.parse('resume.pdf'))"
```

`setup.sh` is idempotent. It clones OpenATS at the pinned commit into `vendor/OpenATS`
(gitignored; sparse: `backend/src/modules/candidate`, `backend/tests/helpers` and the
root and `backend/` files), refuses to build if `cv-text/` has local modifications or if
`package.json` pins a different unpdf than OpenATS's lockfile, runs `npm ci`, bundles,
and ends with a smoke test: a small resume PDF built with the backend's own test helper
(`backend/tests/helpers/pdf.ts`) must come back with sections
`header,summary,experience,education,skills`, the email and the LinkedIn link, education
level `bachelor` and more than 8 years of experience.

Files:

```
openats_cvtext/
  setup.sh            clone pinned commit (sparse) -> npm ci -> build -> smoke test
  package.json, package-lock.json   unpdf 1.9.1 (+ esbuild-wasm for the build)
  build.mjs           esbuild -> vendor/dist/cvtext.cjs + vendor/dist/extract-thread.cjs
  run.mjs             CLI runner (single, JSONL, --serve, --selftest)
```

## What runs

The backend's cv-extract queue worker (`backend/src/queues/cv-extract/worker.ts`) does:

```ts
const file = await r2Service.getResume(resumeKey);     // a Buffer
const cv = await extractCvTextWithTimeout(file);       // own worker thread, 30 s limit
await cvTextService.save(candidateId, resumeKey, cv);  // stores cv.* and cv.profile.*
```

`run.mjs` does the same with the Buffer read from disk, and prints the `ExtractedCv`
instead of storing it. `extractCvTextWithTimeout` starts `extract-thread` in a worker
thread, which calls `extractCvText(buffer)`: detect the file type from the bytes (PDF
only), read each page with unpdf's pdf.js and its own two-column layout code
(`layout.ts`), clean the text (`clean.ts`), reject unusable text (`quality.ts`), and
build the profile (`profile.ts` -> `sections.ts`, `contacts.ts`, `experience.ts`,
`education.ts`). Each document gets a fresh thread, exactly as in production, so the
latency (about 90 ms per document) includes loading pdf.js in that thread.

`build.mjs` writes two files because `extract-with-timeout.ts` finds its thread script
next to itself with its own extension (`path.join(__dirname, "extract-thread" +
path.extname(__filename))`): bundled as `vendor/dist/cvtext.cjs`, that is
`vendor/dist/extract-thread.cjs`. No source file is changed and no import is redirected.

Runner-level choices (not changes to OpenATS code):

- **stdout carries only JSON.** pdf.js warnings (`console.log`) and anything the extraction
  thread prints (Node pipes thread output into the parent's stdout) go to stderr.
- **One long-lived Node process** (`run.mjs --serve`) via `common.JsonLineWorker`, with a
  60 s backstop on top of OpenATS's own 30 s per-file limit.

## What the reader produces

```ts
ExtractedCv { status: "done" | "empty", fileType: "pdf", method: "text", text, searchText,
              pageCount, profile: CvProfile | null }
CvProfile   { sections: { key, heading, text }[],     // key: header | summary | experience |
                                                      // education | skills | certifications |
                                                      // projects | languages | references | other
              experienceYears: number | null,         // estimate from date ranges
              educationLevel: "secondary" | "diploma" | "bachelor" | "master" | "doctorate" | null,
              contacts: { emails[], phones[], links[] } }   // at most 5 each
```

That is all, by design. `profile.ts`: "Job titles, employer names and a list of skills are
deliberately not here: no rule gets them right across layouts, and a wrong value in a
field reads as a fact." There is no name (OpenATS takes it from the application form), no
location, and no experience or education entries.

## Output -> normalized record

| Record key | From | Mapping |
|---|---|---|
| `email` | `contacts.emails[0]` | As is (upstream lower-cases it). |
| `phone` | `contacts.phones[0]` | As is. Upstream only looks for phones in the header section (or the first 600 characters). |
| `linkedin` / `github` / `website` | `contacts.links` | `common.classify_urls`: first link of each kind, routed by host, scheme / `www.` / trailing `/` dropped. Links come from the whole CV, so a project or employer URL can become `github` / `website` (0% false positives on the dev corpus). |
| `summary` | first non-empty `summary` section | Body text, whitespace collapsed. |
| `skills` | every `skills` section | Lines reflowed (below), leading bullets dropped, then `common.split_skill_lines` (split on `,` `;` `\|` and bullets, not inside parentheses; `Label:` prefixes dropped). |
| `certifications` | every `certifications` section | Lines reflowed; one item per line, cut to the name: a trailing `(2024)` is dropped, then the text before the first `,` (outside parentheses) or ` — ` / ` – ` / ` - ` / ` \| `. `Name, Issuer, 2024` -> `Name`. |
| `languages` | every `languages` section | Lines reflowed and split like skills; a parenthesised proficiency is dropped, and in `X: Y` / `X – Y` the language is `X` (`Hindi: Native`, `Turkish – Native speaker`), unless `X` is a label such as `Languages`, then `Y`. |
| `name`, `location`, `experience[]`, `education[]` | (none) | Not produced. `null` / `[]`. |
| `projects` | (none) | Upstream has a `projects` section, but only as text: no names. `[]`. |
| (ignored) | `experienceYears`, `educationLevel` | Document-level estimates with no slot in the schema. A level-only education entry could never match a gold entry (entry matching needs institution or degree), so none is invented. |

`status: "empty"` (a scan, or text that fails upstream's quality check) has
`profile: null` and maps to an empty record. A DOCX or anything else is rejected by
upstream (`UnreadableCvError`: "Word files are not supported yet" / "The file is not a
PDF"), hence `FORMATS = {"pdf"}`.

### List sections: reflow and heading content

The section bodies are visual lines, so lists wrapped at the column edge arrive cut
("Cerner, HIPAA" / "Compliance, Infection Control,"). Without page geometry a wrap can't
always be told from a new row, so only these cases are rejoined:

- a parenthesis left open on the previous line, or a line starting with `(`
  ("Dutch (Professional" / "Working)");
- a word hyphenated at the line end ("Event-" / "Driven Architecture");
- in a delimited list (`,` `;` `|` `·` `•`), unless the line starts a new row (a bullet or
  a `Label:`), when the previous line ends with a separator, or when at least half of the
  lines followed by a continuation end with one (a list wrapped in a narrow column), or
  when the line's first word would not have fitted on the previous line (previous line +
  word longer than 85% of the document's widest line).

Upstream decides a line is a heading when it is short, title-shaped and contains a
keyword, so content can land in the heading itself: "Developer Tools: Celery, Git,
Postman" becomes the heading of a skills section, and "Google Analytics Certification,
Google" the heading of a certifications section. For skills, certifications and
languages, text after a colon in a heading, or a heading containing a comma (real
headings have none), is kept as content of that section.

### Upstream behaviour the adapter does not fix

Seen on the dev corpus; these are reading or sectioning failures, not format differences:

- **Line wraps cut contact details.** An email or LinkedIn URL wrapped in a narrow column
  is cut at the line end ("jenna.stewart6@example.c", "linkedin.com/in/stephe"), and
  `cleanCvText` joins "jenna-" + "stewart" into "jennastewart".
- **Phones only from the header.** In sidebar layouts the phone is not in the text above
  the first heading, so it is missed. Bare domains ("janedoe.dev") are not links to
  upstream's regex.
- **Letter-spaced headings.** "A C A D E M I C  B A C K G R O U N D" collapses to
  "ACADEMICBACKGROUND", which matches no keyword, so that section bleeds into the previous
  one (education lines inside skills).
- **Heading-shaped content.** A line like "Languages: Python, Go" or "EDUCATION &" /
  "TRAINING" (a wrapped heading) starts a section of the wrong kind; LinkedIn-export PDFs
  put the name and headline after the last section, so they end up in it.
- **Grids.** Skills laid out in a table with spaces between cells ("Framer Sketch") read as
  one line and can't be split.

## Fairness notes

In its favour (generous mapping):

- Upstream returns sections as text. The skills, certifications and languages lists, and
  the summary, are this adapter's conversion of that text (reflow, splitting, cutting
  certifications to their names, proficiencies off languages). Upstream itself has no
  such fields, so these scores measure its section split plus our conversion.
- Contact links are routed to linkedin / github / website.

Against it (inherent, not fixed):

- It is not a resume parser: no name, location, experience or education entries, bullets
  or projects. Those groups score 0 by design.
- PDF only. DOCX and TXT documents score as empty predictions, per SCHEMA.md.
- Each document starts a worker thread that loads pdf.js (about 90 ms per document); that
  is OpenATS's production behaviour.
- `experienceYears` depends on today's date (`buildCvProfile(text, today = new Date())`);
  it is not scored.
