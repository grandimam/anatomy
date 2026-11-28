"""Modern HTML resume: full-width colored header band with name and contact,
right-aligned dates via flexbox; some documents use a two-column body."""

from __future__ import annotations

import random
from pathlib import Path

from ..model import Person, Style, View
from . import html_common as hc
from .base import contact_items, html_to_pdf, section_order

NAME = "html_modern"
FORMAT = "pdf"

BANDS = ["#1f3a5f", "#0f766e", "#334155", "#7c2d12", "#4c1d95", "#1e40af", "#111827", "#065f46", "#9d174d",
         "#0e7490"]


def configure(st: Style, person: Person, rng: random.Random) -> None:
    band = rng.choice(BANDS)
    st.accent = band
    two = rng.random() < 0.45
    st.two_column = two
    if st.skills_mode == "grid" and rng.random() < 0.5:
        st.skills_mode = "chips"
    st.variant.update(
        contact_order=rng.randrange(4), order=rng.choice([0, 1]),
        band=band, contact_layout=rng.choice(["inline", "inline", "grid"]),
        header_align=rng.choice(["left", "left", "center"]),
        heading_style=rng.choice(["accent", "bar", "underline"]),
        date_style=rng.choice(["accent", "muted", "pill"]),
        skill_sep=rng.choice([", ", " · ", " • "]),
        edu_layout=rng.choice(["inst_first", "degree_first"]),
    )


def _section(view: View, key: str, side: bool = False) -> str:
    st = view.style
    title = f"<h2>{hc.h(view.heading(key))}</h2>"
    if key == "summary":
        body = f'<p class="summary">{hc.h(view.summary)}</p>'
    elif key == "experience":
        body = "".join(hc.job_html(j, st.entry_layout) for j in view.jobs)
    elif key == "education":
        if side:
            body = "".join(hc.edu_html(e, compact=True, gpa_inline=False) for e in view.education)
        else:
            body = "".join(hc.edu_html(e, st.variant["edu_layout"], st.gpa_inline) for e in view.education)
    elif key == "skills":
        mode = "list" if (side and view.skills.mode == "grid") else None
        body = hc.skills_html(view, mode=mode)
    elif key == "projects":
        body = "".join(hc.project_html(p) for p in view.projects)
    elif key == "certifications":
        body = hc.items_html([c.display for c in view.certs], inline=False)
    elif key == "languages":
        body = hc.items_html([x.display for x in view.languages], inline=st.lang_inline and not side,
                             sep=st.variant["skill_sep"])
    elif key == "awards":
        body = hc.items_html(view.awards, inline=False)
    else:
        body = hc.items_html(view.interests, inline=True)
    return f'<section class="sec sec-{key}">{title}{body}</section>'


def build_html(view: View) -> str:
    st = view.style
    v = st.variant
    c = view.contact
    band = v["band"]
    items = contact_items(view)
    if v["contact_layout"] == "grid":
        contact = '<div class="cgrid">' + "".join(f"<div>{hc.h(t)}</div>" for _, t in items) + "</div>"
    else:
        sep = f'<span class="sep">{hc.h(st.contact_sep)}</span>'
        contact = f'<div class="cline">{sep.join(hc.h(t) for _, t in items)}</div>'
    header = f'<header class="band"><h1>{hc.h(c.name)}</h1>'
    if c.headline:
        header += f'<div class="headline">{hc.h(c.headline)}</div>'
    header += contact + "</header>"

    keys = section_order(view)
    if st.two_column:
        side_keys = [k for k in keys if k in ("skills", "education", "certifications", "languages", "interests")]
        main_keys = [k for k in keys if k not in side_keys]
        body = (f'<div class="cols"><div class="mainc">{"".join(_section(view, k) for k in main_keys)}</div>'
                f'<div class="sidec">{"".join(_section(view, k, side=True) for k in side_keys)}</div></div>')
    else:
        body = "".join(_section(view, k) for k in keys)

    hs = v["heading_style"]
    tt = "uppercase" if st.heading_upper else "none"
    if hs == "accent":
        h2 = f"h2 {{ color: {band}; font-size: 1.12em; text-transform: {tt}; letter-spacing: .05em; margin: 14px 0 6px; }}"
    elif hs == "bar":
        h2 = (f"h2 {{ font-size: 1.08em; text-transform: {tt}; margin: 14px 0 6px; padding-left: 8px; "
              f"border-left: 4px solid {band}; }}")
    else:
        h2 = (f"h2 {{ font-size: 1.08em; text-transform: {tt}; letter-spacing: .04em; margin: 14px 0 6px; "
              f"border-bottom: 2px solid {band}; padding-bottom: 2px; color: #222; }}")
    ds = v["date_style"]
    date_css = {"accent": f"color: {band}; font-weight: 600;", "muted": "color: #666;",
                "pill": f"background: {band}14; color: {band}; padding: 0 6px; border-radius: 8px;"}[ds]
    css = f"""
@page {{ size: {'Letter' if st.page == 'letter' else 'A4'}; margin: 0.5in 0 0.5in 0; }}
@page :first {{ margin-top: 0; }}
body {{ font-family: {st.font}; font-size: {st.base_size}pt; line-height: 1.34; }}
.band {{ background: {band}; color: #fff; padding: 0.42in 0.6in 0.3in; text-align: {v['header_align']}; }}
.band h1 {{ margin: 0; font-size: 2.4em; letter-spacing: .02em; line-height: 1.1; }}
.band .headline {{ font-size: 1.15em; opacity: .92; margin-top: 4px; }}
.band .cline {{ margin-top: 8px; font-size: .95em; opacity: .95; }}
.band .sep {{ opacity: .7; }}
.band .cgrid {{ margin-top: 8px; display: grid; grid-template-columns: repeat(2, auto); justify-content: {'center' if v['header_align'] == 'center' else 'start'}; column-gap: 28px; row-gap: 2px; font-size: .95em; }}
.content {{ padding: 0.12in 0.6in 0; }}
.cols {{ display: grid; grid-template-columns: 63% 1fr; column-gap: 0.3in; }}
.sidec {{ border-left: 1px solid #e5e7eb; padding-left: 0.22in; }}
{h2}
.job, .edu, .proj {{ margin-bottom: 8px; }}
.row .r {{ {date_css} font-size: .94em; }}
.row.r2 .r {{ background: none; font-weight: 400; color: #666; padding: 0; }}
.subrole {{ margin-top: 4px; }}
ul.bul {{ padding-left: 1.2em; margin: 3px 0 0; }}
ul.bul li {{ margin: 1px 0; }}
{hc.glyph_css(st.bullet)}
p.desc {{ margin-top: 3px; }}
.detail {{ color: #444; font-size: .95em; }}
.skcat {{ margin: 2px 0; }}
.sidec .skcat strong {{ display: block; }}
ul.skills.grid {{ display: grid; grid-template-columns: repeat(3, 1fr); padding-left: 1.1em; }}
ul.skills.list, ul.plain {{ padding-left: 1.1em; }}
.skills.chips {{ display: flex; flex-wrap: wrap; gap: 4px; }}
.chip {{ background: {band}12; border: 1px solid {band}40; color: #222; border-radius: 10px; padding: 1px 8px; font-size: .92em; }}
.edu.compact {{ margin-bottom: 8px; }}
.edu.compact .dates, .edu.compact .gpa {{ color: #666; font-size: .93em; }}
"""
    return hc.document(f"{c.name} | Resume", css, f'{header}<div class="content">{body}</div>')


def render(view: View, out: Path) -> None:
    html_to_pdf(build_html(view), out)
