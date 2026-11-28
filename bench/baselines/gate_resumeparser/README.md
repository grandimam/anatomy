# gogsbread/ResumeParser baseline (GATE / ANNIE + Apache Tika)

[gogsbread/ResumeParser](https://github.com/gogsbread/ResumeParser) (about 280 stars, LGPL-3.0, Java)
is a rule-based resume parser. Apache Tika converts the file to XHTML or text. GATE 8.0's
ANNIE pipeline (tokeniser, gazetteer, sentence splitter, POS tagger, NE transducer,
orthomatcher) annotates it. A resume-specific JAPE grammar (`JAPEGrammars/main.jape`, 11
phases) and 9 section-heading gazetteer lists then turn the annotations into JSON. This directory makes it runnable from the
command line. `bench/adapters/gate_resumeparser.py` maps its output into the normalized record
in [`bench/SCHEMA.md`](../../SCHEMA.md).

| | |
|---|---|
| Version under test | commit `3f225133c2c658a988fbecbd03f8e779cae2843c` (2022-05-25, HEAD of `master`). That commit only replaced the sample PDF. The parser code, grammars and prebuilt jar date from 2015-02-07. The unmerged `antony/refactor` branch (2018) is an unfinished readability refactor that deletes the bundled jars, so it is not tested. |
| How it runs | Upstream's prebuilt `ResumeTransducer/bin/ResumeTransducer.jar` and the GATE 8.0 (build 4825) and Tika jars committed with it, on its own documented classpath, on OpenJDK 21. A persistent JVM worker (`GateResumeParserWorker.java`) runs upstream's conversion and pipeline once per document. |
| Upstream changes | none (`setup.sh` refuses to run if tracked files are modified) |
| Workarounds | JVM flags only: `--add-opens` for XStream on Java 9+ (see below) |
| `FORMATS` | `pdf`, `docx`, `txt` |
| Adapter | `bench/adapters/gate_resumeparser.py` |

## Setup

```bash
bash bench/baselines/gate_resumeparser/setup.sh     # needs git + a JDK 9+ (verified: OpenJDK 21)   (~5 s; ~1 min including the first ~140 MB clone)
bash bench/baselines/gate_resumeparser/run.sh resume.pdf [more.docx ...]   # JSONL: {"ok":true,"result":{"data":<upstream JSON>,"converted":...}}
bash bench/baselines/gate_resumeparser/run.sh --cli copy.pdf out.json      # upstream main(), untouched (writes beside its input)
uv run python -c "from bench.adapters import gate_resumeparser as a; print(a.available(), a.parse('resume.pdf'))"
```

`setup.sh` is idempotent:

1. It clones the repo into `vendor/ResumeParser/` (gitignored), checks out the pinned commit, and
   refuses to continue if any tracked file is modified.
2. It compiles `GateResumeParserWorker.java` against the upstream jars into `vendor/build/`.
3. Smoke test: it runs upstream's own sample, `ResumeTransducer/UnitTests/AntonyDeepakThomas.pdf`,
   through both the upstream CLI (`run.sh --cli`) and the worker. It checks name "Antony Deepak
   Thomas", email, and organizations JPMorgan Chase and Toyota Motor, and reports whether the two
   JSONs are identical. They are on OpenJDK 21.

No Maven, Ant or Gradle is needed. Upstream commits its build output (`bin/ResumeTransducer.jar`)
and every dependency jar, and its README runs them directly. The only network access is the
GitHub clone. Upstream's `build.xml` compiles with `source/target 1.6`, which javac 21 no longer
accepts. To check that the committed jar is the committed source, we recompiled `src/` with
`javac --release 8`. The order of string constants and non-StringBuilder method calls is identical
(233 references in `ResumeParserProgram`, 20 in `Annie`). The only differences are
compiler-specific: the jar was built by Eclipse's compiler, which places loop conditions
differently.

Files:

```
bench/baselines/gate_resumeparser/
  setup.sh                     clone pinned commit -> verify clean -> compile worker -> smoke test
  run.sh                       JVM flags + upstream classpath; worker (default/--serve) or --cli
  GateResumeParserWorker.java  persistent worker (see below)
  vendor/                      gitignored: ResumeParser/ (upstream), build/ (worker .class)
bench/adapters/gate_resumeparser.py
```

## Running it on Java 21

As documented (`java -cp 'bin/*:../GATEFiles/lib/*:../GATEFiles/bin/gate.jar:lib/*'
code4goal.antony.resumeparser.ResumeParserProgram <in> <out>`, run from `ResumeTransducer/`),
it fails while loading the GATE application:

```
Exception in thread "main" java.lang.ExceptionInInitializerError
	at com.thoughtworks.xstream.XStream.setupConverters(XStream.java:807)
	...
	at gate.util.persistence.PersistenceManager.loadObjectFromFile(PersistenceManager.java:831)
	at code4goal.antony.resumeparser.Annie.initAnnie(Annie.java:40)
Caused by: java.lang.reflect.InaccessibleObjectException: Unable to make field private final
java.util.Comparator java.util.TreeMap.comparator accessible: module java.base does not
"opens java.util" to unnamed module
```

GATE 8.0 restores `ANNIEResumeParser.gapp` with XStream 1.4.7, which reflects into JDK
internals. Opening the relevant packages fixes it (`run.sh`: `--add-opens` for `java.lang`,
`java.lang.reflect`, `java.util`, `java.util.concurrent`, `java.util.regex`, `java.text`, `java.io`,
`java.net` and `java.desktop/java.awt.font`). `run.sh` also sets `-Djava.awt.headless=true` and
`-Dfile.encoding=UTF-8`, which is already the default on Java 18+. Nothing else was needed. JAPE
grammar compilation (Eclipse JDT 4.3.2, bundled) works on Java 21. Before that error, log4j
prints "No appenders could be found" warnings. Upstream's README mentions them, and they are
harmless.

## Persistent worker

`ResumeParserProgram.main()` does two things per run:

1. `parseToHTMLUsingApacheTikka(path)`: Tika converts pdf/doc/docx/html to XHTML and txt/rtf to
   text, and writes the result to `<input minus extension>.html|.txt` beside the input.
2. `loadGateAndAnnie(file)`: `Gate.init()`, then `new Annie().initAnnie()`, which loads the `.gapp`
   pipeline. It then creates a GATE document (`sourceUrl`, `preserveOriginalContent=true`,
   `collectRepositioningInfo=true`), runs the pipeline, and builds the JSON from the annotations.

`loadGateAndAnnie` can't be reused as is. It re-runs `Gate.init()` (which has no "already
initialised" guard) and reloads the `.gapp` on every call. There is also a correctness reason not
to call it once per document in one JVM.

**Upstream's output depends on JVM identity-hash order.** Some ties inside GATE (for example
whether a work-experience marker gets an `organization` such as "Microsoft" from overlapping
gazetteer lookups, or a `gender`) are broken by `HashSet` iteration over objects without
`hashCode()`. The CLI looks deterministic because every run is a fresh JVM that replays the same
allocation history. Five runs gave byte-identical JSON. Running the same CLI with
`-XX:+UnlockExperimentalVMOptions -XX:hashCode=4` changes the sample's output: it gains
`"organization": "Microsoft"`. A worker that reloaded the pipeline for every document would
therefore make each output depend on which documents came before it. We tried this, and the
sample's output changed after two other documents had been parsed.

