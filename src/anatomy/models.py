"""Public output schema."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Source(BaseModel):
    """Where a value came from, for explainability and UI highlighting."""

    page: int
    section: str | None = None
    lines: list[int] = Field(default_factory=list, description="indices into the document's line list")


class Dates(BaseModel):
    start: str | None = Field(None, description="YYYY-MM or YYYY")
    end: str | None = Field(None, description="YYYY-MM or YYYY; null when current")
    current: bool = False
    expected: bool = False
    raw: str | None = None
    months: int | None = Field(None, description="duration in months (inclusive)")


class Phone(BaseModel):
    raw: str
    e164: str | None = None
    country: str | None = None


class Url(BaseModel):
    kind: str = Field(description="linkedin | github | gitlab | stackoverflow | twitter | portfolio | other")
    url: str


class Contact(BaseModel):
    name: str | None = None
    headline: str | None = None
    emails: list[str] = Field(default_factory=list)
    phones: list[Phone] = Field(default_factory=list)
    location: str | None = None
    urls: list[Url] = Field(default_factory=list)

    def url(self, kind: str) -> str | None:
        return next((u.url for u in self.urls if u.kind == kind), None)


class Position(BaseModel):
    title: str | None = None
    company: str | None = None
    location: str | None = None
    dates: Dates | None = None
    employment_type: str | None = Field(None, description="internship | contract | part_time | freelance | full_time")
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list, description="canonical skills mentioned in this role")
    confidence: float = 0.0
    source: Source | None = None


class Education(BaseModel):
    institution: str | None = None
    degree: str | None = None
    degree_level: str | None = None
    field: str | None = None
    location: str | None = None
    dates: Dates | None = None
    gpa: str | None = None
    gpa_scale: str | None = None
    honors: list[str] = Field(default_factory=list)
    details: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    source: Source | None = None


class Skill(BaseModel):
    name: str = Field(description="canonical name when known, otherwise as written")
    category: str | None = None
    normalized: bool = Field(False, description="matched to the skills taxonomy")
    surface_forms: list[str] = Field(default_factory=list)
    listed: bool = Field(False, description="appears in a skills section")
    sources: list[str] = Field(default_factory=list, description="sections it was found in")
    mentions: int = 0
    months_experience: int | None = Field(None, description="union of durations of roles that mention it")
    last_used: str | None = Field(None, description="'present' or YYYY(-MM) of the latest role mentioning it")


class Certification(BaseModel):
    name: str
    issuer: str | None = None
    date: str | None = None
    raw: str | None = None


class Language(BaseModel):
    name: str
    proficiency: str | None = None


class Project(BaseModel):
    name: str | None = None
    dates: Dates | None = None
    url: str | None = None
    bullets: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)


class Item(BaseModel):
    text: str
    date: str | None = None


class SectionInfo(BaseModel):
    kind: str
    heading: str | None = None
    page: int | None = None
    line_count: int = 0


class Meta(BaseModel):
    parser: str = "anatomy"
    version: str
    file: str | None = None
    format: str
    pages: int
    elapsed_ms: float
    warnings: list[str] = Field(default_factory=list)
    layout: list[dict] = Field(default_factory=list)
    hidden_text_words: int = 0


class Resume(BaseModel):
    contact: Contact = Field(default_factory=Contact)
    summary: str | None = None
    experience: list[Position] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    skills: list[Skill] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    awards: list[Item] = Field(default_factory=list)
    publications: list[Item] = Field(default_factory=list)
    volunteer: list[Position] = Field(default_factory=list)
    activities: list[Position] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    courses: list[str] = Field(default_factory=list)
    total_experience_months: int | None = None
    sections: list[SectionInfo] = Field(default_factory=list)
    meta: Meta | None = None
