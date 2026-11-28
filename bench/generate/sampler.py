"""Sample a fictitious but coherent Person (the ground truth of one resume)."""

from __future__ import annotations

import random
import re
import string
import unicodedata

from .dates import REF, YM, ym_add, ym_diff
from .model import Cert, Education, Job, Language, Person, Place, Project, Role
from .vocab.education import DEGREES, HONORS_OTHER, HONORS_UK, HONORS_US, NO_FIELD
from .vocab.names import sample_name
from .vocab.orgs import (BOOTCAMPS, BUSINESS_DEGREES, BUSINESS_FIELDS, BUSINESS_SCHOOLS,
                         COMMUNITY_COLLEGES, COMPANY_CITY, HIGH_SCHOOLS, INVENTED_PREFIX, INVENTED_SUFFIX,
                         LEGAL_SUFFIX, POLYTECHNICS, REAL_COMPANIES, UNIVERSITIES)
from .vocab.places import COUNTRIES, DIASPORA_LOCALES, DIVERSE, LOCALE_LANGUAGE
from .vocab.professions import AWARDS, FAMILIES, GENERIC_GOALS, LANGUAGE_POOL
from .vocab.sections import INTERESTS

LOCALE_COUNTRY = {
    "en_IN": "IN", "zh_CN": "CN", "es_MX": "MX", "custom:korean": "KR", "custom:vietnamese": "VN",
    "custom:filipino": "PH", "custom:arabic": "EG", "custom:pakistani": "PK", "yo_NG": "NG",
    "custom:ng_igbo": "NG", "pl_PL": "PL", "pt_BR": "BR", "it_IT": "IT", "fr_FR": "FR", "de_DE": "DE",
    "tr_TR": "TR", "ja_JP": "JP", "en_KE": "KE", "es_ES": "ES",
}


def wchoice(rng: random.Random, items: list, weights: list[float]):
    return rng.choices(items, weights=weights, k=1)[0]


def ascii_fold(s: str) -> str:
    s = s.replace("ł", "l").replace("Ł", "L").replace("ø", "o").replace("Ø", "O").replace("ß", "ss")
    s = s.replace("ı", "i").replace("İ", "I")
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def handle_part(s: str) -> str:
    return re.sub(r"[^a-z]", "", ascii_fold(s).lower())


# ------------------------------------------------------------------ slot filling

def _numeric_slots(rng: random.Random, currency: str) -> dict[str, str]:
    x1 = rng.randint(55, 82)
    x1s = rng.choice([1.2, 1.8, 2.4, 3.1, 4.5, 6.0, 7.5, 8.2])
    close = rng.randint(8, 12)
    money_amt = rng.choice(["1.2M", "850K", "3.4M", "500K", "12M", "2.1M", "400K", "6.5M", "275K", "1.8M"])
    if currency == "INR ":
        money = rng.choice(["INR 4 crore", "INR 85 lakh", "INR 12 crore", "INR 2.5 crore"])
    else:
        money = f"{currency}{money_amt}"
    amounts = ["250K", "400K", "750K", "1M", "1.5M", "2M", "3.4M", "5M", "8M", "12M"]
    ia = rng.randrange(0, 6)
    ib = rng.randrange(ia + 2, len(amounts))
    return {
        "rev_a": f"{currency}{amounts[ia]}", "rev_b": f"{currency}{amounts[ib]}",
        "pct": str(rng.randint(12, 65)), "pct_small": str(rng.randint(4, 25)), "pct_hi": str(rng.randint(95, 99)),
        "pct2": str(rng.randint(30, 180)), "pct_quota": str(rng.randint(104, 148)),
        "n": str(rng.randint(3, 12)), "n_small": str(rng.randint(2, 3)), "n2": str(rng.randint(15, 90)),
        "n3": str(rng.randint(120, 900)),
        "big": rng.choice(["1.2M", "3M", "450K", "800K", "2.5M", "12M", "20M", "600K", "40M", "150K"]),
        "big_small": rng.choice(["1,200", "5,000", "8,500", "2,000", "650", "3,400", "900"]),
        "money": money, "money_small": f"{currency}{rng.choice(['300K', '1M', '750K', '2M'])}",
        "hours": str(rng.randint(2, 6)), "mins": str(rng.randint(8, 25)), "mins2": str(rng.randint(45, 120)),
        "ms": str(rng.randint(20, 150)), "x": str(rng.randint(2, 9)),
        "x1": str(x1), "x2": str(min(99, x1 + rng.randint(6, 15))),
        "s_lo": str(x1s), "s_hi": str(round(x1s * rng.uniform(1.6, 3.0), 1)),
        "year": str(rng.randint(2019, 2026)), "yy": str(rng.randint(21, 25)), "team": str(rng.randint(5, 30)),
        "sqft": rng.choice(["250,000", "400,000", "120,000", "650,000"]), "rank": str(rng.randint(1, 5)),
        "unit_beds": str(rng.randint(24, 42)), "n_close": str(close), "n_close2": str(close - rng.randint(3, 6)),
        "days_a": str(rng.randint(45, 70)), "days_b": str(rng.randint(24, 40)),
    }


