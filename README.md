# anatomy

A layout-aware, deterministic, self-hostable resume parsing engine.

```bash
uv sync
uv run anatomy parse resume.pdf            # structured JSON
uv run anatomy parse resume.docx --format jsonresume
uv run anatomy debug resume.pdf            # lines, layout regions, sections
```

```python
from anatomy import parse

resume = parse("resume.pdf")
resume.contact.name, resume.contact.emails, resume.contact.url("linkedin")
for job in resume.experience:
    print(job.title, job.company, job.dates.start, job.dates.end, job.dates.current)
for skill in resume.skills:
    print(skill.name, skill.listed, skill.months_experience, skill.last_used)
```

## Why another parser

Open-source resume parsers mostly read PDF text in content-stream order and
run regexes or NER over the result. That breaks on the resumes people actually
send: two-column templates, LaTeX PDFs without space glyphs, DOCX layout
tables, links hidden behind "LinkedIn" text, and scans. anatomy treats a
resume as a *document layout problem first* and a language problem second.

| | anatomy |
|---|---|
| Formats | PDF (text layer or OCR fallback), DOCX (incl. headers, text boxes, layout tables), TXT/MD |
| Layout | Column/sidebar detection from word geometry, reading order across bands and columns, running header/footer removal |
| Typography | Font size, bold/italic/small caps, colour, horizontal rules, vector bullets, letter-spaced headings |
| Sections | Vocabulary + typography, with the document's own heading style learned and enforced |
| Experience | Title / company / location / dates per role; multiple roles per employer; title-first or company-first; "X at Y"; LinkedIn exports |
| Dates | Month names (EN/DE/FR/ES/PT/IT/NL), MM/YYYY, YYYY-MM, 'YY, seasons, Present/Current, expected graduation, durations |
| Education | Institution, degree + normalised level, field, GPA + scale, honours |
| Skills | ~2,000-skill taxonomy with aliases (`k8s` → Kubernetes), skills-section parsing, mining from experience, **months of experience and last-used per skill** |
| Contact | Name, headline, emails (incl. obfuscated, mailto), phones (E.164 via libphonenumber), LinkedIn/GitHub/website (incl. link annotations), location |
| Integrity | Hidden-text detection (white-on-white, invisible, microscopic keyword stuffing) is excluded and reported |
| Output | Pydantic models → JSON, JSON Resume export, provenance (page + line indices) and confidence per entry |
| Operations | Deterministic (pass `today=` to pin "Present"), no network, no GPU, no model downloads, MIT with permissive deps only |

## Architecture

```
file ─▶ extract ─▶ layout ─▶ sections ─▶ entities ─▶ Resume
         │          │          │           ├─ contact
         │          │          │           ├─ experience / volunteer / activities
         │          │          │           ├─ education
         │          │          │           ├─ skills (+ taxonomy)
         │          │          │           └─ summary, certs, languages, projects, ...
         │          │          └─ heading vocabulary × typography × learned style
         │          └─ gutter detection, line grouping, segments, rules
         └─ PDFium chars+fonts+links+shapes │ DOCX XML walk │ text │ tesseract OCR
```

- `src/anatomy/extract/`: format readers producing one `Document` model.
- `src/anatomy/layout/reading_order.py`: column gutters from an occupancy grid.
- `src/anatomy/sections/detect.py`: section segmentation.
- `src/anatomy/entities/`: field extractors.
- `src/anatomy/data/skills.json`: curated skills taxonomy.

## Benchmark

`bench/` holds a blind, reproducible benchmark that scores anatomy against the
open-source parsers on the same documents and the same normalized schema.
See `bench/README.md` and `bench/SCHEMA.md`.

```bash
bash bench/baselines/openresume/setup.sh     # pinned upstream commit, unmodified parser
bash bench/baselines/pyresparser/setup.sh    # Python 3.8 + spaCy 2.3.9 (as released)
scripts/bench.sh --all                       # tests + benchmark + deltas vs history
```

### Results (held-out corpus, 120 documents, 8 templates)

The held-out corpus uses a seed that was never inspected while developing.
Every competitor runs its own upstream code at a pinned commit (see
[`bench/baselines/README.md`](bench/baselines/README.md)).

| Parser | Overall (all formats) | Overall (PDF only) | Experience entry F1 | Education entry F1 |
|---|---:|---:|---:|---:|
| **anatomy** | **94.7** | **93.3** | **92.7** | **78.5** |
| GATE ResumeParser (gogsbread) | 36.0 | 35.0 | 0.8 | 0.0 |
| OpenATS (chamals3n4), CV-text module | 26.5 | 38.0 | 0.0 | 0.0 |
| OpenResume | 25.9 | 39.0 | 24.7 | 16.3 |
| Huly Rekoni | 6.2 | 6.9 | 0.0 | 0.0 |
| pyresparser | 5.6 | 6.3 | 0.0 | 0.0 |
| FreeATS | 5.4 | 8.4 | 0.0 | 0.0 |
| Horilla | 5.0 | 8.0 | 0.0 | 0.0 |

LLM-based parsers (academy-ux OpenATS, Resume Matcher, chamals3n4 OpenATS's
Gemini analysis) are wired in but need API keys in `bench/.env`; they are not
included above. OpenCATS (defunct hosted service) and Odoo (proprietary paid
service) can't be run.

Caveats, stated plainly:

- The corpus is **synthetic**: realistic data rendered through 8 template
  families (LaTeX/Jake's, Chrome HTML single-column, sidebar, modern, a LinkedIn
  export look-alike, DOCX classic, DOCX layout table, plain text). A separate
  author wrote it without reading anatomy's code, but it is not a sample of
  real resumes. A labelled real-world set is the next step.
- Several competitors read only PDF (OpenResume, Horilla, FreeATS, OpenATS),
  so use the PDF-only column to compare like with like. Most ATS-embedded
  parsers only extract contact details by design, which caps their overall score.
- pyresparser is benchmarked as released. Its `college_name` lookup bug
  makes institution recall zero.

Progress over time is recorded in `bench/history.jsonl` (one snapshot per
recorded change). `bench.track` fails on regressions larger than 0.5 points.

## Development

```bash
uv sync --all-groups
uv run pytest
uv run ruff check src tests
```

Optional OCR for scanned PDFs: install the `tesseract` binary (e.g.
`brew install tesseract`). It is picked up automatically.
