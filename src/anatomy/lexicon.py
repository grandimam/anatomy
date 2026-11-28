"""Hand-curated vocabularies used by the heuristics.

Kept in one place so they can be reviewed, extended and (eventually) localised.
"""

from __future__ import annotations

# --------------------------------------------------------------------------- sections

# Canonical section kind -> heading phrases (lowercase, punctuation-free).
SECTION_PHRASES: dict[str, list[str]] = {
    "summary": [
        "summary", "professional summary", "career summary", "executive summary", "profile",
        "professional profile", "career profile", "personal profile", "about", "about me",
        "objective", "career objective", "professional objective", "overview", "introduction",
        "personal statement", "highlights", "career highlights", "summary of qualifications",
        "qualifications summary", "profile summary",
    ],
    "experience": [
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "career history", "professional history",
        "relevant experience", "industry experience", "experiences", "career", "positions",
        "positions held", "professional background", "work", "related experience",
        "research experience", "teaching experience", "internships", "internship experience",
        "internship", "freelance experience", "selected experience", "additional experience",
        "other experience", "technical experience", "consulting experience", "military experience",
        "military service", "professional engagements",
    ],
    "education": [
        "education", "academic background", "academic history", "academics", "educational background",
        "education and training", "education training", "academic qualifications", "qualifications",
        "educational qualifications", "studies", "academic credentials", "degrees", "schooling",
        "academic profile", "education history",
    ],
    "skills": [
        "skills", "technical skills", "core skills", "key skills", "core competencies", "competencies",
        "areas of expertise", "expertise", "skill set", "skillset", "technologies", "tech stack",
        "technical proficiencies", "proficiencies", "tools", "tools and technologies",
        "technologies and tools", "technical expertise", "professional skills", "top skills",
        "skills and abilities", "abilities", "strengths", "key competencies", "it skills",
        "computer skills", "software", "programming languages", "programming skills",
        "technical summary", "technical competencies", "skills summary", "skills and tools",
        "hard skills", "soft skills", "languages and technologies", "technical stack",
        "specialties", "specializations", "capabilities",
    ],
    "projects": [
        "projects", "personal projects", "selected projects", "key projects", "academic projects",
        "side projects", "project experience", "notable projects", "open source", "open source projects",
        "open source contributions", "portfolio", "relevant projects", "technical projects",
        "research projects", "project highlights", "projects and research",
    ],
    "certifications": [
        "certifications", "certificates", "certification", "licenses", "licenses and certifications",
        "licenses certifications", "certifications and licenses", "professional certifications",
        "credentials", "accreditations", "professional development", "training and certifications",
        "courses and certifications", "certifications and training", "training",
    ],
    "languages": ["languages", "language skills", "spoken languages", "language proficiency", "foreign languages"],
    "awards": [
        "awards", "honors", "honours", "awards and honors", "honors and awards", "achievements",
        "accomplishments", "recognition", "awards and recognition", "key achievements", "scholarships",
        "awards and achievements", "distinctions", "honors awards", "awards honors",
    ],
    "publications": [
        "publications", "selected publications", "papers", "research papers", "patents",
        "publications and presentations", "presentations", "talks", "conferences", "speaking",
        "research", "publications and patents",
    ],
    "volunteer": [
        "volunteer", "volunteering", "volunteer experience", "volunteer work", "community service",
        "community involvement", "volunteer activities", "civic engagement", "social work",
    ],
    "activities": [
        "activities", "extracurricular activities", "extracurriculars", "leadership",
        "leadership experience", "leadership and activities", "involvement", "campus involvement",
        "affiliations", "memberships", "professional memberships", "professional affiliations",
        "organizations", "associations", "activities and interests",
    ],
    "interests": ["interests", "hobbies", "hobbies and interests", "personal interests", "interests and hobbies", "passions"],
    "references": ["references", "referees", "references available upon request"],
    "courses": ["courses", "coursework", "relevant coursework", "relevant courses", "selected coursework", "courses taken"],
    "contact": ["contact", "contact information", "contact info", "contact details", "personal information", "personal details", "personal info", "details", "info"],
}

SECTION_LOOKUP: dict[str, str] = {
    phrase: kind for kind, phrases in SECTION_PHRASES.items() for phrase in phrases
}