def fill(template: str, rng: random.Random, fam: dict, currency: str,
         years: tuple[int, int] | None = None) -> str:
    slots = _numeric_slots(rng, currency)
    if years:
        y = rng.randint(years[0], max(years[0], min(years[1], REF[0])))
        slots["year"] = str(y)
        slots["yy"] = f"{y % 100:02d}"
    for k, vals in fam.get("slots", {}).items():
        slots[k] = rng.choice(vals)

    def sub(m):
        return slots.get(m.group(1), m.group(0))

    out = re.sub(r"\{(\w+)\}", sub, template)
    if "{" in out:
        raise ValueError(f"unfilled slot in bullet: {out}")
    # "from 1.2% to 2.9%" for a scrap-rate style bullet must go down, conversion style up; both read fine.
    return out


# ------------------------------------------------------------------ helpers

def make_place(country_code: str, city=None, rng: random.Random | None = None) -> Place:
    c = COUNTRIES[country_code]
    city = city or rng.choice(c.cities)
    return Place(city.name, city.region, city.region_abbr, c.code, c.name, c.short)


def fixed_place(company: str) -> Place:
    cc, city, region, abbr = COMPANY_CITY[company]
    c = COUNTRIES[cc]
    return Place(city, region, abbr, cc, c.name, c.short)


def phone_for(rng: random.Random, country_code: str, city) -> str:
    c = COUNTRIES[country_code]
    fmts = list(c.phone_formats)
    if city.area is None:
        fmts = [f for f in fmts if "{area}" not in f] or fmts
    fmt = rng.choice(fmts)
    area = city.area or ""
    out = fmt.replace("{area}", area)
    return "".join(str(rng.randint(0, 9)) if ch == "#" else ch for ch in out)


def pick_company(rng: random.Random, fam: dict, country: str, used: set[str], track: str | None = None) -> str:
    inds = fam.get("track_industries", {}).get(track) or fam["industries"]
    for _ in range(30):
        if rng.random() < 0.55:
            ind = rng.choice(inds)
            pool = [co for co in REAL_COMPANIES
                    if ind in co.industries and (co.countries is None or country in co.countries)]
            if pool:
                name = rng.choice(pool).name
                if name not in used:
                    used.add(name)
                    return name
                continue
        ind = rng.choice(inds)
        suffixes = INVENTED_SUFFIX.get(ind) or INVENTED_SUFFIX["tech"]
        name = f"{rng.choice(INVENTED_PREFIX)} {rng.choice(suffixes)}"
        legal = rng.choice(LEGAL_SUFFIX.get(country, [""]))
        if legal and not name.endswith("."):
            name = f"{name} {legal}"
        if name not in used:
            used.add(name)
            return name
    return f"{rng.choice(INVENTED_PREFIX)}{rng.choice(['Works', 'Group', 'Co'])}"


# ------------------------------------------------------------------ main sampler

