"""PDF extraction on top of PDFium (pypdfium2, Apache-2.0/BSD).

We read individual characters with their geometry and font information and
build words ourselves, which keeps us independent of PDFium's own reading-order
heuristics. Alongside text we collect link annotations (hidden LinkedIn/GitHub
URLs), horizontal rules (section dividers) and filled shapes (to tell white text
on a coloured header from white text hidden on a white page).
"""

from __future__ import annotations

import ctypes
import re
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as c

from anatomy.extract.document import Link, Word

_WS = {" ", "\t", "\r", "\n", "\xa0", " ", " ", " ", "\u200b", "﻿"}

_BOLD_NAME = re.compile(
    r"bold|black|heavy|semibold|demi|extrabold|ultrabold|-bd\b|_bd\b|"
    r"^(?:[A-Z]{6}\+)?(?:CMBX|CMB\d|SFBX|SFB\d|LMRomanDemi|CMSSBX)",
    re.IGNORECASE,
)
_ITALIC_NAME = re.compile(
    r"italic|oblique|-it\b|^(?:[A-Z]{6}\+)?(?:CMTI|CMSL|SFTI|SFSL|CMSSI)", re.IGNORECASE
)
_SMALLCAPS_NAME = re.compile(r"smallcaps|small ?caps|^(?:[A-Z]{6}\+)?(?:CMCSC|SFCC|LMRomanCaps)|SC\d*$")

# LaTeX T1 (Cork) encoding positions 0x00-0x1F. Type 3 bitmap fonts produced
# by TeX installs without cm-super carry no Unicode map, so PDFium hands us the
# raw code; these are the glyphs that matter for text (dashes, quotes, ligatures).
_T1_CONTROL = {
    0x0D: "‚", 0x0E: "‹", 0x0F: "›", 0x10: "“", 0x11: "”", 0x12: "„", 0x13: "«", 0x14: "»",
    0x15: "–", 0x16: "—", 0x17: "", 0x19: "ı", 0x1B: "ff", 0x1C: "fi", 0x1D: "fl", 0x1E: "ffi",
    0x1F: "ffl",
}
_LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl", "\ufb05": "st", "\ufb06": "st"}

_FLAG_ITALIC = 1 << 6
_FLAG_SMALLCAP = 1 << 17
_FLAG_FORCEBOLD = 1 << 18


@dataclass
class Rule:
    x0: float
    x1: float
    y: float


@dataclass
class RawPage:
    index: int
    width: float
    height: float
    words: list[Word] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    links: list[Link] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    ocr: bool = False


@dataclass
class _FontInfo:
    bold: bool
    italic: bool
    smallcaps: bool
    color: tuple[int, int, int] | None
    alpha: int
    invisible: bool


def read_pdf(source: str | Path | bytes, password: str | None = None, ocr: str = "auto") -> list[RawPage]:
    """Read every page. ``ocr``: "auto" (OCR pages without a text layer when
    tesseract is installed), "never", or "always"."""
    from anatomy.extract import ocr as _ocr

    pdf = pdfium.PdfDocument(source, password=password)
    try:
        pages = []
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                raw = _read_page(pdf, page, index)
                chars = sum(len(w.text) for w in raw.words)
                if ocr != "never" and (ocr == "always" or chars < 40) and _ocr.available():
                    words = _ocr.ocr_page(page, index)
                    if words:
                        raw.words = words
                        raw.ocr = True
                pages.append(raw)
            finally:
                page.close()
        return pages
    finally:
        pdf.close()


def _read_page(pdf: pdfium.PdfDocument, page: pdfium.PdfPage, index: int) -> RawPage:
    width, height = page.get_size()
    left_off, bottom_off = 0.0, 0.0
    try:
        box = page.get_cropbox()
        left_off, bottom_off = box[0], box[1]
    except Exception:  # pragma: no cover - defensive
        pass
    raw = RawPage(index=index, width=width, height=height)
    backgrounds, bullets = _read_shapes(page, raw, height, left_off, bottom_off)
    _read_links(pdf, page, raw, height, left_off, bottom_off)

    textpage = page.get_textpage()
    try:
        _read_words(textpage, raw, height, left_off, bottom_off, backgrounds)
    finally:
        textpage.close()
    if bullets:
        raw.words.extend(_bullet_words(bullets, raw))
    return raw


def _bullet_words(boxes, raw: RawPage) -> list[Word]:
    """Browsers draw list markers as tiny vector shapes, not text. Turn a small
    square-ish shape that sits just left of a text line into a bullet glyph."""
    out = []
    for x0, y0, x1, y1 in boxes:
        cy = (y0 + y1) / 2
        for w in raw.words:
            if w.y0 - 1 <= cy <= w.y1 + 1 and 0 < w.x0 - x1 < 4 * max(w.size, 4):
                out.append(Word(text="•", x0=x0, y0=w.y0, x1=x1, y1=w.y1, size=w.size, page=raw.index))
                break
    return out


