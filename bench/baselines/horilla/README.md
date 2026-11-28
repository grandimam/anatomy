# Horilla baseline

[Horilla](https://github.com/horilla-opensource/horilla) (LGPL-2.1) is an open-source HRMS
built on Django. Its recruitment module has a resume parser. When a recruiter (or an
applicant on the public application form) picks a PDF resume, the form posts it to the
`resume_completion` view. That view calls `extract_info(resume_file)` and returns its dict
as JSON. JavaScript then fills the empty form fields from it: name, email, mobile, address,
country, state, zip and dob. Horilla extracts **contact information only**, which is
expected.

| | |
|---|---|
| Version under test | commit `6c15617b8297b7a6775daa6c29aefcc48b1eb29f` (2026-11-10, "[REL] Prepare 2.4.0", HEAD of the default branch `2.0` as of 2026-11-28) |
| Code | `recruitment/views/views.py`: `extract_info` (upstream line 4099), `extract_text_with_font_info` (3923), `rank_text` (3957), `dob_matching` (4003), `_resume_nlp = spacy.load("en_core_web_sm")` (3920) |
| Callers | `resume_completion` (URL `resume-completion/`, used by `candidate_create_form.html` and `application_form.html`) and `matching_resume_completion` |
| How it runs | functions extracted verbatim into `vendor/horilla_resume.py`, isolated Python 3.12 venv, persistent worker |
| `FORMATS` | `pdf` |
| Adapter | `bench/adapters/horilla.py` |

## Setup

```bash
bash bench/baselines/horilla/setup.sh      # needs git, uv (fetches CPython 3.12)   (~80 s first run)
bench/baselines/horilla/.venv/bin/python bench/baselines/horilla/runner.py resume.pdf [more.pdf ...]
uv run python -c "from bench.adapters import horilla as a; print(a.available(), a.parse('resume.pdf'))"
```

`setup.sh` is idempotent. It does the following:

1. Makes a sparse, blob-less git checkout of `recruitment/views/views.py` and
   `requirements.txt` at the pinned commit into `vendor/horilla/` (gitignored), and refuses to
   continue if either file has local modifications.
2. Creates `.venv/` (gitignored) with `uv venv --python 3.12`. Horilla supports 3.12 to 3.14.
3. Installs `requirements.txt` with **Horilla's own `requirements.txt` as constraints**
   (`uv pip install -r requirements.txt -c vendor/horilla/requirements.txt`), so the install
   fails if our frozen versions ever disagree with the upstream pins.
4. Runs `extract.py` to generate `vendor/horilla_resume.py`.
5. Smoke test: builds a PDF with PyMuPDF (a large-font "Jane Doe" and a contact line) and
   checks that the runner returns the name, email and phone.

`runner.py --serve` is the persistent worker the adapter uses, with one path per stdin line
and one JSON line out. It imports the generated module once, so spaCy loads once per
process, as in a Horilla worker. It handles about 50 ms per document warm (p95 75 ms).
`run_native(path)` on the adapter returns Horilla's raw dict.

## Environment

`requirements.in` holds the specifiers copied from Horilla's `requirements.txt` at the pinned
commit. `requirements.txt` is the exact environment resolved from it:

| Package | Horilla's pin | Installed |
|---|---|---|
| PyMuPDF | `>=1.28.2,<2` | 1.28.2 |
| spacy | `>=3.8.16,<3.9` (+ `preshed==3.0.13`) | 3.8.18 (preshed 3.0.13) |
| en_core_web_sm | 3.8.0 wheel from the spacy-models GitHub release | 3.8.0 |
| phonenumbers | `==9.0.39` | 9.0.39 |
| pycountry | `==24.6.1` | 24.6.1 |
| python-dateutil | `==2.9.0.post0` | 2.9.0.post0 |

PyMuPDF is AGPL. It is installed only in this gitignored venv and is never imported by, or
shipped with, anatomy.

## Extraction (`extract.py`): no hand copying

Horilla has no standalone parser module. The parser sits in a 5,100-line Django views file.
`extract.py` parses that file with `ast` and `symtable` and starts from the entry points
`extract_info`, `extract_text_with_font_info` and `rank_text`. It then follows every
module-level name they reference, transitively, and copies each statement it needs with
`ast.get_source_segment`. The result is upstream's text byte for byte, comments included,
in upstream order. At the pinned commit, that closure is:

```
import io / import re / import phonenumbers / import pycountry / import pymupdf / import spacy
from dateutil import parser as dateutil_parser
_resume_nlp = spacy.load("en_core_web_sm")
def extract_text_with_font_info / def rank_text / def dob_matching / def extract_info
```

The generated file's header records the source URL, the commit, the sha256 of `views.py`,
and the upstream line of every statement. Rules: when a name is bound more than once at
module level, the last binding wins, as at import time. That matters here because
`views.py` keeps older versions of `dob_matching`/`extract_info` as comments, which `ast`
ignores, and the live definitions come later. A referenced name that is neither a builtin
nor bound at module level aborts generation. So if a future upstream version makes the
parser touch Django or Horilla objects, setup fails instead of silently picking up a stub.

### Stubs

**None.** The closure doesn't reference Django or any Horilla module. The only stand-in is
the upload object in `runner.py`. `resume_completion` passes `request.FILES.get("resume")`,
a Django `UploadedFile`. `extract_info` uses two things on it: truthiness (`if not pdf`;
Django's `File.__bool__` is `bool(self.name)`) and `.read()`, which returns the whole file
as bytes. `UploadedPDF` provides exactly those two.

### PDF only

`FORMATS = {"pdf"}`. The `Candidate.resume` model field has a `validate_pdf` validator
(extension must be `.pdf`), the form widgets set `accept=".pdf"`, and
`extract_text_with_font_info` opens the upload with `pymupdf.open("pdf", stream)`.

## What `extract_info` does

1. PyMuPDF `page.get_text("dict")` gives one record per span (text, font size, ratio of
   capitals). `rank_text` sorts the spans by `(font_size, capitalization)` in descending order.
2. **Name**: the spans with the largest font size are joined in ranked order. If spaCy
   finds PERSON entities in them, those entities are the name. Otherwise the joined text is.
3. **Country / state / address fallback**: spaCy NER runs over all spans joined in document
   order. For each GPE entity, `pycountry.countries.lookup` sets `country`, and failing
   that, `pycountry.subdivisions.lookup` sets `state`. The span containing the first
   such entity becomes the fallback address.
4. **Phone**: the first `phonenumbers.PhoneNumberMatcher(full_text, None)` match, formatted
   INTERNATIONAL.
5. **Email, zip, dob, portfolio, address**: a pass over the spans in ranked order. The first
   regex hit for each field wins. `address` is any span containing the word "address".
   `dob` needs a "DOB"/"date of birth"/"born" keyword in the same span. `portfolio` is the
   first `https?://`, `www.` or `github|linkedin|gitlab|behance|dribbble.com/` URL.

## Output → normalized record

| Record key | From | Mapping |
|---|---|---|
| `name` | `full_name` | Whitespace collapsed. |
| `email` | `email_id` | As is. |
| `phone` | `phone_number` | As is (INTERNATIONAL format, e.g. `+1 415-555-0134`). |
| `location` | `address`, `state`, `country` | Generous, see below. |
| `linkedin` / `github` / `website` | `portfolio` | Trailing punctuation that `\S+` dragged along is stripped. The URL is routed by host with `common.classify_urls` (linkedin.com → linkedin, github.com → github, anything else → website, scheme/`www.`/trailing `/` dropped). Horilla keeps only one URL. |
| everything else | (none) | `null` / `[]`. `dob` and `zip` have no schema slot. |

**Location (generous).** The schema has one `location` string, and Horilla's form has three
fields: `address`, `state` and `country`. The adapter does the following:

1. It takes `address` and drops a leading label (`Address:`, `Location:`, `Based in`). It
   splits the address into segments on `|`, bullets, tabs or runs of 3+ spaces, and drops
   segments that are an email, a URL or a phone number. Horilla's fallback address is often
   a whole contact line ("jane@x.com | +1 415 ... | Toronto, Canada"), so this step is needed.
2. It keeps segments that read as a place: at most 7 words, every word capitalised (apart
   from connectors such as "de" and "of"), and not a bare label such as "ADDRESS". A
   "City, Region" segment is preferred over a bare word.
3. If that place already contains a comma ("Raleigh, NC", "Kisumu, Kisumu County, Kenya"),
   it is the location. Horilla's `state`/`country` are not appended, because they are often
   wrong for such lines ("NC" → New Caledonia, "GA" → Gabon). If the place is a single name
   ("Berlin"), Horilla's `state` and `country` are appended when they are not already in it
   ("Berlin, Germany").
4. If no address reads as a place, the location is `"state, country"` (whichever exist), or
   `null`.

## Horilla behaviour that affects its score (left as is)

These are parsing failures, not format differences, so the adapter keeps them:

- **pycountry 24.6.1 crash, 2 of 75 PDFs.** `pycountry.subdivisions.lookup("IL")` (or
  `"CA"`, or any other country code) returns a *set* of that country's subdivisions, not one
  subdivision. `extract_info` then hits `AttributeError: 'set' object has no attribute 'name'` on
  `subdivision_match.name`. This happens when the country is already set and spaCy tags a
  two-letter state code as GPE, as in "Chicago, IL, USA". The view would answer 500 and the
  form stays empty. The runner reports the exception, and the benchmark counts a failure
  (r0026, r0066).
- **Phones need a `+` country code.** `PhoneNumberMatcher(text, None)` has no default region,
  so national-format numbers ("(415) 555-0134", "07700 900123") are never found. 43 of the 68
  PDF gold phones are international, and Horilla gets 30 of those and 0 national ones.
- **Span-level matching.** Email, URL and address are matched within single PDF spans. A value
  that the PDF splits across spans comes back truncated: "julia_novaes@example.co" plus a
  separate "m" span, or "linkedin.com/in/julia-". This mostly affects the `linkedin_like`
  template.
- **Name order.** The largest-font spans are joined in `rank_text` order, by capitalisation
  ratio, not document order. When a name is drawn as two same-size spans (the
  `latex_classic` template), "Emilian Manole" becomes "Manole Emilian" (6 of 15 `latex_classic` docs).
- **Address keyword pass.** Any span containing "address" wins, including a sidebar heading
  "ADDRESS" (the `html_sidebar` template). The adapter treats a bare label as no address and
  falls back to state/country.
- **GPE fallback.** The first span with a pycountry-recognised GPE becomes the address, even a
  bullet or skills line ("Transfer Pricing | US GAAP | ...": "US" → United States), and
  two-letter codes resolve to countries ("NC" → New Caledonia). Where gold has no location,
  this gives a 23.8% false-positive rate (experience locations are picked up).
- `extract_text_with_font_info` wraps each block in a bare `try/except: pass`. A
  zero-length span (`ZeroDivisionError` in the capitals ratio) silently drops the rest of
  that block.

## Fairness notes

In Horilla's favour:

- `portfolio` is mapped to linkedin/github/website even though Horilla's form never shows it.
  The JavaScript reads only name, email, mobile, address, country, state, zip and dob.
- The location is assembled from three fields, and contact-line noise is stripped from the
  address (see above).
- PyMuPDF and spaCy are at the newest versions Horilla's pins allow. Nothing is
  downgraded or patched.

Against Horilla (inherent):

- PDF only. DOCX/TXT score as empty predictions, per SCHEMA.md.
- Contact fields only. Experience, education, skills, summary and the rest are always empty,
  so the overall score is capped at the contact group's weight. Compare it on the contact
  columns.
- The upstream bugs above are kept, including the pycountry crash.
