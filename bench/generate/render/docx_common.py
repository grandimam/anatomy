"""python-docx helpers shared by the DOCX templates."""

from __future__ import annotations

import datetime as dt
import io
import math
import zipfile

from docx import Document
from docx.enum.text import WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from ..model import View
from .base import Seg


def new_document(view: View, margins_in: float, font: str, size: float):
    doc = Document()
    sec = doc.sections[0]
    if view.style.page == "a4":
        sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    else:
        sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    for side in ("left_margin", "right_margin"):
        setattr(sec, side, Inches(margins_in))
    sec.top_margin = sec.bottom_margin = Inches(max(0.5, margins_in - 0.1))
    normal = doc.styles["Normal"]
    normal.font.name = font
    normal.font.size = Pt(size)
    rpr = normal.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), font)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.space_before = Pt(0)
    # deterministic, realistic metadata
    cp = doc.core_properties
    who = view.contact.name if view.style.variant.get("author_is_name") else "Microsoft Office User"
    cp.author = who
    cp.last_modified_by = who
    cp.title = ""
    cp.comments = ""
    cp.revision = 3
    cp.created = dt.datetime(2026, 9, 14, 10, 0, 0)
    cp.modified = dt.datetime(2026, 11, 2, 18, 30, 0)
    return doc


def content_width(doc) -> float:
    sec = doc.sections[0]
    return (sec.page_width - sec.left_margin - sec.right_margin) / 914400  # EMU -> inches


def hex_color(s: str) -> RGBColor:
    s = s.lstrip("#")
    return RGBColor(int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))


def add_run(par, text: str, bold=False, italic=False, size: float | None = None, color: str | None = None,
            caps=False, small_caps=False):
    r = par.add_run(text)
    r.bold = bold or None
    r.italic = italic or None
    if size:
        r.font.size = Pt(size)
    if color:
        r.font.color.rgb = hex_color(color)
    if caps:
        r.font.all_caps = True
    if small_caps:
        r.font.small_caps = True
    return r


def add_segs(par, segs: list[Seg], size: float | None = None):
    for text, fmt in segs:
        add_run(par, text, bold="b" in fmt, italic="i" in fmt, size=size)


def right_tab(par, pos_in: float):
    par.paragraph_format.tab_stops.add_tab_stop(Inches(pos_in), WD_TAB_ALIGNMENT.RIGHT)


def bottom_border(par, color: str = "444444", size: int = 6):
    ppr = par._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), str(size))
    bottom.set(qn("w:space"), "1")
    bottom.set(qn("w:color"), color.lstrip("#"))
    bdr.append(bottom)
    ppr.append(bdr)


def shade_cell(cell, fill: str):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill.lstrip("#"))
    tcpr.append(shd)


def cell_margins(cell, top=80, bottom=80, left=140, right=140):
    tcpr = cell._tc.get_or_add_tcPr()
    mar = OxmlElement("w:tcMar")
    for k, v in (("top", top), ("bottom", bottom), ("start", left), ("end", right), ("left", left), ("right", right)):
        el = OxmlElement(f"w:{k}")
        el.set(qn("w:w"), str(v))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcpr.append(mar)


def no_borders(table):
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblpr.append(borders)


def fixed_layout(table):
    tblpr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblpr.append(layout)


def spacing(par, before: float = 0, after: float = 0, line: float | None = None):
    pf = par.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if line:
        pf.line_spacing = line


def bullet_par(container, text: str, glyph: str | None, size: float | None = None, indent: float = 0.22):
    """A bullet paragraph. glyph "auto" uses Word's List Bullet numbering (glyph not in text)."""
    if glyph == "auto":
        par = container.add_paragraph(style="List Bullet")
        add_run(par, text, size=size)
    else:
        par = container.add_paragraph()
        pf = par.paragraph_format
        pf.left_indent = Inches(indent)
        pf.first_line_indent = Inches(-indent + 0.04)
        pf.tab_stops.add_tab_stop(Inches(indent))
        add_run(par, f"{glyph}\t{text}", size=size)
    spacing(par, 0, 1)
    return par


def estimate_lines(view: View, chars_per_line: int) -> int:
    lines = 6
    if view.summary:
        lines += 2 + math.ceil(len(view.summary) / chars_per_line)
    for j in view.jobs:
        lines += 1 + (1 if len(j.roles) > 1 else 0)
        for r in j.roles:
            lines += 2
            texts = [r.paragraph] if r.paragraph else r.bullets
            lines += sum(math.ceil(len(t) / (chars_per_line - 4)) for t in texts)
    lines += 2 + 3 * len(view.education) + sum(len(e.details) for e in view.education)
    if view.skills:
        lines += 2 + max(len(view.skills.groups), math.ceil(len(", ".join(view.skills.items())) / chars_per_line))
    lines += (2 + 2 * len(view.projects)) if view.projects else 0
    lines += (2 + len(view.certs)) if view.certs else 0
    lines += 3 if view.languages else 0
    lines += (2 + len(view.awards)) if view.awards else 0
    lines += 3 if view.interests else 0
    return lines


def save_deterministic(doc, out) -> None:
    """Save with fixed zip timestamps so the same seed yields byte-identical .docx files."""
    buf = io.BytesIO()
    doc.save(buf)
    src = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            zi = zipfile.ZipInfo(info.filename, date_time=(2026, 11, 2, 18, 30, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = info.external_attr
            dst.writestr(zi, src.read(info.filename))