# Single keywords that identify a section when a heading isn't an exact phrase,
# checked in order (more specific first).
SECTION_KEYWORDS: list[tuple[str, str]] = [
    ("volunteer", "volunteer"),
    ("certif", "certifications"),
    ("licens", "certifications"),
    ("publication", "publications"),
    ("patent", "publications"),
    ("project", "projects"),
    ("education", "education"),
    ("academic", "education"),
    ("employment", "experience"),
    ("experience", "experience"),
    ("work history", "experience"),
    ("skill", "skills"),
    ("competenc", "skills"),
    ("technolog", "skills"),
    ("expertise", "skills"),
    ("award", "awards"),
    ("honor", "awards"),
    ("honour", "awards"),
    ("achievement", "awards"),
    ("language", "languages"),
    ("summary", "summary"),
    ("profile", "summary"),
    ("objective", "summary"),
    ("interest", "interests"),
    ("hobb", "interests"),
    ("reference", "references"),
    ("leadership", "activities"),
    ("activit", "activities"),
    ("coursework", "courses"),
]

# --------------------------------------------------------------------------- job titles

TITLE_WORDS = {
    "engineer", "developer", "programmer", "architect", "scientist", "analyst", "manager",
    "director", "lead", "head", "chief", "officer", "president", "vp", "founder", "co-founder",
    "cofounder", "owner", "principal", "consultant", "specialist", "coordinator", "administrator",
    "admin", "assistant", "associate", "intern", "internship", "trainee", "apprentice", "fellow",
    "researcher", "professor", "lecturer", "instructor", "teacher", "tutor", "designer", "writer",
    "editor", "producer", "strategist", "marketer", "representative", "rep", "agent", "advisor",
    "adviser", "accountant", "auditor", "controller", "clerk", "cashier", "nurse", "physician",
    "therapist", "pharmacist", "technician", "technologist", "operator", "supervisor", "foreman",
    "superintendent", "executive", "recruiter", "sourcer", "generalist", "planner", "buyer",
    "merchandiser", "attorney", "lawyer", "paralegal", "counsel", "secretary", "receptionist",
    "volunteer", "ambassador", "contractor", "freelancer", "freelance", "staff", "cto", "ceo", "cfo",
    "coo", "cmo", "cio", "ciso", "cpo", "evp", "svp", "avp", "sde", "swe", "sre", "dba", "tester",
    "barista", "cook", "driver", "mechanic", "electrician", "welder", "carpenter", "laborer",
    "attendant", "guard", "partner", "member", "chair", "chairman", "chairperson", "dean",
    "postdoc", "postdoctoral", "student", "ta", "ra", "pm", "tpm", "hrbp", "bookkeeper", "teller",
    "underwriter", "actuary", "economist", "statistician", "copywriter", "journalist", "photographer",
    "illustrator", "animator", "artist", "musician", "coach", "trainer", "counselor", "counsellor",
    "pharmacologist", "dentist", "surgeon", "resident", "paramedic", "caregiver", "aide", "steward",
    "stewardess", "pilot", "dispatcher", "estimator", "surveyor", "inspector", "investigator",
    "sergeant", "lieutenant", "captain", "commander", "soldier", "marine", "evangelist", "advocate", "liaison", "facilitator", "organizer", "organiser", "moderator",
    "maintainer", "contributor", "committer", "mentor", "managing",
}

SENIORITY_WORDS = {
    "senior", "sr", "junior", "jr", "lead", "staff", "principal", "chief", "head", "associate",
    "assistant", "deputy", "vice", "executive", "intern", "entry", "mid", "ii", "iii", "iv", "i",
    "graduate", "trainee", "global", "regional", "general",
}

# --------------------------------------------------------------------------- companies

COMPANY_SUFFIXES = {
    "inc", "incorporated", "llc", "l.l.c", "ltd", "limited", "corp", "corporation", "co", "company",
    "gmbh", "ag", "sa", "s.a", "sas", "sarl", "bv", "b.v", "nv", "plc", "pty", "pvt", "llp", "lp",
    "group", "holdings", "technologies", "technology", "labs", "lab", "systems", "solutions",
    "software", "services", "consulting", "consultants", "partners", "capital", "ventures", "bank",
    "financial", "insurance", "university", "college", "institute", "school", "hospital", "clinic",
    "healthcare", "health", "medical", "center", "centre", "agency", "studio", "studios", "media",
    "foundation", "association", "society", "council", "department", "ministry", "government",
    "networks", "industries", "enterprises", "international", "global", "logistics", "pharmaceuticals",
    "pharma", "motors", "airlines", "energy", "electric", "communications", "telecom", "digital",
    "analytics", "robotics", "therapeutics", "biosciences", "bio", "ai", "games", "entertainment",
    "brands", "retail", "stores", "restaurant", "restaurants", "hotel", "hotels", "resorts", "academy",
    "authority", "commission", "office", "bureau", "army", "navy", "force", "corps", "trust",
    "fund", "management", "advisors", "advisory", "associates", "worldwide", "co.", "inc.", "ltd.",
    "limited.", "s.a.", "ag.", "llc.",
}

