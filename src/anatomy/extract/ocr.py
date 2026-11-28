"""OCR fallback for scanned / image-only PDF pages.

Uses the `tesseract` binary if it's on PATH (no Python dependency): pages are
rendered with PDFium, piped to tesseract as PPM, and its TSV word boxes become
ordinary :class:`Word` objects, so the rest of the pipeline (columns, lines,
sections) works unchanged. Typography is limited to size; OCR gives no bold.
"""

from __future__ import annotations

import csv
import io
import shutil
import subprocess

from anatomy.extract.document import Word

DPI = 300


def available() -> bool:
    return shutil.which("tesseract") is not None


def ocr_page(page, index: int, lang: str = "eng", timeout: float = 60.0) -> list[Word]:
    """OCR one pypdfium2 page; returns words in PDF points (top-left origin)."""
    scale = DPI / 72.0
    bitmap = page.render(scale=scale, grayscale=True)
    arr = bitmap.to_numpy()
    if arr.ndim == 3:
        arr = arr[:, :, 0]
    h, w = arr.shape[:2]
    ppm = b"P5\n%d %d\n255\n" % (w, h) + arr.astype("uint8").tobytes()
    proc = subprocess.run(
        ["tesseract", "stdin", "stdout", "-l", lang, "--psm", "3", "tsv"],
        input=ppm,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        return []
    words: list[Word] = []
    reader = csv.DictReader(io.StringIO(proc.stdout.decode("utf-8", "replace")), delimiter="\t", quoting=csv.QUOTE_NONE)
    rows = [r for r in reader if r.get("level") == "5" and (r.get("text") or "").strip()]
    # Line height (in px) gives a font-size proxy that's consistent within a line.
    line_heights: dict[tuple, list[int]] = {}
    for r in rows:
        key = (r["block_num"], r["par_num"], r["line_num"])
        line_heights.setdefault(key, []).append(int(r["height"]))
    for r in rows:
        try:
            conf = float(r["conf"])
        except ValueError:
            conf = 0.0
        if conf < 20:
            continue
        left, top, width, height = (int(r[k]) for k in ("left", "top", "width", "height"))
        key = (r["block_num"], r["par_num"], r["line_num"])
        hs = sorted(line_heights[key])
        size_px = hs[len(hs) // 2]
        words.append(
            Word(
                text=r["text"].strip(),
                x0=left / scale,
                y0=top / scale,
                x1=(left + width) / scale,
                y1=(top + height) / scale,
                size=round(size_px / scale / 0.75 * 2) / 2,
                page=index,
            )
        )
    return words
