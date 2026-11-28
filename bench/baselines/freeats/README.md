# FreeATS baseline

[FreeATS](https://github.com/freeats/freeats) (MIT) is an open-source applicant tracking system
built on Rails. When a recruiter uploads a PDF CV to a candidate, FreeATS pulls the phones,
emails and links out of it and adds them to the candidate's profile. That is all its CV
parser extracts: **contact information only**, with no name, which is expected.

| | |
|---|---|
| Version under test | commit `4b4e696cd00cc05d19d39a0682724e9780c23656` (2026-11-20, "fix: upgrade Ruby to 3.3.14 for the case conversion and Regexp fixes (#354)", HEAD of `main` as of 2026-11-28) |
| Code | `app/lib/cv_parser/parser.rb` (`CVParser::Parser.parse_pdf`), `app/lib/cv_parser/content.rb` (`CVParser::Content.extract_from_text`), driven by `app/operations/candidates/update_from_cv.rb` (`Candidates::UpdateFromCV#call`) |
| How it runs | the real `UpdateFromCV` flow, upstream files loaded verbatim, gems at FreeATS's lockfile versions, persistent Ruby worker |
| `FORMATS` | `pdf` |
| Adapter | `bench/adapters/freeats.py` |

## Setup

```bash
bash bench/baselines/freeats/setup.sh     # needs git, ruby >= 3.2 + bundler   (~15 s)
ruby bench/baselines/freeats/runner.rb resume.pdf [more.pdf ...]
uv run python -c "from bench.adapters import freeats as a; print(a.available(), a.parse('resume.pdf'))"
```

`setup.sh` is idempotent. It does the following:

1. Makes a sparse, blob-less git checkout at the pinned commit into `vendor/freeats/`
   (gitignored). It checks out exactly the 12 Ruby files listed below, plus `Gemfile.lock`,
   `LICENSE` and the test fixture `test/fixtures/files/cv_with_links.pdf`. It refuses to
   continue if any of them has local modifications.
2. Runs `bundle config set --local path vendor/bundle` and `bundle install`.
   `BUNDLE_APP_CONFIG=vendor/.bundle` keeps bundler's local config file inside the gitignored
   `vendor/` instead of creating `bench/baselines/freeats/.bundle/`. `runner.rb` and the
   adapter set the same variable.
3. Checks every gem in our resolved `Gemfile.lock` against `vendor/freeats/Gemfile.lock`.
   Any gem missing from FreeATS's lockfile, or at a different version, aborts the setup.
4. Smoke test: runs the runner on `cv_with_links.pdf`, the PDF FreeATS's own
   `UpdateFromCV` tests use.

`runner.rb --serve` is the persistent worker, with one path per stdin line and one JSON line
out. It takes about 85 ms per document warm (p95 130 ms). `run_native(path)` on the adapter
returns the runner's full result: `status`, `contacts`, and the intermediate `parsed`
(`parse_pdf`) and `content` (`extract_from_text`) outputs.

### Ruby and gems

FreeATS pins Ruby 3.3.14. This baseline runs on **Ruby 3.2.2**, the version available here.
The vendored code uses nothing newer than 3.1 syntax (`_1`, `{ key: }` shorthand, `in`
pattern matching). The 3.3.x patch releases fix bugs and security issues in case
conversion and Regexp, which could in principle change an edge case of the regexes in
`content.rb`.

The gems are those FreeATS's code needs, each at the version in FreeATS's `Gemfile.lock`
(checked by setup.sh): pdf-reader 2.13.0 (with Ascii85 2.0.1, afm 0.2.2, hashery 2.1.2,
ruby-rc4 0.1.5, ttfunk 1.8.0), phonelib 0.8.7, addressable 2.8.1, public_suffix 5.0.4,
hashie 5.0.0, activesupport 7.1.4.1 (and its deps), dry-initializer 3.1.1,
dry-monads 1.6.0 and dry-types 1.7.2 (and the dry-core/logic/inflector and zeitwerk
versions FreeATS has). `Gemfile.lock` here is the resolved lockfile (27 gems).

## The real flow, reproduced

`Candidates::UploadFile` (the ATS "upload CV" button and the API documents endpoint, both
with `cv: true`) calls `Candidates::UpdateFromCV.new(cv_file:, candidate:, actor_account:).call`.
The runner calls that same method, unmodified:

1. It returns `Failure(:unsupported_file_format)` unless the upload's extension is `pdf`.
2. `CVParser::Parser.parse_pdf(file.tempfile)` uses pdf-reader to get the plain text of all
   pages, the `http(s)` URLs from link annotations, and the `mailto:` addresses.
   `PDF::Reader::MalformedPDFError`/`InvalidPageError`/`CVParserError` give
   `Failure(:parse_failed)`.
3. `CVParser::Content.extract_from_text(text, country_code:)`:
   - phones: regex candidates that pass `Phonelib.valid?`, normalized to E.164;
   - emails: regex candidates that pass `CandidateEmailAddress.valid_email?`;
   - URLs: domain-like tokens, run through `Addressable::URI.heuristic_parse`, kept if
     `PublicSuffix.valid?` accepts the host and `AccountLink#blacklisted?` rejects it.
4. `update_contacts` filters and normalizes for storage:
   - phones: `CandidatePhone.valid_phone?`, then `CandidatePhone.normalize`;
   - emails: text emails first, then `mailto:` ones, through `Normalizer.email_address`
     (strip + downcase), `valid_email?`, and de-duplication;
   - links: the annotation URLs if the PDF has any, **otherwise** the text URLs
     (`parsed_urls.presence || data.urls`), through `AccountLink#normalize`,
     `CandidateLink.valid_link?` and the blacklist.
5. It calls `Candidates::Change.new(params: { phones:, links:, emails: })`, stubbed below.

**Default country code.** The flow uses `country_code = candidate.location&.country_code`. A
newly created candidate has no location, so this is `nil`. `Content` then falls back to
`ENV["COUNTRY_CODE_FOR_PHONE_PARSING"]`, which nothing in FreeATS's deployment files
(`compose.yml`, `Dockerfile`, `app_with_external_db.yml`) sets, so it is also `nil`. With
`nil`, `CandidatePhone.valid_phone?` uses its own default, `"RU"`. The runner leaves the env
var alone, as FreeATS does: if you set it, it is honoured.

### Vendored files (verbatim, `vendor/freeats/`)

`app/lib/cv_parser/parser.rb`, `app/lib/cv_parser/content.rb`,
`app/operations/candidates/update_from_cv.rb`, `app/operations/application_operation.rb`,
`app/lib/account_link.rb`, `app/lib/normalizer.rb`, `app/lib/log.rb`,
`app/models/concerns/email_regexp.rb`, `app/models/candidate_phone.rb`,
`app/models/candidate_email_address.rb`, `app/models/candidate_link.rb`, `lib/types.rb`.

`AccountLink`, `Normalizer`, `EmailRegexp` and `Types` are self-contained (they need only
gems). The three ActiveRecord models are loaded verbatim on a stub base class, so
`CandidatePhone.valid_phone?`/`.normalize`, `CandidateEmailAddress.valid_email?` and
`CandidateLink.valid_link?` are FreeATS's own methods, not re-implementations.

### Stubs (complete list, `stubs.rb`)

None of these makes a parsing decision.

1. **`ATS::Logger`.** The real one (`app/lib/ats/logger.rb`) wraps dry-logger and Sentry and
   needs `Rails.env`/`Rails.root`. The stub provides `tagged`, `warn`/`info`/... and
   `external_log`, and writes to stderr only when `FREEATS_DEBUG` is set. `app/lib/log.rb`
   (`Log = ATS::Logger.new(...)`) is loaded verbatim on top of it. FreeATS only logs
   unusual annotations and parse failures.
2. **`ApplicationRecord`.** A base class whose class macros (`acts_as_tenant`, `belongs_to`,
   `enum`, `validates`, `validate`, `before_validation`, `before_save`, ...) are no-ops. They
   only matter for database records.
3. **`ActionDispatch::Http::UploadedFile`.** Same constructor hash as Rails (`tempfile:`,
   `filename:`, `type:`) and the readers `UpdateFromCV` uses (`original_filename`, `tempfile`).
   `UpdateFromCV` declares `option :cv_file, Types::Instance(ActionDispatch::Http::UploadedFile)`,
   so the class name has to exist.
4. **`Candidate` / `Account`.** A new candidate: `location` nil, no existing phones, emails or
   links (so nothing to merge with), `errors.full_messages` empty. `Account` exists only as the
   type of the optional `actor_account`, which is passed as nil.
5. **`Candidates::Change`.** The real operation writes to the database. The stub applies the
   same de-duplication as `Change#prepare_params` (change.rb lines 119-142), records the
   params, and returns `Success(candidate)`, as `Change#call` does on save. For a new
   candidate the de-duplication is a no-op, because `update_contacts` has already
   normalized and de-duplicated. The recorded phones, emails and links, in order, are what
   ends up on the profile. They are the runner's `contacts`.

Runner-level choices, which change no FreeATS code:

- `Time.zone_default = UTC`. This is Rails' default `config.time_zone`, which FreeATS leaves
  unset. `update_contacts` stamps links with `Time.zone.now`.
- All of ActiveSupport's core extensions are loaded (`active_support/all`), as in a Rails app.
- A prepended module records the return values of `parse_pdf` and `extract` for debugging,
  calling `super` unchanged.

## Output → normalized record

| Record key | From | Mapping |
|---|---|---|
| `phone` | first of `contacts.phones` | As is (E.164, e.g. `+14155550180`; the evaluator compares trailing digits, ignoring a `(0)` trunk prefix). |
| `email` | first of `contacts.emails` | As is (FreeATS lower-cases emails). |
| `linkedin` / `github` / `website` | `contacts.links`, in FreeATS's order | `common.classify_urls`: the first linkedin.com link → linkedin, the first github.com link → github, the first other link → website. Scheme, `www.` and trailing `/` are dropped (`https://www.linkedin.com/in/jdoe/` → `linkedin.com/in/jdoe`). |
| `name`, `location`, sections | (none) | `null` / `[]`. FreeATS extracts none of them. |

## FreeATS behaviour that affects its score (left as is)

- **Phones without a country code.** With no candidate location, a candidate number must be
  `Phonelib.valid?` on its own. National-format numbers ("07700 900123", "(416) 555-0185")
  usually fail and are dropped. Occasionally one is reinterpreted: "(919) 555-0102" became
  `+919195550102` (India). It scores as correct only because the evaluator compares trailing
  digits. 39 of 43 international gold phones are correct, and 1 of 25 national ones. Phonelib
  also rejects numbers in reserved fictional ranges, such as UK `+44 7700 900xxx`.
- **Line-wrapped values are truncated.** pdf-reader's layout text puts a wrapped email or URL
  on two lines, and the regexes stop at whitespace: "jenna.stewart6@example.c",
  "linkedin.com/in/jenna-". This mostly affects the `linkedin_like` template.
- **Ligatures.** "ﬁlomenas@example.com" (with U+FB01) fails `EMAIL_REGEXP`, whose `\w` is
  ASCII-only in Ruby, so the email is dropped.
- **Text-URL false positives.** Any domain-like token in the text becomes a link: company
  names such as "Fly.io", "Booking.com" and "Monday.com", and fragments of wrapped emails
  such as "le.com". The first non-LinkedIn/GitHub link becomes `website`. Where gold has no
  website, this gives a 7.5% false-positive rate (all formats).
- **Annotations override text.** When a PDF has link annotations (13 of the 15
  `latex_classic` PDFs here), only the annotation URLs are kept. This is right on this
  corpus, but it drops text-only URLs in those PDFs. FreeATS's own fixture
  `cv_with_links.pdf` shows the downside: its annotations are placeholders
  (`https://github.com/`), blacklisted after normalization, so the real text URLs are never
  used.

## Fairness notes

In FreeATS's favour:

- The output is FreeATS's end-to-end result, what a recruiter sees on the profile, including
  its own normalization and blacklist filtering. Each URL is routed to linkedin, github or
  website by host.
- `mailto:` annotation emails count as well as text emails, in FreeATS's order.

Against FreeATS (inherent):

- PDF only. DOCX/TXT score as empty predictions, per SCHEMA.md.
- No name or location, and no section content, so the overall score is capped at part of the
  contact group's weight. Compare it on the email, phone and URL columns.
- The default country code is `nil`, as for a new candidate. A deployment that sets
  `COUNTRY_CODE_FOR_PHONE_PARSING`, or candidates with a location, would accept more
  national-format numbers for that one country.
- Ruby 3.2.2 instead of FreeATS's 3.3.14 (see above).
