"""Export to other schemas (JSON Resume: https://jsonresume.org/schema)."""

from __future__ import annotations

from anatomy.models import Resume


def to_json_resume(r: Resume) -> dict:
    c = r.contact
    profiles = [
        {"network": u.kind.capitalize() if u.kind != "portfolio" else "Website", "url": _https(u.url)}
        for u in c.urls
        if u.kind != "portfolio"
    ]
    website = next((u.url for u in c.urls if u.kind == "portfolio"), None)
    return {
        "basics": {
            "name": c.name,
            "label": c.headline,
            "email": c.emails[0] if c.emails else None,
            "phone": c.phones[0].raw if c.phones else None,
            "url": _https(website) if website else None,
            "summary": r.summary,
            "location": {"address": c.location} if c.location else None,
            "profiles": profiles,
        },
        "work": [
            {
                "name": p.company,
                "position": p.title,
                "location": p.location,
                "startDate": p.dates.start if p.dates else None,
                "endDate": p.dates.end if p.dates else None,
                "highlights": p.bullets,
            }
            for p in r.experience
        ],
        "volunteer": [
            {
                "organization": p.company,
                "position": p.title,
                "startDate": p.dates.start if p.dates else None,
                "endDate": p.dates.end if p.dates else None,
                "highlights": p.bullets,
            }
            for p in r.volunteer
        ],
        "education": [
            {
                "institution": e.institution,
                "area": e.field,
                "studyType": e.degree,
                "startDate": e.dates.start if e.dates else None,
                "endDate": e.dates.end if e.dates else None,
                "score": e.gpa,
                "courses": e.details,
            }
            for e in r.education
        ],
        "awards": [{"title": a.text, "date": a.date} for a in r.awards],
        "certificates": [{"name": x.name, "issuer": x.issuer, "date": x.date} for x in r.certifications],
        "publications": [{"name": p.text, "releaseDate": p.date} for p in r.publications],
        "skills": [{"name": s.name, "keywords": s.surface_forms} for s in r.skills if s.listed],
        "languages": [{"language": lang.name, "fluency": lang.proficiency} for lang in r.languages],
        "interests": [{"name": i} for i in r.interests],
        "projects": [
            {
                "name": p.name,
                "startDate": p.dates.start if p.dates else None,
                "endDate": p.dates.end if p.dates else None,
                "url": p.url,
                "highlights": p.bullets,
                "keywords": p.skills,
            }
            for p in r.projects
        ],
    }


def _https(url: str | None) -> str | None:
    if not url:
        return None
    return url if url.startswith("http") else f"https://{url}"
