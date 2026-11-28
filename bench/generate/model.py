"""Document model.

Three layers:

* ``Person``: the sampled ground truth (full-precision dates, all facts).
* ``Style``: per-document presentation choices (heading words, date format,
  layout, which optional sections are shown, ...).
* ``View``: the resolved document — exactly the strings a renderer prints,
  each paired with its gold value. Renderers read only the View, and the gold
  record is derived only from the View, so gold matches the page by
  construction.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .dates import YM

# --------------------------------------------------------------------------- truth


@dataclass
class Place:
    city: str
    region: str | None
    region_abbr: str | None
    country: str  # ISO-ish code used in vocab.places
    country_name: str
    country_short: str


@dataclass
class Role:
    title: str
    start: YM
    end: YM | None  # None = ongoing
    bullets: list[str]
    internship: bool = False


@dataclass
class Job:
    company: str
    place: Place | None
    remote: bool
    roles: list[Role]  # most recent first


@dataclass
class Education:
    institution: str
    city: str | None
    degree_key: str
    field: str | None
    start: YM | None
    end: YM
    expected: bool = False
    gpa: str | None = None
    gpa_scale: str | None = None
    honors: list[str] = field(default_factory=list)
    coursework: list[str] = field(default_factory=list)


@dataclass
class Cert:
    name: str
    issuer: str
    year: int | None


@dataclass
class Language:
    name: str
    level: str  # native | fluent | professional | conversational | basic


@dataclass
class Project:
    name: str
    desc: str
    tech: list[str]
    year: int | None


@dataclass
class Person:
    first: str
    last: str
    middle: str | None
    gender: str
    name_locale: str
    place: Place
    family: str
    track: str
    years: float
    student: bool
    email: str
    phone: str
    linkedin: str | None  # handle
    github: str | None  # handle
    website: str | None  # domain/path without scheme
    headline: str
    summary: str
    objective: str
    jobs: list[Job]
    education: list[Education]
    skills: dict[str, list[str]]  # canonical category -> items
    certs: list[Cert]
    languages: list[Language]
    projects: list[Project]
    awards: list[str]
    interests: list[str]
    length: str  # "short" (aim 1 page) | "long" (aim 2 pages)


# --------------------------------------------------------------------------- style


@dataclass
class Style:
    template: str
    headings: dict[str, str]
    heading_upper: bool
    # dates
    date_fmt: str
    edu_date_fmt: str
    edu_date_mode: str  # "range" | "end"
    range_sep: str
    present: str
    season_internships: bool
    # experience entries
    entry_layout: str  # title_first | company_first | inline_comma | inline_at | inline_pipe | inline_dash
    show_exp_location: bool
    bullet: str | None  # glyph; "auto" = native list bullets; None = paragraph descriptions
    bullet_period: bool
    max_bullets: int
    # contact
    show_phone: bool
    show_location: bool
    show_linkedin: bool
    show_github: bool
    show_website: bool
    show_middle: bool
    url_style: str  # bare | www | https
    location_fmt: str  # city_abbr | city_region | city_country | city_region_country
    contact_sep: str
    contact_labels: bool
    show_headline: bool
    # sections
    summary_kind: str | None  # None | "summary" | "objective"
    show_projects: bool
    show_certs: bool
    show_langs: bool
    show_awards: bool
    show_interests: bool
    skills_mode: str  # comma | categorized | grid | list | top3
    lang_fmt: str  # paren | dash | colon | plain | linkedin
    lang_inline: bool
    cert_fmt: str  # name | name_year | name_issuer | name_issuer_year
    degree_fmt: str  # in | comma | space | dash | linkedin
    gpa_inline: bool
    show_edu_details: bool
    edu_first: bool
    # pure layout (renderer only)
    sidebar_side: str = "left"
    two_column: bool = False
    font: str = ""
    accent: str = "#1f3a5f"
    page: str = "letter"
    base_size: float = 10.5
    variant: dict = field(default_factory=dict)

    def tags(self) -> list[str]:
        t = [
            f"date:{self.date_fmt}", f"edu_date:{self.edu_date_fmt}/{self.edu_date_mode}",
            f"sep:{_SEP_NAMES.get(self.range_sep, self.range_sep.strip())}", f"present:{self.present}",
            f"layout:{self.entry_layout}", f"skills:{self.skills_mode}", f"degree_fmt:{self.degree_fmt}",
            f"heading:{self.headings.get('experience', '')}", f"page:{self.page}",
            "bullets:paragraph" if self.bullet is None else f"bullets:{self.bullet}",
        ]
        if self.summary_kind:
            t.append(f"has_{self.summary_kind}")
        if self.season_internships:
            t.append("season_dates")
        if self.two_column:
            t.append("two_column")
        if self.template in ("html_sidebar", "docx_table", "linkedin_like"):
            t.append(f"sidebar:{self.sidebar_side}")
        if self.show_exp_location:
            t.append("exp_location")
        if self.contact_labels:
            t.append("contact_labels")
        t.append(f"url:{self.url_style}")
        t.append(f"location_fmt:{self.location_fmt}")
        if self.show_langs:
            t.append(f"lang_fmt:{self.lang_fmt}")
        if self.show_certs:
            t.append(f"cert_fmt:{self.cert_fmt}")
        if self.edu_first:
            t.append("education_first")
        return t


_SEP_NAMES = {" – ": "en_dash", "–": "en_dash_tight", " — ": "em_dash", " - ": "hyphen", " to ": "to"}

# --------------------------------------------------------------------------- view


@dataclass
class VContact:
    name: str
    headline: str | None
    email: str | None
    phone: str | None
    location: str | None
    linkedin: str | None
    github: str | None
    website: str | None


@dataclass
class VRole:
    title: str
    dates: str
    start: str | None
    end: str | None
    bullets: list[str]  # bullet texts (no glyph); empty when `paragraph` is set
    paragraph: str | None = None
    location: str | None = None  # per-role location (LinkedIn); overrides job location in gold
    duration: str | None = None


@dataclass
class VJob:
    company: str
    location: str | None
    roles: list[VRole]
    total_duration: str | None = None


@dataclass
class VEdu:
    institution: str
    location: str | None  # display only (schema has no education location)
    degree: str | None
    field: str | None
    degree_line: str  # degree + field as printed
    level: str | None
    dates: str | None
    start: str | None
    end: str | None
    gpa: str | None
    gpa_text: str | None
    details: list[str] = field(default_factory=list)


@dataclass
class VSkills:
    mode: str
    groups: list[tuple[str | None, list[str]]]

    def items(self) -> list[str]:
        return [s for _, items in self.groups for s in items]


@dataclass
class VItem:
    display: str
    gold: str


@dataclass
class VProject:
    name: str
    tech: str | None
    dates: str | None
    bullets: list[str]


@dataclass
class View:
    template: str
    style: Style
    contact: VContact
    summary: str | None
    jobs: list[VJob]
    education: list[VEdu]
    skills: VSkills | None
    certs: list[VItem]
    languages: list[VItem]
    projects: list[VProject]
    awards: list[str]
    interests: list[str]
    headings: dict[str, str]
    person: Person

    def heading(self, key: str) -> str:
        h = self.headings[key]
        return h.upper() if self.style.heading_upper else h

    def gold(self) -> dict:
        c = self.contact
        exp = []
        for job in self.jobs:
            for r in job.roles:
                exp.append({
                    "title": r.title,
                    "company": job.company,
                    "location": r.location if r.location is not None else job.location,
                    "start": r.start,
                    "end": r.end,
                    "bullets": [r.paragraph] if r.paragraph else list(r.bullets),
                })
        edu = [{
            "institution": e.institution, "degree": e.degree, "degree_level": e.level, "field": e.field,
            "start": e.start, "end": e.end, "gpa": e.gpa,
        } for e in self.education]
        return {
            "name": c.name, "email": c.email, "phone": c.phone, "location": c.location,
            "linkedin": c.linkedin, "github": c.github, "website": c.website,
            "summary": self.summary,
            "experience": exp,
            "education": edu,
            "skills": self.skills.items() if self.skills else [],
            "certifications": [x.gold for x in self.certs],
            "languages": [x.gold for x in self.languages],
            "projects": [p.name for p in self.projects],
        }

    def tags(self) -> list[str]:
        t = self.style.tags()
        if any(len(j.roles) > 1 for j in self.jobs):
            t.append("two_roles_same_company")
        if any(e.gpa for e in self.education):
            t.append("gpa")
        if self.contact.linkedin:
            t.append("has_linkedin")
        if self.contact.github:
            t.append("has_github")
        if self.contact.website:
            t.append("has_website")
        if self.certs:
            t.append("certifications")
        if self.languages:
            t.append("languages")
        if self.projects:
            t.append("projects")
        if any(e.dates and "xpected" in e.dates for e in self.education):
            t.append("expected_graduation")
        t.append(f"family:{self.person.family}")
        t.append(f"country:{self.person.place.country}")
        t.extend(sorted({f"degree_level:{e.level}" for e in self.education if e.level}))
        return t
