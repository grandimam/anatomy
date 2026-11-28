"""Helpers shared by renderers.

Renderers only print strings from the View. Layout helpers here return
"rows" of (left_segments, right_segments) where a segment is (text, fmt)
and fmt is a combination of "b" (bold) and "i" (italic).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from ..model import View, VJob, VRole

Seg = tuple[str, str]
Row = tuple[list[Seg], list[Seg] | None]

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
PDFLATEX = "/Library/TeX/texbin/pdflatex"
SOURCE_DATE_EPOCH = "1764288000"  # fixed so LaTeX output is stable across runs


def inline_title(title: str, company: str, layout: str) -> list[Seg]:
    if layout == "inline_comma":
        return [(title, "b"), (", ", ""), (company, "")]
    if layout == "inline_at":
        return [(title, "b"), (" at ", ""), (company, "")]
    if layout == "inline_pipe":
        return [(company, "b"), (" | ", ""), (title, "")]
    if layout == "inline_dash":
        return [(title, "b"), (" — ", ""), (company, "")]
    raise ValueError(layout)


def single_rows(job: VJob, role: VRole, layout: str) -> list[Row]:
    t, c, d, loc = role.title, job.company, role.dates, job.location
    if layout == "title_first":
        rows: list[Row] = [([(t, "b")], [(d, "")])]
        rows.append(([(c, "i")], [(loc, "i")] if loc else None))
        return rows
    if layout == "company_first":
        if loc:
            return [([(c, "b")], [(loc, "")]), ([(t, "i")], [(d, "i")])]
        return [([(c, "b")], [(d, "")]), ([(t, "i")], None)]
    rows = [(inline_title(t, c, layout), [(d, "")])]
    if loc:
        rows.append(([(loc, "i")], None))
    return rows


def group_header(job: VJob) -> Row:
    return ([(job.company, "b")], [(job.location, "")] if job.location else None)


def group_role_row(role: VRole) -> Row:
    return ([(role.title, "i")], [(role.dates, "i")])


CONTACT_ORDERS = [
    ["phone", "email", "linkedin", "github", "website", "location"],
    ["email", "phone", "location", "linkedin", "github", "website"],
    ["location", "phone", "email", "linkedin", "github", "website"],
    ["email", "linkedin", "github", "website", "phone", "location"],
]
CONTACT_LABELS = {"phone": "Phone", "email": "Email", "location": "Location", "linkedin": "LinkedIn",
                  "github": "GitHub", "website": "Portfolio"}


def contact_items(view: View, labels: bool | None = None) -> list[tuple[str, str]]:
    """Return [(kind, display_text)] in this document's contact order."""
    st = view.style
    order = CONTACT_ORDERS[st.variant.get("contact_order", 0) % len(CONTACT_ORDERS)]
    labels = st.contact_labels if labels is None else labels
    out = []
    for k in order:
        v = getattr(view.contact, k)
        if not v:
            continue
        if labels:
            lab = CONTACT_LABELS[k]
            if k == "website" and not view.person.family == "design":
                lab = "Website"
            out.append((k, f"{lab}: {v}"))
        else:
            out.append((k, v))
    return out


def section_order(view: View) -> list[str]:
    """Main-flow section order for single-column templates."""
    st = view.style
    order = []
    if view.summary:
        order.append("summary")
    core = ["experience", "education"] if not st.edu_first else ["education", "experience"]
    variant = st.variant.get("order", 0) % 3
    if variant == 0:
        order += core + ["skills", "projects"]
    elif variant == 1:
        order += ["skills"] + core + ["projects"]
    else:
        order += core[:1] + ["projects"] + core[1:] + ["skills"]
    order += ["certifications", "languages", "awards", "interests"]
    return [k for k in order if has_section(view, k)]


def has_section(view: View, key: str) -> bool:
    return bool({
        "summary": view.summary, "experience": view.jobs, "education": view.education,
        "skills": view.skills and view.skills.items(), "projects": view.projects,
        "certifications": view.certs, "languages": view.languages, "awards": view.awards,
        "interests": view.interests,
    }[key])


# ----------------------------------------------------------------- converters

def html_to_pdf(html: str, out: Path, timeout: int = 120) -> None:
    with tempfile.TemporaryDirectory(prefix="anatomy-chrome-") as td:
        src = Path(td) / "resume.html"
        src.write_text(html, encoding="utf-8")
        cmd = [CHROME, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", "--no-first-run",
               "--no-default-browser-check", "--disable-extensions", f"--user-data-dir={td}/profile",
               f"--print-to-pdf={out}", src.as_uri()]
        res = subprocess.run(cmd, capture_output=True, timeout=timeout)
        if not out.exists() or out.stat().st_size == 0:
            raise RuntimeError(f"chrome failed ({res.returncode}): {res.stderr.decode()[-800:]}")
    # Chrome stamps the wall-clock time into the PDF info dictionary; pin it (same byte length,
    # so xref offsets stay valid) to make output byte-identical across runs.
    data = out.read_bytes()
    fixed = re.sub(rb"/(CreationDate|ModDate) \(D:\d{14}", rb"/\1 (D:20261102183000", data)
    if fixed != data:
        out.write_bytes(fixed)


def latex_to_pdf(tex: str, out: Path, timeout: int = 120) -> None:
    with tempfile.TemporaryDirectory(prefix="anatomy-latex-") as td:
        (Path(td) / "resume.tex").write_text(tex, encoding="utf-8")
        env = {**os.environ, "SOURCE_DATE_EPOCH": SOURCE_DATE_EPOCH, "FORCE_SOURCE_DATE": "1"}
        res = subprocess.run([PDFLATEX, "-interaction=nonstopmode", "-halt-on-error", "resume.tex"],
                             cwd=td, capture_output=True, timeout=timeout, env=env)
        pdf = Path(td) / "resume.pdf"
        if res.returncode != 0 or not pdf.exists():
            log = (Path(td) / "resume.log")
            tail = log.read_text(errors="replace")[-1500:] if log.exists() else res.stdout.decode()[-1500:]
            raise RuntimeError(f"pdflatex failed:\n{tail}")
        shutil.copyfile(pdf, out)


def pdf_pages(path: Path) -> int:
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(path))
    try:
        return len(doc)
    finally:
        doc.close()