def sample_person(rng: random.Random, length: str | None = None) -> Person:
    codes = list(COUNTRIES)
    country_code = wchoice(rng, codes, [COUNTRIES[c].weight for c in codes])
    country = COUNTRIES[country_code]
    city = rng.choice(country.cities)
    place = make_place(country_code, city)

    locale = rng.choice(country.name_locales)
    diaspora = False
    if country_code in DIVERSE and rng.random() < 0.3:
        locale = rng.choice(DIASPORA_LOCALES)
        diaspora = True
    first, last, gender = sample_name(rng, locale)
    middle = None
    if country_code in ("US", "CA") and rng.random() < 0.18:
        middle = rng.choice(string.ascii_uppercase.replace("Q", "").replace("X", "")) + "."

    fams = list(FAMILIES)
    family = wchoice(rng, fams, [FAMILIES[f]["weight"] for f in fams])
    fam = FAMILIES[family]
    track = rng.choice(list(fam["tracks"]))

    r = rng.random()
    student = r < 0.1
    if student:
        years = 0.0
    elif r < 0.28:
        years = rng.uniform(1, 3)
    elif r < 0.62:
        years = rng.uniform(3, 7)
    elif r < 0.88:
        years = rng.uniform(7, 13)
    else:
        years = rng.uniform(13, 22)
    if length is None:
        length = "short" if (student or years < 2.5 or rng.random() < 0.3) else "long"

    home_country = LOCALE_COUNTRY.get(locale) if diaspora else None
    jobs, career_start = _sample_jobs(rng, fam, track, years, student, place, home_country, length)
    education = _sample_education(rng, family, fam, years, student, career_start, country_code,
                                  home_country)
    if student:
        # part-time campus job at the student's university
        uni = education[0].institution
        title = rng.choice(["Research Assistant", "Teaching Assistant", "Peer Tutor", "Student Ambassador",
                            "Lab Assistant"])
        start = ym_add(REF, -rng.randint(4, 14))
        bullets = [fill(b, rng, fam, country.currency) for b in rng.sample(_campus_bullets(title), 2)]
        jobs.insert(0, Job(uni, place, False, [Role(title, start, None, bullets)]))

    skills = _sample_skills(rng, fam, length, track)
    certs = _sample_certs(rng, family, fam, career_start, track)
    languages = _sample_languages(rng, locale, country_code, home_country)
    projects = _sample_projects(rng, family, fam, student, years)
    awards = rng.sample(AWARDS, rng.randint(1, 2)) if rng.random() < 0.2 else []
    interests = rng.sample(INTERESTS, rng.randint(2, 4)) if rng.random() < 0.3 else []

    # contact
    fl, ll = handle_part(first.split()[0]), handle_part(last.replace(" ", ""))
    yy = rng.randint(80, 99) if years > 10 else rng.randint(0, 9)
    email_user = rng.choice([f"{fl}.{ll}", f"{fl[0]}{ll}", f"{fl}{ll}", f"{fl}.{ll}{yy}", f"{ll}.{fl}",
                             f"{fl}_{ll}", f"{fl}{ll[0]}"])
    email = f"{email_user}@{rng.choice(['example.com', 'example.com', 'example.net', 'example.org'])}"
    phone = phone_for(rng, country_code, city)
    linkedin = None
    if rng.random() < 0.72:
        suffix = "".join(rng.choice("0123456789abcdef") for _ in range(rng.choice([6, 8])))
        linkedin = rng.choice([f"{fl}{ll}", f"{fl}-{ll}", f"{fl}-{ll}-{suffix}", f"{fl[0]}{ll}", f"{fl}{ll}{yy}"])
    tech = family in ("software", "data", "devops")
    github = None
    if rng.random() < (0.62 if tech else 0.03):
        github = rng.choice([f"{fl}{ll}", f"{fl[0]}{ll}", f"{fl}-{ll}", f"{ll}{fl[0]}", f"{fl}{ll[0]}-dev"])
    website = None
    p_web = {"design": 0.72, "marketing": 0.22, "software": 0.2, "data": 0.15}.get(family, 0.06)
    if rng.random() < p_web:
        if family == "design" and rng.random() < 0.4:
            website = rng.choice([f"behance.net/{fl}{ll}", f"dribbble.com/{fl}{ll}"])
        else:
            website = f"{fl}{ll}.{rng.choice(['dev', 'com', 'io', 'me', 'design' if family == 'design' else 'net'])}"

    current = jobs[0].roles[0] if jobs else None
    title = current.title if current else fam["intern"][0]
    specs = rng.sample(fam["specialties"], 3)
    headline = rng.choice([
        title,
        f"{title} | {specs[0].title() if specs[0].islower() else specs[0]} | {specs[1].title() if specs[1].islower() else specs[1]}",
        f"{title} at {jobs[0].company}" if jobs else title,
    ])
    summary, objective = _summary(rng, fam, family, title, years, specs, student, education, jobs)

    return Person(
        first=first, last=last, middle=middle, gender=gender, name_locale=locale, place=place,
        family=family, track=track, years=years, student=student, email=email, phone=phone,
        linkedin=linkedin, github=github, website=website, headline=headline, summary=summary,
        objective=objective, jobs=jobs, education=education, skills=skills, certs=certs,
        languages=languages, projects=projects, awards=awards, interests=interests, length=length,
    )


