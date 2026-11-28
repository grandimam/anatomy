import datetime as dt

import pytest

from anatomy.entities.dates import best_range, find_ranges, merge_months

TODAY = dt.date(2026, 1, 1)


@pytest.mark.parametrize(
    "text,start,end,current",
    [
        ("Jan 2020 – Present", "2020-01", None, True),
        ("January 2020 - Present (4 years 11 months)", "2020-01", None, True),
        ("06/2018 - 05/2020", "2018-06", "2020-05", False),
        ("2019-2021", "2019", "2021", False),
        ("2014 – 2018", "2014", "2018", False),
        ("Jan. 2019 to Mar. 2021", "2019-01", "2021-03", False),
        ("2020-01 — 2022-03", "2020-01", "2022-03", False),
        ("Sept 2017 – Current", "2017-09", None, True),
        ("Since 2019", "2019", None, True),
        ("Jun '18 - Aug '19", "2018-06", "2019-08", False),
        ("Fall 2019 - Spring 2020", "2019", "2020", False),  # seasons name no month
        ("März 2018 – Juni 2020", "2018-03", "2020-06", False),
        ("Senior Engineer, Google Jan 2020 - Mar 2022", "2020-01", "2022-03", False),
    ],
)
def test_ranges(text, start, end, current):
    r = best_range(text)
    assert r is not None
    assert (r.start.iso() if r.start else None) == start
    assert (r.end.iso() if r.end else None) == end
    assert r.current is current


def test_single_and_expected():
    (r,) = find_ranges("Expected May 2025")
    assert r.expected and r.end.iso() == "2025-05" and r.start is None


def test_duration_months_inclusive():
    r = best_range("Jan 2020 - Mar 2020")
    assert r.months(TODAY) == 3


def test_merge_overlaps():
    a = best_range("Jan 2020 - Dec 2020")
    b = best_range("Jun 2020 - Jun 2021")
    assert merge_months([a, b], TODAY) == 18


def test_no_false_positive_on_percentages():
    assert all(r.start is None for r in find_ranges("Grew revenue by 2020%"))


def test_season_duration_uses_season_months():
    r = best_range("Fall 2019 - Spring 2020")
    assert r.months(TODAY) == 6
