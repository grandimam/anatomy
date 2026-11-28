"""Per-document presentation choices.

`sample_style` draws generic choices; each renderer module then gets a chance
to constrain them through its `configure(style, person, rng)` hook (for
example, LinkedIn exports always use full month names and " - ").
"""

from __future__ import annotations

import random

from .model import Person, Style
from .vocab.sections import ACCENTS, HEADINGS, SANS_FONTS, SERIF_FONTS

RANGE_SEPS = [" – ", " – ", " - ", " — ", "–", " to "]
PRESENT = ["Present", "Present", "Present", "Current", "Now"]
DATE_FMTS = ["mon", "mon", "month", "mon_dot", "mm_yyyy", "yyyy_mm", "mm_dot_yyyy", "year"]
GLYPHS = ["•", "•", "•", "▪", "–", "-", "*", "◦", "➢"]


def sample_style(rng: random.Random, person: Person, template: str) -> Style:
    headings = {k: rng.choice(v) for k, v in HEADINGS.items()}
    date_fmt = rng.choice(DATE_FMTS)
    # education dates: same format, years only, or the same with end date only
    edu_date_fmt = rng.choice([date_fmt, date_fmt, "year"])
    edu_date_mode = rng.choice(["range", "range", "end"])
    country = person.place.country
    us_like = country in ("US", "CA", "PH")
    titles_have_comma = any("," in r.title for j in person.jobs for r in j.roles)
    companies_have_comma = any("," in j.company for j in person.jobs)
    layouts = ["title_first", "title_first", "title_first", "company_first", "company_first",
               "inline_at", "inline_pipe", "inline_dash"]
    if not titles_have_comma and not companies_have_comma:
        layouts.append("inline_comma")
    has_intern = any(r.internship for j in person.jobs for r in j.roles)

    summary_kind = None
    r = rng.random()
    if person.student:
        summary_kind = "objective" if r < 0.35 else ("summary" if r < 0.6 else None)
    elif r < 0.62:
        summary_kind = "summary"
    elif r < 0.68:
        summary_kind = "objective"

    if us_like:
        loc_fmt = rng.choice(["city_abbr", "city_abbr", "city_abbr", "city_region", "city_abbr_country"])
    else:
        loc_fmt = rng.choice(["city_country", "city_country", "city_region_country", "city"])
    if person.place.city == person.place.country_name:
        loc_fmt = "city"

    skills_mode = rng.choice(["comma", "categorized", "categorized", "grid"])
    font = rng.choice(SERIF_FONTS + SANS_FONTS)
    st = Style(
        template=template,
        headings=headings,
        heading_upper=rng.random() < 0.55,
        date_fmt=date_fmt,
        edu_date_fmt=edu_date_fmt,
        edu_date_mode=edu_date_mode,
        range_sep=rng.choice(RANGE_SEPS),
        present=rng.choice(PRESENT),
        season_internships=has_intern and rng.random() < 0.35,
        entry_layout=rng.choice(layouts),
        show_exp_location=rng.random() < 0.6,
        bullet=rng.choice(GLYPHS) if rng.random() > 0.12 else None,
        bullet_period=rng.random() < 0.35,
        max_bullets=6,
        show_phone=rng.random() < 0.93,
        show_location=rng.random() < 0.85,
        show_linkedin=person.linkedin is not None,
        show_github=person.github is not None,
        show_website=person.website is not None,
        show_middle=person.middle is not None and rng.random() < 0.7,
        url_style=rng.choice(["bare", "bare", "www", "https"]),
        location_fmt=loc_fmt,
        contact_sep=rng.choice([" | ", " | ", " · ", " • ", "  ⋄  ", "  |  "]),
        contact_labels=rng.random() < 0.18,
        show_headline=rng.random() < 0.4,
        summary_kind=summary_kind,
        show_projects=bool(person.projects) and rng.random() < 0.85,
        show_certs=bool(person.certs) and rng.random() < 0.9,
        show_langs=len(person.languages) > 1 and rng.random() < 0.6,
        show_awards=bool(person.awards) and rng.random() < 0.7,
        show_interests=bool(person.interests) and rng.random() < 0.7,
        skills_mode=skills_mode,
        lang_fmt=rng.choice(["paren", "paren", "dash", "colon", "plain"]),
        lang_inline=rng.random() < 0.55,
        cert_fmt=rng.choice(["name", "name", "name_year", "name_issuer", "name_issuer_year"]),
        degree_fmt=rng.choice(["in", "in", "comma", "space", "dash"]),
        gpa_inline=rng.random() < 0.5,
        show_edu_details=rng.random() < 0.6,
        edu_first=person.student or (person.years < 1.5 and rng.random() < 0.6),
        sidebar_side=rng.choice(["left", "left", "right"]),
        two_column=False,
        font=font,
        accent=rng.choice(ACCENTS),
        page="letter" if country in ("US", "CA", "PH") else "a4",
        base_size=rng.choice([10, 10.5, 10.5, 11]),
        variant={},
    )
    if st.skills_mode == "categorized" and len(person.skills) < 2:
        st.skills_mode = "comma"
    if person.length == "short":
        st.max_bullets = rng.choice([3, 4, 5])
    return st
