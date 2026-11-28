"""End-to-end pipeline: document -> sections -> entities -> Resume."""

from __future__ import annotations

import datetime as _dt
import re
import time
from pathlib import Path

from anatomy import __version__
from anatomy.entities.contact import EMAIL_RE, extract_contact
from anatomy.entities.dates import DateRange, PartialDate, merge_months
from anatomy.entities.education import parse_education
from anatomy.entities.experience import parse_experience
from anatomy.entities.misc import (
    parse_certifications,
    parse_items,
    parse_languages,
    parse_list,
    parse_projects,
    parse_summary,
)
from anatomy.entities.skills import load_taxonomy, parse_skill_lines
from anatomy.extract import load
from anatomy.extract.document import Document, Line
from anatomy.models import Language, Meta, Position, Resume, SectionInfo, Skill
from anatomy.sections.detect import Section, detect_sections
from anatomy.textutil import clean, norm_key, word_count


def parse(
    source: str | Path | bytes,
    *,
    filename: str | None = None,
    today: _dt.date | None = None,
    taxonomy_path: str | None = None,
) -> Resume:
    """Parse a resume (PDF, DOCX or text) into a structured :class:`Resume`.

    ``today`` fixes the reference date used for "Present" durations so results
    are reproducible.
    """
    t0 = time.perf_counter()
    if isinstance(source, (str, Path)) and filename is None:
        filename = Path(source).name
    doc = load(source, filename=filename)
    resume = parse_document(doc, today=today, taxonomy_path=taxonomy_path)
    resume.meta = Meta(
        version=__version__,
        file=filename,
        format=doc.kind,
        pages=doc.pages,
        elapsed_ms=round((time.perf_counter() - t0) * 1000, 1),
        warnings=doc.warnings,
        layout=doc.layout,
        hidden_text_words=len(doc.hidden_text),
    )
    return resume


def parse_document(doc: Document, today: _dt.date | None = None, taxonomy_path: str | None = None) -> Resume:
    today = today or _dt.date.today()
    sections = detect_sections(doc)
    index = {id(ln): i for i, ln in enumerate(doc.lines)}
    by_kind: dict[str, list[Section]] = {}
    for s in sections:
        by_kind.setdefault(s.kind, []).append(s)

    def lines_of(kind: str) -> list[Line]:
        return [ln for s in by_kind.get(kind, []) for ln in s.lines]

    resume = Resume(contact=extract_contact(doc, sections))
    taxonomy = load_taxonomy(taxonomy_path)

    # Summary
    summary_lines = lines_of("summary")
    resume.summary = parse_summary(summary_lines) if summary_lines else _summary_fallback(by_kind.get("header", []), resume)

    # Experience-like sections
    resume.experience = parse_experience(lines_of("experience"), index, doc.kind, "experience", today)
    resume.volunteer = parse_experience(lines_of("volunteer"), index, doc.kind, "volunteer", today)
    resume.activities = parse_experience(lines_of("activities"), index, doc.kind, "activities", today)
    resume.education = parse_education(lines_of("education"), index, today)

    # Languages (spoken), unless the section actually lists programming languages
    lang_lines = lines_of("languages")
    skill_lines = lines_of("skills")
    if lang_lines:
        langs = parse_languages(lang_lines)
        prog = [h for ln in lang_lines for h in taxonomy.find(ln.text, list_context=True)]
        if not langs and prog:
            skill_lines = skill_lines + lang_lines
        resume.languages = langs

    resume.certifications = parse_certifications(lines_of("certifications"), doc.kind)
    resume.projects = parse_projects(lines_of("projects"), doc.kind, today)
    resume.awards = parse_items(lines_of("awards"), doc.kind)
    resume.publications = parse_items(lines_of("publications"), doc.kind)
    resume.interests = parse_list(lines_of("interests"))
    resume.courses = parse_list(lines_of("courses"))

    # Skills
    _skills(resume, skill_lines, taxonomy, today, doc.kind)

    resume.total_experience_months = _total_months(resume.experience, today) if resume.experience else None
    resume.sections = [
        SectionInfo(
            kind=s.kind,
            heading=s.heading,
            page=(s.heading_line or (s.lines[0] if s.lines else None)).page if (s.heading_line or s.lines) else None,
            line_count=len(s.lines),
        )
        for s in sections
    ]
    return resume


def _summary_fallback(header_sections: list[Section], resume: Resume) -> str | None:
    paras = []
    for s in header_sections:
        for ln in s.lines:
            t = clean(ln.text)
            if word_count(t) >= 12 and not EMAIL_RE.search(t) and not re.search(r"https?://|linkedin|github", t, re.IGNORECASE):
                paras.append(t)
    return " ".join(paras) or None


