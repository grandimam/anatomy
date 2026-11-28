# anatomy blind benchmark

This benchmark measures how well resume parsers (anatomy, OpenResume, pyresparser, ...) turn a
resume file into structured data. It has three parts:

1. a **deterministic synthetic corpus** of realistic resumes (PDF, DOCX, TXT) with exact gold records,
2. a **parser-agnostic evaluator**, and
3. a **runner** that drives parser adapters and prints a comparison.

The corpus is **blind**: it was designed from how real resumes look, without reading any parser's
code, so no parser's heuristics are baked in. Keep it that way. When you extend the generator,
model real documents, not the failure modes of one parser.

The record format, corpus layout and adapter interface are defined in [`SCHEMA.md`](SCHEMA.md).

## Quick start

```bash
# 1. generate the corpus (about 35 s for 120 docs; needs pdflatex and Google Chrome)
uv run python -m bench.generate --n 120 --seed 7 --out bench/corpus

# 2. run parsers and score them
uv run python -m bench.run --corpus bench/corpus --parsers anatomy,openresume --out bench/results

# sanity check: the oracle must score 100 and the empty parser 0
uv run python -m bench.run --corpus bench/corpus --parsers gold_oracle,empty --out bench/results
```

Useful options:

| command | what it does |
|---|---|
| `bench.run ... --limit 20` | only the first 20 documents |
| `bench.run ... --template linkedin_like,latex_classic` | only some templates |
| `bench.run ... --format pdf` | only some formats |
| `bench.run ... --diff anatomy` | write per-document diffs to `bench/results/diffs/anatomy/` (`index.md` lists docs worst-first; add `--diff-all` to include perfect docs) |
| `bench.run ... --reuse` | re-score existing `*.predictions.jsonl` without re-running parsers |
| `bench.generate.check --corpus bench/corpus` | re-run the gold/render consistency check |
| `bench.evaluate --corpus bench/corpus --predictions bench/results/x.predictions.jsonl` | score a predictions file on its own |
| `bench.generate ... --templates txt_plain,docx_classic --n 16` | generate only some templates |

Requirements: `pdflatex` at `/Library/TeX/texbin/pdflatex` (BasicTeX is enough) and Google Chrome at
`/Applications/Google Chrome.app` for headless PDF printing. Python dependencies are in the
`bench` dependency group (`faker`, `scipy`, `jinja2`, `tabulate`, `python-docx`, plus the project's
`rapidfuzz` and `pypdfium2`).

## The corpus

`bench/corpus/manifest.jsonl` has one line per document:
`{"id", "file", "format", "template", "tags", "gold"}`. Documents are in `bench/corpus/docs/`.
For a given `--n` and `--seed` the output is identical: the manifest and every document are
byte-identical across runs, whatever the parallelism. pdflatex runs with `SOURCE_DATE_EPOCH`,
Chrome's PDF timestamps are pinned, and DOCX zip entries get fixed dates.

### Templates (spread evenly)

| template | format | what it imitates |
|---|---|---|
| `latex_classic` | pdf | "Jake's Resume" LaTeX: centered small-caps name, `\|`-separated contact line, small-caps headings with rules, tabular entries with right-aligned dates and locations. Compiled with pdflatex (lmodern, Times or LM Sans). |
| `html_single` | pdf | single-column HTML/CSS resume, several heading styles, printed with headless Chrome |
| `html_sidebar` | pdf | CSS-grid two-column layout; sidebar (left or right, light or dark) has contact, skills, education, languages (and sometimes certifications); main column has summary and experience |
| `html_modern` | pdf | full-width colored header band with name and contact, flexbox right-aligned dates; some documents use a two-column body |
| `linkedin_like` | pdf | LinkedIn "Save to PDF" export: sidebar with Contact / Top Skills / Languages / Certifications / Honors-Awards; main column with name, headline, location, Summary, Experience (`January 2020 - Present (4 years 11 months)`, location line, grouped roles with a total duration), Education (`Bachelor of Science - BS, Computer Science · (2013 - 2017)`), and "Page N of M" footers |
| `docx_classic` | docx | python-docx: heading paragraphs (bottom-bordered, built-in Heading 1, or caps), dates right-aligned with tab stops, Word list bullets or typed glyphs |
| `docx_table` | docx | python-docx two-column layout table: shaded sidebar cell plus main cell |
| `txt_plain` | txt | plain text: underlined, colon, `##` or dashed headings; right-padded, pipe or stacked entries; hard-wrapped at 72–80 columns or unwrapped |