So the worker (`GateResumeParserWorker.java`):

- calls `Gate.init()` and upstream's `Annie.initAnnie()` **once**. It then reuses that one
  controller for every document, which is ordinary GATE usage. The ANNIE PRs and these JAPE
  grammars keep no state across documents: section tracking lives in document features.
- for each document, copies the input into a fresh temp directory. Upstream's conversion writes
  beside its input, and for a `.txt` input it overwrites the input itself. It then calls upstream's
  private `parseToHTMLUsingApacheTikka` by reflection, creates the document with upstream's
  parameters, runs `Annie.execute()`, and builds the JSON with `extract()`. `extract()` is a
  **verbatim copy** of the JSON-building block of `loadGateAndAnnie` (132 lines, checked
  line-for-line against the pinned source; only the progress `Out.prln` calls are dropped). After
  each document it deletes the document and corpus.
- redirects `System.out` to stderr before any GATE class loads (`gate.util.Out` captures it
  statically), so stdout carries only JSON lines.

**Check against the unmodified CLI** (one fresh JVM per document, 120 corpus documents, OpenJDK 21):

- 104 of 119 outputs are byte-identical. Both fail on `r0036` with the same exception: an NPE
  inside upstream's `EmailFinder.jape` right-hand side (`AnnotationSet.firstNode()` is null).
