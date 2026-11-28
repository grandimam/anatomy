"""HTML fragments shared by the Chrome-rendered templates."""

from __future__ import annotations

from html import escape

from ..model import View, VEdu, VJob, VProject
from .base import Row, Seg, group_header, group_role_row, single_rows

BASE_CSS = """
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { -webkit-print-color-adjust: exact; print-color-adjust: exact; color: #1d1d1f; }
p { margin: 0; }
ul { margin: 0; }
.row { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; }
.row .r { text-align: right; white-space: nowrap; flex-shrink: 0; }
.entry { break-inside: avoid; }
"""


def h(s: str | None) -> str:
    return escape(s or "", quote=True)


def segs_html(segs: list[Seg]) -> str:
    out = []
    for text, fmt in segs:
        t = h(text)
        if "i" in fmt:
            t = f"<em>{t}</em>"
        if "b" in fmt:
            t = f"<strong>{t}</strong>"
        out.append(t)
    return "".join(out)


def row_html(row: Row, cls: str = "") -> str:
    left, right = row
    r = f'<div class="r">{segs_html(right)}</div>' if right else ""
    return f'<div class="row {cls}"><div class="l">{segs_html(left)}</div>{r}</div>'


def glyph_css(glyph: str | None) -> str:
    if glyph is None:
        return ""
    g = glyph.replace('"', '\\"')
    return f'ul.bul {{ list-style-type: "{g}  "; }}'


def desc_html(role) -> str:
    if role.paragraph:
        return f'<p class="desc">{h(role.paragraph)}</p>'
    if not role.bullets:
        return ""
    items = "".join(f"<li>{h(b)}</li>" for b in role.bullets)
    return f'<ul class="bul">{items}</ul>'


def job_html(job: VJob, layout: str) -> str:
    parts = []
    if len(job.roles) == 1:
        role = job.roles[0]
        rows = single_rows(job, role, layout)
        head = "".join(row_html(r, "r1" if i == 0 else "r2") for i, r in enumerate(rows))
        parts.append(f'<div class="entry job"><div class="head">{head}</div>{desc_html(role)}</div>')
    else:
        parts.append(f'<div class="entry job group"><div class="head">{row_html(group_header(job), "r1")}</div>')
        for role in job.roles:
            parts.append(f'<div class="subrole">{row_html(group_role_row(role), "r2")}{desc_html(role)}</div>')
        parts.append("</div>")
    return "".join(parts)


def edu_html(e: VEdu, layout: str = "inst_first", gpa_inline: bool = True, compact: bool = False) -> str:
    deg = h(e.degree_line)
    if e.gpa_text and gpa_inline:
        deg += f'<span class="gpa"> | {h(e.gpa_text)}</span>'
    if compact:
        lines = [f'<div class="deg"><strong>{deg}</strong></div>', f'<div class="inst">{h(e.institution)}</div>']
        if e.dates:
            lines.append(f'<div class="dates">{h(e.dates)}</div>')
        if e.gpa_text and not gpa_inline:
            lines.append(f'<div class="gpa">{h(e.gpa_text)}</div>')
        for d in e.details:
            lines.append(f'<div class="detail">{h(d)}</div>')
        return f'<div class="entry edu compact">{"".join(lines)}</div>'
    if layout == "inst_first":
        r1 = f'<div class="row r1"><div class="l"><strong>{h(e.institution)}</strong></div>' \
             f'<div class="r">{h(e.location) if e.location else h(e.dates)}</div></div>'
        r2 = f'<div class="row r2"><div class="l"><em>{deg}</em></div>' \
             f'<div class="r"><em>{h(e.dates) if e.location else ""}</em></div></div>'
    else:
        r1 = f'<div class="row r1"><div class="l"><strong>{deg}</strong></div><div class="r">{h(e.dates)}</div></div>'
        loc = f'<div class="r"><em>{h(e.location)}</em></div>' if e.location else ""
        r2 = f'<div class="row r2"><div class="l"><em>{h(e.institution)}</em></div>{loc}</div>'
    extra = ""
    if e.gpa_text and not gpa_inline:
        extra += f'<div class="detail">{h(e.gpa_text)}</div>'
    for d in e.details:
        extra += f'<div class="detail">{h(d)}</div>'
    return f'<div class="entry edu">{r1}{r2}{extra}</div>'


def skills_html(view: View, mode: str | None = None, sep: str | None = None) -> str:
    sk = view.skills
    if not sk:
        return ""
    mode = mode or sk.mode
    sep = sep or view.style.variant.get("skill_sep", ", ")
    if sk.mode == "categorized":
        lines = "".join(f'<p class="skcat"><strong>{h(lab)}:</strong> {h(sep.join(items))}</p>'
                        for lab, items in sk.groups)
        return f'<div class="skills cat">{lines}</div>'
    items = sk.items()
    if mode == "grid":
        lis = "".join(f"<li>{h(s)}</li>" for s in items)
        return f'<ul class="skills grid">{lis}</ul>'
    if mode == "list":
        lis = "".join(f"<li>{h(s)}</li>" for s in items)
        return f'<ul class="skills list">{lis}</ul>'
    if mode == "chips":
        return '<div class="skills chips">' + "".join(f'<span class="chip">{h(s)}</span>' for s in items) + "</div>"
    return f'<p class="skills comma">{h(sep.join(items))}</p>'


def project_html(p: VProject, sep: str = " | ") -> str:
    left = f"<strong>{h(p.name)}</strong>"
    if p.tech:
        left += f"{h(sep)}<em>{h(p.tech)}</em>"
    right = f'<div class="r">{h(p.dates)}</div>' if p.dates else ""
    items = "".join(f"<li>{h(b)}</li>" for b in p.bullets)
    return f'<div class="entry proj"><div class="row r1"><div class="l">{left}</div>{right}</div>' \
           f'<ul class="bul">{items}</ul></div>'


def items_html(items: list[str], inline: bool, sep: str = ", ", cls: str = "") -> str:
    if inline:
        return f'<p class="{cls}">{h(sep.join(items))}</p>'
    return f'<ul class="plain {cls}">' + "".join(f"<li>{h(x)}</li>" for x in items) + "</ul>"


def page_css(size: str, margin: str) -> str:
    return f"@page {{ size: {'Letter' if size == 'letter' else 'A4'}; margin: {margin}; }}"


def document(title: str, css: str, body: str) -> str:
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{h(title)}</title>'
            f"<style>{BASE_CSS}{css}</style></head><body>{body}</body></html>")