def _campus_bullets(title: str) -> list[str]:
    return {
        "Research Assistant": ["Cleaned and analyzed survey data for a faculty-led study on urban mobility",
                               "Ran literature reviews and summarized {n2} papers for the lab's grant proposal",
                               "Maintained lab equipment logs and trained {n} new undergraduate assistants"],
        "Teaching Assistant": ["Led weekly discussion sections for {n2} students in an introductory course",
                               "Graded problem sets and held office hours twice a week",
                               "Wrote practice exams and solution guides used by {n3} students"],
        "Peer Tutor": ["Tutored {n2} students per semester in calculus and statistics",
                       "Developed study guides adopted by the campus learning center",
                       "Ran exam review workshops with an average attendance of {n2} students"],
        "Student Ambassador": ["Led campus tours for prospective students and families",
                               "Represented the university at {n} college fairs",
                               "Answered admissions questions for {n3}+ visitors per semester"],
        "Lab Assistant": ["Prepared materials and equipment for {n} weekly lab sections",
                          "Supported students with lab safety procedures and equipment setup",
                          "Kept inventory of chemicals and consumables up to date"],
    }[title]


def _sample_jobs(rng, fam, track, years, student, place, home_country, length):
    ladder = fam["tracks"][track]
    country = place.country
    currency = COUNTRIES[country].currency
    used: set[str] = set()
    jobs: list[Job] = []

    end_cursor = REF if rng.random() > 0.1 else ym_add(REF, -rng.randint(1, 5))
    career_months = int(years * 12)
    career_start = ym_add(end_cursor, -career_months)
    if student:
        career_start = REF

    pool = list(fam.get("track_bullets", {}).get(track, [])) + list(fam["bullets"])
    deck: list[str] = []

    senior_words = ("Mentored", "Managed a team", "Supervised", "Precepted", "Trained and scheduled",
                    "Served as charge", "Owned the annual budget", "Led ")

    def bullets(k: int, start: YM, end: YM | None, junior: bool = False) -> list[str]:
        # draw without replacement across the resume; never repeat a template within a role
        picked: list[str] = [t for t in pool if junior and t.startswith(senior_words)]
        blocked = len(picked)
        years_span = (start[0], (end or REF)[0])
        for _ in range(min(k, len(pool) - blocked)):
            if not deck:
                deck.extend(rng.sample(pool, len(pool)))
            idx = next((i for i in range(len(deck) - 1, -1, -1) if deck[i] not in picked), None)
            if idx is None:
                deck.clear()
                deck.extend(t for t in rng.sample(pool, len(pool)) if t not in picked)
                idx = len(deck) - 1
            picked.append(deck.pop(idx))
        return [fill(t, rng, fam, currency, years_span) for t in picked[blocked:]]

    def job_place(t: YM) -> tuple[Place | None, bool, str]:
        cc = country
        if home_country and home_country in COUNTRIES and ym_diff(t, career_start) < 30 and rng.random() < 0.6:
            cc = home_country
        r = rng.random()
        if cc == country and r < 0.12:
            return None, True, cc
        if cc == country and r < 0.82:
            return place, False, cc
        return make_place(cc, rng=rng), False, cc

    # full-time jobs, generated forward in time
    spans = []
    t = career_start
    while ym_diff(t, end_cursor) >= 3 and not student:
        remaining = ym_diff(t, end_cursor)
        dur = rng.randint(14, 50) if years > 4 else rng.randint(9, 30)
        if remaining - dur < 7:
            dur = remaining
        j_end = ym_add(t, dur)
        current = j_end == end_cursor and end_cursor == REF and rng.random() < 0.92
        spans.append((t, None if current else j_end))
        if current:
            break
        t = ym_add(j_end, rng.choice([0, 0, 1, 1, 2, 3, 5]))

    for (s, e) in spans:
        yrs_in = ym_diff(career_start, s) / 12
        level = int(max(0, min(len(ladder) - 1, yrs_in / 3.2 + rng.uniform(-0.4, 0.6))))
        jplace, remote, cc = job_place(s)
        company = pick_company(rng, fam, cc, used, track)
        if company in COMPANY_CITY:
            jplace, remote = fixed_place(company), False
        months = ym_diff(s, e or REF)
        if months >= 26 and level < len(ladder) - 1 and rng.random() < 0.5:
            split = ym_add(s, rng.randint(11, months - 10))
            # the earlier role ends the month the promotion starts (or the month before)
            roles = [Role(ladder[level + 1], split, e, []),
                     Role(ladder[level], s, ym_add(split, -1) if rng.random() < 0.3 else split, [])]
        else:
            roles = [Role(ladder[level], s, e, [])]
        jobs.append(Job(company, jplace, remote, roles))

    # internships for students and early-career people
    if student or years < 3.5:
        k = rng.randint(1, 2) if not student else rng.randint(1, 3)
        y = (career_start[0] if not student else REF[0])
        for i in range(k):
            iy = y - 1 - i
            start = (iy, rng.choice([5, 6, 6]))
            end = ym_add(start, rng.randint(2, 3))
            if ym_diff(end, career_start) < 0 and not student:
                continue
            if student and ym_diff(end, REF) < 1:
                continue
            jplace, remote, cc = job_place(start)
            company = pick_company(rng, fam, cc, used, track)
            if company in COMPANY_CITY:
                jplace = fixed_place(company)
            title = rng.choice(fam["intern"])
            jobs.append(Job(company, jplace, False, [Role(title, start, end, [], internship=True)]))

    jobs.sort(key=lambda j: j.roles[0].start, reverse=True)
    cap = rng.choice([3, 3, 4]) if length == "short" else rng.randint(4, 6)
    jobs = jobs[:cap]

    # bullets newest-first; older roles get fewer, like real resumes
    hi = rng.choice([4, 5]) if length == "short" else rng.choice([5, 6, 6])
    rank = 0
    for job in jobs:
        for role in job.roles:
            top = max(2, hi - rank)
            k = rng.randint(2, 3) if role.internship else rng.randint(max(1 if rank >= 3 else 2, top - 1), top)
            role.bullets = bullets(k, role.start, role.end, junior=role.internship)
            rank += 1
    return jobs, career_start


