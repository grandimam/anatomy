"""Resolve (Person, Style) into a View: display strings paired with gold values."""

from __future__ import annotations

import random

from .dates import fmt_range, fmt_ym, gold_ym, linkedin_duration
from .model import (Person, Place, Style, VContact, VEdu, View, VItem, VJob, VProject, VRole,
                    VSkills)
from .vocab.education import DEGREES, LINKEDIN_DEGREE
from .vocab.places import COUNTRIES
from .vocab.professions import FAMILIES, PROFICIENCY


def fmt_place(p: Place | None, fmt: str, home_country: str) -> str | None:
    if p is None:
        return None
    if p.city == p.country_name:
        return p.city
    if p.country != home_country and fmt not in ("city_region_country",):
        fmt = "city_country"
    if fmt == "city_abbr":
        return f"{p.city}, {p.region_abbr}" if p.region_abbr else f"{p.city}, {p.country_short}"
    if fmt == "city_abbr_country":
        return f"{p.city}, {p.region_abbr}, {p.country_short}" if p.region_abbr else f"{p.city}, {p.country_short}"
    if fmt == "city_region":
        return f"{p.city}, {p.region}" if p.region and p.region != p.city else f"{p.city}, {p.country_name}"
    if fmt == "city_country":
        return f"{p.city}, {p.country_short}"
    if fmt == "city_region_country":
        if p.region and p.region != p.city:
            return f"{p.city}, {p.region}, {p.country_name}"
        return f"{p.city}, {p.country_name}"
    if fmt == "city":
        return p.city
    raise ValueError(fmt)


def fmt_url(kind: str, value: str, style: str) -> str:
    base = {"linkedin": f"linkedin.com/in/{value}", "github": f"github.com/{value}"}.get(kind, value)
    third_party = base.startswith(("behance.net", "dribbble.com", "github.com"))
    if style == "bare":
        return base
    if style == "www":
        return base if third_party else f"www.{base}"
    if kind == "linkedin":
        return f"https://www.{base}/" if value[-1].isdigit() else f"https://www.{base}"
    return f"https://{base}"


