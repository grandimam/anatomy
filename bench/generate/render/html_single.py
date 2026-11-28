"""Single-column HTML/CSS resume rendered to PDF with headless Chrome."""

from __future__ import annotations

import random
from pathlib import Path

from ..model import Person, Style, View
from . import html_common as hc
from .base import contact_items, html_to_pdf, section_order

NAME = "html_single"
FORMAT = "pdf"


def configure(st: Style, person: Person, rng: random.Random) -> None:
    st.variant.update(
        contact_order=rng.randrange(4), order=rng.choice([0, 0, 1, 2]),
        skill_sep=rng.choice([", ", ", ", " · ", " | "]),
        edu_layout=rng.choice(["inst_first", "degree_first"]),
        header_align=rng.choice(["center", "left", "left"]),
        heading_style=rng.choice(["rule", "rule", "bar", "plain_caps"]),
        margin=rng.choice(["0.55in 0.65in", "0.6in 0.75in", "0.5in 0.6in", "16mm 18mm"]),
    )


def _section(view: View, key: str) -> str:
    st = view.style
    title = f'<h2>{hc.h(view.heading(key))}</h2>'
    if key == "summary":
        body = f'<p class="summary">{hc.h(view.summary)}</p>'
    elif key == "experience":
        body = "".join(hc.job_html(j, st.entry_layout) for j in view.jobs)
    elif key == "education":
        body = "".join(hc.edu_html(e, st.variant["edu_layout"], st.gpa_inline) for e in view.education)
    elif key == "skills":
        body = hc.skills_html(view)
    elif key == "projects":
        body = "".join(hc.project_html(p) for p in view.projects)
    elif key == "certifications":
        body = hc.items_html([c.display for c in view.certs], inline=False)
    elif key == "languages":
        body = hc.items_html([x.display for x in view.languages], inline=st.lang_inline,
                             sep=st.variant.get("skill_sep", ", "))
    elif key == "awards":
        body = hc.items_html(view.awards, inline=False)
    else:
        body = hc.items_html(view.interests, inline=True)
    return f'<section class="sec sec-{key}">{title}{body}</section>'


def build_html(view: View) -> str:
    st = view.style
    v = st.variant
    c = view.contact
    align = v["header_align"]
    accent = st.accent
    hs = v["heading_style"]
    if hs == "rule":
        h2 = f"h2 {{ font-size: 1.02em; text-transform: {'uppercase' if st.heading_upper else 'none'}; " \
             f"letter-spacing: .08em; color: {accent}; border-bottom: 1px solid {accent}; padding-bottom: 2px; margin: 12px 0 6px; }}"
    elif hs == "bar":
        h2 = f"h2 {{ font-size: 1.05em; text-transform: {'uppercase' if st.heading_upper else 'none'}; " \
             f"background: {accent}1a; padding: 2px 6px; margin: 12px 0 6px; border-left: 3px solid {accent}; }}"
    else:
        h2 = "h2 { font-size: 1.0em; text-transform: uppercase; letter-spacing: .14em; margin: 13px 0 5px; " \
             "font-weight: 700; } h2::after { content: ''; display: block; border-bottom: .6px solid #999; margin-top: 2px; }"
    css = f"""
{hc.page_css(st.page, v['margin'])}
body {{ font-family: {st.font}; font-size: {st.base_size}pt; line-height: 1.32; }}
header {{ text-align: {align}; margin-bottom: 4px; }}
header h1 {{ font-size: 2.15em; margin: 0; letter-spacing: .01em; font-weight: 700;
  {'text-transform: uppercase; letter-spacing: .05em;' if v.get('name_caps') else ''} }}
header .headline {{ font-size: 1.08em; color: #444; margin-top: 2px; }}
header .contact {{ margin-top: 4px; font-size: .93em; color: #333; }}
header .contact .sep {{ color: #888; }}
{h2}
.job, .edu, .proj {{ margin-bottom: 7px; }}
.head .r1 .l {{ font-size: 1.02em; }}
.subrole {{ margin-top: 3px; }}
ul.bul {{ padding-left: 1.25em; margin: 2px 0 0; }}
ul.bul li {{ margin: 1px 0; }}
{hc.glyph_css(st.bullet)}
p.desc {{ margin-top: 2px; }}
.detail {{ font-size: .95em; color: #333; }}
.skcat {{ margin: 1px 0; }}
ul.skills.grid {{ display: grid; grid-template-columns: repeat(3, 1fr); padding-left: 1.1em; column-gap: 18px; }}
ul.plain {{ padding-left: 1.1em; }}
"""
    contact = [hc.h(t) for _, t in contact_items(view)]
    sep = f'<span class="sep">{hc.h(st.contact_sep)}</span>'
    head = f"<header><h1>{hc.h(c.name)}</h1>"
    if c.headline:
        head += f'<div class="headline">{hc.h(c.headline)}</div>'
    head += f'<div class="contact">{sep.join(contact)}</div></header>'
    body = head + "".join(_section(view, k) for k in section_order(view))
    return hc.document(f"{c.name} - Resume", css, body)


def render(view: View, out: Path) -> None:
    view.style.variant.setdefault("name_caps", False)
    html_to_pdf(build_html(view), out)