def _degree_choices(fam, level, region):
    opts = list(fam["degrees"].get(level, []))
    india_only = {"btech", "mtech", "mca"}
    commonwealth = {"bcom"}
    us_only = {"aa", "as", "aas"}
    if region != "in":
        opts = [o for o in opts if o[0] not in india_only] or opts
    if region not in ("in", "uk", "ca"):
        opts = [o for o in opts if o[0] not in commonwealth] or opts
    else:
        boosted = [o for o in opts if o[0] in india_only | {"bcom"}]
        if boosted and len(boosted) < len(opts):
            opts = opts + boosted * 2
    if region not in ("us",):
        opts = [o for o in opts if o[0] not in us_only]
    return opts


def _school(rng, key, country, used_cc_fallback="US", field=None):
    level = DEGREES[key][0]
    if level == "high_school":
        city = rng.choice(COUNTRIES[country].cities)
        return rng.choice(HIGH_SCHOOLS), city.name
    if level == "associate":
        return rng.choice(COMMUNITY_COLLEGES)
    if level == "diploma" and country in POLYTECHNICS:
        return rng.choice(POLYTECHNICS[country])
    if level == "certificate":
        name, city = rng.choice(BOOTCAMPS)
        return name, city
    unis = UNIVERSITIES.get(country) or UNIVERSITIES[used_cc_fallback]
    if not (key in BUSINESS_DEGREES and field in BUSINESS_FIELDS) and key not in ("mba", "bba", "bcom"):
        unis = [u for u in unis if u[0] not in BUSINESS_SCHOOLS] or unis
    return rng.choice(unis)


