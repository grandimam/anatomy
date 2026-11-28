"""DOCX extraction (python-docx/lxml, MIT).

Walks the document XML in reading order, including header parts, layout
tables and text boxes, which python-docx's high-level API skips. Each visual
line becomes a :class:`Line` carrying run-level typography (bold, italic,
size, colour). Tab stops and single-line table rows become explicit segments,
mirroring the left/right segments that PDF geometry gives us.
"""

from __future__ import annotations

import re
from io import BytesIO
from pathlib import Path

import docx
from docx.oxml.ns import qn

from anatomy.extract.document import Document, Line, Link, Word

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
_HYPERLINK_FIELD = re.compile(r'HYPERLINK\s+"([^"]+)"')


class _Ctx:
    def __init__(self, document):
        self.doc = document
        self.lines: list[Line] = []
        self.links: list[Link] = []
        self.y = 0.0
        self.region = 0
        self.default_size = 11.0
        try:
            size = document.styles["Normal"].font.size
            if size:
                self.default_size = size.pt
        except KeyError:
            pass
        self.style_cache: dict[str, tuple] = {}


def read_docx(source: str | Path | bytes) -> Document:
    stream = BytesIO(source) if isinstance(source, (bytes, bytearray)) else source
    d = docx.Document(stream)
    ctx = _Ctx(d)
    seen_parts = set()
    for section in d.sections:
        for part in (section.header, section.first_page_header):
            try:
                el = part._element
            except Exception:  # pragma: no cover
                continue
            if id(part.part) in seen_parts or part.is_linked_to_previous and seen_parts:
                continue
            seen_parts.add(id(part.part))
            _walk_container(ctx, el, part.part)
            ctx.region += 1
    _walk_container(ctx, d.element.body, d.part)
    for section in d.sections[:1]:
        try:
            _walk_container(ctx, section.footer._element, section.footer.part)
        except Exception:  # pragma: no cover
            pass
    return Document(kind="docx", lines=ctx.lines, links=ctx.links, pages=1)


def _walk_container(ctx: _Ctx, element, part) -> None:
    for child in element.iterchildren():
        tag = child.tag
        if tag == qn("w:p"):
            _paragraph(ctx, child, part)
        elif tag == qn("w:tbl"):
            _table(ctx, child, part)
        elif tag == qn("w:sdt"):
            content = child.find(qn("w:sdtContent"))
            if content is not None:
                _walk_container(ctx, content, part)


def _table(ctx: _Ctx, tbl, part) -> None:
    rows = tbl.findall(qn("w:tr"))
    for tr in rows:
        cells = tr.findall(qn("w:tc"))
        simple = all(
            len(tc.findall(qn("w:p"))) <= 1 and tc.find(qn("w:tbl")) is None for tc in cells
        )
        if simple and len(cells) > 1:
            # One visual line split across cells: keep it as one line with segments.
            parts = [_paragraph_runs(ctx, tc.find(qn("w:p")), part) if tc.find(qn("w:p")) is not None else [] for tc in cells]
            runs = []
            segments = []
            for prs in parts:
                text = "".join(t for t, _ in prs).strip()
                if text:
                    segments.append(text)
                    runs.extend(prs)
                    runs.append((" ", runs[-1][1] if runs else _plain(ctx)))
            if segments:
                _emit(ctx, runs, segments=segments, style=None)
            continue
        for tc in cells:
            ctx.region += 1
            _walk_container(ctx, tc, part)
        ctx.region += 1


def _paragraph(ctx: _Ctx, p, part) -> None:
    runs = _paragraph_runs(ctx, p, part)
    style = _paragraph_style_name(ctx, p)
    is_list = p.find(qn("w:pPr") + "/" + qn("w:numPr")) is not None or (style and "list" in style.lower())
    # Split on hard line breaks into separate visual lines.
    current: list[tuple[str, tuple]] = []
    lines: list[list[tuple[str, tuple]]] = []
    for text, fmt in runs:
        pieces = text.split("\n")
        for k, piece in enumerate(pieces):
            if k > 0:
                lines.append(current)
                current = []
            if piece:
                current.append((piece, fmt))
    lines.append(current)
    for k, line_runs in enumerate(lines):
        text = "".join(t for t, _ in line_runs)
        if not text.strip():
            continue
        if is_list and k == 0 and not re.match(r"^\s*[•\-–*▪●◦]", text):
            line_runs = [("• ", line_runs[0][1])] + line_runs
        segments = None
        if "\t" in text:
            segments = [s.strip() for s in re.split(r"\t+", text) if s.strip()]
            if len(segments) <= 1:
                segments = None
        _emit(ctx, line_runs, segments=segments, style=style)
    # Text boxes anchored in this paragraph.
    for txbx in p.iter(qn("w:txbxContent")):
        if _under_fallback(txbx):
            continue
        ctx.region += 1
        _walk_container(ctx, txbx, part)
        ctx.region += 1


