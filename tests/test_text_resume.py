import datetime as dt

from anatomy import parse

TODAY = dt.date(2026, 1, 1)

RESUME = """\
JANE DOE
Backend Engineer
San Francisco, CA | (415) 555-0134 | jane.doe@example.com | linkedin.com/in/janedoe | github.com/janedoe

SUMMARY
Backend engineer with 8 years of experience building payment systems.

EXPERIENCE
Senior Software Engineer | Stripe | Jan 2021 – Present
• Led the migration of the ledger service to Go and PostgreSQL.
• Reduced p99 latency by 40% with Redis caching.

Software Engineer, Square    Jun 2017 – Dec 2020
- Built fraud detection pipelines in Python and Kafka.

Google
Software Engineer II    Mar 2016 – May 2017
• Worked on Kubernetes tooling.
Software Engineering Intern    Jun 2015 – Aug 2015
• Prototyped a gRPC load balancer.

EDUCATION
University of Michigan, Ann Arbor, MI
B.S. in Computer Science    Sep 2012 – May 2016
GPA: 3.8/4.0

SKILLS
Languages: Python, Go, Java, SQL
Tools: Docker, Kubernetes, Terraform, Kafka

CERTIFICATIONS
AWS Certified Solutions Architect – Associate (2022)

LANGUAGES
English (Native), Spanish (Professional)
"""


def test_plain_text_resume():
    r = parse(RESUME.encode(), filename="jane.txt", today=TODAY)
    c = r.contact
    assert c.name == "Jane Doe"
    assert c.emails == ["jane.doe@example.com"]
    assert c.phones[0].e164 == "+14155550134"
    assert c.location == "San Francisco, CA"
    assert c.url("linkedin") == "linkedin.com/in/janedoe"
    assert c.url("github") == "github.com/janedoe"
    assert r.summary.startswith("Backend engineer")

    titles = [(p.title, p.company) for p in r.experience]
    assert titles == [
        ("Senior Software Engineer", "Stripe"),
        ("Software Engineer", "Square"),
        ("Software Engineer II", "Google"),
        ("Software Engineering Intern", "Google"),
    ]
    first = r.experience[0]
    assert first.dates.start == "2021-01" and first.dates.current
    assert len(first.bullets) == 2
    assert r.experience[3].employment_type == "internship"

    (edu,) = r.education
    assert edu.institution == "University of Michigan"
    assert edu.degree_level == "bachelor"
    assert edu.field == "Computer Science"
    assert edu.gpa == "3.8"
    assert edu.dates.end == "2016-05"

    listed = [s.name for s in r.skills if s.listed]
    for name in ("Python", "Go", "Java", "SQL", "Docker", "Kubernetes", "Terraform"):
        assert name in listed, name
    assert [lang.name for lang in r.languages] == ["English", "Spanish"]
    assert r.certifications[0].date == "2022"
    assert "Associate" in r.certifications[0].name


def test_skill_experience_months():
    r = parse(RESUME.encode(), filename="jane.txt", today=TODAY)
    go = next(s for s in r.skills if s.name == "Go")
    assert go.last_used == "present"
    assert go.months_experience and go.months_experience >= 60