### What varies (recorded in `tags`)

Every document records its choices as `key:value` tags, so you can slice results:

- **section headings** (`heading:`): Experience / Work Experience / Professional Experience /
  Employment History / Career History / Work History / Relevant Experience / Employment, and
  synonyms for the other sections (Profile, Core Competencies, Academic Background, ...)
- **date format** (`date:`, `edu_date:`): `Jan 2020`, `January 2020`, `Jan. 2020`, `01/2020`,
  `2020-01`, `01.2020`, year-only; education may use a different format or show only the end date;
  internships may show seasons (`season_dates`, e.g. `Summer 2020`)
- **range separator** (`sep:`): ` – `, `–`, ` — `, ` - `, ` to `; **present marker** (`present:`):
  Present / Current / Now
- **entry layout** (`layout:`): title-first, company-first, `Title, Company`, `Title at Company`,
  `Company | Title`, `Title — Company`; **multiple roles at one company** shown under a single
  company header (`two_roles_same_company`)
- **bullets** (`bullets:`): • ▪ – - * ◦ ➢, Word list bullets (`auto`), or paragraph descriptions
  (`paragraph`)
- **length** (`pages:`): 1 or 2 pages (PDF counts are exact; DOCX/TXT are estimates);
  summary or objective present or absent (`has_summary`, `has_objective`)
- **contact**: international phone formats (US/CA 555-01xx, UK Ofcom drama ranges, AU ACMA ranges,
  plausible formats elsewhere); with or without LinkedIn / GitHub / website (`has_*`); URL style
  (`url:` bare / www / https); location style (`location_fmt:`); labeled contact items
  (`contact_labels`)
- **education**: GPA present or not (`gpa`; US 4.0 and Indian 10-point scales); degree spellings
  by country (B.S., BSc, B.Sc., Bachelor of Science, B.Tech, B.E., BASc, B.Com, BBA, BFA, MBA,
  M.S., MSc, MEng, Ph.D., Pharm.D., Associate of Arts / Science, High School Diploma, Diploma,
  bootcamp Certificate); degree/field format (`degree_fmt:`); expected graduation
  (`expected_graduation`); honors and coursework lines
- **skills** (`skills:`): comma list, categorized lines (`Languages: Python, Go`), bullet grid,
  chips, one per line, or LinkedIn "Top Skills" (3 items)
- **certifications** (`cert_fmt:` name, name + year, name + issuer, ...) and **spoken languages**
  with proficiency (`lang_fmt:` `Spanish (Professional)`, `Spanish – Professional`,
  `Spanish: C1`, LinkedIn `Spanish (Professional Working)`)
- **people and content**: 30 countries, names from Faker locales plus hand-written romanized lists
  (Arabic, Korean, Vietnamese, Filipino, Pakistani, Igbo, Malay), 13 profession families (software,
  data, devops, design, marketing, finance, healthcare, operations, sales, product/project, HR,
  engineering, education) with career ladders, promotions, internships, students, career changers
  (bootcamps), and people who moved countries. Employers mix well-known real companies with invented
  ones. Universities come from 30 countries. Skills come from a broad hand-written vocabulary,
  including niche tools (Temporal, ClickHouse, Dagster, Kinaxis, Medidata Rave, STAAD.Pro, ...).
  All personal data is fictitious (`example.com` emails, reserved phone ranges where they exist).

