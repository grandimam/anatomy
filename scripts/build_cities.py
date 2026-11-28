"""Build src/anatomy/data/cities.txt from GeoNames cities15000.txt.

    curl -O https://download.geonames.org/export/dump/cities15000.zip && unzip cities15000.zip
    uv run python scripts/build_cities.py cities15000.txt

GeoNames data is licensed CC BY 4.0 (https://www.geonames.org/). We keep
cities with population >= 100,000 plus national capitals, and drop names that
are ordinary lowercase English words ("reading", "mobile", "orange") so that
company names and prose aren't mistaken for places.
"""

import sys
import unicodedata
from pathlib import Path

MIN_POP = 100_000
OUT = Path(__file__).resolve().parents[1] / "src" / "anatomy" / "data" / "cities.txt"


def common_words() -> set[str]:
    words = set()
    for path in ("/usr/share/dict/words",):
        try:
            for w in Path(path).read_text(errors="ignore").split():
                if w.islower():
                    words.add(w)
        except FileNotFoundError:
            pass
    return words


def main(src: str) -> None:
    common = common_words()
    names: set[str] = set()
    for line in Path(src).read_text(encoding="utf-8").splitlines():
        cols = line.split("\t")
        if len(cols) < 15:
            continue
        name, ascii_name, feature, pop = cols[1], cols[2], cols[7], int(cols[14] or 0)
        if pop < MIN_POP and feature != "PPLC":
            continue
        variants = {name, ascii_name}
        for v in list(variants):
            for suffix in ("-si", "-shi", "-gu", "-ku", "-gun", " city", " shi"):
                if v.lower().endswith(suffix) and len(v) > len(suffix) + 2:
                    variants.add(v[: -len(suffix)])
        for n in variants:
            n = unicodedata.normalize("NFC", n).strip()
            low = n.lower()
            if len(low) < 3 or low in common or not any(ch.isalpha() for ch in low):
                continue
            names.add(low)
    OUT.write_text("# GeoNames (CC BY 4.0, https://www.geonames.org/): cities >= 100k population and capitals\n" + "\n".join(sorted(names)) + "\n", encoding="utf-8")
    print(f"wrote {len(names)} names to {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
