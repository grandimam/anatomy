<div align="center">

# 🧬 anatomy

### The resume parser that reads a resume the way a recruiter does.

**Layout-first. Deterministic. Private by design. And 2.4× more accurate than the best open-source parser we could run.**

<br>

![License](https://img.shields.io/badge/license-MIT-22c55e?style=for-the-badge)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Benchmark](https://img.shields.io/badge/benchmark-94.7%20%2F%20100-8b5cf6?style=for-the-badge)
![Deterministic](https://img.shields.io/badge/deterministic-always-0ea5e9?style=for-the-badge)
![Network](https://img.shields.io/badge/network%20calls-zero-111827?style=for-the-badge)

**PDF** · **DOCX** · **TXT** · **Scanned PDFs (OCR)** · **Multi-column layouts** · **LaTeX** · **LinkedIn exports**

[Quickstart](#-thirty-seconds-to-structured-data) · [Benchmark](#-the-leaderboard) · [How it works](#-under-the-hood) · [Fine print](#-the-honest-fine-print)

</div>

<br>

| 🏆 **94.7** | 🚀 **2.4×** | ⚡ **~35 ms** | 🔒 **0** |
|:---:|:---:|:---:|:---:|
| overall score on a blind, held-out benchmark | the next best open-source parser (PDF only: 93.3 vs 39.0) | per resume on a laptop CPU | network calls, LLMs, GPUs or model downloads |

<br>

## 🥇 The leaderboard

The most popular open-source parsers, plus every parser embedded in a popular
open-source ATS that can still be run, run from **its own upstream code at a pinned commit**
on the same 120 held-out resumes and scored by the same evaluator.

```text
                            overall score (held-out corpus, all formats)
anatomy                 ████████████████████████  94.7
GATE ResumeParser       █████████                 36.0
OpenATS (CV text)       ███████                   26.5
OpenResume              ██████                    25.9
Huly Rekoni             ██                         6.2
pyresparser             █                          5.6
FreeATS                 █                          5.4
Horilla                 █                          5.0
```

### Field by field: anatomy vs. the *best* competitor on each field

PDF only, so competitors that only read PDFs aren't penalised for other formats.
Even if you combined the strongest competitor on *every single field* into one
imaginary super-parser, anatomy would still beat it.

| Field | **anatomy** | Best other parser | |
|---|---:|---:|---|
| Name | **98.7** | 98.7 · Huly Rekoni | 🤝 tie |
| Email | **100.0** | 90.7 · FreeATS | |
| Phone | **98.4** | 96.8 · OpenATS | |
| Location | **98.5** | 45.5 · Horilla | **2.2×** |
| LinkedIn URL | **95.2** | 79.0 · OpenATS | |
| Job title | **95.3** | 30.2 · OpenResume | **3.2×** |
| Company | **95.3** | 30.2 · OpenResume | **3.2×** |
| Employment dates | **94.9** | 41.5 · OpenResume | **2.3×** |
| Institution | **87.1** | 35.5 · OpenResume | **2.5×** |
| Degree | **84.9** | 33.3 · OpenResume | **2.5×** |
| Skills (F1) | **95.2** | 75.7 · OpenATS | |

> Most ATS-embedded parsers (Horilla, FreeATS, Huly Rekoni) stop at contact
> details. **Only anatomy and OpenResume produce structured work history at all,
> and anatomy gets it right three times as often.**

<br>

## ⚡ Thirty seconds to structured data

```bash
git clone https://github.com/grandimam/anatomy && cd anatomy
uv sync
uv run anatomy parse resume.pdf
```

```python
from anatomy import parse

resume = parse("resume.pdf")

resume.contact.name                    # "Priya Raman"
resume.contact.url("linkedin")         # "linkedin.com/in/priyaraman"

for job in resume.experience:
    print(job.title, "@", job.company, job.dates.start, "→", job.dates.end or "present")

for skill in resume.skills:
    print(skill.name, skill.months_experience, skill.last_used)   # Snowflake 81 present
```

<details>
<summary><b>👀 See the real output for a two-column resume</b></summary>

```json
{
  "contact": {
    "name": "Priya Raman",
    "headline": "Senior Data Engineer",
    "emails": ["priya.raman@example.com"],
    "phones": [{ "raw": "(512) 555-0198", "e164": "+15125550198", "country": "US" }],
    "location": "Austin, TX",
    "urls": [
      { "kind": "linkedin", "url": "linkedin.com/in/priyaraman" },
      { "kind": "github", "url": "github.com/praman" }
    ]
  },
  "experience": [
    {
      "title": "Senior Data Engineer",
      "company": "Indeed",
      "location": "Austin, TX",
      "dates": { "start": "2020-03", "end": null, "current": true, "raw": "Mar 2020 – Present", "months": 81 },
      "skills": ["Apache Kafka", "Apache Spark", "ETL", "dbt", "Snowflake"],
      "confidence": 1.0,
      "source": { "page": 0, "section": "experience" }
    }
  ],
  "skills": [
    { "name": "Snowflake", "category": "data", "listed": true, "months_experience": 81, "last_used": "present" },
    { "name": "Apache Kafka", "category": "data", "listed": true, "months_experience": 81, "last_used": "present" }
  ],
  "total_experience_months": 126,
  "meta": { "format": "pdf", "layout": [{ "page": 0, "columns": 2 }] }
}
```

The LinkedIn URL above was hidden behind the word "LinkedIn" as a link. anatomy
reads the PDF's link annotations, so it finds it anyway.

</details>

More ways in:

```bash
uv run anatomy parse resume.docx --format jsonresume   # JSON Resume standard
uv run anatomy parse *.pdf                             # batch
uv run anatomy debug resume.pdf                        # see layout regions, lines & sections
```

<br>

## ✨ What makes it different

Most parsers treat a resume as a bag of text and throw regexes or NER at it.
That falls apart on the resumes people actually send. **anatomy treats a resume
as a document-layout problem first and a language problem second.**

| | |
|---|---|
| 🧭 **Sees the layout** | Detects sidebars and multi-column templates from word geometry, rebuilds true reading order, and strips running headers and footers. No more sidebar skills mashed into job titles. |
| 🔤 **Reads typography** | Font size, bold, italic, small caps, colour, horizontal rules, vector-drawn bullets and letter-spaced headings, all used as signals. |
| 🧠 **Learns each document's style** | Resumes are internally consistent. anatomy learns *this* resume's heading style and entry template from its confident parts, then uses that to resolve the ambiguous ones. |
| 💼 **Structured work history** | Title, company, location and dates for every role. Handles multiple roles under one employer, company-first and title-first layouts, "X at Y", and LinkedIn exports. |
| 🗓️ **Dates done right** | Month names in 7 languages, `MM/YYYY`, `YYYY-MM`, `'YY`, seasons, "Present", expected graduation and LinkedIn durations. Overlap-aware total experience. |
| 🎓 **Education** | Institution, degree plus normalised level, field, GPA with scale, and honours, including degree-first and date-first layouts. |
| 🛠️ **A real skills graph** | 1,250+ curated skills and 3,100+ names and aliases (`k8s` → Kubernetes, `JS` → JavaScript), ambiguity-aware matching ("Go", "Swift", "Spring"), and **months of experience and last-used date for every skill**. |
| 📇 **Contact, thoroughly** | Emails (including obfuscated and `mailto:`), phones normalised to E.164, LinkedIn/GitHub/portfolio from text *and* hidden link annotations, emails and URLs wrapped across sidebar lines, and locations backed by a gazetteer of 7,000+ city names. |
| 🛡️ **Catches keyword stuffing** | White-on-white, invisible and microscopic text is detected, excluded, and reported. |
| 🔍 **Explainable** | Every entry carries its page, section, source line indices and a confidence score. Easy to audit, and easy to highlight in a UI. |
| 📄 **Every format** | PDF (PDFium), DOCX (including headers, text boxes and layout tables), TXT/Markdown, and scanned PDFs via Tesseract OCR. |
| 🔒 **Private and predictable** | No network, no LLM, no GPU. Same input, same output, every time. Pin `today=` and even "Present" durations are reproducible. MIT-licensed, with permissive dependencies only. |

<br>

## 🔬 Under the hood

```mermaid
flowchart LR
    A[📄 File] --> B[Extract]
    B --> C[Layout]
    C --> D[Sections]
    D --> E[Entities]
    E --> F[🧾 Resume JSON]

    B -.- B1["PDFium chars · fonts · links · shapes<br/>DOCX XML walk · text · Tesseract OCR"]
    C -.- C1["column gutters from an occupancy grid<br/>reading order · lines · segments · rules"]
    D -.- D1["heading vocabulary × typography<br/>× the document's learned style"]
    E -.- E1["contact · experience · education<br/>skills taxonomy · dates · summary · more"]
```

| Module | What lives there |
|---|---|
| `src/anatomy/extract/` | Format readers that all produce one `Document` model: words with geometry and typography |
| `src/anatomy/layout/` | Gutter detection, reading order, line and segment building |
| `src/anatomy/sections/` | Section segmentation with style learning |
| `src/anatomy/entities/` | Contact, experience, education, skills, dates, locations and smaller sections |
| `src/anatomy/data/` | Curated skills taxonomy and GeoNames-derived city gazetteer |

<br>

## 🧪 Battle-tested in the open

Claims are cheap, so here's the benchmark, and it's fully reproducible.

- 📚 **Blind corpus.** It was generated by a separate author who never read anatomy's
  code: 8 template families (Jake's LaTeX, Chrome-printed single-column, sidebar
  and modern HTML, a LinkedIn-export look-alike, Word classic, Word layout table,
  and plain text), 2 seeds, and 240 documents.
- 🔐 **Held-out test set.** All the numbers above come from a seed that was never
  inspected during development.
- ⚖️ **Fair competitors.** Every competitor runs its own upstream code,
  unmodified, at a pinned commit. Adapters are generous about output-format
  differences, never about parsing failures. The fairness notes for each
  parser are in [`bench/baselines/`](bench/baselines/README.md).
- 📈 **Regression-gated improvement loop.** Every change is scored, recorded in
  [`bench/history.jsonl`](bench/history.jsonl), and blocked if any metric drops
  by more than 0.5 points.

```text
improvement log (dev corpus)
  88.9  ▏first blind run
  91.4  ▏sidebar layouts, wrapped emails/URLs, header regions
  92.7  ▏wrapped headings & degrees, bullet tails, Unicode places
  93.7  ▏education entry inference, certification issuers
  95.1  ▏wrapped skill lists, contact edge cases
  95.3  ▏city gazetteer
```

Reproduce it yourself:

```bash
uv sync --all-groups
bash bench/baselines/openresume/setup.sh     # each baseline: pinned commit, own setup script
scripts/bench.sh --all                       # tests + benchmark + deltas vs history
scripts/bench.sh --holdout                   # the held-out corpus
```

The full roster: OpenResume, pyresparser, GATE ResumeParser, Huly Rekoni,
Horilla, FreeATS and OpenATS (chamals3n4), plus the LLM-based academy-ux
OpenATS, Resume Matcher and OpenATS's Gemini analysis, which run once API keys
are added to `bench/.env`.

<br>

## 📜 The honest fine print

We'd rather you trust the numbers than be dazzled by them.

- **The benchmark corpus is synthetic.** It uses realistic data and templates,
  written blind, but it isn't a sample of real-world resumes. A labelled
  real-world set is next on the roadmap.
- **LLM-based parsers haven't been scored yet.** The adapters are built and run
  as soon as API keys are provided.
- **Commercial parsers** (Textkernel, RChilli, Affinda, DaXtra, …) **haven't been
  tested.** We make no claims about them until we have.
- **OpenCATS and Odoo can't be benchmarked.** OpenCATS relies on a hosted service
  that no longer exists, and Odoo's digitisation is a proprietary paid service.
- Competitors were benchmarked **as released**, bugs included (for example,
  pyresparser's institution lookup bug).

<br>

## 🗺️ Roadmap

- [ ] Real-world labelled benchmark set
- [ ] LLM parser scores (academy-ux OpenATS, Resume Matcher, Gemini)
- [ ] More languages for section headings and dates
- [ ] HTTP service mode for drop-in use in ATS platforms

<br>

## 🛠️ Development

```bash
uv sync --all-groups
uv run pytest
uv run ruff check src tests
```

OCR for scanned PDFs turns on automatically when the `tesseract` binary is
installed (`brew install tesseract`).

<br>

## 📄 License

MIT. City data is derived from [GeoNames](https://www.geonames.org/) (CC BY 4.0); see [`NOTICE`](NOTICE).

<div align="center">
<br>

**Built for everyone who's tired of parsers that think a sidebar is a job title.**

⭐ Star the repo if anatomy parsed something your old parser couldn't.

</div>
