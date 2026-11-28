"""Classic Word resume built with python-docx: styled heading paragraphs and
right-aligned dates via tab stops."""

from __future__ import annotations

import math
import random
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from ..model import Person, Style, View, VJob
from . import docx_common as dc
from .base import contact_items, group_header, group_role_row, section_order, single_rows
from ..vocab.sections import DOCX_FONTS

NAME = "docx_classic"
FORMAT = "docx"


def configure(st: Style, person: Person, rng: random.Random) -> None:
    if st.bullet is not None and rng.random() < 0.4:
        st.bullet = "auto"  # Word's own bullet list (glyph lives in numbering, not in the text)
    st.variant.update(
        contact_order=rng.randrange(4), order=rng.choice([0, 0, 1, 2]),
        font=rng.choice(DOCX_FONTS), size=rng.choice([10, 10.5, 11, 11]),
        margins=rng.choice([0.6, 0.75, 0.8, 1.0]),
        name_align=rng.choice(["center", "center", "left"]),
        heading_kind=rng.choice(["border", "border", "builtin", "shaded_caps"]),
        skill_sep=rng.choice([", ", ", ", " • ", " | "]),
        author_is_name=rng.random() < 0.5,
        contact_lines=rng.choice([1, 1, 2]),
    )


def _heading(doc, view: View, key: str):
    st = view.style
    v = st.variant
    text = view.heading(key)
    if v["heading_kind"] == "builtin":
        par = doc.add_heading(text, level=1)
        for r in par.runs:
            r.font.size = Pt(v["size"] + 2.5)
            r.font.color.rgb = dc.hex_color(st.accent)
            r.font.name = v["font"]
        dc.spacing(par, 10, 3)
        return
    par = doc.add_paragraph()
    dc.add_run(par, text, bold=True, size=v["size"] + 1.5, color=st.accent if v["heading_kind"] == "border" else None,
               caps=v["heading_kind"] == "shaded_caps")
    if v["heading_kind"] == "border":
        dc.bottom_border(par, st.accent.lstrip("#"))
    else:
        dc.bottom_border(par, "999999", 4)
    dc.spacing(par, 10, 4)


def _row(doc, row, width: float, size: float, after: float = 0):
    par = doc.add_paragraph()
    dc.right_tab(par, width)
    left, right = row
    dc.add_segs(par, left, size=size)
    if right:
        par.add_run("\t")
        dc.add_segs(par, right, size=size)
    dc.spacing(par, 0, after)
    return par


def _desc(doc, role, glyph, size):
    if role.paragraph:
        par = doc.add_paragraph()
        dc.add_run(par, role.paragraph, size=size)
        dc.spacing(par, 1, 4)
        return
    for b in role.bullets:
        dc.bullet_par(doc, b, glyph, size=size)
    if role.bullets:
        dc.spacing(doc.paragraphs[-1], 0, 5)


def _job(doc, job: VJob, layout: str, width: float, st: Style):
    size = st.variant["size"]
    if len(job.roles) == 1:
        role = job.roles[0]
        rows = single_rows(job, role, layout)
        for i, row in enumerate(rows):
            par = _row(doc, row, width, size + (0.5 if i == 0 else 0))
            if i == 0:
                dc.spacing(par, 4, 0)
        _desc(doc, role, st.bullet, size)
    else:
        par = _row(doc, group_header(job), width, size + 0.5)
        dc.spacing(par, 4, 0)
        for role in job.roles:
            _row(doc, group_role_row(role), width, size)
            _desc(doc, role, st.bullet, size)


