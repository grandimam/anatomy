"""Two-column HTML resume (CSS grid). The sidebar (left or right) holds contact,
skills, education and languages; the main column holds summary and experience."""

from __future__ import annotations

import random
from pathlib import Path

from ..model import Person, Style, View
from . import html_common as hc
from .base import contact_items, html_to_pdf

NAME = "html_sidebar"
FORMAT = "pdf"

SIDEBAR_BG = ["#f1f4f8", "#eef2f0", "#f5f1ec", "#1f2a37", "#23395d", "#2f3e46", "#f3f0f7"]


def configure(st: Style, person: Person, rng: random.Random) -> None:
    bg = rng.choice(SIDEBAR_BG)
    dark = bg in ("#1f2a37", "#23395d", "#2f3e46")
    if st.skills_mode == "grid":
        st.skills_mode = rng.choice(["list", "chips"])
    st.variant.update(
        contact_order=rng.randrange(4), sidebar_bg=bg, dark=dark,
        name_in_sidebar=rng.random() < 0.35, monogram=rng.random() < 0.2,
        side_width=rng.choice(["32%", "34%", "36%", "2.5in"]),
        contact_style=rng.choice(["lines", "labeled"]),
        certs_in_sidebar=rng.random() < 0.6,
        contact_heading=rng.choice(["Contact", "Contact", "Details", "Contact Info", "Personal Details"]),
        skill_sep=", ",
    )


def _side_block(title: str, body: str) -> str:
    return f'<div class="sblock"><h3>{hc.h(title)}</h3>{body}</div>'