### Gold conventions

The gold record is built from the same resolved document the renderer prints, so it describes
exactly what is on the page.

- Text fields are **as written**: `B.S.` vs `Bachelor of Science`, `San Francisco, CA` vs
  `San Francisco, California, United States`, LinkedIn's `Bachelor of Science - BS`.
- `degree` is the degree as printed and `field` is the major (`B.S. in Computer Science` ->
  `B.S.` + `Computer Science`). Degrees with no major (`MBA`, `High School Diploma`, `Pharm.D.`)
  have `field: null`.
- Dates are `YYYY-MM` if the document shows a month, `YYYY` if it shows only a year, and `present`
  for ongoing roles, whatever the word on the page (Present / Current / Now).
  - **Seasons** (`Summer 2020`) show no month, so they are gold `"2020"`.
  - **A single displayed date** sets start = end: `Summer 2020` gives `"2020"`/`"2020"`, and a
    year-only role inside one year (`2019`) gives `"2019"`/`"2019"`.
  - **Education showing only one date** (`May 2017`, `Expected May 2027`) has `start: null` and
    `end` set.
- Fields a template doesn't show are `null`. For example, if experience locations are hidden, each
  entry's `location` is `null`.
- Multiple roles under one company header become separate experience entries, each carrying the
  company (and the shared location).
- LinkedIn exports print a location line per role. That line is the entry's `location`.
- `bullets` are the bullet texts without glyphs. A paragraph description is one bullet holding the
  whole paragraph.
- `skills` are exactly the items in the skills section (category labels excluded; LinkedIn Top
  Skills only). Coursework lines, project tech lists and bullet mentions are not skills.
- `certifications` are certificate **names** only (no issuer or year). `languages` are language
  names only (no proficiency). `projects` are project names only.
- `gpa` is the number as printed (`3.85`, `8.7`).
- Phone is gold as printed. Contact URLs are gold as printed (scheme, `www.`); the evaluator
  ignores those differences.
- Headlines, awards, interests, honors and coursework are printed but have no schema field. They
  are realistic noise.

### Consistency check

After rendering, `bench.generate` extracts the text of every document (pypdfium2 for PDFs,
python-docx for DOCX) and verifies that every gold value occurs in it. Text is squashed to
lowercase, accent-free alphanumerics, so wrapping, hyphenation and ligatures don't matter. A
corpus should report `120/120 documents fully consistent with gold`. The check guards against
renderer bugs; it does not prove that nothing extra was printed.

## Metrics

All comparisons are in `bench/evaluate.py`.

**Normalization** (text fields): NFKC, lowercase, apostrophes removed, other punctuation replaced by
spaces except `+`, `#` and `.` inside tokens (so `C++`, `C#`, `Node.js`, `3.8`, `B.S` survive;
a trailing period does not), whitespace collapsed.

**Fuzzy match**: `rapidfuzz.fuzz.ratio >= 90` on normalized strings. Every text metric is also
reported with **exact** matching (normalized equality); see the `overall (exact)` column and the
`exact` / `f1_exact` keys in `scores.json`.

**Special comparators**:

- Email: lowercase equality (`mailto:` ignored).
- Phone: equality of the last 10 digits.
- URLs: equality ignoring scheme, `www.`, trailing slash and case.
- Dates: exact equality after mapping present-words to `present`. The `year_accuracy` key gives
  partial credit when the year (first 4 characters) matches.
- `degree_level`: exact equality.
- `gpa`: numeric equality of the first number.

**Scalars** (name, email, phone, location, linkedin, github, website): `accuracy` over documents
where gold is non-null. `false_positive_rate` is computed over documents where gold is null: the
share where the parser still returned something.