def _under_fallback(el) -> bool:
    parent = el.getparent()
    while parent is not None:
        if parent.tag == _MC_FALLBACK:
            return True
        parent = parent.getparent()
    return False


def _paragraph_runs(ctx: _Ctx, p, part) -> list[tuple[str, tuple]]:
    out: list[tuple[str, tuple]] = []
    pstyle = _paragraph_style(ctx, p)
    for el in p.iterchildren():
        if el.tag == qn("w:r"):
            out.extend(_run(ctx, el, pstyle))
        elif el.tag == qn("w:hyperlink"):
            rid = el.get(qn("r:id"))
            if rid and rid in part.rels:
                target = part.rels[rid].target_ref
                if target:
                    ctx.links.append(Link(uri=target, page=0))
            for r in el.iter(qn("w:r")):
                out.extend(_run(ctx, r, pstyle))
        elif el.tag in (qn("w:ins"), qn("w:smartTag"), qn("w:fldSimple")):
            instr = el.get(qn("w:instr")) or ""
            m = _HYPERLINK_FIELD.search(instr)
            if m:
                ctx.links.append(Link(uri=m.group(1), page=0))
            for r in el.iter(qn("w:r")):
                out.extend(_run(ctx, r, pstyle))
    return out


def _run(ctx: _Ctx, r, pstyle) -> list[tuple[str, tuple]]:
    if _under_txbx(r):
        return []
    rpr = r.find(qn("w:rPr"))
    bold, italic, size, color, caps = pstyle
    if rpr is not None:
        bold = _onoff(rpr.find(qn("w:b")), bold)
        italic = _onoff(rpr.find(qn("w:i")), italic)
        caps = _onoff(rpr.find(qn("w:caps")), caps) or _onoff(rpr.find(qn("w:smallCaps")), False)
        sz = rpr.find(qn("w:sz"))
        if sz is not None and sz.get(qn("w:val")):
            try:
                size = int(sz.get(qn("w:val"))) / 2
            except ValueError:
                pass
        col = rpr.find(qn("w:color"))
        if col is not None:
            color = _hex(col.get(qn("w:val")))
        if rpr.find(qn("w:vanish")) is not None and _onoff(rpr.find(qn("w:vanish")), False):
            return []  # hidden text
        rstyle = rpr.find(qn("w:rStyle"))
        if rstyle is not None:
            sb, si, _ssz, _sc, _scaps = _style_props(ctx, rstyle.get(qn("w:val")))
            bold = bold if rpr.find(qn("w:b")) is not None else (sb if sb is not None else bold)
            italic = italic if rpr.find(qn("w:i")) is not None else (si if si is not None else italic)
    parts: list[str] = []
    for el in r.iterchildren():
        tag = el.tag
        if tag == qn("w:t"):
            parts.append(el.text or "")
        elif tag == qn("w:tab") or tag == qn("w:ptab"):
            parts.append("\t")
        elif tag in (qn("w:br"), qn("w:cr")):
            parts.append("\n")
        elif tag == qn("w:noBreakHyphen"):
            parts.append("-")
        elif tag == qn("w:instrText"):
            m = _HYPERLINK_FIELD.search(el.text or "")
            if m:
                ctx.links.append(Link(uri=m.group(1), page=0))
    text = "".join(parts)
    if caps:
        text = text.upper()
    return [(text, (bold, italic, size, color, caps))] if text else []