WELL_KNOWN_COMPANIES = {
    "google", "alphabet", "microsoft", "amazon", "aws", "apple", "meta", "facebook", "netflix",
    "uber", "lyft", "airbnb", "stripe", "shopify", "salesforce", "oracle", "ibm", "intel", "nvidia",
    "amd", "qualcomm", "cisco", "adobe", "spotify", "twitter", "x", "linkedin", "snap", "snapchat",
    "pinterest", "reddit", "dropbox", "slack", "zoom", "atlassian", "github", "gitlab", "databricks",
    "snowflake", "palantir", "tesla", "spacex", "openai", "anthropic", "deepmind", "samsung", "sony",
    "lg", "huawei", "tencent", "alibaba", "baidu", "bytedance", "tiktok", "infosys", "tcs", "wipro",
    "accenture", "deloitte", "pwc", "kpmg", "ey", "mckinsey", "bcg", "bain", "goldman sachs",
    "morgan stanley", "jpmorgan", "jp morgan", "jpmorgan chase", "citi", "citigroup", "citibank",
    "barclays", "hsbc", "ubs", "credit suisse", "deutsche bank", "bank of america", "wells fargo",
    "capital one", "american express", "visa", "mastercard", "paypal", "square", "block", "robinhood",
    "coinbase", "intuit", "workday", "servicenow", "vmware", "dell", "hp", "hewlett packard enterprise",
    "lenovo", "siemens", "bosch", "sap", "ericsson", "nokia", "philips", "unilever", "nestle",
    "procter & gamble", "p&g", "johnson & johnson", "pfizer", "moderna", "novartis", "roche",
    "astrazeneca", "gsk", "merck", "bayer", "abbott", "medtronic", "walmart", "target", "costco",
    "home depot", "starbucks", "mcdonald's", "coca-cola", "pepsico", "nike", "adidas", "boeing",
    "airbus", "lockheed martin", "general electric", "ge", "general motors", "ford", "toyota",
    "honda", "bmw", "volkswagen", "mercedes-benz", "booking.com", "expedia", "indeed", "glassdoor",
    "yahoo", "ebay", "etsy", "wayfair", "instacart", "doordash", "grubhub", "careem", "noon",
    "emirates", "etihad", "aramco", "adnoc", "verizon", "at&t", "t-mobile", "comcast", "disney",
    "warner bros", "nbcuniversal", "bloomberg", "reuters", "the new york times", "cognizant",
    "capgemini", "hcl", "tech mahindra", "ernst & young", "zalando", "klarna", "revolut", "monzo",
    "n26", "wise", "canva", "grab", "gojek", "sea", "shopee", "flipkart", "swiggy", "zomato",
    "paytm", "ola", "byju's", "mercado libre", "nubank", "rakuten", "line", "kakao", "naver",
}

# --------------------------------------------------------------------------- education

INSTITUTION_WORDS = {
    "university", "universidad", "universidade", "université", "universite", "universität",
    "universitat", "università", "universiteit", "college", "institute", "institut", "instituto",
    "school", "academy", "polytechnic", "politecnico", "polytechnique", "conservatory", "seminary",
    "iit", "nit", "iiit", "bits", "mit", "caltech", "ucla", "usc", "nyu", "cmu", "eth", "epfl",
    "école", "ecole", "hochschule", "faculty", "campus", "lycée", "gymnasium", "kolej",
}

DEGREE_LEVEL_ORDER = ["high_school", "certificate", "diploma", "associate", "bachelor", "master", "doctorate"]

# --------------------------------------------------------------------------- geography

US_STATES = {
    "AL": "Alabama", "AK": "Alaska", "AZ": "Arizona", "AR": "Arkansas", "CA": "California",
    "CO": "Colorado", "CT": "Connecticut", "DE": "Delaware", "FL": "Florida", "GA": "Georgia",
    "HI": "Hawaii", "ID": "Idaho", "IL": "Illinois", "IN": "Indiana", "IA": "Iowa", "KS": "Kansas",
    "KY": "Kentucky", "LA": "Louisiana", "ME": "Maine", "MD": "Maryland", "MA": "Massachusetts",
    "MI": "Michigan", "MN": "Minnesota", "MS": "Mississippi", "MO": "Missouri", "MT": "Montana",
    "NE": "Nebraska", "NV": "Nevada", "NH": "New Hampshire", "NJ": "New Jersey", "NM": "New Mexico",
    "NY": "New York", "NC": "North Carolina", "ND": "North Dakota", "OH": "Ohio", "OK": "Oklahoma",
    "OR": "Oregon", "PA": "Pennsylvania", "RI": "Rhode Island", "SC": "South Carolina",
    "SD": "South Dakota", "TN": "Tennessee", "TX": "Texas", "UT": "Utah", "VT": "Vermont",
    "VA": "Virginia", "WA": "Washington", "WV": "West Virginia", "WI": "Wisconsin", "WY": "Wyoming",
    "DC": "District of Columbia", "PR": "Puerto Rico",
}