**Experience and education entries**: predicted entries are paired with gold entries by Hungarian
assignment (scipy `linear_sum_assignment`) on a combined similarity. Pairs below 0.4 are left
unmatched.

- Experience similarity: `0.4·title + 0.4·company + 0.2·dates`.
- Education similarity: `0.5·institution + 0.3·degree + 0.2·dates`.
- Text similarity is `ratio/100`. Dates score 1 for exact, 0.5 for same year.

Reported per field (accuracy over gold entries whose field is non-null; unmatched gold entries
count as wrong):

- experience: title, company, location, start, end
- education: institution, degree, degree_level, field, start, end, gpa

Entry-level precision/recall/F1 counts an entry as **correct** only if title/institution AND
company/degree match fuzzily AND start and end match exactly.

**Bullet recall**: share of gold bullets found in the matched predicted entry. A gold bullet is
found if a predicted bullet has `ratio >= 90`, or if it is contained (`partial_ratio >= 90`) in
the concatenation of that entry's predicted bullets. So parsers that merge, split, or
paragraph-ize bullets are not penalized for segmentation. Bullet precision is reported too.

**Set fields** (skills, certifications, languages, projects): one-to-one fuzzy item matching
(Hungarian on `ratio >= 90`). Precision, recall and F1 are micro-averaged over the corpus.
Duplicate predictions are collapsed.

**Summary**: `token_set_ratio/100` averaged over documents with a gold summary (0 if the parser
returned none), plus a false-positive rate.

### Overall score

`overall` is the **unweighted mean of seven field-group scores**:

| group | score |
|---|---|
| contact | mean accuracy of the 7 scalar fields |
| experience | mean of title, company, location, start, end accuracy and experience entry F1 |
| bullets | experience bullet recall |
| education | mean of institution, degree, degree_level, field, end, gpa accuracy and education entry F1 |
| skills | skills F1 |
| summary | mean summary similarity |
| other_sections | mean F1 of certifications, languages, projects |

A group or field with no gold (and no predictions) in a slice is left out of the mean.
`overall (exact)` repeats the computation with exact text matching. False-positive rates are
reported but **not** part of `overall`. Folding nulls into accuracy would give an empty parser
large free credit on fields that are usually absent (GitHub, website).

### Breakdowns

Every report has `all`, `pdf_only`, `by_template` and `by_format`. **PDF only** exists because some
parsers (OpenResume) only read PDFs. Their headline comparison should use the PDF-only view, where
every parser sees the same documents. In the `all` view, a document in a format the adapter does
not list in `FORMATS` is scored as an empty prediction (per SCHEMA.md), so lacking DOCX/TXT support
costs points there.

**Runtime**:

- `fail %`: exceptions / attempted documents.
- `unsupported`: documents skipped because of `FORMATS`.
- `mean s` and `p95 s`: wall-clock per `parse` call, measured in-process.

## Reading the results

`bench/run.py` writes:

- `bench/results/<parser>.predictions.jsonl`: one row per document with `status`
  (`ok` / `error` / `unsupported`), `seconds`, `error`, a traceback, and the coerced `prediction`.
- `bench/results/scores.json`: every metric above for every parser, for `all`, `pdf_only`,
  `by_template` and `by_format`, plus runtime stats.
- `bench/results/summary.md`: the markdown tables printed to the terminal. These are: the overall
  comparison (all formats and PDF-only), key fields, overall by template and by format, and
  false-positive rates.
- with `--diff <parser>`: `bench/results/diffs/<parser>/<id>.md` (field-by-field ✓/✗, entry
  pairings, missed bullets, missed/extra list items) and an `index.md` sorted worst-first.

## Adding a parser

Create `bench/adapters/<name>.py` exposing `NAME`, `FORMATS`, `available()` and `parse(path)`.
`parse` returns a record in the SCHEMA.md format. Then run
`uv run python -m bench.run --parsers <name>`. Adapters whose `available()` is false are skipped
with a warning.