def _under_txbx(el) -> bool:
    parent = el.getparent()
    while parent is not None:
        if parent.tag == qn("w:txbxContent"):
            return True
        if parent.tag == qn("w:p"):
            # stop at the first paragraph; if that paragraph is inside a text box
            # the run belongs to the text box's own walk
            return False
        parent = parent.getparent()
    return False


def _emit(ctx: _Ctx, runs: list[tuple[str, tuple]], segments: list[str] | None, style: str | None) -> None:
    words: list[Word] = []
    x = 0.0
    lead = 0
    full = "".join(t for t, _ in runs)
    lead = len(full) - len(full.lstrip(" \t"))
    x = 6.0 * lead
    size_max = ctx.default_size
    for text, (bold, italic, size, color, caps) in runs:
        size = size or ctx.default_size
        size_max = max(size_max, size)
        for token in re.split(r"(\s+)", text):
            if not token:
                continue
            if token.isspace():
                x += 0.3 * size * len(token.replace("\t", "    "))
                continue
            w = 0.5 * size * len(token)
            words.append(
                Word(
                    text=token,
                    x0=x,
                    y0=ctx.y,
                    x1=x + w,
                    y1=ctx.y + size,
                    size=size,
                    bold=bool(bold),
                    italic=bool(italic),
                    color=color,
                    page=0,
                )
            )
            x += w
    if not words:
        return
    line = Line(
        words=words,
        page=0,
        region=ctx.region,
        region_x0=0.0,
        region_x1=max(450.0, x),
        explicit_segments=segments,
        style_hint="heading" if style and re.match(r"(heading|title)", style, re.IGNORECASE) else None,
    )
    line.gap_before = 4.0
    ctx.y += size_max * 1.25
    ctx.lines.append(line)


# ------------------------------------------------------------------ style resolution


def _paragraph_style_name(ctx: _Ctx, p) -> str | None:
    ppr = p.find(qn("w:pPr"))
    if ppr is None:
        return None
    ps = ppr.find(qn("w:pStyle"))
    if ps is None:
        return None
    sid = ps.get(qn("w:val"))
    try:
        style = ctx.doc.styles.get_by_id(sid, 1)  # WD_STYLE_TYPE.PARAGRAPH
        return style.name if style is not None else sid
    except Exception:
        return sid


def _paragraph_style(ctx: _Ctx, p) -> tuple:
    ppr = p.find(qn("w:pPr"))
    sid = None
    if ppr is not None:
        ps = ppr.find(qn("w:pStyle"))
        if ps is not None:
            sid = ps.get(qn("w:val"))
    bold, italic, size, color, caps = _style_props(ctx, sid)
    # Paragraph-mark run properties often carry the formatting of the whole line.
    return (bool(bold), bool(italic), size or ctx.default_size, color, bool(caps))


def _style_props(ctx: _Ctx, sid: str | None) -> tuple:
    key = sid or "__default__"
    if key in ctx.style_cache:
        return ctx.style_cache[key]
    bold = italic = caps = None
    size = None
    color = None
    style = None
    try:
        style = ctx.doc.styles.get_by_id(sid) if sid else ctx.doc.styles.default(1)
    except Exception:
        style = None
    depth = 0
    while style is not None and depth < 10:
        font = style.font
        if bold is None and font.bold is not None:
            bold = font.bold
        if italic is None and font.italic is not None:
            italic = font.italic
        if caps is None and font.all_caps is not None:
            caps = font.all_caps
        if size is None and font.size is not None:
            size = font.size.pt
        if color is None and font.color is not None and font.color.type is not None:
            try:
                rgb = font.color.rgb
                if rgb is not None:
                    color = (rgb[0], rgb[1], rgb[2])
            except Exception:
                pass
        style = style.base_style
        depth += 1
    result = (bold, italic, size, color, caps)
    ctx.style_cache[key] = result
    return result


def _onoff(el, default):
    if el is None:
        return default
    val = el.get(qn("w:val"))
    return val not in ("0", "false", "off", "none")


def _hex(val: str | None):
    if not val or val == "auto" or len(val) != 6:
        return None
    try:
        return (int(val[0:2], 16), int(val[2:4], 16), int(val[4:6], 16))
    except ValueError:
        return None


def _plain(ctx: _Ctx) -> tuple:
    return (False, False, ctx.default_size, None, False)