def build(view: View):
    st = view.style
    v = st.variant
    size = v["size"]
    doc = dc.new_document(view, v["margins"], v["font"], size)
    width = dc.content_width(doc)
    c = view.contact

    par = doc.add_paragraph()
    dc.add_run(par, c.name, bold=True, size=size + 12)
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER if v["name_align"] == "center" else WD_ALIGN_PARAGRAPH.LEFT
    dc.spacing(par, 0, 2)
    if c.headline:
        p2 = doc.add_paragraph()
        dc.add_run(p2, c.headline, size=size + 1.5, color="#444444")
        p2.alignment = par.alignment
    items = [t for _, t in contact_items(view)]
    groups = [items] if v["contact_lines"] == 1 or len(items) < 4 else [items[:3], items[3:]]
    for g in groups:
        pc = doc.add_paragraph()
        dc.add_run(pc, st.contact_sep.join(g), size=size - 0.5)
        pc.alignment = par.alignment
    dc.spacing(doc.paragraphs[-1], 0, 4)

    for key in section_order(view):
        _heading(doc, view, key)
        if key == "summary":
            p = doc.add_paragraph()
            dc.add_run(p, view.summary, size=size)
        elif key == "experience":
            for job in view.jobs:
                _job(doc, job, st.entry_layout, width, st)
        elif key == "education":
            for e in view.education:
                deg = e.degree_line + (f", {e.gpa_text}" if (e.gpa_text and st.gpa_inline) else "")
                p = _row(doc, ([(e.institution, "b")], [(e.dates or "", "")]), width, size + 0.5)
                dc.spacing(p, 3, 0)
                _row(doc, ([(deg, "i")], [(e.location, "i")] if e.location else None), width, size)
                extra = ([e.gpa_text] if (e.gpa_text and not st.gpa_inline) else []) + e.details
                for d in extra:
                    p = doc.add_paragraph()
                    dc.add_run(p, d, size=size - 0.5)
        elif key == "skills":
            sk = view.skills
            sep = v["skill_sep"]
            if sk.mode == "categorized":
                for lab, items_ in sk.groups:
                    p = doc.add_paragraph()
                    dc.add_run(p, f"{lab}: ", bold=True, size=size)
                    dc.add_run(p, sep.join(items_), size=size)
                    dc.spacing(p, 0, 1)
            elif sk.mode == "grid":
                items_ = sk.items()
                ncol = 3
                nrow = math.ceil(len(items_) / ncol)
                t = doc.add_table(rows=nrow, cols=ncol)
                for i, s in enumerate(items_):
                    cell = t.cell(i % nrow, i // nrow)
                    cell.paragraphs[0].text = ""
                    dc.add_run(cell.paragraphs[0], f"• {s}", size=size)
            else:
                p = doc.add_paragraph()
                dc.add_run(p, sep.join(sk.items()), size=size)
        elif key == "projects":
            for pr in view.projects:
                left = [(pr.name, "b")] + ([(" | ", ""), (pr.tech, "i")] if pr.tech else [])
                p = _row(doc, (left, [(pr.dates, "")] if pr.dates else None), width, size)
                dc.spacing(p, 3, 0)
                for b in pr.bullets:
                    dc.bullet_par(doc, b, st.bullet if st.bullet else "•", size=size)
        elif key == "certifications":
            for cert in view.certs:
                dc.bullet_par(doc, cert.display, st.bullet if st.bullet else "•", size=size)
        elif key == "languages":
            if st.lang_inline:
                p = doc.add_paragraph()
                dc.add_run(p, v["skill_sep"].join(x.display for x in view.languages), size=size)
            else:
                for x in view.languages:
                    dc.bullet_par(doc, x.display, st.bullet if st.bullet else "•", size=size)
        elif key == "awards":
            for a in view.awards:
                dc.bullet_par(doc, a, st.bullet if st.bullet else "•", size=size)
        else:
            p = doc.add_paragraph()
            dc.add_run(p, ", ".join(view.interests), size=size)
    return doc


def render(view: View, out: Path) -> None:
    dc.save_deterministic(build(view), out)


def estimate_pages(view: View) -> int:
    size = view.style.variant["size"]
    margins = view.style.variant["margins"]
    cpl = int((8.5 - 2 * margins) * 72 / (size * 0.5))
    lines_per_page = int((11 - 2 * margins) * 72 / (size * 1.25))
    return max(1, math.ceil(dc.estimate_lines(view, cpl) / lines_per_page))
