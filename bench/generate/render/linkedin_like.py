"""Mimics the layout of a LinkedIn profile "Save to PDF" export.

Left sidebar: Contact, Top Skills, Languages, Certifications (Honors-Awards).
Main column: name, headline, location, Summary, Experience (company, title,
"January 2020 - Present (4 years 11 months)", location, description), Education.
Every page carries a "Page N of M" footer, like the real export.
"""

from __future__ import annotations

import random
from pathlib import Path

from ..model import Person, Style, View
from . import html_common as hc
from .base import html_to_pdf

NAME = "linkedin_like"
FORMAT = "pdf"

WEBSITE_LABEL = ["Portfolio", "Personal", "Company", "Blog", "Other"]


def configure(st: Style, person: Person, rng: random.Random) -> None:
    st.location_fmt = "city_region_country"
    st.url_style = "www"
    st.skills_mode = "top3"
    st.lang_fmt = "linkedin"
    st.lang_inline = False
    st.show_langs = len(person.languages) > 1 and rng.random() < 0.7
    st.cert_fmt = "name"
    st.show_projects = False
    st.show_interests = False
    st.summary_kind = "summary" if rng.random() < 0.8 else None
    st.headings = dict(st.headings, summary="Summary", experience="Experience", education="Education",
                       skills="Top Skills", languages="Languages", certifications="Certifications",
                       awards="Honors-Awards")
    st.heading_upper = False
    st.show_headline = True
    st.show_location = True
    st.show_phone = rng.random() < 0.45
    st.show_middle = False
    st.bullet = rng.choice([None, None, "•", "•", "-"])
    st.bullet_period = rng.random() < 0.5
    st.date_fmt = "month"
    st.edu_date_fmt = "year"
    st.edu_date_mode = "range"
    st.range_sep = " - "
    st.present = "Present"
    st.season_internships = False
    st.entry_layout = "company_first"
    st.degree_fmt = "linkedin"
    st.show_exp_location = rng.random() < 0.7
    st.edu_first = False
    st.contact_labels = False
    st.page = "letter"
    st.sidebar_side = "left"
    st.variant.update(website_label=rng.choice(WEBSITE_LABEL),
                      github_label=rng.choice(["Other", "Personal", "Portfolio"]))


def _desc(role, glyph: str | None) -> str:
    if role.paragraph:
        return f'<div class="ldesc">{hc.h(role.paragraph)}</div>'
    lines = "".join(f"<div>{hc.h(glyph)} {hc.h(b)}</div>" for b in role.bullets)
    return f'<div class="ldesc">{lines}</div>'


