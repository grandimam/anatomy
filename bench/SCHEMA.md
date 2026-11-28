# Benchmark contract

Every parser under test (anatomy and the competitors) is scored in the **same
normalized record format**. The corpus generator writes gold records in this
format, and each parser adapter converts its parser's native output into it.

## Record format (gold and predictions)

```json
{
  "name": "Jane Doe",
  "email": "jane.doe@example.com",
  "phone": "+1 (415) 555-0134",
  "location": "San Francisco, CA",
  "linkedin": "linkedin.com/in/janedoe",
  "github": "github.com/janedoe",
  "website": "janedoe.dev",
  "summary": "Backend engineer with 8 years ...",
  "experience": [
    {
      "title": "Senior Software Engineer",
      "company": "Stripe",
      "location": "Remote",
      "start": "2021-03",
      "end": "present",
      "bullets": ["Led the migration of ...", "Reduced p99 latency ..."]
    }
  ],
  "education": [
    {
      "institution": "University of Michigan",
      "degree": "B.S.",
      "degree_level": "bachelor",
      "field": "Computer Science",
      "start": "2013-09",
      "end": "2017-05",
      "gpa": "3.8"
    }
  ],
  "skills": ["Python", "Go", "PostgreSQL", "Kubernetes"],
  "certifications": ["AWS Certified Solutions Architect - Associate"],
  "languages": ["English", "Spanish"],
  "projects": ["Distributed rate limiter"]
}
```

Rules:

- Every key is always present. A missing scalar is `null`; a missing list is `[]`.
- Text fields hold the text **as it is written in the resume** (title, company,
  institution, degree, skills). The evaluator normalizes case, whitespace and
  punctuation, so adapters don't need to.
- Dates are `"YYYY-MM"` when the resume shows a month, `"YYYY"` when it shows
  only a year, `"present"` for an ongoing role, or `null`.
- `degree_level` is one of `high_school`, `associate`, `bachelor`, `master`,
  `doctorate`, `diploma`, `certificate`, `other`, or `null`.
- `skills` holds the items listed in the resume's skills section(s) (for example
  "Skills", "Technical Skills", or "Top Skills"), not skills that are only
  mentioned inside experience bullets. A categorized line such as
  `Languages: Python, Go` contributes `Python` and `Go`, not the label.
- `languages` means spoken or written human languages, not programming languages.
- `projects` holds project names only.
- `experience` and `education` are in the order they appear in the document.

## Corpus layout

```
bench/corpus/
  manifest.jsonl          # one line per document: {"id","file","format","template","gold"}
  docs/<id>.<pdf|docx|txt>
```

`manifest.jsonl` lines look like:

```json
{"id": "r0001", "file": "docs/r0001.pdf", "format": "pdf", "template": "latex_classic", "tags": ["two_roles_same_company"], "gold": { ...record... }}
```

## Adapter module contract

Each parser gets a module `bench/adapters/<name>.py` that exposes:

```python
NAME: str                          # e.g. "anatomy", "openresume"
FORMATS: set[str]                  # file formats it can read, e.g. {"pdf"} or {"pdf", "docx", "txt"}
def available() -> bool: ...       # True if the parser can run on this machine
def parse(path: pathlib.Path) -> dict: ...   # returns a record in the format above
```

`parse` may raise. The runner records the exception as a failure for that
document, and it counts as an empty prediction for scoring. Documents in a
format the adapter doesn't list in `FORMATS` are also scored as empty
predictions, so parsers that can't read DOCX are penalized for it.
