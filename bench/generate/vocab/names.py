"""Name sampling: Faker locales plus hand-written romanized lists for
backgrounds Faker only offers in non-Latin script (or not at all)."""

from __future__ import annotations

import random

from faker import Faker

CUSTOM_NAMES: dict[str, dict[str, list[str]]] = {
    "arabic": {
        "male": ["Omar", "Ahmed", "Youssef", "Khaled", "Tarek", "Karim", "Hassan", "Mahmoud", "Amr",
                 "Mostafa", "Ziad", "Faisal", "Rami", "Sami", "Nabil", "Hesham", "Adel", "Bassel"],
        "female": ["Nour", "Salma", "Yasmin", "Mariam", "Layla", "Hana", "Rania", "Dina", "Aya",
                   "Farah", "Reem", "Lina", "Sara", "Malak", "Habiba", "Rana"],
        "last": ["El-Sayed", "Hassan", "Mansour", "Abdelrahman", "Khalil", "Haddad", "Nasser",
                 "Farouk", "Saleh", "Al-Masri", "Ibrahim", "Mostafa", "Rizk", "Gaber", "Al-Hashimi",
                 "Shaheen", "Fawzy", "El-Naggar", "Al Mansoori", "Kamal"],
    },
    "korean": {
        "male": ["Min-jun", "Do-yoon", "Ji-ho", "Hyun-woo", "Jae-won", "Dong-hyun", "Seung-min",
                 "Jun-seo", "Tae-yang", "Sung-ho"],
        "female": ["Ji-woo", "Seo-yeon", "Ha-eun", "Soo-ah", "Eun-ji", "Yuna", "Min-seo", "Ji-yeon",
                   "Hye-jin", "Da-eun"],
        "last": ["Kim", "Lee", "Park", "Choi", "Jung", "Kang", "Cho", "Yoon", "Jang", "Lim", "Han", "Shin"],
    },
    "vietnamese": {
        "male": ["Minh", "Huy", "Duc", "Khanh", "Quang", "Tuan", "Bao", "Long", "Hieu", "Phuc"],
        "female": ["Linh", "Anh", "Trang", "Thao", "Phuong", "Lan", "Mai", "Ngoc", "Hoa", "Vy"],
        "last": ["Nguyen", "Tran", "Le", "Pham", "Hoang", "Vu", "Dang", "Bui", "Do", "Ngo", "Duong"],
    },
    "filipino": {
        "male": ["Jose Miguel", "Mark Anthony", "John Paul", "Carlo", "Paolo", "Jerome", "Rafael",
                 "Joaquin", "Christian", "Gabriel"],
        "female": ["Maria Cristina", "Angelica", "Kristine", "Patricia", "Bea", "Rhea", "Camille",
                   "Jasmine", "Katrina", "Andrea"],
        "last": ["Santos", "Reyes", "Cruz", "Bautista", "Ocampo", "Garcia", "Mendoza", "Villanueva",
                 "Dela Cruz", "Castillo", "Aquino", "Navarro", "Soriano", "Manalo"],
    },
    "pakistani": {
        "male": ["Ali", "Hamza", "Bilal", "Usman", "Saad", "Imran", "Faraz", "Danish", "Zeeshan", "Ahsan"],
        "female": ["Ayesha", "Fatima", "Zainab", "Hira", "Sana", "Mehwish", "Amna", "Maham", "Iqra", "Noor"],
        "last": ["Khan", "Malik", "Qureshi", "Butt", "Chaudhry", "Sheikh", "Raza", "Siddiqui", "Javed",
                 "Abbasi", "Mirza", "Hussain", "Rehman", "Iqbal"],
    },
    "ng_igbo": {
        "male": ["Chinedu", "Obinna", "Emeka", "Ikenna", "Chukwuemeka", "Kelechi", "Nnamdi", "Uchenna"],
        "female": ["Ngozi", "Adaeze", "Chiamaka", "Nkechi", "Ifeoma", "Chidinma", "Amarachi", "Obiageli"],
        "last": ["Okafor", "Eze", "Nwosu", "Okonkwo", "Obi", "Uche", "Nwachukwu", "Onyekachi", "Ibe", "Okeke"],
    },
    "malay": {
        "male": ["Muhammad Hafiz", "Ahmad Faiz", "Amirul", "Syafiq", "Haziq", "Irfan"],
        "female": ["Nurul Aina", "Siti Aisyah", "Farah", "Nadia", "Aisyah", "Syazwani"],
        "last": ["Abdullah", "Rahman", "Ismail", "Hassan", "Osman", "Yusof", "Ibrahim", "Salleh"],
    },
}

_FAKERS: dict[str, Faker] = {}


def _faker(locale: str) -> Faker:
    if locale not in _FAKERS:
        _FAKERS[locale] = Faker(locale)
    return _FAKERS[locale]


def sample_name(rng: random.Random, locale: str) -> tuple[str, str, str]:
    """Return (first, last, gender). Deterministic given rng state."""
    gender = rng.choice(["male", "female"])
    if locale.startswith("custom:"):
        pool = CUSTOM_NAMES[locale.split(":", 1)[1]]
        return rng.choice(pool[gender]), rng.choice(pool["last"]), gender
    fk = _faker(locale)
    fk.seed_instance(rng.getrandbits(32))
    romanized = locale in ("ja_JP", "zh_CN")
    for _ in range(10):
        if romanized:
            first = fk.first_romanized_name()
            last = fk.last_romanized_name()
        else:
            first = fk.first_name_male() if gender == "male" else fk.first_name_female()
            last = fk.last_name_male() if gender == "male" else fk.last_name_female()
        # Faker occasionally yields double-barrelled or odd tokens; keep names plausible.
        if 2 <= len(first) <= 14 and 2 <= len(last) <= 18 and "." not in first + last:
            return first, last, gender
    return first, last, gender