def build_html(view: View) -> str:
    st = view.style
    v = st.variant
    c = view.contact
    dark = v["dark"]
    fg_side = "#f4f6f8" if dark else "#222"
    muted_side = "#c9d1d9" if dark else "#555"
    accent = st.accent if not dark else "#ffffff"

    # ---------------- sidebar
    side = []
    if v["name_in_sidebar"]:
        mono = ""
        if v["monogram"]:
            initials = "".join(p[0] for p in c.name.split()[:1] + c.name.split()[-1:])
            mono = f'<div class="mono">{hc.h(initials)}</div>'
        side.append(f'{mono}<h1 class="sname">{hc.h(c.name)}</h1>')
        if c.headline:
            side.append(f'<div class="shead">{hc.h(c.headline)}</div>')
    labels = v["contact_style"] == "labeled"
    lines = []
    for kind, text in contact_items(view, labels=False):
        if labels:
            lab = {"phone": "Phone", "email": "Email", "location": "Address", "linkedin": "LinkedIn",
                   "github": "GitHub", "website": "Website"}[kind]
            lines.append(f'<div class="citem"><div class="clab">{lab}</div><div>{hc.h(text)}</div></div>')
        else:
            lines.append(f'<div class="citem">{hc.h(text)}</div>')
    side.append(_side_block(v["contact_heading"], "".join(lines)))
    if view.skills and view.skills.items():
        side.append(_side_block(view.heading("skills"), hc.skills_html(view)))
    if view.education:
        edu = "".join(hc.edu_html(e, compact=True, gpa_inline=False) for e in view.education)
        side.append(_side_block(view.heading("education"), edu))
    if view.languages:
        side.append(_side_block(view.heading("languages"),
                                hc.items_html([x.display for x in view.languages], inline=False)))
    if view.certs and v["certs_in_sidebar"]:
        side.append(_side_block(view.heading("certifications"),
                                hc.items_html([x.display for x in view.certs], inline=False)))
    if view.interests:
        side.append(_side_block(view.heading("interests"), hc.items_html(view.interests, inline=False)))

    # ---------------- main
    main = []
    if not v["name_in_sidebar"]:
        main.append(f'<header><h1>{hc.h(c.name)}</h1>')
        if c.headline:
            main.append(f'<div class="headline">{hc.h(c.headline)}</div>')
        main.append("</header>")
    if view.summary:
        main.append(f'<section><h2>{hc.h(view.heading("summary"))}</h2><p class="summary">{hc.h(view.summary)}</p></section>')
    if view.jobs:
        jobs = "".join(hc.job_html(j, st.entry_layout) for j in view.jobs)
        main.append(f'<section><h2>{hc.h(view.heading("experience"))}</h2>{jobs}</section>')
    if view.projects:
        pr = "".join(hc.project_html(p, sep=" — ") for p in view.projects)
        main.append(f'<section><h2>{hc.h(view.heading("projects"))}</h2>{pr}</section>')
    if view.certs and not v["certs_in_sidebar"]:
        main.append(f'<section><h2>{hc.h(view.heading("certifications"))}</h2>'
                    f'{hc.items_html([x.display for x in view.certs], inline=False)}</section>')
    if view.awards:
        main.append(f'<section><h2>{hc.h(view.heading("awards"))}</h2>{hc.items_html(view.awards, inline=False)}</section>')

    side_html = f'<aside class="side">{"".join(side)}</aside>'
    main_html = f'<main class="main">{"".join(main)}</main>'
    left_side = st.sidebar_side == "left"
    cols = f"{v['side_width']} 1fr" if left_side else f"1fr {v['side_width']}"
    grid = side_html + main_html if left_side else main_html + side_html
    tt = "uppercase" if st.heading_upper else "none"
    css = f"""
@page {{ size: {'Letter' if st.page == 'letter' else 'A4'}; margin: 0.45in 0; }}
@page :first {{ margin-top: 0; }}
body {{ font-family: {st.font}; font-size: {st.base_size - 0.5}pt; line-height: 1.33; }}
.grid {{ display: grid; grid-template-columns: {cols}; min-height: 100vh; }}
.side {{ background: {v['sidebar_bg']}; color: {fg_side}; padding: 0.5in 0.28in 0.3in; }}
.main {{ padding: 0.5in 0.45in 0.3in; }}
header h1 {{ font-size: 2.3em; margin: 0; color: {st.accent}; line-height: 1.1; }}
header .headline {{ font-size: 1.15em; color: #555; margin: 3px 0 4px; }}
.sname {{ font-size: 1.75em; margin: 0 0 4px; line-height: 1.15; color: {accent}; }}
.shead {{ color: {muted_side}; margin-bottom: 10px; }}
.mono {{ width: 64px; height: 64px; border-radius: 50%; background: {st.accent}; color: #fff; font-size: 24px;
  display: flex; align-items: center; justify-content: center; margin-bottom: 12px; font-weight: 700; }}
.sblock {{ margin-bottom: 14px; break-inside: avoid; }}
.sblock h3 {{ font-size: .95em; text-transform: uppercase; letter-spacing: .12em; margin: 0 0 6px;
  color: {accent}; border-bottom: 1px solid {'#ffffff55' if dark else '#00000022'}; padding-bottom: 3px; }}
.citem {{ margin-bottom: 4px; overflow-wrap: anywhere; }}
.clab {{ font-size: .8em; text-transform: uppercase; letter-spacing: .06em; color: {muted_side}; }}
.side ul {{ padding-left: 1.05em; }}
.side ul.skills.list li, .side ul.plain li {{ margin-bottom: 2px; }}
.skills.chips {{ display: flex; flex-wrap: wrap; gap: 4px; }}
.chip {{ border: 1px solid {'#ffffff66' if dark else '#00000033'}; border-radius: 3px; padding: 1px 6px; font-size: .92em; }}
.skcat {{ margin-bottom: 5px; }}
.skcat strong {{ display: block; }}
.edu.compact {{ margin-bottom: 8px; }}
.edu.compact .inst {{ color: {fg_side}; }}
.edu.compact .dates, .edu.compact .gpa, .edu.compact .detail {{ color: {muted_side}; font-size: .93em; }}
.main h2 {{ font-size: 1.12em; text-transform: {tt}; letter-spacing: .06em; color: {st.accent}; margin: 16px 0 7px;
  border-bottom: 2px solid {st.accent}33; padding-bottom: 2px; }}
.main section:first-of-type h2 {{ margin-top: 10px; }}
.job, .proj {{ margin-bottom: 9px; }}
.row .r {{ color: #555; font-size: .95em; }}
.subrole {{ margin-top: 4px; }}
ul.bul {{ padding-left: 1.2em; margin: 3px 0 0; }}
ul.bul li {{ margin: 1px 0; }}
{hc.glyph_css(st.bullet)}
p.desc {{ margin-top: 3px; }}
"""
    return hc.document(f"{c.name} CV", css, f'<div class="grid">{grid}</div>')


def render(view: View, out: Path) -> None:
    html_to_pdf(build_html(view), out)