def _ends_before(rng, region, start: YM, gap_years: int = 0) -> YM:
    """A graduation date that falls before `start` (the next program's start)."""
    m = _grad_month(rng, region)
    y = start[0] - gap_years
    if gap_years == 0 and m > start[1] - 2:
        m = max(4, min(m, start[1] - 2)) if start[1] >= 6 else m
        if m > start[1] - 2:
            y -= 1
    return (y, m)


def _grad_month(rng, region):
    return {"us": rng.choice([5, 5, 5, 6, 12]), "in": rng.choice([4, 5, 6]), "uk": rng.choice([6, 7, 7])}.get(
        region, rng.choice([6, 7, 9]))


def _sample_education(rng, family, fam, years, student, career_start, country, home_country):
    edu_country = country
    if home_country and home_country in UNIVERSITIES and rng.random() < 0.6:
        edu_country = home_country
    region = COUNTRIES[edu_country].region_group

    r = rng.random()
    if student:
        top = "master" if r < 0.2 else "bachelor"
    elif r < (0.1 if family in ("data", "engineering", "healthcare") else 0.04):
        top = "doctorate"
    elif r < 0.33:
        top = "master"
    elif r < (0.8 if region == "us" else 0.84):
        top = "bachelor"
    else:
        top = "other"

    entries: list[Education] = []

    def make(level, end: YM, expected=False, country_=None):
        cc = country_ or edu_country
        reg = COUNTRIES[cc].region_group
        opts = _degree_choices(fam, level, reg)
        if not opts:
            opts = _degree_choices(fam, "bachelor", reg)
        assoc = [o for o in opts if o[0] in ("aa", "as", "aas")]
        if level == "other" and assoc and rng.random() < 0.55:
            opts = assoc  # US community-college degrees are common outside four-year tracks
        key, fields = rng.choice(opts)
        if key in ("aa", "as", "aas", "hs"):
            cc = "US" if key != "hs" else cc
        field = rng.choice(fields)
        if key in NO_FIELD:
            field = None
        inst, city = _school(rng, key, cc, field=field)
        lvl = DEGREES[key][0]
        dur = {"bachelor": 4 if reg in ("us", "in", "ca", "asia", "latam") or rng.random() < 0.4 else 3,
               "master": rng.choice([1, 2, 2]), "doctorate": rng.choice([4, 5, 5, 6]), "associate": 2,
               "diploma": rng.choice([1, 2, 3]), "certificate": 0, "high_school": 4}[lvl]
        if lvl == "certificate":
            start = ym_add(end, -rng.choice([3, 4, 6, 9]))
        else:
            start = (end[0] - dur, rng.choice([8, 9, 9]) if reg != "in" else rng.choice([7, 8]))
        gpa = scale = None
        p_gpa = 0.6 if (student or years < 3) else 0.22
        if lvl in ("bachelor", "master", "associate") and rng.random() < p_gpa:
            if reg == "in":
                gpa = f"{rng.uniform(7.1, 9.6):.{rng.choice([1, 2])}f}"
                scale = "10"
            elif reg in ("us", "ca", "asia", "latam") or rng.random() < 0.3:
                gpa = f"{rng.uniform(3.2, 3.98):.{rng.choice([1, 2, 2])}f}"
                scale = "4.0"
        honors = []
        if lvl in ("bachelor", "master") and rng.random() < 0.25:
            honors = [rng.choice(HONORS_US if reg == "us" else HONORS_UK if reg == "uk" else HONORS_OTHER)]
        coursework = []
        if (student or years < 2) and lvl in ("bachelor", "master") and rng.random() < 0.4:
            coursework = rng.sample(COURSEWORK.get(family, COURSEWORK["_default"]), 3)
        return Education(inst, city, key, field, start, end, expected, gpa, scale, honors, coursework)

    if student:
        end = (REF[0] + rng.choice([0, 1, 1]), _grad_month(rng, region))
        if end <= REF:
            end = (REF[0] + 1, end[1])
        entries.append(make(top, end, expected=True))
        if top == "master":
            entries.append(make("bachelor", _ends_before(rng, region, entries[0].start)))
        return entries

    first_job_start = career_start
    if top == "doctorate":
        d_end = ym_add(first_job_start, -rng.randint(0, 4))
        d_end = (d_end[0], _grad_month(rng, region))
        entries.append(make("doctorate", d_end))
        if rng.random() < 0.5:
            entries.append(make("master", _ends_before(rng, region, entries[-1].start)))
        entries.append(make("bachelor", _ends_before(rng, region, entries[-1].start)))
    elif top == "master":
        if rng.random() < 0.6 or years < 4:
            m_end = ym_add(first_job_start, -rng.randint(0, 4))
            m_end = (m_end[0], _grad_month(rng, region))
            entries.append(make("master", m_end))
            b_end = _ends_before(rng, region, entries[-1].start, rng.choice([0, 0, 1, 2]))
        else:
            # mid-career master's (e.g. MBA) while working
            m_end = ym_add(REF, -rng.randint(6, max(7, int(years * 12) - 12)))
            m_end = (m_end[0], _grad_month(rng, region))
            entries.append(make("master", m_end, country_=country if rng.random() < 0.7 else edu_country))
            b_end = ym_add(first_job_start, -rng.randint(0, 4))
            b_end = (b_end[0], _grad_month(rng, region))
        entries.append(make("bachelor", b_end))
    elif top == "bachelor":
        b_end = ym_add(first_job_start, -rng.randint(0, 5))
        entries.append(make("bachelor", (b_end[0], _grad_month(rng, region))))
    else:
        b_end = ym_add(first_job_start, -rng.randint(0, 5))
        entries.append(make("other", (b_end[0], _grad_month(rng, region))))
        lvl = DEGREES[entries[0].degree_key][0]
        if lvl == "certificate" and rng.random() < 0.6:
            # bootcamp after a bachelor's in another field
            entries[0].end = ym_add(first_job_start, -rng.randint(1, 3))
            entries[0].start = ym_add(entries[0].end, -rng.choice([3, 4, 6]))
            other = rng.choice(["Psychology", "Biology", "Economics", "English", "History", "Physics"])
            bend = (entries[0].start[0] - rng.randint(1, 4), _grad_month(rng, region))
            inst, city = _school(rng, "ba", edu_country, field=other)
            entries.append(Education(inst, city, "ba", other, (bend[0] - 4, 9), bend))
        elif lvl == "associate" and rng.random() < 0.3:
            hs_end = (entries[0].start[0], 6)
            inst, city = _school(rng, "hs", "US")
            entries.append(Education(inst, city, "hs", None, None, hs_end))
    return entries


