"""Degree spellings by region, honors, coursework."""

from __future__ import annotations

# degree key -> (degree_level, {region_group: [spellings]}). "*" is the fallback.
DEGREES: dict[str, tuple[str, dict[str, list[str]]]] = {
    "bs": ("bachelor", {
        "us": ["B.S.", "BS", "Bachelor of Science", "B.S."],
        "uk": ["BSc", "B.Sc.", "Bachelor of Science", "BSc"],
        "ca": ["B.Sc.", "BSc", "Bachelor of Science"],
        "in": ["B.Sc.", "Bachelor of Science"],
        "*": ["B.Sc.", "BSc", "Bachelor of Science", "B.S."],
    }),
    "ba": ("bachelor", {"*": ["B.A.", "BA", "Bachelor of Arts"]}),
    "beng": ("bachelor", {
        "us": ["B.S.E.", "Bachelor of Engineering", "B.E."],
        "uk": ["BEng", "B.Eng.", "Bachelor of Engineering"],
        "ca": ["B.A.Sc.", "BASc", "Bachelor of Applied Science", "B.Eng."],
        "in": ["B.E.", "Bachelor of Engineering"],
        "*": ["B.Eng.", "BEng", "Bachelor of Engineering"],
    }),
    "btech": ("bachelor", {"*": ["B.Tech", "B.Tech.", "Bachelor of Technology"]}),
    "bba": ("bachelor", {"*": ["BBA", "B.B.A.", "Bachelor of Business Administration"]}),
    "bcom": ("bachelor", {"*": ["B.Com", "B.Com.", "Bachelor of Commerce"]}),
    "bfa": ("bachelor", {"*": ["BFA", "B.F.A.", "Bachelor of Fine Arts"]}),
    "bed": ("bachelor", {"*": ["B.Ed.", "Bachelor of Education"]}),
    "ms": ("master", {
        "us": ["M.S.", "MS", "Master of Science"],
        "uk": ["MSc", "M.Sc.", "Master of Science"],
        "*": ["M.Sc.", "MSc", "Master of Science", "M.S."],
    }),
    "ma": ("master", {"*": ["M.A.", "MA", "Master of Arts"]}),
    "meng": ("master", {"*": ["M.Eng.", "MEng", "Master of Engineering"]}),
    "mtech": ("master", {"*": ["M.Tech", "M.Tech.", "Master of Technology"]}),
    "mba": ("master", {"*": ["MBA", "M.B.A.", "Master of Business Administration", "MBA"]}),
    "mph": ("master", {"*": ["MPH", "Master of Public Health"]}),
    "med": ("master", {"*": ["M.Ed.", "Master of Education"]}),
    "mca": ("master", {"*": ["MCA", "Master of Computer Applications"]}),
    "phd": ("doctorate", {"*": ["Ph.D.", "PhD", "Doctor of Philosophy"]}),
    "pharmd": ("doctorate", {"*": ["Pharm.D.", "Doctor of Pharmacy"]}),
    "dpt": ("doctorate", {"*": ["DPT", "Doctor of Physical Therapy"]}),
    "aa": ("associate", {"*": ["Associate of Arts", "A.A."]}),
    "as": ("associate", {"*": ["Associate of Science", "A.S."]}),
    "aas": ("associate", {"*": ["Associate of Applied Science", "A.A.S."]}),
    "hs": ("high_school", {"*": ["High School Diploma"]}),
    "diploma": ("diploma", {"*": ["Diploma", "Advanced Diploma"]}),
    "cert": ("certificate", {"*": ["Certificate", "Professional Certificate"]}),
}

# Degrees whose field is part of the name or absent (no "in <field>").
NO_FIELD = {"hs", "pharmd", "dpt", "mph", "mca"}
OPTIONAL_FIELD = {"mba", "bba"}

# LinkedIn renders degrees as "<long name> - <abbr>".
LINKEDIN_DEGREE = {
    "bs": "Bachelor of Science - BS", "ba": "Bachelor of Arts - BA", "beng": "Bachelor of Engineering - BE",
    "btech": "Bachelor of Technology - BTech", "bba": "Bachelor of Business Administration - BBA",
    "bcom": "Bachelor of Commerce - BCom", "bfa": "Bachelor of Fine Arts - BFA",
    "bed": "Bachelor of Education - BEd", "ms": "Master of Science - MS", "ma": "Master of Arts - MA",
    "meng": "Master of Engineering - MEng", "mtech": "Master of Technology - MTech",
    "mba": "Master of Business Administration - MBA", "mph": "Master of Public Health - MPH",
    "med": "Master of Education - MEd", "mca": "Master of Computer Applications - MCA",
    "phd": "Doctor of Philosophy - PhD", "pharmd": "Doctor of Pharmacy - PharmD",
    "dpt": "Doctor of Physical Therapy - DPT", "aa": "Associate of Arts - AA",
    "as": "Associate of Science - AS", "aas": "Associate of Applied Science - AAS",
    "hs": "High School Diploma", "diploma": "Diploma", "cert": "Certificate",
}

HONORS_US = ["Magna Cum Laude", "Summa Cum Laude", "Cum Laude", "Dean's List (6 semesters)",
             "Dean's List", "Honors College", "University Scholar"]
HONORS_UK = ["First Class Honours", "Upper Second Class Honours (2:1)", "Distinction", "Merit"]
HONORS_OTHER = ["Graduated with Distinction", "Merit Scholarship", "Valedictorian",
                "Best Thesis Award"]

THESIS_TOPICS = [
    "Graph neural networks for traffic forecasting", "Low-power wireless sensor networks",
    "Robust optimization under demand uncertainty", "Bayesian methods for clinical trial design",
    "Fairness in credit scoring models", "Fatigue behavior of 3D-printed lattice structures",
]