- The other 15 differ only in tie-broken features on one or two items each, in both directions:
  an `organization`, `jobtitle`, `date_end` or `gender` present in one and absent in the other.
  Section texts and entry counts are the same.
- The same document always gives the same output, whatever its position in the run.
- Scores: worker 37.8 overall vs CLI mode 37.6, and PDF-only 36.3 vs 36.2. See "Results".
- Speed: worker about 0.06 s/document warm (plus about 1.5 s start-up once). CLI about 1.9 s/document.

`GATE_RESUMEPARSER_MODE=cli` makes the adapter run the unmodified CLI (`run.sh --cli`) in a
fresh JVM per document, on a scratch copy, if you want exact CLI numbers.

## Output → normalized record

Upstream JSON (all keys optional):

```
basics: {name: {firstName, middleName, surname}, gender, title, email[], address[], phone[], url[]}
summary | education_and_training | skills | accomplishments | awards | credibility |
extracurricular | misc:   [ {"<section heading as written>": "<section text>"}, ... ]
work_experience: [ {date_start, date_end, jobtitle, organization, text}      <- "markers"
                 | {"<section heading>": "<section text>"} , ... ]
```

The section buckets come from the section-heading gazetteers, for example
`skills.lst` contains "LANGUAGE SKILLS" and "ACADEMIC QUALIFICATIONS". A section body runs from its
heading (or work-experience marker) to the next one. A work-experience marker is a JAPE match of a
job-title gazetteer lookup, an organization lookup and ANNIE `Date` annotations within 7 tokens of
each other (`WorkExperienceFinder.jape`). It can fire in any section. Its `text` is the body after
the marker. Arrays come out in `HashMap` order, not document order.

