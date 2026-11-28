"""Countries, cities, phone formats and name locales.

Phone numbers are fictitious. Where a country reserves numbers for fiction
(US/Canada 555-01xx, UK Ofcom drama ranges, Australian ACMA ranges) those
ranges are used; elsewhere digits are random within a plausible format.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class City:
    name: str
    region: str | None = None  # full region / state name
    region_abbr: str | None = None  # "CA", "ON", ...
    area: str | None = None  # area code used by phone formats


@dataclass(frozen=True)
class Country:
    code: str
    name: str
    short: str  # how people abbreviate the country on a resume ("USA", "UK")
    cities: tuple[City, ...]
    phone_formats: tuple[str, ...]  # "{area}" and "#" (random digit) placeholders
    name_locales: tuple[str, ...]  # Faker locales or "custom:<key>"
    paper: str = "a4"
    region_group: str = "eu"  # degree spelling convention, see vocab.education
    currency: str = "$"
    native_languages: tuple[str, ...] = ("English",)
    weight: float = 1.0
    extra: dict = field(default_factory=dict)


def _c(*cities):
    return tuple(City(*c) if isinstance(c, tuple) else City(c) for c in cities)


COUNTRIES: dict[str, Country] = {
    "US": Country(
        "US", "United States", "USA",
        _c(("San Francisco", "California", "CA", "415"), ("New York", "New York", "NY", "212"),
           ("Austin", "Texas", "TX", "512"), ("Seattle", "Washington", "WA", "206"),
           ("Chicago", "Illinois", "IL", "312"), ("Boston", "Massachusetts", "MA", "617"),
           ("Denver", "Colorado", "CO", "303"), ("Atlanta", "Georgia", "GA", "404"),
           ("Raleigh", "North Carolina", "NC", "919"), ("Minneapolis", "Minnesota", "MN", "612"),
           ("Los Angeles", "California", "CA", "213"), ("Pittsburgh", "Pennsylvania", "PA", "412"),
           ("Columbus", "Ohio", "OH", "614"), ("Phoenix", "Arizona", "AZ", "602"),
           ("Nashville", "Tennessee", "TN", "615"), ("Salt Lake City", "Utah", "UT", "801"),
           ("Portland", "Oregon", "OR", "503"), ("Miami", "Florida", "FL", "305"),
           ("Houston", "Texas", "TX", "713"), ("San Diego", "California", "CA", "619"),
           ("Detroit", "Michigan", "MI", "313"), ("Philadelphia", "Pennsylvania", "PA", "215")),
        ("+1 ({area}) 555-01##", "({area}) 555-01##", "{area}-555-01##", "{area}.555.01##",
         "+1 {area}-555-01##", "+1 {area} 555 01##", "+1.{area}.555.01##"),
        ("en_US",), paper="letter", region_group="us", weight=30,
    ),
    "CA": Country(
        "CA", "Canada", "Canada",
        _c(("Toronto", "Ontario", "ON", "416"), ("Vancouver", "British Columbia", "BC", "604"),
           ("Montreal", "Quebec", "QC", "514"), ("Ottawa", "Ontario", "ON", "613"),
           ("Calgary", "Alberta", "AB", "403"), ("Waterloo", "Ontario", "ON", "519")),
        ("+1 ({area}) 555-01##", "({area}) 555-01##", "{area}-555-01##", "+1 {area} 555 01##"),
        ("en_CA", "en_CA", "fr_CA"), paper="letter", region_group="ca", weight=6,
        native_languages=("English",), extra={"fr_native": ("French",)},
    ),
    "GB": Country(
        "GB", "United Kingdom", "UK",
        _c(("London", "England", None, "20 7946 0"), ("Manchester", "England", None, "161 496 0"),
           ("Edinburgh", "Scotland", None, "131 496 0"), ("Bristol", "England", None, "117 496 0"),
           ("Leeds", "England", None, "113 496 0"), ("Birmingham", "England", None, "121 496 0"),
           ("Glasgow", "Scotland", None, "141 496 0")),
        ("+44 {area}###", "0{area}###", "+44 7700 900###", "07700 900###", "+44 (0) {area}###"),
        ("en_GB",), region_group="uk", currency="£", weight=8,
    ),
    "IE": Country(
        "IE", "Ireland", "Ireland",
        _c(("Dublin", "County Dublin"), ("Cork", "County Cork"), ("Galway", "County Galway")),
        ("+353 8# ### ####", "08# ### ####", "+353 (0)8# ### ####"),
        ("en_IE",), region_group="uk", currency="€", weight=2,
    ),
    "IN": Country(
        "IN", "India", "India",
        _c(("Bengaluru", "Karnataka", "KA"), ("Pune", "Maharashtra", "MH"),
           ("Hyderabad", "Telangana", "TS"), ("Mumbai", "Maharashtra", "MH"),
           ("Chennai", "Tamil Nadu", "TN"), ("Gurugram", "Haryana", "HR"),
           ("New Delhi", "Delhi", "DL"), ("Noida", "Uttar Pradesh", "UP"), ("Kochi", "Kerala", "KL")),
        ("+91 98### #####", "+91-9#########", "+91 9#### #####", "+91 70### #####"),
        ("en_IN",), region_group="in", currency="INR ", weight=10,
        native_languages=("Hindi",),
    ),
    "DE": Country(
        "DE", "Germany", "Germany",
        _c(("Berlin", "Berlin"), ("Munich", "Bavaria"), ("Hamburg", "Hamburg"),
           ("Frankfurt", "Hesse"), ("Cologne", "North Rhine-Westphalia"), ("Stuttgart", "Baden-Württemberg")),
        ("+49 151 ########", "+49 30 #######", "+49 (0) 176 #######", "0151 ########"),
        ("de_DE",), region_group="eu", currency="€", weight=5, native_languages=("German",),
    ),
    "FR": Country(
        "FR", "France", "France",
        _c(("Paris", "Île-de-France"), ("Lyon", "Auvergne-Rhône-Alpes"), ("Toulouse", "Occitanie"),
           ("Nantes", "Pays de la Loire"), ("Bordeaux", "Nouvelle-Aquitaine")),
        ("+33 6 ## ## ## ##", "06 ## ## ## ##", "+33 (0)7 ## ## ## ##"),
        ("fr_FR",), region_group="eu", currency="€", weight=3, native_languages=("French",),
    ),
    "NL": Country(
        "NL", "Netherlands", "Netherlands",
        _c(("Amsterdam", "North Holland"), ("Rotterdam", "South Holland"), ("Utrecht", "Utrecht"),
           ("Eindhoven", "North Brabant")),
        ("+31 6 ########", "+31 (0)6 ## ## ## ##", "06-########"),
        ("nl_NL",), region_group="eu", currency="€", weight=3, native_languages=("Dutch",),
    ),
    "ES": Country(
        "ES", "Spain", "Spain",
        _c(("Madrid", "Community of Madrid"), ("Barcelona", "Catalonia"), ("Valencia", "Valencian Community"),
           ("Seville", "Andalusia")),
        ("+34 6## ### ###", "+34 6## ## ## ##"),
        ("es_ES",), region_group="eu", currency="€", weight=3, native_languages=("Spanish",),
    ),
    "IT": Country(
        "IT", "Italy", "Italy",
        _c(("Milan", "Lombardy"), ("Rome", "Lazio"), ("Turin", "Piedmont")),
        ("+39 3## ### ####", "+39 34# #######"),
        ("it_IT",), region_group="eu", currency="€", weight=1.5, native_languages=("Italian",),
    ),
    "PL": Country(
        "PL", "Poland", "Poland",
        _c(("Warsaw", "Masovian"), ("Kraków", "Lesser Poland"), ("Wrocław", "Lower Silesian"),
           ("Gdańsk", "Pomeranian")),
        ("+48 5## ### ###", "+48 6## ### ###"),
        ("pl_PL",), region_group="eu", currency="€", weight=2, native_languages=("Polish",),
    ),
    "SE": Country(
        "SE", "Sweden", "Sweden",
        _c(("Stockholm", "Stockholm County"), ("Gothenburg", "Västra Götaland"), ("Malmö", "Skåne")),
        ("+46 7# ### ## ##", "07#-### ## ##"),
        ("sv_SE",), region_group="eu", currency="€", weight=1.5, native_languages=("Swedish",),
    ),
    "BR": Country(
        "BR", "Brazil", "Brazil",
        _c(("São Paulo", "São Paulo", "SP", "11"), ("Rio de Janeiro", "Rio de Janeiro", "RJ", "21"),
           ("Belo Horizonte", "Minas Gerais", "MG", "31"), ("Florianópolis", "Santa Catarina", "SC", "48"),
           ("Curitiba", "Paraná", "PR", "41")),
        ("+55 {area} 9####-####", "+55 ({area}) 9####-####", "({area}) 9####-####"),
        ("pt_BR",), region_group="latam", currency="R$", weight=3, native_languages=("Portuguese",),
    ),
    "MX": Country(
        "MX", "Mexico", "Mexico",
        _c(("Mexico City", "CDMX", "CDMX", "55"), ("Guadalajara", "Jalisco", "Jal.", "33"),
           ("Monterrey", "Nuevo León", "N.L.", "81")),
        ("+52 {area} #### ####", "+52 ({area}) ####-####", "+52 1 {area} #### ####"),
        ("es_MX",), region_group="latam", weight=2, native_languages=("Spanish",),
    ),
    "NG": Country(
        "NG", "Nigeria", "Nigeria",
        _c(("Lagos", "Lagos State"), ("Abuja", "FCT"), ("Ibadan", "Oyo State"), ("Port Harcourt", "Rivers State")),
        ("+234 80# ### ####", "+234 (0) 81# ### ####", "080# ### ####", "+234 70# ### ####"),
        ("yo_NG", "custom:ng_igbo", "en_NG"), region_group="uk", currency="NGN ", weight=3,
        native_languages=("English",), extra={"also": ("Yoruba", "Igbo", "Hausa")},
    ),
    "KE": Country(
        "KE", "Kenya", "Kenya",
        _c(("Nairobi", "Nairobi County"), ("Mombasa", "Mombasa County"), ("Kisumu", "Kisumu County")),
        ("+254 7## ### ###", "+254 (0) 7## ######", "07## ### ###"),
        ("en_KE",), region_group="uk", currency="KES ", weight=2,
        native_languages=("English",), extra={"also": ("Swahili",)},
    ),
    "ZA": Country(
        "ZA", "South Africa", "South Africa",
        _c(("Cape Town", "Western Cape"), ("Johannesburg", "Gauteng"), ("Durban", "KwaZulu-Natal")),
        ("+27 8# ### ####", "+27 (0)7# ### ####", "08# ### ####"),
        ("zu_ZA", "en_US"), region_group="uk", currency="R", weight=2,
        native_languages=("English",), extra={"also": ("Zulu", "Afrikaans", "Xhosa")},
    ),
    "EG": Country(
        "EG", "Egypt", "Egypt",
        _c(("Cairo", "Cairo Governorate"), ("Alexandria", "Alexandria Governorate"), ("Giza", "Giza Governorate")),
        ("+20 10 #### ####", "+20 12 #### ####", "+20 (0) 11 ### #####"),
        ("custom:arabic",), region_group="uk", weight=1.2, native_languages=("Arabic",),
    ),
    "AE": Country(
        "AE", "United Arab Emirates", "UAE",
        _c(("Dubai", "Dubai"), ("Abu Dhabi", "Abu Dhabi")),
        ("+971 50 ### ####", "+971 55 ### ####", "+971-52-#######"),
        ("custom:arabic", "en_IN", "custom:pakistani", "en_GB"), region_group="uk", currency="AED ",
        weight=2, native_languages=("Arabic",),
    ),
    "PK": Country(
        "PK", "Pakistan", "Pakistan",
        _c(("Lahore", "Punjab"), ("Karachi", "Sindh"), ("Islamabad", "Islamabad Capital Territory")),
        ("+92 300 #######", "+92 321 ### ####", "+92-333-#######", "0300-#######"),
        ("custom:pakistani",), region_group="uk", currency="PKR ", weight=1.2,
        native_languages=("Urdu",),
    ),
    "SG": Country(
        "SG", "Singapore", "Singapore",
        _c(("Singapore",)),
        ("+65 9### ####", "+65 8### ####", "+65 9###-####"),
        ("zh_CN", "en_IN", "custom:malay", "en_GB"), region_group="uk", currency="S$", weight=3,
        native_languages=("English",), extra={"also": ("Mandarin", "Malay", "Tamil")},
    ),
    "JP": Country(
        "JP", "Japan", "Japan",
        _c(("Tokyo", "Tokyo"), ("Osaka", "Osaka"), ("Fukuoka", "Fukuoka"), ("Yokohama", "Kanagawa")),
        ("+81 90-####-####", "+81 80 #### ####", "090-####-####"),
        ("ja_JP",), region_group="asia", currency="¥", weight=2, native_languages=("Japanese",),
    ),
    "KR": Country(
        "KR", "South Korea", "South Korea",
        _c(("Seoul",), ("Busan",), ("Seongnam", "Gyeonggi")),
        ("+82 10-####-####", "+82 10 #### ####", "010-####-####"),
        ("custom:korean",), region_group="asia", currency="KRW ", weight=1.5, native_languages=("Korean",),
    ),
    "CN": Country(
        "CN", "China", "China",
        _c(("Shanghai",), ("Shenzhen", "Guangdong"), ("Beijing",), ("Hangzhou", "Zhejiang")),
        ("+86 138 #### ####", "+86 139-####-####", "+86 186 #### ####"),
        ("zh_CN",), region_group="asia", currency="¥", weight=1.2, native_languages=("Mandarin",),
    ),
    "VN": Country(
        "VN", "Vietnam", "Vietnam",
        _c(("Ho Chi Minh City",), ("Hanoi",), ("Da Nang",)),
        ("+84 9# ### ## ##", "+84 90 ### ####", "09# ### ####"),
        ("custom:vietnamese",), region_group="asia", weight=1.2, native_languages=("Vietnamese",),
    ),
    "PH": Country(
        "PH", "Philippines", "Philippines",
        _c(("Manila", "Metro Manila"), ("Makati", "Metro Manila"), ("Quezon City", "Metro Manila"),
           ("Cebu City", "Cebu")),
        ("+63 917 ### ####", "+63 9## ### ####", "0917 ### ####", "+63 (2) 8### ####"),
        ("custom:filipino",), region_group="us", currency="PHP ", weight=2,
        native_languages=("Filipino",), extra={"also": ("English",)},
    ),
    "AU": Country(
        "AU", "Australia", "Australia",
        _c(("Sydney", "New South Wales", "NSW", "02"), ("Melbourne", "Victoria", "VIC", "03"),
           ("Brisbane", "Queensland", "QLD", "07"), ("Perth", "Western Australia", "WA", "08")),
        ("+61 491 570 1##", "0491 570 1##", "+61 4 9157 01##", "({area}) 5550 ####"),
        ("en_AU",), region_group="uk", weight=4,
    ),
    "TR": Country(
        "TR", "Turkey", "Türkiye",
        _c(("Istanbul",), ("Ankara",), ("Izmir",)),
        ("+90 5## ### ## ##", "+90 (5##) ### ## ##", "05## ### ## ##"),
        ("tr_TR",), region_group="eu", weight=1.2, native_languages=("Turkish",),
    ),
}

# Countries whose residents frequently have names from elsewhere.
DIVERSE = {"US", "GB", "CA", "AU", "DE", "IE", "SG", "AE", "NL", "SE"}

# Locale -> language people with that name background typically list as native.
LOCALE_LANGUAGE = {
    "en_US": "English", "en_GB": "English", "en_CA": "English", "fr_CA": "French",
    "en_IN": "Hindi", "de_DE": "German", "fr_FR": "French", "nl_NL": "Dutch", "es_ES": "Spanish",
    "it_IT": "Italian", "pl_PL": "Polish", "sv_SE": "Swedish", "en_IE": "English", "pt_BR": "Portuguese",
    "es_MX": "Spanish", "yo_NG": "Yoruba", "en_NG": "English", "custom:ng_igbo": "Igbo",
    "en_KE": "Swahili", "zu_ZA": "Zulu", "custom:arabic": "Arabic", "custom:pakistani": "Urdu",
    "zh_CN": "Mandarin", "custom:malay": "Malay", "ja_JP": "Japanese", "custom:korean": "Korean",
    "custom:vietnamese": "Vietnamese", "custom:filipino": "Filipino", "en_AU": "English",
    "tr_TR": "Turkish", "pt_PT": "Portuguese", "da_DK": "Danish", "fi_FI": "Finnish",
    "hu_HU": "Hungarian", "cs_CZ": "Czech", "ro_RO": "Romanian",
}

# Locales used when giving a resident of a "diverse" country a different background.
DIASPORA_LOCALES = (
    "en_IN", "zh_CN", "es_MX", "custom:korean", "custom:vietnamese", "custom:filipino",
    "custom:arabic", "custom:pakistani", "yo_NG", "custom:ng_igbo", "pl_PL", "pt_BR", "it_IT",
    "fr_FR", "de_DE", "tr_TR", "ja_JP", "en_KE", "ro_RO", "pt_PT", "hu_HU", "es_ES",
)

LINKEDIN_COUNTRY_NAME = {"US": "United States", "GB": "United Kingdom"}