def _skill_strings(lines: list[Line], kind: str = "pdf") -> list[str]:
    out: list[str] = []
    wrapped_flags: list[bool] = []
    for ln in lines:
        # only a PDF line that runs to its column's right edge can be a soft wrap
        wrapped = kind == "pdf" and ln.region_width > 1 and (ln.region_x1 - ln.x1) <= 0.15 * ln.region_width
        if len(ln.segments) > 1:
            # A label segment followed by values: "Languages    Python, Go"
            segs = [s.text for s in ln.segments]
            if segs[0].rstrip().endswith(":") or (len(segs) == 2 and len(segs[0].split()) <= 3 and "," in segs[1]):
                out.append(f"{segs[0].rstrip(':')}: {' '.join(segs[1:])}")
                wrapped_flags.append(False)
            else:
                out.extend(segs)
                wrapped_flags.extend([False] * len(segs))
        else:
            out.append(ln.text)
            wrapped_flags.append(wrapped)
    # Re-join items broken across wrapped lines. Inside a delimited list
    # ("Python, Swift, Jetpack" / "Compose, gRPC") a line break is just a
    # wrap; one-item-per-line lists have no delimiters and stay separate.
    joined: list[str] = []
    prev_wrapped = False
    for s, wrapped in zip(out, wrapped_flags):
        s = s.strip()
        if not s:
            continue
        starts_new = bool(re.match(r"^\s*[•●▪◦*\-–]\s", s)) or bool(re.match(r"^[^,;:|•]{1,40}[:：]", s))
        continues = joined and (prev_wrapped or joined[-1].rstrip().endswith((",", ";", "|", "•", "/")))
        if continues and not starts_new and re.search(r"[,;|•·/]", joined[-1]):
            joined[-1] = joined[-1].rstrip() + " " + s
        else:
            joined.append(s)
        prev_wrapped = wrapped
    return joined


def _skills(resume: Resume, skill_lines: list[Line], taxonomy, today, kind: str = "pdf") -> None:
    agg: dict[str, Skill] = {}
    ranges: dict[str, list[DateRange]] = {}
    last: dict[str, str] = {}

    def add(entry, surface: str, source: str, listed: bool, label: str | None = None):
        surface = surface.strip()
        if not surface:
            return None
        key = entry.name.lower() if entry else norm_key(surface)
        if not key:
            return None
        sk = agg.get(key)
        if sk is None:
            sk = Skill(
                name=entry.name if entry else surface,
                category=entry.category if entry else (norm_key(label).replace(" ", "_") if label else None),
                normalized=entry is not None,
            )
            agg[key] = sk
        if surface not in sk.surface_forms:
            sk.surface_forms.append(surface)
        if source not in sk.sources:
            sk.sources.append(source)
        sk.listed = sk.listed or listed
        sk.mentions += 1
        return key

    listed, spoken = parse_skill_lines(_skill_strings(skill_lines, kind), taxonomy)
    for item in listed:
        add(item.entry, item.surface, "skills", True, item.category_label)
    known_langs = {lang.name.lower() for lang in resume.languages}
    for name in spoken:
        if name.lower() not in known_langs:
            resume.languages.append(Language(name=name[0].upper() + name[1:]))
            known_langs.add(name.lower())

    for pos in resume.experience:
        text = " \n".join([pos.title or ""] + pos.bullets)
        found = []
        for hit in taxonomy.find(text):
            key = add(hit.entry, hit.surface, "experience", False)
            if key and hit.entry and hit.entry.name not in found:
                found.append(hit.entry.name)
            if key and pos.dates and pos.dates.start:
                ranges.setdefault(key, []).append(_to_range(pos))
                end = "present" if pos.dates.current else (pos.dates.end or pos.dates.start)
                if key not in last or end == "present" or (last[key] != "present" and end > last[key]):
                    last[key] = end
        pos.skills = found
    for proj in resume.projects:
        text = " \n".join([proj.name or ""] + proj.bullets)
        found = []
        for hit in taxonomy.find(text):
            add(hit.entry, hit.surface, "projects", False)
            if hit.entry and hit.entry.name not in found:
                found.append(hit.entry.name)
        proj.skills = found
    if resume.summary:
        for hit in taxonomy.find(resume.summary):
            add(hit.entry, hit.surface, "summary", False)

    for key, sk in agg.items():
        if key in ranges:
            unique = {(r.start, r.end, r.current): r for r in ranges[key]}
            sk.months_experience = merge_months(list(unique.values()), today)
        sk.last_used = last.get(key)
    # Listed skills first (in document order), then mined ones by frequency.
    listed_skills = [s for s in agg.values() if s.listed]
    mined = sorted((s for s in agg.values() if not s.listed), key=lambda s: -s.mentions)
    resume.skills = listed_skills + mined


def _parse_iso(value: str | None) -> PartialDate | None:
    if not value:
        return None
    parts = value.split("-")
    return PartialDate(int(parts[0]), int(parts[1]) if len(parts) > 1 else None)


def _to_range(pos: Position) -> DateRange:
    d = pos.dates
    return DateRange(_parse_iso(d.start), _parse_iso(d.end), d.current, d.raw or "", (0, 0))


def _total_months(positions: list[Position], today) -> int | None:
    rngs = [_to_range(p) for p in positions if p.dates and p.dates.start and p.employment_type != "internship"]
    if not rngs:
        return None
    return merge_months(rngs, today)