CA_PROVINCES = {
    "AB": "Alberta", "BC": "British Columbia", "MB": "Manitoba", "NB": "New Brunswick",
    "NL": "Newfoundland and Labrador", "NS": "Nova Scotia", "ON": "Ontario", "PE": "Prince Edward Island",
    "QC": "Quebec", "SK": "Saskatchewan", "NT": "Northwest Territories", "NU": "Nunavut", "YT": "Yukon",
}

COUNTRIES = {
    "afghanistan", "albania", "algeria", "andorra", "angola", "argentina", "armenia", "australia",
    "austria", "azerbaijan", "bahamas", "bahrain", "bangladesh", "barbados", "belarus", "belgium",
    "belize", "benin", "bhutan", "bolivia", "bosnia and herzegovina", "botswana", "brazil", "brunei",
    "bulgaria", "burkina faso", "burundi", "cambodia", "cameroon", "canada", "chad", "chile", "china",
    "colombia", "congo", "costa rica", "croatia", "cuba", "cyprus", "czech republic", "czechia",
    "denmark", "djibouti", "dominican republic", "ecuador", "egypt", "el salvador", "estonia",
    "ethiopia", "fiji", "finland", "france", "gabon", "gambia", "georgia", "germany", "ghana",
    "greece", "guatemala", "guinea", "guyana", "haiti", "honduras", "hong kong", "hungary", "iceland",
    "india", "indonesia", "iran", "iraq", "ireland", "israel", "italy", "ivory coast", "jamaica",
    "japan", "jordan", "kazakhstan", "kenya", "kosovo", "kuwait", "kyrgyzstan", "laos", "latvia",
    "lebanon", "lesotho", "liberia", "libya", "liechtenstein", "lithuania", "luxembourg", "macau",
    "madagascar", "malawi", "malaysia", "maldives", "mali", "malta", "mauritania", "mauritius",
    "mexico", "moldova", "monaco", "mongolia", "montenegro", "morocco", "mozambique", "myanmar",
    "namibia", "nepal", "netherlands", "the netherlands", "new zealand", "nicaragua", "niger",
    "nigeria", "north macedonia", "norway", "oman", "pakistan", "palestine", "panama",
    "papua new guinea", "paraguay", "peru", "philippines", "poland", "portugal", "qatar", "romania",
    "russia", "rwanda", "saudi arabia", "ksa", "senegal", "serbia", "seychelles", "sierra leone",
    "singapore", "slovakia", "slovenia", "somalia", "south africa", "south korea", "korea",
    "spain", "sri lanka", "sudan", "suriname", "sweden", "switzerland", "syria", "taiwan",
    "tajikistan", "tanzania", "thailand", "togo", "trinidad and tobago", "tunisia", "turkey",
    "türkiye", "turkmenistan", "uganda", "ukraine", "united arab emirates", "uae", "united kingdom",
    "uk", "england", "scotland", "wales", "northern ireland", "united states", "united states of america",
    "usa", "us", "u.s.", "u.s.a.", "uruguay", "uzbekistan", "venezuela", "vietnam", "viet nam", "yemen",
    "zambia", "zimbabwe",
}