def _read_words(textpage, raw: RawPage, height: float, lx: float, by: float, backgrounds) -> None:
    tp = textpage.raw
    n = c.FPDFText_CountChars(tp)
    rect = c.FS_RECTF()
    fonts: dict[int, _FontInfo] = {}
    name_buf = ctypes.create_string_buffer(256)
    flags = ctypes.c_int()
    cr, cg, cb, ca = (ctypes.c_uint() for _ in range(4))

    chars: list[tuple] = []  # pending chars of the current word
    words: list[Word] = []
    hidden_words: list[str] = []

    def flush():
        if not chars:
            return
        text = "".join(ch[0] for ch in chars)
        x0 = min(ch[1] for ch in chars)
        x1 = max(ch[3] for ch in chars)
        y0 = min(ch[2] for ch in chars)
        y1 = max(ch[4] for ch in chars)
        sizes = sorted(ch[5] for ch in chars)
        info: _FontInfo = max(
            (ch[6] for ch in chars), key=lambda f: sum(1 for x in chars if x[6] is f)
        )
        word = Word(
            text=text,
            x0=x0,
            y0=y0,
            x1=x1,
            y1=y1,
            size=sizes[len(sizes) // 2],
            bold=info.bold,
            italic=info.italic,
            smallcaps=info.smallcaps,
            color=info.color,
            page=raw.index,
        )
        if _is_hidden(word, info, backgrounds):
            hidden_words.append(text)
        else:
            words.append(word)
        chars.clear()

    for i in range(n):
        cp = c.FPDFText_GetUnicode(tp, i)
        if cp == 0:
            continue
        try:
            ch = chr(cp)
        except ValueError:
            continue
        if cp < 0x20 and cp not in (9, 10, 13):
            ch = _T1_CONTROL.get(cp, "") if c.FPDFText_HasUnicodeMapError(tp, i) else ""
            if not ch:
                continue
        elif ch in _LIGATURES:
            ch = _LIGATURES[ch]
        if ch in _WS or (c.FPDFText_IsGenerated(tp, i) == 1 and not ch.isalnum()):
            flush()
            continue
        if ch in ("\x02", "\ufffe"):
            # PDFium marks a hyphen at a line end as a soft hyphen; in resumes
            # it's nearly always a real one ("jenna-" + "stewart" in a URL).
            ch = "-"
        angle = c.FPDFText_GetCharAngle(tp, i)
        if 0.2 < angle < 6.08:  # skip rotated text (vertical sidebars, watermarks)
            flush()
            continue
        if not c.FPDFText_GetLooseCharBox(tp, i, ctypes.byref(rect)):
            continue
        x0 = rect.left - lx
        x1 = rect.right - lx
        y0 = height - (rect.top - by)
        y1 = height - (rect.bottom - by)
        if y0 > y1:
            y0, y1 = y1, y0
        size = c.FPDFText_GetFontSize(tp, i) or (y1 - y0)
        obj = c.FPDFText_GetTextObject(tp, i)
        key = ctypes.cast(obj, ctypes.c_void_p).value or 0
        info = fonts.get(key)
        if info is None:
            info = _font_info(tp, i, obj, name_buf, flags, (cr, cg, cb, ca))
            fonts[key] = info
        if chars:
            prev = chars[-1]
            psize = max(1.0, min(prev[5], size))
            gap = x0 - prev[3]
            new_line = abs(((y0 + y1) / 2) - ((prev[2] + prev[4]) / 2)) > 0.45 * psize
            backwards = x0 < prev[1] - 0.3 * psize
            if new_line or backwards or gap > 0.28 * psize:
                flush()
        chars.append((ch, x0, y0, x1, y1, size, info))
    flush()

    raw.words = _dedupe_overprint(words)
    if hidden_words:
        raw.hidden = hidden_words


def _font_info(tp, i, obj, buf, flags, color_ptrs) -> _FontInfo:
    c.FPDFText_GetFontInfo(tp, i, buf, len(buf), ctypes.byref(flags))
    name = buf.value.decode("utf-8", "replace")
    weight = c.FPDFText_GetFontWeight(tp, i)
    fl = flags.value
    # PDFium's weight is estimated from stems and is unreliable (Helvetica-Bold
    # reports ~380, Helvetica-Oblique ~610), so prefer the font name and use
    # the weight only for opaque subset names like "F1" or "TT3".
    family = re.sub(r"^[A-Z]{6}\+", "", name)
    opaque = len(re.sub(r"[^A-Za-z]", "", family)) <= 3
    bold = bool(_BOLD_NAME.search(name)) or bool(fl & _FLAG_FORCEBOLD) or (opaque and weight >= 700)
    italic = bool(fl & _FLAG_ITALIC) or bool(_ITALIC_NAME.search(name))
    smallcaps = bool(fl & _FLAG_SMALLCAP) or bool(_SMALLCAPS_NAME.search(name))
    cr, cg, cb, ca = color_ptrs
    color = None
    alpha = 255
    if c.FPDFText_GetFillColor(tp, i, ctypes.byref(cr), ctypes.byref(cg), ctypes.byref(cb), ctypes.byref(ca)):
        color = (cr.value, cg.value, cb.value)
        alpha = ca.value
    invisible = False
    if obj and hasattr(c, "FPDFTextObj_GetTextRenderMode"):
        mode = c.FPDFTextObj_GetTextRenderMode(obj)
        invisible = mode == getattr(c, "FPDF_TEXTRENDERMODE_INVISIBLE", 3)
    return _FontInfo(bold, italic, smallcaps, color, alpha, invisible)


def _is_hidden(word: Word, info: _FontInfo, backgrounds) -> bool:
    """Text a human reader can't see: invisible render mode, transparent,
    microscopic, or white text that isn't sitting on a coloured shape/image."""
    if info.invisible or info.alpha == 0 or word.size < 1.5:
        return True
    if info.color and min(info.color) >= 245:
        cx, cy = (word.x0 + word.x1) / 2, word.yc
        for x0, y0, x1, y1 in backgrounds:
            if x0 - 1 <= cx <= x1 + 1 and y0 - 1 <= cy <= y1 + 1:
                return False
        return True
    return False


def _read_shapes(page, raw: RawPage, height: float, lx: float, by: float):
    """Collect horizontal rules and coloured backgrounds from page objects."""
    backgrounds = []
    bullets = []
    l, b, r, t = (ctypes.c_float() for _ in range(4))
    cr, cg, cb, ca = (ctypes.c_uint() for _ in range(4))
    fillmode = ctypes.c_int()
    stroke = ctypes.c_int()
    count = c.FPDFPage_CountObjects(page.raw)
    for j in range(count):
        obj = c.FPDFPage_GetObject(page.raw, j)
        kind = c.FPDFPageObj_GetType(obj)
        if kind not in (c.FPDF_PAGEOBJ_PATH, c.FPDF_PAGEOBJ_IMAGE):
            continue
        if not c.FPDFPageObj_GetBounds(obj, ctypes.byref(l), ctypes.byref(b), ctypes.byref(r), ctypes.byref(t)):
            continue
        x0, x1 = l.value - lx, r.value - lx
        y0, y1 = height - (t.value - by), height - (b.value - by)
        w, h = x1 - x0, y1 - y0
        if kind == c.FPDF_PAGEOBJ_IMAGE:
            if w > 20 and h > 10:
                backgrounds.append((x0, y0, x1, y1))
            continue
        if 1.5 <= w <= 7 and 1.5 <= h <= 7 and abs(w - h) <= 1.5:
            bullets.append((x0, y0, x1, y1))
            continue
        if h <= 3.0 and w >= 40:
            raw.rules.append(Rule(x0=x0, x1=x1, y=(y0 + y1) / 2))
            continue
        filled = c.FPDFPath_GetDrawMode(obj, ctypes.byref(fillmode), ctypes.byref(stroke)) and fillmode.value != 0
        if filled and w > 20 and h > 8:
            if c.FPDFPageObj_GetFillColor(obj, ctypes.byref(cr), ctypes.byref(cg), ctypes.byref(cb), ctypes.byref(ca)):
                if ca.value > 0 and min(cr.value, cg.value, cb.value) < 235:
                    backgrounds.append((x0, y0, x1, y1))
    return backgrounds, bullets


def _read_links(pdf, page, raw: RawPage, height: float, lx: float, by: float) -> None:
    pos = ctypes.c_int(0)
    link = c.FPDF_LINK()
    rect = c.FS_RECTF()
    while c.FPDFLink_Enumerate(page.raw, ctypes.byref(pos), ctypes.byref(link)):
        action = c.FPDFLink_GetAction(link)
        if not action or c.FPDFAction_GetType(action) != c.PDFACTION_URI:
            continue
        size = c.FPDFAction_GetURIPath(pdf.raw, action, None, 0)
        if size <= 1:
            continue
        buf = ctypes.create_string_buffer(size)
        c.FPDFAction_GetURIPath(pdf.raw, action, buf, size)
        uri = buf.value.decode("utf-8", "replace").strip()
        bbox = None
        if c.FPDFLink_GetAnnotRect(link, ctypes.byref(rect)):
            bbox = (rect.left - lx, height - (rect.top - by), rect.right - lx, height - (rect.bottom - by))
        if uri:
            raw.links.append(Link(uri=uri, page=raw.index, bbox=bbox))


def _dedupe_overprint(words: list[Word]) -> list[Word]:
    """Drop words drawn twice at (almost) the same spot (fake bold, shadows)."""
    if len(words) < 2:
        return words
    seen: dict[tuple[str, int, int], Word] = {}
    out = []
    for w in words:
        key = (w.text, round(w.x0 / 2), round(w.y0 / 2))
        if key in seen:
            continue
        seen[key] = w
        out.append(w)
    return out