def _sample_skills(rng, fam, length, track=None) -> dict[str, list[str]]:
    cats = list(fam.get("track_skill_cats", {}).get(track) or fam["skills"])
    k = min(len(cats), rng.randint(2, 4) if length == "short" else rng.randint(3, 5))
    chosen = rng.sample(cats, k)
    chosen.sort(key=cats.index)
    out = {}
    for c in chosen:
        items = fam["skills"][c]
        out[c] = rng.sample(items, min(len(items), rng.randint(3, 7)))
    return out


def _sample_certs(rng, family, fam, career_start, track):
    p = 0.85 if (family == "healthcare" and track == "nursing") else 0.42
    if rng.random() >= p:
        return []
    allowed = fam.get("track_certs", {}).get(track)
    certs = [c for c in fam["certs"] if not allowed or c[0] in allowed]
    k = rng.randint(1, min(3, len(certs)))
    lo = max(2012, career_start[0] - 1)
    out = []
    for name, issuer in rng.sample(certs, k):
        out.append(Cert(name, issuer, rng.randint(min(lo, REF[0]), REF[0])))
    return out


def _sample_languages(rng, locale, country_code, home_country) -> list[Language]:
    langs: list[Language] = []
    native = LOCALE_LANGUAGE.get(locale, "English")
    langs.append(Language(native, "native"))
    country_lang = COUNTRIES[country_code].native_languages[0]
    if country_lang != native:
        langs.append(Language(country_lang, rng.choice(["fluent", "professional", "fluent"])))
    if all(lang.name != "English" for lang in langs):
        langs.insert(1, Language("English", rng.choice(["fluent", "professional", "fluent"])))
    also = COUNTRIES[country_code].extra.get("also")
    if also and rng.random() < 0.6:
        name = rng.choice(also)
        if all(lang.name != name for lang in langs):
            langs.append(Language(name, rng.choice(["native", "fluent", "conversational"])))
    for _ in range(rng.choice([0, 0, 1, 1, 2])):
        name = rng.choice(LANGUAGE_POOL)
        if all(lang.name != name for lang in langs):
            langs.append(Language(name, rng.choice(["professional", "conversational", "basic"])))
    return langs[:4]