MAJOR_CITIES = {
    "new york", "new york city", "nyc", "los angeles", "san francisco", "sf", "seattle", "boston",
    "chicago", "austin", "denver", "atlanta", "miami", "dallas", "houston", "washington",
    "philadelphia", "phoenix", "san diego", "san jose", "portland", "minneapolis", "detroit",
    "pittsburgh", "nashville", "charlotte", "raleigh", "salt lake city", "las vegas", "baltimore",
    "toronto", "vancouver", "montreal", "ottawa", "calgary", "london", "manchester", "birmingham",
    "edinburgh", "glasgow", "dublin", "paris", "lyon", "berlin", "munich", "hamburg", "frankfurt",
    "cologne", "stuttgart", "amsterdam", "rotterdam", "the hague", "brussels", "antwerp", "zurich",
    "geneva", "basel", "vienna", "prague", "budapest", "warsaw", "krakow", "wroclaw", "bucharest",
    "sofia", "athens", "rome", "milan", "turin", "naples", "madrid", "barcelona", "valencia",
    "seville", "lisbon", "porto", "copenhagen", "stockholm", "oslo", "helsinki", "tallinn", "riga",
    "vilnius", "kyiv", "kiev", "moscow", "saint petersburg", "istanbul", "ankara", "tel aviv",
    "jerusalem", "dubai", "abu dhabi", "sharjah", "doha", "riyadh", "jeddah", "dammam", "kuwait city",
    "manama", "muscat", "amman", "beirut", "cairo", "alexandria", "casablanca", "tunis", "lagos",
    "abuja", "accra", "nairobi", "kampala", "addis ababa", "johannesburg", "cape town", "durban",
    "mumbai", "bombay", "delhi", "new delhi", "bangalore", "bengaluru", "hyderabad", "chennai",
    "pune", "kolkata", "ahmedabad", "gurgaon", "gurugram", "noida", "jaipur", "kochi", "karachi",
    "lahore", "islamabad", "dhaka", "colombo", "kathmandu", "singapore", "kuala lumpur", "jakarta",
    "bangkok", "ho chi minh city", "hanoi", "manila", "hong kong", "shanghai", "beijing", "shenzhen",
    "guangzhou", "hangzhou", "taipei", "seoul", "busan", "tokyo", "osaka", "kyoto", "sydney",
    "melbourne", "brisbane", "perth", "adelaide", "auckland", "wellington", "mexico city",
    "guadalajara", "monterrey", "bogota", "bogotá", "medellin", "lima", "santiago", "buenos aires",
    "sao paulo", "são paulo", "rio de janeiro", "montevideo", "quito", "caracas", "havana",
    "palo alto", "mountain view", "menlo park", "sunnyvale", "cupertino", "redmond", "bellevue",
    "cambridge", "oxford", "brooklyn", "jersey city", "hoboken", "irvine", "santa clara", "oakland",
    "berkeley", "remote",
}

REMOTE_WORDS = {"remote", "hybrid", "on-site", "onsite", "work from home", "wfh", "anywhere", "distributed"}

# --------------------------------------------------------------------------- spoken languages

SPOKEN_LANGUAGES = {
    "english", "spanish", "french", "german", "italian", "portuguese", "dutch", "russian", "ukrainian",
    "polish", "czech", "slovak", "hungarian", "romanian", "bulgarian", "serbian", "croatian",
    "bosnian", "slovenian", "greek", "turkish", "arabic", "hebrew", "persian", "farsi", "urdu",
    "hindi", "bengali", "bangla", "punjabi", "gujarati", "marathi", "tamil", "telugu", "kannada",
    "malayalam", "sinhala", "nepali", "chinese", "mandarin", "cantonese", "japanese", "korean",
    "vietnamese", "thai", "indonesian", "malay", "tagalog", "filipino", "swahili", "amharic",
    "yoruba", "igbo", "hausa", "zulu", "afrikaans", "swedish", "norwegian", "danish", "finnish",
    "icelandic", "estonian", "latvian", "lithuanian", "catalan", "basque", "galician", "irish",
    "welsh", "albanian", "macedonian", "armenian", "georgian", "azerbaijani", "kazakh", "uzbek",
    "mongolian", "khmer", "lao", "burmese", "pashto", "kurdish", "somali", "latin", "esperanto",
    "sign language", "american sign language", "asl", "british sign language", "maltese",
    "luxembourgish", "haitian creole", "creole",
}

LANGUAGE_PROFICIENCY = {
    "native", "native speaker", "mother tongue", "bilingual", "fluent", "proficient", "advanced",
    "intermediate", "basic", "beginner", "elementary", "conversational", "professional",
    "professional working proficiency", "full professional proficiency", "limited working proficiency",
    "native or bilingual proficiency", "elementary proficiency", "working proficiency", "business",
    "business level", "upper intermediate", "pre-intermediate", "a1", "a2", "b1", "b2", "c1", "c2",
    "good", "excellent", "working knowledge", "first language", "second language",
}


def _load_gazetteer() -> set[str]:
    from importlib import resources

    try:
        text = resources.files("anatomy.data").joinpath("cities.txt").read_text(encoding="utf-8")
    except (FileNotFoundError, ModuleNotFoundError):
        return set()
    return {ln.strip() for ln in text.splitlines() if ln.strip() and not ln.startswith("#")}


# Curated list + GeoNames gazetteer (cities >= 100k, capitals; common words removed).
MAJOR_CITIES = MAJOR_CITIES | _load_gazetteer()