def resolve(person: Person, st: Style, seed: int) -> View:
    rng = random.Random(seed)
    linkedin = st.template == "linkedin_like"
    home = person.place.country
    region = COUNTRIES[home].region_group
    fam = FAMILIES[person.family]

    # ---------------------------------------------------------------- contact
    name = f"{person.first} {person.middle} {person.last}" if st.show_middle else f"{person.first} {person.last}"
    contact = VContact(
        name=name,
        headline=person.headline if st.show_headline else None,
        email=person.email,
        phone=person.phone if st.show_phone else None,
        location=fmt_place(person.place, st.location_fmt, home) if st.show_location else None,
        linkedin=fmt_url("linkedin", person.linkedin, st.url_style) if st.show_linkedin and person.linkedin else None,
        github=fmt_url("github", person.github, st.url_style) if st.show_github and person.github else None,
        website=fmt_url("website", person.website, st.url_style) if st.show_website and person.website else None,
    )

    # ---------------------------------------------------------------- experience
    jobs: list[VJob] = []
    for job in person.jobs:
        if st.show_exp_location:
            loc = "Remote" if job.remote else fmt_place(job.place, st.location_fmt, home)
        else:
            loc = None
        roles = []
        for role in job.roles:
            season = st.season_internships and role.internship
            if linkedin:
                dates, gs, ge = fmt_range(role.start, role.end, "month", " - ", "Present")
            else:
                dates, gs, ge = fmt_range(role.start, role.end, st.date_fmt, st.range_sep, st.present, season)
            texts = role.bullets[: st.max_bullets]
            if st.bullet_period:
                texts = [t if t.endswith(".") else t + "." for t in texts]
            vr = VRole(title=role.title, dates=dates, start=gs, end=ge, bullets=list(texts))
            if st.bullet is None:
                sents = [t if t.endswith(".") else t + "." for t in role.bullets[: min(3, st.max_bullets)]]
                vr.paragraph = " ".join(sents)
                vr.bullets = []
            if linkedin:
                vr.duration = linkedin_duration(role.start, role.end)
                vr.location = loc
            roles.append(vr)
        vj = VJob(company=job.company, location=None if linkedin else loc, roles=roles)
        if linkedin and len(job.roles) > 1:
            vj.total_duration = linkedin_duration(job.roles[-1].start, job.roles[0].end)
        jobs.append(vj)

    # ---------------------------------------------------------------- education
    edus: list[VEdu] = []
    for e in person.education:
        level, spellings = DEGREES[e.degree_key]
        if linkedin:
            degree = LINKEDIN_DEGREE[e.degree_key]
        else:
            degree = rng.choice(spellings.get(region) or spellings["*"])
        field = e.field
        fmt = st.degree_fmt
        is_abbr = " " not in degree and len(degree) <= 7 and ("." in degree or sum(ch.isupper() for ch in degree) >= 2)
        if fmt == "space" and not is_abbr:
            fmt = "in"
        if field is None:
            line = degree
        elif linkedin or fmt == "comma":
            line = f"{degree}, {field}"
        elif fmt == "in":
            line = f"{degree} in {field}"
        elif fmt == "space":
            line = f"{degree} {field}"
        else:  # dash
            line = f"{degree} – {field}"

        if linkedin:
            if e.start and rng.random() < 0.75:
                dates = f"({e.start[0]} - {e.end[0]})"
                gs, ge = str(e.start[0]), str(e.end[0])
            elif e.start:
                dates = f"({fmt_ym(e.start, 'month')} - {fmt_ym(e.end, 'month')})"
                gs, ge = gold_ym(e.start, "month"), gold_ym(e.end, "month")
            else:
                dates, gs, ge = f"({e.end[0]})", None, str(e.end[0])
        else:
            dfmt = st.edu_date_fmt
            if st.edu_date_mode == "end" or e.start is None or level == "high_school":
                txt = fmt_ym(e.end, dfmt)
                if e.expected:
                    txt = f"Expected {txt}"
                dates, gs, ge = txt, None, gold_ym(e.end, dfmt)
            else:
                dates, gs, ge = fmt_range(e.start, e.end, dfmt, st.range_sep, st.present)
                if e.expected:
                    dates += " (Expected)"

        gpa = gpa_text = None
        if e.gpa and not linkedin:
            gpa = e.gpa
            if e.gpa_scale == "10":
                gpa_text = rng.choice([f"CGPA: {gpa}/10", f"CGPA {gpa}", f"GPA: {gpa}/10"])
            else:
                gpa_text = rng.choice([f"GPA: {gpa}/4.0", f"GPA: {gpa}", f"GPA {gpa}", f"Cumulative GPA: {gpa}/4.00",
                                       f"GPA: {gpa} / 4.0"])
        details = []
        if st.show_edu_details and not linkedin:
            for h in e.honors:
                details.append(h if rng.random() < 0.5 else f"Honors: {h}")
            if e.coursework:
                details.append("Relevant Coursework: " + ", ".join(e.coursework))
        loc = e.city if (e.city and not linkedin) else None
        edus.append(VEdu(institution=e.institution, location=loc, degree=degree, field=field,
                         degree_line=line, level=level, dates=dates, start=gs, end=ge, gpa=gpa,
                         gpa_text=gpa_text, details=details))

    # ---------------------------------------------------------------- skills
    skills = None
    if person.skills:
        labels_used = set()
        if st.skills_mode == "categorized":
            groups = []
            for cat, items in person.skills.items():
                opts = [lab for lab in fam["category_labels"].get(cat, [cat]) if lab not in labels_used] or [cat]
                lab = rng.choice(opts)
                labels_used.add(lab)
                groups.append((lab, list(items)))
            skills = VSkills("categorized", groups)
        else:
            flat = [s for items in person.skills.values() for s in items]
            if st.skills_mode == "top3":
                flat = flat[:3]
            elif st.skills_mode in ("grid", "list", "chips"):
                flat = flat[: (15 if st.skills_mode != "list" else 12)]
            skills = VSkills(st.skills_mode, [(None, flat)])

    # ---------------------------------------------------------------- certifications / languages
    certs = []
    if st.show_certs:
        for c in person.certs:
            f = st.cert_fmt
            if f == "name" or c.year is None:
                disp = c.name
            elif f == "name_year":
                disp = rng.choice([f"{c.name} ({c.year})", f"{c.name}, {c.year}"])
            elif f == "name_issuer":
                disp = rng.choice([f"{c.name} — {c.issuer}", f"{c.name}, {c.issuer}"])
            else:
                disp = rng.choice([f"{c.name}, {c.issuer}, {c.year}", f"{c.name} – {c.issuer} ({c.year})"])
            certs.append(VItem(disp, c.name))

    langs = []
    if st.show_langs:
        for lang in person.languages:
            f = st.lang_fmt
            if f == "linkedin":
                prof = rng.choice(PROFICIENCY[lang.level]["linkedin"])
                disp = f"{lang.name} ({prof})"
            elif f == "plain":
                disp = lang.name
            else:
                kind = "cefr" if (f == "colon" and rng.random() < 0.6 and lang.level != "native") else "plain"
                prof = rng.choice(PROFICIENCY[lang.level][kind])
                disp = {"paren": f"{lang.name} ({prof})", "dash": f"{lang.name} – {prof}",
                        "colon": f"{lang.name}: {prof}"}[f]
            langs.append(VItem(disp, lang.name))

    # ---------------------------------------------------------------- projects
    projects = []
    if st.show_projects:
        for p in person.projects:
            projects.append(VProject(name=p.name, tech=", ".join(p.tech) if p.tech else None,
                                     dates=str(p.year) if p.year and rng.random() < 0.5 else None,
                                     bullets=[p.desc]))

    # ---------------------------------------------------------------- summary
    summary = None
    headings = dict(st.headings)
    if st.summary_kind == "summary":
        summary = person.summary
    elif st.summary_kind == "objective":
        summary = person.objective
        headings["summary"] = headings["objective"]

    return View(
        template=st.template, style=st, contact=contact, summary=summary, jobs=jobs, education=edus,
        skills=skills, certs=certs, languages=langs, projects=projects,
        awards=list(person.awards) if st.show_awards else [],
        interests=list(person.interests) if st.show_interests else [],
        headings=headings, person=person,
    )