def _sample_projects(rng, family, fam, student, years) -> list[Project]:
    if not fam["projects"]:
        return []
    tech = family in ("software", "data", "devops", "design", "engineering")
    p = 0.85 if student else (0.45 if (tech and years < 6) else 0.2 if tech else 0.08)
    if rng.random() >= p:
        return []
    k = rng.randint(1, min(3, len(fam["projects"])))
    return [Project(n, d, list(t), rng.randint(2018, REF[0])) for n, d, t in rng.sample(fam["projects"], k)]


COURSEWORK = {
    "software": ["Data Structures", "Algorithms", "Operating Systems", "Computer Networks", "Databases",
                 "Distributed Systems", "Compilers"],
    "data": ["Linear Algebra", "Probability", "Statistical Learning", "Databases", "Econometrics",
             "Time Series Analysis"],
    "devops": ["Computer Networks", "Operating Systems", "Network Security", "Cloud Computing"],
    "design": ["Interaction Design", "Typography", "Design Research", "Human Factors", "Color Theory"],
    "marketing": ["Consumer Behavior", "Marketing Research", "Digital Marketing", "Brand Management"],
    "finance": ["Corporate Finance", "Financial Accounting", "Investments", "Derivatives", "Econometrics"],
    "healthcare": ["Pharmacology", "Pathophysiology", "Anatomy and Physiology", "Community Health"],
    "operations": ["Operations Management", "Logistics", "Supply Chain Analytics", "Quality Management"],
    "engineering": ["Thermodynamics", "Fluid Mechanics", "Statics", "Materials Science", "Control Systems"],
    "_default": ["Statistics", "Research Methods", "Organizational Behavior", "Microeconomics", "Business Law"],
}

ADJ = ["Results-driven", "Detail-oriented", "Versatile", "Collaborative", "Analytical", "Customer-focused",
       "Self-motivated", "Pragmatic", "Creative"]


def _summary(rng, fam, family, title, years, specs, student, education, jobs):
    goal = rng.choice(GENERIC_GOALS)
    ach = rng.choice(fam["achievements"])
    yrs = max(1, int(years))
    if student:
        e = education[0]
        field = e.field or "business"
        s = (f"{rng.choice(ADJ)} {field} student at {e.institution} with hands-on experience in "
             f"{specs[0]} and {specs[1]}. {ach}")
        obj = (f"{field} student seeking a {rng.choice(fam['intern'])} or entry-level role where I can "
               f"apply my background in {specs[0]} and {specs[1]}.")
        return s.strip(), obj
    variants = [
        f"{rng.choice(ADJ)} {title} with {yrs}+ years of experience in {specs[0]} and {specs[1]}. {ach} {goal}",
        f"{title} with a background in {specs[0]}, {specs[1]} and {specs[2]}. {ach}",
        f"{yrs}+ years of experience in {specs[0]} and {specs[1]}, most recently at {jobs[0].company}. {ach} {goal}",
        f"{title} specializing in {specs[0]}. Over {yrs} years I have worked on {specs[1]} and {specs[2]} "
        f"across startups and larger organizations. {ach}",
    ]
    s = rng.choice(variants).strip().replace("..", ".")
    obj = f"Experienced {title} seeking to apply {yrs}+ years of {specs[0]} expertise in a {rng.choice(['senior', 'leadership', 'hands-on'])} role."
    return " ".join(s.split()), obj
