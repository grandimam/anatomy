"""Employers and schools.

Real, well-known organizations are mixed with invented but plausible ones.
Each company lists the industries it hires for; `countries` restricts
companies that only exist in some markets (None = global presence).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Company:
    name: str
    industries: tuple[str, ...]
    countries: tuple[str, ...] | None = None


def _co(name, inds, countries=None):
    return Company(name, tuple(inds.split()), tuple(countries.split()) if countries else None)


REAL_COMPANIES: list[Company] = [
    # technology
    _co("Google", "tech data design marketing sales product hr finance"),
    _co("Microsoft", "tech data design marketing sales product hr finance"),
    _co("Amazon", "tech data operations logistics product hr finance"),
    _co("Meta", "tech data design marketing product"),
    _co("Apple", "tech design engineering operations product"),
    _co("Netflix", "tech data design marketing"),
    _co("Stripe", "tech data fintech product sales finance"),
    _co("Shopify", "tech data design marketing product sales", "CA US GB DE IE"),
    _co("Spotify", "tech data design marketing product", "SE US GB DE"),
    _co("Atlassian", "tech design product sales", "AU US NL IN"),
    _co("Canva", "tech design marketing product", "AU PH US"),
    _co("Airbnb", "tech data design product marketing", "US IE IN SG"),
    _co("Uber", "tech data operations product", "US NL IN BR MX"),
    _co("Datadog", "tech sales product", "US FR IE"),
    _co("Snowflake", "tech data sales", "US PL IN"),
    _co("Salesforce", "tech sales marketing product hr", "US GB IE IN JP AU"),
    _co("Adobe", "tech design marketing product", "US IN"),
    _co("SAP", "tech finance sales operations hr", "DE IN US"),
    _co("Zalando", "tech data operations logistics marketing", "DE PL IE"),
    _co("Booking.com", "tech data design marketing", "NL"),
    _co("Grab", "tech data operations marketing", "SG VN PH"),
    _co("Mercado Libre", "tech data operations logistics", "BR MX"),
    _co("Rakuten", "tech marketing data", "JP"),
    _co("Infosys", "tech data consulting", "IN US GB"),
    _co("Tata Consultancy Services", "tech consulting data", "IN US GB"),
    _co("Wipro", "tech consulting", "IN"),
    _co("Twilio", "tech sales", "US IE"),
    _co("GitLab", "tech devops"),
    _co("Cloudflare", "tech devops sales", "US GB PT"),
    _co("HubSpot", "tech marketing sales", "US IE"),
    _co("Klarna", "tech fintech data", "SE DE"),
    _co("Revolut", "tech fintech data", "GB PL"),
    _co("Nubank", "tech fintech data", "BR MX"),
    _co("Flipkart", "tech data operations logistics", "IN"),
    _co("Zomato", "tech operations marketing", "IN"),
    _co("Delivery Hero", "tech data operations", "DE"),
    _co("Ocado Technology", "tech data operations logistics", "GB"),
    _co("Thoughtworks", "tech consulting design", "IN GB US BR AU"),
    _co("EPAM Systems", "tech consulting", "PL US"),
    _co("Globant", "tech consulting design", "MX BR"),
    _co("Andela", "tech", "NG KE"),
    _co("Paystack", "tech fintech", "NG"),
    _co("Safaricom", "tech telecom sales marketing", "KE"),
    _co("Jumia", "tech operations logistics marketing", "NG KE EG"),
    _co("Careem", "tech operations data", "AE PK EG"),
    _co("Sea Limited", "tech data", "SG"),
    _co("Naver", "tech data design", "KR"),
    _co("Kakao", "tech design", "KR"),
    _co("LINE Yahoo", "tech", "JP"),
    _co("VNG Corporation", "tech", "VN"),
    _co("Trendyol", "tech operations marketing", "TR"),
    # consulting / professional services
    _co("Accenture", "consulting tech hr operations"),
    _co("Deloitte", "consulting finance hr data"),
    _co("PwC", "consulting finance"),
    _co("KPMG", "consulting finance"),
    _co("Ernst & Young", "consulting finance"),
    _co("McKinsey & Company", "consulting product"),
    _co("Boston Consulting Group", "consulting data"),
    _co("Capgemini", "consulting tech", "FR IN NL GB"),
    # finance
    _co("JPMorgan Chase", "finance fintech tech data", "US GB IN SG"),
    _co("Goldman Sachs", "finance tech", "US GB IN SG"),
    _co("Morgan Stanley", "finance tech", "US GB IN"),
    _co("HSBC", "finance tech operations", "GB IN SG AE"),
    _co("Barclays", "finance tech", "GB US IN"),
    _co("BNP Paribas", "finance", "FR GB"),
    _co("Deutsche Bank", "finance tech", "DE GB IN"),
    _co("ING", "finance tech data", "NL PL ES"),
    _co("Standard Chartered", "finance operations", "SG GB AE KE IN"),
    _co("Capital One", "finance tech data marketing", "US CA"),
    _co("American Express", "finance marketing data", "US GB IN"),
    _co("Fidelity Investments", "finance tech", "US IE IN"),
    _co("BlackRock", "finance data", "US GB"),
    _co("Visa", "finance tech fintech", "US SG GB"),
    _co("Mastercard", "finance tech fintech", "US IE IN"),
    _co("Itaú Unibanco", "finance", "BR"),
    _co("Emirates NBD", "finance", "AE"),
    # healthcare / pharma
    _co("Mayo Clinic", "healthcare", "US"),
    _co("Cleveland Clinic", "healthcare", "US"),
    _co("Kaiser Permanente", "healthcare", "US"),
    _co("Johns Hopkins Hospital", "healthcare", "US"),
    _co("Massachusetts General Hospital", "healthcare", "US"),
    _co("Guy's and St Thomas' NHS Foundation Trust", "healthcare", "GB"),
    _co("Manchester University NHS Foundation Trust", "healthcare", "GB"),
    _co("Apollo Hospitals", "healthcare", "IN"),
    _co("Pfizer", "pharma marketing sales finance data"),
    _co("Novartis", "pharma data", "US DE ES IN"),
    _co("Roche", "pharma data", "DE US"),
    _co("Medtronic", "healthcare engineering sales", "US IE"),
    _co("IQVIA", "pharma data", "US IN GB"),
    _co("Philips", "healthcare engineering tech", "NL IN"),
    _co("Toronto General Hospital", "healthcare", "CA"),
    _co("Royal Melbourne Hospital", "healthcare", "AU"),
    # consumer / retail
    _co("Unilever", "cpg marketing operations finance hr"),
    _co("Procter & Gamble", "cpg marketing operations finance sales"),
    _co("Nestlé", "cpg marketing operations"),
    _co("L'Oréal", "cpg marketing sales"),
    _co("PepsiCo", "cpg marketing operations sales"),
    _co("Target", "retail operations marketing data", "US"),
    _co("Walmart", "retail operations logistics data", "US MX"),
    _co("IKEA", "retail operations design", "SE DE NL"),
    _co("H&M", "retail design operations", "SE DE"),
    _co("Sephora", "retail marketing sales", "US FR"),
    _co("Coca-Cola", "cpg marketing sales"),
    _co("Woolworths Group", "retail operations", "AU"),
    _co("Tesco", "retail operations data", "GB"),
    # logistics / industrial / engineering
    _co("DHL", "logistics operations"),
    _co("Maersk", "logistics operations", "DK NL SG IN"),
    _co("FedEx", "logistics operations", "US"),
    _co("UPS", "logistics operations", "US"),
    _co("Flexport", "logistics operations tech", "US NL"),
    _co("C.H. Robinson", "logistics operations sales", "US"),
    _co("Kuehne+Nagel", "logistics operations", "DE"),
    _co("Siemens", "engineering manufacturing tech", "DE US IN"),
    _co("Bosch", "engineering manufacturing", "DE IN MX"),
    _co("General Electric", "engineering manufacturing", "US"),
    _co("Tesla", "engineering manufacturing tech", "US DE"),
    _co("Toyota", "engineering manufacturing operations", "JP US"),
    _co("Caterpillar", "engineering manufacturing", "US"),
    _co("ABB", "engineering manufacturing", "SE IN"),
    _co("Schneider Electric", "engineering manufacturing", "FR IN"),
    _co("AECOM", "engineering", "US GB AU"),
    _co("Arup", "engineering", "GB AU"),
    _co("Jacobs", "engineering", "US GB"),
    _co("Hyundai Motor Company", "engineering manufacturing", "KR"),
    # media / agency
    _co("Ogilvy", "agency marketing design"),
    _co("WPP", "agency marketing", "GB"),
    _co("Publicis Sapient", "agency tech design", "US IN GB"),
    _co("The New York Times", "media tech data design", "US"),
    _co("BBC", "media tech design", "GB"),
    # education / public
    _co("Teach For America", "education", "US"),
    _co("Khan Academy", "education tech", "US"),
    _co("Coursera", "education tech", "US IN"),
]

INVENTED_PREFIX = [
    "North", "Blue", "Silver", "Lumen", "Cedar", "Harbor", "Quill", "Ferro", "Atlas", "Brightline",
    "Kestrel", "Juniper", "Orbit", "Nimbus", "Corvid", "Halcyon", "Sable", "Tidewater", "Vantage",
    "Meridian", "Copperleaf", "Ironwood", "Starling", "Wren", "Polaris", "Tessellate", "Alder",
    "Granite", "Larkspur", "Mosaic", "Bluepeak", "Lumora", "Driftwood", "Saltmarsh", "Redfern",
    "Oakhaven", "Clearwater", "Summit", "Evergreen", "Pinecrest", "Amberly", "Novacrest", "Riverside",
]

INVENTED_SUFFIX = {
    "tech": ["Labs", "Software", "Systems", "AI", "Cloud", "Technologies", "Data", "Robotics", "Networks"],
    "fintech": ["Pay", "Ledger", "Financial Technologies", "Payments"],
    "finance": ["Capital", "Partners", "Financial", "Asset Management", "Bank", "Wealth Advisors"],
    "healthcare": ["Health", "Medical Center", "Clinic", "Health System", "Community Hospital",
                   "Regional Medical Center", "Family Practice"],
    "pharma": ["Therapeutics", "Biosciences", "Pharma", "Clinical Research"],
    "retail": ["Goods", "Brands", "Market", "Retail Group", "Outfitters"],
    "cpg": ["Foods", "Beverage Co.", "Home Products", "Brands"],
    "logistics": ["Logistics", "Freight", "Supply Co.", "Distribution", "Shipping"],
    "manufacturing": ["Manufacturing", "Industries", "Automation", "Components", "Metalworks"],
    "engineering": ["Engineering", "Structural", "Consulting Engineers", "Infrastructure Group"],
    "agency": ["Creative", "Studio", "Media", "Collective", "Agency", "Digital"],
    "media": ["Media", "Publishing", "Press"],
    "consulting": ["Consulting", "Advisory", "Group", "Strategy Partners"],
    "education": ["Academy", "Learning", "Charter School", "Unified School District"],
    "telecom": ["Telecom", "Communications"],
}

LEGAL_SUFFIX = {
    "US": ["", "", "", "Inc.", "LLC"], "CA": ["", "", "Inc."], "GB": ["", "", "Ltd"],
    "IE": ["", "Ltd"], "DE": ["", "GmbH", "GmbH", "AG"], "FR": ["", "SAS"], "NL": ["", "B.V."],
    "ES": ["", "S.L."], "IT": ["", "S.p.A."], "PL": ["", "Sp. z o.o."], "SE": ["", "AB"],
    "IN": ["", "Pvt. Ltd.", "Pvt Ltd"], "BR": ["", "Ltda."], "MX": ["", "S.A. de C.V."],
    "AU": ["", "Pty Ltd"], "SG": ["", "Pte. Ltd."], "JP": ["", "K.K."], "NG": ["", "Limited"],
    "ZA": ["", "(Pty) Ltd"],
}

# --- schools ---------------------------------------------------------------

UNIVERSITIES: dict[str, list[tuple[str, str]]] = {
    # country -> [(name, city)]
    "US": [
        ("University of Michigan", "Ann Arbor, MI"), ("Georgia Institute of Technology", "Atlanta, GA"),
        ("University of California, Berkeley", "Berkeley, CA"), ("University of Texas at Austin", "Austin, TX"),
        ("Purdue University", "West Lafayette, IN"), ("Arizona State University", "Tempe, AZ"),
        ("Rutgers University", "New Brunswick, NJ"), ("New York University", "New York, NY"),
        ("University of Washington", "Seattle, WA"), ("Northeastern University", "Boston, MA"),
        ("Carnegie Mellon University", "Pittsburgh, PA"),
        ("University of Illinois Urbana-Champaign", "Champaign, IL"),
        ("The Ohio State University", "Columbus, OH"), ("University of Florida", "Gainesville, FL"),
        ("Boston University", "Boston, MA"), ("University of Southern California", "Los Angeles, CA"),
        ("Penn State University", "University Park, PA"), ("University of Minnesota", "Minneapolis, MN"),
        ("Howard University", "Washington, DC"), ("Spelman College", "Atlanta, GA"),
        ("San Jose State University", "San Jose, CA"),
        ("University of North Carolina at Chapel Hill", "Chapel Hill, NC"),
        ("Vanderbilt University", "Nashville, TN"), ("Emory University", "Atlanta, GA"),
        ("Columbia University", "New York, NY"), ("University of Chicago", "Chicago, IL"),
        ("Stanford University", "Stanford, CA"), ("Massachusetts Institute of Technology", "Cambridge, MA"),
        ("University of Wisconsin–Madison", "Madison, WI"), ("Texas A&M University", "College Station, TX"),
        ("Rochester Institute of Technology", "Rochester, NY"), ("DePaul University", "Chicago, IL"),
        ("Florida International University", "Miami, FL"), ("University of Colorado Boulder", "Boulder, CO"),
    ],
    "CA": [("University of Toronto", "Toronto, ON"), ("University of Waterloo", "Waterloo, ON"),
           ("McGill University", "Montreal, QC"), ("University of British Columbia", "Vancouver, BC"),
           ("McMaster University", "Hamilton, ON"), ("Queen's University", "Kingston, ON"),
           ("Concordia University", "Montreal, QC"), ("Toronto Metropolitan University", "Toronto, ON")],
    "GB": [("University of Manchester", "Manchester"), ("King's College London", "London"),
           ("University of Edinburgh", "Edinburgh"), ("University of Bristol", "Bristol"),
           ("University of Leeds", "Leeds"), ("Imperial College London", "London"),
           ("University College London", "London"),
           ("London School of Economics and Political Science", "London"),
           ("University of Warwick", "Coventry"), ("University of Glasgow", "Glasgow"),
           ("Queen Mary University of London", "London"), ("University of Nottingham", "Nottingham")],
    "IE": [("Trinity College Dublin", "Dublin"), ("University College Dublin", "Dublin"),
           ("University College Cork", "Cork")],
    "IN": [("Indian Institute of Technology Bombay", "Mumbai"), ("Indian Institute of Technology Delhi", "New Delhi"),
           ("Birla Institute of Technology and Science, Pilani", "Pilani"), ("Anna University", "Chennai"),
           ("Vellore Institute of Technology", "Vellore"),
           ("National Institute of Technology Tiruchirappalli", "Tiruchirappalli"),
           ("University of Delhi", "New Delhi"), ("Manipal Institute of Technology", "Manipal"),
           ("Indian Institute of Management Ahmedabad", "Ahmedabad"), ("Christ University", "Bengaluru"),
           ("Symbiosis International University", "Pune"), ("Jadavpur University", "Kolkata"),
           ("College of Engineering, Pune", "Pune"), ("PSG College of Technology", "Coimbatore")],
    "DE": [("Technical University of Munich", "Munich"), ("RWTH Aachen University", "Aachen"),
           ("Humboldt University of Berlin", "Berlin"), ("Karlsruhe Institute of Technology", "Karlsruhe"),
           ("University of Mannheim", "Mannheim"), ("Free University of Berlin", "Berlin"),
           ("Ludwig Maximilian University of Munich", "Munich")],
    "FR": [("HEC Paris", "Jouy-en-Josas"), ("Sciences Po", "Paris"), ("École Polytechnique", "Palaiseau"),
           ("Sorbonne University", "Paris"), ("ESSEC Business School", "Cergy"),
           ("Université Grenoble Alpes", "Grenoble"), ("INSA Lyon", "Lyon")],
    "NL": [("Delft University of Technology", "Delft"), ("University of Amsterdam", "Amsterdam"),
           ("Erasmus University Rotterdam", "Rotterdam"), ("Eindhoven University of Technology", "Eindhoven")],
    "ES": [("Complutense University of Madrid", "Madrid"), ("Universitat Politècnica de Catalunya", "Barcelona"),
           ("IE University", "Madrid"), ("University of Barcelona", "Barcelona"),
           ("ESADE Business School", "Barcelona")],
    "IT": [("Politecnico di Milano", "Milan"), ("Bocconi University", "Milan"),
           ("Sapienza University of Rome", "Rome")],
    "PL": [("Warsaw University of Technology", "Warsaw"), ("Jagiellonian University", "Kraków"),
           ("AGH University of Krakow", "Kraków")],
    "SE": [("KTH Royal Institute of Technology", "Stockholm"), ("Lund University", "Lund"),
           ("Stockholm School of Economics", "Stockholm"), ("Chalmers University of Technology", "Gothenburg")],
    "BR": [("Universidade de São Paulo", "São Paulo"), ("Universidade Estadual de Campinas", "Campinas"),
           ("Fundação Getulio Vargas", "São Paulo"), ("Universidade Federal do Rio de Janeiro", "Rio de Janeiro"),
           ("Universidade Federal de Minas Gerais", "Belo Horizonte")],
    "MX": [("Tecnológico de Monterrey", "Monterrey"),
           ("Universidad Nacional Autónoma de México", "Mexico City"),
           ("Universidad Iberoamericana", "Mexico City"), ("ITAM", "Mexico City")],
    "NG": [("University of Lagos", "Lagos"), ("Obafemi Awolowo University", "Ile-Ife"),
           ("University of Ibadan", "Ibadan"), ("Covenant University", "Ota"),
           ("University of Nigeria, Nsukka", "Nsukka")],
    "KE": [("University of Nairobi", "Nairobi"), ("Strathmore University", "Nairobi"),
           ("Kenyatta University", "Nairobi"), ("Jomo Kenyatta University of Agriculture and Technology", "Juja")],
    "ZA": [("University of Cape Town", "Cape Town"), ("University of the Witwatersrand", "Johannesburg"),
           ("Stellenbosch University", "Stellenbosch"), ("University of Pretoria", "Pretoria")],
    "EG": [("Cairo University", "Giza"), ("American University in Cairo", "New Cairo"),
           ("Ain Shams University", "Cairo"), ("Alexandria University", "Alexandria")],
    "AE": [("American University of Sharjah", "Sharjah"), ("Khalifa University", "Abu Dhabi"),
           ("University of Dubai", "Dubai")],
    "PK": [("Lahore University of Management Sciences", "Lahore"),
           ("National University of Sciences and Technology", "Islamabad"),
           ("FAST National University of Computer and Emerging Sciences", "Lahore"),
           ("Institute of Business Administration, Karachi", "Karachi")],
    "SG": [("National University of Singapore", "Singapore"), ("Nanyang Technological University", "Singapore"),
           ("Singapore Management University", "Singapore")],
    "JP": [("University of Tokyo", "Tokyo"), ("Keio University", "Tokyo"), ("Waseda University", "Tokyo"),
           ("Kyoto University", "Kyoto")],
    "KR": [("KAIST", "Daejeon"), ("Seoul National University", "Seoul"), ("Yonsei University", "Seoul"),
           ("Korea University", "Seoul")],
    "CN": [("Tsinghua University", "Beijing"), ("Peking University", "Beijing"), ("Fudan University", "Shanghai"),
           ("Zhejiang University", "Hangzhou"), ("Shanghai Jiao Tong University", "Shanghai")],
    "VN": [("Vietnam National University, Ho Chi Minh City", "Ho Chi Minh City"),
           ("Hanoi University of Science and Technology", "Hanoi"), ("RMIT University Vietnam", "Ho Chi Minh City")],
    "PH": [("Ateneo de Manila University", "Quezon City"), ("University of the Philippines Diliman", "Quezon City"),
           ("De La Salle University", "Manila"), ("University of Santo Tomas", "Manila")],
    "AU": [("University of Melbourne", "Melbourne, VIC"), ("UNSW Sydney", "Sydney, NSW"),
           ("University of Sydney", "Sydney, NSW"), ("Monash University", "Melbourne, VIC"),
           ("University of Queensland", "Brisbane, QLD"), ("RMIT University", "Melbourne, VIC")],
    "TR": [("Boğaziçi University", "Istanbul"), ("Middle East Technical University", "Ankara"),
           ("Sabancı University", "Istanbul"), ("Istanbul Technical University", "Istanbul")],
}

COMMUNITY_COLLEGES = [
    ("De Anza College", "Cupertino, CA"), ("Santa Monica College", "Santa Monica, CA"),
    ("Austin Community College", "Austin, TX"), ("Miami Dade College", "Miami, FL"),
    ("Portland Community College", "Portland, OR"), ("Valencia College", "Orlando, FL"),
    ("Northern Virginia Community College", "Annandale, VA"), ("Houston Community College", "Houston, TX"),
]

POLYTECHNICS = {
    "CA": [("Seneca Polytechnic", "Toronto, ON"), ("George Brown College", "Toronto, ON"),
           ("British Columbia Institute of Technology", "Burnaby, BC")],
    "SG": [("Ngee Ann Polytechnic", "Singapore"), ("Singapore Polytechnic", "Singapore")],
    "AU": [("TAFE NSW", "Sydney, NSW")],
    "IN": [("Government Polytechnic Mumbai", "Mumbai")],
    "GB": [("City of Glasgow College", "Glasgow")],
}

HIGH_SCHOOLS = [
    "Lincoln High School", "Thomas Jefferson High School", "Westview High School",
    "Roosevelt High School", "Lakeside High School", "Northside Preparatory School",
    "St. Mary's Academy", "Eastwood Secondary School", "Riverside High School",
]

BOOTCAMPS = [
    ("General Assembly", None), ("Le Wagon", None), ("Flatiron School", None), ("Springboard", None),
    ("BrainStation", None), ("Ironhack", None), ("CareerFoundry", None), ("Coursera", None),
]

# Organizations tied to one city: jobs there are located in that city.
COMPANY_CITY: dict[str, tuple[str, str, str, str | None]] = {
    "Mayo Clinic": ("US", "Rochester", "Minnesota", "MN"),
    "Cleveland Clinic": ("US", "Cleveland", "Ohio", "OH"),
    "Johns Hopkins Hospital": ("US", "Baltimore", "Maryland", "MD"),
    "Massachusetts General Hospital": ("US", "Boston", "Massachusetts", "MA"),
    "Guy's and St Thomas' NHS Foundation Trust": ("GB", "London", "England", None),
    "Manchester University NHS Foundation Trust": ("GB", "Manchester", "England", None),
    "Toronto General Hospital": ("CA", "Toronto", "Ontario", "ON"),
    "Royal Melbourne Hospital": ("AU", "Melbourne", "Victoria", "VIC"),
}

# Schools that only grant business/economics degrees.
BUSINESS_SCHOOLS = {
    "Indian Institute of Management Ahmedabad", "HEC Paris", "ESSEC Business School", "ESADE Business School",
    "Stockholm School of Economics", "Bocconi University", "London School of Economics and Political Science",
    "Fundação Getulio Vargas", "ITAM", "IE University", "Institute of Business Administration, Karachi",
    "Singapore Management University", "University of Mannheim", "Sciences Po",
}
BUSINESS_DEGREES = {"mba", "bba", "bcom", "ba", "ms", "ma"}
BUSINESS_FIELDS = {"Economics", "Finance", "Accounting", "Marketing", "Business Administration", "Business Analytics",
                   "Strategic Communication", "Political Science", "Human Resource Management", None}