| Record key | From | Mapping |
|---|---|---|
| `name` | `basics.name` | `firstName middleName surname`, joined. |
| `email`, `phone`, `location` | `basics.email[]`, `phone[]`, `address[]` | The value that occurs first in the document. `address` never fired on this corpus. |
| `linkedin` / `github` / `website` | `basics.url[]` | `common.classify_urls` (by host; scheme, `www.` and trailing `/` dropped). For `.txt` inputs upstream also returns its own XHTML namespace `http://www.w3.org/1999/xhtml">` as a URL (see `.txt` below). That one value is dropped. |
| `experience[]` | `work_experience` **markers** only | One entry per marker, in document order (each marker's `text` is located in the converted document). `title` = `jobtitle`, `company` = `organization`, as is. These are the gazetteer words the grammar matched, e.g. "Developer" for "Full Stack Developer". They are not expanded. |
| `experience[].start` / `.end` | `date_start` / `date_end` | `common.parse_date_range` on each string (`date_start` alone may hold a whole range). **Generous:** upstream's `DATE_RULE` has no "Present"/"Now", so for "Aug 2024 – Now" the marker stops after "Aug 2024" and its `text` begins " – Now". When `date_end` is missing and the entry's own `text` begins with a dash/"to" followed by a present-word or date, that becomes `end`. Without this rule: overall 36.5, exp end 24.5. When "Present" sits *inside* the marker span ("10/2025–Present\nPhilips", where the organization follows), upstream's JSON doesn't contain it, and `end` stays null. |
| `experience[].bullets` | marker `text` | Split at bullet glyphs (`common`'s set plus `∗➤→`), at a whitespace-delimited `*`, and at `-`/`–`/`—` that start a line or follow sentence-ending punctuation. A dash inside a date range is left alone. Text before the first bullet marker is the end of the header line ("(5 months) Sunnyvale, CA") and is skipped. Without markers, every line is an item, except a first line of 60 characters or less that continues the header line. Items that are only a date or "Present" are dropped. The next entry's title words that run into the last bullet ("... by channel SEO") are left, because upstream put them there. |
| `experience[].location` | (none) | `null`. Not extracted. |
| `skills` | sections routed to skills | Lines are joined when a line ends in ",", because the list wrapped. Then `common.split_skill_lines` runs: split on `, ; \|` and bullets (not inside parentheses), drop `Label:` prefixes, de-duplicate. A spaced ` / ` is also a separator ("ANSYS / Siemens NX"). "CI/CD" stays whole. Items with no letter are dropped. |
| `languages` | sections routed to languages | The same splitting, plus ")" followed by more text is an item boundary ("Hindi (Mother tongue) English (Professional)"). Parentheticals and a trailing " – proficiency" / ": level" are removed. Languages that PDF text extraction joined with no separator ("French English Italian") stay one item. Splitting them would need a language lexicon. |
| `certifications` | sections routed to certifications | The same splitting as skills, then each item is cut at its first spaced dash ("PRINCE2 Practitioner — AXELOS" → "PRINCE2 Practitioner"). Comma-separated issuers ("…, American Heart Association, 2024") become their own items. Year-only items are dropped. |
| `summary` | sections routed to summary | One section's text, with leading `:`, `-` and `=` underlines stripped. Upstream often returns several summary-bucket sections; a LinkedIn export gives a "Profile" contact block *and* a "Summary". The one chosen is the first by heading rank (summary > objective/about > profile > other), then by document order. They are not concatenated, because the evaluator's `token_set_ratio` would reward a superset. |
| `education[]` | (none) | `[]`. See "Not mapped". |
| `projects` | (none) | `[]`. See "Not mapped". |
| (ignored) | `basics.gender`, `basics.title` (headline), `accomplishments`, `awards`, `credibility`, `extracurricular`, `misc` (unless routed by heading), and `work_experience` entries keyed by a section heading | No schema slot. A heading-keyed `work_experience` entry is an undivided section body, typically the jobs before the first marker. |

**Section routing (generous).** Each `{heading: text}` section goes to the record field its
*heading* names, and otherwise to upstream's bucket. The rules: a heading matching `language`
(but not programming/computer/coding/scripting/technical/software) goes to `languages`.
`certific|licen[cs]` goes to `certifications`. `skill|expertise|technolog|competenc|tools|proficienc`
goes to `skills`. `educat|academic|qualification|training|degree` goes to education, which is not
mapped. `project` goes to projects, which is not mapped. Upstream's gazetteer files "LANGUAGE
SKILLS" and "ACADEMIC QUALIFICATIONS" under `skills`, "Certifications" under
`education_and_training` and "SKILLS SUMMARY" under `summary`. Taking the buckets literally
would put degrees and spoken languages into `skills` and leave `languages`/`certifications`
empty. Bucket-only mapping scores 31.9 overall (skills 73.3, other_sections 0.0) against 37.8.

**Partly matched headings.** The gazetteer matches "SKILLS" in "SKILLS & TOOLS", so the value
starts with " & TOOLS". A first line that starts with `&` or `and` is treated as the rest of the
heading and dropped.

**`.txt` inputs.** Upstream's conversion writes Tika's XHTML into a file that still ends in
`.txt`. GATE then reads it as plain text, so the section values contain markup (`&amp;`,
`</p></body></html`), and the namespace URL shows up in `basics.url`. For `.txt` documents the
adapter strips tags and unescapes entities in every value. This is format conversion only; what
upstream extracted is unchanged.

**Not mapped (and why).** Upstream does not structure education or projects. `education_and_training`
is one undivided string per section ("B.Sc., Public Health Birla Institute of Technology and
Science, Pilani 2025 CGPA 9.4 Best Thesis Award"), and project sections are heading-keyed
`work_experience` blobs. Getting institution/degree/dates or project names out of those strings
would mean writing a new parser. That is the same line the pyresparser adapter draws for its
undivided experience lines. The evaluator only pairs an education entry when institution/degree
similarity carries it over 0.4, so entries holding only dates or a degree level could never score
anyway. `run_native()` returns the raw text for inspection.

## Results (bench/corpus, 120 docs: 75 PDF, 30 DOCX, 15 TXT)

```
uv run python -m bench.run --corpus bench/corpus --parsers gate_resumeparser --out bench/results_gate_resumeparser
```

| view | overall | exact | contact | experience | bullets | education | skills | summary | other | exp F1 | fail | mean s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| all formats (worker) | 37.8 | 36.1 | 36.0 | 14.0 | 38.1 | 0.0 | 80.2 | 60.3 | 35.9 | 0.0 | 0.8 % | 0.060 |
| PDF only (worker) | 36.3 | 34.0 | 34.6 | 12.9 | 35.5 | 0.0 | 77.1 | 60.4 | 33.6 | 0.0 | 1.3 % | 0.064 |
| all formats (`GATE_RESUMEPARSER_MODE=cli`) | 37.6 | 35.9 | 36.0 | 13.6 | 37.4 | 0.0 | 80.2 | 60.3 | 35.9 | 0.0 | 0.8 % | 1.895 |
| PDF only (`GATE_RESUMEPARSER_MODE=cli`) | 36.2 | 34.0 | 34.6 | 12.7 | 35.2 | 0.0 | 77.1 | 60.4 | 33.6 | 0.0 | 1.3 % | 1.954 |

Key fields (all / PDF): name 45.8 / 40.0, email 76.7 / 68.0, phone 49.1 / 51.5, location 0 / 0,
linkedin 36.9 / 34.0, title 0.9 / 0.7, company 13.6 / 12.8, exp start 36.5 / 33.3, exp end 32.7 / 30.4,
institution/degree/edu end 0 / 0, skills F1 80.2 / 77.1, certs F1 48.3 / 39.1, langs F1 59.4 / 61.7.

By format: docx 43.0, pdf 36.3, txt 35.6.

## Fairness notes

In its favour (generous mapping):

- Sections are routed by the heading text upstream returns, not by its gazetteer bucket. That is
  worth +5.9 overall, mostly certifications and languages.
- "Present"/next date read from the start of an entry's own `text`: +1.3 overall.
- Skills, language and certification section text is split into items with the shared helpers,
  plus the small fixes above (wrapped comma lists, spaced slashes, proficiency stripping, issuer
  cut, partly matched heading tails). `.txt` markup and the XHTML-namespace URL artifact are
  removed.
- One summary is picked from several candidates by heading.
- Experience entries, sections and contact values are put back in document order. Upstream emits
  `HashMap` order. Scoring is order-independent, so this only matters for schema compliance.

Against it (inherent, left as is):

- **Experience entry F1 is 0.** An entry counts only when title, company *and* both dates match.
  `jobtitle` is the single gazetteer word the grammar matched ("Manager" for "SEO Manager"), so
  titles match 0.9 % of the time. Companies come only from ANNIE's organization gazetteer
  (13.6 %). Markers also fire on education lines, which creates spurious entries such as
  organization "GPA" or "BA".
- **No education or projects** (see "Not mapped"), and no work location.
- Contact details are found only in the profile area at the top (`ProfileSection.jape`). Sidebar
  layouts often give no `basics` at all. `NameFinder` often returns a non-name ("Therapy",
  "Munich"). `PhoneFinder` finds no phone for 53 of 108 documents that have one, and truncates
  2 more ("369 67323" for "+20 (0) 11 369 67323").
- One document (`r0036`) crashes inside upstream's `EmailFinder.jape`. The CLI crashes the same way.
- `.txt` is supported by upstream's extension switch, but its conversion bug (XHTML parsed as plain
  text) degrades it. It still runs, so `txt` is in `FORMATS`.
- Identity-hash tie-breaking (see "Persistent worker") means a different JVM build could change a
  handful of fields. On OpenJDK 21 the worker and the CLI differ on 15 of 119 documents, by one
  or two features each, and the scores differ by 0.2 overall (37.8 vs 37.6) and 0.1 PDF-only (36.3 vs 36.2).

Speed: the warm worker takes about 0.06 s per document. Upstream's own CLI pays JVM start-up,
`Gate.init()` and `.gapp` loading on every run (about 1.9 s per document), which its README
acknowledges ("I did not expose the capability to process corpus data").
