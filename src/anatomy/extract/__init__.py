"""Turn a file (PDF, DOCX, TXT/MD) into a :class:`Document`."""

from __future__ import annotations

import re
from pathlib import Path

from anatomy.extract.document import Document, Line, Word


def load(source: str | Path | bytes, filename: str | None = None, password: str | None = None) -> Document:
    data: bytes | None = None
    path: Path | None = None
    if isinstance(source, (bytes, bytearray)):
        data = bytes(source)
    else:
        path = Path(source)
        filename = filename or path.name
    kind = _sniff(data if data is not None else path.read_bytes()[:8], filename)
    if kind == "pdf":
        return _load_pdf(data if data is not None else path, password)
    if kind == "docx":
        from anatomy.extract.docx import read_docx

        return read_docx(data if data is not None else path)
    text = (data if data is not None else path.read_bytes()).decode("utf-8", errors="replace")
    return read_text(text)


def _sniff(head: bytes, filename: str | None) -> str:
    if head.startswith(b"%PDF") or (b"%PDF" in head[:1024]):
        return "pdf"
    if head.startswith(b"PK"):
        return "docx"
    if filename:
        ext = filename.rsplit(".", 1)[-1].lower()
        if ext == "pdf":
            return "pdf"
        if ext in ("docx", "docm"):
            return "docx"
    return "txt"


def _load_pdf(source, password) -> Document:
    from anatomy.extract.pdf import read_pdf
    from anatomy.layout.reading_order import build_lines

    pages = read_pdf(source, password=password)
    lines, layout = build_lines(pages)
    links = [link for p in pages for link in p.links]
    hidden = [w for p in pages for w in p.hidden]
    doc = Document(kind="pdf", lines=lines, links=links, pages=len(pages), layout=layout, hidden_text=hidden)
    chars = sum(len(ln.text) for ln in lines)
    ocr_pages = [p.index for p in pages if p.ocr]
    if ocr_pages:
        doc.warnings.append(f"OCR used for page(s) {', '.join(str(i + 1) for i in ocr_pages)}: no text layer")
    elif chars < 50 * max(1, len(pages)) and pages:
        doc.warnings.append("little or no extractable text: the PDF may be scanned (install tesseract for OCR)")
    if hidden:
        doc.warnings.append(f"hidden text detected ({len(hidden)} words): ignored")
    if any("(cid:" in ln.text or "�" in ln.text for ln in lines):
        doc.warnings.append("some characters could not be decoded (missing font unicode map)")
    return doc


def read_text(text: str) -> Document:
    lines: list[Line] = []
    y = 0.0
    prev_blank = True
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not raw.strip():
            prev_blank = True
            y += 6
            continue
        expanded = raw.replace("\t", "    ")
        lead = len(expanded) - len(expanded.lstrip(" "))
        body = _collapse_spaced_letters(expanded.strip())
        parts = [p for p in re.split(r"\s{3,}", body) if p]
        words: list[Word] = []
        x = 6.0 * lead
        for token in body.split():
            w = 5.0 * len(token)
            words.append(Word(text=token, x0=x, y0=y, x1=x + w, y1=y + 10, size=10.0))
            x += w + 3
        line = Line(
            words=words,
            page=0,
            region=0,
            region_x0=0.0,
            region_x1=480.0,
            explicit_segments=parts if len(parts) > 1 else None,
        )
        line.gap_before = 12.0 if prev_blank else 2.0
        lines.append(line)
        prev_blank = False
        y += 12
    return Document(kind="txt", lines=lines, pages=1)


_SPACED = re.compile(r"\b(?:[A-Za-z] ){2,}[A-Za-z]\b")


def _collapse_spaced_letters(text: str) -> str:
    """'E X P E R I E N C E' -> 'EXPERIENCE'; 'J O H N   D O E' -> 'JOHN DOE'."""

    def fix(m: re.Match) -> str:
        return m.group(0).replace(" ", "")

    if "   " in text and _SPACED.search(text):
        return "  ".join(_SPACED.sub(fix, part) for part in re.split(r"\s{2,}", text)).replace("  ", " ")
    return _SPACED.sub(fix, text)