def build_html(view: View) -> str:
    st = view.style
    v = st.variant
    c = view.contact

    side = ['<div class="sblock"><h3>Contact</h3>']
    if c.phone:
        side.append(f'<div class="ci">{hc.h(c.phone)} (Mobile)</div>')
    side.append(f'<div class="ci">{hc.h(c.email)}</div>')
    if c.linkedin:
        side.append(f'<div class="ci">{hc.h(c.linkedin)} (LinkedIn)</div>')
    if c.website:
        side.append(f'<div class="ci">{hc.h(c.website)} ({v["website_label"]})</div>')
    if c.github:
        side.append(f'<div class="ci">{hc.h(c.github)} ({v["github_label"]})</div>')
    side.append("</div>")
    if view.skills and view.skills.items():
        side.append('<div class="sblock"><h3>Top Skills</h3>' +
                    "".join(f'<div class="si">{hc.h(s)}</div>' for s in view.skills.items()) + "</div>")
    if view.languages:
        side.append('<div class="sblock"><h3>Languages</h3>' +
                    "".join(f'<div class="si">{hc.h(x.display)}</div>' for x in view.languages) + "</div>")
    if view.certs:
        side.append('<div class="sblock"><h3>Certifications</h3>' +
                    "".join(f'<div class="si">{hc.h(x.display)}</div>' for x in view.certs) + "</div>")
    if view.awards:
        side.append('<div class="sblock"><h3>Honors-Awards</h3>' +
                    "".join(f'<div class="si">{hc.h(a)}</div>' for a in view.awards) + "</div>")

    main = [f'<h1>{hc.h(c.name)}</h1>', f'<div class="headline">{hc.h(c.headline)}</div>']
    if c.location:
        main.append(f'<div class="loc">{hc.h(c.location)}</div>')
    if view.summary:
        main.append(f'<h2>Summary</h2><div class="summary">{hc.h(view.summary)}</div>')
    if view.jobs:
        main.append("<h2>Experience</h2>")
        for job in view.jobs:
            block = [f'<div class="lcompany">{hc.h(job.company)}</div>']
            if job.total_duration:
                block.append(f'<div class="ltotal">{hc.h(job.total_duration)}</div>')
            for role in job.roles:
                block.append(f'<div class="ltitle">{hc.h(role.title)}</div>')
                block.append(f'<div class="ldates">{hc.h(role.dates)} ({hc.h(role.duration)})</div>')
                if role.location:
                    block.append(f'<div class="lloc">{hc.h(role.location)}</div>')
                block.append(_desc(role, st.bullet))
            main.append(f'<div class="lexp">{"".join(block)}</div>')
    if view.education:
        main.append("<h2>Education</h2>")
        for e in view.education:
            main.append(f'<div class="ledu"><div class="linst">{hc.h(e.institution)}</div>'
                        f'<div class="ldeg">{hc.h(e.degree_line)}&nbsp;·&nbsp;{hc.h(e.dates)}</div></div>')

    css = """
@page { size: Letter; margin: 0.55in 0 0.6in 0;
  @bottom-center { content: "Page " counter(page) " of " counter(pages); font: 8.5pt Arial, Helvetica, sans-serif; color: #8a8a8a; } }
body { font-family: Arial, "Helvetica Neue", Helvetica, sans-serif; font-size: 10pt; color: #181818; line-height: 1.3; }
.wrap { display: grid; grid-template-columns: 2.35in 1fr; }
.side { background: #eff2f5; padding: 0.15in 0.25in 0.3in 0.45in; color: #2b2b2b; }
.main { padding: 0.1in 0.55in 0 0.35in; }
.sblock { margin-bottom: 18px; }
.sblock h3 { font-size: 12.5pt; font-weight: 400; color: #000; margin: 0 0 6px; }
.ci, .si { font-size: 9.5pt; margin-bottom: 5px; overflow-wrap: anywhere; color: #3d3d3d; }
h1 { font-size: 25pt; font-weight: 400; margin: 0 0 4px; color: #000; line-height: 1.15; }
.headline { font-size: 11.5pt; color: #181818; margin-bottom: 4px; }
.loc { font-size: 10pt; color: #6f6f6f; margin-bottom: 14px; }
h2 { font-size: 15pt; font-weight: 400; color: #000; margin: 18px 0 8px; }
.summary { font-size: 10pt; }
.lexp { margin-bottom: 14px; }
.lcompany { font-size: 12pt; color: #000; }
.ltotal { font-size: 10pt; color: #6f6f6f; margin-bottom: 4px; }
.ltitle { font-size: 11pt; font-weight: 700; margin-top: 4px; }
.ldates, .lloc { font-size: 10pt; color: #6f6f6f; }
.ldesc { margin: 4px 0 6px; font-size: 10pt; }
.ledu { margin-bottom: 10px; break-inside: avoid; }
.linst { font-size: 12pt; color: #000; }
.ldeg { font-size: 10pt; color: #3d3d3d; }
"""
    body = (f'<div class="wrap"><aside class="side">{"".join(side)}</aside>'
            f'<main class="main">{"".join(main)}</main></div>')
    return hc.document("Profile", css, body)


def render(view: View, out: Path) -> None:
    html_to_pdf(build_html(view), out)
