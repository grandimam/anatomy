# Rekoni (Huly) baseline

[Rekoni](https://github.com/hcengineering/platform/tree/develop/services/rekoni) is the
document-recognition service of the [Huly](https://github.com/hcengineering/platform)
platform (EPL-2.0). Huly's recruiting module calls it when a recruiter drops a CV into
"New talent". It is the resume parser embedded in an open-source ATS. This directory
makes it runnable from the command line. `bench/adapters/rekoni.py` maps its output into
the normalized record in [`bench/SCHEMA.md`](../../SCHEMA.md).

| | |
|---|---|
| Version under test | `hcengineering/platform` commit `74e6e5d53d8c86a93854283dbd5410bdd54a2012` (2026-10-06, "Windows development support without WSL (#11061)"), the most recent commit touching `services/rekoni` on `develop` as of 2026-11-28 |
| How it runs | Rekoni's own TypeScript, unmodified, bundled with esbuild and run by Node through the same code path as `POST /recognize` |
| `FORMATS` | `pdf`, `docx` |
| Stubs | none |
| Adapter | `bench/adapters/rekoni.py` |

## Setup

```bash
bash bench/baselines/rekoni/setup.sh      # needs git, node >= 18, npm   (~10-20 s)
node bench/baselines/rekoni/run.mjs resume.pdf [more.pdf resume.docx ...]   # raw ReconiDocument JSON / JSONL
uv run python -c "from bench.adapters import rekoni as a; print(a.available(), a.parse('resume.pdf'))"
```

`setup.sh` is idempotent:

1. It fetches only `services/rekoni` at the pinned commit into `vendor/platform/`
   (gitignored), using `git fetch --depth 1 --filter=blob:none` and a cone-mode sparse
   checkout. That is about 6 MB, with no monorepo history and no other directories. It refuses to build if
   `services/rekoni` has local modifications.
2. It runs `npm ci` from `package.json` / `package-lock.json` (see "Dependencies").
3. It runs `build.mjs`, which writes `vendor/dist/rekoni-parser.cjs`.
4. It runs `smoke.mjs` (see "Check").

Network use is github.com and the npm registry only.

Files:

```
bench/baselines/rekoni/
  setup.sh                    sparse fetch at pinned commit -> npm ci -> build -> smoke test
  package.json, package-lock.json   runtime deps at the versions in upstream's pnpm-lock.yaml
  entry.mjs                   bundle entry: Rekoni's functions + recognize() (the /recognize handler body)
  build.mjs                   esbuild bundle -> vendor/dist/rekoni-parser.cjs (upstream's esbuild settings)
  run.mjs                     CLI runner (single file, JSONL, --serve)
  smoke.mjs                   replays Rekoni's own unit tests against the bundle
bench/adapters/rekoni.py
```

The adapter keeps one long-lived `run.mjs --serve` worker and sends it one path per line.
It uses `JsonLineWorker` from `../common.py`, which is thread- and fork-safe, restarts after a crash or a 60 s
timeout, and recycles every 200 documents. In that warm worker a document takes about
50 ms on average (p95 about 0.2 s). `run_native(path)` returns the raw `ReconiDocument`.

## What runs

Huly's client (`packages/rekoni/src/index.ts`, `recognizeDocument`) uploads the file as
multipart form data with `type = file.type` (the browser's MIME type) and
`name = file.name`. The server's `/recognize` handler (`services/rekoni/src/server.ts`) then does this:

- `type === 'application/pdf'` → `extractDocument(body)` (`process.ts`). pdf.js 2.12.313
  (legacy build) extracts text lines with heights, link annotations and images (`extractpdf.ts`,
  using sharp for images). Format detection follows: podbor.io (a link to `app.podbor.io`) →
  HeadHunter (an embedded image matching HH's logo, compared with Jimp) → LinkedIn (PDF
  metadata `Author == "LinkedIn"`) → otherwise generic. Then `parsePodborIO` /
  `parseHeadHunter` / `parseLinkedin` / `parseGenericResume`, avatar selection, and
  `capitalizeName` on both name fields. The response body is the `ReconiDocument`.
- Anything else → `extract(name, type, body)` (`extractors/index.ts`: pdf via `pdftotext`,
  rtf via `unrtf`, html via html-to-text, doc via `antiword`, docx via mammoth → html-to-text).
  Whitespace is then normalized, each text line becomes one item with height 0, and the result goes to
  `parseGenericResume`.

`server.ts` itself can't be imported without starting Express, JWT checks and the
metrics context. So `entry.mjs` contains `recognize(name, type, body)`, which is the
body of that handler with only the HTTP plumbing removed (token decode, multipart stream
read, the concurrency queue, `res.status`/`res.json`). Both branches and the
text-normalization lines are copied verbatim. To keep that copy honest, `build.mjs` pins
the sha256 of `server.ts` and refuses to build if the file changes, for example when the pin moves.
`recognizeFile(path)` reads the file and sets `name = basename(path)` and
`type = mime-types.lookup(path)`. That gives `application/pdf`, the OOXML type for `.docx`, and
`text/plain` for `.txt`, which is what a browser's `File.type` gives for these extensions.

On an error, the server answers 400 with `{error: JSON.stringify(err)}`. The runner reports the real
error message instead, and the adapter raises, so the document counts as a failure.

### Stubs (complete list)

**None.** No `@hcengineering/*` module is on the parse path. `process.ts`,
`extractpdf.ts`, `generic.ts`, `headhunter.ts`, `linkedin.ts`, `podborio.ts`,
`skills.ts`, `utils.ts`, `tempfile.ts` and `extractors/*` import only npm packages.
Workspace packages (`@hcengineering/analytics-service`, `core`, `platform`,
`server-core`, `server-token`) are imported only by `server.ts`, `jwt.ts` and
`config.ts` (HTTP server, JWT, metrics), and those files are not bundled. `build.mjs` fails if
any `@hcengineering/*` import is ever reached. The bundle contains 16 Rekoni source files.

### Build and runner choices

None of these are changes to Rekoni code.

- **esbuild settings follow upstream's `services/rekoni/esbuild.js`.** These are bundle, platform node,
  `.node` files via the file loader, and `canvas`/`sharp`/`pdfjs-dist` external (loaded from
  `./node_modules` at runtime, as in upstream's Docker image). Upstream also minifies. We keep
  names and skip minification, which changes no behaviour. We use `esbuild-wasm` 0.25.12, the same
  version as upstream's `esbuild` 0.25.12, built for wasm (no native binary).
- **tsconfig.** `services/rekoni/tsconfig.json` extends the monorepo's
  `foundations/utils/packages/platform-rig/profiles/default/tsconfig.json`, which the
  sparse checkout doesn't contain. `build.mjs` passes that file's options that esbuild reads
  (`target: esnext`, `strict`, `experimentalDecorators`, `esModuleInterop`,
  `isolatedModules`) as `tsconfigRaw`.
- **Working directory.** `extractpdf.ts` gives pdf.js the cwd-relative paths
  `./node_modules/pdfjs-dist/cmaps/` and `./node_modules/pdfjs-dist/standard_fonts/`. In
  upstream's image these resolve against the app directory. `run.mjs` resolves input paths, then
  `chdir`s to this directory so the same relative paths resolve. pdf.js prints no font or cmap
  warnings on the corpus.
- **`console.*` → stderr**, so stdout carries only JSON. Rekoni's extractors and pdf.js log
  with `console.log`.
- **Node.** Tested on Node 26.13.1. Upstream runs in `hardcoreeng/rekoni-base:v20250916`. A
  harmless `DEP0005 Buffer()` deprecation warning on stderr comes from jimp's bundled
  pngjs, which decodes Rekoni's embedded HeadHunter logos on every PDF.
- **External binaries are not installed.** `antiword` (`.doc`), `unrtf` (`.rtf`) and
  `pdftotext` (used only for a PDF sent with a non-PDF MIME type) are not needed for
  pdf/docx uploads, and the corpus has no doc/rtf.

### Dependencies

These are the packages the parse path imports, at the exact versions resolved for
`services/rekoni` in the monorepo's `common/config/rush/pnpm-lock.yaml` at the pinned commit:

| Package | Version | Used by |
|---|---|---|
| `pdfjs-dist` | 2.12.313 | `extractpdf.ts` (legacy build) |
| `sharp` | 0.34.5 | `extractpdf.ts`, image → PNG/JPEG for avatar and HH-logo detection |
| `jimp` | 0.16.13 | `headhunter.ts`, HH logo diff |
| `libphonenumber-js` | 1.12.26 | `generic.ts`, `headhunter.ts`, `linkedin.ts` |
| `email-addresses` | 5.0.0 | `generic.ts`, `headhunter.ts` |
| `@anticrm/skillset` | 0.6.0 | `skills.ts`, the skills vocabulary |
| `mammoth` | 1.11.0 | `extractors/docx.ts` |
| `html-to-text` | 9.0.5 | `extractors/html.ts` (also used for docx and rtf) |
| `mime-types` | 2.1.35 | `extractors/*` (and `recognizeFile` for `File.type`) |

npm would pick newer patch releases for 14 transitive packages, so `package.json`
`overrides` pins them to upstream's lockfile versions. After that, every runtime entry in
`package-lock.json` (161, plus the `esbuild-wasm` build tool) matches a version in
upstream's pnpm lockfile. Optional dependencies are
installed because sharp's prebuilt libvips (`@img/sharp-<platform>`) is one.

### Check

`smoke.mjs` replays the assertions of Rekoni's own unit tests at the pinned commit
(`src/__tests__/demo.test.ts`, `hh.test.ts`, `docx.smoke.test.ts`) on the demo files
shipped in `services/rekoni/demo/`, through `recognizeFile`. It covers 4 HeadHunter PDFs (logo
detection via sharp + Jimp), 1 podbor.io PDF, 2 generic PDFs (including avatar
extraction, `avatarName: img_p0_1.jpeg`) and the docx extractor, and runs `run.mjs` once end to
end. All assertions pass. Name, email, phone, city, skype, linkedin and github values match
exactly, including libphonenumber's `+7 952 929 53 49` formatting.

## Supported formats

`FORMATS = {"pdf", "docx"}`.

- **txt: not supported.** No extractor matches `text/plain`. `extract()` returns
  `{matched: false, content: ''}`, and `/recognize` answers 200 with an empty document
  (`firstName: "", lastName: "", skills: []`). This was verified on the corpus. Scoring txt as
  "unsupported" or as Rekoni's empty answer gives the same (empty) prediction.
- **docx** goes through mammoth → html-to-text → `parseGenericResume`. The PDF path's
  format detection and `capitalizeName` don't apply, and every line has height 0.

## Output → normalized record

`ReconiDocument` (`src/types.ts`) has `format`, `firstName`, `lastName`, `title?`,
`avatar*?`, `email?`, `phone?`, `city?`, `skype?`, `linkedin?`, `gmail?`, `github?`,
`facebook?`, `telegram?`, `twitter?` and `skills[]`. `RekoniModel`, the intermediate
form that `extractDocument` also returns, holds only text lines (items, widths, height), link
annotations, images and the PDF author. **Rekoni extracts no experience, education,
summary, certifications, languages or projects**, so those stay `[]`/`null`.

| Record key | From | Mapping |
|---|---|---|
| `name` | `firstName`, `lastName`, `format` | Rebuilt in the order the format's parser took the two parts from the name line, see below. |
| `email`, `phone` | `email`, `phone` | As is. The phone is libphonenumber's `formatInternational()`. |
| `location` | `city` | As is. |
| `linkedin`, `github` | `linkedin`, `github` | Scheme, `www.` and trailing `/` dropped (the bare form in SCHEMA.md). |
| `website` | (none) | `null`. Rekoni has no personal-website field, and skype/telegram/twitter/facebook aren't one. |
| `skills` | `skills` | Items kept as is. An item that still contains a separated list (`,` `;` `\|` bullets) would be split with `common.split_skill_lines`, but this never happens on the corpus. Case-insensitive de-dup. |
| (dropped) | `title` | A headline ("Senior Data Engineer"). There is no schema slot for it, and it isn't turned into an experience entry. |
| (dropped) | `avatar*`, `skype`, `telegram`, `twitter`, `facebook`, `gmail`, `format` | No schema slot. |

### Name order

`parseGenericResume` and `parseHeadHunter` follow the surname-first convention of
Russian CVs. They put the **first** token of the name line in `lastName` and the rest in
`firstName`. Upstream's own `hh.test.ts` pins this: a generic PDF headed "Dmitry
Prosolupov" must give `lastName: "Dmitry"`, `firstName: "Prosolupov"`. Huly's talent
form has a "Swap first and last names" button next to the name fields for this reason
(`plugins/recruit-resources/src/components/CreateCandidate.svelte`).
`parseLinkedin` and `parsePodborIO` store the given name first. The schema wants the name as
written, so the adapter emits `lastName + " " + firstName` for formats `unknown` and
`headhunter`, and `firstName + " " + lastName` for `linkedin` and `podbor`. This uses only
Rekoni's own `format` output and recovers exactly the tokens and order Rekoni read.

This is the one mapping decision that moves the score. A literal `firstName + " " + lastName`
would score name accuracy **0.0** instead of 84.2 (PDF-only 100.0), and overall 4.8
instead of 6.5 (PDF-only 5.2 instead of 7.3).

### Parsing failures the adapter does not fix

- **Phones.** `parsePhoneNumber(line)` runs with no default country, so it only finds numbers
  written in international form. "(415) 555-0134", "07700 900267" and "06 50 92 57 97" are never
  found. It parses whole lines, so a contact line that also holds text can fail as well.
  Phone accuracy is 42.6 (PDF-only 44.1).
- **Location and URLs are never set on the generic path.** Only the HH, LinkedIn and podbor parsers
  read city and LinkedIn/GitHub. All 105 PDF/DOCX documents in the corpus are detected as
  `unknown` (generic), so location, linkedin and github are always `null`.
- **Skills.** The generic parser starts a skills block only on a text run that is exactly
  `skills`, `skills & expertise` or `навыки`. It then keeps runs of the same height that are
  themselves a vocabulary skill. Otherwise `parseSkillsRaw` takes every `@anticrm/skillset` entry longer than
  3 characters that appears anywhere in the document as a case-sensitive substring
  (e.g. "Engineering", "Software", "Java" inside "JavaScript"). Precision is 0.25 and recall
  0.12. This resembles pyresparser's whole-document matching.
- **docx name.** On the non-PDF path the name is the first text line. In `docx_table`
  the name sits in the right-hand table cell, which mammoth reads after the main column, so
  4 of 15 documents get no name or a heading ("Work Experience").
- **Wrapped emails.** `linkedin_like` PDFs wrap long emails across two lines
  ("jenna.stewart6@example.c" / "om"). The generic parser takes the first line, which truncates
  9 of 15 emails.

## Scores (full corpus, 120 docs)

`uv run python -m bench.run --corpus bench/corpus --parsers rekoni --out bench/results_rekoni`.
The run fails on 0 documents, the 15 txt documents score as unsupported, and two runs give identical predictions.

| View | overall | contact | skills F1 | name | email | phone | location | linkedin |
|---|---|---|---|---|---|---|---|---|
| All formats | 6.5 | 29.5 | 15.9 | 84.2 | 80.0 | 42.6 | 0.0 | 0.0 |
| PDF only (75) | 7.3 | 33.2 | 17.8 | 100.0 | 88.0 | 44.1 | 0.0 | 0.0 |

Experience, bullets, education, summary and other sections are all 0.0 (not produced). The
overall score averages seven field groups, and Rekoni outputs fields for only two of them
(contact, skills), so its structural ceiling is about 28.6.

## Fairness notes

In Rekoni's favour:

- The name is rebuilt in document order from its surname-first fields (see above). A literal
  first+last join would zero name accuracy.
- Upstream's own transitive dependency versions and esbuild settings are reproduced, and its
  unit tests pass on the bundle.

Against Rekoni (inherent or corpus-related, not adjusted):

- **Its LinkedIn parser never runs.** Rekoni detects LinkedIn exports by PDF metadata
  `Author: LinkedIn`, and reads email and the LinkedIn URL from `mailto:`/link annotations. Real
  LinkedIn "Save to PDF" files have both. The synthetic `linkedin_like` PDFs (HeadlessChrome/Skia)
  have neither, so they go to the generic parser. As a side experiment (not part of the
  score), scratch copies of the 15 `linkedin_like` PDFs were given an incremental update
  setting `/Author (LinkedIn)`. On those copies Rekoni scored 19.1 instead of 5.6 on that template:
  skills F1 98.9 from "Top Skills", location 87, name 100, but email 0 because there are no annotations.
  The corpus overall would go from 6.5 to 7.2, and PDF-only from 7.3 to 8.4.
- **Phone trunk prefix.** For numbers written like "+31 (0)6 58 40 23 65", Rekoni returns the
  correct international form "+31 6 58402365". The evaluator compares the last 10 digits, and
  the gold keeps the "(0)", so 4 documents lose phone credit for a correct number. The
  adapter can't know whether the resume wrote "(0)", so this is left as is.
- **txt** isn't supported (15 of 120 documents score empty), per SCHEMA.md.
- **Huly's client post-processes skills.** `CreateCandidate.svelte` re-splits Rekoni's
  skills against the workspace's existing skill tags before saving them. That depends on
  workspace data and isn't part of Rekoni, so it isn't reproduced. The benchmark scores Rekoni's
  raw `skills`.
- Rekoni targets Russian-market CVs (HeadHunter, podbor.io) and LinkedIn exports. Its
  generic fallback was never meant to produce structured experience or education.
