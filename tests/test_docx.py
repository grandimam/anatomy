import datetime as dt
import io

import docx
from docx.shared import Pt

from anatomy import parse

TODAY = dt.date(2026, 1, 1)


def _build() -> bytes:
    d = docx.Document()
    p = d.add_paragraph()
    run = p.add_run("Omar Haddad")
    run.bold = True
    run.font.size = Pt(22)
    d.add_paragraph("Dubai, United Arab Emirates | +971 50 123 4567 | omar.haddad@example.com")
    d.add_heading("Work Experience", level=1)
    p = d.add_paragraph()
    r = p.add_run("Product Manager")
    r.bold = True
    p.add_run("\tFeb 2021 – Present")
    p = d.add_paragraph()
    r = p.add_run("Careem, Dubai, UAE")
    r.italic = True
    d.add_paragraph("Launched a subscription product used by 2M customers.", style="List Bullet")
    d.add_paragraph("Ran weekly A/B tests with the data science team.", style="List Bullet")
    d.add_heading("Education", level=1)
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = "American University of Sharjah — BSc Computer Engineering"
    t.cell(0, 1).text = "2012 – 2016"
    d.add_heading("Skills", level=1)
    d.add_paragraph("Product strategy, SQL, Jira, Figma, Amplitude")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_docx_resume():
    r = parse(_build(), filename="omar.docx", today=TODAY)
    assert r.meta.format == "docx"
    assert r.contact.name == "Omar Haddad"
    assert r.contact.emails == ["omar.haddad@example.com"]
    assert r.contact.phones[0].country == "AE"
    (pos,) = r.experience
    assert pos.title == "Product Manager"
    assert pos.company == "Careem"
    assert pos.dates.start == "2021-02" and pos.dates.current
    assert len(pos.bullets) == 2
    (edu,) = r.education
    assert edu.institution == "American University of Sharjah"
    assert edu.degree_level == "bachelor"
    assert edu.field == "Computer Engineering"
    assert edu.dates.end == "2016"
    listed = [s.name for s in r.skills if s.listed]
    assert "SQL" in listed and "Figma" in listed
