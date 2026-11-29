from datetime import date, timedelta

import pytest

from services.matching import find_matches
from services.patterns import aware_category, evaluate_patterns, load_rules, normalize_name

BASE = date(2025, 1, 1)


def make(i, offset, name="amoxicillin", gap=0):
    """A course starting `offset` days after BASE. gap=None means no prescription."""
    start = BASE + timedelta(days=offset)
    rx = None if gap is None else {"prescribed_on": (start - timedelta(days=gap)).isoformat()}
    return {"id": i, "antibiotic_name": name, "start_date": start.isoformat(),
            "end_date": None, "source": "self-reported", "prescription": rx}


def codes(courses):
    return {f["code"] for f in evaluate_patterns(courses)}


@pytest.mark.parametrize("last, flagged", [(90, True), (91, False)])
def test_three_courses_in_90_days_boundary(last, flagged):
    courses = [make(1, 0), make(2, 40), make(3, last)]
    assert ("frequent_courses" in codes(courses)) is flagged


def test_two_courses_are_not_frequent():
    assert codes([make(1, 0), make(2, 1)]) == set()


@pytest.mark.parametrize("gap, flagged", [(14, False), (15, True)])
def test_prescription_gap_is_greater_than_14(gap, flagged):
    assert ("prescription_gap" in codes([make(1, 100, gap=gap)])) is flagged


@pytest.mark.parametrize("last, flagged", [(365, True), (366, False)])
def test_watch_reserve_boundary(last, flagged):
    courses = [make(1, 0, "ciprofloxacin"), make(2, 180, "azithromycin"),
               make(3, last, "linezolid")]
    assert ("watch_reserve" in codes(courses)) is flagged


def test_access_and_unknown_drugs_not_counted_as_watch():
    courses = [make(1, 0), make(2, 100, "madeupmycin"), make(3, 200, "ciprofloxacin")]
    assert "watch_reserve" not in codes(courses)


def test_missing_prescription_is_information_only():
    flags = evaluate_patterns([make(1, 0, gap=None)])
    assert [(f["code"], f["severity"]) for f in flags] == [("missing_prescription", "info")]


def test_rules_are_configurable():
    rules = load_rules()
    rules["rules"]["frequent_courses"]["min_courses"] = 2
    assert evaluate_patterns([make(1, 0), make(2, 5)], rules)[0]["code"] == "frequent_courses"


def test_names_and_categories():
    assert normalize_name("  Co-Amoxiclav ") == "amoxicillin-clavulanate"
    assert normalize_name("Amoxicillin + Clavulanate") == "amoxicillin-clavulanate"
    assert aware_category("Ciprofloxacin") == "Watch"
    assert aware_category("unknown") == "Unclassified"


def report(*results):
    return {"id": 1, "sample_id": "S1", "collected_on": "2025-02-01",
            "results": [{"organism": "E. coli", "antibiotic_name": n, "interpretation": i}
                        for n, i in results]}


def test_matching_uses_same_generic_name_and_r_only():
    courses = [make(1, 0, "ciprofloxacin"), make(2, 60, "ciprofloxacin"), make(3, 5, "amoxicillin")]
    matches = find_matches(courses, [report(
        ("Ciprofloxacin", "R"), ("levofloxacin", "R"), ("amoxicillin", "S"))])
    assert [m["antibiotic_name"] for m in matches] == ["ciprofloxacin"]  # no class inference
    assert [e["timing"].split()[1] for e in matches[0]["exposures"]] == ["on", "after"]


def test_no_history_means_no_match():
    assert find_matches([], [report(("ciprofloxacin", "R"))]) == []