Two sanity adapters are included:

- `gold_oracle` returns the manifest gold and must score 100.
- `empty` returns an empty record and must score 0.

## Limitations

- **Synthetic is not real.** The documents are generated, so their wording, entry structure and
  vocabulary are cleaner and more regular than real resumes. Real resumes have typos, inconsistent
  formatting within one document, creative section names, tables of skills with ratings, icons,
  photos, headers/footers with contact details, and multi-column text that wraps around images.
  Scores here are an upper bound on real-world quality, and the ranking of parsers on real data
  may differ. A small, hand-labeled set of real (consented, anonymized) resumes would be the most
  valuable addition.
- **Template coverage.** Eight template families with internal variation cover common layouts but
  not, for example: Canva/Word design templates with text boxes and shapes, scanned or image-only
  PDFs (no OCR cases), Europass CVs, academic CVs with publications, non-English resumes,
  right-to-left scripts, ATS exports, multi-page tables, or text in headers/footers.
- **Repetition.** Bullets come from per-profession template pools with numeric slots, so a
  long resume can reuse a template across roles with different numbers. Summaries are templated
  too. A parser that learned these templates would be overfit; don't tune on corpus wording.
- **Rendering artifacts are real but limited.** The PDFs are digital, with a text layer. Some
  natural artifacts occur and are kept on purpose:
  - LinkedIn sidebars wrap long emails and URLs mid-token.
  - LaTeX small caps split accented letters (`ğ` comes out as `g` plus a separate breve).
  - LaTeX hyphenates long words in bullets.
  - Word list bullets keep the glyph out of the text.

  There are no scans, rotated pages, or broken font encodings.
- **DOCX/TXT page counts are estimates**; only PDF page counts are measured. DOCX documents
  were checked through their extracted text and macOS Quick Look previews. Quick Look ignores
  custom tab stops, so right-aligned dates look misplaced there but render correctly in Word or
  LibreOffice.
- **Gold judgment calls.** Some conventions are decisions rather than facts: seasons as year-only
  dates, start = end for single dates, LinkedIn's per-role location, certification names without
  issuers, degree vs field split. A parser that makes a different reasonable choice is
  penalized, mostly on exact metrics and on date fields.
- **Entry correctness is strict.** It requires exact start and end dates, so one date off makes an
  otherwise perfect entry count as wrong in entry F1 (the field-level accuracies still credit the
  rest).
- **Small corpus.** 120 documents means per-template slices have 15 documents; differences of a
  few points in a slice are noise. Generate more (`--n 400`) for tighter comparisons. Generation is
  cheap.
- **Latency** is in-process wall clock on one machine and includes each parser's own startup
  amortization; it is a rough guide, not a performance benchmark.

## Code layout

```
bench/
  SCHEMA.md               contract (gold format, corpus layout, adapter interface)
  evaluate.py             metrics, matching, per-document diffs
  run.py                  runner / report tables
  adapters/               gold_oracle.py, empty.py (+ parser adapters owned by their authors)
  generate/
    __main__.py           CLI
    core.py               plan -> sample -> style -> resolve -> render -> manifest
    model.py              Person (truth), Style (presentation), View (resolved doc + gold)
    sampler.py            samples a coherent person: career timeline, education, skills, contact
    style.py              per-document presentation choices
    resolve.py            Person + Style -> View (display strings paired with gold values)
    dates.py              date formats and their gold encodings, LinkedIn durations
    check.py              gold/render consistency check
    vocab/                places, names, orgs, education, professions, section headings
    render/               one module per template (+ base, html_common, docx_common helpers)
```

To add a template, write `render/<name>.py` with `NAME`, `FORMAT`, `configure(style, person, rng)`
(constrain the generic style to what the template can show) and `render(view, path)` (print only
strings from the View), and add it to `TEMPLATES` in `core.py`. DOCX/TXT templates also need
`estimate_pages(view)`.
