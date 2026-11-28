"""Word resume laid out with a two-column table: a shaded sidebar cell
(contact, skills, education, languages, certifications) and a main cell."""

from __future__ import annotations

import math
import random
from pathlib import Path

from docx.shared import Inches

from ..model import Person, Style, View
from . import docx_common as dc
from .base import contact_items, group_header, group_role_row, single_rows
from ..vocab.sections import DOCX_FONTS

NAME = "docx_table"
FORMAT = "docx"

SIDEBAR_FILLS = ["F2F4F7", "EAF1F8", "F4EFE9", "EEF4EF", "F3F0F7", "E8E8E8"]


def configure(st: Style, person: Person, rng: random.Random) -> None:
    if st.bullet is not None and rng.random() < 0.35:
        st.bullet = "auto"
    if st.skills_mode == "grid":
        st.skills_mode = "list"
    st.variant.update(
        contact_order=rng.randrange(4), font=rng.choice(DOCX_FONTS), size=rng.choice([9.5, 10, 10.5]),
        margins=rng.choice([0.5, 0.6, 0.7]), fill=rng.choice(SIDEBAR_FILLS),
        side_width=rng.choice([2.2, 2.4, 2.6]), name_in_table=rng.random() < 0.4,
        author_is_name=rng.random() < 0.5, contact_labels=rng.random() < 0.5,
    )


def _h(cell, text: str, st: Style, size: float, first: bool = False):
    p = cell.add_paragraph() if not (first and cell.paragraphs and not cell.paragraphs[0].text) else cell.paragraphs[0]
    dc.add_run(p, text.upper() if st.heading_upper else text, bold=True, size=size + 1.5, color=st.accent)
    dc.spacing(p, 0 if first else 10, 3)
    dc.bottom_border(p, st.accent.lstrip("#"), 4)
    return p


def _line(cell, text: str, size: float, bold=False, italic=False, color=None, after=1):
    p = cell.add_paragraph()
    dc.add_run(p, text, bold=bold, italic=italic, size=size, color=color)
    dc.spacing(p, 0, after)
    return p


def _row(cell, row, width: float, size: float, before: float = 0):
    p = cell.add_paragraph()
    dc.right_tab(p, width)
    left, right = row
    dc.add_segs(p, left, size=size)
    if right:
        p.add_run("\t")
        dc.add_segs(p, right, size=size)
    dc.spacing(p, before, 0)
    return p


def build(view: View):
    st = view.style
    v = st.variant
    size = v["size"]
    doc = dc.new_document(view, v["margins"], v["font"], size)
    width = dc.content_width(doc)
    side_w = v["side_width"]
    main_w = width - side_w
    c = view.contact

    if not v["name_in_table"]:
        p = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
        dc.add_run(p, c.name, bold=True, size=size + 13, color=st.accent)
        dc.spacing(p, 0, 0)
        if c.headline:
            p2 = doc.add_paragraph()
            dc.add_run(p2, c.headline, size=size + 2, color="#555555")
            dc.spacing(p2, 0, 6)

    table = doc.add_table(rows=1, cols=2)
    dc.no_borders(table)
    dc.fixed_layout(table)
    table.autofit = False
    left_side = st.sidebar_side == "left"
    side = table.cell(0, 0 if left_side else 1)
    main = table.cell(0, 1 if left_side else 0)
    side.width, main.width = Inches(side_w), Inches(main_w)
    for col, w in zip(table.columns, (side_w, main_w) if left_side else (main_w, side_w)):
        col.width = Inches(w)
    dc.shade_cell(side, v["fill"])
    dc.cell_margins(side, 120, 120, 160, 160)
    dc.cell_margins(main, 60, 60, 220 if left_side else 60, 60 if left_side else 220)

    # ---------------- sidebar
    first = True
    if v["name_in_table"]:
        p = side.paragraphs[0]
        dc.add_run(p, c.name, bold=True, size=size + 7, color=st.accent)
        dc.spacing(p, 0, 2)
        if c.headline:
            _line(side, c.headline, size, color="#555555", after=6)
        first = False
    _h(side, "Contact", st, size, first=first)
    for kind, text in contact_items(view, labels=False):
        if v["contact_labels"]:
            lab = {"phone": "Phone", "email": "Email", "location": "Location", "linkedin": "LinkedIn",
                   "github": "GitHub", "website": "Website"}[kind]
            _line(side, lab, size - 1.5, bold=True, color="#666666", after=0)
        _line(side, text, size - 0.5, after=3)
    if view.skills and view.skills.items():
        _h(side, view.headings["skills"], st, size)
        sk = view.skills
        if sk.mode == "categorized":
            for lab, items in sk.groups:
                _line(side, lab, size - 0.5, bold=True, after=0)
                _line(side, ", ".join(items), size - 0.5, after=4)
        elif sk.mode == "list":
            for s in sk.items():
                dc.bullet_par(side, s, "•", size=size - 0.5, indent=0.15)
        else:
            _line(side, ", ".join(sk.items()), size - 0.5)
    if view.education:
        _h(side, view.headings["education"], st, size)
        for e in view.education:
            _line(side, e.degree_line, size - 0.5, bold=True, after=0)
            _line(side, e.institution, size - 0.5, after=0)
            if e.dates:
                _line(side, e.dates, size - 1, color="#555555", after=0)
            if e.gpa_text:
                _line(side, e.gpa_text, size - 1, color="#555555", after=0)
            for d in e.details:
                _line(side, d, size - 1, color="#555555", after=0)
            dc.spacing(side.paragraphs[-1], 0, 6)
    if view.languages:
        _h(side, view.headings["languages"], st, size)
        for x in view.languages:
            _line(side, x.display, size - 0.5)
    if view.certs:
        _h(side, view.headings["certifications"], st, size)
        for x in view.certs:
            _line(side, x.display, size - 0.5, after=3)
    if view.interests:
        _h(side, view.headings["interests"], st, size)
        _line(side, ", ".join(view.interests), size - 0.5)

    # ---------------- main
    mfirst = True
    inner = main_w - 0.35
    if view.summary:
        _h(main, view.headings["summary"], st, size, first=True)
        _line(main, view.summary, size, after=2)
        mfirst = False
    if view.jobs:
        _h(main, view.headings["experience"], st, size, first=mfirst)
        mfirst = False
        for job in view.jobs:
            if len(job.roles) == 1:
                rows = single_rows(job, job.roles[0], st.entry_layout)
                for i, row in enumerate(rows):
                    _row(main, row, inner, size + (0.5 if i == 0 else 0), before=5 if i == 0 else 0)
                roles = [(job.roles[0], False)]
            else:
                _row(main, group_header(job), inner, size + 0.5, before=5)
                roles = [(r, True) for r in job.roles]
            for role, grouped in roles:
                if grouped:
                    _row(main, group_role_row(role), inner, size, before=2)
                if role.paragraph:
                    _line(main, role.paragraph, size, after=3)
                else:
                    for b in role.bullets:
                        dc.bullet_par(main, b, st.bullet, size=size, indent=0.2)
    if view.projects:
        _h(main, view.headings["projects"], st, size, first=mfirst)
        for pr in view.projects:
            left = [(pr.name, "b")] + ([(" — ", ""), (pr.tech, "i")] if pr.tech else [])
            _row(main, (left, [(pr.dates, "")] if pr.dates else None), inner, size, before=4)
            for b in pr.bullets:
                dc.bullet_par(main, b, st.bullet if st.bullet else "•", size=size, indent=0.2)
    if view.awards:
        _h(main, view.headings["awards"], st, size)
        for a in view.awards:
            dc.bullet_par(main, a, st.bullet if st.bullet else "•", size=size, indent=0.2)
    return doc


def render(view: View, out: Path) -> None:
    dc.save_deterministic(build(view), out)


def estimate_pages(view: View) -> int:
    size = view.style.variant["size"]
    main_w = 8.5 - 2 * view.style.variant["margins"] - view.style.variant["side_width"]
    cpl = int(main_w * 72 / (size * 0.5))
    lines_per_page = int((11 - 2 * view.style.variant["margins"]) * 72 / (size * 1.25))
    lines = dc.estimate_lines(view, cpl)
    # sidebar content does not add height to the main column
    lines -= 3 * len(view.education) + (len(view.certs) if view.certs else 0)
    return max(1, math.ceil(lines / lines_per_page))
